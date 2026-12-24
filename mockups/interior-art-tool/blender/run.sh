# run.sh <일 폴더> 파일:이름 ... : 셋씩 동시에 빚고 구움
W="$1"; shift; B="/c/Program Files/Blender Foundation/Blender 5.3/blender.exe"
for a in "$@"; do ( n=${a#*:}; timeout 280 "$B" -b --factory-startup --python-exit-code 3 -P ${a%%:*}.py -- $n "$W/$n" > "$W/$n.log" 2>&1 || echo "실패 $n"; grep -E "\[kit\].*(끝|천)|Error|line [0-9]" "$W/$n.log" | sed "s/^/$n /" | tail -12 ) & done; wait
