"""로컬 AI (app/localai.py)와 PC 관리 프로그램(pc_agent/agent.py)의 약속: 서명, 켜기, 맡기기, 결과 가져오기, 취소, 다시 시작한 뒤 이어 보기.
가짜 PC(fake_pc.py)를 쓰므로 AI나 이 PC의 전원은 건드리지 않음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import base64, json, socket, tempfile, time, urllib.error, urllib.request
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import accounts, claude_files, localai, localai_blender, storage
import fake_pc
from fake_pc import FakePC, KEY, JPG, PNG, SLEEP, agent

storage.init_db()
common.owner_login()
with storage._db() as conn:
    ME = conn.execute("SELECT id FROM ledger_users WHERE is_admin = 1").fetchone()['id']
accounts.signup('other1', '다른 사람', 'pw1234')
with storage._db() as conn:
    OTHER = conn.execute("SELECT id FROM ledger_users WHERE login_id = 'other1'").fetchone()['id']
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    PORT = s.getsockname()[1]
localai.WAKE_EVERY, localai.STATUS_CACHE = 0.05, 0


def refused(work, part):
    try:
        work()
    except localai.LocalAIError as e:
        assert part in str(e), str(e)
    else:
        raise AssertionError('거절해야 함: ' + part)


def done(got, state='done', seconds=8):
    m = localai.wait(ME, got['message_id'], seconds)
    assert m['state'] == state, m
    return m


def until(check, seconds=5):
    end = time.time() + seconds
    while not check():
        assert time.time() < end, '기다리다 끝남'
        time.sleep(0.02)


# ---- 짝짓기 전
assert localai.status() == {'paired': False, 'pc': 'off'}
refused(lambda: localai.ask(ME, 'chat', '안녕'), '연결하지 않았어요')
refused(lambda: localai.pair({'host': '127.0.0.1', 'port': PORT, 'mac': '12', 'key': KEY}), '짝짓기')
refused(lambda: localai.pair({'host': '127.0.0.1', 'port': PORT, 'mac': 'AA-BB-CC-00-11-22', 'key': 'short'}), '짝짓기')
localai.pair({'host': '127.0.0.1', 'port': PORT, 'mac': 'AA-BB-CC-00-11-22', 'key': KEY})
assert localai.config() == {'host': '127.0.0.1', 'port': PORT, 'mac': 'aabbcc001122', 'key': KEY}

# ---- 서명: 두 프로그램이 같은 글자를 만들고, 틀린 키·지난 시각·두 번 쓴 요청은 받지 않음
sample = ('POST', '/jobs', '1700000000', 'ab' * 16, '{"a": "가"}'.encode())
assert localai.signature(KEY, *sample) == agent.signature(KEY, *sample)
pc = FakePC(PORT)
pc.on()


def raw(when=None, nonce='1' * 32, key=KEY, path='/status', signed_path=None):
    when = str(int(time.time())) if when is None else when
    sign = localai.signature(key, 'GET', signed_path or path, when, nonce, b'')
    req = urllib.request.Request(f'http://127.0.0.1:{PORT}{path}', headers={'X-Time': when, 'X-Nonce': nonce, 'X-Sign': sign})
    try:
        return urllib.request.urlopen(req, timeout=5).status
    except urllib.error.HTTPError as e:
        return e.code


assert raw() == 200 and raw() == 401                                   # 같은 요청 다시 보내기
assert raw(nonce='2' * 32, key='x' * 43) == 401
assert raw(nonce='3' * 32, when=str(int(time.time()) - 300)) == 401
assert raw(nonce='4' * 32, signed_path='/jobs') == 401
pc.agent.allow = {'192.0.2.1'}
assert raw(nonce='5' * 32) == 403                                      # NAS가 아닌 주소
pc.agent.allow = {'127.0.0.1'}

# ---- 켜져 있을 때의 상태, 대화
s = localai.status()
assert s['pc'] == 'on' and s['ai']['state'] == 'off' and s['gpu']['total'] == 16303, s
first = localai.ask(ME, 'chat', '안녕')
assert done(first)['text'] == '받은 말: 안녕'
assert localai.status()['ai']['state'] == 'on'
until(lambda: not pc.agent.jobs.all)                                   # 끝난 일은 PC에서 지움

# ---- 그림: 결과를 가져오고, 다음 말에는 그림을 만든 것과 마지막 그림을 함께 보냄
drew = localai.ask(ME, 'chat', '눈 오는 마을 그려 줘', first['thread_id'])
m = done(drew)
assert m['made'] == {'kind': 'image', 'prompt': 'a snowy village'} and m['files'] == ['image.png', 'preview.jpg', 'small.jpg'], m
path, kind, name = localai.file_path(ME, m['id'], 'image.png')
assert kind == 'image/png' and name is None and open(path, 'rb').read() == PNG
assert localai.file_path(OTHER, m['id'], 'image.png') is None and localai.file_path(ME, m['id'], '../x.png') is None
assert localai.file_path(ME, m['id'], 'localai.json') is None
done(localai.ask(ME, 'chat', '고마워', first['thread_id']))
sent = pc.specs[-1]
assert [x['role'] for x in sent['messages']] == ['user', 'assistant', 'user', 'assistant', 'tool', 'user'], sent['messages']
assert sent['messages'][3]['tool_calls'][0]['function'] == {'name': 'make_picture', 'arguments': {'prompt': 'a snowy village'}}
assert base64.b64decode(sent['last_image']) == JPG

# ---- 사진을 붙이면 고치기로. 그림이 아닌 파일·너무 많은 사진은 거절
photo = base64.b64encode(PNG).decode()
fixed = localai.ask(ME, 'image', '밤으로', None, [photo], 'square')
assert done(fixed)['made']['kind'] == 'edit' and pc.specs[-1]['images'] == [photo]
mine = localai.thread(ME, fixed['thread_id'])['messages'][0]
assert mine['files'] == ['photo-1.png'] and localai.file_path(ME, mine['id'], 'photo-1.png')
refused(lambda: localai.ask(ME, 'image', 'x', None, [base64.b64encode(b'<svg onload=1>').decode()]), 'JPG')
refused(lambda: localai.ask(ME, 'image', 'x', None, [photo] * 4), '3장')
refused(lambda: localai.ask(ME, 'edit', 'x'), '사진을 붙여')
refused(lambda: localai.ask(ME, 'chat', '  '), '적어 주세요')
refused(lambda: localai.ask(ME, 'image', 'x', shape='round'), '모양')
assert done(localai.ask(ME, 'video', '눈'))['files'][0] == 'video.mp4'
assert '오류' in done(localai.ask(ME, 'image', '실패'), 'error')['error']

# ---- 소리: 노래(가사는 알아서·연주곡·직접)와 효과음. 길이와 가사가 그대로 가고, 틀린 값은 거절
song = localai.ask(ME, 'music', '눈 노래', seconds=45)
m = done(song)
assert m['made'] == {'kind': 'music', 'prompt': '눈 노래', 'lyrics': '[Verse 1]\n눈이 와요'} and m['files'] == ['sound.mp3'], m
assert pc.specs[-1]['lyrics'] is None and pc.specs[-1]['seconds'] == 45
assert localai.file_path(ME, m['id'], 'sound.mp3')[1] == 'audio/mpeg' and localai.file_path(OTHER, m['id'], 'sound.mp3') is None
assert 'lyrics' not in done(localai.ask(ME, 'music', '피아노', lyrics=''))['made'] and pc.specs[-1]['lyrics'] == ''
assert done(localai.ask(ME, 'music', '발라드', lyrics=' 라라라 '))['made']['lyrics'] == '라라라'
assert done(localai.ask(ME, 'sfx', '빗소리', seconds=5))['made'] == {'kind': 'sfx', 'prompt': '빗소리'} and pc.specs[-1]['seconds'] == 5
done(localai.ask(ME, 'chat', '고마워', song['thread_id']))
call = pc.specs[-1]['messages'][1]['tool_calls'][0]['function']
assert call['name'] == 'make_music' and call['arguments']['lyrics'].endswith('눈이 와요') and pc.specs[-1]['last_image'] is None
for bad, why in ((dict(seconds=5), '15초에서'), (dict(seconds=241), '240초'), (dict(seconds=True), '초에서'), (dict(seconds='30'), '초에서'),
                 (dict(lyrics='가' * 3001), '가사는'), (dict(lyrics=5), '가사는'), (dict(pictures=[photo]), '사진을 붙일 수')):
    refused(lambda: localai.ask(ME, 'music', 'x', **bad), why)
refused(lambda: localai.ask(ME, 'sfx', 'x', lyrics='라'), '가사는')
refused(lambda: localai.ask(ME, 'sfx', 'x' * 1001), '소리 설명은')
for kind, (low, high) in localai.SOUNDS.items():
    assert agent.SOUNDS[kind][:2] == (low, high)

# ---- 3D: 글로도, 사진 한 장만으로도. 결과 파일을 모두 가져오고, 다음 말에는 3D를 만든 그림을 마지막 그림으로 보냄
solid = localai.ask(ME, 'model', '거북이 탐험가')
m = done(solid)
assert m['files'] == ['light.glb', 'model.glb', 'model.blend', 'model.stl', 'source.jpg', 'views.jpg', 'small.jpg'] and m['made']['faces'] == 60042 and m['made']['tilt'] == 11.4, m
assert (pc.specs[-1]['kind'], pc.specs[-1]['detail'], pc.specs[-1]['images'], pc.specs[-1]['prompt'], pc.specs[-1]['upright']) == ('model', 'fine', [], '거북이 탐험가', True)
assert localai.file_path(ME, m['id'], 'light.glb')[1] == 'model/gltf-binary' and localai.file_path(ME, m['id'], 'model.stl')[1] == 'model/stl'
assert localai.file_path(ME, m['id'], 'model.blend')[1] == 'application/x-blender'
assert localai.file_path(OTHER, m['id'], 'model.glb') is None and localai.file_path(OTHER, m['id'], 'model.blend') is None
done(localai.ask(ME, 'chat', '고마워', solid['thread_id']))
assert pc.specs[-1]['messages'][1]['tool_calls'][0]['function'] == {'name': 'make_3d_model', 'arguments': {'prompt': '거북이 탐험가'}} and base64.b64decode(pc.specs[-1]['last_image']) == JPG
only = localai.ask(ME, 'model', '', None, [photo], detail='fast', upright=False)
assert done(only)['made']['upright'] is False and pc.specs[-1]['upright'] is False and pc.specs[-1]['detail'] == 'fast' and pc.specs[-1]['images'] == [photo]
assert localai.thread(ME, only['thread_id'])['title'] == '사진으로 만든 3D'
# 색 다시 칠하기: 켰을 때만 보냄. 예전 관리 프로그램이면 까닭을 알림
assert 'repaint' not in pc.specs[-1] and 'repaint' not in m['made']
assert done(localai.ask(ME, 'model', '', None, [photo], repaint=True))['made']['repaint'] is True and pc.specs[-1]['repaint'] is True
agent.VERSION, newest = 7, agent.VERSION
assert '색을 다시 칠할 수 없어요' in done(localai.ask(ME, 'model', '', None, [photo], repaint=True), 'error')['error'] and done(localai.ask(ME, 'model', '투구'))
agent.VERSION = newest
refused(lambda: localai.ask(ME, 'model', ' '), '사진을 붙여')
refused(lambda: localai.ask(ME, 'model', '', None, [photo] * 2), '한 장')
refused(lambda: localai.ask(ME, 'model', 'x', detail='max'), '세밀함')
refused(lambda: localai.ask(ME, 'model', 'x' * 8001), '8,000자')
assert set(localai.DETAILS) == set(agent.DETAILS) and localai.DETAILS[0] == 'fine'

# ---- 3D 부품 나누기: 찾아 그린 부품을 확인한 뒤 고른 것만 따로 만듦. 고칠 말로 다시 그릴 수 있고, 고르지 않은 것은 몸에 붙임
plan = localai.ask(ME, 'parts', '배낭 멘 드워프', detail='fast', upright=False)
p = done(plan)
assert (pc.specs[-1]['kind'], pc.specs[-1]['prompt'], pc.specs[-1]['detail'], pc.specs[-1]['upright'], pc.specs[-1]['images']) == ('parts', '배낭 멘 드워프', 'fast', False, [])
assert p['files'] == ['source.jpg', 'cut.png', 'part1.jpg', 'part2.jpg', 'small.jpg'] and [x['name'] for x in p['made']['parts']] == ['배낭', '등불'], p
sent = lambda: [base64.b64decode(x) for x in pc.specs[-1]['images']]
built = localai.ask(ME, 'model', '', from_id=p['id'], picks=[2])
assert built['thread_id'] == plan['thread_id']
b = done(built)
s = pc.specs[-1]
assert (s['kind'], s['prompt'], s['detail'], s['upright'], s['body']) == ('model', '배낭 멘 드워프', 'fast', False, [20, 200, 980, 800]) and sent() == [PNG, JPG + bytes([2])]
assert [x['name'] for x in s['parts']] == ['등불'] and [x['name'] for x in s['kept']] == ['배낭']
assert (b['made']['pieces'], b['made']['from'], b['made']['picks'], b['made']['bones']) == (['등불'], p['id'], [2], 52) and localai.file_path(ME, b['id'], 'parts.zip')[1] == 'application/zip', b
assert localai.thread(ME, plan['thread_id'])['messages'][2]['text'] == '등불 따로 만들어 조립하기'
done(localai.ask(ME, 'model', '', from_id=p['id'], picks=[2, 1, 2]))
assert [x['name'] for x in pc.specs[-1]['parts']] == ['배낭', '등불'] and pc.specs[-1]['kept'] == [] and sent() == [PNG, JPG + bytes([1]), JPG + bytes([2])]
again = done(localai.ask(ME, 'parts', '배낭은 갈색으로', from_id=p['id']))
assert (pc.specs[-1]['kind'], pc.specs[-1]['said'], pc.specs[-1]['prompt'], len(sent())) == ('parts', '배낭은 갈색으로', '배낭 멘 드워프', 3) and again['made']['parts'][0]['name'] == '큰 배낭'
assert again['made']['detail'] == 'fast' and again['made']['upright'] is False
assert 'repaint' not in s and 'repaint' not in p['made']
color = done(localai.ask(ME, 'parts', '드워프', repaint=True))            # 찾을 때 고른 것이 만들 때와 다시 그릴 때까지 이어짐
assert color['made']['repaint'] is True and done(localai.ask(ME, 'model', '', from_id=color['id'], picks=[1]))['made']['repaint'] is True and pc.specs[-1]['repaint'] is True
assert done(localai.ask(ME, 'parts', '배낭은 갈색으로', from_id=color['id']))['made']['repaint'] is True
same = localai.ask(ME, 'parts', '', from_id=p['id'])
done(same)
assert pc.specs[-1]['said'] == '' and [x['text'] for x in localai.thread(ME, plan['thread_id'])['messages'] if x['role'] == 'user'][-1] == '부품 그림을 새로 그리기'
none = localai.ask(ME, 'parts', '', None, [photo])
done(none)
assert pc.specs[-1]['images'] == [photo] and localai.thread(ME, none['thread_id'])['title'] == '사진으로 만든 3D'
bare = done(localai.ask(ME, 'parts', '돌멩이'))                       # 하나도 못 찾은 뒤에도 말로 넣을 수 있음
assert bare['made']['parts'] == [] and bare['files'] == ['source.jpg', 'cut.png']
assert len(done(localai.ask(ME, 'parts', '허리의 도끼', from_id=bare['id']))['made']['parts']) == 1 and sent() == [PNG]
done(localai.ask(ME, 'chat', '고마워', plan['thread_id']))
assert 'separate parts of a character' in json.dumps(pc.specs[-1]['messages'])
refused(lambda: localai.ask(ME, 'model', '', from_id=p['id'], picks=[]), '하나는 골라')
refused(lambda: localai.ask(ME, 'model', '', from_id=bare['id']), '하나는 골라')
for picks in ([3], [0], [True], ['1'], 'x', 1):
    refused(lambda: localai.ask(ME, 'model', '', from_id=p['id'], picks=picks), '다시 골라')
refused(lambda: localai.ask(ME, 'model', '', from_id=m['id'], picks=[1]), '다시 찾아')
refused(lambda: localai.ask(OTHER, 'model', '', from_id=p['id'], picks=[1]), '없는 작업')
refused(lambda: localai.ask(ME, 'parts', '가' * 301, from_id=p['id']), '300자')
refused(lambda: localai.ask(ME, 'parts', ' '), '사진을 붙여')
refused(lambda: localai.ask(ME, 'parts', '', None, [photo] * 2), '한 장')
refused(lambda: localai.ask(ME, 'parts', 'x', detail='max'), '세밀함')

# ---- 도트: 네 장, 사진 한 장만으로도. 이어지는 대화에는 만들었다고만 적음
hero = localai.ask(ME, 'dots', '초록 코트 드워프', what='hero')
m = done(hero)
assert (pc.specs[-1]['kind'], pc.specs[-1]['what'], pc.specs[-1]['prompt'], pc.specs[-1]['images']) == ('dots', 'hero', '초록 코트 드워프', [])
assert m['made']['count'] == 4 and m['made']['colors'][1]['48'] == 21 and len(m['files']) == 17 and localai.file_path(ME, m['id'], 'dot4_64.png')[1] == 'image/png', m
assert localai.file_path(OTHER, m['id'], 'dot1_48.png') is None
done(localai.ask(ME, 'chat', '고마워', hero['thread_id']))
assert 'pixel art: 초록 코트 드워프' in pc.specs[-1]['messages'][1]['content'] and pc.specs[-1]['last_image'] is None
thing = localai.ask(ME, 'dots', '', None, [photo], what='item')
assert done(thing)['made']['what'] == 'item' and pc.specs[-1]['images'] == [photo] and localai.thread(ME, thing['thread_id'])['title'] == '사진으로 만든 도트'
refused(lambda: localai.ask(ME, 'dots', '투구'), '아이템과 캐릭터')
refused(lambda: localai.ask(ME, 'dots', ' ', what='item'), '적어 주세요')
refused(lambda: localai.ask(ME, 'dots', '', None, [photo] * 2, what='item'), '한 장')
assert set(localai.DOT_KINDS) == set(agent.DOT_KINDS) and all(first <= agent.VERSION for first, _ in localai.NEEDS.values())

# ---- 걷기: 고른 캐릭터의 원래 그림을 보내고, 그 대화에 적힘. 만든 걷기에서는 나머지 방향을 오른쪽 걷기와 함께
walk = localai.ask(ME, 'walk', None, from_id=m['id'], pick=3)
assert walk['thread_id'] == hero['thread_id']
w = done(walk)
assert (w['made']['from'], w['made']['pick'], w['made']['rest'], w['made']['views'], w['made']['ms']) == (m['id'], 3, False, ['right', 'left'], 120), w
assert pc.specs[-1]['rest'] is False and [base64.b64decode(p) for p in pc.specs[-1]['images']] == [JPG + bytes([3])]
assert localai.file_path(ME, w['id'], 'walk-right.gif')[1] == 'image/gif'
full = done(localai.ask(ME, 'walk', None, from_id=w['id']))
assert len(full['made']['views']) == 8 and full['made']['from'] == m['id'] and full['made']['pick'] == 3 and pc.specs[-1]['rest'] is True
assert base64.b64decode(pc.specs[-1]['images'][1]) == open(localai.file_path(ME, w['id'], 'walk-right.png')[0], 'rb').read()
# 한 방향만 다시: 원래 그림과 지금 시트를 보내고, 나머지 방향과 빠르기는 그대로
redo = done(localai.ask(ME, 'walk', None, from_id=full['id'], view='back'))
assert (redo['made']['again'], redo['made']['rest'], redo['made']['from'], redo['made']['pick'], redo['made']['views']) == ('back', False, m['id'], 3, full['made']['views']), redo
assert pc.specs[-1]['again'] == {'view': 'back', 'views': full['made']['views'], 'ms': 120} and pc.specs[-1]['rest'] is False
assert base64.b64decode(pc.specs[-1]['images'][1]) == open(localai.file_path(ME, full['id'], 'sheet.png')[0], 'rb').read()
assert localai.thread(ME, hero['thread_id'])['messages'][-2]['text'] == '위쪽 걷기 다시 만들기'
for given, why in ((dict(from_id=full['id'], view='left'), '방향을 골라'), (dict(from_id=w['id'], view='back'), '방향을 골라'), (dict(from_id=w['id'], view=5), '방향을 골라'),
                   (dict(from_id=m['id'], pick=1, view='right'), '다시 골라')):
    refused(lambda: localai.ask(ME, 'walk', None, **given), why)
refused(lambda: localai.ask(OTHER, 'walk', None, from_id=full['id'], view='back'), '없는 작업')
done(localai.ask(ME, 'chat', '고마워', hero['thread_id']))
assert 'walking animation' in json.dumps(pc.specs[-1]['messages'])
for given in (dict(from_id=m['id'], pick=5), dict(from_id=m['id'], pick=None), dict(from_id=m['id'], pick=True), dict(from_id=thing['message_id'], pick=1), dict(from_id=solid['message_id'], pick=1)):
    refused(lambda: localai.ask(ME, 'walk', None, **given), '다시 골라')
refused(lambda: localai.ask(OTHER, 'walk', None, from_id=m['id'], pick=1), '없는 작업')
# 기다리는 동안과 실패한 뒤에도 어느 캐릭터의 걷기인지 남음
pc.hold.clear()
pc.walk_error = '걷는 모습이 제대로 나오지 않았어요.'
walk = localai.ask(ME, 'walk', None, from_id=m['id'], pick=1)
until(lambda: localai.message(ME, walk['message_id'])['step'] == '걷는 모습을 만드는 중')
assert localai.message(ME, walk['message_id'])['made'] == {'kind': 'walk', 'from': m['id'], 'pick': 1, 'rest': False}
pc.hold.set()
w = done(walk, 'error')
assert '제대로 나오지' in w['error'] and w['made']['pick'] == 1
refused(lambda: localai.ask(ME, 'walk', None, from_id=w['id']), '다시 골라')
pc.walk_error = ''
# 관리 프로그램이 예전 것이면 까닭을 알려 줌
agent.VERSION, newest = 6, agent.VERSION
assert '걷기를 다시' in done(localai.ask(ME, 'walk', None, from_id=full['id'], view='front'), 'error')['error']
done(localai.ask(ME, 'dots', '투구', what='item'))
agent.VERSION = 4
assert 'install.ps1' in done(localai.ask(ME, 'dots', '투구', what='item'), 'error')['error']
agent.VERSION = 5
assert done(localai.ask(ME, 'dots', '투구', what='item')) and done(localai.ask(ME, 'model', '투구'))
assert '부품을 나눌 수 없어요' in done(localai.ask(ME, 'parts', '드워프'), 'error')['error'] and 'install.ps1' in done(localai.ask(ME, 'model', '', from_id=p['id'], picks=[1]), 'error')['error']
agent.VERSION = newest

# ---- 문서: 올리면 글자를 꺼내 두고, 대화에 붙이면 함께 보내고, 이어 묻는 말에도 다시 넣음. 긴 것은 질문에 맞는 부분만
def stage(name, data, user=None):
    def save(path):
        with open(path, 'wb') as f:
            f.write(data)
    return localai.stage(user or ME, name, len(data), save)


paper = stage(' ../계약 "서".txt ', '제5조 두 달 전에 알린다.'.encode())
assert (paper['name'], paper['ext'], paper['read'], paper['text']) == ('계약 서.txt', 'txt', {'all': True}, '제5조 두 달 전에 알린다.'), paper
refused(lambda: localai.ask(OTHER, 'chat', 'x', docs=[paper['id']]), '찾지 못했어요')
refused(lambda: localai.ask(ME, 'image', 'x', docs=[paper['id']]), '대화에만')
refused(lambda: localai.ask(ME, 'chat', 'x', docs=['../..']), '찾지 못했어요')
refused(lambda: localai.ask(ME, 'chat', 'x', docs=[paper['id']] * 4), '3개')
asked = localai.ask(ME, 'chat', '언제 알려?', docs=[paper['id'], paper['id']])
done(asked)
sent = pc.specs[-1]
assert sent['docs'] is True and sent['messages'][-1]['content'].startswith('=== Attached file: 계약 서.txt ===\n제5조') and sent['messages'][-1]['content'].endswith('언제 알려?')
mine = localai.thread(ME, asked['thread_id'])['messages'][0]
assert mine['text'] == '언제 알려?' and mine['files'] == [] and [d['file'] for d in mine['docs']] == ['doc-1'], mine
path, kind, name = localai.file_path(ME, mine['id'], 'doc-1.bin')
assert (kind, name) == ('application/octet-stream', '계약 서.txt') and open(path, encoding='utf-8').read() == paper['text']
assert localai.file_path(ME, mine['id'], 'doc-1.txt')[1:] == ('text/plain; charset=utf-8', None)
assert localai.file_path(OTHER, mine['id'], 'doc-1.txt') is None and localai.file_path(ME, mine['id'], 'doc-2.txt') is None
assert not os.path.exists(localai._staged(paper['id']))
refused(lambda: localai.ask(ME, 'chat', 'x', docs=[paper['id']]), '찾지 못했어요')                # 이미 보낸 것
done(localai.ask(ME, 'chat', '고마워', asked['thread_id']))
sent = pc.specs[-1]
assert sent['docs'] is True and '제5조' in sent['messages'][0]['content'] and sent['messages'][-1]['content'] == '고마워'
# 한 번에 못 읽는 긴 문서: 차례와 질문에 맞는 부분만 골라 보내고, 무엇을 읽었는지 문서와 답에 남김. 이어 묻는 말에는 그 말에 맞춰 다시 고름
fill = '가나다 라마바 사아자 ' * 60
body = '\n'.join(f'[제목1: {i}장]\n{fill}\n[제목2: {i}-1. {name}]\n{fill}\n{fact}' for i, (name, fact) in
                 enumerate([('일반 사항', '')] * 60 + [('임원의 보수', '이사\t715백만원')] + [('일반 사항', '')] * 60 + [('직원의 현황', '직원 수 321명')] + [('일반 사항', '')] * 20))
long = stage('긴 글.txt', body.encode())
assert long['read'] == {'all': False}, long['read']
short = stage('짧은 글.txt', '짧다'.encode())
both = localai.ask(ME, 'chat', '임원 보수는 얼마야?', asked['thread_id'], docs=[long['id'], short['id']])
done(both)
sent, talk = pc.specs[-1]['messages'], localai.thread(ME, both['thread_id'])['messages']
read = [d['read'] for d in talk[-2]['docs']]
assert read[1] == {'all': True} and '짧다' in sent[-1]['content'] and read[0]['how'] == 'ask' and read[0]['parts'][0] == '60-1. 임원의 보수' and 5 < read[0]['percent'] < 60, read
assert talk[-1]['docs'] == [{'name': d['name'], 'read': d['read']} for d in talk[-2]['docs']] + [{'name': '계약 서.txt', 'read': {'all': True}}]       # 남은 자리에 앞선 문서도
said = sent[-1]['content']
assert '715백만원' in said and '[60장 > 60-1. 임원의 보수]' in said and '321명' not in said and '[...]' in said and f"only {read[0]['percent']}% of it" in said
assert 'Outline of the whole file:' in said
assert localai.tokens(said) < localai.DOC_TOKENS + 400, localai.tokens(said)
with localai._db() as conn:
    row = conn.execute("SELECT * FROM localai_messages WHERE id = ?", (mine['id'],)).fetchone()
assert localai._old_docs(row, 400, [('x', 1)]) == ('[Attached earlier: 계약 서.txt]\n언제 알려?', 0, [])                 # 자리가 모자라면 앞선 문서는 이름만
done(localai.ask(ME, 'chat', '직원은 몇 명이야?', both['thread_id']))
sent, talk = pc.specs[-1]['messages'], localai.thread(ME, both['thread_id'])['messages']
assert sent[-1]['content'] == '직원은 몇 명이야?' and '321명' in ''.join(m['content'] for m in sent) and pc.specs[-1]['docs'] is True
assert talk[-1]['docs'][0]['read']['parts'][0] == '121-1. 직원의 현황' and talk[-2]['docs'] == []
assert localai.file_path(ME, talk[-1]['id'], 'doc-1.txt') is None                             # 답에는 문서 파일이 없음
# 꼭 집어 찾을 말이 없으면 앞부분과 뒤에서 고르게. 쪽·시트로 된 문서도 그 자리를 적고, 시트 중간만 골라도 칸 이름을 붙임. 줄바꿈 없는 글도 나뉨
whole = {'cut': False}
text, read = localai._choose(whole, body, 9000, [('이 문서 요약해 줘', 1)])
assert read['how'] == 'spread' and read['parts'] == [] and '[0장]' in text and any(f'[{i}장' in text for i in range(100, 142)), read
sheet = '[시트: 매출]\n날짜\t품목\t금액\n' + '\n'.join(f'{i}일\t품목{i}\t{i * 1000}' for i in range(4000)) + '\n[시트: 메모]\n끝'
text, read = localai._choose(whole, sheet, 5000, [('품목3777 금액', 1)])
assert '품목3777\t' in text and text.count('날짜\t품목\t금액') >= 2 and read['parts'] == ['매출'] and 'Outline of the whole file:\n매출\n메모' in text, text[:300]
text, read = localai._choose(whole, '\n'.join(f'[{i}쪽]\n{fill}' + (' 해지 통보' if i == 77 else '') for i in range(1, 100)), 5000, [('해지는 언제 통보해?', 1)])
assert read['parts'] == ['77쪽'] and '[77쪽]' in text, read
text, read = localai._choose(whole, '가나다라 ' * 50_000, 5000, [('없는말씀', 1)])
assert 0 < localai.tokens(text) <= 5000 and read['how'] == 'spread'
assert localai._choose({'cut': True}, '짧은 앞부분', 5000, [('x', 1)])[1]['all'] is False             # 뒤를 버린 문서는 다 읽었다고 하지 않음
for room in (600, 3000, 14600, 44000):
    for ask in ('임원 보수', '요약해 줘', '가나다 라마바'):
        assert localai.tokens(localai._choose(whole, body, room, [(ask, 1)])[0]) <= room, (room, ask)
done(localai.ask(ME, 'chat', '새 얘기'))
assert pc.specs[-1]['docs'] is False
for name, data, why in (('a.exe', b'x', '붙일 수 없는'), ('b.pdf', b'x', '깨져'), ('c.txt', b'', '빈 파일')):
    refused(lambda: stage(name, data), why)
refused(lambda: localai.stage(ME, 'a.txt', localai.MAX_DOC_BYTES + 1, None), '20MB')
left = stage('안 보냄.txt', b'abc')
localai.clean_staged()
assert os.path.exists(localai._staged(left['id'])) and sum(n.startswith('up-') for n in os.listdir(localai.FILES_DIR)) == 1      # 읽지 못한 것은 바로 지움
localai.clean_staged(-1)
assert not os.path.exists(localai._staged(left['id']))
folder = localai._folder(mine['id'])
localai.delete_thread(ME, asked['thread_id'])
assert not os.path.exists(folder)

# ---- 그림 모델은 한국어 지시를 몰라 PC가 영어로 옮김. 영어와 따옴표 안 한글은 그대로, 옮기지 못하면 원래 글로
class QuietJob:
    def note(self, step):
        pass

    def check(self):
        pass


asked, real_call = [], agent.call
agent.call = lambda url, body=None, *a, **k: asked.append(body['messages'][-1]['content']) or {'message': {'content': ' Remove the spoon.\n'}}
english = lambda text: agent.in_english(QuietJob(), pc.agent.engines, text)
assert english('숟가락을 지워줘') == 'Remove the spoon.' and asked == ['숟가락을 지워줘']
assert english('Remove the spoon') == 'Remove the spoon' and english('A sign reading "행복한 빵집"') == 'A sign reading "행복한 빵집"' and len(asked) == 1
assert english('간판을 "빵집"으로') == 'Remove the spoon.' and len(asked) == 2


def broken(*a, **k):
    raise OSError('꺼짐')


# 옮기기가 실패하면(시간이 다 됨·오류·빈 답) 한 번 더 하고, 그래도 안 되면 원래 글로. 처음은 짧게 끊음
def flaky(*results):
    """대화 모델이 차례로 results처럼 답하게 함. 기다려 준 시간들을 돌려줌"""
    left, waits = list(results), []

    def answer(url, body=None, timeout=10, **k):
        assert url.endswith('/api/chat'), url
        waits.append(timeout)
        got = left.pop(0)
        if isinstance(got, Exception):
            raise got
        return got
    agent.call = answer
    return waits


said, no_room = {'message': {'content': 'Remove the spoon.'}}, []
real_room, agent.make_room = agent.make_room, lambda job, need=0: no_room.append(need)
for bad in (TimeoutError('timed out'), urllib.error.HTTPError('u', 500, 'x', {}, None), {'message': {'content': ' '}}, {'error': 'x'}):
    waits = flaky(bad, said)
    assert english('숟가락을 지워줘') == 'Remove the spoon.' and waits == [60, 120], (bad, waits)
assert no_room == [agent.FIND_MEMORY] * 4            # 다시 하기 전에만 그래픽 메모리를 살핌
waits = flaky(said)
assert english('숟가락을 지워줘') == 'Remove the spoon.' and waits == [60] and len(no_room) == 4
waits = flaky(TimeoutError(), TimeoutError())
assert english('숟가락을 지워줘') == '숟가락을 지워줘' and waits == [60, 120]


class Stopped(QuietJob):
    def check(self):
        raise agent.Stop()


class Unready:
    tries = 0

    def need(self, name, job):
        self.tries += 1
        raise agent.Refused('AI가 켜지지 않았어요.')


waits, unready = flaky(TimeoutError(), said), Unready()
try:
    agent.in_english(Stopped(), pc.agent.engines, '숟가락을 지워줘')
    raise AssertionError('취소해야 함')
except agent.Stop:
    assert waits == [60]                               # 취소한 일은 다시 하지 않음
assert agent.in_english(QuietJob(), unready, '숟가락을 지워줘') == '숟가락을 지워줘' and unready.tries == 1      # AI가 안 켜지면 기다림을 되풀이하지 않음
agent.make_room = real_room


# 노래: 가사를 맡기면 대화 모델이 설명과 가사를 함께, 쓴 가사는 그대로. 연주곡은 노래 없이라고 적음
plan = lambda text, lyrics: agent.plan_song(QuietJob(), pc.agent.engines, text, lyrics, 60)
answers = [{'caption': 'Warm ballad', 'lyrics': '눈이 와'}, {'caption': 'Calm piano', 'lyrics': ''}, {'caption': 'Pop'}]
agent.call = lambda url, body=None, *a, **k: {'message': {'content': json.dumps(answers.pop(0))}}
assert plan('겨울 노래', None) == ('Warm ballad', '[Verse 1]\n눈이 와')
assert plan('잔잔한 피아노', None) == ('Calm piano Instrumental, no vocals.', '')
assert plan('신나는 노래', '[Chorus]\n랄라') == ('Pop', '[Chorus]\n랄라') and not answers
assert plan('Calm piano, no vocals', '') == ('Calm piano, no vocals', '')                # 영어 설명이면 그대로
assert len(plan('x' * 5000, '가' * 3000)[0]) + 3000 < 4096
agent.call = broken
assert english('숟가락을 지워줘') == '숟가락을 지워줘'
try:
    plan('겨울 노래', None)
    raise AssertionError('거절해야 함')
except agent.Refused as e:
    assert '구상하지 못했어요' in str(e)
agent.call = real_call

# ---- 남의 대화는 볼 수도, 이어 말할 수도, 지울 수도 없음
for work in (lambda: localai.thread(OTHER, first['thread_id']), lambda: localai.ask(OTHER, 'chat', 'x', first['thread_id']),
             lambda: localai.delete_thread(OTHER, first['thread_id'])):
    refused(work, '없는 대화')
refused(lambda: localai.cancel(OTHER, drew['message_id']), '없는 작업')
refused(lambda: localai.thread_of(OTHER, drew['message_id']), '없는 결과')
assert localai.thread_of(ME, drew['message_id']) == first['thread_id'] and not localai.threads(OTHER)

# ---- 하는 중: 쓰던 글이 보이고, 취소하면 PC의 일도 멈춤. 한꺼번에 맡기는 수는 정해져 있음
pc.hold.clear()
slow = localai.ask(ME, 'chat', '긴 얘기')
until(lambda: localai.message(ME, slow['message_id'])['text'] == '받은 말: ')
assert localai.message(ME, slow['message_id'])['step'] == '생각하는 중' and localai.threads(ME)[0]['busy']
more = [localai.ask(ME, 'chat', f'{i}') for i in range(localai.MAX_WAITING - 1)]
refused(lambda: localai.ask(ME, 'chat', '또'), '기다리는 작업')
for got in [slow] + more:
    localai.cancel(ME, got['message_id'])
for got in [slow] + more:
    done(got, 'cancelled')
pc.hold.set()
until(lambda: not pc.agent.jobs.busy())
assert done(localai.ask(ME, 'chat', '다시'))['text'] == '받은 말: 다시'

# ---- 웹서버를 다시 시작해도 맡긴 일을 이어서 봄. PC가 그사이 다시 켜져 일을 잊었으면 실패로
pc.hold.clear()
keep = localai.ask(ME, 'image', '이어서')
until(lambda: localai.message(ME, keep['message_id'])['step'] == '그림을 그리는 중')
job_id = pc.agent.jobs.current.id
with storage._db() as conn, conn:
    conn.execute("INSERT INTO localai_messages(thread_id, role, mode, state, job, created_at, updated_at) VALUES(?, 'assistant', 'image', 'waiting', ?, 'x', 'x')",
                 (keep['thread_id'], 'f' * 32))
    lost = conn.execute("SELECT MAX(id) FROM localai_messages").fetchone()[0]
real_watch, resumed = localai._watch, []
localai._watch = lambda mid, job, spec: resumed.append((mid, job, spec))
localai.start()
localai._watch = real_watch
assert resumed == [(keep['message_id'], job_id, None), (lost, 'f' * 32, None)], resumed
localai._watch(lost, 'f' * 32, None)
assert '잃어버렸어요' in done({'message_id': lost}, 'error')['error']
pc.hold.set()
assert done(keep)['files'][0] == 'image.png'

# ---- 전원: 절전·종료는 시킨 대로만, 꺼진 PC는 '꺼짐'이고 끄기는 거절
refused(lambda: localai.power_off('reboot'), '골라')
localai.power_off('sleep')
assert pc.powers == ['sleep'] and localai.status()['pc'] == 'leaving'
pc.off()
localai._state['leaving_until'] = 0
s = localai.status()
assert s['pc'] == 'off' and s['power'] == 'sleep', s
refused(lambda: localai.power_off('sleep'), '이미 꺼져')
refused(localai.ai_off, '이미 꺼져')

# ---- 꺼진 PC에 맡기면 켜기 신호를 보내고, 켜지면 이어서 함
signals = []


def wake_after(n):
    def send():
        signals.append(1)
        if len(signals) == n:
            pc.boot()
            pc.on()
    return send


real_wake, localai.send_wake = localai.send_wake, wake_after(3)
woke = localai.ask(ME, 'chat', '일어나')
until(lambda: localai.message(ME, woke['message_id'])['step'] == 'PC를 켜는 중' or signals)
assert done(woke, seconds=20)['text'] == '받은 말: 일어나' and len(signals) >= 3
assert pc.agent.awake_until > time.time() + 60                         # 곧바로 다시 잠들지 않게
localai.ai_off()
until(lambda: localai.status()['ai']['state'] == 'off')
pc.off()
signals.clear()
localai.send_wake = wake_after(1)
localai.power_on(with_ai=True)
until(lambda: localai.status()['pc'] == 'on' and localai.status()['ai']['state'] == 'on', 15)

# ---- 외출 모드: 켜면 Windows의 절전 시간을 고른 분으로 바꾸고(예전 값은 적어 둠), 끄면 예전 값으로. 여기까지는 아무도 건드리지 않았음
assert SLEEP['writes'] == [] and localai.AWAY_MINUTES == agent.AWAY_MINUTES
assert localai.status()['away'] == {'on': False, 'minutes': 5, 'problem': ''} and pc.agent.engines.idle_minutes == 30
localai.AWAY_EVERY = .05
pc.agent.awake_until, pc.held = 0, False
start = time.time()
localai.set_away(True)
assert SLEEP['seconds'] == 300 and json.load(open(agent.AWAY_FILE))['before']['seconds'] == 3600 and localai.config()['away'] == {'on': True, 'minutes': 5, 'sent': True}
until(lambda: pc.held, 2)                                              # 10초마다 도는 차례를 기다리지 않고 바로 붙잡음
assert start + 299 < pc.agent.awake_until < time.time() + 301
s = localai.status()
assert s['away'] == {'on': True, 'minutes': 5, 'problem': ''} and s['idle_minutes'] == 5 and s['ai']['off_in'] <= 300, s
localai.set_away(True, 10)
assert SLEEP['seconds'] == 600 and json.load(open(agent.AWAY_FILE))['before']['seconds'] == 3600
for bad in ((True, 4), (True, True), (True, '5'), (1, 5), (None, 5), (True, 0)):
    refused(lambda: localai.set_away(*bad), '시간을 다시')
    try:
        pc.agent.set_away(*bad)
    except agent.Refused:
        continue
    raise AssertionError(bad)
assert localai.away()['minutes'] == 10 and SLEEP['seconds'] == 600
# 고른 분만큼 안 쓰면 AI도 끔. 외출 모드가 아니면 30분
engines = pc.agent.engines
engines.state, engines.on, engines.last_used = 'on', True, time.time() - 9 * 60
pc.agent.nudge.set(); time.sleep(.3)
assert engines.state == 'on'
engines.last_used = time.time() - 11 * 60
pc.agent.nudge.set()
until(lambda: engines.state == 'off', 2)
engines.on = False
# 관리 프로그램만 다시 시작해도 켜진 채고, 그사이 다른 데서 바꾼 절전 시간을 다시 맞춤. 되돌릴 값은 그대로
SLEEP['seconds'] = 1234
pc.boot()
assert SLEEP['seconds'] == 600 and pc.agent.engines.idle_minutes == 10 and localai.status()['away']['on']
# 켜져 있는 PC에 맡겨도 그사이 잠들지 않게 붙잡음. 하필 맡기는 때에 잠들었으면 한 번 더 깨워서 보냄
pc.agent.awake_until = 0
done(localai.ask(ME, 'chat', '깨어 있지?'))
assert pc.agent.awake_until > time.time() + 590
real_call, dropped = localai.call, []


def drop_once(method, path, *a, **k):
    if path == '/jobs' and not dropped:
        dropped.append(1)
        raise localai.PCDown('잠듦')
    return real_call(method, path, *a, **k)


localai.call = drop_once
count = len(pc.specs)
assert done(localai.ask(ME, 'chat', '다시 보내'))['text'] == '받은 말: 다시 보내' and dropped and len(pc.specs) == count + 1
localai.call = real_call
localai.set_away(False)
assert SLEEP['seconds'] == 3600 and not localai.status()['away']['on'] and pc.agent.engines.idle_minutes == 30 and json.load(open(agent.AWAY_FILE))['on'] is False
pc.agent.awake_until = 0
done(localai.ask(ME, 'chat', '안녕'))
assert pc.agent.awake_until == 0                                       # 꺼 두면 예전 그대로
# PC가 절전 시간을 못 바꾸면 되돌리고 알림
SLEEP['broken'] = True
refused(lambda: localai.set_away(True), '절전 시간을 바꾸지 못했어요')
SLEEP['broken'] = False
assert not localai.away()['on'] and not pc.agent.away.on and json.load(open(agent.AWAY_FILE))['on'] is False and SLEEP['seconds'] == 3600
# 자는 동안: 저장만 해 두고 '절전'으로 보이다가, 맡기면 깨어나서 고른 대로 됨
pc.off()
localai.set_away(True, 3)
s = localai.status()
assert (s['pc'], s['power'], s['away']) == ('off', 'sleep', {'on': True, 'minutes': 3, 'problem': ''}) and SLEEP['seconds'] == 3600, s
signals.clear()
localai.send_wake = wake_after(1)
assert done(localai.ask(ME, 'chat', '일어나'), seconds=20)['text'] == '받은 말: 일어나'
until(lambda: SLEEP['seconds'] == 180)
assert pc.agent.away.on and time.time() + 60 < pc.agent.awake_until < time.time() + 181
# 자는 동안 끄면, 화면을 열지 않아도 PC가 깨어난 뒤 곧 되돌림
pc.off()
localai.set_away(False)
pc.on()
until(lambda: SLEEP['seconds'] == 3600 and localai.away()['sent'], 10)
# 종료를 시킨 PC는 외출 모드여도 '종료'
localai.set_away(True)
localai.power_off('shutdown')
pc.off()
localai._state['leaving_until'] = 0
assert localai.status()['power'] == 'shutdown'
pc.on()
assert localai.status()['power'] == ''
localai.set_away(False)
# 외출 모드를 모르는 예전 관리 프로그램: 켜면 까닭을 알리고 꺼진 채로, 다른 일은 그대로 됨
with pc.old():
    refused(lambda: localai.set_away(True), '예전 것이라 외출 모드를 쓸 수 없어요')
    s = localai.status()
    assert s['away'] == {'on': False, 'minutes': 3, 'problem': ''} and s['pc'] == 'on' and s['version'] == 9, s      # 고른 시간은 꺼도 남음
    localai.set_away(False)
    assert done(localai.ask(ME, 'chat', '예전에도'))['text'] == '받은 말: 예전에도'
    localai.ai_off()
    until(lambda: localai.status()['ai']['state'] == 'off')
    localai.power_on(with_ai=True)
    until(lambda: localai.status()['ai']['state'] == 'on')
    pc.off()
    localai.set_away(True, 10)                                         # 자는 동안에는 알 수 없음: 깨어나면 까닭이 보임
    pc.on()
    assert '예전 것이라 외출 모드를' in localai.status()['away']['problem']
time.sleep(.1)
assert localai.status()['away'] == {'on': True, 'minutes': 10, 'problem': ''} and SLEEP['seconds'] == 600      # 새로 깔면 바라던 대로
# 다시 짝지어도 남음
localai.pair({'host': '127.0.0.1', 'port': PORT, 'mac': 'AA-BB-CC-00-11-22', 'key': KEY})
assert localai.away() == {'on': True, 'minutes': 10, 'sent': True}
localai.set_away(False)

# ---- 블렌더 맡기기: 처음에는 꺼져 있고, 켜야 맡길 수 있음. 켜고 끄기는 다시 짝지어도 남음
SCRIPT = "bpy.ops.mesh.primitive_cube_add()\nprint('다리')\n"
assert localai_blender.MAX_SCRIPT == agent.BLEND_SCRIPT and tuple('.' + e for e in claude_files.MODEL_EXTS) == agent.BLEND_IN and localai.NEEDS['fix'][0] == agent.VERSION and localai_blender.FIX_KINDS == ('cloth', 'solid')
assert claude_files.MAX_MODEL_BYTES < agent.MAX_INBOX
assert localai.status()['blender'] == {'on': False, 'problem': ''}
refused(lambda: localai_blender.make(ME, SCRIPT, '나무 의자'), '꺼져 있어요')
for bad in (None, 1, 'on'):
    refused(lambda: localai.set_blender(bad), '잘못된')
localai.set_blender(True)
localai.pair({'host': '127.0.0.1', 'port': PORT, 'mac': 'AA-BB-CC-00-11-22', 'key': KEY})
assert localai.status()['blender'] == {'on': True, 'problem': ''}
for args, why in ((('', '의자'), '코드를'), (('x' * 60_001, '의자'), '60,000자'), ((SCRIPT, ' \n'), 'title')):
    refused(lambda: localai_blender.make(ME, *args), why)
stool = localai_blender.make(ME, SCRIPT.replace('\n', '\r\n'), ' 나무\n의자 ')
one, spec = done(stool), pc.specs[-1]
assert spec['script'] == SCRIPT and spec['base'] is False and spec['files'] == [] and pc.came == [] and 'view' not in spec, spec
assert one['mode'] == 'blender' and {k: one['made'][k] for k in ('kind', 'prompt', 'from', 'work', 'name', 'seconds', 'count')} == {'kind': 'blender', 'prompt': '나무 의자', 'from': None, 'work': 0, 'name': '나무 의자', 'seconds': 22, 'count': 2}
assert 'model.blend' in one['files'] and 'out1-turn.gif' in one['files'] and localai_blender.script_of(ME, one['id']) == SCRIPT
refused(lambda: localai_blender.script_of(ME + 1, one['id']), '없는')
# 이어 고치기: 앞 장면이 PC에 먼저 감. 실패한 일에 이으면 그 일이 시작한 장면으로
two = done(localai_blender.make(ME, SCRIPT + '#둘', '다리 늘림', one['id']))
assert pc.specs[-1]['base'] is True and pc.came == [b'BLENDER' + SCRIPT.encode()] and (two['made']['from'], two['made']['work'], two['made']['name']) == (one['id'], one['id'], '나무 의자')
bad = done(localai_blender.make(ME, '틀림', '방석', two['id']), 'error')
assert '코드에 오류' in bad['error'] and 'line 2' in bad['text'] and bad['made']['work'] == one['id'] and not bad['files'] and localai_blender.script_of(ME, bad['id']) == '틀림'
three = done(localai_blender.make(ME, SCRIPT, '방석', bad['id']))
assert pc.came == [b'BLENDER' + SCRIPT.encode() + '#둘'.encode()] and three['made']['from'] == two['id'] and three['made']['work'] == one['id']
lost = done(localai_blender.make(ME, '틀림', '탁자'), 'error')                       # 처음부터 실패: 다시 하면 빈 장면에서, 같은 작품으로
again = done(localai_blender.make(ME, SCRIPT, '탁자', lost['id']))
assert pc.specs[-1]['base'] is False and again['made']['from'] is None and again['made']['work'] == lost['id']
refused(lambda: localai_blender.picture(ME, lost['id']), '장면이 없어요')
# 받은 3D 파일, 그림 뽑기
given = os.path.join(tempfile.mkdtemp(), 'x.glb')
open(given, 'wb').write(b'glTF' + bytes(300_000))
done(localai_blender.make(ME, SCRIPT, '등불 달기', one['id'], [{'name': '등불', 'ext': '.glb', 'path': given}]))
assert pc.specs[-1]['files'] == [{'name': '등불', 'ext': '.glb'}] and pc.came == [b'BLENDER' + SCRIPT.encode(), open(given, 'rb').read()]
shot = done(localai_blender.picture(ME, two['id'], 'left', focus='seat', zoom=150))
assert pc.specs[-1]['view'] == {'camera': 'angle', 'light': 'studio', 'turn': -90, 'up': 5, 'zoom': 150, 'focus': 'seat', 'shape': 'square', 'quality': 'fast', 'transparent': False} and 'script' not in pc.specs[-1]
assert shot['made']['kind'] == 'image' and shot['made']['prompt'] == '나무 의자 그림 뽑기' and 'image.png' in shot['files']
done(localai_blender.picture(ME, shot['id'], 'camera', light='scene'))                 # 뽑은 그림의 번호로도 그 장면
assert pc.specs[-1]['view']['camera'] == 'scene' and pc.came == [b'BLENDER' + SCRIPT.encode() + '#둘'.encode()]
done(localai_blender.picture(ME, two['id'], 'camera', turn=10))
assert (pc.specs[-1]['view']['camera'], pc.specs[-1]['view']['turn']) == ('angle', 10)
for wrong in ({'side': 'x'}, {'light': 'x'}, {'quality': 'x'}, {'shape': 'x'}, {'turn': 361}, {'up': 90}, {'zoom': 0}):
    refused(lambda: localai_blender.picture(ME, two['id'], **wrong), '')
talk = done(localai.ask(ME, 'chat', '안녕'))
refused(lambda: localai_blender.make(ME, SCRIPT, 'x', talk['id']), '장면이 없어요')
# 끄면 하던 일도 멈추고, 더 맡길 수 없음
pc.hold.clear()
busy = localai_blender.make(ME, SCRIPT, '긴 일')
until(lambda: localai.message(ME, busy['message_id'])['step'] == '블렌더로 만드는 중')
refused(lambda: localai_blender.make(ME, SCRIPT, 'x', busy['message_id']), '끝나지 않았어요')
localai.set_blender(False)
assert done(busy, 'cancelled')['made']['name'] == '긴 일' and localai_blender.script_of(ME, busy['message_id']) == SCRIPT
pc.hold.set()
refused(lambda: localai_blender.picture(ME, two['id']), '꺼져 있어요')
# Blender가 없거나 예전 관리 프로그램이면 까닭이 보임
localai.set_blender(True)
pc.blender = False
assert '깔려 있지' in localai.status(True)['blender']['problem']
pc.blender = True
with pc.old():
    assert '예전 것이라 블렌더에 맡길' in localai.status(True)['blender']['problem'] and '예전 것이라' in done(localai_blender.make(ME, SCRIPT, '예전'), 'error')['error']
localai.set_blender(False)
# 서명하지 않았거나 이상한 자리로는 파일을 받지 않음
import requests                                                       # noqa: E402
for path in ('/inbox/' + 'a' * 32 + '/0', '/inbox/' + 'a' * 32 + '/9', '/inbox/..%2f..%2fx/0'):
    assert requests.post(f'http://127.0.0.1:{PORT}{path}', data=b'x', timeout=5).status_code in (401, 403, 404), path
try:
    localai.call('POST', '/inbox/' + 'a' * 32 + '/7', file=given)
    raise AssertionError('받으면 안 됨')
except (KeyError, localai.LocalAIError):
    pass

# ---- 쓰는 중인지: 대화 모델이 올라가 있기만 한 것은 아님 (답을 마쳐 내릴 시각이 밀렸거나, 그래픽 카드가 바쁘거나, ComfyUI가 일할 때)
seen = {'models': [{'name': 'm', 'expires_at': 't1'}], 'queue_running': [], 'busy': False}
kept = agent.port_open, agent.call, agent.gpu_busy
agent.port_open, agent.call, agent.gpu_busy = (lambda port: True), (lambda url, **k: seen), (lambda: seen['busy'])
real = fake_pc.RealEngines()
assert real.idle_minutes == 30 and [real.in_use(), real.in_use()] == [True, False]
seen['busy'] = True
assert real.in_use()
seen.update(busy=False, models=[{'name': 'm', 'expires_at': 't2'}])
assert [real.in_use(), real.in_use()] == [True, False]
seen.update(models=[], queue_running=[1])
assert real.in_use()
agent.port_open, agent.call, agent.gpu_busy = kept

# ---- 켜지지 않으면 이유를 알려 줌
pc.off()
localai.send_wake, localai.WAKE_SECONDS = (lambda: None), 1
assert '켜지지 않았어요' in done(localai.ask(ME, 'chat', '안 켜짐'), 'error', 20)['error']
assert localai.status()['pc'] == 'off'

# ---- 켜기 신호의 모양 (FF 6번 + MAC 16번, 집 안 전체로)
sent = []


class FakeSocket:
    def __init__(self, *a): pass
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def setsockopt(self, *a): pass
    def sendto(self, data, to): sent.append((data, to))


class FakeSocketModule:
    AF_INET = SOCK_DGRAM = SOL_SOCKET = SO_BROADCAST = 0
    socket = FakeSocket


real_socket, localai.socket = localai.socket, FakeSocketModule
real_wake()
assert {d for d, _ in sent} == {b'\xff' * 6 + bytes.fromhex('aabbcc001122') * 16}
assert ('127.0.0.255', 9) in [t for _, t in sent]

# ---- 공유기가 다른 주소를 주면 MAC으로 새 주소를 찾아 저장
import io
arp = 'IP address HW type Flags HW address Mask Device\n127.0.0.7 0x1 0x2 aa:bb:cc:00:11:22 * eth0\n127.0.0.8 0x1 0x2 aa:bb:cc:00:11:23 * eth0\n'


def look(path, *a, **k):
    if path != '/proc/net/arp':
        return open(path, *a, **k)
    localai._change_config(away={'on': True, 'minutes': 10, 'sent': True})      # 찾는 사이에 바꾼 외출 모드를 옛 설정으로 덮지 않아야 함
    return io.StringIO(arp)


localai.open = look
localai._find_pc()
del localai.open
localai.socket = real_socket
until(lambda: localai.config()['host'] == '127.0.0.7')
assert localai.config()['key'] == KEY and localai.away() == {'on': True, 'minutes': 10, 'sent': True}

# ---- 지우면 만든 파일도 없어짐
folder = localai._folder(drew['message_id'])
assert os.path.isdir(folder)
localai.delete_thread(ME, first['thread_id'])
assert not os.path.exists(folder)
refused(lambda: localai.thread(ME, first['thread_id']), '없는 대화')
print('로컬 AI: 서명·켜기·대화·그림·소리·3D·취소·이어 보기·전원·외출 모드·블렌더 모두 통과')
