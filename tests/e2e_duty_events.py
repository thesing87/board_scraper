"""근무표에서 휴대폰 캘린더 일정 넣기·고치기·지우기 (YeYe홈 앱 1.44, 가짜 window.LedgerApp):
고른 날 칸의 '＋ 일정' → 창(제목 없음·끝이 앞이면 막음, 시작을 옮기면 끝도 같이) → 저장하면 쓰기 권한을 묻고 허락하면 이어서 저장
→ 일정을 누르면 고치기(종일·다른 캘린더) → 반복 일정은 보기만 + 캘린더 앱에서 열기 → 지우기 → 달력 칸 길게 누르기
→ 뒤로가기(ledgerBack)로 창 닫기 → 휴대폰 폭 → 예전 앱(calendarSave 없음)은 '＋ 일정' 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import board_admin
import common  # noqa: F401  (경로)
import tempfile, threading, socket, time, json
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, duty, ledger
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
TODAY = date.today()
T = TODAY.isoformat()
OTHER = T[:8] + ('02' if TODAY.day == 1 else '01')      # 이 달의 다른 날 (길게 누르기)
SHOTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_shots')

FAKE = """
window.__write = false; window.__calls = []; window.confirm = () => true;
window.__ev = [
  {id: '1', calId: '10', day: '%(T)s', endDay: '%(T)s', allDay: false, start: '10:00', end: '11:00', title: '치과', color: '#378ADD', begin: 1, recurring: false, editable: true, location: '', desc: ''},
  {id: '2', calId: '10', day: '%(T)s', endDay: '%(T)s', allDay: false, start: '19:00', end: '20:00', title: '운동', color: '#D4537E', begin: 2, recurring: true, editable: true, location: '', desc: ''},
];
window.LedgerApp = {
  version: () => '1.44', loggedIn() {}, dutyChanged() {}, setCalendarOn() {}, setCalendarShown() {}, askCalendar() {},
  calendarState: () => JSON.stringify({on: true, allowed: true, write: window.__write, calendars: [
    {id: '11', name: '가족', account: 'me@gmail.com', color: '#1D9E75', shown: true, writable: true},
    {id: '10', name: 'me@gmail.com', account: 'me@gmail.com', color: '#378ADD', shown: true, writable: true},
    {id: '12', name: '대한민국의 휴일', account: 'me@gmail.com', color: '#D85A30', shown: true, writable: false},
    {id: '13', name: '숨긴 캘린더', account: 'me@gmail.com', color: '#888780', shown: false, writable: true}]}),
  calendarEvents: (f, t) => JSON.stringify(window.__ev.filter(e => e.endDay >= f && e.day <= t)),
  calendarSave: j => {
    const b = JSON.parse(j); window.__calls.push(['save', b]);
    if (!window.__write) return JSON.stringify({error: 'perm'});
    if (b.id) { const e = window.__ev.find(x => x.id === b.id); Object.assign(e, b); if (b.allDay) { delete e.start; delete e.end; } }
    else window.__ev.push({...b, id: String(100 + window.__ev.length), color: '#378ADD', begin: 3, recurring: false, editable: true});
    return JSON.stringify({ok: true, id: '9'});
  },
  calendarDelete: id => { window.__calls.push(['del', id]); window.__ev = window.__ev.filter(e => e.id !== id); return '{"ok":true}'; },
  askCalendarWrite: () => { window.__calls.push(['ask']); setTimeout(() => { window.__write = true; window.appCalendarChanged(); }, 150); },
  calendarOpen: (id, b) => window.__calls.push(['open', id, b]),
};
""" % {'T': T}

o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
board_admin(d, BASE)   # 대시보드·통계 등은 로그인해야 들어옴 (web_server.py SITE_LOCKED_PAGES)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
val = lambda i: js(f"return document.getElementById('{i}').value")
def setv(i, v, ev='change'):
    js(f"const e = document.getElementById(arguments[0]); e.value = arguments[1]; e.dispatchEvent(new Event('input', {{bubbles: true}})); e.dispatchEvent(new Event('{ev}', {{bubbles: true}}))", i, v)
def click(sel):
    js("document.querySelector(arguments[0]).click()", sel)
calls = lambda: js("return window.__calls")
day_rows = lambda: js("return [...document.querySelectorAll('#day-sec .ev')].map(e => e.querySelector('.tt').textContent)")
def ev_row(title):
    js("[...document.querySelectorAll('#day-sec .ev')].find(e => e.querySelector('.tt').textContent.startsWith(arguments[0])).click()", title)
try:
    # 관리자 기기로 로그인, 사람 하나
    d.get(BASE + '/stats/'); time.sleep(.5)
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    d.get(BASE + '/duty/'); time.sleep(1.2)
    js("return fetch('/api/ledger/duty', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'person-add', name: '예예'})})"); time.sleep(.5)
    d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': FAKE})
    d.get(BASE + '/duty/'); time.sleep(1.5)
    assert vis('roster') and vis('day-sec'), txt('day-sec') if vis('day-sec') else 'no day-sec'
    assert day_rows() == ['치과', '운동· 반복'], day_rows()
    assert js("return !!document.getElementById('ev-add')") and not vis('ev-wrap')

    # ---- 오른쪽 아래 ＋(일정 넣기): 꼬리표에 넣을 날, 누르면 그날로 창. 근무 고치기는 아래 메뉴 '근무 입력'
    m, dd = TODAY.month, TODAY.day
    od = int(OTHER[8:])
    assert vis('ev-fab') and txt('ev-fab-tag') == f'{m}/{dd} 일정 넣기' and not js("return !!document.getElementById('edit-fab')")
    click('#ev-fab'); time.sleep(.3)
    assert vis('ev-wrap') and val('ev-d1') == T
    click('#ev-close'); time.sleep(.2)
    # 날짜를 누르면 고르기만 (안내 한 줄), 같은 날을 한 번 더 누르면 창. 한 번 써 보면 안내는 안 보임
    click(f'#cal [data-day="{OTHER}"]'); time.sleep(.3)
    assert not vis('ev-wrap') and txt('ev-fab-tag') == f'{m}/{od} 일정 넣기' and '한 번 더 누르면' in txt('day-sec')
    click(f'#cal [data-day="{OTHER}"]'); time.sleep(.3)
    assert vis('ev-wrap') and val('ev-d1') == OTHER
    click('#ev-close'); time.sleep(.2)
    # 일정이 있는 날은 누르면 바로 그날 팝업 (근무·일정, 일정을 누르면 고치기, ＋ 일정 넣기). 그날이 골라지고 안내는 안 보임
    pop_rows = lambda: js("return [...document.querySelectorAll('#dp .ev')].map(e => e.querySelector('.tt').textContent)")
    click(f'#cal [data-day="{T}"]'); time.sleep(.3)
    assert js("return document.querySelector('#cal .day.sel').dataset.day") == T and '한 번 더 누르면' not in txt('day-sec')
    assert vis('dp-wrap') and not vis('ev-wrap') and pop_rows() == ['치과', '운동· 반복'], pop_rows()
    assert txt('dp').startswith(f'{m}/{dd}') and '오늘' in txt('dp') and vis('dp-add') and js("return window.appBusy()") is True
    assert js("return window.ledgerBack()") is True and not vis('dp-wrap') and js("return window.appBusy()") is False
    click(f'#cal [data-day="{T}"]'); time.sleep(.3)
    js("[...document.querySelectorAll('#dp .ev')].find(e => e.textContent.includes('치과')).click()"); time.sleep(.3)
    assert not vis('dp-wrap') and vis('ev-wrap') and txt('ev-title') == '일정 고치기' and val('ev-name') == '치과'
    click('#ev-close'); time.sleep(.2)
    click(f'#cal [data-day="{T}"]'); time.sleep(.3)
    click('#dp-add'); time.sleep(.3)
    assert not vis('dp-wrap') and vis('ev-wrap') and txt('ev-title') == '일정 넣기' and val('ev-d1') == T
    click('#ev-close'); time.sleep(.2)
    click(f'#cal [data-day="{T}"]'); time.sleep(.3)
    click('#dp-wrap'); time.sleep(.2)                                  # 바깥을 누르면 닫힘
    assert not vis('dp-wrap')
    click(f'#cal [data-day="{T}"]'); time.sleep(.3)
    click('#dp-close'); time.sleep(.2)
    assert not vis('dp-wrap') and js("return document.querySelector('#cal .day.sel').dataset.day") == T
    # ＋ 꼬리표는 화면을 열 때·날짜를 고를 때 3초만 (늘 떠 있으면 밑의 날짜를 가림)
    tag_on = lambda: js("return !document.getElementById('ev-fab-tag').classList.contains('off')")
    click(f'#cal [data-day="{OTHER}"]'); time.sleep(.2)
    assert tag_on() and txt('ev-fab-tag') == f'{m}/{od} 일정 넣기'
    time.sleep(3.2)
    assert not tag_on() and vis('ev-fab')
    click(f'#cal [data-day="{T}"]'); time.sleep(.2)
    assert tag_on()
    click('#dp-close'); time.sleep(.2)
    # 칸 높이는 주마다: 일정이 있는 주(오늘)만 일정 줄 수만큼 높음
    rows = lambda: js("const m = {}; for (const e of document.querySelectorAll('#cal .day')) (m[e.offsetTop] ??= []).push(e); return Object.values(m).map(r => [r[0].offsetHeight, r.some(e => e.classList.contains('evd'))])")
    weeks = rows()
    assert [ev for _, ev in weeks].count(True) == 1 and max(h for h, ev in weeks if not ev) < max(h for h, ev in weeks if ev) <= 120, weeks
    # 근무를 고치는 중·고친 기록에서는 ＋ 없음 (고치는 중엔 날짜를 눌러도 일정 창 없음). 고치는 중에는 일정 이름 대신 점만, 칸은 모두 낮게
    click('#dnav [data-dv="edit"]'); time.sleep(.2)
    assert not vis('ev-fab') and not vis('ev-fab-tag')
    assert js("return [...document.querySelectorAll('#cal .evs, #cal .evbar')].every(e => !e.offsetHeight)") and max(h for h, _ in rows()) <= 62, rows()
    assert js(f"return getComputedStyle(document.querySelector('#cal [data-day=\"{T}\"]'), '::after').width") == '5px'
    click(f'#cal [data-day="{T}"]'); time.sleep(.2)
    assert not vis('ev-wrap')
    click('#dnav [data-dv="history"]'); time.sleep(.2)
    assert not vis('ev-fab')
    click('#dnav [data-dv="cal"]'); time.sleep(.3)
    assert vis('ev-fab') and day_rows() == ['치과', '운동· 반복'], day_rows()
    assert vis('cal-sec') and rows() == weeks, rows()
    # 근무와 일정이 함께 있는 날: 칸 위는 근무 색, 근무 글자 아래부터 칸 끝까지 일정 자리는 흰색
    state = duty.state(T[:7])
    duty.set_days(ledger.people()['members'][0], state['person_id'], {T: next(t['id'] for t in state['types'] if t['code'] == 'N')})
    js("document.dispatchEvent(new Event('visibilitychange'))"); time.sleep(1)
    split = js("""const c = document.querySelector(`#cal [data-day="${arguments[0]}"]`), e = c.querySelector('.evs'), b = c.querySelector('.badge');
        const [rc, re, rb] = [c, e, b].map(x => x.getBoundingClientRect());
        return [b.textContent, getComputedStyle(c).backgroundColor !== 'rgb(255, 255, 255)', getComputedStyle(e).backgroundColor, re.top >= rb.bottom, rc.bottom - re.bottom <= 2.5, re.left - rc.left <= 2.5, rc.right - re.right <= 2.5]""", T)
    assert split == ['N', True, 'rgb(255, 255, 255)', True, True, True, True], split

    # ---- ＋ 일정: 오늘로 새 일정 창, 쓸 수 있고 달력에 보이는 캘린더만 (기본은 계정 이름 캘린더)
    click('#ev-add'); time.sleep(.3)
    assert vis('ev-wrap') and txt('ev-title') == '일정 넣기' and not vis('ev-del') and vis('ev-t1')
    assert val('ev-d1') == T and val('ev-d2') == T
    assert js("return [...document.getElementById('ev-cal').options].map(o => o.value)") == ['11', '10'] and val('ev-cal') == '10'
    assert js("return window.appBusy()") is True
    click('#ev-save'); time.sleep(.2)
    assert '제목' in txt('ev-msg') and calls() == []
    setv('ev-name', '회식', 'input')
    setv('ev-t1', '18:00'); time.sleep(.1)
    setv('ev-t2', '19:00')
    setv('ev-t1', '18:30'); time.sleep(.1)                      # 시작을 옮기면 끝도 같이 (한 시간 그대로)
    assert val('ev-t2') == '19:30', val('ev-t2')
    setv('ev-t2', '17:00'); click('#ev-save'); time.sleep(.2)
    assert '끝이 시작보다' in txt('ev-msg') and calls() == []
    setv('ev-t2', '21:00'); setv('ev-loc', '을지로', 'input')
    # 저장 → 쓰기 권한 없음 → 물음 → 허락하면 이어서 저장, 창 닫힘
    click('#ev-save'); time.sleep(.1)
    assert '권한' in txt('ev-msg') and vis('ev-wrap')
    time.sleep(.6)
    c = calls()
    assert [x[0] for x in c] == ['save', 'ask', 'save'], c
    assert c[2][1] == {'calId': '10', 'title': '회식', 'allDay': False, 'day': T, 'endDay': T, 'start': '18:30', 'end': '21:00', 'location': '을지로', 'desc': ''}, c[2][1]
    assert not vis('ev-wrap') and '회식' in day_rows() and js("return localStorage.getItem('duty_ev_cal')") == '10'
    assert js(f"return document.querySelector('#cal [data-day=\"{T}\"]').textContent").count('회식') == 1

    # ---- 고치기: 치과 → 종일 + 가족 캘린더
    js("window.__calls = []")
    ev_row('치과'); time.sleep(.3)
    assert txt('ev-title') == '일정 고치기' and vis('ev-del') and val('ev-name') == '치과' and val('ev-t1') == '10:00' and val('ev-cal') == '10'
    click('#ev-kind [data-allday="1"]'); time.sleep(.1)
    assert not vis('ev-t1') and js("return document.querySelector('#ev-kind .on').dataset.allday") == '1'
    setv('ev-cal', '11'); click('#ev-save'); time.sleep(.3)
    b = calls()[0][1]
    assert b['id'] == '1' and b['allDay'] is True and b['calId'] == '11' and 'start' not in b, b
    assert not vis('ev-wrap') and '종일' in js("return [...document.querySelectorAll('#day-sec .ev')].find(e => e.textContent.includes('치과')).textContent")
    # 하루짜리 종일 일정도 여러 날 일정처럼 색을 채운 띠 (칸 안 옅은 줄이 아님), 시간 일정은 칸 안 줄 그대로
    bars = js("return [...document.querySelectorAll('#cal .evbar')].map(b => [b.textContent, b.classList.contains('head') && b.classList.contains('tail'), getComputedStyle(b).backgroundColor])")
    assert any(t == '치과' and ends for t, ends, _ in bars), bars
    assert js(f"return [...document.querySelectorAll('#cal [data-day=\"{T}\"] .evc:not(.sp)')].map(c => c.textContent)") == ['18:30회식', '19:00운동'], \
        js(f"return [...document.querySelectorAll('#cal [data-day=\"{T}\"] .evc:not(.sp)')].map(c => c.textContent)")
    bar = js("const b = [...document.querySelectorAll('#cal .evbar')].find(b => b.textContent === '치과'), c = document.querySelector(`#cal [data-day=\"${arguments[0]}\"]`).getBoundingClientRect(), r = b.getBoundingClientRect(); return [r.left >= c.left, r.right <= c.right, r.top >= c.top, r.bottom <= c.bottom]", T)
    assert all(bar), bar                                                # 그 날 칸 안에
    # 근무를 넣다 나와도 띠는 제자리
    at = lambda: js("const c = document.getElementById('cal').getBoundingClientRect(); return [...document.querySelectorAll('#cal .evbar')].map(b => { const r = b.getBoundingClientRect(); return [r.left - c.left, r.top - c.top, r.width].map(v => Math.round(v)); })")
    was = at()
    click('#dnav [data-dv="edit"]'); time.sleep(.2); click('#edit-done')
    assert was and at() == was, (was, at())

    # ---- 반복 일정은 보기만 + 캘린더 앱에서 열기
    ev_row('운동'); time.sleep(.3)
    assert vis('ev-ro') and not vis('ev-form') and '반복 일정' in txt('ev-ro')
    click('#ev-open'); time.sleep(.2)
    assert calls()[-1] == ['open', '2', '2'] and not vis('ev-wrap')

    # ---- 지우기 (확인 후)
    ev_row('치과'); time.sleep(.3)
    click('#ev-del'); time.sleep(.3)
    assert calls()[-1] == ['del', '1'] and not vis('ev-wrap') and '치과' not in ' '.join(day_rows())

    # ---- 달력 칸 길게 누르기 → 그날로 새 일정, 뒤의 click은 무시. 뒤로가기는 창부터 닫음
    pt = "const c = document.querySelector(`#cal [data-day=\"${arguments[0]}\"]`), r = c.getBoundingClientRect();" \
         "c.dispatchEvent(new PointerEvent(arguments[1], {bubbles: true, clientX: r.left + 5, clientY: r.top + 5, pointerType: 'touch', isPrimary: true}));"
    js(pt, OTHER, 'pointerdown'); time.sleep(.8)
    js(pt, OTHER, 'pointerup'); js("document.querySelector(`#cal [data-day=\"${arguments[0]}\"]`).click()", OTHER)
    assert vis('ev-wrap') and val('ev-d1') == OTHER and val('ev-t1') == '09:00' and val('ev-t2') == '10:00', (val('ev-d1'), val('ev-t1'))
    assert js("return document.querySelector('#cal .day.sel').dataset.day") == OTHER
    assert js("return window.ledgerBack()") is True and not vis('ev-wrap') and js("return window.appBusy()") is False
    # 짧게 누르면 일정 넣기 창 없이 (일정이 있는 날이라 그날 팝업)
    js(pt, T, 'pointerdown'); time.sleep(.1); js(pt, T, 'pointerup'); js(f"document.querySelector('#cal [data-day=\"{T}\"]').click()"); time.sleep(.7)
    assert not vis('ev-wrap') and vis('dp-wrap') and js("return document.querySelector('#cal .day.sel').dataset.day") == T
    click('#dp-close'); time.sleep(.2)
    # 고치는 중에는 길게 눌러도 창 없음
    click('#dnav [data-dv="edit"]'); js(pt, OTHER, 'pointerdown'); time.sleep(.8); js(pt, OTHER, 'pointerup')
    assert not vis('ev-wrap')
    js("window.ledgerBack()")

    # ---- 휴대폰 폭: 창이 화면 안, 넘침 없음
    d.set_window_size(400, 860); time.sleep(.5)
    click('#ev-add'); time.sleep(.3)
    assert js("const r = document.querySelector('.ev-sheet').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight + 1")
    assert js("const r = document.getElementById('ev-save').getBoundingClientRect(); return r.bottom <= innerHeight && r.right <= innerWidth")
    assert js("return document.documentElement.scrollWidth <= window.innerWidth")
    os.makedirs(SHOTS, exist_ok=True)
    d.save_screenshot(os.path.join(SHOTS, 'duty_event_sheet.png'))
    click('#ev-close'); time.sleep(.2)
    d.save_screenshot(os.path.join(SHOTS, 'duty_event_day.png'))
    assert not vis('ev-wrap')
    # 날짜 팝업도 화면 안
    click(f'#cal [data-day="{T}"]'); time.sleep(.3)
    assert vis('dp-wrap') and js("const r = document.getElementById('dp').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight")
    d.save_screenshot(os.path.join(SHOTS, 'duty_event_pop.png'))
    js("window.ledgerBack()"); time.sleep(.2)
    # 근무를 넣는 동안 한 달이 다 보임 (고르는 판이 마지막 날을 안 가림)
    click('#dnav [data-dv="edit"]'); time.sleep(.3)
    fit = js("const c = [...document.querySelectorAll('#cal .day')].map(e => e.getBoundingClientRect()); return [Math.round(c[0].top), Math.round(c[c.length - 1].bottom), Math.round(document.getElementById('brush-sec').getBoundingClientRect().top)]")
    assert 0 <= fit[0] and fit[1] <= fit[2], fit
    d.save_screenshot(os.path.join(SHOTS, 'duty_event_edit.png'))
    click('#edit-done'); time.sleep(.2)

    # ---- 예전 앱(1.43, calendarSave 없음): '＋ 일정' 없고 일정 줄도 그냥 글
    js("delete window.LedgerApp.calendarSave; window.appCalendarChanged()"); time.sleep(.3)
    assert not js("return !!document.getElementById('ev-add')") and not js("return !!document.querySelector('#day-sec [data-ev]')")
    print('DUTY EVENTS E2E OK')
finally:
    d.quit()
