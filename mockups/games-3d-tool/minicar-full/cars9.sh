export B="/c/Program Files/Blender Foundation/Blender 5.3/blender.exe"
echo ${*:-red blue yellow green police ice fire gold} | tr ' ' '\n' | xargs -P 4 -I{} bash -c '"$B" -b --factory-startup --python-exit-code 3 -P form9.py -- mend/web/r_{}.glb form9/r_{} 2>&1 | grep -E "^form|^bump|Error|line "'
