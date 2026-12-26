#!/bin/sh
# NAS 자동 배포: 시놀로지 작업 스케줄러가 몇 분마다 실행해, GitHub main이 바뀌었을 때만 update.sh로 배포
#   sh /volume2/docker/fmkorea-scraper/deploy/auto_update.sh
# 처음 한 번 설정 (이 파일이 NAS에 받아진 뒤, DSM 제어판 > 작업 스케줄러):
#   생성 > 예약된 작업 > 사용자 정의 스크립트 / 사용자: NAS에 ssh로 접속하는 계정 (root 아님)
#   일정: 매일, 빈도 5분마다 (첫 실행 00:00, 마지막 실행 23:55)
#   작업 설정의 사용자 정의 스크립트: sh /volume2/docker/fmkorea-scraper/deploy/auto_update.sh
# - 바뀐 게 없으면 아무것도 하지 않고 로그도 남기지 않음 (GitHub에 확인만 하므로 몇 초)
# - 재시작·재빌드 판단은 PC의 deploy.ps1과 똑같이 update.sh·deploy_remote.sh가 함
# - NAS가 이미 쓰는 읽기 전용 deploy key(setup_nas_git.sh)로 받기만 하므로 새 비밀값·열리는 포트 없음
# - 기록: 프로젝트 폴더의 auto_update.log (배포·오류 때만, 1MB가 넘으면 auto_update.log.1로 넘김)
# - 앞 실행이나 PC에서 한 배포(update.sh)가 아직 도는 중(재빌드는 10분 이상)이면 이번 실행은 건너뜀
# - 배포가 실패하면 같은 커밋은 1시간 뒤에 다시 시도 (깨진 배포·재빌드를 5분마다 되풀이하지 않게).
#   실패하면 종료 코드 1이라, 작업 스케줄러의 '비정상 종료 시에만 메일 보내기'를 켜 두면 메일로 알 수 있음
# - 배포한 뒤 웹이 열리지 않거나 컨테이너가 자꾸 꺼지면 update.sh가 이전 버전으로 되돌리고 텔레그램으로 알림.
#   그 커밋(.bad_commit)은 다시 받지 않고, 고친 커밋이 main에 오면 이어서 배포함
# - 하루 한 번 DB·사진·노래를 다른 디스크에 복사 (backup_nas.sh, compose.env에 NAS_BACKUP_DIR이 있을 때만).
#   실패하면 1시간 뒤 다시 하고, 하루에 한 번만 기록하고 텔레그램으로 알림
# - 작업 스케줄러에서는 root가 아니라 PC가 ssh로 접속하는 그 계정으로 실행해야 함
#   (GitHub 키가 그 계정 홈에 있고, 비밀번호 없는 sudo도 그 계정에 등록됨: setup_nas_sudo.ps1)
# - YeYe홈 앱(APK): GitHub이 main의 앱 코드로 빌드해 둔 결과물(.github/workflows/android-apk.yml)이 서버 것보다
#   새 버전이면 받아서 원래 키 서명을 확인하고 올림 (deploy/app_apk.py fetch). 프로젝트 폴더에 .apk_token이 있을 때만.
#   .apk_token: 이 저장소의 Actions 읽기 권한만 준 GitHub 토큰 한 줄 (git에 안 올라감, chmod 600).
#   못 받으면 같은 이유는 한 번만 기록. 앱은 예전처럼 PC의 deploy.ps1이나 웹에서 올려도 됨
BRANCH=main
RETRY_AFTER=3600   # 실패한 같은 커밋을 다시 시도하기까지 기다리는 초

