"""지도 후보에 길의 뼈대와 자리를 얹어 봄: look_maps.py m1 [번호…] → see_sky_map.jpg. 눈금은 게임의 칸(그림의 두 점)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw
from roads import MAPS, smooth, GOAL, PADS, ICE, EYES
k, L = sys.argv[1], sys.argv[2:] or ['1', '2', '3']; W = Image.new('RGB', (len(L) * 640, 1387))
for n, i in enumerate(L):
    im = Image.open(f'out/sky/{k}_{i}.png').convert('RGB'); d = ImageDraw.Draw(im, 'RGBA')
    for Q in map(smooth, MAPS[k]['roads']): d.line(Q, fill=(230, 30, 60, 230), width=5)
    for x, y in EYES.get(k, []): d.ellipse([(x-90)*2, (y-90)*2, (x+90)*2, (y+90)*2], outline=(255, 170, 0, 255), width=5)
    for x, y, r in ICE.get(k, []): d.ellipse([(x-r)*2, (y-r)*2, (x+r)*2, (y+r)*2], fill=(0, 170, 255, 60))
    for a in range(0, 800, 100): d.line([(0, a*2), (768, a*2)], fill=(0, 0, 0, 60)); d.text((4, a*2+2), str(a), fill=(0, 0, 0, 255), font_size=26)
    for a in range(0, 384, 50): d.line([(a*2, 0), (a*2, 1664)], fill=(0, 0, 0, 40)); d.text((a*2+2, 4), str(a), fill=(0, 0, 0, 255), font_size=22)
    for j, (x, y, *v) in enumerate(PADS.get(k, [])): d.ellipse([x*2-46, y*2-30, x*2+46, y*2+30], outline=(20, 90, 200, 255) if not v else (160, 30, 200, 255), width=5); d.text((x*2-10, y*2-16), str(j), fill=(0, 0, 0, 255), font_size=30)
    W.paste(im.resize((640, 1387)), (n * 640, 0))
W.save('see_sky_map.jpg', quality=85)
