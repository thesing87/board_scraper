#!/bin/sh
# NAS에서 GitHub의 main 최신 코드를 받아(git pull) 배포. deploy.ps1이 ssh로 실행하며, NAS에서 직접 실행해도 됨
#   sh deploy/update.sh            새 커밋이 있으면 받고 재시작 (Dockerfile·requirements.txt가 바뀌었으면 재빌드)
#   sh deploy/update.sh restart    새 커밋이 없어도 재시작
#   sh deploy/update.sh rebuild    최신 코드를 받고 이미지를 강제로 재빌드
# NAS 작업 스케줄러의 auto_update.sh가 main이 바뀌면 이 스크립트를 자동으로 실행 (설정 방법은 auto_update.sh 맨 위)
# 자동 배포와 동시에 돌면 컨테이너를 서로 바꾸다가 실패하므로 같은 잠금(.auto_update.lock)을 씀: 자동 배포가 도는 중이면
# 끝날 때까지 기다렸다가 이어서 하고, 이 배포가 도는 동안의 자동 배포는 건너뜀
# 처음 한 번은 setup_nas_git.ps1로 NAS 프로젝트 폴더를 git 저장소로 만들어야 함
# 배포 뒤 확인: 웹이 답하고(DB까지 읽는 주소) 컨테이너가 꺼지지 않고 켜져 있어야 배포가 끝난 것.
#   아니면 마지막으로 잘 돌던 커밋(.deployed_commit)으로 코드를 되돌려 다시 켜고, 텔레그램으로 알리고, 종료 코드 9로 끝남.
#   되돌린 커밋은 .bad_commit에 적어 두어 자동 배포가 다시 받지 않음 (새 커밋이 오거나 이 스크립트를 직접 실행하면 다시 배포).
#   되돌리는 것은 코드와 이미지뿐이고 DB는 그대로 (칸을 더하기만 하므로 옛 코드도 돎). 화면 파일(app/static)의 오류는 알아채지 못함
set -e
BRANCH=main
LOCK_WAIT=${LOCK_WAIT:-7200}   # 다른 배포가 끝나기를 기다리는 최대 초 (자동 배포의 제한 시간과 같음)
UP_WAIT=${UP_WAIT:-300}        # 배포 뒤 정상이 되기를 기다리는 최대 초 (NAS에서 웹은 켜진 뒤 30초쯤, 넷이 함께 켜지면 더 걸림)
UP_STEADY=${UP_STEADY:-60}     # 새로 켠 컨테이너가 이만큼(초) 꺼지지 않아야 정상 (불러오기 오류로 죽는 데도 30초쯤 걸리므로)
UP_EVERY=${UP_EVERY:-5}        # 확인하는 간격(초)
WEB_CHECK=http://127.0.0.1:8082/api/board/session
SERVICES='fmkorea-scraper fmkorea-web fmkorea-convert fmkorea-pitch'

