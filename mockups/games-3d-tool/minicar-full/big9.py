"""게임에 들어 있는 모델을 크게: big9.py <나올 이름> <게임/이름>... → g_<이름>.png. 한 줄에 사물 둘, 저마다 색을 뺀 모습 셋 + 색을 입힌 모습 셋. ROOT9=폴더 를 주면 그 폴더의 것. CLAY9=1이면 색 없이 전/후, CMP9=1이면 색 있이 전/후"""
import re
src = open('cmp8.py', encoding='utf-8').read()
src = src.replace("data = [[pack(f, ROOT + '/output/art_minicar/before7' if os.path.isdir(HERE + '/before7') else ROOT + '/app/static'), pack(f, HERE + '/form/game')] for f in LIST]", "R9 = os.environ.get('ROOT9', ROOT + '/app/static'); data = [[dict(pack(f, HERE + '/before9'), clay=1), dict(pack(f, HERE + '/form/game'), clay=1)] if os.environ.get('CLAY9') else [pack(f, HERE + '/before9'), pack(f, HERE + '/form/game')] if os.environ.get('CMP9') else [dict(pack(f, R9), clay=1), pack(f, R9)] for f in LIST]")
assert 'clay=1' in src
src = src.replace('* 160', '* 240').replace('cw = 160, ch = 160', 'cw = 240, ch = 240').replace('W, H = 1920', 'W, H = 2880').replace('i % 2 * 960', 'i % 2 * 1440').replace('[480, 960, 1440]', '[720, 1440, 2160]').replace('x === 960', 'x === 1440')
src = src.replace("const { o, map, bump, car } = data[k][row]", "const { o, map, bump, car, clay } = data[k][row]").replace("map: await tx(map, 1)", "map: clay ? null : await tx(map, 1), color: clay ? '#b9b4ab' : '#ffffff'")
exec(compile(src, 'big9', 'exec'))
