// 주식: 토스증권 보유 주식(조회만)과 다른 증권사 주식(직접 입력)을 모아 봄 (서버 stocks.py, API /api/ledger/stocks)
// - '주식' 기능을 받은 회원마다 자기 것 (관리자는 늘). 토스증권 계좌는 원래 관리자에게만, 다른 회원은 직접 넣은 종목
// - 알림: 원래 관리자는 텔레그램, 다른 회원은 YeYe홈 앱 알림 (설정의 channel)
// - 아래 메뉴: 내 주식(#) · 관심(#watch) · 자산 추이(#trend) · 비중(#weight) · 설정(#settings). 맨 위 시장 지표 줄(내 주식·관심)
// - 종목을 누르면 상세(#toss-AAPL, #m-12): 현재가·차트(1일~전체, 점선은 평균 단가)·내 보유·거래 내역(토스)
// - 관심 종목 상세(#w-NVDA, 갖고 있지 않은 것)·시장 지표 상세(#i-KOSPI)도 같은 상세 화면
// - 직접 넣은 종목은 상세에서 고치기·지우기. 현재가·차트는 토스 API에서 받음
// - 색은 주식 관례: 오름·수익 빨강 +, 내림·손실 파랑 −
'use strict';

(function () {
    const $ = id => document.getElementById(id);
    const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const storageGet = (k, d) => { try { return localStorage.getItem(k) ?? d; } catch (e) { return d; } };
    const storageSet = (k, v) => { try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch (e) { /* 저장 불가 */ } };
    const MINUS = '−';
    const BROKERS = ['키움증권', '미래에셋증권', '삼성증권', '한국투자증권', 'NH투자증권', 'KB증권', '신한투자증권', '카카오페이증권', '하나증권', '대신증권', 'LS증권', '메리츠증권'];
    if (window.LedgerApp) document.documentElement.classList.add('in-app');

    const st = {
        me: null, data: null, detail: null,
        country: storageGet('stocks_country', 'all'),   // all · KR · US
        acct: storageGet('stocks_acct', ''),            // '' = 모든 계좌, 아니면 증권사 이름
        sort: storageGet('stocks_sort', 'value'),
        view: storageGet('stocks_view', 'list'),          // 목록 보기: list(한 줄씩) · grid(한 줄에 종목 둘) · grid3(셋)
        range: storageGet('stocks_range', '3m'),
        trend: null, trendAt: 0,                        // 자산 추이 (/history), 받은 시각
        tRange: storageGet('stocks_trange', '3m'),      // 자산 추이 기간: 1m · 3m · 6m · 1y · all
        tMode: 'value', tMonth: null, tSel: null,       // 그래프(평가금액·수익), 달력의 달('YYYY-MM'), 고른 날
        weight: storageGet('stocks_weight', 'item'),    // 비중 원그래프: item · country · broker
        editing: null,                                  // 고치는 중인 직접 입력 종목 (없으면 추가)
        picked: null,                                   // 추가 창에서 고른 종목 {symbol, name, market_label, currency, price}
        tab: 'my',                                      // 아래 메뉴: my · watch · trend · weight · settings (상세를 열어도 그대로)
        markets: null,                                  // 시장 지표 [{id, name, kind, price, change, rate, open, spark}]
        watch: null, watchSyms: [],                     // 관심 종목 (/watch), 심볼 목록 (별 표시용)
        wlSort: storageGet('stocks_wsort', 'mine'),     // 관심 종목 정렬: mine(정한 순서) · day_rate
        ixRange: storageGet('stocks_irange', '1d'),     // 지표 차트 기간
        settings: null,                                 // 알림 설정 (/settings)
        mask: storageGet('stocks_mask', '') === '1',    // 금액 가리기 (이 기기에만)
        revealUntil: 0,                                 // '보기'를 누르면 잠깐 보임
        usdView: storageGet('stocks_usd', '') === '1',  // 해외 주식 금액을 달러로
        mkPref: (() => { try { return JSON.parse(storageGet('stocks_mk', '') || '{}'); } catch (e) { return {}; } })(),   // {order, off}
    };

    // ---- 숫자. 금액(원화 평가·수익·합계)은 '금액 가리기'면 ●●● (현재가·평단 같은 한 주 가격은 그대로)
    const fmt = (n, d = 0) => Number(n || 0).toLocaleString('ko-KR', { minimumFractionDigits: d, maximumFractionDigits: d });
    const MASK = '●●●';
    const hidden = () => st.mask && Date.now() > st.revealUntil;
    const wonP = n => `${fmt(Math.round(Math.abs(n)))}원`;
    const won = n => hidden() ? `${MASK}원` : wonP(n);
    const cls = n => n > 0 ? 'up' : n < 0 ? 'down' : '';
    const sign = n => n > 0 ? '+' : n < 0 ? MINUS : '';
    const swon = n => `${sign(Math.round(n))}${won(n)}`;
    const snum = n => `${sign(Math.round(n))}${hidden() ? MASK : fmt(Math.round(Math.abs(n)))}`;
    const pct = r => `${sign(Math.round(r * 1000))}${Math.abs(r * 100).toFixed(1)}%`;
    const pct2 = r => `${sign(Math.round(r * 10000))}${Math.abs(r * 100).toFixed(2)}%`;
    const usd = n => `$${fmt(Math.abs(n), 2)}`;
    const usdM = n => hidden() ? `$${MASK}` : usd(n);
    const money = (n, cur) => cur === 'USD' ? usd(n) : wonP(n);
    const smoney = (n, cur) => `${sign(cur === 'USD' ? Math.round(n * 100) : Math.round(n))}${money(n, cur)}`;
    // 해외 주식 금액 (평가·수익·오늘): 설정이 달러면 달러로
    const inUsd = i => st.usdView && i.currency === 'USD';
    const amt = (i, krw, cur) => inUsd(i) ? usdM(cur) : won(krw);
    const samt = (i, krw, cur) => inUsd(i) ? `${sign(Math.round(cur * 100))}${usdM(cur)}` : swon(krw);
    const ix = n => fmt(n, 2);   // 지수·환율
    const qty = n => fmt(n, Number.isInteger(n) ? 0 : Math.min(4, String(n).split('.')[1]?.length || 0));
    const short = b => String(b || '').replace(/증권$/, '') || b;
    const parseNum = s => { const v = Number(String(s || '').replace(/[,\s원$]/g, '')); return Number.isFinite(v) ? v : NaN; };

    // ---- 서버
    async function req(url, body) {
        let res;
        try {
            res = await fetch(url, body ? { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
                : { credentials: 'same-origin', headers: { Accept: 'application/json' } });
        } catch (e) { return { status: 0, data: { message: '연결이 안 돼요. 인터넷을 확인해 주세요.' } }; }
        let data = {};
        try { data = await res.json(); } catch (e) { /* 본문 없음 */ }
        return { status: res.status, data };
    }
    const msgOf = d => String((d && d.message) || '처리하지 못했어요.').replace(/^❌\s*/, '');

    // ---- 로그인
    $('login-form').addEventListener('submit', async e => {
        e.preventDefault();
        const name = $('login-name').value.trim(), password = $('login-pw').value;
        if (!name || !password) { $('auth-msg').textContent = '아이디와 비밀번호를 넣어 주세요.'; return; }
        const { status, data } = await req('/api/ledger/session', { action: 'login', name, password });
        if (status !== 200) { $('auth-msg').textContent = msgOf(data); return; }
        $('login-pw').value = '';
        storageSet('ledger_user', data.user.name);
        start(data.user);
    });
    async function boot() {
        const { status, data } = await req('/api/ledger/me');
        if (status === 200) { start(data.user); return; }
        $('auth').hidden = false;
    }
    const canUse = user => !!user && (user.admin || (user.features || []).includes('stocks'));
    // 알림이 가는 곳: 원래 관리자는 텔레그램, 다른 회원은 휴대폰 앱
    const viaPush = () => !!(st.settings && st.settings.channel === 'push');
    const alertReady = s => !!s && (s.channel === 'push' ? s.push : s.telegram);
    function start(user) {
        st.me = user;
        $('auth').hidden = true;
        if (!canUse(user)) { $('denied').hidden = false; return; }
        $('tabbar').hidden = false;
        startTab();
        route();   // 관심·설정 탭은 보유 목록을 기다리지 않고 바로
        fetchWatch();
        load(false);
    }

    // auto: 저절로 새로 고침 (글자를 '불러오는 중'으로 바꾸지 않고, 상세를 보는 중이면 숫자만 바꾸고 차트는 그대로)
    async function load(refresh, auto) {
        clearTimeout(autoTimer);
        if (!auto) $('updated').textContent = '불러오는 중…';
        fetchMarkets(refresh);
        if (auto && st.tab === 'watch' && !$('watch-view').hidden) fetchWatch().then(() => { if (!$('watch-view').hidden) renderWatch(); });
        const { status, data } = await req('/api/ledger/stocks' + (refresh ? '?refresh=1' : ''));
        if (status === 401) { $('auth').hidden = false; VIEWS.forEach(v => { $(v).hidden = true; }); $('tabbar').hidden = $('mkt').hidden = true; return; }
        if (status === 403) { $('denied').hidden = false; return; }
        if (status !== 200) {
            if (!auto || !st.data) { $('updated').textContent = ''; $('errors').textContent = msgOf(data); route(); }
            scheduleAuto();
            return;
        }
        st.data = data;
        st.loadedAt = Date.now();
        const detailOpen = st.detail && !$('detail-view').hidden;
        const fresh = detailOpen && st.detail.kind === 'hold' && (data.items || []).find(i => i.key === st.detail.key);
        if (auto && fresh) {
            st.detail.item = fresh;
            if (!st.crossing) renderDetail();   // 차트를 짚는 중이면 맨 위 숫자를 그대로 (손을 떼면 새 값으로)
        } else if (auto && (detailOpen || !$('settings-view').hidden || !$('watch-view').hidden)) {
            // 관심 종목·지표 상세, 설정, 관심 탭은 다시 그리지 않음 (찾는 중·차트가 사라지지 않게)
            if (!$('settings-view').hidden) renderConn();
        } else {
            route();
        }
        scheduleAuto();
    }
    $('refresh').addEventListener('click', () => load(true));

    // ---- 저절로 새로 고침: 가진 종목의 정규장(국내·미국)이 열린 동안 30초마다. 장이 닫혀 있으면 5분마다 열렸는지만 확인.
    // 화면이 안 보이는 동안(다른 앱·탭)은 멈추고, 다시 보이면 바로 새로
    const AUTO_MS = 30000, CLOSED_MS = 300000;
    let autoTimer = null;
    const marketOpen = () => {
        const d = st.data, open = (d && d.market_open) || {};
        const watching = st.tab === 'watch' && st.watch && (st.watch.items || []).some(i => (st.watch.market_open || {})[i.country]);
        return !!(d && d.configured && ((d.items || []).some(i => open[i.country]) || watching));
    };
    function scheduleAuto() {
        clearTimeout(autoTimer);
        if (!st.data || !st.data.configured || document.visibilityState !== 'visible') return;
        autoTimer = setTimeout(() => load(false, true), marketOpen() ? AUTO_MS : CLOSED_MS);
    }
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState !== 'visible') { clearTimeout(autoTimer); return; }
        if (!st.data) return;
        if (Date.now() - (st.loadedAt || 0) >= AUTO_MS) load(false, true); else scheduleAuto();
    });
    window.stocksAuto = () => ({ open: marketOpen(), scheduled: autoTimer != null });   // 시험용

    // ---- 보기 전환. 탭: # 없음(내 주식) · #watch · #trend · #weight · #settings
    // 상세: #toss-…·#m-…(보유) · #w-심볼(관심, 갖고 있지 않은 것) · #i-KOSPI(시장 지표). 뒤로가기로 앞 화면에 돌아옴
    const TABS = ['my', 'watch', 'trend', 'weight', 'settings'];
    const VIEWS = ['list-view', 'watch-view', 'trend-view', 'weight-view', 'settings-view', 'detail-view'];
    function showView(id) {
        VIEWS.forEach(v => { $(v).hidden = v !== id; });
        $('tabbar').querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('on', b.dataset.tab === st.tab));
        $('mkt').hidden = !(id === 'list-view' || id === 'watch-view');
        if (!$('mkt').hidden) renderMarkets();
    }
    function route() {
        const key = decodeURIComponent(location.hash.slice(1));
        if (TABS.includes(key) || !key) {
            st.tab = key || 'my';
            if (st.tab !== 'settings') {        // 설정은 '마지막에 본 탭'이 아님. ←로 돌아갈 탭
                st.lastTab = st.tab;
                storageSet('stocks_tab', st.tab === 'my' ? '' : st.tab);
            }
        }
        if (key.startsWith('i-')) { showIndex(key.slice(2)); return; }
        if (key.startsWith('w-')) { showWatchDetail(key.slice(2)); return; }
        if (key === 'watch') { showWatch(); return; }
        if (key === 'settings') { showSettings(); return; }
        if (!st.data) return;
        if (key === 'weight') { showWeight(); return; }
        if (key === 'trend') { showTrend(); return; }
        if (key) { showDetail(key); return; }
        showView('list-view');
        renderList();
    }
    window.addEventListener('hashchange', () => { if (canUse(st.me)) route(); });
    // 목록에서 들어왔으면 뒤로가기, 주소로 바로 들어왔으면 지금 탭으로
    function goBack() {
        if (history.state && history.state.fromList) { history.back(); return; }
        history.replaceState(null, '', st.tab === 'my' ? location.pathname : '#' + st.tab);
        route();
    }
    $('back').addEventListener('click', goBack);
    function go(hash) {
        history.pushState({ fromList: 1 }, '', '#' + encodeURIComponent(hash));
        route();
    }
    // 아래 메뉴: 탭끼리는 기록을 쌓지 않음 (뒤로가기가 탭을 거슬러 가지 않게)
    function goTab(tab) {
        st.tab = tab;
        history.replaceState(null, '', tab === 'my' ? location.pathname : '#' + tab);
        route();
        window.scrollTo(0, 0);
    }
    $('tabbar').addEventListener('click', e => {
        const b = e.target.closest('[data-tab]');
        if (b) goTab(b.dataset.tab);
    });
    // 설정의 ←, 앱의 뒤로가기: 보던 탭으로 (설정으로 바로 들어왔으면 내 주식)
    $('set-back').addEventListener('click', () => goTab(st.lastTab || 'my'));
    window.ledgerBack = () => {
        if ($('settings-view').hidden || !$('sheet').hidden) return false;
        goTab(st.lastTab || 'my');
        return true;
    };
    // 처음 여는 탭 (설정, 이 기기에만): last(마지막에 본 탭) · my · watch · trend · weight
    function startTab() {
        if (location.hash) return;
        const pref = storageGet('stocks_start', 'last');
        const tab = pref === 'last' ? storageGet('stocks_tab', 'my') : pref;
        if (TABS.includes(tab) && tab !== 'my') history.replaceState(null, '', '#' + tab);
    }
    // 이 종목을 열기: 가진 종목이면 보유 상세(증권사가 여럿이면 평가금액이 큰 쪽), 아니면 관심 종목 상세
    function openSymbol(symbol) {
        const held = ((st.data && st.data.items) || []).filter(i => i.symbol === symbol).sort((a, b) => b.value_krw - a.value_krw)[0];
        go(held ? held.key : 'w-' + symbol);
    }

    // ---- 아래 알림 (되돌리기)
    let toastTimer = null;
    function toast(text, undo) {
        clearTimeout(toastTimer);
        $('toast-text').textContent = text;
        $('toast-undo').hidden = !undo;
        $('toast-undo').onclick = () => { $('toast').hidden = true; if (undo) undo(); };
        $('toast').hidden = false;
        toastTimer = setTimeout(() => { $('toast').hidden = true; }, 4000);
    }

    // ==========================================
    // 목록
    // ==========================================
    function filtered() {
        const items = (st.data && st.data.items) || [];
        return items.filter(i => (st.country === 'all' || i.country === st.country) && (!st.acct || i.broker === st.acct));
    }
    function totals(items) {
        const value = items.reduce((s, i) => s + i.value_krw, 0), purchase = items.reduce((s, i) => s + i.purchase_krw, 0);
        const day = items.reduce((s, i) => s + (i.day_krw || 0), 0);
        return { value, pl: value - purchase, pl_rate: purchase ? (value - purchase) / purchase : 0, day, day_rate: value - day ? day / (value - day) : 0 };
    }
    // 오늘 한 주당 등락: 등락률로 (전날 종가 = 현재가 / (1 + 등락률)). 상세는 전날 종가가 있으면 그것으로
    function dayUnit(i) {
        return i.price == null || i.day_rate == null ? null : i.price - i.price / (1 + i.day_rate);
    }
    function renderList() {
        const d = st.data;
        if (!d) return;
        $('setup').hidden = d.configured;
        $('reveal').hidden = !hidden();
        const t = new Date(d.updated_at.replace(' ', 'T'));
        $('updated').textContent = `${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')} 기준${marketOpen() ? ' · 30초마다' : ''}`;
        $('errors').textContent = [...new Set(d.errors || [])].join(' · ');
        const all = d.items || [];
        // 계좌 고르기: 모든 계좌 + 가진 증권사 (토스 먼저)
        const brokers = [...new Set(all.map(i => i.broker))].sort((a, b) => (b === '토스증권') - (a === '토스증권') || a.localeCompare(b, 'ko'));
        if (st.acct && !brokers.includes(st.acct)) st.acct = '';
        $('acct').innerHTML = `<option value="">모든 계좌</option>` + brokers.map(b => `<option value="${esc(b)}"${b === st.acct ? ' selected' : ''}>${esc(b)}</option>`).join('');
        $('acct').hidden = brokers.length < 2;
        $('sort').value = st.sort;
        const inAcct = all.filter(i => !st.acct || i.broker === st.acct);
        const n = c => inAcct.filter(i => c === 'all' || i.country === c).length;
        $('chips').innerHTML = [['all', '전체'], ['KR', '국내'], ['US', '해외']].map(([k, label]) =>
            `<button type="button" data-c="${k}" class="${k === st.country ? 'on' : ''}">${label} ${n(k)}</button>`).join('');
        const items = filtered();
        const sum = totals(items);
        const known = d.configured;
        $('sum-value').textContent = known ? won(sum.value) : '–';
        $('sum-pl').className = cls(Math.round(sum.pl));
        $('sum-pl').textContent = known && items.length ? `${swon(sum.pl)} (${pct(sum.pl_rate)})` : '–';
        $('sum-day').className = cls(Math.round(sum.day));
        $('sum-day').textContent = known && items.length ? `${swon(sum.day)} (${pct(sum.day_rate)})` : '–';
        const key = { value: i => -i.value_krw, pl_rate: i => -i.pl_rate, day_rate: i => -(i.day_rate ?? -1e9), name: i => i.name };
        const by = key[st.sort] || key.value;
        items.sort((a, b) => { const x = by(a), y = by(b); return typeof x === 'string' ? x.localeCompare(y, 'ko') : x - y; });
        const many = brokers.length > 1;
        const view = ['grid', 'grid3'].includes(st.view) ? st.view : 'list', grid = view !== 'list', three = view === 'grid3';
        $('rows').classList.toggle('grid', grid);
        $('rows').classList.toggle('three', three);
        $('view').querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.v === view));
        $('rows').innerHTML = items.length ? items.map(i => {
            // 숫자 앞에 흐린 작은 라벨 (평단·평가·수익). 현재가는 크고 굵게 (크기로 알 수 있어 라벨 없음),
            // 오늘 오른 단가(한 주당, 색 글자)와 등락률 칩 ('$231.40 +$1.38 [+0.6%]'), 셋째 줄: 평단 · 수량 · 증권사 ('평단 $198.00 · 5주 · 토스')
            // 오른쪽: 평가 · 오늘(오늘 손익) · 수익
            const k = label => `<span class="k">${label}</span> `;
            const chip = r => `<span class="chip-rate ${r > 0 ? 'up' : r < 0 ? 'down' : 'flat'}">${pct(r)}</span>`;
            const unit = dayUnit(i), dayKrw = i.price == null ? null : i.day_krw;
            const day = i.price == null || i.day == null ? null : i.day, pl = i.value - i.purchase;   // 거래 통화 (달러로 보기)
            const dayTxt = dayKrw == null ? '' : samt(i, dayKrw, day), plTxt = samt(i, i.pl_krw, pl);
            const unitTxt = unit == null ? '' : `<span class="d-unit ${cls(unit)}">${smoney(unit, i.currency)}</span>`;
            const now = i.price == null ? '현재가 없음' : `${money(i.price, i.currency)}${i.day_rate == null ? '' : ` ${unitTxt}${chip(i.day_rate)}`}`;
            const right = i.price == null
                ? ''   // '현재가 없음'은 왼쪽 둘째 줄에
                : `${dayKrw == null ? '' : `<small class="${cls(Math.round(dayKrw))}">${k('오늘')}${inUsd(i) ? dayTxt : snum(dayKrw)}</small>`}<small class="${cls(Math.round(i.pl_krw))}">${k('수익')}${inUsd(i) ? plTxt : snum(i.pl_krw)} (${pct(i.pl_rate)})</small>`;
            if (grid) return `<div class="row tile${i.source === 'manual' ? ' manual' : ''}" data-key="${esc(i.key)}" role="link" tabindex="0">
                <b class="nm">${esc(i.name)}${i.source === 'manual' && !three ? '<span class="tag">직접 입력</span>' : ''}</b>
                <div class="px${i.price == null ? ' none-px' : ''}">${i.price == null ? now : money(i.price, i.currency)}</div>
                ${i.price == null || i.day_rate == null ? '' : `<div class="dl">${unitTxt}${chip(i.day_rate)}</div>`}
                <div class="meta"><div>${k('평가')}<span>${amt(i, i.value_krw, i.value)}</span></div>
                    <div>${k('오늘')}${dayKrw == null ? '<span>–</span>' : `<span class="${cls(Math.round(dayKrw))}">${dayTxt}</span>`}</div>
                    <div>${k('수익')}${i.price == null ? '<span>–</span>' : `<span class="${cls(Math.round(i.pl_krw))}">${plTxt}</span>`}</div>
                    <div>${k('수익률')}${i.price == null ? '<span>–</span>' : `<span class="${cls(Math.round(i.pl_krw))}">${pct(i.pl_rate)}</span>`}</div></div></div>`;
            return `<div class="row${i.source === 'manual' ? ' manual' : ''}" data-key="${esc(i.key)}" role="link" tabindex="0">
                <div class="n"><b>${esc(i.name)}${i.source === 'manual' ? '<span class="tag">직접 입력</span>' : ''}</b>
                    <div class="px${i.price == null ? ' none-px' : ''}">${now}</div>
                    <small>${k('평단')}${money(i.avg_price, i.currency)} · ${qty(i.quantity)}주${many ? ` · ${esc(short(i.broker))}` : ''}</small></div>
                <div class="v">${k('평가')}${amt(i, i.value_krw, i.value)}${right}</div></div>`;
        }).join('') : `<p class="none">${all.length ? '이 조건의 종목이 없어요' : '아직 종목이 없어요'}</p>`;
        renderWeightBar(filtered());
        // 예수금 (토스만): 원화, 달러가 있으면 달러도
        const cash = d.cash, showCash = cash && (!st.acct || st.acct === '토스증권') && st.country === 'all';
        $('cash').hidden = !showCash;
        if (showCash) {
            const parts = [cash.KRW != null ? won(cash.KRW) : '', cash.USD ? usdM(cash.USD) : ''].filter(Boolean);
            $('cash').innerHTML = `<span class="lbl">예수금${many ? ' <small>· 토스</small>' : ''}</span><span>${parts.join(' · ') || '–'}</span>`;
        }
    }
    // ---- 비중 원그래프: 지금 거른 종목(국내/해외·계좌)으로. 종목은 같은 종목을 증권사가 달라도 합침, 4위까지 따로 나머지는 기타
    const lightDark = window.siteTint.both;
    const PIE_COLORS = ['#1D9E75', '#7F77DD', '#EF9F27', '#D4537E', '#378ADD'], PIE_REST = '#B4B2A9', PIE_TOP = 4;
    const man = n => hidden() ? `${MASK}만` : `${fmt(Math.round(n / 10000))}만`;
    const manyBrokers = () => new Set(((st.data && st.data.items) || []).map(i => i.broker)).size > 1;
    // 묶음: [{label, value, items, color, rest}] (큰 것부터, 4위까지 + 기타), total, groups(합치기 전 전체)
    function weightGroups(items, mode) {
        const groups = new Map();
        for (const i of items) {
            const id = mode === 'item' ? `${i.country}:${i.symbol}` : mode === 'country' ? i.country : i.broker;
            const label = mode === 'item' ? i.name : mode === 'country' ? (i.country === 'US' ? '해외' : '국내') : i.broker;
            const g = groups.get(id) || { label, value: 0, items: [] };
            g.value += i.value_krw;
            g.items.push(i);
            groups.set(id, g);
        }
        let list = [...groups.values()].filter(g => g.value > 0).sort((a, b) => b.value - a.value);
        const total = list.reduce((s, g) => s + g.value, 0);
        if (list.length > PIE_TOP + 1) {
            const rest = list.slice(PIE_TOP);
            list = [...list.slice(0, PIE_TOP), { label: `기타 ${rest.length}${mode === 'broker' ? '곳' : '종목'}`, value: rest.reduce((s, g) => s + g.value, 0), items: [], rest: true }];
        }
        list.forEach((g, n) => { g.color = g.rest ? PIE_REST : PIE_COLORS[n % PIE_COLORS.length]; });
        return { list, total, groups };
    }
    // 목록 합계 카드: 종목 비중 얇은 막대 + '비중 보기 · 1위 종목 n%' (누르면 비중 화면)
    function renderWeightBar(items) {
        const on = !!(st.data.configured && items.length);
        $('w-bar').hidden = !on;
        if (!on) return;
        const { list, total } = weightGroups(items, 'item');
        if (!total) { $('w-bar').hidden = true; return; }
        $('w-bar').innerHTML = list.map(g => `<i style="width:${(g.value / total * 100).toFixed(2)}%;background:${g.color}"></i>`).join('');
        $('w-bar').title = `비중 보기 · ${list[0].label} ${Math.round(list[0].value / total * 100)}%`;
    }
    $('w-bar').addEventListener('click', () => goTab('weight'));
    $('setup').addEventListener('click', () => goTab('settings'));
    // 금액 가리기 중 '보기': 15초 동안 보임
    $('reveal').addEventListener('click', () => {
        st.revealUntil = Date.now() + 15000;
        rerender();
        setTimeout(rerender, 15100);
    });
    function rerender() {
        if (!$('detail-view').hidden && st.detail) renderDetail();
        else route();
    }

    function showWeight() {
        showView('weight-view');
        renderWeight(filtered(), manyBrokers());
    }
    function renderWeight(items, many) {
        const mode = ['item', 'country', 'broker'].includes(st.weight) ? st.weight : 'item';
        [...$('w-modes').children].forEach(b => b.classList.toggle('on', b.dataset.w === mode));
        $('w-modes').querySelector('[data-w="broker"]').hidden = !many;
        // 목록에서 고른 국내/해외·계좌가 있으면 제목 옆에
        $('w-scope').textContent = [st.country === 'KR' ? '국내' : st.country === 'US' ? '해외' : '', st.acct].filter(Boolean).join(' · ');
        if (!items.length) {
            $('w-pie').innerHTML = '';
            $('w-legend').innerHTML = '<p class="none">종목이 없어요</p>';
            $('w-note').textContent = '';
            return;
        }
        const { list, total, groups } = weightGroups(items, mode);
        st.pie = list;
        // 도넛: 반지름 40, 둘레를 비율만큼 나눠 칠함
        const C = 2 * Math.PI * 40;
        let acc = 0;
        const arcs = total ? list.map((g, n) => {
            const len = g.value / total * C;
            const arc = `<circle cx="50" cy="50" r="40" stroke="${g.color}" stroke-dasharray="${len.toFixed(2)} ${C.toFixed(2)}" stroke-dashoffset="${(-acc).toFixed(2)}" data-i="${n}"/>`;
            acc += len;
            return arc;
        }).join('') : '';
        $('w-pie').innerHTML = `<svg viewBox="0 0 100 100" role="img" aria-label="비중 원그래프">
            <g transform="rotate(-90 50 50)" fill="none" stroke-width="16">${arcs}</g>
            <text x="50" y="46" text-anchor="middle" font-size="9" fill="${lightDark('#5F6673', '#9BA3B0')}">${items.length}종목</text>
            <text x="50" y="60" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--text)">${man(total)}</text></svg>`;
        $('w-legend').innerHTML = list.map((g, n) => `<button type="button" class="w-row" data-i="${n}"${g.rest || mode !== 'item' ? ' disabled' : ''}>
            <i style="background:${g.color}"></i><span>${esc(g.label)}</span><b>${(total ? g.value / total * 100 : 0).toFixed(1)}%</b></button>`).join('');
        const merged = mode === 'item' && [...groups.values()].some(g => new Set(g.items.map(i => i.broker)).size > 1);
        $('w-note').textContent = merged ? '같은 종목은 증권사가 달라도 합쳐서 · 누르면 그 종목' : mode === 'item' ? '누르면 그 종목' : '';
    }
    // 종목 비중의 조각·줄을 누르면 그 종목 상세 (증권사가 여럿이면 평가금액이 큰 쪽)
    function openPie(e) {
        const el = e.target.closest('[data-i]');
        if (!el || st.weight !== 'item' && st.weight) return;
        const g = (st.pie || [])[Number(el.dataset.i)];
        if (!g || g.rest || !g.items.length) return;
        const top = [...g.items].sort((a, b) => b.value_krw - a.value_krw)[0];
        go(top.key);
    }
    $('w-pie').addEventListener('click', openPie);
    $('w-legend').addEventListener('click', openPie);
    $('w-modes').addEventListener('click', e => {
        const b = e.target.closest('[data-w]');
        if (!b) return;
        st.weight = b.dataset.w;
        storageSet('stocks_weight', st.weight === 'item' ? '' : st.weight);
        renderWeight(filtered(), manyBrokers());
    });

    $('chips').addEventListener('click', e => {
        const b = e.target.closest('[data-c]');
        if (!b) return;
        st.country = b.dataset.c;
        storageSet('stocks_country', st.country === 'all' ? '' : st.country);
        renderList();
    });
    $('acct').addEventListener('change', () => { st.acct = $('acct').value; storageSet('stocks_acct', st.acct); renderList(); });
    $('view').addEventListener('click', e => {
        const b = e.target.closest('button[data-v]');
        if (!b || b.dataset.v === st.view) return;
        st.view = b.dataset.v;
        storageSet('stocks_view', st.view === 'list' ? '' : st.view);
        renderList();
    });
    $('sort').addEventListener('change', () => { st.sort = $('sort').value; storageSet('stocks_sort', st.sort); renderList(); });
    function openRow(e) {
        const row = e.target.closest('.row[data-key]');
        if (!row || (e.type === 'keydown' && e.key !== 'Enter')) return;
        history.pushState({ fromList: 1 }, '', '#' + encodeURIComponent(row.dataset.key));
        route();
    }
    $('rows').addEventListener('click', openRow);
    $('rows').addEventListener('keydown', openRow);

    // ==========================================
    // 자산 추이 (#trend)
    // ==========================================
    // 서버가 하루 한 줄 [{day, value, purchase, pl, dpl, est, up, down}] (오래된 것부터). est = 첫 기록 전 어림 (지금 수량 × 그날 종가)
    const T_RANGES = { '1m': [30, '1개월'], '3m': [91, '3개월'], '6m': [182, '6개월'], '1y': [365, '1년'], all: [Infinity, '전체 기간'] };
    const T_STALE = 300000;
    const dayDate = s => new Date(`${s}T00:00:00`);
    const dayLabel = s => { const d = dayDate(s); return `${d.getMonth() + 1}/${d.getDate()} (${WD[d.getDay()]})`; };
    const ymOf = s => s.slice(0, 7);
    const isoDay = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    const manNum = n => { if (hidden()) return '••'; const v = Math.abs(n) / 10000; return `${sign(Math.round(n))}${v >= 100 ? fmt(Math.round(v)) : v.toFixed(1)}`; };
    const rateOf = (n, base) => base ? n / base : 0;

    async function fetchTrend(force) {
        if (!force && st.trend && Date.now() - st.trendAt < T_STALE) return st.trend;
        if (st.trendLoading) return st.trendLoading;
        st.trendLoading = (async () => {
            const { status, data } = await req('/api/ledger/stocks/history');
            st.trendLoading = null;
            if (status !== 200) { st.trendError = msgOf(data); return null; }
            st.trend = data;
            st.trendAt = Date.now();
            st.trendError = '';
            return data;
        })();
        return st.trendLoading;
    }
    // 그 기간의 줄 (오늘에서 N일 안). 전체는 모두
    function trendRows(range) {
        const rows = (st.trend && st.trend.days) || [];
        const n = T_RANGES[range] ? T_RANGES[range][0] : 91;
        if (!rows.length || n === Infinity) return rows;
        const from = new Date(dayDate(rows[rows.length - 1].day).getTime() - n * 86400000);
        return rows.filter(r => dayDate(r.day) >= from);
    }

    async function showTrend() {
        showView('trend-view');
        if (!st.trend) {
            $('t-chart').innerHTML = '<div class="empty">불러오는 중…</div>';
            $('t-cal').innerHTML = $('t-day').innerHTML = $('t-months').innerHTML = '';
        }
        const data = await fetchTrend();
        if (location.hash !== '#trend') return;
        if (!data) { $('t-chart').innerHTML = `<div class="empty">${esc(st.trendError || '불러오지 못했어요')}</div>`; return; }
        const rows = data.days || [];
        const withPl = rows.filter(plDay);
        // 처음엔 손익이 있는 마지막 날의 달 (오늘 아직 움직임이 없으면 앞 달일 수 있음)
        if (!st.tMonth || !rows.some(r => ymOf(r.day) === st.tMonth)) st.tMonth = (withPl.length ? ymOf(withPl[withPl.length - 1].day) : rows.length ? ymOf(rows[rows.length - 1].day) : null);
        if (!st.tSel && withPl.length) st.tSel = withPl[withPl.length - 1].day;
        renderTrendTop();
        renderCal();
        renderMonths();
        const start = data.record_start;
        $('t-foot').textContent = (rows.some(r => r.est) && start ? `${dayLabel(start).replace(/ \(.\)$/, '')} 전은 지금 보유 수량 × 그날 종가로 어림 · ` : '')
            + '모든 계좌·국내외 합계';
    }

    // ---- 그래프: 평가금액(실선)·투자 원금(점선), 또는 총 수익. 어림 구간은 흐리게
    function renderTrendTop() {
        const range = T_RANGES[st.tRange] ? st.tRange : '3m';
        [...$('t-ranges').children].forEach(b => b.classList.toggle('on', b.dataset.r === range));
        [...$('t-modes').children].forEach(b => b.classList.toggle('on', b.dataset.m === st.tMode));
        const rows = trendRows(range), t = st.data.totals;
        const big = st.tMode === 'pl' ? t.pl : t.value;
        $('t-big').textContent = st.tMode === 'pl' ? swon(big) : won(big);
        $('t-big').className = 'big ' + (st.tMode === 'pl' ? cls(big) : '');
        $('t-range-lbl').textContent = `${T_RANGES[range][1]} 동안`;
        if (rows.length < 2) {
            $('t-change').textContent = '';
            $('t-legend').innerHTML = '';
            $('t-chart').innerHTML = '<div class="empty">기록이 쌓이면 그래프가 보여요</div>';
            st.tChart = null;
            return;
        }
        const ch = rows[rows.length - 1].pl - rows[0].pl;
        $('t-change').className = cls(ch);
        $('t-change').textContent = `${swon(ch)} (${pct(rateOf(ch, rows[0].value))})`;
        drawTrend(rows);
    }
    function drawTrend(rows) {
        const box = $('t-chart');
        const W = Math.max(200, box.clientWidth), H = box.clientHeight || 170, pad = 10;
        const css = v => `var(${v})`;
        const valueMode = st.tMode === 'value';
        const ys = valueMode ? rows.flatMap(r => [r.value, r.purchase]) : rows.map(r => r.pl).concat([0]);
        let lo = Math.min(...ys), hi = Math.max(...ys);
        const sp = (hi - lo) * 0.08 || Math.abs(hi) * 0.02 || 1;
        lo -= sp; hi += sp;
        const x = i => (i / (rows.length - 1)) * W, y = v => pad + (1 - (v - lo) / (hi - lo)) * (H - pad * 2);
        const path = f => rows.map((r, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(f(r)).toFixed(1)}`).join('');
        const ri = rows.findIndex(r => !r.est), bx = ri < 0 ? W : x(ri);
        const both = (d, stroke) => ['te', 'tr'].map(c => `<g clip-path="url(#${c})"><path d="${d}" fill="none" stroke="${stroke}" stroke-width="2"
            stroke-linejoin="round" opacity="${c === 'te' ? 0.38 : 1}"/></g>`).join('');
        let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="자산 추이 그래프"><defs>
            <clipPath id="te"><rect x="-5" y="-5" width="${bx + 5}" height="${H + 10}"/></clipPath>
            <clipPath id="tr"><rect x="${bx}" y="-5" width="${W - bx + 5}" height="${H + 10}"/></clipPath>
            <clipPath id="tu"><rect x="-5" y="-5" width="${W + 10}" height="${y(0) + 5}"/></clipPath>
            <clipPath id="td"><rect x="-5" y="${y(0)}" width="${W + 10}" height="${H + 10}"/></clipPath></defs>`;
        if (valueMode) {
            const area = path(r => r.value) + rows.slice().reverse().map((r, j) => `L${x(rows.length - 1 - j).toFixed(1)},${y(r.purchase).toFixed(1)}`).join('') + 'Z';
            svg += `<path d="${area}" fill="${css('--up-bg')}" opacity=".7"/>`;
            svg += `<path d="${path(r => r.purchase)}" fill="none" stroke="${css('--faint')}" stroke-width="1.4" stroke-dasharray="4 3"/>`;
            svg += both(path(r => r.value), css('--text'));
        } else {
            svg += `<line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="${css('--border')}" stroke-dasharray="3 3"/>`;
            svg += `<g clip-path="url(#tu)">${both(path(r => r.pl), css('--up'))}</g><g clip-path="url(#td)">${both(path(r => r.pl), css('--down'))}</g>`;
        }
        if (ri > 0) svg += `<line x1="${bx}" x2="${bx}" y1="0" y2="${H}" stroke="#B45309" stroke-width="1" stroke-dasharray="2 2"/>`;
        svg += `<g id="t-cross" display="none"><line id="t-cross-line" y1="0" y2="${H}" stroke="${css('--faint')}" stroke-width="1"/>
            <circle id="t-cross-dot" r="4" fill="var(--surface)" stroke="${css('--text')}" stroke-width="2"/></g></svg>`;
        box.innerHTML = svg + '<div class="t-tip" id="t-tip" hidden></div>';
        const est = ri !== 0 && rows.some(r => r.est) ? `<span class="est"><i class="faint"></i>${dayLabel(st.trend.record_start || rows[ri < 0 ? rows.length - 1 : ri].day).replace(/ \(.\)$/, '')} 전은 어림</span>` : '';
        $('t-legend').innerHTML = (valueMode ? '<span><i></i>평가금액</span><span><i class="dash"></i>투자 원금</span>'
            : `<span><i style="border-color:${css('--up')}"></i>총 수익</span><span><i class="dash"></i>0원</span>`) + est;
        st.tChart = { rows, x, y, W, valueMode };
    }
    // 그래프를 짚으면 그날 평가·원금·수익
    function trendCross(e) {
        const c = st.tChart, svg = $('t-chart').querySelector('svg');
        if (!c || !svg) return;
        const box = svg.getBoundingClientRect(), n = c.rows.length - 1;
        const i = Math.max(0, Math.min(n, Math.round((e.clientX - box.left) / box.width * n)));
        const r = c.rows[i], px = c.x(i), py = c.y(c.valueMode ? r.value : r.pl);
        $('t-cross').setAttribute('display', '');
        ['x1', 'x2'].forEach(a => $('t-cross-line').setAttribute(a, px));
        $('t-cross-dot').setAttribute('cx', px);
        $('t-cross-dot').setAttribute('cy', py);
        const tip = $('t-tip');
        tip.hidden = false;
        tip.innerHTML = `${dayLabel(r.day)}${r.est ? ' 어림' : ''} · ${c.valueMode ? `평가 ${won(r.value)}<br>원금 ${won(r.purchase)} · 수익 ${swon(r.pl)}`
            : `수익 ${swon(r.pl)} (${pct(rateOf(r.pl, r.purchase))})`}`;
        const half = tip.offsetWidth / 2, left = Math.max(half, Math.min(c.W - half, px));
        tip.style.left = `${left}px`;
    }
    function trendCrossEnd() {
        const g = $('t-cross');
        if (g) g.setAttribute('display', 'none');
        if ($('t-tip')) $('t-tip').hidden = true;
    }
    $('t-chart').addEventListener('pointerdown', trendCross);
    $('t-chart').addEventListener('pointermove', e => { if (e.pointerType === 'mouse' || e.buttons) trendCross(e); });
    $('t-chart').addEventListener('pointerup', e => { if (e.pointerType !== 'mouse') trendCrossEnd(); });
    $('t-chart').addEventListener('pointercancel', trendCrossEnd);
    $('t-chart').addEventListener('pointerleave', trendCrossEnd);
    $('t-ranges').addEventListener('click', e => {
        const b = e.target.closest('[data-r]');
        if (!b) return;
        st.tRange = b.dataset.r;
        storageSet('stocks_trange', st.tRange === '3m' ? '' : st.tRange);
        renderTrendTop();
    });
    $('t-modes').addEventListener('click', e => {
        const b = e.target.closest('[data-m]');
        if (!b) return;
        st.tMode = b.dataset.m;
        renderTrendTop();
    });
    window.addEventListener('resize', () => { if (st.tChart && !$('trend-view').hidden) renderTrendTop(); });

    // ---- 손익 달력: 칸마다 그날 손익(만 원), 크기에 따라 배경이 진함. 줄이 없거나 손익이 없는 날(주말·휴장일)은 회색
    function calBg(v, maxAbs) {
        const a = (0.08 + Math.min(1, Math.abs(v) / maxAbs) * 0.32).toFixed(2);
        return v > 0 ? `rgba(200,48,43,${a})` : v < 0 ? `rgba(29,95,209,${a})` : 'transparent';
    }
    const plDay = r => r && r.dpl != null && (r.dpl !== 0 || r.up.length || r.down.length);
    function renderCal() {
        const rows = (st.trend && st.trend.days) || [];
        const byDay = Object.fromEntries(rows.map(r => [r.day, r]));
        const [yy, mm] = st.tMonth ? st.tMonth.split('-').map(Number) : [new Date().getFullYear(), new Date().getMonth() + 1];
        const months = [...new Set(rows.map(r => ymOf(r.day)))];
        $('t-mon').textContent = `${yy}년 ${mm}월`;
        $('t-prev').disabled = !months.length || st.tMonth <= months[0];
        $('t-next').disabled = !months.length || st.tMonth >= months[months.length - 1];
        const first = new Date(yy, mm - 1, 1), n = new Date(yy, mm, 0).getDate();
        const keys = Array.from({ length: n }, (_, i) => isoDay(new Date(yy, mm - 1, i + 1)));
        const vals = keys.map(k => byDay[k]).filter(plDay).map(r => r.dpl);
        const maxAbs = Math.max(1, ...vals.map(Math.abs));
        const today = isoDay(new Date());
        let h = [...WD].map((w, i) => `<div class="wd ${i === 0 ? 'sun' : i === 6 ? 'sat' : ''}">${w}</div>`).join('');
        h += '<div></div>'.repeat(first.getDay());
        let est = false;
        keys.forEach((k, i) => {
            const r = byDay[k];
            if (!plDay(r)) { h += `<div class="cell off${k === today ? ' today' : ''}"><span class="d">${i + 1}</span></div>`; return; }
            est = est || r.est;
            h += `<button type="button" class="cell${r.est ? ' est' : ''}${k === st.tSel ? ' sel' : ''}${k === today ? ' today' : ''}" data-k="${k}" style="background:${calBg(r.dpl, maxAbs)}">
                <span class="d">${i + 1}</span><span class="v ${cls(r.dpl)}">${manNum(r.dpl)}</span></button>`;
        });
        $('t-cal').innerHTML = h;
        $('t-calnote').hidden = !est;
        const tot = vals.reduce((a, b) => a + b, 0), ups = vals.filter(v => v > 0).length, downs = vals.filter(v => v < 0).length;
        const thisMonth = st.tMonth === ymOf(today);
        $('t-calsum').innerHTML = vals.length ? `${thisMonth ? '이번 달' : `${mm}월`} <b class="${cls(tot)}">${swon(tot)}</b> · 오른 날 ${ups}일 / 내린 날 ${downs}일` : '이 달은 기록이 없어요';
        renderDay();
    }
    function renderDay() {
        const r = ((st.trend && st.trend.days) || []).find(x => x.day === st.tSel);
        if (!plDay(r) || ymOf(r.day) !== st.tMonth) { $('t-day').innerHTML = ''; return; }
        const kv = (k, v) => `<div class="kv"><span>${k}</span><span>${v}</span></div>`;
        $('t-day').innerHTML = `<div class="day-top"><b>${dayLabel(r.day)}${r.est ? '<span class="est-tag">어림</span>' : ''}</b>
                <span class="amt ${cls(r.dpl)}">${swon(r.dpl)} (${pct(rateOf(r.dpl, r.value - r.dpl))})</span></div>
            ${kv('평가금액', won(r.value))}${kv('투자 원금', won(r.purchase))}${kv('총 수익', `<span class="${cls(r.pl)}">${swon(r.pl)}</span>`)}
            <div class="movers">${r.up.map(([n, v]) => `<div class="mv"><span>▲ ${esc(n)}</span><span class="up">${pct(v)}</span></div>`).join('')}
                ${r.down.map(([n, v]) => `<div class="mv"><span>▼ ${esc(n)}</span><span class="down">${pct(v)}</span></div>`).join('')}</div>
            ${r.est ? '<p class="foot left">기록 전이라 지금 보유 수량 × 그날 종가로 셈 (미국 종목은 지금 환율)</p>' : ''}`;
    }
    $('t-cal').addEventListener('click', e => {
        const c = e.target.closest('.cell[data-k]');
        if (!c) return;
        st.tSel = c.dataset.k;
        renderCal();
    });
    function moveMonth(step) {
        const [y, m] = st.tMonth.split('-').map(Number);
        const d = new Date(y, m - 1 + step, 1);
        st.tMonth = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
        renderCal();
    }
    $('t-prev').addEventListener('click', () => moveMonth(-1));
    $('t-next').addEventListener('click', () => moveMonth(1));

    // ---- 월별 손익: 최근 12달, 막대 가운데가 0. 누르면 위 달력이 그 달로
    function renderMonths() {
        const rows = (st.trend && st.trend.days) || [];
        const acc = new Map(), est = new Map();
        rows.forEach(r => {
            if (r.dpl == null) return;
            const k = ymOf(r.day);
            acc.set(k, (acc.get(k) || 0) + r.dpl);
            est.set(k, (est.get(k) || false) || r.est);
        });
        const keys = [...acc.keys()].reverse().slice(0, 12);
        const maxAbs = Math.max(1, ...keys.map(k => Math.abs(acc.get(k))));
        const year = String(new Date().getFullYear());
        $('t-months').innerHTML = keys.map(k => {
            const v = acc.get(k), w = Math.abs(v) / maxAbs * 50, [yy, mm] = k.split('-');
            return `<button type="button" class="mrow" data-k="${k}"><span>${yy !== year ? `${yy.slice(2)}년 ` : ''}${Number(mm)}월${est.get(k) ? '<span class="m-est">≈</span>' : ''}</span>
                <span class="bar"><i style="left:${v >= 0 ? 50 : 50 - w}%;width:${w}%;background:var(--${v >= 0 ? 'up' : 'down'})"></i></span>
                <span class="amt ${cls(v)}">${swon(v)}</span></button>`;
        }).join('') || '<p class="hint">기록이 쌓이면 보여요</p>';
        const ytd = [...acc.entries()].filter(([k]) => k.startsWith(year)).reduce((a, [, v]) => a + v, 0);
        $('t-ysum').innerHTML = keys.length ? `올해 <b class="${cls(ytd)}">${swon(ytd)}</b>` : '';
    }
    $('t-months').addEventListener('click', e => {
        const b = e.target.closest('.mrow[data-k]');
        if (!b) return;
        st.tMonth = b.dataset.k;
        renderCal();
        $('t-cal-sec').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });

    // ==========================================
    // 상세
    // ==========================================
    function showDetail(key) {
        const item = (st.data.items || []).find(i => i.key === key);
        if (!item) { history.replaceState(null, '', st.tab === 'my' ? location.pathname : '#' + st.tab); route(); return; }
        showView('detail-view');
        window.scrollTo(0, 0);
        st.detail = { kind: 'hold', key, item, extra: null };
        renderDetail();
        loadChart();
        req('/api/ledger/stocks/detail?key=' + encodeURIComponent(key)).then(({ status, data }) => {
            if (!st.detail || st.detail.key !== key) return;
            if (status === 200) { st.detail.item = data.item; st.detail.extra = data; renderDetail(); }
        });
    }
    // 상세 맨 위 ★ (보유·관심 종목)
    function renderStar(symbol) {
        const on = st.watchSyms.includes(symbol);
        $('d-star').hidden = false;
        $('d-star').classList.toggle('on', on);
        $('d-star').textContent = on ? '★' : '☆';
        $('d-star').setAttribute('aria-label', on ? '관심 종목에서 빼기' : '관심 종목에 넣기');
    }
    $('d-star').addEventListener('click', () => {
        const d = st.detail;
        if (!d || d.kind === 'index') return;
        toggleWatch(d.item.symbol, d.item.name).then(() => renderStar(d.item.symbol));
    });
    function renderDetail() {
        if (st.detail.kind === 'watch') { renderWatchDetail(); return; }
        if (st.detail.kind === 'index') { renderIndexDetail(); return; }
        ['d-quote-sec', 'd-others-sec', 'd-nohold'].forEach(id => { $(id).hidden = true; });
        $('d-hold-sec').hidden = false;
        $('ranges').querySelectorAll('button').forEach(b => { b.hidden = false; });
        const { item: i, extra: x } = st.detail;
        renderStar(i.symbol);
        const rate = (x && x.rate) || st.data.rate;
        const cur = i.currency;
        $('d-name').textContent = i.name;
        $('d-sub').textContent = [i.symbol, x && x.market_label].filter(Boolean).join(' · ');
        $('d-price').textContent = i.price == null ? '현재가 없음' : money(i.price, cur);
        // 오늘 등락 (한 주당): 전날 종가가 있으면 그것으로, 없으면 등락률로
        let change = null;
        if (i.price != null && x && x.prev_close) change = i.price - x.prev_close;
        else change = dayUnit(i);
        const r = x && x.prev_close ? change / x.prev_close : i.day_rate;
        const krw = cur === 'USD' && rate && i.price != null ? `<span class="lbl">${wonP(i.price * rate)} · </span>` : '';
        $('d-change').innerHTML = change == null ? krw.replace(' · ', '') : `${krw}<span class="${cls(r)}">오늘 ${smoney(change, cur)} (${pct(r || 0)})</span>`;
        const kv = (k, v) => `<div class="kv"><span>${k}</span><span>${v}</span></div>`;
        const avgKrw = cur === 'USD' && rate ? ` <small>· ${wonP(i.avg_price * rate)}</small>` : '';
        const rows = [
            kv('평가금액', inUsd(i) ? `<b>${usdM(i.value)}</b> <small>· ${won(i.value_krw)}</small>` : `<b>${won(i.value_krw)}</b>`),
            kv('오늘 수익', i.price == null || i.day_krw == null ? '–'
                : `<span class="${cls(Math.round(i.day_krw))}">${swon(i.day_krw)} (${pct(i.value_krw - i.day_krw ? i.day_krw / (i.value_krw - i.day_krw) : 0)})</span>`),
            kv('총 수익', i.price == null ? '–' : `<span class="${cls(Math.round(i.pl_krw))}">${samt(i, i.pl_krw, i.value - i.purchase)} (${pct(i.pl_rate)})</span>`),
            kv('오늘 1주당', change == null ? '–'
                : `<span class="${cls(r)}">${smoney(change, cur)} (${pct(r || 0)})</span>${cur === 'USD' && rate ? ` <small>· ${wonP(change * rate)}</small>` : ''}`),
            kv('보유 수량', `${qty(i.quantity)}주`),
            kv('평균 단가', `${money(i.avg_price, cur)}${avgKrw}`),
            kv('투자 원금', won(i.purchase_krw)),
        ];
        if (x && x.count > 1) rows.push(kv('비중', `${Math.round(x.weight * 100)}% <small>· ${x.count}종목 중 ${x.rank}위</small>`));
        if (i.source === 'manual' && i.memo) rows.push(kv('메모', esc(i.memo)));
        $('d-hold').innerHTML = rows.join('');
        $('d-tag').hidden = i.source !== 'manual';
        $('d-tag').textContent = `직접 입력 · ${i.broker}`;
        $('d-actions').hidden = i.source !== 'manual';
        // 거래 내역 (토스만)
        $('d-tx-sec').hidden = i.source !== 'toss';
        if (i.source === 'toss') {
            const tx = x ? x.transactions : null;
            $('d-tx').innerHTML = !x ? '<p class="none">불러오는 중…</p>'
                : x.tx_error ? `<p class="none">${esc(x.tx_error)}</p>`
                : !tx.length ? '<p class="none">최근 거래 내역이 없어요</p>'
                : tx.map(t => {
                    const [y, m, d] = String(t.date || '').split('-').map(Number);
                    const total = t.amount != null ? money(t.amount, t.currency) : '';
                    return `<div class="tx"><div>${t.type === 'BUY' ? '구매' : '판매'} ${qty(t.quantity)}주${t.canceled ? ' (취소)' : ''}
                        <small>${y ? `${y}. ${m}. ${d}.` : ''}${t.settled ? '' : ' · 결제 전'}</small></div>
                        <div class="v">${total}${t.price != null ? `<small>주당 ${money(t.price, t.currency)}</small>` : ''}</div></div>`;
                }).join('');
        }
        const t = new Date(st.data.updated_at.replace(' ', 'T'));
        const hm = `${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`;
        $('d-foot').textContent = (cur === 'USD' && rate ? `환율 ${fmt(Math.round(rate * 10) / 10, 1).replace(/\.0$/, '')}원 · ` : '') + `${hm} 기준`;
        [...$('ranges').children].forEach(b => b.classList.toggle('on', b.dataset.r === st.range));
    }
    $('d-add').addEventListener('click', () => {
        const i = st.detail.item;
        openSheet(null, { symbol: i.symbol, name: i.name, market_label: i.market_label || '', currency: i.currency, price: i.price });
    });
    $('ranges').addEventListener('click', e => {
        const b = e.target.closest('[data-r]');
        if (!b || !st.detail) return;
        if (st.detail.kind === 'index') { st.ixRange = b.dataset.r; storageSet('stocks_irange', st.ixRange); } else { st.range = b.dataset.r; storageSet('stocks_range', st.range); }
        [...$('ranges').children].forEach(x => x.classList.toggle('on', x === b));
        loadChart();
    });

    const curRange = () => st.detail && st.detail.kind === 'index' ? st.ixRange : st.range;
    async function loadChart() {
        const d = st.detail, key = d.key, range = curRange();
        $('chart').innerHTML = '<div class="empty">차트를 불러오는 중…</div>';
        const url = d.kind === 'index' ? `/api/ledger/stocks/market?id=${encodeURIComponent(d.id)}&range=${range}`
            : `/api/ledger/stocks/candles?symbol=${encodeURIComponent(d.item.symbol)}&range=${range}`;
        const { status, data } = await req(url);
        if (!st.detail || st.detail.key !== key || curRange() !== range) return;
        if (status !== 200) { $('chart').innerHTML = `<div class="empty">${esc(msgOf(data))}</div>`; return; }
        if (d.kind === 'index') {
            // 미국 지수는 1일이 없음: 서버가 고른 기간으로
            [...$('ranges').children].forEach(b => { b.hidden = !(data.ranges || []).includes(b.dataset.r); b.classList.toggle('on', b.dataset.r === data.range); });
        }
        drawChart(data.points || [], data.range || range);
    }
    // 기준선 {v, label}: 보유는 내 평균 단가, 지표·관심 종목은 1일 차트에서 전날 종가
    function chartRef(range) {
        const d = st.detail;
        if (d.kind === 'hold') return d.item.avg_price > 0 ? { v: d.item.avg_price, label: `내 평단 ${money(d.item.avg_price, d.item.currency)}` } : null;
        const prev = d.kind === 'index' ? (d.item.price != null && d.item.change != null ? d.item.price - d.item.change : null) : d.extra && d.extra.prev;
        return range === '1d' && prev ? { v: prev, label: `전날 ${chartFmt(prev)}` } : null;
    }
    const chartFmt = v => st.detail.kind === 'index' ? ix(v) : money(v, st.detail.item.currency);
    function drawChart(points, range) {
        const box = $('chart');
        if (points.length < 2) { box.innerHTML = '<div class="empty">차트 자료가 없어요</div>'; return; }
        const W = Math.max(200, box.clientWidth), H = box.clientHeight || 170, top = 14, bottom = 20;
        const ref = chartRef(range), avg = ref ? ref.v : 0;
        const vals = points.map(p => p[1]);
        let lo = Math.min(...vals), hi = Math.max(...vals);
        // 평균 단가가 그림 범위에서 너무 멀지 않으면 함께 보이게
        const span = hi - lo || hi * 0.02 || 1;
        const showAvg = avg > 0 && avg > lo - span && avg < hi + span;
        if (showAvg) { lo = Math.min(lo, avg); hi = Math.max(hi, avg); }
        const pad = (hi - lo || span) * 0.06;
        lo -= pad; hi += pad;
        const x = i => (i / (points.length - 1)) * W;
        const y = v => top + (1 - (v - lo) / (hi - lo)) * (H - top - bottom);
        const up = vals[vals.length - 1] >= vals[0];
        const color = up ? 'var(--up)' : 'var(--down)';
        const line = points.map((p, i) => `${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join(' ');
        const label = s => {
            const d = new Date(s);
            if (range === '1d') return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
            return range === 'all' || range === '1y' ? `${d.getFullYear()}. ${d.getMonth() + 1}.` : `${d.getMonth() + 1}월 ${d.getDate()}일`;
        };
        const cur = st.detail.kind === 'index' ? '' : st.detail.item.currency;
        const ay = showAvg ? y(avg) : 0;
        box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="가격 그래프">
            ${showAvg ? `<line x1="0" y1="${ay}" x2="${W}" y2="${ay}" stroke="#9AA0AA" stroke-width="1" stroke-dasharray="4 4"/>
            <text x="${W - 2}" y="${ay - 5}" text-anchor="end" font-size="11" fill="${lightDark('#5F6673', '#9BA3B0')}">${esc(ref.label)}</text>` : ''}
            <polyline fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="${line}"/>
            <circle cx="${x(points.length - 1)}" cy="${y(vals[vals.length - 1])}" r="3" fill="${color}"/>
            <text x="1" y="${H - 4}" font-size="11" fill="var(--faint)">${label(points[0][0])}</text>
            <text x="${W - 1}" y="${H - 4}" text-anchor="end" font-size="11" fill="var(--faint)">${label(points[points.length - 1][0])}</text>
            <g id="cross" display="none" pointer-events="none">
                <rect id="cross-fade" y="0" height="${H - bottom + 2}" fill="var(--surface)" fill-opacity="0.6"/>
                <line id="cross-line" y1="${top - 4}" y2="${H - bottom + 2}" stroke="${lightDark('#5F6673', '#9BA3B0')}" stroke-width="1"/>
                <circle id="cross-dot" r="4.5" fill="${color}" stroke="var(--surface)" stroke-width="2"/>
                <rect id="cross-tip" y="0" height="20" rx="5" fill="var(--text)"/>
                <text id="cross-text" y="14" text-anchor="middle" font-size="11" fill="var(--on-brand)"></text>
            </g></svg>`;
        $('chart-note').hidden = !showAvg;
        $('chart-note').textContent = st.detail.kind === 'hold' ? '차트의 점선은 내 평균 단가' : '차트의 점선은 전날 종가';
        st.chart = { points, x, y, W, range, cur };
        st.crossing = false;
    }

    // ---- 차트를 짚으면(손가락·마우스) 그날 날짜·가격: 세로선·점·말풍선, 짚은 곳 뒤는 흐리게, 맨 위 큰 숫자도 그날 가격으로.
    // 손가락을 떼거나 마우스가 나가면 다시 현재가
    const WD = '일월화수목금토';
    function crossLabel(s, range, long) {
        const d = new Date(s), hm = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
        if (range === '1d') return hm;
        const thisYear = d.getFullYear() === new Date().getFullYear();
        if (!long) return `${thisYear ? '' : `${String(d.getFullYear()).slice(2)}/`}${d.getMonth() + 1}/${d.getDate()}`;
        return `${thisYear ? '' : `${d.getFullYear()}년 `}${d.getMonth() + 1}월 ${d.getDate()}일 (${WD[d.getDay()]})`;
    }
    function showCross(e) {
        const c = st.chart, svg = $('chart').querySelector('svg');
        if (!c || !svg || !st.detail) return;
        const box = svg.getBoundingClientRect();
        const n = c.points.length - 1;
        const idx = Math.max(0, Math.min(n, Math.round((e.clientX - box.left) / box.width * n)));
        const [ts, price] = c.points[idx];
        const px = c.x(idx), py = c.y(price);
        $('cross').setAttribute('display', '');
        $('cross-fade').setAttribute('x', px);
        $('cross-fade').setAttribute('width', Math.max(0, c.W - px));
        ['x1', 'x2'].forEach(a => $('cross-line').setAttribute(a, px));
        $('cross-dot').setAttribute('cx', px);
        $('cross-dot').setAttribute('cy', py);
        const text = $('cross-text');
        text.textContent = `${crossLabel(ts, c.range, false)} · ${chartFmt(price)}`;
        const w = text.getComputedTextLength() + 16;
        const cx = Math.max(w / 2, Math.min(c.W - w / 2, px));
        text.setAttribute('x', cx);
        $('cross-tip').setAttribute('x', cx - w / 2);
        $('cross-tip').setAttribute('width', w);
        // 맨 위: 그날 가격 · 날짜 · 평단 대비
        const avg = st.detail.kind === 'hold' ? st.detail.item.avg_price : 0;
        $('d-price').textContent = chartFmt(price);
        const vs = avg > 0 ? (price - avg) / avg : null;
        $('d-change').innerHTML = `<span class="lbl">${crossLabel(ts, c.range, true)}${c.range === '1d' ? '' : ' 종가'}${vs == null ? '' : ' · '}</span>`
            + (vs == null ? '' : `<span class="${cls(vs)}">평단 대비 ${pct(vs)}</span>`);
        st.crossing = true;
    }
    function hideCross() {
        if (!st.crossing) return;
        st.crossing = false;
        const g = $('cross');
        if (g) g.setAttribute('display', 'none');
        if (st.detail) renderDetail();
    }
    $('chart').addEventListener('pointerdown', showCross);
    $('chart').addEventListener('pointermove', e => { if (e.pointerType === 'mouse' || st.crossing) showCross(e); });
    $('chart').addEventListener('pointerup', e => { if (e.pointerType !== 'mouse') hideCross(); });
    $('chart').addEventListener('pointercancel', hideCross);
    $('chart').addEventListener('pointerleave', hideCross);
    let resizeTimer = null;
    window.addEventListener('resize', () => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(() => { if (st.detail && !$('detail-view').hidden) loadChart(); }, 300);
    });

    $('d-edit').addEventListener('click', () => openSheet(st.detail.item));
    $('d-del').addEventListener('click', async () => {
        const i = st.detail.item;
        if (!confirm(`${i.name} (${i.broker})을 지울까요?`)) return;
        const { status, data } = await req('/api/ledger/stocks', { action: 'delete', id: i.id });
        if (status !== 200) { alert(msgOf(data)); return; }
        history.replaceState(null, '', location.pathname);
        load(true);
    });

    // ==========================================
    // 시장 지표 줄 (내 주식·관심 탭 맨 위)
    // ==========================================
    async function fetchMarkets(refresh) {
        const { status, data } = await req('/api/ledger/stocks/markets' + (refresh ? '?refresh=1' : ''));
        if (status !== 200) return;
        st.markets = data.items || [];
        if (!$('mkt').hidden) renderMarkets();
    }
    // 설정의 순서·끈 것 (이 기기에만)
    function mkOrdered() {
        const order = Array.isArray(st.mkPref.order) ? st.mkPref.order : [];
        const rank = id => { const n = order.indexOf(id); return n < 0 ? 99 : n; };
        return [...(st.markets || [])].sort((a, b) => rank(a.id) - rank(b.id));
    }
    const mkOff = id => Array.isArray(st.mkPref.off) && st.mkPref.off.includes(id);
    function saveMkPref() { storageSet('stocks_mk', JSON.stringify(st.mkPref)); }
    // 작은 그래프: 값들을 칸에 맞춰 선 하나 (오르면 빨강, 내리면 파랑)
    function sparkSvg(vals, rate, w = 100, h = 20, cl = '') {
        if (!vals || vals.length < 2) return `<svg class="${cl}" viewBox="0 0 ${w} ${h}"></svg>`;
        const lo = Math.min(...vals), hi = Math.max(...vals), sp = hi - lo || 1;
        const pts = vals.map((v, i) => `${(i / (vals.length - 1) * w).toFixed(1)},${(h - 2 - (v - lo) / sp * (h - 4)).toFixed(1)}`).join(' ');
        const color = (rate ?? vals[vals.length - 1] - vals[0]) < 0 ? 'var(--down)' : 'var(--up)';
        return `<svg class="${cl}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><polyline fill="none" stroke="${color}" stroke-width="1.6" points="${pts}"/></svg>`;
    }
    const arrow = r => r > 0 ? '▲' : r < 0 ? '▼' : '';
    function renderMarkets() {
        const items = mkOrdered().filter(m => !mkOff(m.id));
        if (!st.markets) { $('mkt').innerHTML = ''; return; }
        $('mkt').innerHTML = items.map(m => `<button type="button" class="mk${m.kind === 'fx' ? ' fx' : ''}${m.price == null ? ' err' : ''}" data-id="${esc(m.id)}">
            <span class="t">${esc(m.name)}${m.kind === 'fx' ? '' : `<i class="dot${m.open ? '' : ' off'}" title="${m.open ? '장 열림' : '마감'}"></i>`}</span>
            <span class="p">${m.price == null ? '못 받았어요' : ix(m.price)}</span>
            <span class="c ${cls(m.rate)}">${m.rate == null ? '' : `${arrow(m.rate)} ${ix(Math.abs(m.change || 0))} ${pct2(m.rate)}`}</span>
            ${sparkSvg(m.spark, m.rate)}</button>`).join('');
    }
    $('mkt').addEventListener('click', e => {
        const b = e.target.closest('[data-id]');
        if (b) go('i-' + b.dataset.id);
    });

    // ---- 지표 상세 (#i-KOSPI): 차트(1일~전체, 1일엔 전날 종가 점선) + 다른 지표
    async function showIndex(id) {
        showView('detail-view');
        window.scrollTo(0, 0);
        if (!st.markets) await fetchMarkets();
        const item = (st.markets || []).find(m => m.id === id);
        if (!item) { history.replaceState(null, '', st.tab === 'my' ? location.pathname : '#' + st.tab); route(); return; }
        st.detail = { kind: 'index', key: 'i-' + id, id, item };
        renderDetail();
        loadChart();
    }
    function renderIndexDetail() {
        const m = st.detail.item;
        ['d-hold-sec', 'd-tx-sec', 'd-quote-sec', 'd-star'].forEach(id => { $(id).hidden = true; });
        $('d-name').textContent = m.name;
        const when = m.at ? new Date(m.at) : null;
        const hm = when ? `${String(when.getHours()).padStart(2, '0')}:${String(when.getMinutes()).padStart(2, '0')}` : '';
        $('d-sub').textContent = m.kind === 'fx' ? '환율 · 하나은행 고시' : `${m.kind === 'kr' ? '국내' : '미국'} 지수 · ${m.open ? `장 중${hm ? ' · ' + hm : ''}` : '마감'}`;
        $('d-price').textContent = m.price == null ? '–' : ix(m.price);
        $('d-change').innerHTML = m.rate == null ? '' : `<b class="${cls(m.rate)}">${arrow(m.rate)} ${ix(Math.abs(m.change || 0))} (${pct2(m.rate)})</b> <span class="lbl">전날보다</span>`;
        const others = mkOrdered().filter(o => o.id !== m.id);
        $('d-others-sec').hidden = !others.length;
        $('d-others').innerHTML = others.map(o => `<button type="button" class="orow" data-id="${esc(o.id)}"><span>${esc(o.name)}
            <small>${o.kind === 'fx' ? '하나은행 고시' : o.open ? '장 중' : o.kind === 'us' ? '어제 밤 마감' : '마감'}</small></span>
            <span class="v">${o.price == null ? '–' : ix(o.price)} ${o.rate == null ? '' : `<span class="chip-rate ${o.rate > 0 ? 'up' : o.rate < 0 ? 'down' : 'flat'}">${pct2(o.rate)}</span>`}</span></button>`).join('');
        $('d-foot').textContent = '네이버 증권 시세';
        [...$('ranges').children].forEach(b => b.classList.toggle('on', b.dataset.r === st.ixRange));
    }
    $('d-others').addEventListener('click', e => {
        const b = e.target.closest('[data-id]');
        if (!b) return;
        history.replaceState(history.state, '', '#i-' + encodeURIComponent(b.dataset.id));
        route();
    });

    // ==========================================
    // 관심 종목 (#watch)
    // ==========================================
    let watchSeq = 0;
    async function fetchWatch() {
        const seq = ++watchSeq;
        const { status, data } = await req('/api/ledger/stocks/watch');
        if (seq !== watchSeq) return st.watch;   // 뒤에 다시 물은 것이 있으면, 늦게 온 옛 목록으로 덮지 않음
        if (status !== 200) { st.watchError = msgOf(data); return null; }
        st.watch = data;
        st.watchError = '';
        st.watchSyms = (data.items || []).map(i => i.symbol);
        return data;
    }
    // '을/를': 한글 받침으로, 한글이 아니면 '을(를)'
    function josa(word) {
        const c = String(word).charCodeAt(String(word).length - 1);
        if (!(c >= 0xAC00 && c <= 0xD7A3)) return '을(를)';
        return (c - 0xAC00) % 28 ? '을' : '를';
    }
    // 넣기·빼기 (되돌리기 알림). 다 하면 목록을 새로 받음
    async function toggleWatch(symbol, name, quiet) {
        const on = st.watchSyms.includes(symbol);
        st.watchSyms = on ? st.watchSyms.filter(s => s !== symbol) : [...st.watchSyms, symbol];
        const { status, data } = await req('/api/ledger/stocks', { action: on ? 'watch-remove' : 'watch-add', symbol });
        if (status !== 200) {
            st.watchSyms = on ? [...st.watchSyms, symbol] : st.watchSyms.filter(s => s !== symbol);
            toast(msgOf(data));
            return false;
        }
        st.watchSyms = data.symbols || st.watchSyms;
        if (!quiet) toast(`${name}${josa(name)} 관심 종목${on ? '에서 뺐어요' : '에 넣었어요'}`, () => toggleWatch(symbol, name, true).then(refreshWatchView));
        await fetchWatch();
        return true;
    }
    function refreshWatchView() {
        if (!$('watch-view').hidden) { renderWatch(); if (!$('wf-sec').hidden) renderResults(); }
        else if (st.detail && !$('detail-view').hidden && st.detail.kind !== 'index') renderStar(st.detail.item.symbol);
    }
    async function showWatch() {
        showView('watch-view');
        if (!st.watch) $('wl-rows').innerHTML = '<p class="none">불러오는 중…</p>';
        renderWatch();
        await fetchWatch();
        if (!$('watch-view').hidden) renderWatch();
    }
    const heldOf = symbol => ((st.data && st.data.items) || []).some(i => i.symbol === symbol);
    function renderWatch() {
        if (!st.watch) { if (st.watchError) $('wl-rows').innerHTML = `<p class="none">${esc(st.watchError)}</p>`; return; }
        const items = [...(st.watch.items || [])];
        const mine = st.wlSort !== 'day_rate';
        $('wl-sort').value = mine ? 'mine' : 'day_rate';
        if (!mine) items.sort((a, b) => (b.day_rate ?? -1e9) - (a.day_rate ?? -1e9));
        $('wl-n').textContent = items.length || '';
        $('wl-msg').textContent = [...new Set(st.watch.errors || [])].join(' · ');
        $('wl-rows').innerHTML = items.length ? items.map(i => {
            const chip = i.day_rate == null ? '' : `<span class="chip-rate ${i.day_rate > 0 ? 'up' : i.day_rate < 0 ? 'down' : 'flat'}">${pct(i.day_rate)}</span>`;
            const open = ((st.watch.market_open || {})[i.country]);
            return `<div class="wrow" data-sort="${esc(i.symbol)}"><div class="row" data-sym="${esc(i.symbol)}" role="link" tabindex="0">
                <div class="n">${mine ? '<span class="grip" aria-label="끌어서 순서 바꾸기">⋮⋮</span>' : ''}<div><b>${esc(i.name)}${heldOf(i.symbol) ? '<span class="tag hold">보유</span>' : ''}</b>
                    <small>${esc(i.symbol)} · ${esc(i.market_label || (i.country === 'US' ? '미국' : '국내'))}${i.country === 'US' && !open ? ' · 어제 밤' : ''}</small></div></div>
                ${sparkSvg(i.spark, i.day_rate, 56, 22, 'spark')}
                <div class="v"><span class="pp">${i.price == null ? '–' : money(i.price, i.currency)}</span><small>${chip}</small></div></div>
                <button type="button" class="del" data-del="${esc(i.symbol)}">빼기</button></div>`;
        }).join('') : '<p class="none">아직 관심 종목이 없어요. 위에서 찾아 ☆를 눌러 넣어 보세요</p>';
        const a = st.settings && st.settings.alerts;
        $('wl-foot').textContent = items.length && (!a || (a.on && a.watch))
            ? `🔔 관심 종목도 오늘 ${(a ? a.watch_levels : [5, 10]).map(v => `±${v}%`).join('·')}를 넘으면 ${viaPush() ? '휴대폰 앱으로' : '텔레그램으로'} 알려요` : '';
    }
    $('wl-sort').addEventListener('change', () => {
        st.wlSort = $('wl-sort').value;
        storageSet('stocks_wsort', st.wlSort === 'mine' ? '' : st.wlSort);
        renderWatch();
    });
    // 줄을 누르면 상세, 왼쪽으로 밀면 '빼기'
    let swipe = null, swiped = false;
    $('wl-rows').addEventListener('click', async e => {
        const del = e.target.closest('[data-del]');
        if (del) {
            const it = (st.watch.items || []).find(i => i.symbol === del.dataset.del);
            await toggleWatch(del.dataset.del, it ? it.name : del.dataset.del);
            renderWatch();
            return;
        }
        if (swiped) { swiped = false; return; }
        const openRowEl = $('wl-rows').querySelector('.wrow.open');
        if (openRowEl) { openRowEl.classList.remove('open'); return; }
        const row = e.target.closest('.row[data-sym]');
        if (row && !e.target.closest('.grip')) openSymbol(row.dataset.sym);
    });
    $('wl-rows').addEventListener('keydown', e => {
        const row = e.target.closest('.row[data-sym]');
        if (row && e.key === 'Enter') openSymbol(row.dataset.sym);
    });
    $('wl-rows').addEventListener('pointerdown', e => {
        const row = e.target.closest('.row[data-sym]');
        if (!row || e.target.closest('.grip')) return;
        swipe = { row, x: e.clientX, y: e.clientY, dx: 0, on: false };
    });
    $('wl-rows').addEventListener('pointermove', e => {
        if (!swipe) return;
        const dx = e.clientX - swipe.x, dy = e.clientY - swipe.y;
        if (!swipe.on && Math.abs(dx) > 10 && Math.abs(dx) > Math.abs(dy)) swipe.on = true;
        if (!swipe.on) return;
        const base = swipe.row.parentElement.classList.contains('open') ? -76 : 0;
        swipe.dx = dx;
        swipe.row.style.transition = 'none';
        swipe.row.style.transform = `translateX(${Math.max(-110, Math.min(0, base + dx))}px)`;
    });
    function endSwipe() {
        if (!swipe) return;
        const { row, dx, on } = swipe;
        swipe = null;
        if (!on) return;
        swiped = true;
        setTimeout(() => { swiped = false; }, 50);
        row.style.transition = row.style.transform = '';
        const wrap = row.parentElement, wasOpen = wrap.classList.contains('open');
        $('wl-rows').querySelectorAll('.wrow.open').forEach(w => { if (w !== wrap) w.classList.remove('open'); });
        wrap.classList.toggle('open', wasOpen ? dx < 30 : dx < -50);
    }
    $('wl-rows').addEventListener('pointerup', endSwipe);
    $('wl-rows').addEventListener('pointercancel', endSwipe);
    // ⋮⋮를 끌어 순서 바꾸기 (관심 종목·설정의 시장 지표)
    function sortable(box, onDone) {
        box.addEventListener('pointerdown', e => {
            const grip = e.target.closest('.grip');
            if (!grip) return;
            const item = grip.closest('[data-sort]');
            if (!item) return;
            e.preventDefault();
            grip.setPointerCapture(e.pointerId);
            item.classList.add('dragging');
            const start = [...box.querySelectorAll('[data-sort]')].map(r => r.dataset.sort).join();
            const move = ev => {
                const others = [...box.querySelectorAll('[data-sort]')].filter(r => r !== item);
                const idx = others.filter(r => { const b = r.getBoundingClientRect(); return b.top + b.height / 2 < ev.clientY; }).length;
                if (idx >= others.length) others[others.length - 1].after(item); else others[idx].before(item);
            };
            const up = () => {
                grip.removeEventListener('pointermove', move);
                grip.removeEventListener('pointerup', up);
                grip.removeEventListener('pointercancel', up);
                item.classList.remove('dragging');
                const order = [...box.querySelectorAll('[data-sort]')].map(r => r.dataset.sort);
                if (order.join() !== start) onDone(order);
            };
            grip.addEventListener('pointermove', move);
            grip.addEventListener('pointerup', up);
            grip.addEventListener('pointercancel', up);
        });
    }
    // YeYe홈 앱(1.40부터 '주식' 탭): 추가 창이 열렸거나 '빼기'가 드러난 줄이 있으면 앱의 끌어내려 새로고침을 하지 않음 (nav.js appGesture)
    window.appBusy = () => !$('sheet').hidden || !!document.querySelector('#wl-rows .wrow.open');
    window.appTabHidden = () => $('wl-rows').querySelectorAll('.wrow.open').forEach(w => w.classList.remove('open'));
    sortable($('wl-rows'), async order => {
        const before = st.watch.items;
        st.watch.items = order.map(s => before.find(i => i.symbol === s)).filter(Boolean);
        const { status, data } = await req('/api/ledger/stocks', { action: 'watch-order', symbols: order });
        if (status !== 200) { st.watch.items = before; toast(msgOf(data)); }
        renderWatch();
    });

    // ---- 찾기 칸: 누르면 그 자리에서 결과, ☆로 넣고 빼기 (창은 그대로라 여러 개를 연달아)
    let wfTimer = null, wfSeq = 0;
    function searchMode(on) {
        $('wf-cancel').hidden = !on;
        $('wf-sec').hidden = !on;
        $('wl-sec').hidden = on;
        $('mkt').hidden = on;
        if (!on) { $('wf-q').value = ''; $('wf-results').innerHTML = ''; st.wfItems = null; $('wf-q').blur(); renderMarkets(); }
    }
    $('wf-q').addEventListener('focus', () => {
        searchMode(true);
        req('/api/ledger/stocks/search?q=');   // 종목 목록을 미리 받아 둠
        if (!$('wf-q').value.trim()) $('wf-results').innerHTML = '<p class="none">이름이나 종목 코드를 넣어 주세요 (삼성전자, AAPL)</p>';
    });
    $('wf-cancel').addEventListener('click', () => { searchMode(false); renderWatch(); });
    $('wf-q').addEventListener('input', () => {
        clearTimeout(wfTimer);
        const q = $('wf-q').value.trim();
        if (!q) { $('wf-results').innerHTML = ''; st.wfItems = null; return; }
        wfTimer = setTimeout(async () => {
            const seq = ++wfSeq;
            const slow = setTimeout(() => { if (seq === wfSeq) $('wf-results').innerHTML = '<p class="none">종목 목록을 받는 중… (처음 한 번은 몇 초 걸려요)</p>'; }, 600);
            const { status, data } = await req('/api/ledger/stocks/search?price=1&q=' + encodeURIComponent(q));
            clearTimeout(slow);
            if (seq !== wfSeq) return;
            if (status !== 200) { $('wf-results').innerHTML = `<p class="none">${esc(msgOf(data))}</p>`; return; }
            st.wfItems = data.items;
            st.wfQ = q;
            renderResults();
        }, 250);
    });
    // 찾은 글자를 노랗게
    function mark(name, q) {
        const at = name.toLowerCase().indexOf(String(q || '').toLowerCase());
        return at < 0 || !q ? esc(name) : `${esc(name.slice(0, at))}<span class="hlq">${esc(name.slice(at, at + q.length))}</span>${esc(name.slice(at + q.length))}`;
    }
    function renderResults() {
        const items = st.wfItems || [];
        $('wf-results').innerHTML = items.length ? items.map(s => {
            const on = st.watchSyms.includes(s.symbol);
            return `<div class="row wf-row" data-sym="${esc(s.symbol)}"><div class="n"><b>${mark(s.name, st.wfQ)}${heldOf(s.symbol) ? '<span class="tag hold">보유</span>' : ''}</b>
                <small>${esc(s.symbol)} · ${esc(s.market_label)}</small></div>
                <div class="v"><div class="pv"><span class="pp">${s.price == null ? '' : money(s.price, s.currency)}</span></div>
                <button type="button" class="star-btn${on ? ' on' : ''}" data-star="${esc(s.symbol)}" aria-label="${on ? '관심 종목에서 빼기' : '관심 종목에 넣기'}">${on ? '★' : '☆'}</button></div></div>`;
        }).join('') : '<p class="none">찾는 종목이 없어요</p>';
    }
    $('wf-results').addEventListener('click', async e => {
        const star = e.target.closest('[data-star]');
        if (star) {
            const s = (st.wfItems || []).find(i => i.symbol === star.dataset.star);
            const p = toggleWatch(star.dataset.star, s ? s.name : star.dataset.star);
            renderResults();   // 별은 바로 바꿈
            await p;
            refreshWatchView();   // 기다리는 사이 '취소'로 목록에 돌아갔으면 목록도 다시 그림
            return;
        }
        const row = e.target.closest('.row[data-sym]');
        if (row) openSymbol(row.dataset.sym);
    });

    // ---- 관심 종목 상세 (#w-심볼, 갖고 있지 않은 종목): 현재가·차트·시세 요약, '내 보유' 대신 추가 단추
    function showWatchDetail(symbol) {
        if (heldOf(symbol)) { const top = st.data.items.filter(i => i.symbol === symbol).sort((a, b) => b.value_krw - a.value_krw)[0]; history.replaceState(history.state, '', '#' + encodeURIComponent(top.key)); route(); return; }
        showView('detail-view');
        window.scrollTo(0, 0);
        const known = ((st.watch && st.watch.items) || []).find(i => i.symbol === symbol)
            || ((st.wfItems || []).find(i => i.symbol === symbol)) || { symbol, name: symbol };
        st.detail = { kind: 'watch', key: 'w-' + symbol, item: { currency: 'KRW', ...known, avg_price: 0 }, extra: null };
        renderDetail();
        loadChart();
        req('/api/ledger/stocks/watch/detail?symbol=' + encodeURIComponent(symbol)).then(({ status, data }) => {
            if (!st.detail || st.detail.key !== 'w-' + symbol) return;
            if (status !== 200) { $('d-quote').innerHTML = `<p class="none">${esc(msgOf(data))}</p>`; return; }
            st.detail.item = { ...st.detail.item, ...data, avg_price: 0 };
            st.detail.extra = data;
            renderDetail();
            if (curRange() === '1d') loadChart();   // 전날 종가 점선
        });
    }
    function renderWatchDetail() {
        const { item: i, extra: x } = st.detail;
        ['d-others-sec', 'd-tx-sec', 'd-actions', 'd-tag'].forEach(id => { $(id).hidden = true; });
        $('d-quote-sec').hidden = $('d-hold-sec').hidden = $('d-nohold').hidden = false;
        $('ranges').querySelectorAll('button').forEach(b => { b.hidden = false; b.classList.toggle('on', b.dataset.r === st.range); });
        $('d-hold').innerHTML = '';
        renderStar(i.symbol);
        $('d-name').textContent = i.name;
        $('d-sub').textContent = [i.symbol, i.market_label, st.watchSyms.includes(i.symbol) ? '관심 종목' : ''].filter(Boolean).join(' · ');
        $('d-price').textContent = i.price == null ? '현재가 없음' : money(i.price, i.currency);
        const rate = st.data && st.data.rate;
        const krw = i.currency === 'USD' && rate && i.price != null ? `<span class="lbl">≈ ${wonP(i.price * rate)} · </span>` : '';
        $('d-change').innerHTML = i.change == null ? krw.replace(' · ', '')
            : `${krw}<span class="${cls(i.change)}">${i.country === 'US' ? '' : '오늘 '}${smoney(i.change, i.currency)} (${pct(i.day_rate || 0)})</span>`;
        const kv = (k, v) => `<div class="kv"><span>${k}</span><span>${v}</span></div>`;
        const m = v => v == null ? '–' : money(v, i.currency);
        $('d-quote').innerHTML = !x ? '<p class="none">불러오는 중…</p>'
            : kv('시가', m(x.open)) + kv('전일 종가', m(x.prev)) + kv('고가', `<span class="up">${m(x.high)}</span>`) + kv('저가', `<span class="down">${m(x.low)}</span>`)
            + kv('52주 최고', m(x.high52)) + kv('52주 최저', m(x.low52));
        $('d-foot').textContent = i.currency === 'USD' && rate ? `환율 ${fmt(Math.round(rate * 10) / 10, 1).replace(/\.0$/, '')}원` : '';
    }

    // ==========================================
    // 설정 (#settings)
    // ==========================================
    const ALERT_ROWS = [
        ['morning', '☀️', '#FAEEDA', '아침 수익 현황', '어제 하루 · 총 수익 · 종목별'],
        ['close', '🏁', '#E6F1FB', '국내장 마감 결과', '장 끝나고 10분 뒤'],
        ['move', '🚀', '#FDECEC', '보유 종목 급등락', ''],
        ['watch', '⭐', '#FFF6D6', '관심 종목 급등락', '가진 종목은 보유 종목 알림 하나만'],
        ['total', '📊', '#EEEDFE', '내 주식 전체 급등락', ''],
        ['avg', '⚖️', '#E1F5EE', '평단 돌파', '본전 회복 · 평단 아래로'],
        ['error', '⚠️', '#F1EFE8', '연결 오류', '토스에서 시세를 못 받을 때'],
    ];
    const LEVELS = { move_levels: [3, 5, 10, 15], watch_levels: [3, 5, 10, 15], total_levels: [2, 3, 6, 10] };
    const sw = (k, on, extra = '') => `<button type="button" class="tgl sw${on ? ' on' : ''}" role="switch" aria-checked="${on}" data-k="${k}"${extra}></button>`;
    async function showSettings() {
        showView('settings-view');
        renderSettings();
        const { status, data } = await req('/api/ledger/stocks/settings');
        if (status !== 200) { $('s-msg').textContent = msgOf(data); return; }
        st.settings = data;
        if (!$('settings-view').hidden) renderSettings();
    }
    function renderSettings() {
        const s = st.settings, a = s && s.alerts, push = viaPush();
        $('s-cap').textContent = push ? '휴대폰으로 와요' : '텔레그램으로 와요';
        $('s-alerts').innerHTML = !a ? '<div class="set-grp"><p class="none">불러오는 중…</p></div>' : `
            <div class="set-grp"><div class="set-row"><span class="sico" style="background:var(--lt, #E1F5EE) var(--dk, hsl(159, 36%, 19%))">🔔</span>
                <span class="n"><b>주식 알림</b><small>${alertReady(s) ? '끄면 아래 알림이 모두 멈춰요' : push ? 'YeYe홈 앱에 로그인해 알림을 켠 휴대폰이 없어 알림이 오지 않아요' : '텔레그램이 아직 연결되지 않아 알림이 오지 않아요'}</small></span>${sw('on', a.on)}</div></div>
            <div class="set-grp">${ALERT_ROWS.map(([k, ico, bg, name, sub]) => {
                const dim = a.on ? '' : ' dim';
                let row = `<div class="set-row${dim}"><span class="sico" style="background:${window.siteTint.bg(bg, bg)}">${ico}</span><span class="n">${name}${sub ? `<small>${sub}</small>` : ''}</span>`
                    + `${sw(k, a[k])}</div>`;
                if (k === 'morning') row += `<div class="set-row sub${a.on && a.morning ? '' : ' dim'}"><span class="n">시각</span><div class="lv">${[7, 8, 9].map(h =>
                    `<button type="button" data-hour="${h}" class="${a.morning_hour === h ? 'on' : ''}">${h}시</button>`).join('')}</div></div>`;
                const lk = `${k}_levels`;
                if (LEVELS[lk]) row += `<div class="set-row sub${a.on && a[k] ? '' : ' dim'}"><span class="n">기준</span><div class="lv">${LEVELS[lk].map(v =>
                    `<button type="button" data-lv="${lk}" data-v="${v}" class="${a[lk].includes(v) ? 'on' : ''}">±${v}%</button>`).join('')}</div></div>`;
                return row;
            }).join('')}</div>
            <div class="set-grp"><div class="set-row${a.on ? '' : ' dim'}"><span class="sico" style="background:var(--lt, #E6F1FB) var(--dk, hsl(209, 45%, 19%))">🌙</span>
                <span class="n">밤에는 조용히<small>${push ? '이 시간 급등락·평단·오류 알림은 보내지 않아요 (미국장)' : '이 시간 급등락·평단·오류 알림은 소리 없이 보내요 (미국장)'}</small></span>${sw('quiet', a.quiet)}</div>
                <div class="set-row sub${a.on && a.quiet ? '' : ' dim'}"><span class="n">시간</span>
                    <select id="q-from" aria-label="시작">${hours(a.quiet_from)}</select> ~ <select id="q-to" aria-label="끝">${hours(a.quiet_to)}</select></div></div>`;
        // 시장 지표: 켜고 끄기 · 끌어서 순서
        $('s-mk').innerHTML = st.markets ? mkOrdered().map(m => `<div class="set-row" data-sort="${esc(m.id)}"><span class="grip" aria-label="끌어서 순서 바꾸기">⋮⋮</span>
            <span class="n">${esc(m.name)}</span>${sw('mk', !mkOff(m.id), ` data-id="${esc(m.id)}"`)}</div>`).join('') : '<p class="none">불러오는 중…</p>';
        // 화면 (이 기기에만)
        const startPref = storageGet('stocks_start', 'last');
        $('s-view').innerHTML = `
            <div class="set-row"><span class="sico" style="background:var(--lt, #F1EFE8) var(--dk, hsl(47, 17%, 19%))">🙈</span><span class="n">금액 가리기<small>평가금액·수익을 ●●●로, '보기'를 누르면 잠깐 보여요 (등락률은 보임)</small></span>${sw('mask', st.mask)}</div>
            <div class="set-row"><span class="sico" style="background:var(--lt, #E6F1FB) var(--dk, hsl(209, 45%, 19%))">💱</span><span class="n">해외 주식 금액<small>목록·상세의 평가·수익</small></span>
                <div class="lv"><button type="button" data-usd="0" class="${st.usdView ? '' : 'on'}">원화</button><button type="button" data-usd="1" class="${st.usdView ? 'on' : ''}">달러</button></div></div>
            <div class="set-row"><span class="sico" style="background:var(--lt, #FAEEDA) var(--dk, hsl(38, 45%, 19%))">📌</span><span class="n">처음 여는 탭</span>
                <select id="s-start" aria-label="처음 여는 탭">${[['last', '마지막에 본 탭'], ['my', '내 주식'], ['watch', '관심'], ['trend', '자산 추이'], ['weight', '비중']]
                    .map(([v, l]) => `<option value="${v}"${v === startPref ? ' selected' : ''}>${l}</option>`).join('')}</select></div>`;
        renderConn();
    }
    const hours = sel => Array.from({ length: 24 }, (_, h) => `<option value="${h}"${h === sel ? ' selected' : ''}>${String(h).padStart(2, '0')}:00</option>`).join('');
    function renderConn() {
        const d = st.data, s = st.settings;
        let toss = '<small>확인 중…</small>';
        if (d) {
            const t = new Date(d.updated_at.replace(' ', 'T'));
            const hm = `${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`;
            toss = !d.configured ? '<small class="bad">API 키가 아직 없어요</small>'
                : (d.errors || []).length ? `<small class="bad">${esc(d.errors[0])}</small>` : `<small class="ok">연결됨 · ${hm}에 받음</small>`;
        }
        const push = viaPush(), off = s && !alertReady(s);
        // 다른 회원은 토스 계좌 없이 시세만 토스에서 받음
        const tossName = d && d.toss === false ? '시세 (토스증권)' : '토스증권';
        $('s-conn').innerHTML = `<div class="set-row"><span class="sico" style="background:var(--lt, #E1F5EE) var(--dk, hsl(159, 36%, 19%))">🔗</span><span class="n">${tossName}${toss}</span></div>
            <button type="button" class="set-row" id="s-test"${off ? ' disabled' : ''}><span class="sico" style="background:var(--lt, #EEEDFE) var(--dk, hsl(244, 45%, 19%))">${push ? '📱' : '✈️'}</span>
                <span class="n">시험 알림 보내기<small>${off ? (push ? '알림 받을 휴대폰이 없어요 (YeYe홈 앱에 로그인하고 알림을 켜 주세요)' : '텔레그램이 아직 연결되지 않았어요')
                    : (push ? '이 계정으로 로그인한 휴대폰으로 한 통' : '텔레그램 대화방으로 한 통')}</small></span><span class="chev">›</span></button>`;
        $('setup-help').hidden = !(d && !d.configured);
    }
    // 알림 설정 저장: 바로 바꿔 보이고, 서버가 거절하면 되돌리고 까닭을 보임
    async function saveAlerts(change) {
        const before = { ...st.settings.alerts };
        st.settings.alerts = { ...before, ...change };
        $('s-msg').textContent = '';
        renderSettings();
        const { status, data } = await req('/api/ledger/stocks', { action: 'settings', alerts: change });
        if (status !== 200) { st.settings.alerts = before; $('s-msg').textContent = msgOf(data); renderSettings(); return; }
        st.settings.alerts = data.alerts;
        renderSettings();
    }
    $('settings-view').addEventListener('click', async e => {
        const t = e.target;
        const s = t.closest('.sw');
        if (s) {
            const k = s.dataset.k, on = !s.classList.contains('on');
            if (k === 'mk') {
                const off = new Set(st.mkPref.off || []);
                if (on) off.delete(s.dataset.id); else off.add(s.dataset.id);
                st.mkPref.off = [...off];
                saveMkPref();
                renderSettings();
            } else if (k === 'mask') {
                st.mask = on;
                st.revealUntil = 0;
                storageSet('stocks_mask', on ? '1' : '');
                renderSettings();
            } else if (st.settings) {
                saveAlerts({ [k]: on });
            }
            return;
        }
        const lv = t.closest('[data-lv]');
        if (lv && st.settings) {
            const k = lv.dataset.lv, v = Number(lv.dataset.v), cur = st.settings.alerts[k];
            if (cur.includes(v)) { if (cur.length > 1) saveAlerts({ [k]: cur.filter(x => x !== v) }); }
            else saveAlerts({ [k]: [...cur, v].slice(-2) });   // 두 개까지: 셋째를 고르면 먼저 고른 것을 뺌
            return;
        }
        const hour = t.closest('[data-hour]');
        if (hour && st.settings) { saveAlerts({ morning_hour: Number(hour.dataset.hour) }); return; }
        const u = t.closest('[data-usd]');
        if (u) {
            st.usdView = u.dataset.usd === '1';
            storageSet('stocks_usd', st.usdView ? '1' : '');
            renderSettings();
            return;
        }
        if (t.closest('#s-test')) {
            const b = t.closest('#s-test');
            b.disabled = true;
            const { status, data } = await req('/api/ledger/stocks', { action: 'test-alert' });
            b.disabled = false;
            toast(status === 200 ? '시험 알림을 보냈어요' : msgOf(data));
        }
    });
    $('settings-view').addEventListener('change', e => {
        if (e.target.id === 's-start') storageSet('stocks_start', e.target.value === 'last' ? '' : e.target.value);
        if ((e.target.id === 'q-from' || e.target.id === 'q-to') && st.settings) saveAlerts({ [e.target.id === 'q-from' ? 'quiet_from' : 'quiet_to']: Number(e.target.value) });
    });
    sortable($('s-mk'), order => {
        st.mkPref.order = order;
        saveMkPref();
        renderSettings();
    });

    // ==========================================
    // 직접 추가·고치기 창
    // ==========================================
    function openSheet(item, pick) {
        st.editing = item || null;
        st.picked = item ? { symbol: item.symbol, name: item.name, market_label: '', currency: item.currency, price: item.price } : pick || null;
        $('m-title').textContent = item ? '직접 넣은 주식 고치기' : '주식 직접 추가';
        $('m-save').textContent = item ? '저장' : '추가';
        const used = [...new Set(((st.data && st.data.items) || []).filter(i => i.source === 'manual').map(i => i.broker))];
        $('brokers').innerHTML = [...new Set([...used, ...BROKERS])].map(b => `<option value="${esc(b)}">`).join('');
        $('m-broker').value = item ? item.broker : (used[0] || '');
        $('m-qty').value = item ? String(item.quantity) : '';
        $('m-avg').value = item ? String(item.avg_price) : '';
        $('m-memo').value = item ? item.memo : '';
        $('m-q').value = '';
        $('m-results').innerHTML = '';
        $('m-msg').textContent = '';
        $('m-repick').hidden = !!item;
        showPicked();
        $('sheet').hidden = false;
        if (!item && !pick) {
            // 종목 목록을 미리 받아 둠 (처음 한 번은 몇 초)
            req('/api/ledger/stocks/search?q=');
            setTimeout(() => ($('m-broker').value ? $('m-q') : $('m-broker')).focus(), 50);
        } else if (pick) {
            setTimeout(() => ($('m-broker').value ? $('m-qty') : $('m-broker')).focus(), 50);
        }
    }
    function closeSheet() { $('sheet').hidden = true; st.editing = st.picked = null; }
    $('add-open').addEventListener('click', () => openSheet(null));
    $('m-close').addEventListener('click', closeSheet);
    $('m-cancel').addEventListener('click', closeSheet);
    $('sheet').addEventListener('click', e => { if (e.target === $('sheet')) closeSheet(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('sheet').hidden) closeSheet(); });

    function showPicked() {
        const p = st.picked;
        $('m-picked').hidden = !p;
        $('m-search-box').hidden = !!p;
        if (p) {
            $('m-picked-name').innerHTML = `${esc(p.name)} <small>${esc([p.symbol, p.market_label].filter(Boolean).join(' · '))}</small>`
                + (p.price != null ? ` <small>· ${money(p.price, p.currency)}</small>` : '');
        }
        $('m-cur').textContent = p && p.currency === 'USD' ? '$' : '원';
        preview();
    }
    $('m-repick').addEventListener('click', () => { st.picked = null; showPicked(); $('m-q').focus(); });

    let searchTimer = null, searchSeq = 0;
    $('m-q').addEventListener('input', () => {
        clearTimeout(searchTimer);
        const q = $('m-q').value.trim();
        if (!q) { $('m-results').innerHTML = ''; return; }
        searchTimer = setTimeout(async () => {
            const seq = ++searchSeq;
            const slow = setTimeout(() => { if (seq === searchSeq) $('m-results').innerHTML = '<p class="none">종목 목록을 받는 중… (처음 한 번은 몇 초 걸려요)</p>'; }, 600);
            const { status, data } = await req('/api/ledger/stocks/search?q=' + encodeURIComponent(q));
            clearTimeout(slow);
            if (seq !== searchSeq) return;
            if (status !== 200) { $('m-results').innerHTML = `<p class="none">${esc(msgOf(data))}</p>`; return; }
            st.results = data.items;
            $('m-results').innerHTML = data.items.length ? data.items.map((s, i) =>
                `<button type="button" data-i="${i}"><span>${esc(s.name)}</span><small>${esc(s.symbol)} · ${esc(s.market_label)}</small></button>`).join('')
                : '<p class="none">찾는 종목이 없어요</p>';
        }, 250);
    });
    $('m-results').addEventListener('click', async e => {
        const b = e.target.closest('[data-i]');
        if (!b) return;
        const s = st.results[Number(b.dataset.i)];
        st.picked = { ...s, price: null };
        $('m-msg').textContent = '';
        showPicked();
        $('m-qty').focus();
        const { status, data } = await req('/api/ledger/stocks/quote?symbol=' + encodeURIComponent(s.symbol));
        if (status === 200 && st.picked && st.picked.symbol === s.symbol) { st.picked.price = data.price; showPicked(); }
    });
    ['m-qty', 'm-avg'].forEach(id => $(id).addEventListener('input', preview));
    function preview() {
        const p = st.picked, q = parseNum($('m-qty').value), a = parseNum($('m-avg').value);
        const ok = p && p.price != null && q > 0;
        $('m-preview').hidden = !ok;
        if (!ok) return;
        const rate = p.currency === 'USD' ? (st.data && st.data.rate) || 0 : 1;
        const value = q * p.price * rate;
        let html = `지금 평가금액 <b>${won(value)}</b>`;
        if (a > 0) {
            const pl = value - q * a * rate;
            html += ` · <span class="${cls(Math.round(pl))}">${swon(pl)} (${pct(pl / (q * a * rate))})</span>`;
        }
        $('m-preview').innerHTML = html;
    }
    $('m-form').addEventListener('submit', async e => {
        e.preventDefault();
        const broker = $('m-broker').value.trim(), quantity = parseNum($('m-qty').value), avg = parseNum($('m-avg').value);
        const fail = m => { $('m-msg').textContent = m; };
        if (!broker) return fail('증권사를 넣어 주세요.');
        if (!st.picked) return fail('종목을 골라 주세요.');
        if (!(quantity > 0)) return fail('수량을 넣어 주세요.');
        if (!(avg > 0)) return fail('평균 단가를 넣어 주세요.');
        const body = { broker, quantity, avg_price: avg, memo: $('m-memo').value.trim() };
        const editing = st.editing;
        const { status, data } = await req('/api/ledger/stocks', editing ? { action: 'update', id: editing.id, ...body } : { action: 'add', symbol: st.picked.symbol, ...body });
        if (status !== 200) return fail(msgOf(data));
        closeSheet();
        await load(true);
        // 관심 종목 상세에서 추가했으면 이제 보유 종목 상세로
        if (st.detail && st.detail.kind === 'watch' && !$('detail-view').hidden) showWatchDetail(st.detail.item.symbol);
    });

    boot();
})();
