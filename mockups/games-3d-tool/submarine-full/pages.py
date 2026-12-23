"""키우기·잠수정·도감·순위·목록 화면 찍기"""
from g import *
from g import storage
_db = storage._db
size(390, 780); rich(99999, 4, hull=8, air=6, bag=6, engine=3)
with _db() as c, c:
    c.execute('UPDATE submarine_saves SET subs=?, sub=?, found=?', (json.dumps({'manta': 1, 'whale': 1, 'brass': 1}), 'brass', json.dumps({k: [2, 60] for k in ['clown', 'tang', 'puffer', 'vase', 'chest', 'mask', 'turtle', 'octo', 'seahorse', 'mola', 'bust', 'crown', 'whale', 'firefly', 'angler', 'nautilus', 'geode', 'heart', 'gsquid', 'isopod', 'dumbo', 'gulper', 'clam', 'star', 'levi']})))
names = []
for sub in ['manta', 'whale', 'brass']:

    with _db() as c, c: c.execute('UPDATE submarine_saves SET sub=?', (sub,))
    open_game(); shot('p_' + sub); names.append('p_' + sub)
for p in ['shop', 'subs', 'book', 'rank']:
    js('submarine.open(arguments[0])', p); time.sleep(.5); shot('p_' + p); names.append('p_' + p)
d.get(BASE + '/games/'); time.sleep(1); js('scrollTo(0, 9999)'); time.sleep(.3); shot('p_list'); names.append('p_list')
print([l for l in logs() if 'vibrate' not in l]); d.quit()
import subprocess; subprocess.run([ROOT + '/output/art_tool/venv/Scripts/python.exe', 'mos.py', 'sp.jpg', '760', *names]); os._exit(0)
