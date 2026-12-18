"""가계부 설정 > 알림 읽는 법 화면: 읽지 못한 알림으로 형식 만들기(낱말 눌러 금액·가게 칠하기 → 시험 → 저장하면 대기함으로),
확인할 결제의 '이 알림 읽는 법 고치기'(미리 칠한 가게에서 군더더기 빼기 → 지금 vs 새 형식 → 저장하면 다시 읽음),
목록의 켜기·끄기·지우기. 휴대폰 크기, 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, time
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, accounts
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
for a in ['--headless=new', '--window-size=412,900']:
    o.add_argument(a)
d = Chrome(options=o)
token = common.member_login(d, BASE, 'member1', ['ledger'])
me = accounts.user_for_token(token)
user = {'id': me['id'], 'name': me['name']}
key = ledger.create_hook_key(user)
NEW = '메가커피 강남점\n9,800 KRW 결제 승인\n신한 SOL페이 12-17 13:02'
LT = '[롯데카드] 7,700원 승인 12/11 10:00 김밥천국 강남점 롯데포인트 적립예정'
assert ledger.receive_hook(key, NEW, '신한 SOL페이') == 'ignored'
assert ledger.receive_hook(key, LT, '롯데카드') == 'saved'

js = d.execute_script
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
def click(sel):
    js("document.querySelector(arguments[0]).click()", sel)
def tok(word):
    js("[...document.querySelectorAll('#pr-tok [data-pr-tok]')].find(b => b.textContent === arguments[0]).click()", word)
def role(r):
    click(f'#pr-roles [data-pr-role="{r}"]')
roles = lambda: js("return [...document.querySelectorAll('#pr-tok [data-pr-tok]')].map(b => b.textContent + ':' + (b.className.replace('r-', '') || '-'))")
def wait(cond, sec=5):
    end = time.time() + sec
    while time.time() < end:
        if cond():
            return
        time.sleep(.1)
    raise AssertionError('시간 초과')
no_overflow = lambda: js("return document.documentElement.scrollWidth <= window.innerWidth")
shots = common.shot_dir('ledger_parse_rules')

# 설정 > 알림 읽는 법: 읽지 못한 알림 하나
d.get(BASE + '/ledger/#settings/parse')
wait(lambda: vis('pr-home') and '메가커피' in txt('pr-unread'))
assert '아직 없어요' in txt('pr-rules')
js("location.hash = ''"); time.sleep(.3)
d.get(BASE + '/ledger/#settings'); wait(lambda: '읽지 못한 알림 1' in txt('row-parse-sub'))
click('#set-home [data-tab="parse"]'); wait(lambda: vis('pr-home'))

# 읽지 못한 알림으로 만들기: 날짜·시각은 미리 칠해짐, 금액(원 없음)·가게는 눌러서
click('#pr-unread [data-pr-un]'); wait(lambda: vis('pr-edit') and vis('pr-mark'))
r = roles()
assert '12-17:date' in r and '13:02:time' in r and '9,800:-' in r, r
role('amount'); tok('9,800')
role('merchant'); tok('메가커피'); tok('강남점')
js("const e = document.getElementById('pr-card'); e.value = '신한카드'; e.dispatchEvent(new Event('input'))")
js("document.getElementById('pr-name').value = '신한 SOL페이'")
assert js("return document.getElementById('pr-tpl').value") == '{가게}\n{금액} KRW 결제 승인\n신한 SOL페이 {날짜} {시각}'
wait(lambda: '메가커피 강남점' in txt('pr-test') and '맞음 1개' in txt('pr-test'))
assert '못 읽음' in txt('pr-test') and no_overflow()
d.save_screenshot(os.path.join(shots, '1_make.png'))
click('#pr-save'); wait(lambda: vis('pr-home') and '읽지 못한 알림 1개' in txt('pr-home-msg'))
assert '신한 SOL페이' in txt('pr-rules') and '없어요' in txt('pr-unread')
assert any(x['merchant'] == '메가커피 강남점' for x in ledger.inbox(user))
d.save_screenshot(os.path.join(shots, '2_list.png'))

# 확인할 결제에서 '이 알림 읽는 법 고치기': 지금 읽은 가게가 미리 칠해짐 → 군더더기 낱말을 빼면 새 형식
d.get(BASE + '/ledger/#inbox')
lt = next(x for x in ledger.inbox(user) if x['amount'] == 7700)
wait(lambda: js(f"return !!document.querySelector('#inbox [data-item=\"{lt['id']}\"]')"))
click(f'#inbox [data-item="{lt["id"]}"] [data-ib-toggle]')
wait(lambda: js(f"return !!document.querySelector('#inbox [data-item=\"{lt['id']}\"] [data-ib-parse]')"))
click(f'#inbox [data-item="{lt["id"]}"] [data-ib-parse]')
wait(lambda: vis('pr-edit') and vis('pr-mark'))
r = roles()
assert '7,700:amount' in r and '김밥천국:merchant' in r and '적립예정:merchant' in r, r
role('merchant'); tok('롯데포인트'); tok('적립예정')
js("document.getElementById('pr-name').value = '롯데카드'")
wait(lambda: '김밥천국 강남점' in js("return document.querySelector('#pr-test td.diff') ? document.querySelector('#pr-test').textContent : ''"))
assert js("return document.querySelector('#pr-test td.old').textContent").startswith('김밥천국 강남점 롯데포인트')
d.save_screenshot(os.path.join(shots, '3_fix.png'))
click('#pr-save'); wait(lambda: vis('pr-home') and '1개를 다시 읽었어요' in txt('pr-home-msg'))
assert next(x for x in ledger.inbox(user) if x['amount'] == 7700)['merchant'] == '김밥천국 강남점'

# 고치기: 목록에서 이름을 누르면 본보기와 칠한 낱말 그대로
rid = next(r['id'] for r in ledger.parse_rules() if r['name'] == '롯데카드')
click(f'#pr-rules [data-pr-edit="{rid}"]'); wait(lambda: vis('pr-mark'))
r = roles()
assert '김밥천국:merchant' in r and '롯데포인트:-' in r, r
click('#pr-cancel'); wait(lambda: vis('pr-home'))

# 끄기·지우기
click(f'#pr-rules [data-pr-on="{rid}"]'); wait(lambda: '꺼 둠' in txt('pr-rules'))
assert not next(r for r in ledger.parse_rules() if r['id'] == rid)['enabled']
js("window.confirm = () => true")
click(f'#pr-rules [data-pr-del="{rid}"]'); wait(lambda: '롯데카드' not in txt('pr-rules'))
assert no_overflow()

# 기본 읽기 고치기: 결제 낱말에 '구매' 더하기·'체크' 빼기 → 시험(읽지 못한 알림이 결제로) → 저장, 특수 읽기 끄기, 모두 기본값으로
assert ledger.receive_hook(key, '[신한카드] 3,000원 구매 12/10 10:00 편의점', '신한카드') == 'ignored'
assert '코드에 정해 둔' in txt('pr-def-sub')
click('#pr-def-open'); wait(lambda: vis('pr-def') and '결제 낱말' in txt('pd-lists'))
# 뒤로가기는 한 칸 위 화면으로 (전체 설정으로 빠지지 않게): 브라우저 뒤로 · 머리줄 ← · 앱의 뒤로(ledgerBack)
on_parse = lambda: js("return location.hash") == '#settings/parse' and txt('set-title') == '알림 읽는 법'
click('#pd-lists [data-pd-list="noise"]'); wait(lambda: vis('pr-list'))
d.back(); wait(lambda: vis('pr-def') and on_parse())
click('#pd-lists [data-pd-list="noise"]'); wait(lambda: vis('pr-list'))
click('#set-back'); wait(lambda: vis('pr-def') and on_parse())
click('#pd-lists [data-pd-list="noise"]'); wait(lambda: vis('pr-list'))
js("window.ledgerBack()"); wait(lambda: vis('pr-def') and on_parse())
js("window.ledgerBack()"); wait(lambda: vis('pr-home') and on_parse())
click('#pr-new'); wait(lambda: vis('pr-edit'))
d.back(); wait(lambda: vis('pr-home') and on_parse())
d.back(); wait(lambda: vis('set-home') and not vis('pr-home'))
click('#set-home [data-tab="parse"]'); wait(lambda: vis('pr-home'))
click('#pr-def-open'); wait(lambda: vis('pr-def'))
click('#pd-lists [data-pd-list="pay_words"]'); wait(lambda: vis('pr-list') and '승인' in txt('pl-chips'))
wait(lambda: '바뀌는 것 0개' in txt('pl-test'))
js("document.getElementById('pl-word').value = '구매'"); click('#pl-add-btn')
js("[...document.querySelectorAll('#pl-chips [data-pl-def]')].find(b => b.textContent.startsWith('체크')).click()")
assert js("return [...document.querySelectorAll('#pl-chips .del')].map(b => b.textContent)") == ['체크↺']
assert js("return [...document.querySelectorAll('#pl-chips .add')].map(b => b.textContent)") == ['구매✕']
wait(lambda: '바뀌는 것 1개' in txt('pl-test') and '3,000원' in txt('pl-test'))
d.save_screenshot(os.path.join(shots, '4_default_list.png'))
click('#pl-save'); wait(lambda: vis('pr-def') and '저장했어요' in txt('pd-msg'))
assert '+1 −1' in txt('pd-lists')
assert ledger.receive_hook(key, '[신한카드] 4,000원 구매 12/11 10:00 편의점', '신한카드') == 'saved'
click('#pd-flags [data-pd-flag="skip_bill"]'); wait(lambda: '껐어요' in txt('pd-msg'))
assert ledger.parse_settings()['changed'] == 2 and '바꿈' in txt('pd-flags')
d.save_screenshot(os.path.join(shots, '5_default_home.png'))
click('#pd-reset-all'); wait(lambda: '기본값으로' in txt('pd-msg'))
assert ledger.parse_settings()['changed'] == 0 and '+1' not in txt('pd-lists')
js("window.ledgerBack()"); wait(lambda: vis('pr-home') and on_parse())    # 저장한 목록 화면으로 돌아가지 않음
assert no_overflow()
d.quit()
srv.shutdown()
print('OK')
