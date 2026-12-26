"""가계부 매달 반복 결제 화면: 입력 창의 '🔁 매달 반복'(날짜 칸의 날로 시작) → 내역 줄의 🔁 → 반복이 넣은 기록 고치기의
'매월 N일 반복 · 반복 결제 고치기 ›'·'다음 달부터도' → 설정 > 반복 결제(목록·고치기·멈추기·지우기·＋ 추가) → 확인할 결제의
'이미 기록됨' 안내, 휴대폰 넘침 없음. 스크린샷은 tests/_shots/ledger_recurring/"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, time
from datetime import date, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

SHOTS = common.shot_dir('ledger_recurring')
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
T = date.today()
TODAY = T.isoformat()

o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source':
    "const mm = window.matchMedia.bind(window); window.matchMedia = q => /pointer:\\s*coarse/.test(q) ? mm('(max-width: 0px)') : mm(q);"})
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
def typ(i, v):
    js("const e = document.getElementById(arguments[0]); e.value = arguments[1]; e.dispatchEvent(new Event('input', {bubbles: true}))", i, v)
def click(sel):
    js("document.querySelector(arguments[0]).click()", sel)
def until(cond):
    """될 때까지 (많아야 10초). 정한 시간만 쉬면 PC가 바쁠 때 저장이 끝나기 전에 확인함. 끝내 안 되면 바로 뒤의 assert가 알려 줌"""
    end = time.time() + 10
    while not cond() and time.time() < end:
        time.sleep(.1)
def save(sel='#save'):
    """저장(또는 묻는 창의 단추)을 누르고 입력 창이 닫힐 때까지. 같은 반복이 있으면 묻는 창이 뜰 때까지"""
    click(sel); time.sleep(.2)
    until(lambda: not vis('sheet-wrap') or (sel == '#save' and vis('ask-wrap')))
    time.sleep(.8)   # 목록을 다시 읽어 그릴 때까지
def shot(name):
    d.save_screenshot(os.path.join(SHOTS, name + '.png'))
def recs():
    with storage._db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM ledger_recurring ORDER BY id")]
def entries():
    with storage._db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM ledger_entries ORDER BY id")]
try:
    js_token = common.admin_device(d, BASE)   # 관리자로 로그인한 쿠키 (관리자 암호는 없음)
    d.get(BASE + '/ledger/'); time.sleep(1)
    js("localStorage.setItem('admin_token', arguments[0])", js_token)
    d.get(BASE + '/ledger/'); time.sleep(2)
    assert vis('app')

    # ---- 입력 창: '🔁 매달 반복'은 처음엔 꺼짐, 켜면 매월 (날짜 칸의 날)일
    click('#fab'); time.sleep(.3)
    # 분류는 고른 것 한 칸 (그림 · 이름 ⌄), 누르면 목록이 펼쳐지고 고르면 접힘
    assert vis('cat-pick') and not vis('cat-list') and '식비' in txt('cat-pick') and '🍚' in txt('cat-pick'), txt('cat-pick')
    click('#cat-pick'); time.sleep(.2)
    assert vis('cat-list') and vis('cat-edit') and js("return document.getElementById('cat-pick').getAttribute('aria-expanded')") == 'true'
    shot('0_cat_open')
    click('#cats [data-cat]:nth-child(2)'); time.sleep(.2)
    assert not vis('cat-list') and '카페' in txt('cat-pick') and '☕' in txt('cat-pick')
    click('#cat-pick'); time.sleep(.2); click('#cats [data-cat]:nth-child(4)'); time.sleep(.2)   # 생활
    assert not vis('cat-list') and '생활' in txt('cat-pick')
    assert vis('rp-new') and not vis('rp-linked') and not vis('rp-day-wrap')
    click('#rp-check'); time.sleep(.1)
    assert vis('rp-day-wrap') and js("return document.getElementById('rp-day').value") == str(T.day)
    # 시간은 09:00, '쉬는 날이면 다음 평일에'는 지출이면 켜고 수입이면 끔 (직접 누르기 전까지)
    skip_on = lambda: js("return document.getElementById('rp-skip').checked")
    assert vis('rp-at') and vis('rp-skip-row') and js("return document.getElementById('rp-at').value") == '09:00' and skip_on()
    click('#kind-income'); time.sleep(.1); assert not skip_on()
    click('#kind-expense'); time.sleep(.1); assert skip_on()
    click('#rp-check'); time.sleep(.1); assert not vis('rp-skip-row') and not vis('rp-at')
    click('#rp-check'); time.sleep(.1); assert vis('rp-skip-row')
    click('#cat-pick'); time.sleep(.2); click('#cats [data-cat]:nth-child(4)'); time.sleep(.2)   # 다시 생활
    # 날짜를 바꾸면 따라감 (직접 고르기 전까지)
    other = T.replace(day=15 if T.day != 15 else 16)
    js("const e = document.getElementById('used-on'); e.value = arguments[0]; e.dispatchEvent(new Event('change', {bubbles: true}))", other.isoformat())
    assert js("return document.getElementById('rp-day').value") == str(other.day)
    js("const e = document.getElementById('used-on'); e.value = arguments[0]; e.dispatchEvent(new Event('change', {bubbles: true}))", TODAY)
    js("const e = document.getElementById('rp-day'); e.value = '25'; e.dispatchEvent(new Event('change', {bubbles: true}))")
    typ('amount', '55000'); typ('memo', '신한은행 자동이체')
    shot('1_entry_repeat')
    save()
    assert not vis('sheet-wrap')
    r = recs()
    assert (r[0]['at'], r[0]['skip_off']) == ('09:00', 1), r
    assert len(r) == 1 and (r[0]['day'], r[0]['amount'], r[0]['memo']) == (25, 55000, '신한은행 자동이체'), r
    first = entries()[-1]
    assert first['recurring_id'] == r[0]['id']
    # 내역 줄에 🔁
    assert js(f"return !!document.querySelector('[data-entry=\"{first['id']}\"] .rp-mark')")

    # ---- 반복이 넣은 기록 고치기: '매월 25일 반복 · 반복 결제 고치기 ›', 이름을 바꾸면 다음 달부터도
    click(f'[data-entry="{first["id"]}"]'); time.sleep(.5)
    assert vis('rp-linked') and not vis('rp-new') and '매월 25일 09:00 반복' in txt('rp-linked-text')
    assert js("return document.getElementById('rp-future').checked")
    typ('memo', 'XX 보험')
    shot('2_edit_linked')
    save()
    assert recs()[0]['memo'] == 'XX 보험'
    # 날짜만 바꾸면 반복은 그대로
    click(f'[data-entry="{first["id"]}"]'); time.sleep(.5)
    typ('amount', '60000'); click('#rp-future')   # 이번만 (체크 끔)
    save()
    assert recs()[0]['amount'] == 55000 and entries()[-1]['amount'] == 60000

    # ---- '반복 결제 고치기 ›' → 설정 > 반복 결제, 그 반복이 펼쳐짐
    click(f'[data-entry="{first["id"]}"]'); time.sleep(.5)
    click('#rp-open'); time.sleep(.8)
    assert not vis('sheet-wrap') and vis('set-view') and txt('set-title') == '반복 결제'
    assert '매월 25일' in txt('rec-list') and 'XX 보험' in txt('rec-list') and vis('rec-amount')
    shot('3_settings_open')
    typ('rec-amount', '57000')
    # 25일 → 28일. 25일보다 앞날로 바꾸면 그 날이 이미 지난 날짜(예: 20일로, 오늘이 20~24일)에는 이번 달 것을 바로 넣어 기록이 하나 늘어남
    js("document.getElementById('rec-day').value = '28'")
    click('[data-rec-save]'); until(lambda: not js("return !!document.getElementById('rec-amount')"))
    assert (recs()[0]['amount'], recs()[0]['day']) == (57000, 28) and not js("return !!document.getElementById('rec-amount')")
    assert '57,000원' in txt('rec-list') and '매월 28일' in txt('rec-list')
    # ---- 쉬는 날이면 다음 평일에: 다음에 나갈 날을 고치는 칸에 맞춰 바로 보여 줌. 그날을 공휴일로 만들어 두고 봄
    nxt = date.fromisoformat(recs()[0]['next_on'])
    with storage._db() as conn, conn:
        conn.execute("INSERT OR REPLACE INTO holidays(day, name) VALUES(?, '1월1일')", (nxt.isoformat(),))
        hol = {r[0] for r in conn.execute("SELECT day FROM holidays")}
    pay = nxt
    while pay.weekday() >= 5 or pay.isoformat() in hol:
        pay += timedelta(days=1)
    dw = lambda x: f"{x.month}/{x.day}({'월화수목금토일'[x.weekday()]})"
    def put(i, v):
        js("const e = document.getElementById(arguments[0]); if (e.type === 'checkbox') e.checked = arguments[1]; else e.value = arguments[1];"
           " e.dispatchEvent(new Event('input', {bubbles: true}))", i, v)
    d.get(BASE + '/ledger/'); time.sleep(1.5)
    click('#set-open'); time.sleep(.4); click('[data-tab="repeat"]'); time.sleep(.4)
    assert f'매월 28일 09:00 · 생활 · 다음 {dw(pay)}' in txt('rec-list'), txt('rec-list')   # 내 것이라 이름은 없음
    assert js("return !!document.querySelector('.rec-next.moved')")
    click('.rec-row'); time.sleep(.3)
    assert txt('rec-next') == f'다음 {dw(pay)} 09:00 · {dw(nxt)}은 신정이라 미뤄요', txt('rec-next')
    shot('3b_offday')
    put('rec-at', '18:30'); assert f'다음 {dw(pay)} 18:30' in txt('rec-next')
    put('rec-skip', False); assert txt('rec-next') == f'다음 {dw(nxt)} 18:30', txt('rec-next')
    put('rec-at', ''); assert not vis('rec-next')
    click('[data-rec-save]'); until(lambda: txt('rec-msg')); assert '시간' in txt('rec-msg'), txt('rec-msg')
    put('rec-at', '18:30')
    click('[data-rec-save]'); until(lambda: not js("return !!document.getElementById('rec-amount')"))
    assert (recs()[0]['at'], recs()[0]['skip_off']) == ('18:30', 0) and f'매월 28일 18:30 · 생활 · 다음 {dw(nxt)}' in txt('rec-list'), txt('rec-list')
    assert not js("return !!document.querySelector('.rec-next.moved')")
    click('.rec-row'); time.sleep(.3); put('rec-skip', True)
    click('[data-rec-save]'); until(lambda: not js("return !!document.getElementById('rec-amount')"))
    assert recs()[0]['skip_off'] == 1 and dw(pay) in txt('rec-list')
    # 멈추기 → '멈춤', 다시 시작
    click('.rec-row'); time.sleep(.3)
    click('[data-rec-pause]'); until(lambda: '멈춤' in txt('rec-list'))
    assert recs()[0]['paused'] == 1 and '멈춤' in txt('rec-list')
    shot('4_settings_paused')
    click('[data-rec-pause]'); until(lambda: recs()[0]['paused'] == 0); time.sleep(.5)
    assert recs()[0]['paused'] == 0
    # 설정 목록 줄에 개수
    click('#set-back'); time.sleep(.4)
    assert txt('row-repeat') == '1'

    # ---- '＋ 반복 결제 추가': 입력 창이 반복 켜진 채로
    click('[data-tab="repeat"]'); time.sleep(.4)
    click('#rec-add'); time.sleep(.8)
    assert vis('sheet-wrap') and js("return document.getElementById('rp-check').checked") and vis('rp-day-wrap')
    assert not js("return document.getElementById('app').classList.contains('settings-open')")
    click('#kind-income'); time.sleep(.2)
    typ('amount', '3000000'); typ('memo', '월급')
    save()
    assert len(recs()) == 2 and recs()[1]['memo'] == '월급' and (recs()[1]['at'], recs()[1]['skip_off']) == ('09:00', 0)

    # ---- 확인할 결제: 같은 금액·앞뒤 3일 안이면 '이미 기록됨 · 버려도 돼요'
    with storage._db() as conn, conn:
        uid = conn.execute("SELECT id FROM ledger_users WHERE is_admin = 1").fetchone()[0]
        conn.execute("""INSERT INTO ledger_inbox(user_id, raw, amount, merchant, card, used_on, used_time, created_at)
                        VALUES(?, '신한은행 자동이체 60,000원 출금', 60000, '신한은행 자동이체', '신한은행', ?, '09:00', ?)""", (uid, TODAY, storage._now()))
    d.get(BASE + '/ledger/'); time.sleep(2)
    assert vis('inbox-sec') and "이미 기록됨" in txt('inbox') and "'XX 보험'" in txt('inbox'), txt('inbox')
    shot('5_inbox_hint')
    # 금액이 조금 달라도 (그달 반복 기록 60,000원의 10% 안): 차이를 함께
    with storage._db() as conn, conn:
        conn.execute("UPDATE ledger_inbox SET amount = 58500")
    d.get(BASE + '/ledger/'); time.sleep(2)
    assert "이미 기록됨" in txt('inbox') and '1,500원 덜 나옴' in txt('inbox'), txt('inbox')
    with storage._db() as conn, conn:
        conn.execute("UPDATE ledger_inbox SET amount = 70000")
    d.get(BASE + '/ledger/'); time.sleep(2)
    assert "이미 기록됨" not in txt('inbox')

    # ---- 분석: 지난달엔 없던 분류는 '새로' 대신 빨간 동그라미 N (설명 줄에도)
    click('#views [data-view="ana"]'); time.sleep(.4)
    assert js("return [...document.querySelectorAll('#legend .lg-top .cmp-new')].map(e => e.textContent)")[:1] == ['N']
    assert '새로' not in txt('legend') and 'N 지난달엔 없던 분류' in txt('legend'), txt('legend')
    assert js("const e = document.querySelector('#legend .lg-top .cmp-new'), c = getComputedStyle(e); return [e.offsetWidth, c.borderRadius, c.color]") == [15, '50%', 'rgb(255, 255, 255)']
    shot('5b_analysis_new')
    # ---- 분석의 분류를 누르면 그 분류의 이번 달 상세 (아래에서 올라오는 창)
    me = {'id': uid, 'admin': True}
    life = first['category_id']
    ledger.add_entry(me, 12000, TODAY, life, '다이소')
    ledger.add_entry(me, 5000, T.replace(day=1).isoformat(), life, '세제')
    d.get(BASE + '/ledger/'); time.sleep(2)
    click('#views [data-view="ana"]'); time.sleep(.4)
    assert not vis('cd-wrap')
    click(f'#legend [data-cd="{life}"]'); time.sleep(.4)
    assert vis('cd-wrap') and '생활' in txt('cd-title') and f'{T.month}월' in txt('cd-title'), txt('cd-title')
    assert txt('cd-total') == '77,000원' and '3건' in txt('cd-stat') and '평균 25,667원' in txt('cd-stat') and '가장 큼 60,000원' in txt('cd-stat'), txt('cd-stat')
    assert 'N' in txt('cd-cmp') and '없던 분류' in txt('cd-cmp'), txt('cd-cmp')
    assert js("return [...document.querySelectorAll('#cd-list .memo')].map(e => e.textContent)") == ['XX 보험', '다이소', '세제']   # 큰 것부터
    import calendar
    assert js("return document.querySelectorAll('#cd-days i').length") == calendar.monthrange(T.year, T.month)[1]
    assert js("return document.querySelectorAll('#cd-days i[style]').length") == (1 if T.day == 1 else 2)   # 기록이 있는 날만 막대
    assert js("return [...document.querySelectorAll('#legend .lg')].filter(e => !e.classList.contains('dim')).length") == 1   # 고른 분류만 진하게
    shot('5c_category_detail')
    # 내 기록을 누르면 상세를 닫고 고치기
    js("[...document.querySelectorAll('#cd-list .it.mine')].find(e => e.textContent.includes('다이소')).click()"); time.sleep(.5)
    assert not vis('cd-wrap') and vis('sheet-wrap') and js("return document.getElementById('amount').value") == '12,000'
    assert not js("return [...document.querySelectorAll('#legend .lg.dim')].length")
    click('#entry-close'); time.sleep(.3)
    # 앱의 뒤로가기·바깥을 누르면 닫힘
    click(f'#legend [data-cd="{life}"]'); time.sleep(.3)
    assert js("return window.appBusy()") and js("return window.ledgerBack()") is True and not vis('cd-wrap')
    click(f'#legend [data-cd="{life}"]'); time.sleep(.3)
    js("document.getElementById('cd-wrap').dispatchEvent(new MouseEvent('click', {bubbles: true}))"); time.sleep(.2)
    assert not vis('cd-wrap') and not js("return document.documentElement.classList.contains('sheet-open')")
    click('#views [data-view="list"]'); time.sleep(.2)

    # ---- 같은 반복 결제 알림: 금액·날·메모가 같은 반복이 있으면 저장 전에 물음 ('기록만 넣기'·'반복도 만들기')
    def add_tkd():
        click('#fab'); time.sleep(.3); click('#rp-check'); time.sleep(.1)
        typ('amount', '170000'); typ('memo', '태권도'); js("document.getElementById('memo-dd').hidden = true")
        save()
    add_tkd()
    tkd = [r for r in recs() if r['memo'] == '태권도']
    assert len(tkd) == 1 and not vis('ask-wrap')
    n = len(entries())
    add_tkd()
    assert vis('ask-wrap') and txt('ask-title') == '같은 반복 결제가 이미 있어요' and '태권도' in txt('ask-entry') and txt('ask-yes') == '기록만 넣기'
    shot('8_dup_ask')
    save('#ask-yes')
    assert not vis('ask-wrap') and not vis('sheet-wrap') and len(entries()) == n + 1 and entries()[-1]['recurring_id'] is None
    assert len([r for r in recs() if r['memo'] == '태권도']) == 1
    plain = entries()[-1]['id']
    add_tkd()
    save('#ask-no')
    tkd = [r for r in recs() if r['memo'] == '태권도']
    assert len(tkd) == 2 and entries()[-1]['recurring_id'] == tkd[1]['id']
    # ---- 반복과 이어진 기록 지우기: 그 반복의 기록이 하나뿐이면 '반복 결제도 지우기'가 기본
    dup = entries()[-1]['id']
    click(f'[data-entry="{dup}"]'); time.sleep(.5); click('#edit-delete'); time.sleep(.3)
    assert vis('ask-wrap') and txt('ask-title') == '이 기록을 지울까요?' and '매달' in txt('ask-entry')
    assert js("return document.querySelector('#ask-opts input:checked').value") == 'rec' and '반복 결제도 지우기' in txt('ask-opts')
    shot('9_delete_only')
    save('#ask-yes')
    assert not vis('sheet-wrap') and [r['id'] for r in recs() if r['memo'] == '태권도'] == [tkd[0]['id']] and dup not in [e['id'] for e in entries()]
    # 여러 달 이어진 반복이면 '이 기록만'이 기본, Esc·뒤로가기는 아무것도 지우지 않고 묻는 창만 닫음
    with storage._db() as conn:
        conn.execute("UPDATE ledger_entries SET recurring_id = ? WHERE id = ?", (tkd[0]['id'], plain)); conn.commit()
    js("location.reload()"); time.sleep(2)
    click(f'[data-entry="{plain}"]'); time.sleep(.5); click('#edit-delete'); time.sleep(.3)
    assert js("return document.querySelector('#ask-opts input:checked').value") == 'one' and '반복 결제도 그만두기' in txt('ask-opts')
    shot('9b_delete_many')
    js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))"); time.sleep(.2)
    assert not vis('ask-wrap') and vis('sheet-wrap') and plain in [e['id'] for e in entries()]
    click('#edit-delete'); time.sleep(.3)
    assert js("return window.appBusy()") and js("return window.ledgerBack()") is True and not vis('ask-wrap') and vis('sheet-wrap')
    click('#edit-delete'); time.sleep(.3); save('#ask-yes')
    assert plain not in [e['id'] for e in entries()] and [r for r in recs() if r['id'] == tkd[0]['id']]
    click('#views [data-view="list"]'); time.sleep(.2)

    # ---- 휴대폰: 넘침 없음 (입력 창·설정)
    d.set_window_size(390, 844); time.sleep(.4)
    click('#fab'); time.sleep(.3); click('#rp-check'); time.sleep(.2)
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    shot('6_mobile_entry')
    click('#entry-close'); time.sleep(.3)
    # 저장 줄은 창 맨 아래에 붙어 늘 보임 (손가락 기기: 키패드까지 있어 창이 길어도), 고칠 때는 휴지통도
    js("document.documentElement.classList.add('touch')")
    click(f'[data-entry="{first["id"]}"]'); time.sleep(.5)
    foot = lambda: js("const s = document.getElementById('entry').getBoundingClientRect(), b = document.getElementById('save').getBoundingClientRect(),"
                      " t = document.getElementById('edit-delete').getBoundingClientRect();"
                      " return [b.top >= s.top && b.bottom <= s.bottom && b.bottom <= innerHeight, t.width > 0 && t.bottom <= innerHeight,"
                      " document.getElementById('entry').scrollHeight > document.getElementById('entry').clientHeight]")
    assert foot() == [True, True, False], foot()   # 처음 뜰 때 내용에 딱 맞음 (스크롤 없음)
    # 사진·수정 이력은 분류 줄에 (🕘 n을 누르면 그 아래에 이력)
    assert js("const r = document.getElementById('cat-pick').getBoundingClientRect(), p = document.getElementById('ph-add').getBoundingClientRect(),"
              " h = document.getElementById('hist').getBoundingClientRect(); return Math.abs(r.top - p.top) < 8 && Math.abs(r.top - h.top) < 8")
    assert not vis('hist-panel') and txt('hist-n') != ''
    click('#hist'); time.sleep(.3)
    assert vis('hist-panel') and '넣음' in txt('hist-list')
    shot('6a_mobile_hist_open')
    click('#hist'); time.sleep(.2)
    assert not vis('hist-panel') and foot() == [True, True, False]
    shot('6b_mobile_edit_top')
    js("document.getElementById('entry').scrollTop = 99999"); time.sleep(.2)
    assert foot()[:2] == [True, True], foot()
    js("document.getElementById('entry').scrollTop = 120"); time.sleep(.2)
    assert foot()[:2] == [True, True], foot()
    # 저장하지 못하면 저장 줄 안에 이유
    typ('amount', ''); click('#save'); time.sleep(.3)
    assert vis('entry-msg') and '금액' in txt('entry-msg')
    shot('6c_mobile_edit_msg')
    click('#entry-close'); time.sleep(.3)
    js("document.documentElement.classList.remove('touch')")
    click('#set-open'); time.sleep(.4); click('[data-tab="repeat"]'); time.sleep(.4); click('.rec-row'); time.sleep(.3)
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    assert js("const e = document.querySelector('.rec-ed'); return e.scrollWidth <= e.clientWidth + 1")
    shot('7_mobile_settings')
    d.set_window_size(360, 740); time.sleep(.3)   # 좁은 휴대폰: 날·시간이 한 줄에, 넘침 없음
    assert js("return document.documentElement.scrollWidth <= innerWidth") and js("const e = document.querySelector('.rec-ed'); return e.scrollWidth <= e.clientWidth + 1")
    assert js("const a = document.getElementById('rec-day').getBoundingClientRect(), b = document.getElementById('rec-at').getBoundingClientRect(); return Math.abs(a.top - b.top) < 3 && b.right <= innerWidth && b.width >= 110")
    shot('7b_mobile_360')
    d.set_window_size(390, 844); time.sleep(.3)
    # 지우기: 기록은 그대로
    n, before = len(entries()), {r['id'] for r in recs()}
    js("window.confirm = () => true")
    click('[data-rec-del]'); until(lambda: len(recs()) < len(before))
    gone = before - {r['id'] for r in recs()}
    assert len(gone) == 1 and len(entries()) == n and not [e for e in entries() if e['recurring_id'] in gone]
    print('LEDGER RECURRING UI OK')
finally:
    d.quit()
    srv.shutdown()