# git pull이 이 파일 자체를 바꿀 수 있으므로, 전체를 함수로 읽어 들인 뒤 마지막 줄에서 실행
main() {
    PROJECT=$(cd "$(dirname "$0")/.." && pwd) || exit 1
    cd "$PROJECT" || exit 1
    LOG="$PROJECT/auto_update.log"
    LOCK="$PROJECT/.auto_update.lock"
    FAILED="$PROJECT/.auto_update_failed"
    # 작업 스케줄러는 PATH가 짧을 수 있어 docker·git이 있는 곳을 뒤에 덧붙임
    PATH="$PATH:/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin"
    export PATH

    if [ "$(id -u)" = "0" ]; then
        log '[오류] root로 실행되었습니다. 작업 스케줄러의 사용자를 NAS에 ssh로 접속하는 계정으로 바꿔 주세요.'
        exit 1
    fi
    # 작업 스케줄러가 HOME을 비워 두면 GitHub 키(~/.ssh)를 못 찾으므로 계정의 홈을 직접 찾음
    if [ ! -f "$HOME/.ssh/config" ]; then
        home=$(awk -F: -v u="$(id -un)" '$1 == u { print $6 }' /etc/passwd)
        if [ -n "$home" ]; then HOME=$home; export HOME; fi
    fi

    # 겹침 방지: 잠금 폴더를 만든 실행만 진행. 남은 잠금의 주인이 이미 끝났으면(전원 꺼짐 등) 치우고 진행
    if ! mkdir "$LOCK" 2>/dev/null; then
        pid=$(cat "$LOCK/pid" 2>/dev/null)
        # 막 만들어져 아직 번호를 안 쓴 잠금일 수 있으므로 잠깐 뒤 다시 확인
        if [ -z "$pid" ]; then sleep 2; pid=$(cat "$LOCK/pid" 2>/dev/null); fi
        if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
            exit 0
        fi
        rm -rf "$LOCK"
        mkdir "$LOCK" 2>/dev/null || exit 0
    fi
    echo $$ > "$LOCK/pid"
    # update.sh도 같은 잠금을 쓰므로, 여기서 부른 것임을 알려 자기 자신을 기다리지 않게 함
    DEPLOY_LOCK_PID=$$
    export DEPLOY_LOCK_PID
    trap 'rm -rf "$LOCK"' EXIT
    trap 'exit 1' HUP INT TERM

    if [ ! -d .git ]; then
        log '[오류] 프로젝트 폴더가 git 저장소가 아닙니다. PC에서 deploy\setup_nas_git.ps1을 먼저 실행해 주세요.'
        exit 1
    fi

    # 비밀번호를 물어야 하는 상황이면 기다리지 않고 바로 실패하게 함
    GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=20'
    export GIT_SSH_COMMAND
    if ! out=$(limit 120 git fetch --quiet origin "$BRANCH" 2>&1); then
        # 인터넷이 잠깐 끊긴 경우가 대부분이라 기록만 하고 다음 실행에 다시 확인 (메일이 5분마다 오지 않게 정상 종료)
        log "[확인 실패] GitHub에서 main을 확인하지 못했습니다: $(echo "$out" | tail -n 1)"
        exit 0
    fi
    remote=$(git rev-parse "origin/$BRANCH")
    head=$(git rev-parse HEAD)
    deployed=$(cat .deployed_commit 2>/dev/null)
    # 처음 실행: 지금 코드가 이미 main과 같으면 PC에서 배포한 상태로 보고 기준만 남김
    if [ -z "$deployed" ] && [ "$head" = "$remote" ]; then
        echo "$head" > .deployed_commit
        deployed=$head
    fi
    if [ "$remote" = "$head" ] && [ "$remote" = "$deployed" ]; then
        rm -f "$FAILED"
        chores
        exit 0
    fi

    # 배포했다가 되돌린 커밋이면 새 커밋이 올 때까지 다시 받지 않음
    if [ "$(cat .bad_commit 2>/dev/null)" = "$remote" ]; then
        chores
        exit 0
    fi

    # 같은 커밋 배포가 얼마 전에 실패했으면 조용히 기다림
    if [ -f "$FAILED" ]; then
        read -r failed_commit failed_at < "$FAILED"
        now=$(date +%s)
        if [ "$failed_commit" = "$remote" ] && [ $((now - ${failed_at:-0})) -lt "$RETRY_AFTER" ]; then
            chores
            exit 0
        fi
    fi

    rotate
    if [ "$remote" != "$head" ]; then
        arg=''
        what="새 커밋 $(git log -1 --format='%h %s' "origin/$BRANCH")"
    else
        # 코드는 이미 받았는데 지난 배포가 중간에 실패한 경우: 받을 것이 없으니 재시작(필요하면 재빌드)만 다시
        arg='restart'
        what="지난 배포가 끝나지 않아 다시 배포 $(git log -1 --format='%h %s')"
    fi
    log "[자동 배포] $what"

    if ! sudo -n /usr/local/bin/docker-compose version >/dev/null 2>&1; then
        log '[오류] 비밀번호 없는 sudo가 설정되지 않아 배포하지 못했습니다. PC에서 deploy\setup_nas_sudo.ps1을 한 번 실행해 주세요.'
        echo "$remote $(date +%s)" > "$FAILED"
        exit 1
    fi

    # 재빌드는 10분 이상 걸리므로 넉넉히 2시간까지 기다림 (그 이상 멈춰 있으면 끊고 실패로 기록)
    code=0
    limit 7200 sh deploy/update.sh $arg >> "$LOG" 2>&1 || code=$?
    if [ "$code" = 0 ]; then
        git rev-parse HEAD > .deployed_commit
        rm -f "$FAILED"
        log "[자동 배포] 끝 ($(git log -1 --format='%h'))"
        chores
    elif [ "$code" = 9 ]; then
        # 알림은 update.sh가 보냄
        rm -f "$FAILED"
        log "[자동 배포] 새 버전이 정상이 아니어서 $(git log -1 --format='%h')로 되돌렸습니다. 새 커밋이 오면 다시 배포합니다."
        exit 1
    else
        # 같은 커밋이 1시간마다 다시 실패해도 알림은 처음 한 번만
        if [ "$(cut -d' ' -f1 "$FAILED" 2>/dev/null)" != "$remote" ]; then
            said='배포하지 못했어요'
            [ "$code" != 8 ] || said='배포한 뒤 사이트가 정상이 아닌데 되돌릴 버전이 없어 그대로 뒀어요'
            sh deploy/notify.sh "⚠️ $said: $what

$((RETRY_AFTER / 60))분 뒤에 다시 해 봐요. NAS의 auto_update.log에 이유가 있어요."
        fi
        echo "$remote $(date +%s)" > "$FAILED"
        log "[자동 배포] 실패. 위 기록을 확인해 주세요. 같은 커밋은 $((RETRY_AFTER / 60))분 뒤에 다시 시도합니다."
        exit 1
    fi
}

