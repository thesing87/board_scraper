"""미니카 모델을 만들어지는 대로 가볍게 (줄이는 코드는 잠수정 것을 씀)"""
H2 = __import__('os').path.dirname(__import__('os').path.abspath(__file__)).replace('\\', '/')
s = open(H2 + '/../art_submarine/webs.py', encoding='utf-8').read()
a, b = s.index('FACES = '), s.index('names = ')
s = s[:a] + """FACES = dict(red=3500, blue=3500, yellow=3500, green=3500, cat=2200, teddy=2200, duck=1200, mug=900)
FLAT, HAND, BALL = set(), set(), {}
NOTURN = {'cat', 'teddy', 'duck', 'mug'}
SIDE = dict(red=1024, blue=1024, yellow=1024, green=1024)
names = [f'{s}_{k}' for k in FACES for s in 'rs' if (s, k) != ('s', 'mug')]
""" + s[s.index('left = '):].replace("H + '/web.py'", "H + '/../art_submarine/web.py'")
exec(compile(s.replace('import json, os', f'__file__ = {__file__!r}\nimport json, os', 1), 'webs', 'exec'))
