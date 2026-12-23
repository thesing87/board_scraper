# 만들어지는 대로 하나씩 웹용으로 줄임: webs.sh <일 폴더> 이름:면수...
W="$1"; shift; B="/c/Program Files/Blender Foundation/Blender 5.3/blender.exe"; H=E:/git/board_scraper/output/art_interior
for a in "$@"; do n=${a%%:*}; f=${a#*:}; [ -f web/$n.json ] && continue
  for i in $(seq 900); do [ -f glb/$n.glb ] && break; sleep 1; done; sleep 1
  up=true; tn=true; case $n in *plant*|*tree*|*lamp*) tn=false;; q_shirt|q_coat|q_knit) up=false; tn=false;; esac
  timeout 200 "$B" -b --factory-startup --python-exit-code 3 -P web.py -- "$W/$n" "{\"src\":\"$H/glb/$n.glb\",\"out\":\"$H/web/$n.glb\",\"faces\":$f,\"side\":1024,\"upright\":$up,\"turn\":$tn,\"views\":\"$H/web/$n\"}" > "$W/$n.log" 2>&1 && grep "tidy.*done" "$W/$n.log" | sed "s/^/$n /" || { echo "실패 $n"; tail -3 "$W/$n.log"; }
  rm -rf "$W/$n"
done
