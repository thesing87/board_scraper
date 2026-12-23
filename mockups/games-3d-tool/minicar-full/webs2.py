"""미니카 모델을 만들어지는 대로 가볍게 (줄이는 코드는 잠수정 것을 씀)"""
H2 = __import__('os').path.dirname(__import__('os').path.abspath(__file__)).replace('\\', '/')
s = open(H2 + '/../art_submarine/webs.py', encoding='utf-8').read()
a, b = s.index('FACES = '), s.index('names = ')
s = s[:a] + """FACES = dict(red=3500, blue=3500, yellow=3500, green=3500, cat=2200, teddy=2200, duck=1200, mug=900, police=3600, ice=4200, fire=5200, gold=4000, milk=500, lemon=500, pot=2000, engine=3000, wagon=2200, dino=2200, rocket=1500, soap=400, bottle=900, basket=2600)
FLAT, HAND, BALL = set(), set(), {}
NOTURN = {'cat', 'teddy', 'duck', 'mug', 'lemon', 'pot', 'dino', 'rocket', 'bottle', 'basket'}
SIDE = dict(police=1024, ice=1024, fire=1024, gold=1024, red=1024, blue=1024, yellow=1024, green=1024)
names = __import__('sys').argv[1:]
""" + s[s.index('left = '):].replace("H + '/web.py'", "H + '/../art_submarine/web.py'")
s = s.replace("q=88,", "q=88, voxel=.008 if k == 'basket' else 0,")
exec(compile(s.replace('import json, os', f'__file__ = {__file__!r}\nimport json, os', 1), 'webs', 'exec'))
