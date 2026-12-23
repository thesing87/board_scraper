"""앱에서 쓰는 재질 그림만 골라 크기를 맞춰 나올 폴더에 담음: lay.py <나올 폴더>"""
import os, shutil, sys
from PIL import Image
H = os.path.dirname(os.path.abspath(__file__)); O = sys.argv[1]; os.makedirs(O, exist_ok=True)
SIZE = {'cloth': (512, 82), 'cloth_n': (512, 84), 'grass': (1024, 70), 'rug': (None, 78), 'rug_n': (None, 78)}
for n in 'wood wood_n cloth cloth_n wall wall_n stone bath bath_n rug rug_n floor_oak floor_oak_n floor_light floor_light_n floor_tile floor_tile_n grass wicker wicker_n books tv leaf spray f_washer f_dryer f_acstand'.split():
    if n in SIZE:
        im = Image.open(f'{H}/tex/{n}.webp').convert('RGB'); k, q = SIZE[n]
        (im.resize((k, k), Image.LANCZOS) if k and im.width != k else im).save(f'{O}/{n}.webp', quality=q, method=6)
    else: shutil.copyfile(f'{H}/tex/{n}.webp', f'{O}/{n}.webp')
shutil.copyfile(f'{H}/tex/books.json', f'{O}/books.json')
im = Image.open(f'{H}/tex/pano.webp').convert('RGB'); im.save(f'{O}/pano.webp', quality=78, method=6); im.resize((2048, 1024), Image.LANCZOS).save(f'{O}/pano_s.webp', quality=80, method=6)
print(len(os.listdir(O)), '개', round(sum(os.path.getsize(f'{O}/{f}') for f in os.listdir(O)) / 1048576, 2), 'MB')