# git pull이 이 파일 자체를 바꿀 수 있으므로, 전체를 함수로 읽어 들인 뒤 마지막 줄에서 실행
main() {
    cd "$(dirname "$0")/.."
    if [ ! -d .git ]; then
        echo '[오류] NAS 프로젝트 폴더가 아직 git 저장소가 아닙니다. PC에서 deploy\setup_nas_git.ps1을 먼저 실행해 주세요.'
        exit 1
    fi
    take_lock

    # NAS에서 코드 파일을 직접 고쳤거나 예전 방식(deploy.ps1 -Upload)으로 덮어쓴 경우: 덮어쓰지 않고 멈춤
    if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
        echo '[오류] NAS의 코드 파일이 GitHub 버전과 다르게 바뀌어 있어 받지 않았습니다:'
        git status --short --untracked-files=no
        echo '       NAS의 변경을 버리고 GitHub 버전으로 맞추려면 NAS에서: git checkout -- . 후 다시 실행'
        exit 1
    fi

    # 배포 전 모습: 이미 꺼졌거나 꺼졌다 켜지기를 되풀이하던 컨테이너, 열리지 않던 웹은 이번 배포 탓으로 보지 않음
    WATCH=$(for s in $SERVICES; do
        [ "$(dk inspect -f '{{.State.Status}} {{.RestartCount}}' "$s" 2>/dev/null)" != 'running 0' ] || echo "$s"
    done)
    BEFORE=$(stamps)
    was_up=''
    for i in 1 2 3; do
        if web_ok; then was_up=1; break; fi
        sleep "$UP_EVERY"
    done

    before=$(git rev-parse HEAD)
    git fetch --quiet origin "$BRANCH"
    git merge --ff-only --quiet "origin/$BRANCH"
    after=$(git rev-parse HEAD)

    if [ "$before" = "$after" ]; then
        if [ -z "$1" ]; then
            echo "[업데이트] 이미 최신입니다 ($(git log -1 --format='%h %s')). 재시작하지 않음 (강제로 하려면 restart)"
            exit 0
        fi
        echo "[업데이트] 새 커밋 없음 ($(git log -1 --format='%h %s'))"
    else
        echo '[업데이트] 받은 커밋:'
        git log --format='  %h %s' "$before..$after"
    fi
    # 받은 뒤의 배포 스크립트로 재시작(필요하면 재빌드). 받은 커밋에서 바뀐 파일을 넘겨, 바뀐 코드를 쓰는 컨테이너만 재시작하게 함
    # (새 커밋 없이 restart로 부른 경우는 넘기지 않음 → 모두 재시작)
    if [ "$before" != "$after" ]; then
        CHANGED_FILES=$(git diff --name-only "$before" "$after")
        export CHANGED_FILES
    fi
    failed=0
    sh deploy/deploy_remote.sh "$1" || failed=$?
    if ! wait_up; then
        echo "[확인 실패] 배포했지만 정상이 아닙니다: $WHY"
        undo
    fi
    # 재시작 명령은 실패했지만 웹과 컨테이너는 멀쩡함: 되돌리지 않고 실패로 끝내 다음에 다시 시도
    [ "$failed" = 0 ] || exit "$failed"
    echo '[확인] 웹이 답하고 컨테이너가 모두 켜져 있습니다.'
    rm -f .bad_commit
    # 배포가 끝까지 된 커밋을 남겨, 자동 배포(auto_update.sh)가 같은 커밋을 다시 배포하지 않게 함
    git rev-parse HEAD > .deployed_commit
}

dk() { sudo -n /usr/local/bin/docker "$@"; }

# 지켜보는 컨테이너마다 상태와 켜진 시각 한 줄 (꺼졌다 켜지면 시각이 바뀜)
stamps() {
    for s in $WATCH; do
        echo "$s $(dk inspect -f '{{.State.Status}} {{.State.StartedAt}}' "$s" 2>/dev/null || true)"
    done
}

# 로그인 없이 부를 수 있고 DB까지 읽는 주소 (이 아이디를 쓰는 사람이 있는지 묻기)
web_ok() {
    curl -fsS -m 20 -H 'Content-Type: application/json' -d '{"action":"check","login_id":"deploycheck"}' "$WEB_CHECK" 2>/dev/null \
        | grep -q '"success": *true'
}

# 배포가 정상이 될 때까지 기다림. 끝내 아니면 1이고 이유는 WHY
wait_up() {
    began=$(date +%s)
    since=$began
    seen=$(stamps)
    moved=0
    while :; do
        now=$(date +%s)
        cur=$(stamps)
        if [ "$cur" != "$seen" ]; then
            seen=$cur
            since=$now
            moved=$((moved + 1))
        fi
        WHY=''
        for s in $WATCH; do
            # 이번 배포에서 없앤 컨테이너는 보지 않음
            grep -q "container_name: $s *\$" docker-compose.yml 2>/dev/null || continue
            echo "$cur" | grep -q "^$s running " || WHY="$WHY $s 꺼짐."
        done
        web_ok || WHY="$WHY 웹이 답하지 않음."
        if [ -z "$WHY" ]; then
            # 다시 켜진 것이 없으면 더 지켜볼 것도 없음
            if [ "$cur" = "$BEFORE" ] || [ $((now - since)) -ge "$UP_STEADY" ]; then return 0; fi
        fi
        if [ "$moved" -ge 3 ]; then
            WHY="컨테이너가 꺼졌다 켜지기를 되풀이함.$WHY"
            return 1
        fi
        if [ $((now - began)) -ge "$UP_WAIT" ]; then
            WHY="${WHY:-컨테이너가 자리 잡지 못함.} (${UP_WAIT}초 기다림)"
            return 1
        fi
        sleep "$UP_EVERY"
    done
}

