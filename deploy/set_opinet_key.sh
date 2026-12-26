# set_opinet_key.ps1이 NAS로 보내 실행하는 부분: .env의 OPINET_API_KEY 줄만 바꾸고 웹서버 컨테이너만 새로 만듦.
# 맨 앞에 KEY='...' 줄을 붙여 표준 입력으로 받음 (명령줄에 두면 NAS의 프로세스 목록에 키가 보임). 마지막 줄이 결과 한 낱말
DIR=${DIR:-/volume2/docker/fmkorea-scraper}
COMPOSE=${COMPOSE:-sudo -n /usr/local/bin/docker-compose}
DOCKER=${DOCKER:-sudo -n /usr/local/bin/docker}
LOCK_WAIT=${LOCK_WAIT:-180}

main() {
    [ -n "$KEY" ] || { echo NO_KEY; return 1; }
    cd "$DIR" 2>/dev/null && [ -f .env ] && [ -w .env ] || { echo NO_ENV; return 1; }

    # 자동 배포와 동시에 컨테이너를 바꾸지 않게 같은 잠금을 씀 (auto_update.sh). 주인 없는 잠금은 자동 배포가 치움
    waited=0
    while ! mkdir .auto_update.lock 2>/dev/null; do
        [ "$waited" -lt "$LOCK_WAIT" ] || { echo BUSY; return 1; }
        sleep 3; waited=$((waited + 3))
    done
    echo $$ > .auto_update.lock/pid

    umask 077
    old=$(mktemp /tmp/opinet-env.XXXXXX) && new=$(mktemp /tmp/opinet-env.XXXXXX) || { rm -rf .auto_update.lock; echo NO_TMP; return 1; }
    trap 'rm -rf "$old" "$new" "$DIR/.auto_update.lock"' EXIT
    trap 'exit 1' HUP INT TERM

    cat .env > "$old" || { echo NO_ENV; return 1; }
    grep -v '^[[:space:]]*OPINET_API_KEY[[:space:]]*=' "$old" > "$new"
    [ $? -le 1 ] || { echo NO_TMP; return 1; }
    if [ -s "$new" ] && [ -n "$(tail -c 1 "$new")" ]; then echo >> "$new"; fi
    printf 'OPINET_API_KEY=%s\n' "$KEY" >> "$new" || { echo NO_TMP; return 1; }
    # 파일을 바꿔치지 않고 내용만 써서 주인과 권한을 그대로 둠. 다 못 쓰면 되돌림
    if ! cat "$new" > .env || ! cmp -s "$new" .env; then cat "$old" > .env; echo WRITE_FAILED; return 1; fi

    # .env는 컨테이너를 새로 만들어야 읽힘. 주유비는 웹서버만 쓰므로 하던 변환·음정 계산은 건드리지 않음
    $COMPOSE --env-file compose.env up -d --no-deps fmkorea-web </dev/null >&2 || { echo SAVED_ONLY; return 1; }
    for i in 1 2 3 4 5 6 7 8 9 10; do
        n=$($DOCKER exec fmkorea-web sh -c 'printf %s "$OPINET_API_KEY" | wc -c' </dev/null 2>/dev/null | tr -d '[:space:]')
        [ "$n" = "${#KEY}" ] && { echo OK; return 0; }
        sleep 2
    done
    echo NOT_LOADED
    return 1
}
main
exit $?
