# 모든 사물의 겉면 다시 펼치기: 세 개씩 함께
B="/c/Program Files/Blender Foundation/Blender 5.3/blender.exe"; export B
for x in $(cat all.txt); do k=${x#*/}; [ -f form/$k.glb ] || echo $x; done | xargs -P 3 -I{} bash -c 'x={}; k=${x#*/}; timeout 280 "$B" -b --factory-startup --python-exit-code 3 -P form6.py -- "../${x%/*}/web/$k.glb" "form/$k" 2>&1 | grep -E "^form|Error" | grep -v "form 끝"'
echo 모두 끝
