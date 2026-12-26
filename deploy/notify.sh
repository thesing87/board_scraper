#!/bin/sh
# NAS의 배포·백업 스크립트가 텔레그램으로 알림을 보냄:  sh deploy/notify.sh "보낼 글"
# 텔레그램 설정은 컨테이너만 알고 있으므로 켜져 있는 컨테이너 안에서 보냄 (notify.py). 웹이 안 되면 수집기로.
# 못 보내도 늘 정상 종료: 부른 쪽의 결과를 바꾸지 않음
for name in fmkorea-web fmkorea-scraper; do
    if printf '%s' "$1" | sudo -n /usr/local/bin/docker exec -i "$name" timeout 60 python /app/deploy/notify.py >/dev/null 2>&1; then
        exit 0
    fi
done
exit 0
