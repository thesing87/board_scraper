"""주식 화면(/stocks/): 아래 메뉴(내 주식·관심·자산 추이·비중·설정) · 맨 위 시장 지표 줄 →
목록(합계·국내/해외·계좌·정렬·예수금) → 종목 상세(현재가·차트 기간·내 보유·거래 내역) →
다른 증권사 주식 직접 추가(찾기·고르기·미리 보기) → 상세에서 고치기·지우기 → YeYe홈 주식 카드 → 휴대폰 넘침 없음.
토스증권 API는 test_stocks.py의 가짜를 씀"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir, board_admin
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
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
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
    assert '카카오' in manual and '직접 입력' in manual and '38,900원 +' in manual and '원+1.2% 평단 48,000원 · 20주 · 키움' in manual and '−182,000 (−19.0%)' in manual, manual
    # 둘째 줄은 현재가(크고 굵게, 라벨 없음)와 오늘 오른 단가(한 주당)·등락률 칩, 셋째 줄은 평단 · 수량 · 증권사 (해외는 달러)
    px = js("return [...document.querySelectorAll('#rows .row .n .px')].map(s => s.textContent)")
    assert px[0] == '$231.40 +$1.38+0.6%' and px[1].startswith('72,400원 −') and px[1].endswith('원−0.8%'), px
    assert js("return [...document.querySelectorAll('#rows .row .n .px .d-unit')].map(e => e.classList.contains('up') ? 'up' : 'down')") == ['up', 'down', 'up']
    small = js("return [...document.querySelectorAll('#rows .row .n small')].map(s => s.textContent)")
    assert small[:2] == ['평단 $198.00 · 5주 · 토스', '평단 68,000원 · 12주 · 토스'], small
    assert js("return getComputedStyle(document.querySelector('#rows .row .n .px')).fontSize") == '15px'
    assert js("return [...document.querySelectorAll('#rows .row .chip-rate')].map(c => c.classList.contains('up') ? 'up' : 'down')") == ['up', 'down', 'up']
    assert js("return getComputedStyle(document.querySelector('#rows .chip-rate.up')).backgroundColor") != 'rgba(0, 0, 0, 0)'
    # 오른쪽은 라벨: 평가 · 오늘(오늘 손익) · 수익
    right = js("return document.querySelector('#rows .row .v').textContent.replace(/\\s+/g, ' ').trim()")
    assert right.startswith('평가 1,608,230원오늘 +') and right.endswith('수익 +232,130 (+16.9%)'), right
    # ---- 비중: 목록엔 얇은 막대만, 누르거나 아래 메뉴 '비중'이면 원그래프 (#weight)
    total = 1608230 + 868800 + 778000
    assert not vis('weight-view') and vis('w-bar') and js("return document.querySelectorAll('#w-bar i').length") == 3
    assert js("return document.getElementById('w-bar').title") == f'비중 보기 · 애플 {round(1608230 / total * 100)}%'
    assert vis('tabbar') and js("return document.querySelector('#tabbar .on').dataset.tab") == 'my'
    click('#w-bar')
    wait(lambda: vis('weight-view'))
    assert not vis('list-view') and js("return location.hash") == '#weight' and js("return document.querySelector('#tabbar .on').dataset.tab") == 'weight'
    assert not vis('mkt')   # 시장 지표 줄은 내 주식·관심 탭에만
    # 원그래프: 종목(4위까지 따로) · 국내/해외 · 증권사, 누르면 그 종목
    assert vis('weight-sec') and js("return document.querySelectorAll('#w-pie circle[data-i]').length") == 3
    legend = js("return [...document.querySelectorAll('#w-legend .w-row')].map(r => r.textContent.replace(/\\s+/g, ' ').trim())")
    assert legend == [f'애플{1608230 / total * 100:.1f}%', f'삼성전자{868800 / total * 100:.1f}%', f'카카오{778000 / total * 100:.1f}%'], legend
    assert '3종목' in txt('w-pie') and f'{round(total / 10000):,}만' in txt('w-pie'), txt('w-pie')
    click('#w-modes [data-w="country"]'); time.sleep(.2)
    assert js("return [...document.querySelectorAll('#w-legend .w-row span')].map(s => s.textContent)") == ['국내', '해외']
    click('#w-modes [data-w="broker"]'); time.sleep(.2)
    assert js("return [...document.querySelectorAll('#w-legend .w-row span')].map(s => s.textContent)") == ['토스증권', '키움증권']
    assert js("return localStorage.getItem('stocks_weight')") == 'broker'
    click('#w-modes [data-w="item"]'); time.sleep(.2)
    assert js("return localStorage.getItem('stocks_weight')") is None
    d.save_screenshot(os.path.join(SHOTS, '1b_weight.png'))
    # 원그래프 종목을 누르면 그 종목 상세, 뒤로가면 비중, 또 뒤로가면 목록
    click('#w-legend .w-row[data-i="2"]')
    wait(lambda: vis('detail-view'))
    assert js("return location.hash").startswith('#m-'), js("return location.hash")
    d.back(); wait(lambda: vis('weight-view'))
    click('#tabbar [data-tab="my"]'); wait(lambda: vis('list-view'))
    assert js("return location.hash") == '' and vis('mkt')
    # 목록에서 해외만 고르면 비중 화면도 해외만 (제목 옆에 '해외')
    click('#chips [data-c="US"]'); time.sleep(.2)
    assert js("return document.querySelectorAll('#w-bar i').length") == 1
    click('#tabbar [data-tab="weight"]'); wait(lambda: vis('weight-view'))
    assert js("return [...document.querySelectorAll('#w-legend .w-row span')].map(s => s.textContent)") == ['애플'] and txt('w-scope') == '해외'
    click('#tabbar [data-tab="my"]'); wait(lambda: vis('list-view'))
    click('#chips [data-c="all"]'); time.sleep(.2)
    # 주소로 바로 들어와도 비중 탭, 마지막에 본 탭을 기억해 처음 열면 그 탭
    d.get(BASE + '/stocks/#weight'); wait(lambda: vis('weight-view'))
    assert js("return localStorage.getItem('stocks_tab')") == 'weight'
    d.get(BASE + '/stocks/'); wait(lambda: vis('weight-view'))
    assert js("return location.hash") == '#weight'
    click('#tabbar [data-tab="my"]'); wait(lambda: vis('list-view'))
    assert js("return document.querySelector('#rows .row.manual .v small:last-child').classList.contains('down')")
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
    # 필터는 늘 두 줄: 위는 국내·해외 칩 + 보기 버튼(오른쪽 끝), 아래는 계좌·정렬 — 휴대폰 폭(375)에서도
    for w in (375, 420):
        d.set_window_size(w, 900); time.sleep(.3)
        top = lambda sel: js("return Math.round(document.querySelector(arguments[0]).getBoundingClientRect().top)", sel)
        assert top('#view') == top('#chips') < top('#sort') == top('#acct'), (w, top('#view'), top('#chips'), top('#sort'))
        assert js("const v = document.getElementById('view').getBoundingClientRect(), r = document.getElementById('rows').getBoundingClientRect(); return Math.abs(v.right - r.right) < 2")
    # 두 줄 보기: 한 줄에 종목 둘 (카드: 이름 · 현재가 · 평가 · 수익률), 이 기기에 기억, 눌러서 상세로
    order = keys()
    click('#view [data-v="grid"]'); time.sleep(.2)
    assert js("return document.getElementById('rows').classList.contains('grid')") and keys() == order
    assert js("return localStorage.getItem('stocks_view')") == 'grid' and js("return document.querySelector('#view [data-v=\"grid\"]').classList.contains('on')")
    tops = js("return [...document.querySelectorAll('#rows .row.tile')].map(r => Math.round(r.getBoundingClientRect().top))")
    assert len(tops) == 3 and tops[0] == tops[1] != tops[2]
    assert js("return document.querySelectorAll('#rows .row.tile .meta div').length") == 12 and '평단' not in txt('rows')
    apple = js("return document.querySelector('#rows .row.tile[data-key=\"toss-AAPL\"] .meta').textContent.replace(/\\s+/g, ' ').trim()")
    assert apple.startswith('평가 1,608,230원 오늘 +') and '수익 +' in apple and '원 수익률 +' in apple, apple
    assert js("return document.querySelector('#rows .row.tile[data-key=\"toss-AAPL\"] .dl').textContent") == '+$1.38+0.6%'
    d.save_screenshot(os.path.join(SHOTS, 'list_grid.png'))
    d.refresh(); wait(lambda: js("return document.querySelectorAll('#rows .row.tile').length") == 3)
    click('#rows .row.tile[data-key="toss-AAPL"]'); wait(lambda: vis('detail-view'))
    click('#back'); wait(lambda: vis('list-view'))
    # 세 줄 보기: 한 줄에 셋, 등락 칩은 현재가 아래, 평가·수익은 전체 금액, '직접 입력' 글자 없음
    click('#view [data-v="grid3"]'); time.sleep(.2)
    assert js("return localStorage.getItem('stocks_view')") == 'grid3' and keys() == order
    tops = js("return [...document.querySelectorAll('#rows .row.tile')].map(r => Math.round(r.getBoundingClientRect().top))")
    assert len(set(tops)) == 1
    assert '1,608,230원' in txt('rows') and '만' not in txt('rows') and js("return [...document.querySelectorAll('#rows .row.tile .meta div:nth-child(-n+2) span:last-child')].every(e => /^[+−]?[0-9,]+원$/.test(e.textContent))") and '직접 입력' not in txt('rows') and js("return document.querySelector('#rows .row.tile.manual') !== null")
    assert js("return [...document.querySelectorAll('#rows .row.tile .px, #rows .row.tile .nm, #rows .row.tile .meta div')].every(e => e.scrollWidth <= e.clientWidth)")
    d.save_screenshot(os.path.join(SHOTS, 'list_grid3.png'))
    click('#view [data-v="list"]'); time.sleep(.2)
    assert not js("return document.getElementById('rows').classList.contains('grid')") and js("return localStorage.getItem('stocks_view')") is None

    # ---- 상세 (토스 종목): 달러 현재가 · 원화 · 오늘 등락 · 차트 · 내 보유 · 거래 내역
    click('#rows .row[data-key="toss-AAPL"]')
    wait(lambda: '거래' in txt('d-tx-sec') and '구매' in txt('d-tx') and js("return !!document.querySelector('#chart polyline')"))
    assert vis('detail-view') and not vis('list-view') and js("return location.hash") == '#toss-AAPL'
    assert txt('d-name') == '애플' and txt('d-sub') == 'AAPL · 나스닥' and txt('d-price') == '$231.40', (txt('d-sub'), txt('d-price'))
    assert '321,646원' in txt('d-change') and '오늘 +$1.38 (+0.6%)' in txt('d-change'), txt('d-change')
    assert js("return document.querySelectorAll('#chart polyline').length") == 1 and '내 평단 $198.00' in txt('chart')   # 점선 = 평균 단가
    assert js("return document.querySelector('#ranges .on').dataset.r") == '3m'
    hold = flat('d-hold')
    assert '오늘수익+' in hold and '오늘1주당+$1.38(+0.6%)·1,918원' in hold and '보유수량5주' in hold and '평균단가$198.00' in hold and '비중' in hold and '3종목중1위' in hold, hold
    assert vis('d-tx-sec') and '구매2주' in flat('d-tx') and '주당$205.10' in flat('d-tx') and '2026.10.14.' in flat('d-tx'), flat('d-tx')
    assert not vis('d-actions') and '환율 1,390원' in txt('d-foot')
    d.save_screenshot(os.path.join(SHOTS, '2_detail.png'))
    # ---- 차트를 짚으면(마우스를 올리면): 세로선·말풍선(날짜 · 가격), 맨 위가 그날 가격·날짜·평단 대비. 나가면 다시 현재가
    from selenium.webdriver import ActionChains
    chart = d.find_element('id', 'chart')
    w = chart.size['width']
    ActionChains(d).move_to_element_with_offset(chart, -w // 2 + 2, 0).perform(); time.sleep(.3)   # 맨 왼쪽 = 가장 오래된 날
    assert js("return document.getElementById('cross').getAttribute('display')") != 'none'
    tip = js("return document.getElementById('cross-text').textContent")
    assert tip.endswith('· $265.00'), tip                       # 가짜 3달 차트의 가장 오래된 점 (265)
    assert txt('d-price') == '$265.00' and '종가' in txt('d-change') and '평단 대비 +33.8%' in txt('d-change'), (txt('d-price'), txt('d-change'))
    # 맨 오른쪽 = 마지막 날. 하루가 5px쯤이라 끝에서 3px만 떨어져도 전날이 잡힘 → 너비가 홀수여도 맨 끝 1px 안을 짚음
    ActionChains(d).move_to_element_with_offset(chart, (w - 1) // 2, 0).perform(); time.sleep(.3)
    tip = js("return document.getElementById('cross-text').textContent")
    assert tip.endswith('· $200.00'), tip
    assert float(js("return document.getElementById('cross-fade').getAttribute('width')")) < 3
    ActionChains(d).move_to_element_with_offset(chart, -w // 6, 0).perform(); time.sleep(.3)
    d.save_screenshot(os.path.join(SHOTS, '2b_cross.png'))
    ActionChains(d).move_to_element(d.find_element('id', 'd-name')).perform(); time.sleep(.3)
    assert js("return document.getElementById('cross').getAttribute('display')") == 'none' and txt('d-price') == '$231.40' and '오늘' in txt('d-change')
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

    # ---- 자산 추이: 아래 메뉴 '자산 추이' → 그래프·달력·월별, 어림 구간(기록 전) 표시, 날짜를 누르면 그날 내용
    stocks.record_history(stocks.state())
    d.get(BASE + '/stocks/')
    wait(lambda: vis('list-view') and keys())
    click('#tabbar [data-tab="trend"]')
    wait(lambda: vis('trend-view') and js("return !!document.querySelector('#t-chart svg')"))
    assert '전은 어림' in txt('t-legend') and txt('t-range-lbl') == '3개월 동안', txt('t-legend')
    click('#t-prev')    # 앞 달은 어림한 날들 (≈)
    assert js("return document.querySelectorAll('#t-cal .cell.est').length") > 0 and not js("return document.getElementById('t-calnote').hidden")
    cell = js("const c = [...document.querySelectorAll('#t-cal .cell[data-k]')][2]; c.click(); return c.dataset.k")
    assert js("return document.querySelector('#t-cal .cell.sel').dataset.k") == cell and '어림' in txt('t-day') and '평가금액' in txt('t-day')
    assert js("return document.querySelectorAll('#t-months .mrow').length") == 12 and '올해' in txt('t-ysum')
    click('#t-ranges [data-r="1y"]'); click('#t-modes [data-m="pl"]')
    assert txt('t-range-lbl') == '1년 동안' and '총 수익' in txt('t-legend')
    d.save_screenshot(os.path.join(SHOTS, '4b_trend.png'))
    click('#tabbar [data-tab="my"]')
    wait(lambda: vis('list-view'))

    # ---- 시장 지표 줄 (가짜 네이버 시세, test_stocks): 여섯 개, 못 받은 S&P 500은 '못 받았어요', 누르면 지표 상세
    wait(lambda: js("return document.querySelectorAll('#mkt .mk').length") == 6)
    mk = js("return [...document.querySelectorAll('#mkt .mk')].map(b => b.querySelector('.t').textContent + '|' + b.querySelector('.p').textContent + '|' + b.querySelector('.c').textContent)")
    assert mk[0] == '코스피|5,309.55|▲ 88.38 +1.69%' and mk[1].endswith('▼ 3.23 −0.44%') and mk[2].startswith('원/달러|1,324.50'), mk
    assert '못 받았어요' in mk[4] and js("return document.querySelectorAll('#mkt .mk[data-id=\"KOSPI\"] polyline').length") == 1
    click('#mkt .mk[data-id="KOSPI"]')
    wait(lambda: vis('detail-view') and js("return !!document.querySelector('#chart polyline')"))
    assert js("return location.hash") == '#i-KOSPI' and txt('d-name') == '코스피' and txt('d-price') == '5,309.55' and '▲ 88.38 (+1.69%)' in txt('d-change')
    assert not vis('d-hold-sec') and not vis('d-star') and vis('d-others-sec') and '원/달러' in txt('d-others') and not vis('mkt')
    click('#ranges [data-r="1d"]')
    wait(lambda: ':' in (js("const t = document.querySelector('#chart svg text:last-of-type'); return t ? t.textContent : ''") or ''))   # 1일은 분 단위
    assert js("return localStorage.getItem('stocks_irange')") == '1d'
    click('#d-others [data-id="IXIC"]')
    wait(lambda: txt('d-name') == '나스닥' and js("return document.querySelector('#ranges [data-r=\"1d\"]').hidden"))
    assert js("return document.querySelector('#ranges .on').dataset.r") == '3m' and '미국 지수 · 마감' == txt('d-sub')
    d.save_screenshot(os.path.join(SHOTS, '6_index.png'))
    click('#back'); wait(lambda: vis('list-view'))

    # ---- 관심 탭: 찾기 → ☆ → 관심 종목 줄(보유 꼬리표·작은 그래프), 되돌리기, 갖고 있지 않은 종목 상세, 빼기
    T.call('/api/ledger/stocks', {'action': 'watch-add', 'symbol': 'NVDA'}, T.admin)
    click('#tabbar [data-tab="watch"]')
    wait(lambda: vis('watch-view') and js("return document.querySelectorAll('#wl-rows .wrow').length") == 2)
    assert vis('mkt') and js("return [...document.querySelectorAll('#wl-rows .row')].map(r => r.dataset.sym)") == ['035720', 'NVDA']
    assert '보유' in js("return document.querySelector('#wl-rows .row[data-sym=\"035720\"]').textContent") and '$138.25' in txt('wl-rows')
    assert js("return document.querySelectorAll('#wl-rows .spark polyline').length") == 2 and '±5%·±10%' in txt('wl-foot')
    js("document.getElementById('wf-q').focus()"); time.sleep(.2)
    assert vis('wf-sec') and not vis('wl-sec') and vis('wf-cancel') and not vis('mkt')
    js("const q = document.getElementById('wf-q'); q.value = '애플'; q.dispatchEvent(new Event('input'))")
    wait(lambda: js("return !!document.querySelector('#wf-results [data-star=\"AAPL\"]')"))
    assert '$231.40' in txt('wf-results') and txt('wf-results').count('보유') == 1
    click('#wf-results [data-star="AAPL"]')
    wait(lambda: js("return document.querySelector('#wf-results [data-star=\"AAPL\"]').textContent") == '★' and vis('toast'))
    assert txt('toast-text') == '애플을 관심 종목에 넣었어요' and [r['symbol'] for r in stocks._watch_rows(1)][-1] == 'AAPL'
    click('#toast-undo')
    wait(lambda: 'AAPL' not in [r['symbol'] for r in stocks._watch_rows(1)])
    # 별표를 누르고 목록 답이 오기 전에 '취소'로 돌아가도, 답이 오면 새 종목이 목록에 보임 (답을 0.8초 늦춤)
    js("""const f = window.fetch; window.fetch = async (u, o) => { const r = await f(u, o);
        if (String(u).startsWith('/api/ledger/stocks/watch')) await new Promise(k => setTimeout(k, 800)); return r; }""")
    click('#wf-results [data-star="AAPL"]')
    wait(lambda: 'AAPL' in [r['symbol'] for r in stocks._watch_rows(1)])
    click('#wf-cancel'); time.sleep(.3)
    wait(lambda: js("return document.querySelectorAll('#wl-rows .wrow').length") == 3)
    d.save_screenshot(os.path.join(SHOTS, '7_watch.png'))
    # 갖고 있지 않은 종목 → 관심 종목 상세: ★, 시세 요약, '내 보유' 대신 추가 단추
    click('#wl-rows .row[data-sym="NVDA"]')
    wait(lambda: vis('detail-view') and '52주 최고' in txt('d-quote'))
    assert js("return location.hash") == '#w-NVDA' and txt('d-name') == '엔비디아' and txt('d-price') == '$138.25' and txt('d-star') == '★'
    assert vis('d-nohold') and not vis('d-actions') and '전일종가$139.70' in flat('d-quote'), flat('d-quote')
    d.save_screenshot(os.path.join(SHOTS, '7b_watch_detail.png'))
    click('#d-star'); wait(lambda: txt('d-star') == '☆')
    assert 'NVDA' not in [r['symbol'] for r in stocks._watch_rows(1)]
    click('#d-star'); wait(lambda: txt('d-star') == '★')
    # 가진 종목은 보유 상세 (제목 옆 ★)
    click('#back'); wait(lambda: vis('watch-view'))
    click('#wl-rows .row[data-sym="035720"]')
    wait(lambda: vis('detail-view') and vis('d-hold-sec'))
    assert js("return location.hash").startswith('#m-') and txt('d-star') == '★' and not vis('d-quote-sec')
    click('#back'); wait(lambda: vis('watch-view'))
    # 오늘 등락순, 왼쪽으로 밀면 '빼기'
    js("const s = document.getElementById('wl-sort'); s.value = 'day_rate'; s.dispatchEvent(new Event('change'))"); time.sleep(.2)
    assert js("return localStorage.getItem('stocks_wsort')") == 'day_rate' and not js("return !!document.querySelector('#wl-rows .grip')")
    js("const s = document.getElementById('wl-sort'); s.value = 'mine'; s.dispatchEvent(new Event('change'))"); time.sleep(.2)
    js("document.querySelector('#wl-rows .wrow:last-child').classList.add('open')")
    click('#wl-rows .wrow:last-child .del')
    wait(lambda: js("return document.querySelectorAll('#wl-rows .wrow').length") == 2)
    assert js("return document.documentElement.scrollWidth <= innerWidth")

    # ---- 설정 탭: 알림 켜고 끄기·기준(두 개까지)·아침 시각·밤에는 조용히, 시장 지표 끄기, 금액 가리기, 연결
    import stock_alerts
    click('#tabbar [data-tab="settings"]')
    wait(lambda: vis('settings-view') and js("return !!document.querySelector('#s-alerts .sw[data-k=\"on\"]')"))
    assert '연결됨' in txt('s-conn') and not vis('setup-help') and '텔레그램이 아직 연결되지 않아' in txt('s-alerts')
    click('#s-alerts .sw[data-k="avg"]')
    wait(lambda: stock_alerts.settings()['avg'] is False)
    click('#s-alerts [data-lv="watch_levels"][data-v="3"]')
    wait(lambda: stock_alerts.settings()['watch_levels'] == [3, 10])     # 셋째를 고르면 먼저 고른 5%가 빠짐
    click('#s-alerts [data-hour="9"]')
    wait(lambda: stock_alerts.settings()['morning_hour'] == 9)
    click('#s-alerts .sw[data-k="quiet"]')
    wait(lambda: stock_alerts.settings()['quiet'] is True)
    js("const s = document.getElementById('q-from'); s.value = '22'; s.dispatchEvent(new Event('change', {bubbles: true}))")
    wait(lambda: stock_alerts.settings()['quiet_from'] == 22)
    js("const s = document.getElementById('q-to'); s.value = '22'; s.dispatchEvent(new Event('change', {bubbles: true}))")   # 시작과 같으면 거절, 되돌림
    wait(lambda: '같아요' in txt('s-msg'))
    assert stock_alerts.settings()['quiet_to'] == 7 and js("return document.getElementById('q-to').value") == '7'
    click('#s-alerts .sw[data-k="on"]')
    wait(lambda: stock_alerts.settings()['on'] is False and js("return document.querySelectorAll('#s-alerts .set-row.dim').length") > 5)
    d.save_screenshot(os.path.join(SHOTS, '8_settings.png'))
    stock_alerts.save_settings({'alerts': dict(stock_alerts.DEFAULTS)})
    # 시장 지표 끄기 (이 기기에만)
    click('#s-mk .sw[data-id="JPYKRW"]'); time.sleep(.2)
    assert js("return JSON.parse(localStorage.getItem('stocks_mk')).off") == ['JPYKRW']
    # 금액 가리기 · 해외 주식 달러로
    click('#s-view .sw[data-k="mask"]'); click('#s-view [data-usd="1"]')
    click('#tabbar [data-tab="my"]'); wait(lambda: vis('list-view'))
    assert js("return document.querySelectorAll('#mkt .mk').length") == 5
    assert txt('sum-value') == '●●●원' and vis('reveal') and '평가 $●●●' in js("return document.querySelector('#rows .row[data-key=\"toss-AAPL\"] .v').textContent")
    click('#reveal'); time.sleep(.2)
    assert txt('sum-value').replace(',', '').rstrip('원').isdigit() and '평가 $1,157.00' in js("return document.querySelector('#rows .row[data-key=\"toss-AAPL\"] .v').textContent")
    js("localStorage.removeItem('stocks_mask'); localStorage.removeItem('stocks_usd'); localStorage.removeItem('stocks_mk')")

    # ---- 휴대폰 폭: 가로로 넘치지 않음 (목록·상세·추가 창)
    for path in ('/stocks/', '/stocks/#toss-AAPL', '/stocks/#trend', '/stocks/#watch', '/stocks/#settings', '/stocks/#i-KOSPI', '/stocks/#w-NVDA'):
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
    assert js("return location.pathname") == '/stocks/', js("return location.href")   # 주식 화면은 마지막에 보던 곳(#settings 등)으로 열림

    # ---- 대시보드 주식 카드 (관리자 기기): 가계부 로그인이 없어도 관리자 키로 로그인해 보임,
    # 머리 줄은 계좌 · 기준 시각 · 장 중, 합계, 오늘 많이 움직인 종목 3개(같은 종목은 한 번), 누르면 그 종목
    # 종목을 둘 더 (키움 SK하이닉스, 엔비디아) → 움직인 종목 5개
    T.TOSS['info'].update({'000660': {'symbol': '000660', 'name': 'SK하이닉스', 'market': 'KOSPI', 'currency': 'KRW'},
                           'NVDA': {'symbol': 'NVDA', 'name': '엔비디아', 'market': 'NASDAQ', 'currency': 'USD'}})
    T.TOSS['prices'].update({'000660': '1191000', 'NVDA': '150.49'})
    T.TOSS['prev'].update({'000660': '1111000', 'NVDA': '149.30'})
    for sym, q, a in (('000660', 2, 1500000), ('NVDA', 3, 120)):
        assert T.call('/api/ledger/stocks', {'action': 'add', 'broker': '키움증권', 'symbol': sym, 'quantity': q, 'avg_price': a}, T.admin)[0] == 200
    stocks.clear_cache()
    d.delete_all_cookies()
    board_admin(d, BASE)   # 대시보드는 로그인해야 들어옴 (web_server.py SITE_LOCKED_PAGES)
    d.get(BASE + '/')
    wait(lambda: vis('card-stocks') and '총 평가금액' in txt('stocks-body'))
    total = f"{round(stocks.state()['totals']['value']):,}원"
    assert txt('stocks-sub').endswith('기준 · 장 중') and txt('stocks-sub').startswith('토스 · 키움'), txt('stocks-sub')
    assert total in txt('stocks-body') and '오늘 +' in txt('stocks-body') and '총 수익' in txt('stocks-body'), txt('stocks-body')
    shown_movers = lambda: js("return [...document.querySelectorAll('#stocks-body .stk-mover')].filter(a => !a.hidden).map(a => [a.querySelector('.stk-name').textContent, a.querySelector('.stk-chip').textContent, a.getAttribute('href')])")
    movers = shown_movers()
    rates = sorted(((abs(i['day_rate']), i['name']) for i in stocks.state()['items'] if i['day_rate'] is not None), reverse=True)
    assert len(rates) == 5 and [m[0] for m in movers] == [n for _, n in rates[:3]], (movers, rates)
    assert all(m[2].startswith('/stocks/#') for m in movers)
    # 기본 크기는 3개 + '외 2종목 · 늘리면 더 보여요'
    assert vis('stk-more') and txt('stk-more') == '외 2종목 · 늘리면 더 보여요', txt('stk-more')
    # 편집에서 키운 크기(이 기기에 저장된 높이)면 들어가는 만큼 더 — 넉넉하면 5개 모두, '외' 줄 없음
    js("localStorage.setItem('dashboard_layout_v1', JSON.stringify([{id: 'card-stocks', w: 12, h: 900}]))")
    d.get(BASE + '/')
    wait(lambda: vis('card-stocks') and len(shown_movers()) == 5)
    assert not vis('stk-more')
    # 조금만 키우면 그만큼만 (3개보다 많고 5개보다 적게), 내용이 카드 밖으로 넘치지 않음
    base_h = js("const c = document.getElementById('card-stocks'); c.style.height = ''; fitStockMovers(); return Math.ceil(c.getBoundingClientRect().height)")
    js(f"localStorage.setItem('dashboard_layout_v1', JSON.stringify([{{id: 'card-stocks', w: 12, h: {base_h + 45}}}]))")
    d.get(BASE + '/')
    wait(lambda: vis('card-stocks') and len(shown_movers()) == 4)
    assert txt('stk-more') == '외 1종목 · 늘리면 더 보여요'
    assert js("const b = document.getElementById('stocks-body'); return b.scrollHeight <= b.clientHeight")
    js("localStorage.removeItem('dashboard_layout_v1')")
    d.get(BASE + '/')
    wait(lambda: vis('card-stocks') and len(shown_movers()) == 3)
    # 기본 배치에서 유지비·충전기 바로 다음
    order = js("return [...document.querySelectorAll('#dash-grid > .card')].sort((a, b) => +a.style.order - +b.style.order).map(c => c.id)")
    assert order[order.index('card-ev') + 1:order.index('card-stocks')] == ['card-charger'], order
    # 예전에 저장한 배치가 있어도 유지비 다음에 끼어듦
    js("localStorage.setItem('dashboard_layout_v1', JSON.stringify([{id: 'card-ev', w: 5, h: null}, {id: 'card-apt', w: 5, h: null}, {id: 'card-board', w: 7, h: null}]))")
    d.get(BASE + '/')
    wait(lambda: vis('card-stocks'))
    order = js("return [...document.querySelectorAll('#dash-grid > .card')].sort((a, b) => +a.style.order - +b.style.order).map(c => c.id)")
    assert order[:6] == ['card-ev', 'card-charger', 'card-stocks', 'card-memes', 'card-apt', 'card-board'], order
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    js("document.getElementById('card-stocks').scrollIntoView()"); time.sleep(.3)
    d.save_screenshot(os.path.join(SHOTS, '5_dashboard.png'))
    click('#stocks-body .stk-mover'); time.sleep(2)
    assert js("return location.pathname") == '/stocks/' and vis('detail-view')
    # 관리자가 아닌 회원 기기에서는 카드 없음 (주식은 관리자만)
    js("localStorage.removeItem('admin_token'); localStorage.removeItem('site_features')")
    d.delete_all_cookies()
    common.member_login(d, BASE, 'member1', ['board'])   # 대시보드는 로그인해야 들어옴 (web_server.py SITE_LOCKED_PAGES)
    d.get(BASE + '/'); time.sleep(2)
    assert not vis('card-stocks')
    print('E2E STOCKS OK')
finally:
    d.quit()