# 마지막으로 잘 돌던 커밋으로 되돌리고 끝냄 (종료 코드 9). 되돌릴 곳이 없으면 그대로 두고 8
undo() {
    good=$(cat .deployed_commit 2>/dev/null || true)
    what=$(git log -1 --format='%h %s' "$after")
    why=$WHY
    if [ -z "$was_up" ] || [ -z "$good" ] || [ "$good" = "$after" ] || ! git merge-base --is-ancestor "$good" "$after" 2>/dev/null; then
        echo '[되돌리기] 되돌릴 버전이 없거나 배포 전에도 웹이 열리지 않아 그대로 둡니다.'
        exit 8
    fi
    echo "$after" > .bad_commit
    git reset --hard --quiet "$good"
    echo "[되돌리기] 잘 돌던 버전으로: $(git log -1 --format='%h %s')"
    CHANGED_FILES=$(git diff --name-only "$after" "$good")
    export CHANGED_FILES
    BEFORE=''
    sh deploy/deploy_remote.sh '' || true
    if wait_up; then
        echo '[되돌리기] 끝. 웹이 답하고 컨테이너가 모두 켜져 있습니다.'
        tell "↩️ 새 버전이 정상으로 켜지지 않아 이전 버전으로 되돌렸어요. 지금 사이트는 잘 열려요.

문제의 커밋: $what
이유: $why
고친 커밋을 main에 올리면 다시 배포해요."
    else
        echo "[되돌리기] 되돌렸지만 아직 정상이 아닙니다: $WHY"
        tell "🚨 새 버전을 이전 버전으로 되돌렸지만 아직 정상이 아니에요. NAS를 확인해 주세요.

문제의 커밋: $what
이유: $WHY"
    fi
    exit 9
}

# 텔레그램으로 알림. 못 보내도 배포 결과에는 영향 없음
tell() {
    sh deploy/notify.sh "$1" || true
}

take_lock() {
    LOCK="$PWD/.auto_update.lock"
    # auto_update.sh가 부른 경우: 그쪽이 이미 잡은 잠금 안에서 도는 것이므로 그대로 진행 (푸는 것도 그쪽이 함)
    if [ -n "$DEPLOY_LOCK_PID" ] && [ "$(cat "$LOCK/pid" 2>/dev/null)" = "$DEPLOY_LOCK_PID" ]; then
        return 0
    fi
    waited=0
    told=''
    gone=''
    while ! mkdir "$LOCK" 2>/dev/null; do
        pid=$(cat "$LOCK/pid" 2>/dev/null || true)
        if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
            gone=''
            if [ -z "$told" ]; then
                echo '[대기] 다른 배포(NAS 자동 배포 등)가 도는 중이라 끝나면 이어서 합니다. (그만두려면 Ctrl+C)'
                told=1
            fi
        elif [ "$gone" = "pid=$pid" ]; then
            # 주인이 이미 끝난 잠금(전원 꺼짐 등). 막 만들어져 아직 번호를 안 쓴 잠금일 수 있어 두 번 확인한 뒤에 치움
            rm -rf "$LOCK"
            gone=''
        else
            gone="pid=$pid"
        fi
        if [ "$waited" -ge "$LOCK_WAIT" ]; then
            echo "[오류] $((LOCK_WAIT / 60))분을 기다려도 다른 배포가 끝나지 않아 배포하지 않았습니다. NAS의 auto_update.log를 확인해 주세요."
            exit 1
        fi
        sleep 2
        waited=$((waited + 2))
    done
    echo $$ > "$LOCK/pid"
    trap 'rm -rf "$LOCK"' EXIT
    trap 'exit 1' HUP INT TERM
}

main "$@"
