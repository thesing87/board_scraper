"""앱의 가구 코드와 그림을 시안 폴더로 가져옴 (주소만 상대 주소로 바꿈): prep.py"""
import os, shutil
A = r'E:\git\board_scraper\app\static'; O = r'E:\git\board_scraper\mockups\games-minicar'
os.makedirs(O + '/lib', exist_ok=True); os.makedirs(O + '/interior', exist_ok=True)
for src, to in (('interior-furniture.js',) * 2, ('interior-art.js',) * 2, ('vendor/three/addons/loaders/GLTFLoader.js', 'GLTFLoader.js'), ('vendor/three/addons/geometries/RoundedBoxGeometry.js', 'RoundedBoxGeometry.js'), ('vendor/three/addons/utils/BufferGeometryUtils.js', 'BufferGeometryUtils.js'), ('vendor/three/addons/environments/RoomEnvironment.js', 'RoomEnvironment.js')):
    s = open(f'{A}/{src}', encoding='utf-8').read()
    for a, b in (("'/vendor/three/three.module.min.js'", "'../three.module.min.js'"), ("'../../three.module.min.js'", "'../three.module.min.js'"), ("'/vendor/three/addons/geometries/RoundedBoxGeometry.js'", "'./RoundedBoxGeometry.js'"), ("'/vendor/three/addons/loaders/GLTFLoader.js'", "'./GLTFLoader.js'"), ("'../utils/BufferGeometryUtils.js'", "'./BufferGeometryUtils.js'"), ("'/interior-art.js'", "'./interior-art.js'"), ('`/interior/${f}?v=${V}`', '`./interior/${f}`')):
        s = s.replace(a, b)
    open(f'{O}/lib/{to}', 'w', encoding='utf-8', newline='\n').write(s)
for f in 'models.json books.json books.webp sofa.glb sofa_c.webp sofa_m.webp sofa_n.webp chair.glb chair_c.webp chair_m.webp chair_n.webp plant.glb plant_c.webp plant_m.webp plant_n.webp wood.webp wood_n.webp cloth.webp cloth_n.webp wall.webp wall_n.webp floor_oak.webp floor_oak_n.webp rug.webp rug_n.webp tv.webp pano_s.webp'.split():
    shutil.copyfile(f'{A}/interior/{f}', f'{O}/interior/{f}')
print(sum(os.path.getsize(f'{O}/{d}/{f}') for d in ('lib', 'interior') for f in os.listdir(f'{O}/{d}')) // 1024, 'KB')
