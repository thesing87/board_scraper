"""메모 화면(/memo/): 목록(고정 → 새 메모 · 다가오는 일 → 그 밖, 거르기·찾기) → 쓰기 창(저장은 위, 받는 사람·시간·고정 칩을 펼쳐 고름, 알림(몇 분 전)) →
메모 열기(읽음·체크·다시 알림·끝냄·지우기) → 지난 메모 → 설정(앱 안: 메모 알림 세 가지, 보관 일수, 홈 카드) → 휴대폰 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import board_admin
import common  # noqa: F401  (경로)
import tempfile, threading, socket, time
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, memo, photo_store
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()

ledger.people()
ledger.signup('예예', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '예예'))
with storage._db() as conn:
    U = {r['name']: {'id': r['id'], 'name': r['name'], 'admin': bool(r['is_admin'])} for r in conn.execute("SELECT * FROM ledger_users")}
me, yy = U['임기범'], U['예예']

o = Options()
for a in ['--headless=new', '--window-size=420,900']:
    o.add_argument(a)
d = Chrome(options=o)
board_admin(d, BASE)   # 대시보드·통계 등은 로그인해야 들어옴 (web_server.py SITE_LOCKED_PAGES)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
click = lambda sel: js("document.querySelector(arguments[0]).click()", sel)
cards = lambda: js("return [...document.querySelectorAll('#memos .sw')].map(s => Number(s.dataset.id))")
try:
    d.get(BASE + '/memo/'); time.sleep(1.5)
    assert vis('auth') and not vis('app')
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    pin = memo.add(yy, {'body': '와이파이 비번 1234', 'pinned': True})
    shop = memo.add(yy, {'kind': 'check', 'title': '퇴근길 장보기', 'items': ['우유', '계란', '대파', '두부', '휴지'], 'to': [me['id']]})
    old = memo.add(me, {'body': '그냥 메모'})
    d.refresh(); time.sleep(2)
    assert vis('app') and vis('list-view') and vis('mnav')
    # ---- 목록: 고정 → 새 메모(안 읽은 것) → 그 밖, 체크리스트는 4개까지 + 'n개 더'
    assert cards() == [pin, shop, old], cards()
    assert '나에게1' in txt('filters') and '새 메모 · 다가오는 일' in txt('memos') and '예정' in txt('filters') and '…1개 더' in txt('memos')
    assert js(f"return document.querySelector('.sw[data-id=\"{shop}\"] .memo').classList.contains('unread')")
    click('#filters [data-f="me"]'); time.sleep(.2)
    assert cards() == [shop]
    click('#filters [data-f="all"]'); click('#search-btn'); js("const s = document.getElementById('search'); s.value = '두부'; s.dispatchEvent(new Event('input'))"); time.sleep(.2)
    assert cards() == [shop]
    click('#search-x'); time.sleep(.2)
    assert cards() == [pin, shop, old]
    # ---- 체크칸의 누르는 자리: 44 x 36px (메모 왼쪽 끝부터 글씨 앞까지), 글씨는 메모 열기
    hit = js("const b = document.querySelector(arguments[0]), r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;"
             " const at = (dx, dy) => { const e = document.elementFromPoint(x + dx, y + dy); return !!e && e.closest('[data-check]') === b; };"
             " return [at(-23, 0), at(19, 0), at(0, -17), at(0, 17), at(26, 0)]", f'.sw[data-id="{shop}"] [data-check]')
    assert hit == [True, True, True, True, False], hit
    # ---- 목록에서 바로 체크 (누가 했는지)
    click(f'.sw[data-id="{shop}"] [data-check]'); time.sleep(1)
    with storage._db() as conn:
        assert conn.execute("SELECT checked_by FROM memo_items WHERE memo_id = ? ORDER BY position LIMIT 1", (shop,)).fetchone()[0] == me['id']
    # ---- 열기: 읽음이 되고, 뒤로 가면 목록
    click(f'.sw[data-id="{shop}"] .memo'); time.sleep(1)
    assert vis('detail-view') and js("return location.hash") == f'#m{shop}' and '🔒 나에게' in txt('detail-to'), txt('detail-to')
    assert '퇴근길 장보기' in txt('detail') and '시간없음' in txt('detail') and '고치기' in txt('detail-acts')   # 관리자는 고칠 수 있음
    time.sleep(.5)
    with storage._db() as conn:
        assert conn.execute("SELECT 1 FROM memo_reads WHERE memo_id = ? AND user_id = ?", (shop, me['id'])).fetchone()
    # 열어 본 화면에서는 글씨를 눌러도 체크 (다시 누르면 풀림)
    second = lambda: js("return document.querySelectorAll('#detail .cl li')[1].classList.contains('on')")
    assert not second()
    click('#detail .cl li:nth-child(2) .it'); time.sleep(.8)
    assert second()
    with storage._db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM memo_items WHERE memo_id = ? AND checked_by = ?", (shop, me['id'])).fetchone()[0] == 2
    click('#detail .cl li:nth-child(2) .it'); time.sleep(.8)
    assert not second()
    # 다시 알림 (나에게만): 1시간 뒤
    click('#detail-acts [data-d="snooze"]'); time.sleep(.2)
    assert vis('snooze-row')
    click('#snooze-row [data-snooze="60"]'); time.sleep(1)
    assert '나에게 다시 알림' in txt('detail') and not vis('snooze-row'), txt('detail')
    assert js('return window.ledgerBack()') is True; time.sleep(.5)
    assert vis('list-view') and js("return location.hash") == ''
    # ---- 쓰기: 체크리스트 + 받는 사람(예예) + 내일 8시 + 매주 + 고정
    click('#add-btn'); time.sleep(.3)
    assert vis('sheet-wrap') and js('return window.appBusy()')
    click('#sh-kind [data-kind="check"]')
    js("document.getElementById('sh-title-in').value = '주말 장보기'")
    for i, t in enumerate(['사과', '휴지']):
        js(f"const e = document.querySelector('#sh-items [data-item=\"{i}\"]'); e.value = '{t}'; e.dispatchEvent(new Event('input', {{bubbles: true}}))")
    assert js("return document.querySelectorAll('#sh-items input').length") == 3
    # 저장은 맨 위, 받는 사람·시간·고정은 접힌 칩 → 누른 것만 펼침
    assert js("return document.getElementById('sh-save').closest('.sh-top') !== null") and not vis('pn-to') and not vis('pn-when')
    assert txt('opt-to') == '👥 모두' and txt('opt-when') == '🕒 시간', (txt('opt-to'), txt('opt-when'))
    click('#opt-to'); time.sleep(.1)
    assert vis('pn-to') and not vis('pn-when')
    click(f'#sh-to [data-to="{yy["id"]}"]'); time.sleep(.1)
    assert '예예와 나만 볼 수 있어요' in txt('sh-to-note') and "'새 메모' 알림" in txt('sh-to-note'), txt('sh-to-note')
    click('#opt-when'); time.sleep(.1)
    assert vis('pn-when') and not vis('pn-to') and '🔒 예예' in txt('opt-to') and js("return document.getElementById('opt-to').classList.contains('set')")
    click('#sh-quick [data-q="m8"]'); time.sleep(.1)
    assert vis('sh-when')
    # 날짜는 한 줄 전체에 요일까지 (휴대폰에서 잘리지 않게), 시각·반복은 아랫줄
    assert js(r"return /^\d{4}\. \d{1,2}\. \d{1,2}\. \([일월화수목금토]\)$/.test(document.getElementById('sh-date-label').textContent)"), txt('sh-date-label')
    assert js("return document.querySelector('.date-box').offsetWidth > document.getElementById('sh-time').offsetWidth * 1.8")
    js("const r = document.getElementById('sh-repeat'); r.value = 'week'; r.dispatchEvent(new Event('change'))")
    # 알림: 시간을 정하면 보이고 기본은 정시. 30분 전을 더하고, 직접 2시간 전을 넣고, 정시는 뺌 → 알릴 때 안내
    assert vis('sh-alert-box') and js("return [...document.querySelectorAll('#sh-alerts .sg.on')].map(b => b.textContent)") == ['정시']
    click('#sh-alerts [data-al="30"]'); click('#sh-alerts [data-al="custom"]'); time.sleep(.1)
    assert vis('sh-alert-cust')
    js("document.getElementById('sh-alert-n').value = '2'; document.getElementById('sh-alert-u').value = '60'")
    click('#sh-alert-add'); click('#sh-alerts [data-al="0"]'); time.sleep(.1)
    assert js("return [...document.querySelectorAll('#sh-alerts .sg.on')].map(b => b.textContent)") == ['30분 전', '2시간 전 ✕'], txt('sh-alerts')
    assert '06:00' in txt('sh-alert-hint') and '07:30' in txt('sh-alert-hint'), txt('sh-alert-hint')
    assert '🔔 2시간 전, 30분 전' in txt('opt-when') and '매주' in txt('opt-when'), txt('opt-when')
    click('#opt-pin'); time.sleep(.1)
    assert txt('opt-pin') == '📌 고정'
    click('#sh-save'); time.sleep(1.5)
    assert not vis('sheet-wrap')
    with storage._db() as conn:
        m = conn.execute("SELECT * FROM memos WHERE title = '주말 장보기'").fetchone()
        assert m and m['kind'] == 'check' and m['private'] == 1 and m['pinned'] == 1 and m['repeat'] == 'week' and m['remind_at'].endswith(' 08:00') and m['alerts'] == '30,120', dict(m)
        assert [r[0] for r in conn.execute("SELECT text FROM memo_items WHERE memo_id = ? ORDER BY position", (m['id'],))] == ['사과', '휴지']
    weekend = m['id']
    assert cards()[:2] == [pin, weekend] or cards()[:2] == [weekend, pin], cards()
    assert '매주' in js(f"return document.querySelector('.sw[data-id=\"{weekend}\"]').textContent")
    assert '🔔2' in js(f"return document.querySelector('.sw[data-id=\"{weekend}\"]').textContent")
    # 빈 글은 거절
    click('#add-btn'); click('#sh-save'); time.sleep(.8)
    assert vis('sheet-wrap') and '메모 내용을 써 주세요' in txt('sh-msg')
    assert js('return window.ledgerBack()') is True and not vis('sheet-wrap')
    # ---- 고치기: 글 메모를 바꿈
    click(f'.sw[data-id="{old}"] .memo'); time.sleep(.6)
    click('#detail-acts [data-d="edit"]'); time.sleep(.3)
    assert vis('sheet-wrap') and txt('sh-title') == '메모 고치기' and js("return document.getElementById('sh-body').value") == '그냥 메모'
    js("document.getElementById('sh-body').value = '고친 메모'"); click('#sh-save'); time.sleep(1.2)
    assert '고친 메모' in txt('detail')
    # ---- 사진: 앱(1.51)처럼 원본 + 바로 뒤 미리보기('….yeyeview.jpg')를 넘기면 한 장으로, 미리보기로 보기용을 만들고 원본은 그대로 올림
    click('#detail-acts [data-d="edit"]'); time.sleep(.3)
    d.execute_async_script("""const done = arguments[arguments.length - 1];
        const mk = (w, h, type, name) => new Promise(r => { const c = document.createElement('canvas'); c.width = w; c.height = h;
            const g = c.getContext('2d'); g.fillStyle = '#3a6'; g.fillRect(0, 0, w, h); c.toBlob(b => r(new File([b], name, { type })), type); });
        Promise.all([mk(600, 200, 'image/png', '원본.png'), mk(300, 100, 'image/jpeg', '1_0.yeyeview.jpg')]).then(files => {
            const dt = new DataTransfer(); files.forEach(f => dt.items.add(f)); const i = document.getElementById('photo-file');
            i.files = dt.files; i.dispatchEvent(new Event('change')); setTimeout(done, 1500); });""")
    assert js("return document.querySelectorAll('#sh-photos .ph-wrap').length") == 1, txt('sh-photos')
    click('#sh-save'); time.sleep(2)
    with storage._db() as conn:
        p = conn.execute("SELECT id, orig_name, orig_type, orig_size FROM memo_photos WHERE memo_id = ?", (old,)).fetchone()
    assert p and p['orig_name'] == '원본.png' and p['orig_type'] == 'image/png', dict(p or {})
    with open(photo_store.orig_path(memo.PHOTO_DIR, p['id']), 'rb') as f:
        assert len(f.read()) == p['orig_size']
    click('#detail [data-pv="0"]'); time.sleep(.8)
    assert vis('pv') and vis('pv-dl') and js("return document.getElementById('pv-img').naturalWidth") == 300   # 보기용 (미리보기에서)
    js("""const r = document.getElementById('pv').getBoundingClientRect();
        document.getElementById('pv').dispatchEvent(new WheelEvent('wheel', { deltaY: -500, clientX: r.width / 2, clientY: r.height / 2, bubbles: true, cancelable: true }))""")
    time.sleep(1)
    assert js("return document.getElementById('pv-img').src").endswith(f"/api/ledger/memo-photo/{p['id']}_o.jpg")
    assert js("return document.getElementById('pv-img').naturalWidth") == 600   # 확대하면 원본
    js("window.LedgerApp = { download: u => { window.__dl = u; } }"); click('#pv-dl')
    assert js("return window.__dl").endswith(f"/api/ledger/memo-photo/{p['id']}_o.jpg?dl=1")
    js("delete window.LedgerApp")
    js("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))"); time.sleep(.2)
    assert not vis('pv')
    # ---- 끝냄 → 지난 메모, 다시 꺼내기
    click('#detail-acts [data-d="done"]'); time.sleep(1.2)
    assert vis('list-view') and old not in cards()
    click('#mnav [data-mv="past"]'); time.sleep(1)
    assert vis('past-view') and '고친 메모' in txt('past') and '내가 끝냄' in txt('past'), txt('past')
    click(f'#past .sw[data-id="{old}"] .memo'); time.sleep(.6)
    assert vis('detail-view') and '다시 꺼내기' in txt('detail-acts')
    click('#detail-acts [data-d="undone"]'); time.sleep(1)
    assert '끝냄' in txt('detail-acts')
    # ---- 연 화면에서 글씨를 눌러 다 체크하면 저절로 끝냄 (목록으로). 지난 메모에서는 글씨를 눌러도 안 풀림 (칸만, 누르는 자리도 칸 크기)
    # 안내는 화면 아래(＋ 메모 버튼 위)에 떠서 목록이 길어도 보이고, 다시 읽어도 안 지워짐. 주소의 #m도 되돌려서 뒤로가기가 헛돌지 않음
    toast = lambda: js("const t = document.querySelector('.nav-toast'); if (!t || !t.classList.contains('is-shown')) return ''; const r = t.getBoundingClientRect();"
                       " return r.top >= 0 && r.bottom <= document.getElementById('add-btn').getBoundingClientRect().top ? t.textContent : '가려짐'")
    one = memo.add(me, {'kind': 'check', 'title': '건전지 사기', 'items': ['건전지']})
    d.get(BASE + '/memo/'); time.sleep(1.5)
    click(f'.sw[data-id="{one}"] .memo'); time.sleep(.6)
    click('#detail .cl .it'); time.sleep(1.2)
    assert vis('list-view') and one not in cards(), cards()
    assert toast() == '다 끝냈어요 · 지난 메모로 옮겼어요', toast()
    assert js("return location.hash") == '' and js("return window.ledgerBack()") is False
    click('#mnav [data-mv="past"]'); time.sleep(1)
    assert js("const b = document.querySelector(arguments[0]), r = b.getBoundingClientRect(); return document.elementFromPoint(r.left - 6, r.top + r.height / 2).closest('[data-check]')", f'#past .sw[data-id="{one}"] [data-check]') is None
    click(f'#past .sw[data-id="{one}"] .memo'); time.sleep(.6)
    assert vis('detail-view') and '다시 꺼내기' in txt('detail-acts'), txt('detail-acts')
    click('#detail .cl .it'); time.sleep(.8)
    assert '다시 꺼내기' in txt('detail-acts') and js("return document.querySelector('#detail .cl li').classList.contains('on')")
    memo.delete(me, one)
    # ---- 목록에서 체크해도 그 메모는 제자리 (손가락 밑에 다른 메모가 오지 않게), 다른 화면에 갔다 오면 읽은 메모 자리로
    low = memo.add(yy, {'body': '먼저 온 메모'})
    buy = memo.add(yy, {'kind': 'check', 'title': '이어서 체크', 'items': ['하나', '둘', '셋']})
    d.get(BASE + '/memo/'); time.sleep(1.5)
    pair = lambda: [i for i in cards() if i in (low, buy)]
    ons = lambda: js(f"return [...document.querySelectorAll('.sw[data-id=\"{buy}\"] [data-check]')].map(b => b.classList.contains('on'))")
    assert pair() == [buy, low], cards()
    # 다시 읽는 사이에 둘째 칸을 누름 (그 체크는 서버에 0.5초 늦게 닿음): 먼저 읽은 옛 내용이 둘째 칸을 풀어 보이지 않음
    js("const id = arguments[0], box = i => document.querySelectorAll(`.sw[data-id=\"${id}\"] [data-check]`)[i], real = window.fetch; let tapped = false;"
       " window.fetch = async (u, o) => { const post = !!(o && o.method === 'POST'); if (post && tapped) await new Promise(r => setTimeout(r, 500));"
       " const r = real(u, o); if (!post && !tapped) { tapped = true; box(1).click(); } return r; }; box(0).click();", buy)
    time.sleep(.4); assert ons() == [True, True, False], ons()
    time.sleep(1.2); assert ons() == [True, True, False] and pair() == [buy, low], (ons(), pair())
    with storage._db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM memo_items WHERE memo_id = ? AND checked_by = ?", (buy, me['id'])).fetchone()[0] == 2
    click('#mnav [data-mv="set"]'); time.sleep(.3); click('#mnav [data-mv="list"]'); time.sleep(.5)
    assert pair() == [low, buy], cards()
    # 목록에서 다 체크: 안내가 2.5초 떴다 사라짐
    click(f'.sw[data-id="{buy}"] [data-check]:not(.on)'); time.sleep(1.5)
    assert buy not in cards() and toast() == '다 끝냈어요 · 지난 메모로 옮겼어요', (cards(), toast())
    time.sleep(2.5); assert toast() == ''
    # 그사이 지워진 메모를 체크: 이유를 알려 줌
    gone = memo.add(yy, {'kind': 'check', 'title': '곧 지울 메모', 'items': ['하나', '둘']})
    d.get(BASE + '/memo/'); time.sleep(1.5)
    memo.delete(yy, gone)
    click(f'.sw[data-id="{gone}"] [data-check]'); time.sleep(.8)
    assert gone not in cards() and toast() not in ('', '가려짐'), (cards(), toast())
    print('CHECK IN LIST OK', toast())
    memo.delete(yy, low); memo.delete(yy, buy)
    d.get(BASE + '/memo/'); time.sleep(1.5)
    # ---- 밀어서 나온 단추로 지우기 (확인 창은 받아들임)
    js("window.confirm = () => true")
    js("history.replaceState(null, '', location.pathname); window.dispatchEvent(new PopStateEvent('popstate'))"); time.sleep(.5)
    js(f"const s = document.querySelector('.sw[data-id=\"{old}\"]'); s.classList.add('open'); s.querySelector('[data-act=\"del\"]').click()"); time.sleep(1.2)
    assert old not in cards()
    # 남의 메모에는 지우기 단추가 없음 (예예가 쓴 고정 메모: 관리자는 있음 → 예예로 확인은 API 시험에서)
    # ---- 설정 (브라우저): 휴대폰 알림 안내, 보관 일수, 홈 카드
    click('#mnav [data-mv="set"]'); time.sleep(.5)
    assert vis('set-view') and vis('push-web') and not vis('push-card') and js("return document.getElementById('keep-days').value") == '30'
    js("const k = document.getElementById('keep-days'); k.value = '90'; k.dispatchEvent(new Event('change'))"); time.sleep(.8)
    with storage._db() as conn:
        assert storage._get_meta(conn, 'memo_keep_days') == '90'
    click('#home-card'); time.sleep(.1)
    assert js("return localStorage.getItem('home_memo_hidden')") == '1'
    click('#home-card')
    # ---- 다른 앱의 '공유하기'(앱 1.57): 글·사진으로 새 메모 작성 창을 채워 엶 (사진은 앱이 /__yeye_share/로 내줌 → 여기선 blob 주소로)
    click('#mnav [data-mv="list"]'); time.sleep(.4)
    d.execute_async_script("""const done = arguments[arguments.length - 1];
        const mk = (w, h, type) => new Promise(r => { const c = document.createElement('canvas'); c.width = w; c.height = h;
            const g = c.getContext('2d'); g.fillStyle = '#a36'; g.fillRect(0, 0, w, h); c.toBlob(r, type); });
        Promise.all([mk(500, 250, 'image/png'), mk(250, 125, 'image/jpeg')]).then(blobs => {
            // 앱(shouldInterceptRequest)이 하는 일: 같은 사이트 /__yeye_share/<번호>/… 에 받은 사진을 내줌
            const real = window.fetch;
            window.fetch = (u, o) => { const m = /^\\/__yeye_share\\/(\\d+)\\//.exec(u); return m ? Promise.resolve(new Response(blobs[m[1]])) : real(u, o); };
            window.appShareMemo({ text: '공유한 글\\nhttps://example.com/a', more: 1, photos: [
                { url: '/__yeye_share/0/1_0.png', name: '공유.png', type: 'image/png' },
                { url: '/__yeye_share/1/1_0.yeyeview.jpg', name: '공유.png.yeyeview.jpg', type: 'image/jpeg' }] });
            setTimeout(done, 1800); });""")
    assert vis('sheet-wrap') and txt('sh-title') == '새 메모'
    assert js("return document.getElementById('sh-body').value") == '공유한 글\nhttps://example.com/a'
    assert js("return document.querySelectorAll('#sh-photos .ph-wrap').length") == 1, txt('photo-msg')
    assert '4장까지' in txt('photo-msg'), txt('photo-msg')   # 앱이 다 넘기지 못한 사진이 있음
    click('#sh-save'); time.sleep(2)
    with storage._db() as conn:
        r = conn.execute("SELECT id, body FROM memos ORDER BY id DESC LIMIT 1").fetchone()
        p = conn.execute("SELECT orig_name, orig_type FROM memo_photos WHERE memo_id = ?", (r['id'],)).fetchone()
    assert r['body'] == '공유한 글\nhttps://example.com/a' and p and p['orig_name'] == '공유.png' and p['orig_type'] == 'image/png', (dict(r), dict(p or {}))
    # 쓰던 새 글 메모가 열려 있으면 거기에 덧붙임
    js("history.replaceState(null, '', location.pathname); window.dispatchEvent(new PopStateEvent('popstate'))"); time.sleep(.4)
    click('#add-btn'); time.sleep(.3)
    js("document.getElementById('sh-body').value = '쓰던 것'")
    assert js("return window.appShareMemo({ text: '더한 것', photos: [] })") is True
    time.sleep(.3)
    assert js("return document.getElementById('sh-body').value") == '쓰던 것\n더한 것'
    assert js('return window.ledgerBack()') is True and not vis('sheet-wrap')
    print('MEMO PAGE OK')

    # ---- 앱 안 (YeYe홈 1.37 흉내): 메모 알림 세 가지, 안 읽은 수를 앱에 알림, 알림을 누르면 그 메모
    d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': "window.__calls = []; window.__p = {memoPush: true, memoAlarm: true, memoNew: false, memoDone: true, notifyAllowed: true}; "
        "window.LedgerApp = {version: () => '1.37', phoneState: () => JSON.stringify(window.__p), "
        "setMemoPushOn: (k, v) => { window.__calls.push(k + ':' + v); }, setMemoBadge: n => window.__calls.push('badge:' + n), loggedIn: () => {}, "
        "barPinned: () => JSON.stringify(JSON.parse(sessionStorage.getItem('bar') || '[]')), refreshBar: () => window.__calls.push('refresh'), barShared: () => true, "
        "setBarPin: (id, on, t, b) => { let a = JSON.parse(sessionStorage.getItem('bar') || '[]').filter(x => x !== id); if (on) a.push(id); "
        "sessionStorage.setItem('bar', JSON.stringify(a)); window.__calls.push('bar:' + id + ':' + on + ':' + t + ':' + b); }};"})
    memo.add(yy, {'body': '새로 온 메모', 'to': [me['id']]})
    d.get(BASE + '/stats/'); time.sleep(.5)
    d.get(BASE + '/memo/#settings'); time.sleep(2)
    assert not js("return document.querySelector('.site-top').offsetHeight > 0")
    assert vis('push-card') and not vis('push-web')
    assert js("return [document.getElementById('ps-alarm').checked, document.getElementById('ps-new').checked, document.getElementById('ps-done').checked]") == [True, False, True]
    click('#ps-new'); time.sleep(.4)
    assert 'new:true' in js("return window.__calls") and 'badge:2' in js("return window.__calls"), js("return window.__calls")
    js("window.appOpenMemo(arguments[0])", shop); time.sleep(1)
    assert vis('detail-view') and js("return location.hash") == f'#m{shop}'
    # ---- 알림바 고정 (모두에게, 1.48): 단추 → 서버에 고정 + 앱에 제목(체크/전체)·남은 항목, 열기 화면과 목록에 표시, 다시 누르면 내림
    assert 'refresh' in js("return window.__calls"), js("return window.__calls")      # 1.48은 고정한 것이 없어도 서버에 맞춤
    js("window.__calls = []")
    click('#detail-acts [data-d="bar"]'); time.sleep(.3)
    assert vis('bar-row') and not js("return window.__calls").count('bar')      # 먼저 모두에게·나에게만 고름
    click('#bar-row [data-bar="all"]'); time.sleep(1)
    calls = js("return window.__calls")
    assert any(c.startswith(f'bar:{shop}:true:퇴근길 장보기 · 1/5:☐ 계란 · ☐ 대파') for c in calls), calls
    assert '모두의 알림바에 고정 중 · 내가 고정' in txt('detail') and js("return document.querySelector('#detail-acts [data-d=\"bar\"]').classList.contains('on')")
    assert '모두의 알림바에 고정했어요' in txt('detail-msg')
    with storage._db() as conn:
        assert conn.execute("SELECT bar, bar_by FROM memos WHERE id = ?", (shop,)).fetchone()[:] == (1, me['id'])
    d.refresh(); time.sleep(2)
    assert 'refresh' in js("return window.__calls"), js("return window.__calls")      # 다시 읽으면 앱도 새로
    js("history.replaceState(null, '', location.pathname); window.dispatchEvent(new PopStateEvent('popstate'))"); time.sleep(.5)
    assert '📌 알림바' in js(f"return document.querySelector('.sw[data-id=\"{shop}\"]').textContent")
    js("window.appOpenMemo(arguments[0])", shop); time.sleep(1)
    click('#detail-acts [data-d="bar"]'); time.sleep(1)     # 고정한 것은 바로 내림
    assert js("return sessionStorage.getItem('bar')") == '[]' and '고정 중' not in txt('detail') and not vis('bar-row')
    with storage._db() as conn:
        assert conn.execute("SELECT bar FROM memos WHERE id = ?", (shop,)).fetchone()[0] == 0
    # 나에게만
    click('#detail-acts [data-d="bar"]'); time.sleep(.3)
    click('#bar-row [data-bar="me"]'); time.sleep(1)
    assert '내 알림바에만 고정 중' in txt('detail') and '내 알림바에 고정했어요' in txt('detail-msg') and not vis('bar-row')
    assert js("return sessionStorage.getItem('bar')") == f'[{shop}]'
    with storage._db() as conn:
        assert conn.execute("SELECT bar FROM memos WHERE id = ?", (shop,)).fetchone()[0] == 0
        assert conn.execute("SELECT user_id FROM memo_bar_users WHERE memo_id = ?", (shop,)).fetchone()[0] == me['id']
    assert not next(x for x in memo.state(yy)['memos'] if x['id'] == shop)['bar']      # 쓴 사람(예예)에게는 안 뜸
    click('#detail-acts [data-d="bar"]'); time.sleep(1)
    assert '고정 중' not in txt('detail') and '내 알림바에서 내렸어요' in txt('detail-msg')
    with storage._db() as conn:
        assert not conn.execute("SELECT 1 FROM memo_bar_users WHERE memo_id = ?", (shop,)).fetchone()
    # ---- 휴대폰 폭: 넘침 없음
    d.set_window_size(375, 812); time.sleep(.3)
    js("history.replaceState(null, '', location.pathname); window.dispatchEvent(new PopStateEvent('popstate'))"); time.sleep(.5)
    assert js("return document.documentElement.scrollWidth <= window.innerWidth"), '가로 넘침'
    click('#add-btn'); time.sleep(.3)
    assert js("return document.querySelector('.sheet').scrollWidth <= document.querySelector('.sheet').clientWidth"), '쓰기 창 가로 넘침'
    print('MEMO APP OK')
finally:
    d.quit()
    srv.shutdown()
