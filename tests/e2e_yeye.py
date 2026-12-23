"""YeYe홈 홈 화면(/yeye/): 인사 · 카드(오늘 근무·이번 달 총합·확인할 결제·최근 내역) → 카드 순서 바꾸기(이 기기에 저장, 바꾸는 중엔 눌러도 이동 안 함)
→ 아래 메뉴(홈·설정, 설정 = 전체 설정) → 휴대폰 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import board_admin
import common  # noqa: F401  (경로)
import tempfile, threading, socket, time
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger
from datetime import date
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()

o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
board_admin(d, BASE)   # 대시보드·통계 등은 로그인해야 들어옴 (web_server.py SITE_LOCKED_PAGES)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
click = lambda sel: js("document.querySelector(arguments[0]).click()", sel)
order = lambda: js("return [...document.querySelectorAll('#cards [data-card]')].filter(c => !c.hidden).map(c => c.dataset.card)")
try:
    # 관리자 기기로 로그인, 기록 하나·확인할 결제 하나
    d.get(BASE + '/yeye/'); time.sleep(2)
    assert vis('auth') and not vis('hnav')                              # 로그인 전엔 아래 메뉴 없음
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    ledger.state(date.today().strftime('%Y-%m'))
    with storage._db() as conn:
        admin = dict(conn.execute("SELECT * FROM ledger_users WHERE is_admin = 1").fetchone())
        cafe = conn.execute("SELECT id FROM ledger_categories WHERE name = '카페'").fetchone()[0]
    user = {'id': admin['id'], 'name': admin['name'], 'admin': True}
    ledger.add_entry(user, 5600, date.today().isoformat(), cafe, '스타벅스')
    d.get(BASE + '/yeye/'); time.sleep(2)
    # 인사 · 카드 (확인할 결제가 없으면 그 카드는 숨김) · 아래 메뉴
    assert vis('app') and '안녕하세요, 임기범님' in txt('greet-name') and txt('greet-date').endswith('요일')
    assert order() == ['duty', 'spend', 'recent'] and not vis('inbox-card'), order()
    assert txt('ledger-title') == '이번 달 총합' and txt('ledger-body').startswith('5,600원') and '지출 5,600원' in txt('ledger-body')
    assert js("return document.querySelector('#ledger-body .spend').classList.contains('ex')") and '−' not in txt('recent-body')
    assert '☕' in txt('recent-body') and '스타벅스' in txt('recent-body')
    assert vis('hnav') and [b.strip() for b in js("return [...document.querySelectorAll('#hnav [data-hv]')].map(b => b.textContent)")] == ['홈', '설정']
    assert js("return document.querySelector('#hnav .on').dataset.hv") == 'home'
    assert not js("return !!document.getElementById('set-open')")      # 위의 '전체 설정' 단추는 없음 (아래 메뉴로)
    # 브라우저(PC)에서는 다른 페이지처럼 제목 줄·사이트 메뉴, 메뉴에 'YeYe홈'(지금 페이지), 가계부에서도 메뉴로 옴
    navs = lambda: js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    assert js("return document.querySelector('.site-top').offsetHeight > 0") and 'yeye' in navs() and navs().index('yeye') < navs().index('ledger')
    d.get(BASE + '/ledger/'); time.sleep(2)
    js("document.querySelector('.site-nav [data-nav=\"yeye\"]').click()"); time.sleep(2)
    assert js("return location.pathname") == '/yeye/' and vis('app')
    key = ledger.create_hook_key(user)
    ledger.receive_hook_detail(key, f'[삼성카드] {date.today().month}/{date.today().day} 12:30 13,000원 일시불 블루보틀 성수점')
    js("document.dispatchEvent(new Event('visibilitychange'))"); time.sleep(1.2)
    # 확인할 결제가 있으면 카드 순서와 상관없이 맨 위 (예전에 저장한 순서에 'inbox'가 있어도)
    top = lambda: js("const c = document.getElementById('inbox-card'), g = document.querySelector('.greet').getBoundingClientRect(), r = c.getBoundingClientRect(); return r.height > 0 && r.top >= g.bottom && r.bottom <= document.getElementById('cards').getBoundingClientRect().top")
    assert order() == ['duty', 'spend', 'recent'] and txt('inbox-n') == '1' and top(), order()
    js("localStorage.setItem('home_cards', 'spend,duty,inbox,recent')"); d.refresh(); time.sleep(2)
    assert order() == ['spend', 'duty', 'recent'] and top(), order()
    js("localStorage.removeItem('home_cards')"); d.refresh(); time.sleep(2)
    # ---- 카드 순서 바꾸기: 바꾸는 중엔 카드 이름과 ⋮⋮만, 눌러도 이동 안 함, 끌어 옮기면 이 기기에 저장
    click('#order-btn'); time.sleep(.2)
    assert vis('order-bar') and not vis('order-btn') and not vis('duty-body') and js("return getComputedStyle(document.querySelector('#duty-card .drag')).display") != 'none'
    click('#ledger-card'); time.sleep(.3)
    assert js("return location.pathname") == '/yeye/'
    assert not vis('inbox-card')     # 늘 맨 위라 순서 바꾸는 목록에는 없음
    js("window.homeMoveCard('recent', 0)")
    # 순서 바꾸는 중엔 숨은 카드(메모가 없을 때의 메모, 카드가 없을 때의 카드 실적, 하던 판이 없을 때의 스도쿠·서고의 밤·까치네 과일청·배낭 기사)도 보임 (주식은 관리자만이라 안 보임)
    assert order() == ['recent', 'memo', 'duty', 'spend', 'cards', 'sudoku', 'seogo', 'kkachi', 'bagknight'] and js("return localStorage.getItem('home_cards')") == 'recent,memo,duty,spend,cards,stocks,sudoku,seogo,kkachi,bagknight', order()
    click('#order-done'); time.sleep(.2)
    assert not vis('order-bar') and vis('order-btn') and vis('duty-body') and top()
    d.refresh(); time.sleep(2)
    assert order() == ['recent', 'duty', 'spend'] and top(), order()     # 다시 열어도 그 순서
    # ---- 하던 스도쿠 판이 있으면 스도쿠 카드 (판 크기와 난이도 · 시간 · 채움, 진행 막대), 누르면 스도쿠로
    js("localStorage.setItem('sudoku_state_v1', JSON.stringify({status: 'playing', diff: 'medium', elapsed: 462000, mistakes: 1,"
       " puzzle: Array(81).fill(0).map((_, i) => i % 2 ? 1 : 0), solution: Array(81).fill(1), values: Array(81).fill(0).map((_, i) => i < 20 ? 1 : 0)}))")
    js("localStorage.setItem('sudoku_stats_v1', JSON.stringify({medium: {best: 680000, won: 2}}))")
    d.refresh(); time.sleep(2)
    assert order() == ['recent', 'duty', 'spend', 'sudoku'], order()
    assert txt('game-status') == '9×9 보통 · 07:42 · 24% 채움' and txt('game-rec') == '9×9 최고 기록 보통 11:20', (txt('game-status'), txt('game-rec'))
    assert js("return document.getElementById('game-bar').style.width") == '24%'
    click('#game-card'); time.sleep(1.5)
    assert js("return location.pathname") == '/games/sudoku/'
    d.back(); time.sleep(1.5)
    js("localStorage.removeItem('sudoku_state_v1')")
    d.refresh(); time.sleep(2)
    assert order() == ['recent', 'duty', 'spend'], order()
    # ---- 하던 '서고의 밤' 판이 계정에 있으면 그 카드 (레벨 · 새벽까지 남은 시간, 진행 막대), 끝난 판이면 숨김
    import games
    games.save(admin['id'], 'run-home-1', 1, {'v': 1, 'w': [['quill', 3, 0]], 't': 340.4, 'lv': 14})
    d.refresh(); time.sleep(2)
    assert order() == ['recent', 'duty', 'spend', 'seogo'], order()
    assert txt('seogo-status') == '레벨 14, 새벽까지 4:20' and txt('seogo-rec') == '', (txt('seogo-status'), txt('seogo-rec'))
    assert js("return document.getElementById('seogo-bar').style.width") == '57%'
    click('#seogo-card'); time.sleep(1.5)
    assert js("return location.pathname") == '/games/seogo/'
    games.finish(admin['id'], 'run-home-1', {'secs': 340, 'kills': 900, 'level': 14, 'bosses': 1, 'win': False, 'gold': 90, 'ranked': True})
    d.back(); time.sleep(1.5)
    d.refresh(); time.sleep(2)
    assert order() == ['recent', 'duty', 'spend'], order()
    # ---- 담던 '까치네 과일청' 병도 같음 (점수 · 가장 큰 과일, 막대는 수박까지)
    import kkachi
    kkachi.save(admin['id'], 'run-home-2', 1, {'v': 1, 'score': 1240, 'big': 7, 'f': []})
    d.refresh(); time.sleep(2)
    assert order() == ['recent', 'duty', 'spend', 'kkachi'], order()
    assert txt('kkachi-status') == '1,240점, 가장 큰 과일 복숭아' and js("return document.getElementById('kkachi-bar').style.width") == '70%', txt('kkachi-status')
    click('#kkachi-card'); time.sleep(1.5)
    assert js("return location.pathname") == '/games/kkachi/'
    kkachi.finish(admin['id'], 'run-home-2', {'made': [0, 9] + [0] * 9, 'drops': 18, 'long': 1, 'jar': []})
    d.back(); time.sleep(1.5)
    d.refresh(); time.sleep(2)
    assert order() == ['recent', 'duty', 'spend'], order()
    # ---- 하던 '배낭 기사' 모험도 같음 (어느 방, 막대는 방 열둘까지)
    import bagknight
    bagknight.save(admin['id'], 'run-home-3', 1, {'v': 1, 'who': 'boy', 'depth': 1, 'n': 6, 'items': [['sword', 0, 0, 0, 0]]})
    d.refresh(); time.sleep(2)
    assert order() == ['recent', 'duty', 'spend', 'bagknight'], order()
    assert txt('bagknight-status') == '수정 동굴 3번째 방' and js("return document.getElementById('bagknight-bar').style.width") == '50%', txt('bagknight-status')
    click('#bagknight-card'); time.sleep(1.5)
    assert js("return location.pathname") == '/games/bagknight/'
    bagknight.finish(admin['id'], 'run-home-3', {'depth': 1, 'rooms': 6, 'bosses': 1, 'kills': 40, 'secs': 300, 'win': False, 'gems': 50, 'who': 'boy'})
    d.back(); time.sleep(1.5)
    d.refresh(); time.sleep(2)
    assert order() == ['recent', 'duty', 'spend'], order()
    print('GAME CARD OK')
    # ---- 메모가 있으면 메모 카드 (저장한 순서에서 메모 자리, 받은 새 메모는 굵게 · '새 n'), 줄을 누르면 메모 탭에서 그 메모
    import memo
    ledger.signup('예예', 'pw1234')
    ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '예예'))
    with storage._db() as conn:
        yy = dict(conn.execute("SELECT id, name FROM ledger_users WHERE name = '예예'").fetchone())
    me = {'id': admin['id'], 'name': admin['name'], 'admin': True}
    mid = memo.add({**yy, 'admin': False}, {'kind': 'check', 'title': '퇴근길 장보기', 'items': ['우유', '계란'], 'to': [me['id']]})
    memo.add(me, {'body': '나만 보는 메모', 'to': [me['id']]})
    d.refresh(); time.sleep(2)
    assert order() == ['recent', 'memo', 'duty', 'spend'] and top(), order()
    assert txt('memo-new') == '새 1' and '퇴근길 장보기' in txt('memo-body') and '☑ 0/2' in txt('memo-body') and '🔒 나에게' in txt('memo-body'), txt('memo-body')
    assert js("return document.querySelector('#memo-body .mrow p').classList.contains('new')")
    click('#memo-body .mrow'); time.sleep(2)
    assert js("return location.pathname + location.hash") == f'/memo/#m{mid}' and vis('detail-view') and '퇴근길 장보기' in txt('detail'), js("return location.href")
    js("history.back()"); time.sleep(.6)
    assert js("return location.pathname + location.hash") == '/memo/' and vis('list-view')     # 메모 탭의 뒤로: 목록
    d.get(BASE + '/yeye/'); time.sleep(2)
    assert js("return document.getElementById('memo-new').hidden"), '열어 본 메모는 읽음'
    js("localStorage.setItem('home_memo_hidden', '1')"); d.refresh(); time.sleep(2)
    assert order() == ['recent', 'duty', 'spend'], order()     # 메모 설정에서 끈 기기
    js("localStorage.removeItem('home_memo_hidden')")
    with storage._db() as conn, conn:
        conn.execute("DELETE FROM memos")
    d.refresh(); time.sleep(2)
    print('MEMO CARD OK')
    # 앱의 뒤로가기: 순서 바꾸는 중이면 그것부터 끝냄
    click('#order-btn'); time.sleep(.2)
    assert js('return window.ledgerBack()') is True and not vis('order-bar')
    assert js('return window.ledgerBack()') is False
    # ---- 아래 메뉴 '설정' → 전체 설정 (앱 파일·로그인), '홈' → 카드
    click('#hnav [data-hv="set"]'); time.sleep(.4)
    assert vis('set-view') and not vis('app') and vis('hnav') and js("return location.hash") == '#settings'
    assert js("return document.querySelector('#hnav .on').dataset.hv") == 'set' and '임기범 (관리자)' in txt('who')
    click('#hnav [data-hv="home"]'); time.sleep(.5)
    assert not vis('set-view') and vis('app') and js("return location.hash") == ''
    # 카드를 누르면 그 페이지로
    click('#inbox-card'); time.sleep(1.2)
    assert js("return location.pathname + location.hash") == '/ledger/#inbox' or js("return location.pathname") == '/ledger/'
    # ---- 앱 안 (YeYe홈 1.11, window.LedgerApp 흉내): 설정에 이 휴대폰 앱·결제 알림(권한·금액 인식 알림·무시할 알림), 줄을 누르면 앱 화면
    d.get(BASE + '/stats/'); time.sleep(.5)
    app111 = d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': "window.__calls = []; window.LedgerApp = {version: () => '1.11', connected: () => true, "
        "phoneState: () => JSON.stringify({access: true, battery: false, alertOn: true, ignores: 3, connected: true}), setAlertOn: v => window.__calls.push('alert:' + v), "
        "openPhoneSettings: () => window.__calls.push('phone'), checkUpdate: () => {}, updateText: () => ''};"})['identifier']
    d.get(BASE + '/yeye/#settings'); time.sleep(2)
    assert not js("return document.querySelector('.site-top').offsetHeight > 0")   # 앱 안: 제목 줄·사이트 메뉴 숨김 (앱의 위쪽 탭)
    assert vis('phone-card') and vis('row-auto') and '가계부에 연결됨' in txt('row-auto-s') and txt('phone-ver') == 'YeYe홈 1.11', txt('phone-ver')
    # 배터리 절약이 켜져 있으면 맨 위에 주황 경고 한 줄, '켜짐'에는 배터리 말이 없음
    assert txt('ph-access-s') == '켜짐' and vis('ph-battery') and '배터리 절약이 켜져 있어요' in txt('ph-battery') and '끄기' in txt('ph-battery'), txt('ph-access-s')
    assert js("const b = document.getElementById('ph-battery').getBoundingClientRect(), a = document.getElementById('row-auto').getBoundingClientRect(); return b.bottom <= a.top")
    # 설정 › 알림: 모든 탭의 스위치 (이 앱 버전에 없는 근무표·메모 묶음은 안 보임). 결제 알림을 끄면 실적 두 가지에 안 오는 까닭
    al = lambda k: js("const e = document.querySelector(`[data-al=${arguments[0]}]`); return e && e.checked", k)
    why = lambda k: js("return document.querySelector(`[data-al-why=${arguments[0]}]`).offsetHeight > 0", k)
    n_on = txt('alerts-n')
    click('[data-set-go="alerts"]'); time.sleep(.3)
    assert js("return location.hash") == '#settings/alerts' and txt('set-title') == '알림' and al('pay') is True and al('duty') is None and al('alarm') is None
    assert al('line') is True and al('deadline') is True and al('stocks') is not None and not why('pay')
    js("const p = JSON.parse(LedgerApp.phoneState()); LedgerApp.phoneState = () => JSON.stringify(p); const f = LedgerApp.setAlertOn; LedgerApp.setAlertOn = v => { p.alertOn = v; f(v); }")
    click('[data-al="pay"]'); time.sleep(.2)
    assert al('pay') is False and why('pay') and txt('alerts-n') != n_on
    # 카드 마감 알림은 서버에 저장 (휴대폰을 바꿔도 그대로)
    click('[data-al="deadline"]'); time.sleep(.8)
    with storage._db() as conn:
        assert conn.execute("SELECT deadline FROM card_settings").fetchone()[0] == 0
    # ←·뒤로가기는 한 단계씩
    click('#set-back'); time.sleep(.4)
    assert js("return location.hash") == '#settings' and vis('row-alerts')
    click('[data-set-go="auto"]'); time.sleep(.3)
    assert vis('notify-card') and txt('ph-ignore-n') == '3' and '연결됨' in txt('ph-link-s')
    click('#ph-ignore'); time.sleep(.2)
    assert js("return window.__calls") == ['alert:false', 'phone'], js("return window.__calls")   # 예전 앱(1.12까지): 전체 화면
    # 1.13부터: 줄마다 그 칸만 보이는 화면
    js("window.LedgerApp.openPhoneSection = s => window.__calls.push('sec:' + s); window.__calls = []")
    for r in ('battery', 'access', 'link', 'ignore', 'apps', 'logs'): click('#ph-' + r)
    time.sleep(.2)
    assert js("return window.__calls") == ['sec:access', 'sec:access', 'sec:link', 'sec:ignore', 'sec:apps', 'sec:logs'], js("return window.__calls")   # 배터리 단추는 '알림 읽기 권한' 화면에
    assert js('return window.ledgerBack()') is True; time.sleep(.4)
    assert js("return location.hash") == '#settings' and not vis('notify-card')
    # 배터리 제한이 없거나, 권한부터 켜야 하면 경고 줄은 숨김
    phone = lambda **k: (js("const s = arguments[0]; window.LedgerApp.phoneState = () => JSON.stringify(s); window.appOpenSettings()", {'access': True, 'battery': True, 'alertOn': True, 'ignores': 3, 'connected': True, **k}), time.sleep(.3))
    phone(); assert not vis('ph-battery') and txt('ph-access-s') == '켜짐 · 배터리 제한 없음', txt('ph-access-s')
    phone(access=False, battery=False); assert not vis('ph-battery') and '꺼짐' in txt('ph-access-s'), txt('ph-access-s')
    phone(battery=False); assert vis('ph-battery')
    assert not vis('ph-tabs') and not vis('ph-cardtab-row')   # 1.53까지: 위쪽 탭 설정 없음
    # 위쪽 탭: 1.54~1.57은 '카드 탭 보이기', 1.58부터는 '위쪽 탭 편집'(앱의 편집 화면). 설정을 다시 열면(앱의 appOpenSettings) 다시 그림
    reopen = lambda: (js("window.appOpenSettings()"), time.sleep(.5))
    js("window.LedgerApp.cardTab = () => false; window.LedgerApp.setCardTab = v => window.__calls.push('card:' + v); window.__calls = []")
    reopen()
    assert vis('ph-cardtab-row') and not vis('ph-tabs') and not js("return document.getElementById('ph-cardtab').checked")
    js("window.LedgerApp.editTabs = () => window.__calls.push('tabs')")
    reopen()
    assert vis('ph-tabs') and not vis('ph-cardtab-row')
    click('#ph-tabs'); time.sleep(.2)
    assert js("return window.__calls") == ['tabs'], js("return window.__calls")
    # ---- 화면(자동·밝게·어둡게). 예전 앱은 위쪽 탭 줄이 못 따라와서 이 줄이 안 보임
    dark = lambda: js("return document.documentElement.classList.contains('theme-dark')")
    on = lambda: js("return [...document.querySelectorAll('#theme-seg button.on')].map(b => b.dataset.themeSet).join()")
    media = lambda v: (d.execute_cdp_cmd('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-color-scheme', 'value': v}]}), time.sleep(.3))
    d.get(BASE + '/yeye/?0'); d.get(BASE + '/yeye/#settings'); time.sleep(1.5)
    assert not vis('row-theme') and not dark()
    media('dark')
    # 1.70부터: 고르면 앱에 저장하고 바로 바뀜, '자동'은 앱이 알려 주는 휴대폰의 모드 (웹뷰의 prefers-color-scheme가 아님)
    app170 = d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': """(() => { const k = 'app_theme', g = () => sessionStorage.getItem(k) || 'auto'; window.__dark = false;
        Object.assign(window.LedgerApp, {theme: g, systemDark: () => window.__dark, setTheme: v => { sessionStorage.setItem(k, v); setTimeout(() => window.appThemeChanged()); }}); })()"""})['identifier']
    d.get(BASE + '/yeye/?a'); d.get(BASE + '/yeye/#settings'); time.sleep(1.5)
    assert vis('row-theme') and on() == 'auto' and not dark() and '휴대폰' in txt('theme-s'), (on(), txt('theme-s'))
    js("window.__dark = true; window.appThemeChanged()"); time.sleep(.2)
    assert dark() and on() == 'auto'
    click('[data-theme-set="light"]'); time.sleep(.3)
    assert not dark() and on() == 'light' and js("return sessionStorage.getItem('app_theme')") == 'light'
    click('[data-theme-set="dark"]'); time.sleep(.3)
    assert dark() and on() == 'dark' and js("return getComputedStyle(document.body).backgroundColor") == 'rgb(15, 17, 21)', js("return getComputedStyle(document.body).backgroundColor")
    for page in ('/ledger/', '/duty/', '/memo/'):   # 다른 탭도 처음부터 어둡게
        d.get(BASE + page); time.sleep(.6); assert dark(), page
    d.execute_cdp_cmd('Page.removeScriptToEvaluateOnNewDocument', {'identifier': app170})
    # 브라우저: 이 브라우저에 저장, '자동'은 기기의 어두운 모드
    d.execute_cdp_cmd('Page.removeScriptToEvaluateOnNewDocument', {'identifier': app111})
    d.get(BASE + '/yeye/?b'); d.get(BASE + '/yeye/#settings'); time.sleep(1.5)
    assert vis('row-theme') and on() == 'auto' and dark() and '이 기기' in txt('theme-s'), (on(), txt('theme-s'))
    media('light'); assert not dark()
    click('[data-theme-set="dark"]'); time.sleep(.3)
    assert dark() and js("return localStorage.getItem('theme')") == 'dark'
    d.refresh(); time.sleep(1.5); assert dark() and on() == 'dark'
    click('[data-theme-set="auto"]'); time.sleep(.3); assert not dark()
    # ---- 휴대폰: 넘침 없음, 아래 메뉴는 맨 아래
    d.set_window_size(390, 844); d.get(BASE + '/yeye/'); time.sleep(2)
    assert js("return document.documentElement.scrollWidth <= innerWidth + 1")
    assert js("const r = document.getElementById('hnav').getBoundingClientRect(); return Math.round(r.bottom) === innerHeight")
    logs = d.get_log('browser')
    assert not [m for m in logs if m['level'] == 'SEVERE' and 'Failed to load resource' not in m['message']], logs
    print('YEYE HOME OK')
finally:
    d.quit()
    srv.shutdown()
