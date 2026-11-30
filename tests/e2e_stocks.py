"""주식 화면(/stocks/): 목록(합계·국내/해외·계좌·정렬·예수금) → 종목 상세(현재가·차트 기간·내 보유·거래 내역) →
다른 증권사 주식 직접 추가(찾기·고르기·미리 보기) → 상세에서 고치기·지우기 → YeYe홈 주식 카드 → 휴대폰 넘침 없음.
토스증권 API는 test_stocks.py의 가짜를 씀"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import time
import test_stocks as T   # 서버·가짜 토스 (끝까지 돌면서 시험도 한 번 지나감)
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

stocks, web_server, BASE = T.stocks, T.web_server, T.BASE
stocks.clear_cache()
SHOTS = shot_dir('stocks')
o = Options()
for a in ['--headless=new', '--window-size=420,900']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
flat = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, '')")   # 칸 사이 띄어쓰기 없이
click = lambda sel: js("document.querySelector(arguments[0]).click()", sel)
keys =lambda: js("return [...document.querySelectorAll('#rows .row')].map(r => r.dataset.key)")


def wait(cond, seconds=10):
    for _ in range(int(seconds * 5)):
        if cond():
            return
        time.sleep(.2)
    raise AssertionError('기다려도 안 됨')
try:
    d.get(BASE + '/stocks/'); time.sleep(1.5)
    assert vis('auth') and not vis('list-view')
    js("localStorage.setItem('admin_token', arguments[0])", web_server.ADMIN_TOKEN)
    # 직접 넣은 종목 하나를 미리 (키움 카카오 20주)
    T.call('/api/ledger/stocks', {'action': 'add', 'broker': '키움증권', 'symbol': '035720', 'quantity': 20, 'avg_price': 48000, 'memo': 'ISA 계좌'}, T.admin)
    d.get(BASE + '/stocks/'); time.sleep(2)
    wait(lambda: vis('list-view') and keys())
    assert vis('list-view') and not vis('setup') and not vis('auth')
    # 국내 정규장 중(가짜)이고 국내 종목이 있으니 30초마다 새로 고침
    assert txt('sum-value').endswith('원') and txt('updated').endswith('기준 · 30초마다'), txt('updated')
    assert js("return window.stocksAuto()") == {'open': True, 'scheduled': True}
    assert keys()[0] == 'toss-AAPL' and len(keys()) == 3, keys()                  # 평가금액순
    manual = js("return document.querySelector('#rows .row.manual').textContent.replace(/\\s+/g, ' ')")
    assert '카카오' in manual and '직접 입력' in manual and '38,900원 +1.2% 평단 48,000원 · 20주 · 키움' in manual and '−182,000 (−19.0%)' in manual, manual
    # 아랫줄 맨 앞은 현재가와 오늘 등락률 (해외는 달러)
    # 둘째 줄은 현재가와 오늘 등락률, 셋째 줄은 평단 · 수량 · 증권사 (해외는 달러)
    small = js("return [...document.querySelectorAll('#rows .row .n small')].map(s => s.textContent)")
    assert small[:4] == ['현재가 $231.40 +0.6%', '평단 $198.00 · 5주 · 토스', '현재가 72,400원 −0.8%', '평단 68,000원 · 12주 · 토스'], small
    # 오른쪽도 라벨: 평가 · 수익
    right = js("return document.querySelector('#rows .row .v').textContent.replace(/\s+/g, ' ').trim()")
    assert right == '평가 1,608,230원수익 +232,130 (+16.9%)', right
    assert js("return document.querySelector('#rows .row .n small span:not(.k)').classList.contains('up')")
    assert js("return document.querySelector('#rows .row.manual .v small').classList.contains('down')")
    assert '예수금' in txt('cash') and '132,400원' in txt('cash')
    assert js("return [...document.querySelectorAll('#chips button')].map(b => b.textContent)") == ['전체 3', '국내 2', '해외 1'] and vis('acct')
    d.save_screenshot(os.path.join(SHOTS, '1_list.png'))
    # 거르기: 해외만, 키움만(예수금 숨김), 정렬 이름순 (이 기기에 기억)
    click('#chips [data-c="US"]'); time.sleep(.2)
    assert keys() == ['toss-AAPL']
    click('#chips [data-c="all"]')
    js("const s = document.getElementById('acct'); s.value = '키움증권'; s.dispatchEvent(new Event('change'))"); time.sleep(.2)
    assert len(keys()) == 1 and not vis('cash') and txt('sum-value') == '778,000원'
    js("const s = document.getElementById('acct'); s.value = ''; s.dispatchEvent(new Event('change'))")
    js("const s = document.getElementById('sort'); s.value = 'name'; s.dispatchEvent(new Event('change'))"); time.sleep(.2)
    assert [k.split('-')[0] for k in keys()] and js("return [...document.querySelectorAll('#rows .row b')].map(b => b.firstChild.textContent)") == ['삼성전자', '애플', '카카오']
    js("const s = document.getElementById('sort'); s.value = 'value'; s.dispatchEvent(new Event('change'))")
    assert js("return localStorage.getItem('stocks_sort')") == 'value'

    # ---- 상세 (토스 종목): 달러 현재가 · 원화 · 오늘 등락 · 차트 · 내 보유 · 거래 내역
    click('#rows .row[data-key="toss-AAPL"]')
    wait(lambda: '거래' in txt('d-tx-sec') and '구매' in txt('d-tx') and js("return !!document.querySelector('#chart polyline')"))
    assert vis('detail-view') and not vis('list-view') and js("return location.hash") == '#toss-AAPL'
    assert txt('d-name') == '애플' and txt('d-sub') == 'AAPL · 나스닥' and txt('d-price') == '$231.40', (txt('d-sub'), txt('d-price'))
    assert '321,646원' in txt('d-change') and '오늘 +$1.38 (+0.6%)' in txt('d-change'), txt('d-change')
    assert js("return document.querySelectorAll('#chart polyline').length") == 1 and '내 평단 $198.00' in txt('chart')   # 점선 = 평균 단가
    assert js("return document.querySelector('#ranges .on').dataset.r") == '3m'
    hold = flat('d-hold')
    assert '보유수량5주' in hold and '평균단가$198.00' in hold and '비중' in hold and '3종목중1위' in hold, hold
    assert vis('d-tx-sec') and '구매2주' in flat('d-tx') and '주당$205.10' in flat('d-tx') and '2026.10.14.' in flat('d-tx'), flat('d-tx')
    assert not vis('d-actions') and '환율 1,390원' in txt('d-foot')
    d.save_screenshot(os.path.join(SHOTS, '2_detail.png'))
    click('#ranges [data-r="1d"]')
    wait(lambda: ':' in (js("const t = document.querySelector('#chart svg text:last-of-type'); return t ? t.textContent : ''") or ''))
    assert js("return localStorage.getItem('stocks_range')") == '1d' and js("return document.querySelectorAll('#chart polyline').length") == 1, txt('chart')
    assert ':' in js("return document.querySelector('#chart svg text:last-of-type').textContent")
    click('#ranges [data-r="3m"]'); time.sleep(.8)
    # 뒤로가기로 목록
    d.back(); time.sleep(.8)
    assert vis('list-view') and not vis('detail-view') and js("return location.hash") == ''

    # ---- 직접 넣은 종목 상세: 평단 점선 · 고치기·지우기, 거래 내역 없음
    click('#rows .row.manual')
    wait(lambda: '오늘' in txt('d-change') and '비중' in txt('d-hold'))
    assert txt('d-tag') == '직접 입력 · 키움증권' and vis('d-actions') and not vis('d-tx-sec') and '메모ISA계좌' in flat('d-hold')
    assert txt('d-price') == '38,900원' and '오늘 +460원 (+1.2%)' in txt('d-change'), txt('d-change')

    # ---- 고치기: 수량 30주 → 저장하면 상세가 새로
    click('#d-edit'); time.sleep(.3)
    assert vis('sheet') and txt('m-title') == '직접 넣은 주식 고치기' and vis('m-picked') and not vis('m-search-box') and not vis('m-repick')
    js("document.getElementById('m-qty').value = '30'; document.getElementById('m-qty').dispatchEvent(new Event('input'))")
    assert '1,167,000원' in txt('m-preview'), txt('m-preview')
    click('#m-save')
    wait(lambda: '보유수량30주' in flat('d-hold'))
    assert not vis('sheet') and '보유수량30주' in flat('d-hold') and stocks.manual_rows()[0]['quantity'] == 30

    # ---- 새로 추가: 찾기 → 고르기 → 현재가·미리 보기 → 추가
    d.back(); time.sleep(.8)
    click('#add-open'); time.sleep(.4)
    assert vis('sheet') and txt('m-title') == '주식 직접 추가' and js("return document.getElementById('m-broker').value") == '키움증권'
    js("const q = document.getElementById('m-q'); q.value = '삼성'; q.dispatchEvent(new Event('input'))")
    wait(lambda: js("return document.querySelectorAll('#m-results button').length") > 0)
    assert js("return [...document.querySelectorAll('#m-results button')].map(b => b.firstChild.textContent)") == ['삼성전자', '삼성전자우']
    # 안 고르고 추가하면 안내
    click('#m-save'); time.sleep(.2)
    assert txt('m-msg') == '종목을 골라 주세요.'
    click('#m-results button[data-i="0"]')
    wait(lambda: vis('m-picked'))
    assert vis('m-picked') and '삼성전자' in txt('m-picked') and '005930 · 코스피' in txt('m-picked') and txt('m-cur') == '원'
    js("document.getElementById('m-broker').value = '삼성증권'")
    js("document.getElementById('m-qty').value = '3'; document.getElementById('m-avg').value = '70,000'; document.getElementById('m-qty').dispatchEvent(new Event('input'))")
    d.save_screenshot(os.path.join(SHOTS, '3_add.png'))
    click('#m-save')
    wait(lambda: len(keys()) == 4)
    assert not vis('sheet') and len(keys()) == 4
    added = next(r for r in stocks.manual_rows() if r['symbol'] == '005930')
    assert (added['broker'], added['quantity'], added['avg_price']) == ('삼성증권', 3, 70000)
    assert '현재가 없음' in js("return document.querySelector(`#rows .row[data-key=\"m-${arguments[0]}\"]`).textContent", added['id'])   # 가짜 토스에 삼성전자 현재가 없음

    # ---- 지우기
    d.get(BASE + f"/stocks/#m-{added['id']}")
    wait(lambda: vis('detail-view'))
    assert vis('detail-view') and txt('d-name') == '삼성전자'
    js("window.confirm = () => true")
    click('#d-del')
    wait(lambda: vis('list-view') and len(keys()) == 3)
    assert vis('list-view') and len(keys()) == 3 and all(r['symbol'] != '005930' for r in stocks.manual_rows())

    # ---- 휴대폰 폭: 가로로 넘치지 않음 (목록·상세·추가 창)
    for path in ('/stocks/', '/stocks/#toss-AAPL'):
        d.get(BASE + path); time.sleep(2)
        assert js("return document.documentElement.scrollWidth <= innerWidth"), path
    d.get(BASE + '/stocks/'); time.sleep(1.5)
    click('#add-open'); time.sleep(.3)
    assert js("return document.documentElement.scrollWidth <= innerWidth")

    # ---- YeYe홈 주식 카드: 총 평가금액·오늘·총 수익, 누르면 주식 화면
    d.get(BASE + '/yeye/')
    wait(lambda: vis('stock-card') and '오늘' in txt('stock-body'))
    assert vis('stock-card'), txt('stock-body')
    body = txt('stock-body')
    total = f"{round(stocks.state()['totals']['value']):,}원"
    assert body.startswith(total) and '오늘' in body and '총 수익' in body, (body, total)
    assert js("return [...document.querySelectorAll('#cards [data-card]')].filter(c => !c.hidden).map(c => c.dataset.card)")[:3] == ['duty', 'spend', 'stocks']
    d.save_screenshot(os.path.join(SHOTS, '4_yeye.png'))
    click('#stock-card'); time.sleep(2)
    assert js("return location.pathname") == '/stocks/' and vis('list-view')
    print('E2E STOCKS OK')
finally:
    d.quit()
