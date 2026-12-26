#!/bin/sh
# 하루 한 번 DB·사진·노래를 다른 디스크에 복사. auto_update.sh가 5분마다 부르고, 직접 실행해도 됨
#   sh /volume2/docker/fmkorea-scraper/deploy/backup_nas.sh
# NAS의 두 볼륨은 디스크가 하나씩이라(이중화 없음) /volume2가 고장 나면 원본과 output/backups가 함께 사라짐
# - 어디에: compose.env의 NAS_BACKUP_DIR (비었으면 하지 않음). 날짜마다 폴더 하나(20261227), 최근 14일치.
#   바뀌지 않은 사진·노래는 전날 것과 같은 파일을 가리켜(하드링크) 자리를 더 쓰지 않음. 하루에 느는 것은 DB 크기만큼
# - 무엇을: 수집기가 밤 12시 지나 만든 오늘의 DB 백업(output/backups/board-날짜.db. 쓰는 중인 board.db는 직접 열지 않음),
#   가계부 사진, 메모 사진, 노래 자료(음정·가사 등), 노래 녹음 폴더(KARAOKE_MUSIC_HOST_DIR)
# - 넣지 않는 것: .env(비밀값), 모은 글의 그림, 로컬 AI가 만든 파일, 변환한 영상, 손님 게임 기록
# - 만드는 동안은 .part-날짜 폴더에 쓰고, DB가 열리는지 확인한 뒤 이름을 바꿈 → 날짜 폴더가 있으면 끝까지 된 것
# - 이미 했거나 아직 오늘 DB 백업이 없으면 아무 말 없이 끝남. 아침 6시까지도 없으면 실패
# - 되살리기: 컨테이너를 모두 멈추고 board.db를 output/board.db로 복사(board.db-wal·board.db-shm은 지움), 사진·노래 폴더도
#   제자리로 복사한 뒤 output의 주인을 1200:1201로 되돌리고 다시 켬
KEEP=${NAS_BACKUP_KEEP:-14}

main() {
    cd "$(dirname "$0")/.." || exit 1
    umask 077
    dest=$(conf NAS_BACKUP_DIR)
    [ -n "$dest" ] || exit 0
    today=$(date +%Y%m%d)
    [ ! -d "$dest/$today" ] || exit 0
    [ -d "$dest" ] || fail "백업 폴더($dest)가 없음"
    db="output/backups/board-$today.db"
    if [ ! -f "$db" ]; then
        [ "$(date +%H)" -ge "${NAS_BACKUP_BY:-6}" ] || exit 0
        fail "오늘 DB 백업($db)이 아직 만들어지지 않음"
    fi

    last=$(days | tail -n 1)
    rm -rf "$dest"/.part-*
    part="$dest/.part-$today"
    mkdir "$part" || fail "백업 폴더에 쓸 수 없음"
    cp "$db" "$part/board.db" || fail "DB를 복사하지 못함"
    entries=$(check_db "$part/board.db") || fail "복사한 DB가 열리지 않음: $entries"
    copy output/ledger_photos ledger_photos
    copy output/memo_photos memo_photos
    copy output/karaoke karaoke
    songs=$(conf KARAOKE_MUSIC_HOST_DIR)
    [ -z "$songs" ] || copy "$songs" songs
    files=$(find "$part" -type f | wc -l)
    mv "$part" "$dest/$today" || fail "마지막 이름 바꾸기를 하지 못함"

    # 오래된 것 지우기: 이 스크립트가 만든 날짜 폴더만
    days | sort -r | tail -n +$((KEEP + 1)) | while read -r day; do rm -rf "${dest:?}/$day"; done
    echo "$dest/$today 끝 (가계부 기록 ${entries}건, 파일 $((files))개, $(days | wc -l | tr -d ' ')일치 보관)"
}

conf() { sed -n "s/^$1=//p" compose.env 2>/dev/null | tail -n 1 | tr -d '\r'; }

days() { ls "$dest" | grep -xE '[0-9]{8}' | sort; }

fail() {
    echo "$1"
    exit 1
}

# 폴더 하나를 복사. 전날 백업과 같은 파일은 하드링크로. 전날에는 있던 폴더가 사라졌으면 실패
copy() {
    if [ ! -d "$1" ]; then
        if [ -n "$last" ] && [ -d "$dest/$last/$2" ]; then fail "어제까지 있던 $1 폴더가 없음"; fi
        return 0
    fi
    if [ -n "$last" ] && [ -d "$dest/$last/$2" ]; then
        rsync -rlt --exclude=@eaDir --link-dest="$dest/$last/$2" "$1/" "$part/$2/"
    else
        rsync -rlt --exclude=@eaDir "$1/" "$part/$2/"
    fi
    code=$?
    # 24: 복사하는 사이 지워진 파일이 있음 (정상)
    [ "$code" = 0 ] || [ "$code" = 24 ] || fail "$1 복사 실패 (rsync $code)"
}

# 깨지지 않았는지 보고 가계부 기록 수를 알려 줌. immutable: 곁에 -wal·-shm 파일을 만들지 않음
check_db() {
    python3 - "$1" 2>&1 <<'PY'
import sqlite3, sys
from urllib.parse import quote
conn = sqlite3.connect('file:' + quote(sys.argv[1]) + '?mode=ro&immutable=1', uri=True)
state = conn.execute('PRAGMA quick_check(1)').fetchone()[0]
if state != 'ok':
    sys.exit(state)
print(conn.execute('SELECT COUNT(*) FROM ledger_entries').fetchone()[0])
PY
}

main "$@"
