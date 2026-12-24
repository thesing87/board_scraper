# run6.sh <폴더/이름>...: 겉면 다시 펼치기(세 개씩 함께) → 여섯 방향 그림을 그려 입히기
B="/c/Program Files/Blender Foundation/Blender 5.3/blender.exe"
one() { f=${1%/*}; k=${1#*/}; [ -f form/$k.glb ] || timeout 200 "$B" -b --factory-startup --python-exit-code 3 -P form6.py -- "../$f/web/$k.glb" "form/$k" 2>&1 | grep -E "^form|Error" | grep -v "form 끝"; }
n=0; for x in "$@"; do one "$x" & n=$((n+1)); [ $((n%3)) = 0 ] && wait; done; wait
PYTHONUTF8=1 ../art_tool/venv/Scripts/python.exe -X utf8 paint6.py "$@"