# 배포와 관계없이 매번 하는 일. 배포 결과(종료 코드)에는 영향 없음
chores() {
    apk_check
    backup_check
}

# 하루 한 번 다른 디스크에 백업 (이미 했거나 꺼 두었으면 backup_nas.sh가 아무 말 없이 끝남)
backup_check() {
    state="$PROJECT/.nas_backup_failed"
    day=''
    if [ -f "$state" ]; then
        read -r day at < "$state"
        [ $(($(date +%s) - ${at:-0})) -ge "$RETRY_AFTER" ] || return 0
    fi
    if out=$(limit 3600 nice -n 19 sh deploy/backup_nas.sh 2>&1); then
        rm -f "$state"
        [ -z "$out" ] || log "[백업] $out"
        return 0
    fi
    today=$(date +%Y%m%d)
    if [ "$day" != "$today" ]; then
        log "[백업] 실패: ${out:-이유를 알 수 없음}"
        sh deploy/notify.sh "⚠️ 다른 디스크에 백업하지 못했어요. $((RETRY_AFTER / 60))분마다 다시 해 봐요.

이유: $(echo "$out" | tail -n 1)"
    fi
    echo "$today $(date +%s)" > "$state"
    return 0
}

# YeYe홈 앱: GitHub이 빌드한 새 버전이 있으면 웹 컨테이너 안에서 받아 올림. 배포 결과(종료 코드)에는 영향 없음
apk_check() {
    token="$PROJECT/.apk_token"
    state="$PROJECT/.auto_update_apk"
    [ -f "$token" ] || return 0
    out=$(limit 600 sudo -n /usr/local/bin/docker exec -i fmkorea-web python /app/deploy/app_apk.py fetch < "$token" 2>&1 | tail -n 1)
    case "$out" in
        *'"ok": true'*)
            log "[앱] 새 버전을 올렸습니다: $out"
            rm -f "$state"
            ;;
        *'"skip"'*)
            rm -f "$state"
            ;;
        *)
            # 토큰 만료 등은 고칠 때까지 5분마다 같으므로 바뀔 때만 기록
            if [ "$out" != "$(cat "$state" 2>/dev/null)" ]; then
                log "[앱] GitHub의 새 앱을 받지 못했습니다: ${out:-답 없음}"
                printf '%s\n' "$out" > "$state"
            fi
            ;;
    esac
    return 0
}

log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"
}

rotate() {
    if [ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 1048576 ]; then
        mv -f "$LOG" "$LOG.1"
    fi
}

# timeout 명령이 있으면 시간 제한을 걸고, 없으면 그냥 실행
limit() {
    secs=$1; shift
    if command -v timeout >/dev/null 2>&1; then
        timeout "$secs" "$@"
    else
        "$@"
    fi
}

main "$@"
