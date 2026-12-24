# 자동차 다듬기: 거리 재기 → 겉면 뜨고 줄이기. cars.sh [이름...]
export B="/c/Program Files/Blender Foundation/Blender 5.3/blender.exe"; K="${*:-red blue yellow green police ice fire gold}"
echo $K | tr ' ' '\n' | xargs -P 3 -I{} bash -c '../art_tool/venv/Scripts/python.exe -X utf8 mend/field.py r_{} 2>&1 | tail -n 2 && "$B" -b --factory-startup --python-exit-code 3 -P mend/cars2.py -- r_{} 2>&1 | grep -E "^cars2|Error|line "'
