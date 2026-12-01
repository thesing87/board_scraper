// 주식: 토스증권 보유 주식(조회만)과 다른 증권사 주식(직접 입력)을 모아 봄 (서버 stocks.py, API /api/ledger/stocks)
// - 가계부 계정 중 관리자만. 관리자 기기는 대시보드 로그인 키로 자동 로그인
// - 목록(#) → 종목을 누르면 상세(#toss-AAPL, #m-12): 현재가·차트(1일~전체, 점선은 평균 단가)·내 보유·거래 내역(토스)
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
    };

    // ---- 숫자
    const fmt = (n, d = 0) => Number(n || 0).toLocaleString('ko-KR', { minimumFractionDigits: d, maximumFractionDigits: d });
    const won = n => `${fmt(Math.round(Math.abs(n)))}원`;
    const cls = n => n > 0 ? 'up' : n < 0 ? 'down' : '';
    const sign = n => n > 0 ? '+' : n < 0 ? MINUS : '';
    const swon = n => `${sign(Math.round(n))}${won(n)}`;
    const snum = n => `${sign(Math.round(n))}${fmt(Math.round(Math.abs(n)))}`;
    const pct = r => `${sign(Math.round(r * 1000))}${Math.abs(r * 100).toFixed(1)}%`;
    const usd = n => `$${fmt(Math.abs(n), 2)}`;
    const money = (n, cur) => cur === 'USD' ? usd(n) : won(n);
    const smoney = (n, cur) => `${sign(cur === 'USD' ? Math.round(n * 100) : Math.round(n))}${money(n, cur)}`;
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
        if (!name || !password) { $('auth-msg').textContent = '이름과 비밀번호를 넣어 주세요.'; return; }
        const { status, data } = await req('/api/ledger/session', { action: 'login', name, password });
        if (status !== 200) { $('auth-msg').textContent = msgOf(data); return; }
        $('login-pw').value = '';
        storageSet('ledger_user', data.user.name);
        start(data.user);
    });
    async function boot() {
        let { status, data } = await req('/api/ledger/me');
        if (status !== 200) {
            const token = storageGet('admin_token', '');
            if (token) ({ status, data } = await req('/api/ledger/session', { action: 'login', password: token }));
        }
        if (status === 200) { start(data.user); return; }
        $('auth').hidden = false;
    }
    function start(user) {
        st.me = user;
        $('auth').hidden = true;
        if (!user.admin) { $('denied').hidden = false; return; }
        load(false);
    }

    // auto: 저절로 새로 고침 (글자를 '불러오는 중'으로 바꾸지 않고, 상세를 보는 중이면 숫자만 바꾸고 차트는 그대로)
    async function load(refresh, auto) {
        clearTimeout(autoTimer);
        if (!auto) $('updated').textContent = '불러오는 중…';
        const { status, data } = await req('/api/ledger/stocks' + (refresh ? '?refresh=1' : ''));
        if (status === 401) { $('auth').hidden = false; $('list-view').hidden = $('detail-view').hidden = true; return; }
        if (status === 403) { $('denied').hidden = false; return; }
        if (status !== 200) {
            if (!auto || !st.data) { $('updated').textContent = ''; $('errors').textContent = msgOf(data); route(); }
            scheduleAuto();
            return;
        }
        st.data = data;
        st.loadedAt = Date.now();
        const detailOpen = st.detail && !$('detail-view').hidden;
        const fresh = detailOpen && (data.items || []).find(i => i.key === st.detail.key);
        if (auto && fresh) {
            st.detail.item = fresh;
            if (!st.crossing) renderDetail();   // 차트를 짚는 중이면 맨 위 숫자를 그대로 (손을 떼면 새 값으로)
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
        return !!(d && d.configured && (d.items || []).some(i => open[i.country]));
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

    // ---- 보기 전환 (# 없음: 목록, #weight: 비중, #toss-…·#m-…: 상세). 뒤로가기로 앞 화면에 돌아옴
    function route() {
        const key = decodeURIComponent(location.hash.slice(1));
        if (key === 'weight' && st.data) { showWeight(); return; }
        if (key === 'trend' && st.data) { showTrend(); return; }
        if (key && st.data) { showDetail(key); return; }
        $('detail-view').hidden = $('weight-view').hidden = $('trend-view').hidden = true;
        $('list-view').hidden = false;
        renderList();
        trendRow();
    }
    window.addEventListener('hashchange', () => { if (st.me && st.me.admin) route(); });
    // 목록에서 들어왔으면 뒤로가기, 주소로 바로 들어왔으면 목록으로
    function goBack() {
        if (history.state && history.state.fromList) { history.back(); return; }
        history.replaceState(null, '', location.pathname);
        route();
    }
    $('back').addEventListener('click', goBack);
    $('w-back').addEventListener('click', goBack);
    $('t-back').addEventListener('click', goBack);
    function go(hash) {
        history.pushState({ fromList: 1 }, '', '#' + encodeURIComponent(hash));
        route();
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
            const unitTxt = unit == null ? '' : `<span class="d-unit ${cls(unit)}">${smoney(unit, i.currency)}</span>`;
            const now = i.price == null ? '현재가 없음' : `${money(i.price, i.currency)}${i.day_rate == null ? '' : ` ${unitTxt}${chip(i.day_rate)}`}`;
            const right = i.price == null
                ? ''   // '현재가 없음'은 왼쪽 둘째 줄에
                : `${dayKrw == null ? '' : `<small class="${cls(Math.round(dayKrw))}">${k('오늘')}${snum(dayKrw)}</small>`}<small class="${cls(Math.round(i.pl_krw))}">${k('수익')}${snum(i.pl_krw)} (${pct(i.pl_rate)})</small>`;
            if (grid) return `<div class="row tile${i.source === 'manual' ? ' manual' : ''}" data-key="${esc(i.key)}" role="link" tabindex="0">
                <b class="nm">${esc(i.name)}${i.source === 'manual' && !three ? '<span class="tag">직접 입력</span>' : ''}</b>
                <div class="px${i.price == null ? ' none-px' : ''}">${i.price == null ? now : money(i.price, i.currency)}</div>
                ${i.price == null || i.day_rate == null ? '' : `<div class="dl">${unitTxt}${chip(i.day_rate)}</div>`}
                <div class="meta"><div>${k('평가')}<span>${won(i.value_krw)}</span></div>
                    <div>${k('오늘')}${dayKrw == null ? '<span>–</span>' : `<span class="${cls(Math.round(dayKrw))}">${swon(dayKrw)}</span>`}</div>
                    <div>${k('수익')}${i.price == null ? '<span>–</span>' : `<span class="${cls(Math.round(i.pl_krw))}">${swon(i.pl_krw)}</span>`}</div>
                    <div>${k('수익률')}${i.price == null ? '<span>–</span>' : `<span class="${cls(Math.round(i.pl_krw))}">${pct(i.pl_rate)}</span>`}</div></div></div>`;
            return `<div class="row${i.source === 'manual' ? ' manual' : ''}" data-key="${esc(i.key)}" role="link" tabindex="0">
                <div class="n"><b>${esc(i.name)}${i.source === 'manual' ? '<span class="tag">직접 입력</span>' : ''}</b>
                    <div class="px${i.price == null ? ' none-px' : ''}">${now}</div>
                    <small>${k('평단')}${money(i.avg_price, i.currency)} · ${qty(i.quantity)}주${many ? ` · ${esc(short(i.broker))}` : ''}</small></div>
                <div class="v">${k('평가')}${won(i.value_krw)}${right}</div></div>`;
        }).join('') : `<p class="none">${all.length ? '이 조건의 종목이 없어요' : '아직 종목이 없어요'}</p>`;
        renderWeightBar(filtered());
        // 예수금 (토스만): 원화, 달러가 있으면 달러도
        const cash = d.cash, showCash = cash && (!st.acct || st.acct === '토스증권') && st.country === 'all';
        $('cash').hidden = !showCash;
        if (showCash) {
            const parts = [cash.KRW != null ? won(cash.KRW) : '', cash.USD ? usd(cash.USD) : ''].filter(Boolean);
            $('cash').innerHTML = `<span class="lbl">예수금${many ? ' <small>· 토스</small>' : ''}</span><span>${parts.join(' · ') || '–'}</span>`;
        }
    }
    // ---- 비중 원그래프: 지금 거른 종목(국내/해외·계좌)으로. 종목은 같은 종목을 증권사가 달라도 합침, 4위까지 따로 나머지는 기타
    const PIE_COLORS = ['#1D9E75', '#7F77DD', '#EF9F27', '#D4537E', '#378ADD'], PIE_REST = '#B4B2A9', PIE_TOP = 4;
    const man = n => `${fmt(Math.round(n / 10000))}만`;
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
        $('w-bar').hidden = $('w-open').hidden = !on;
        if (!on) return;
        const { list, total } = weightGroups(items, 'item');
        if (!total) { $('w-bar').hidden = $('w-open').hidden = true; return; }
        $('w-bar').innerHTML = list.map(g => `<i style="width:${(g.value / total * 100).toFixed(2)}%;background:${g.color}"></i>`).join('');
        $('w-top').textContent = `· ${list[0].label} ${Math.round(list[0].value / total * 100)}%`;
    }
    $('w-open').addEventListener('click', () => go('weight'));

    function showWeight() {
        $('list-view').hidden = $('detail-view').hidden = $('trend-view').hidden = true;
        $('weight-view').hidden = false;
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
            <text x="50" y="46" text-anchor="middle" font-size="9" fill="#5F6673">${items.length}종목</text>
            <text x="50" y="60" text-anchor="middle" font-size="11.5" font-weight="700" fill="#111827">${man(total)}</text></svg>`;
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
    const manNum = n => { const v = Math.abs(n) / 10000; return `${sign(Math.round(n))}${v >= 100 ? fmt(Math.round(v)) : v.toFixed(1)}`; };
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
    // 목록 합계 카드: '자산 추이 보기 · 3개월 +72만원'
    async function trendRow() {
        const on = !!(st.data && st.data.configured && (st.data.items || []).length);
        $('t-open').hidden = !on;
        if (!on) return;
        const data = await fetchTrend();
        const rows = data ? trendRows('3m') : [];
        if (rows.length < 2) { $('t-top').textContent = ''; return; }
        const ch = rows[rows.length - 1].pl - rows[0].pl;
        $('t-top').innerHTML = `· 3개월 <span class="${cls(ch)}">${swon(ch)}</span>`;
    }
    $('t-open').addEventListener('click', () => go('trend'));

    async function showTrend() {
        $('list-view').hidden = $('detail-view').hidden = $('weight-view').hidden = true;
        $('trend-view').hidden = false;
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
        const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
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
            <circle id="t-cross-dot" r="4" fill="#fff" stroke="${css('--text')}" stroke-width="2"/></g></svg>`;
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
        if (!item) { history.replaceState(null, '', location.pathname); route(); return; }
        $('list-view').hidden = $('weight-view').hidden = $('trend-view').hidden = true;
        $('detail-view').hidden = false;
        window.scrollTo(0, 0);
        st.detail = { key, item, extra: null };
        renderDetail();
        loadChart();
        req('/api/ledger/stocks/detail?key=' + encodeURIComponent(key)).then(({ status, data }) => {
            if (!st.detail || st.detail.key !== key) return;
            if (status === 200) { st.detail.item = data.item; st.detail.extra = data; renderDetail(); }
        });
    }
    function renderDetail() {
        const { item: i, extra: x } = st.detail;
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
        const krw = cur === 'USD' && rate && i.price != null ? `<span class="lbl">${won(i.price * rate)} · </span>` : '';
        $('d-change').innerHTML = change == null ? krw.replace(' · ', '') : `${krw}<span class="${cls(r)}">오늘 ${smoney(change, cur)} (${pct(r || 0)})</span>`;
        const kv = (k, v) => `<div class="kv"><span>${k}</span><span>${v}</span></div>`;
        const avgKrw = cur === 'USD' && rate ? ` <small>· ${won(i.avg_price * rate)}</small>` : '';
        const rows = [
            kv('평가금액', `<b>${won(i.value_krw)}</b>`),
            kv('오늘 수익', i.price == null || i.day_krw == null ? '–'
                : `<span class="${cls(Math.round(i.day_krw))}">${swon(i.day_krw)} (${pct(i.value_krw - i.day_krw ? i.day_krw / (i.value_krw - i.day_krw) : 0)})</span>`),
            kv('총 수익', i.price == null ? '–' : `<span class="${cls(Math.round(i.pl_krw))}">${swon(i.pl_krw)} (${pct(i.pl_rate)})</span>`),
            kv('오늘 1주당', change == null ? '–'
                : `<span class="${cls(r)}">${smoney(change, cur)} (${pct(r || 0)})</span>${cur === 'USD' && rate ? ` <small>· ${won(change * rate)}</small>` : ''}`),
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
    $('ranges').addEventListener('click', e => {
        const b = e.target.closest('[data-r]');
        if (!b || !st.detail) return;
        st.range = b.dataset.r;
        storageSet('stocks_range', st.range);
        [...$('ranges').children].forEach(x => x.classList.toggle('on', x === b));
        loadChart();
    });

    async function loadChart() {
        const key = st.detail.key, symbol = st.detail.item.symbol, range = st.range;
        $('chart').innerHTML = '<div class="empty">차트를 불러오는 중…</div>';
        const { status, data } = await req(`/api/ledger/stocks/candles?symbol=${encodeURIComponent(symbol)}&range=${range}`);
        if (!st.detail || st.detail.key !== key || st.range !== range) return;
        if (status !== 200) { $('chart').innerHTML = `<div class="empty">${esc(msgOf(data))}</div>`; return; }
        drawChart(data.points || [], range);
    }
    function drawChart(points, range) {
        const box = $('chart');
        if (points.length < 2) { box.innerHTML = '<div class="empty">차트 자료가 없어요</div>'; return; }
        const W = Math.max(200, box.clientWidth), H = box.clientHeight || 170, top = 14, bottom = 20;
        const avg = st.detail.item.avg_price;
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
        const color = getComputedStyle(document.documentElement).getPropertyValue(up ? '--up' : '--down').trim();
        const line = points.map((p, i) => `${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join(' ');
        const label = s => {
            const d = new Date(s);
            if (range === '1d') return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
            return range === 'all' || range === '1y' ? `${d.getFullYear()}. ${d.getMonth() + 1}.` : `${d.getMonth() + 1}월 ${d.getDate()}일`;
        };
        const cur = st.detail.item.currency;
        const ay = showAvg ? y(avg) : 0;
        box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="가격 그래프">
            ${showAvg ? `<line x1="0" y1="${ay}" x2="${W}" y2="${ay}" stroke="#9AA0AA" stroke-width="1" stroke-dasharray="4 4"/>
            <text x="${W - 2}" y="${ay - 5}" text-anchor="end" font-size="11" fill="#5F6673">내 평단 ${money(avg, cur)}</text>` : ''}
            <polyline fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="${line}"/>
            <circle cx="${x(points.length - 1)}" cy="${y(vals[vals.length - 1])}" r="3" fill="${color}"/>
            <text x="1" y="${H - 4}" font-size="11" fill="#8B919C">${label(points[0][0])}</text>
            <text x="${W - 1}" y="${H - 4}" text-anchor="end" font-size="11" fill="#8B919C">${label(points[points.length - 1][0])}</text>
            <g id="cross" display="none" pointer-events="none">
                <rect id="cross-fade" y="0" height="${H - bottom + 2}" fill="#FFFFFF" fill-opacity="0.6"/>
                <line id="cross-line" y1="${top - 4}" y2="${H - bottom + 2}" stroke="#5F6673" stroke-width="1"/>
                <circle id="cross-dot" r="4.5" fill="${color}" stroke="#FFFFFF" stroke-width="2"/>
                <rect id="cross-tip" y="0" height="20" rx="5" fill="#111827"/>
                <text id="cross-text" y="14" text-anchor="middle" font-size="11" fill="#FFFFFF"></text>
            </g></svg>`;
        $('chart-note').hidden = !showAvg;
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
        text.textContent = `${crossLabel(ts, c.range, false)} · ${money(price, c.cur)}`;
        const w = text.getComputedTextLength() + 16;
        const cx = Math.max(w / 2, Math.min(c.W - w / 2, px));
        text.setAttribute('x', cx);
        $('cross-tip').setAttribute('x', cx - w / 2);
        $('cross-tip').setAttribute('width', w);
        // 맨 위: 그날 가격 · 날짜 · 평단 대비
        const avg = st.detail.item.avg_price;
        $('d-price').textContent = money(price, c.cur);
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
    // 직접 추가·고치기 창
    // ==========================================
    function openSheet(item) {
        st.editing = item || null;
        st.picked = item ? { symbol: item.symbol, name: item.name, market_label: '', currency: item.currency, price: item.price } : null;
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
        if (!item) {
            // 종목 목록을 미리 받아 둠 (처음 한 번은 몇 초)
            req('/api/ledger/stocks/search?q=');
            setTimeout(() => ($('m-broker').value ? $('m-q') : $('m-broker')).focus(), 50);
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
    });

    boot();
})();
