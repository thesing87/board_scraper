// YeYe홈 앱의 홈 탭 (/yeye/): 메모·근무표·가계부 요약 (서버 /api/ledger/home, 가계부 로그인)
// - 메모: 나에게 온 새 메모·곧 울릴 알림·고정 3개 (memo.home), 앱 위쪽 '메모' 탭의 빨간 수도 여기서 알림 (LedgerApp.setMemoBadge)
// - 근무표: 사람마다 오늘·내일, '처음 보일 사람'(근무표 설정 > 이 휴대폰, localStorage duty_home_person)의 오늘부터 7일
// - 가계부: 이번 달 총합(수입 − 지출)·지출·수입, 내 확인 대기함 건수, 최근 기록 3건 (달과 상관없이, 누르면 가계부에서 그 기록)
// - 오늘 일정: 앱 안에서 근무표 설정의 휴대폰 캘린더를 켰으면 근무 카드 아래에 (LedgerApp.calendarEvents, 서버로는 안 보냄)
// - 불러오지 못하면(연결 끊김 등) 이 기기에 둔 마지막 답(localStorage home_cache)을 흐리게 보이고 '다시 시도', 인터넷이 되면 저절로
// - 카드를 누르면 그 페이지로 (앱은 그 탭으로 바꿈). 앱이 홈 탭을 다시 보일 때 window.homeRefresh()로 새로
// - 설정(#settings, 아래 메뉴 '설정' = window.appOpenSettings): 알림(모든 탭의 스위치, settings.js) · 결제 자동 기록 · 이 휴대폰 앱(위쪽 탭·버전)은
//   앱 안에서만, 계정(로그아웃, 관리자는 앱 파일 올리기). 앱 밖에서는 앱 받기
'use strict';

(function () {
    const $ = id => document.getElementById(id);
    const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const storageGet = (k, d) => { try { return localStorage.getItem(k) ?? d; } catch (e) { return d; } };
    const WD = '일월화수목금토';
    const pad = n => String(n).padStart(2, '0');
    const parse = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
    const won = n => Math.round(n).toLocaleString('ko-KR');
    function mix(hex, toWhite, f) {
        const c = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
        const t = toWhite ? 255 : 0;
        return '#' + c.map(v => Math.round(v + (t - v) * f).toString(16).padStart(2, '0')).join('');
    }
    const tint = window.siteTint;
    const badgeStyle = h => `background:${tint.bg(h, mix(h, true, 0.8))};color:${tint.ink(h, mix(h, false, 0.5))}`;
    const inApp = !!window.LedgerApp;
    if (inApp) document.documentElement.classList.add('in-app');
    const st = { me: null, app: null, ordering: false };
    // 카드 순서 (이 기기, localStorage home_cards: 'duty,spend,recent'). '확인할 결제'는 있으면 늘 맨 위라 순서에 없음 (예전에 저장한 'inbox'는 무시)
    // 메모 카드는 맨 앞 (저장한 순서가 있어도 새 카드라 맨 위에 들어감)
    const CARDS = ['memo', 'duty', 'spend', 'cards', 'stocks', 'recent', 'sudoku', 'seogo', 'kkachi', 'bagknight'], ORDER_KEY = 'home_cards';
    function cardOrder() {
        const order = [...new Set(storageGet(ORDER_KEY, '').split(',').filter(k => CARDS.includes(k)))];
        // 저장한 순서에 없는 카드(나중에 생긴 카드)는 기본 순서에서 바로 앞 카드 뒤에
        CARDS.forEach((k, i) => {
            if (order.includes(k)) return;
            const prev = CARDS.slice(0, i).reverse().find(p => order.includes(p));
            order.splice(prev ? order.indexOf(prev) + 1 : 0, 0, k);
        });
        return order;
    }
    function applyOrder() {
        const box = $('cards');
        cardOrder().forEach(k => box.appendChild(box.querySelector(`[data-card="${k}"]`)));
    }
    function saveOrder() {
        const keys = [...$('cards').querySelectorAll('[data-card]')].map(c => c.dataset.card);
        try { localStorage.setItem(ORDER_KEY, keys.join(',')); } catch (e) { /* 저장 불가 */ }
    }
    // 분류 아이콘 (가계부와 같은 규칙: 고른 이모지, 없으면 이름으로 짐작)
    const GUESS = [[/식|밥|외식|배달/, '🍚'], [/카페|커피/, '☕'], [/교통|버스|지하철|택시/, '🚌'], [/생활|마트|장보/, '🧺'], [/쇼핑|옷/, '🛍️'],
        [/의료|병원|약|건강/, '💊'], [/주거|월세|관리비|집/, '🏠'], [/통신|휴대폰|폰/, '📱'], [/경조|선물/, '🎁'], [/문화|여가|취미|영화/, '🎬'],
        [/교육|학원|책/, '📚'], [/반려|강아지|고양이|펫/, '🐶'], [/여행/, '✈️'], [/차|주유|주차/, '🚗'], [/공과|전기|가스|수도/, '💡'], [/술/, '🍺'],
        [/미용|화장/, '💄'], [/육아|아이/, '👶'], [/급여|월급/, '💰'], [/부수입/, '💵'], [/용돈/, '🎉'], [/이자|환급/, '🏦'],
        [/치킨/, '🍗'], [/피자/, '🍕'], [/간식|디저트/, '🍰'], [/빵/, '🍞'], [/과일/, '🍎'], [/편의점/, '🏪'], [/운동|헬스/, '🏋️'], [/치과/, '🦷'],
        [/게임/, '🎮'], [/구독|OTT|넷플릭스/i, '📺'], [/보험/, '🛡️'], [/저축|적금/, '🐷'], [/투자|주식/, '📈'], [/세금/, '🧾'], [/대출/, '💸'],
        [/기부|헌금/, '🙏'], [/데이트/, '💝'], [/꽃/, '💐'], [/생일/, '🎂']];
    const iconOf = (icon, name) => icon || (GUESS.find(([re]) => re.test(name || '')) || [0, [...(name || '?')][0]])[1];
    const kb = n => n >= 1048576 ? `${(n / 1048576).toFixed(1)}MB` : `${Math.max(1, Math.round(n / 1024))}KB`;

    // 연결이 안 되면 status 0 (예외를 내지 않음)
    async function req(url, body) {
        let res;
        try {
            res = await fetch(url, body ? { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
                : { credentials: 'same-origin', headers: { Accept: 'application/json' } });
        } catch (e) { return { status: 0, data: {} }; }
        let data = {};
        try { data = await res.json(); } catch (e) { /* 본문 없음 */ }
        return { status: res.status, data };
    }
    // 마지막으로 받은 홈 답 (이 기기에만, 로그아웃하면 지움)
    const CACHE_KEY = 'home_cache';
    function saveCache(data) { try { localStorage.setItem(CACHE_KEY, JSON.stringify({ at: Date.now(), data })); } catch (e) { /* 저장 불가 */ } }
    function readCache() { try { return JSON.parse(localStorage.getItem(CACHE_KEY) || 'null'); } catch (e) { return null; } }

    // ---- 로그인 (가계부 계정)
    $('login-form').addEventListener('submit', async e => {
        e.preventDefault();
        const name = $('login-name').value.trim(), password = $('login-pw').value;
        if (!name || !password) { $('auth-msg').textContent = '아이디와 비밀번호를 넣어 주세요.'; return; }
        const { status, data } = await req('/api/ledger/session', { action: 'login', name, password });
        if (status !== 200) { $('auth-msg').textContent = String(data.message || '로그인하지 못했어요.').replace(/^❌\s*/, ''); return; }
        $('login-pw').value = '';
        try { localStorage.setItem('ledger_user', data.user.name); localStorage.removeItem('account_short'); } catch (err) { /* 저장 불가 */ }
        try { if (window.LedgerApp && window.LedgerApp.loggedIn) window.LedgerApp.loggedIn(); } catch (err) { /* 예전 앱 */ }
        load();
    });

    async function load() {
        const person = storageGet('duty_home_person', '');
        const { status, data } = await req('/api/ledger/home' + (person ? `?person=${encodeURIComponent(person)}` : ''));
        if (status === 401) {
            st.me = null;
            try { if (window.LedgerApp && window.LedgerApp.setStocksTab) window.LedgerApp.setStocksTab(false); } catch (e) { /* 예전 앱 */ }
            $('app').hidden = $('set-view').hidden = $('hnav').hidden = true;
            $('auth').hidden = false;
            return;
        }
        if (status === 403) { if (window.siteNav) window.siteNav.denied(); return; }
        if (status !== 200) { showStale(status); return; }
        saveCache(data);
        showHome(data, null);
    }
    // 받은 답(또는 마지막으로 받은 답)으로 그림. staleAt: 마지막 답을 보이는 중이면 그때 (ms)
    function showHome(data, staleAt) {
        $('msg').textContent = '';
        $('stale').hidden = !staleAt;
        $('app').classList.toggle('is-stale', !!staleAt);
        if (staleAt) {
            const t = new Date(staleAt), today = t.toDateString() === new Date().toDateString();
            $('stale-msg').textContent = `연결이 안 돼요 · ${today ? '' : `${t.getMonth() + 1}/${t.getDate()} `}${pad(t.getHours())}:${pad(t.getMinutes())}에 받은 내용이에요`;
        }
        $('auth').hidden = true;
        st.me = data.user;
        st.app = data.app;
        st.alerts = data.alerts;
        // 앱의 '주식'·'노래' 탭 (앱 1.40·1.42부터, LedgerApp.setStocksTab): 앱은 두 탭을 한 스위치로 켜고 꺼서
        // 둘 중 하나라도 받았으면 켬 (받지 않은 쪽 탭은 그 화면이 '기능이 꺼져 있어요'를 보임)
        try { if (window.LedgerApp && window.LedgerApp.setStocksTab) window.LedgerApp.setStocksTab(has('stocks') || has('karaoke')); } catch (e) { /* 예전 앱 */ }
        $('hnav').hidden = false;
        const now = new Date();
        $('greet-date').textContent = `${now.getMonth() + 1}월 ${now.getDate()}일 ${WD[now.getDay()]}요일`;
        $('greet-name').textContent = `안녕하세요, ${st.me.name}님`;
        applyOrder();
        // 관리자가 켜 주지 않은 기능은 서버가 null로 줌 → 그 카드를 숨김
        st.noDuty = !data.duty;
        st.noLedger = !data.ledger;
        if (data.duty) renderDuty(data.duty);
        if (data.ledger) renderLedger(data.ledger);
        else st.inboxN = 0;
        renderMemo(data.memo);
        renderPerf(data.cards);
        renderGame();
        loadStocks(!!staleAt);
        if (!staleAt) loadKept();
        renderOrdering();
        renderSettings();
        showSettings(inSettings());
    }
    // 불러오지 못함: 마지막 답이 있으면 그것을 흐리게, 없으면 안내만. 둘 다 '다시 시도'
    function showStale(status) {
        const cache = readCache();
        if (cache && cache.data && cache.data.user) { showHome(cache.data, cache.at); return; }
        $('auth').hidden = true;
        $('app').hidden = false;
        $('stale').hidden = false;
        $('app').classList.add('is-stale');
        $('stale-msg').textContent = status ? '불러오지 못했어요 · 잠시 뒤 다시 해 주세요' : '연결이 안 돼요 · 인터넷을 확인해 주세요';
    }
    $('stale-retry').addEventListener('click', () => { $('stale-msg').textContent = '다시 불러오는 중…'; load(); });
    window.addEventListener('online', () => { if (!$('stale').hidden) load(); });
    window.homeRefresh = load;

    function renderDuty(d) {
        const types = {};
        d.types.forEach(t => { types[t.id] = t; });
        const badge = id => types[id] ? `<span class="badge" style="${badgeStyle(types[id].color)}">${esc(types[id].code)}</span>` : '<span class="badge blank">–</span>';
        $('duty-title').textContent = '오늘 근무';
        if (!d.people.length) { $('duty-body').innerHTML = '<p class="none">아직 근무표가 없어요</p>' + todayEvents(); return; }
        // 처음 보일 사람은 크게 (가계부의 이번 달 지출처럼), 다른 사람은 한 줄씩
        const who = d.people.find(p => p.id === d.person_id) || d.people[0];
        const big = p => {
            const t = types[p.today], n = types[p.tomorrow];
            return `<div class="big-duty"><div class="bd-top"><span class="lbl">${esc(p.name)}, 오늘</span><span class="nx">내일 ${n ? esc(n.name) : '–'}</span></div><span class="v">${t ? esc(t.name) : '근무 없음'}</span>
                ${t && t.start_time ? `<span class="tm">${t.start_time}–${t.end_time}</span>` : ''}</div>`;
        };
        const rows = d.people.filter(p => p !== who).map(p => {
            const t = types[p.today], n = types[p.tomorrow];
            const desc = (t ? `${t.name}${t.start_time ? ` ${t.start_time}–${t.end_time}` : ''}` : '근무 없음') + ` · 내일 ${n ? n.code : '–'}`;
            return `<div class="who"><span class="n">${esc(p.name)}</span>${badge(p.today)}<span class="t">${esc(desc)}</span></div>`;
        }).join('');
        const week = d.week.map((w, i) => {
            const day = parse(w.day);
            return `<div><div class="d${i === 0 ? ' today' : ''}">${i === 0 ? '오늘' : WD[day.getDay()]}</div>${badge(w.type_id)}</div>`;
        }).join('');
        $('duty-body').innerHTML = big(who) + (d.person_id === who.id ? `<div class="week"><div class="row">${week}</div></div>` : '') + todayEvents() + (rows ? `<div class="others">${rows}</div>` : '');
    }

    // 오늘 일정 (휴대폰 캘린더): 종일 일정 먼저, 그다음 시각 순으로 세 개까지, 넘치면 '외 n개'. 캘린더를 안 켰거나 일정이 없으면 비움
    const EV_SHOWN = 3;
    function todayEvents() {
        let list = null;
        const now = new Date(), day = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
        try { if (window.LedgerApp && window.LedgerApp.calendarEvents) list = JSON.parse(window.LedgerApp.calendarEvents(day, day)); } catch (e) { list = null; }
        if (!Array.isArray(list)) return '';
        list = list.filter(e => e && e.day <= day && day <= (e.endDay || e.day));
        if (!list.length) return '';
        list.sort((a, b) => (b.allDay - a.allDay) || String(a.start || '').localeCompare(String(b.start || '')));
        const time = e => e.allDay || e.day !== day ? '종일' : esc(e.start || '');
        return `<div class="today-ev"><div class="lbl">오늘 일정</div>${list.slice(0, EV_SHOWN).map(e =>
            `<div class="ev"><i style="background:${esc(e.color || '#378ADD')}"></i><span class="tm">${time(e)}</span><span class="tt">${esc(e.title || '(제목 없음)')}</span></div>`).join('')}`
            + (list.length > EV_SHOWN ? `<div class="more">외 ${list.length - EV_SHOWN}개</div>` : '') + '</div>';
    }

    function renderLedger(l) {
        // 가계부 맨 위 요약과 같게: 총합(수입 − 지출)을 크게 — 남으면 파랑 +, 모자라면 빨강(− 기호 없이), 0원이면 검정. 아래 줄은 지출(빨강)·수입(파랑 +)
        $('ledger-title').textContent = '이번 달 총합';
        const pct = l.income ? Math.min(100, Math.round(l.expense / l.income * 100)) : l.expense ? 100 : 0;
        const total = l.income - l.expense;
        $('ledger-body').innerHTML = `<div class="spend${total > 0 ? ' in' : total < 0 ? ' ex' : ''}">${total > 0 ? '+' : ''}${won(Math.abs(total))}<small>원</small></div>
            <div class="bar"><i style="width:${pct}%"></i></div><div class="sub">지출 <b class="ex">${won(l.expense)}원</b> · 수입 <b class="in">${l.income ? '+' : ''}${won(l.income)}원</b></div>`;
        $('inbox-n').textContent = l.inbox || '';
        st.inboxN = l.inbox;
        // 최근 기록: 날짜(오늘·어제·11/22) · 분류 · 쓴 사람, 누르면 가계부에서 그 기록 (내 기록은 고치기)
        $('recent-body').innerHTML = l.recent.length ? l.recent.map(r => `<div class="rc go" data-go="/ledger/?entry=${Number(r.id) || 0}&day=${esc(r.used_on)}" role="link" tabindex="0">
                <span class="ci" style="background:${tint.bg(r.color || '#888780', mix(r.color || '#888780', true, 0.84))}">${esc(iconOf(r.icon, r.category))}</span>
                <span class="m">${esc(r.memo)}<small>${dayLabel(r.used_on)} · ${esc(r.category)}${r.who ? ` · ${esc(r.who)}` : ''}</small></span>
                <span class="a ${r.kind === 'income' ? 'in' : 'ex'}">${r.kind === 'income' ? '+' : ''}${won(r.amount)}</span></div>`).join('')
            : '<p class="none">아직 기록이 없어요</p>';
    }
    // 주식 카드 ('주식' 기능을 받은 회원마다 자기 것): 홈을 그린 뒤 따로 받음 (토스증권을 기다리느라 홈이 늦지 않게).
    // 마지막 답(이 기기, 계정마다)을 먼저 보임
    function has(f) { return !!st.me && (st.me.admin || (st.me.features || []).includes(f)); }
    const stockCache = () => `home_stocks_${st.me.id}`;
    async function loadStocks(stale) {
        if (!has('stocks')) { $('stock-card').hidden = true; return; }
        const STOCK_CACHE = stockCache();
        let last = null;
        try { last = JSON.parse(localStorage.getItem(STOCK_CACHE) || 'null'); } catch (e) { last = null; }
        if (last) renderStocks(last);
        if (stale) return;
        const { status, data } = await req('/api/ledger/stocks/summary');
        if (status !== 200) return;
        try { localStorage.setItem(STOCK_CACHE, JSON.stringify(data)); } catch (e) { /* 저장 불가 */ }
        renderStocks(data);
    }
    function renderStocks(s) {
        const t = s.totals || {};
        // 키도 없고 직접 넣은 종목도 없으면 카드를 숨김
        $('stock-card').hidden = !s.configured && !t.count;
        const cl = n => Math.round(n) > 0 ? 'st-up' : Math.round(n) < 0 ? 'st-down' : '';
        const sg = n => Math.round(n) > 0 ? '+' : Math.round(n) < 0 ? '−' : '';
        const pc = r => `${sg(r * 1000)}${Math.abs(r * 100).toFixed(1)}%`;
        if (!s.configured) { $('stock-body').innerHTML = '<p class="none">토스증권 API 키를 넣으면 현재가가 보여요</p>'; return; }
        $('stock-body').innerHTML = `<div class="spend">${won(t.value || 0)}<small>원</small></div>
            <div class="sub">오늘 <b class="${cl(t.day)}">${sg(t.day)}${won(Math.abs(t.day || 0))}원 (${pc(t.day_rate || 0)})</b></div>
            <div class="sub">총 수익 <b class="${cl(t.pl)}">${sg(t.pl)}${won(Math.abs(t.pl || 0))}원 (${pc(t.pl_rate || 0)})</b></div>`
            + (s.errors && s.errors.length ? `<p class="none">${esc(s.errors[0])}</p>` : '');
    }

    function dayLabel(s) {
        if (!s) return '';
        const d = parse(s), t = new Date();
        t.setHours(0, 0, 0, 0);
        const n = Math.round((t - d) / 86400000);
        return n === 0 ? '오늘' : n === 1 ? '어제' : d.getFullYear() === t.getFullYear() ? `${d.getMonth() + 1}/${d.getDate()}` : `${String(d.getFullYear()).slice(2)}/${d.getMonth() + 1}/${d.getDate()}`;
    }

    // ==========================================
    // 메모: 나에게 온 안 읽은 것 → 곧 울릴 알림 → 고정 순 3개 (서버가 고름). 줄을 누르면 메모 탭에서 그 메모
    // ==========================================
    const MEMO_COLORS = ['#7F77DD', '#1D9E75', '#EF9F27', '#378ADD', '#D4537E', '#639922', '#D85A30'];
    const MEMO_WD = '일월화수목금토';
    function memoWhen(s) {
        const [d, t] = s.split(' '), [y, m, dd] = d.split('-').map(Number), when = new Date(y, m - 1, dd, ...t.split(':').map(Number));
        const now = new Date(), day0 = new Date(now.getFullYear(), now.getMonth(), now.getDate());
        const diff = Math.round((new Date(y, m - 1, dd) - day0) / 86400000);
        const day = diff === 0 ? '오늘' : diff === 1 ? '내일' : diff > 1 && diff < 7 ? MEMO_WD[when.getDay()] : `${m}/${dd}`;
        const min = Math.round((when - now) / 60000);
        const left = min >= 0 && min < 60 ? ` · ${Math.max(1, min)}분 뒤` : min >= 60 && min < 1440 ? ` · ${Math.round(min / 60)}시간 뒤` : '';
        return { text: `${day} ${t}${left}`, soon: min < 1440 };
    }
    function renderMemo(mm) {
        st.memoShown = !!(mm && mm.total);
        try { if (window.LedgerApp && window.LedgerApp.setMemoBadge) window.LedgerApp.setMemoBadge(mm ? mm.unread : 0); } catch (e) { /* 예전 앱 */ }
        if (!mm) return;
        $('memo-new').hidden = !mm.unread;
        $('memo-new').textContent = `새 ${mm.unread}`;
        const ids = mm.members || [];
        const color = id => MEMO_COLORS[(ids.includes(id) ? ids.indexOf(id) : id || 0) % MEMO_COLORS.length];
        $('memo-body').innerHTML = mm.memos.map(m => {
            const text = m.kind === 'check' ? (m.title || '체크리스트') : (m.title || m.body.split(/\n/)[0]);
            const chips = [];
            if (m.remind_at) { const w = memoWhen(m.remind_at); chips.push(`<span class="mchip alarm${w.soon ? ' soon' : ''}">🕒 ${esc(w.text)}</span>`); }
            if (m.kind === 'check') chips.push(`<span class="mchip chk">☑ ${m.checked}/${m.items}</span>`);
            if (m.private) chips.push(`<span class="mchip to">🔒 ${m.user_id === st.me.id ? (m.to.length === 1 && m.to[0] === st.me.id ? '나만' : '받는 사람만') : '나에게'}</span>`);
            else chips.push(`<span class="mchip">모두${m.pinned ? ' · 고정' : ''}</span>`);
            return `<div class="mrow" data-go="/memo/?open=${Number(m.id) || 0}" role="link" tabindex="0"><span class="mbar" style="background:${color(m.user_id)}"></span>
                <div class="t"><p class="${m.read ? '' : 'new'}">${m.pinned ? '📌 ' : ''}${esc(text)}${m.photos ? ' 🖼' : ''}</p>
                <div class="meta"><span class="mwho"><i style="background:${color(m.user_id)}"></i>${m.user_id === st.me.id ? '나' : esc(m.who)}${m.read ? '' : ` · ${esc(dayLabel(m.created_at.slice(0, 10)))}`}</span>${chips.join('')}</div></div></div>`;
        }).join('') || '<p class="none">메모가 없어요</p>';
    }

    // ==========================================
    // 카드 실적: 내 카드마다 이번 기간 실적 막대 · 다음 목표까지 남은 금액, 그 아래 혜택마다 한도 막대 · 남은 한도 (서버 cards.home, 카드가 없거나 끄면 null)
    // ==========================================
    function renderPerf(pc) {
        st.perfShown = !!(pc && pc.cards && pc.cards.length);
        if (!st.perfShown) return;
        const short = n => n >= 10000 && n % 1000 === 0 ? `${n / 10000}만` : won(n);
        // 카드마다 두 줄 (칩·이름 · 다음 목표까지 남은 금액 / 구간 눈금이 있는 막대), 그 아래 혜택마다 한 줄 (이름 · 한도 막대 · 남은 한도)
        $('perf-body').innerHTML = pc.cards.map(c => {
            const top = Math.max(c.top || 0, 1), goals = c.goals || [];
            const pct = goals.length ? Math.min(100, c.perf / top * 100) : 0;
            const ticks = goals.slice(0, -1).map(g => `<span class="tk" style="left:${g / top * 100}%"></span>`).join('');
            const v = c.done ? '<span class="v ok">채움 ✓</span>' : c.next ? `<span class="v">${short(c.next)}까지 ${won(c.left)}원</span>` : `<span class="v plain">${won(c.perf)}원</span>`;
            const bens = (c.benefits || []).map(b => {
                // 받는 중: 파랑(받은 할인 또는 쓴 이용금액 / 한도) · 다 씀: 회색으로 꽉 참 · 실적 부족: 점선 빈 막대
                const st = !b.active ? 'off' : b.left ? '' : 'out';
                const w = !b.active ? 0 : b.left ? Math.min(100, (b.used ?? b.discount) / b.limit * 100) : 100;
                const bv = !b.active ? '실적 부족' : b.left ? `<b>${won(b.left)}원</b> 남음` : b.after_rate ? `${b.after_rate}% 할인 중` : '다 씀';
                return `<div class="pb"><span class="n">${esc(b.name)}</span><span class="pbar ${st}"><i style="width:${w}%"></i></span><span class="bv">${bv}</span></div>`;
            }).join('');
            return `<div class="pcg"><div class="pc"><i class="chip" style="background:${esc(c.color)}"></i><span class="n">${esc(c.name)}</span>${v}</div>
                ${goals.length ? `<div class="pbar main"><i class="${c.reached ? 'done' : ''}" style="width:${pct}%"></i>${ticks}</div>` : ''}${bens}</div>`;
        }).join('');
    }

    // ==========================================
    // 카드 순서 바꾸기: ⋮⋮를 끌어 옮기고 '완료' (놓을 때마다 이 기기에 저장)
    // ==========================================
    // 하던 스도쿠 판 (이 기기에 저장된 것). 판이 없거나 games.js를 못 읽었으면 카드를 숨김
    function renderGame() {
        let s = null;
        try { s = window.sudokuSummary ? window.sudokuSummary() : null; } catch (e) { s = null; }
        st.gamePlaying = plays('sudoku') && !!(s && s.playing);
        if (!st.gamePlaying) return;
        $('game-status').textContent = s.status.replace(/^이어서 하기 · /, '');
        $('game-bar').style.width = `${Math.round(s.progress * 100)}%`;
        $('game-rec').textContent = s.records;
    }
    // 하던 '서고의 밤' 판, 담던 '까치네 과일청' 병, 하던 '배낭 기사' 모험 (계정에 저장된 것). 없거나 '게임' 기능을 받지 않았으면 카드를 숨김
    const plays = game => has('games') && (!st.me.games || st.me.games.includes(game));      // 관리자가 할 게임을 골라 주었으면 그 게임만 (accounts.games_of)
    const KEPT = { seogo: 'seogoSummary', kkachi: 'kkachiSummary', bagknight: 'bagknightSummary' };
    async function loadKept() {
        await Promise.all(Object.entries(KEPT).map(async ([game, ask]) => {
            const s = plays(game) && window[ask] ? await window[ask]() : null;
            st[game] = !!(s && s.playing);
            if (!st[game]) return;
            $(`${game}-status`).textContent = s.status;
            $(`${game}-bar`).style.width = `${Math.round(s.progress * 100)}%`;
            $(`${game}-rec`).textContent = s.records;
        }));
        renderOrdering();
    }
    function renderOrdering() {
        $('app').classList.toggle('ordering', st.ordering);
        $('order-bar').hidden = !st.ordering;
        $('order-btn').hidden = st.ordering;
        $('inbox-card').hidden = st.ordering || !st.inboxN || !!st.noLedger;   // 확인할 결제가 있을 때만. 늘 맨 위라 순서 바꿀 때는 숨김
        $('game-card').hidden = !plays('sudoku') || (!st.ordering && !st.gamePlaying);   // 하던 스도쿠 판이 없으면 숨김 (순서 바꿀 때는 보임)
        for (const game in KEPT) $(`${game}-card`).hidden = !plays(game) || (!st.ordering && !st[game]);
        $('perf-card').hidden = !st.ordering && !st.perfShown;   // 카드 탭에 카드가 없으면 숨김 (순서 바꿀 때는 보임)
        // 메모가 없으면 숨김 (순서 바꿀 때는 보임), 메모 설정에서 끈 기기는 늘 숨김
        $('memo-card').hidden = storageGet('home_memo_hidden', '') === '1' || (!st.ordering && !st.memoShown);
        $('duty-card').hidden = !!st.noDuty;
        $('ledger-card').hidden = $('recent-card').hidden = !!st.noLedger;
    }
    $('order-btn').addEventListener('click', () => { st.ordering = true; renderOrdering(); });
    $('order-done').addEventListener('click', () => { saveOrder(); st.ordering = false; renderOrdering(); });
    let drag = null;
    $('cards').addEventListener('pointerdown', e => {
        if (!st.ordering) return;
        const card = e.target.closest('[data-card]');
        if (!card) return;
        e.preventDefault();
        drag = { card, id: e.pointerId };
        card.setPointerCapture(e.pointerId);
        card.classList.add('dragging');
    });
    $('cards').addEventListener('pointermove', e => {
        if (!drag || e.pointerId !== drag.id) return;
        const rest = [...$('cards').querySelectorAll('[data-card]')].filter(c => c !== drag.card && !c.hidden);
        const before = rest.find(c => { const b = c.getBoundingClientRect(); return e.clientY < b.top + b.height / 2; });
        if (before) { if (before !== drag.card.nextElementSibling) $('cards').insertBefore(drag.card, before); }
        else if (rest.length) rest[rest.length - 1].after(drag.card);
    });
    const endDrag = e => { if (!drag || e.pointerId !== drag.id) return; drag.card.classList.remove('dragging'); drag = null; saveOrder(); };
    $('cards').addEventListener('pointerup', endDrag);
    $('cards').addEventListener('pointercancel', endDrag);
    window.homeMoveCard = (key, to) => {   // 시험용: 카드를 to번째로 옮기고 저장
        const card = $('cards').querySelector(`[data-card="${key}"]`), rest = [...$('cards').querySelectorAll('[data-card]')].filter(c => c !== card);
        if (rest[to]) $('cards').insertBefore(card, rest[to]); else $('cards').appendChild(card);
        saveOrder();
    };

    // 아래 메뉴: 홈 · 설정
    function renderNav() {
        const v = $('set-view').hidden ? 'home' : 'set';
        document.querySelectorAll('#hnav [data-hv]').forEach(b => {
            b.classList.toggle('on', b.dataset.hv === v);
            if (b.dataset.hv === v) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
        });
    }
    $('hnav').addEventListener('click', e => {
        const b = e.target.closest('[data-hv]');
        if (!b) return;
        if (b.dataset.hv === 'set') openSettings();
        else if (!$('set-view').hidden) closeSettings();
    });

    // ==========================================
    // 설정 (#settings) · 알림(#settings/alerts) · 결제 자동 기록(#settings/auto) · 앱 파일 올리기(#settings/file)
    // 주소에 한 칸씩 넣어 두어 ←·브라우저·앱의 뒤로가기로 한 단계씩 돌아감
    // ==========================================
    const SET_PAGES = { home: '설정', alerts: '알림', auto: '결제 자동 기록', file: '앱 파일 올리기' };
    const inSettings = () => /^#settings(\/|$)/.test(location.hash);
    // 지금 주소의 설정 화면. 볼 수 없는 것(앱 밖의 결제 자동 기록, 관리자가 아닌데 앱 파일)이면 첫 화면
    function setPage() {
        const p = location.hash.split('/')[1];
        if (!SET_PAGES[p] || (p === 'auto' && !st.canAuto) || (p === 'file' && !st.me.admin)) return 'home';
        return p;
    }
    function showSettings(on) {
        $('app').hidden = on;
        $('set-view').hidden = !on;
        if (on) {
            const p = setPage();
            if (p !== st.setShown) window.scrollTo(0, 0);
            st.setShown = p;
            $('set-title').textContent = SET_PAGES[p];
            document.querySelectorAll('[data-set-pane]').forEach(x => { x.hidden = x.dataset.setPane !== p; });
        } else st.setShown = null;
        if (on && st.ordering) { saveOrder(); st.ordering = false; renderOrdering(); }
        renderNav();
    }
    // 이 페이지에서 쌓은 설정 칸 수 (#settings 1, #settings/alerts 2). 주소로 바로 들어왔으면 0
    const setLevel = () => (history.state || {}).homeSettings || 0;
    function pushSettings(page) {
        history.pushState({ homeSettings: setLevel() + 1, homeSetSub: !!page }, '', page ? `#settings/${page}` : '#settings');
        renderSettings();
        showSettings(true);
    }
    // 첫 화면으로 (알림 등을 보고 있었으면 한 단계 위로)
    function openSettings() {
        if (!inSettings()) pushSettings(null);
        else if (setPage() !== 'home') settingsUp();
        else { renderSettings(); showSettings(true); }
    }
    function settingsUp() {
        if ((history.state || {}).homeSetSub) { history.back(); return; }
        history.replaceState(history.state, '', '#settings');
        showSettings(true);
    }
    function closeSettings() {
        const lv = setLevel();
        if (inSettings() && lv) { st.closing = true; history.go(-lv); return; }
        if (inSettings()) history.replaceState(null, '', location.pathname + location.search);
        showSettings(false);
    }
    const setBack = () => { if (setPage() === 'home') closeSettings(); else settingsUp(); };
    window.addEventListener('popstate', () => {
        const closing = st.closing;
        st.closing = false;
        if (!st.me) return;
        if (closing && inSettings()) { closeSettings(); return; }   // 주소로 바로 #settings에 들어왔던 칸까지 돌아옴
        renderSettings();
        showSettings(inSettings());
    });
    $('set-back').addEventListener('click', setBack);
    $('set-view').addEventListener('click', e => {
        const b = e.target.closest('[data-set-go]');
        if (b) pushSettings(b.dataset.setGo);
    });
    // 앱이 부름: 홈 탭 위쪽 '설정' → 설정 (로그인 전이면 false → 앱이 자기 설정을 엶), 뒤로가기 → 설정부터 닫음
    window.appOpenSettings = () => { if (!st.me) return false; openSettings(); return true; };
    window.appBusy = () => !$('set-view').hidden || !!st.ordering;   // 앱(1.30부터)의 좌우 밀기·새로고침을 막음
    window.ledgerBack = () => {
        if (!$('set-view').hidden) { setBack(); return true; }
        if (st.ordering) { saveOrder(); st.ordering = false; renderOrdering(); return true; }
        return false;
    };

    const meNow = () => ({ id: st.me.login_id, name: st.me.name, admin: !!st.me.admin });
    $('acc-open').addEventListener('click', () => window.siteNav.openAccounts());

    function renderSettings() {
        if (!st.me) return;
        const admin = !!st.me.admin, app = st.app;
        const date = app ? `${String(app.uploaded_at).slice(5, 10).replace('-', '/')} 올림` : '';
        // 앱 파일: 관리자는 올리기, 앱 밖에서는 받기 (앱 안에서는 저절로 새 버전으로 바뀜)
        $('row-file').hidden = !admin;
        $('app-state').textContent = app ? `YeYe홈 ${app.versionName} · ${kb(app.size)} · ${date}${app.uploaded_by ? ` (${app.uploaded_by})` : ''}` : '아직 올라간 앱이 없어요';
        $('app-get-box').hidden = !app || inApp;
        $('app-get-s').textContent = app ? `${app.versionName} · ${kb(app.size)} · ${date}` : '';
        $('who').textContent = `${st.me.name}${admin ? ' (관리자)' : ''}`;
        // 이 기기의 다른 아이디들 (account.js). 읽지 못하면 로그아웃 단추만
        window.siteNav.accountKit().then(kit => kit.fill($('acc-rows'), meNow())).catch(() => {});
        // 알림 스위치: 서버에 저장하는 것은 홈 답의 alerts에 있음 (앱이 아는 것은 settings.js가 앱에 물음)
        window.siteAlerts.set({ ...(st.alerts || {}), has });
        renderAlertCount();
        if (inApp) {
            let v = '';
            try { v = window.LedgerApp.version(); } catch (e) { /* 예전 앱 */ }
            const newer = app && v && app.versionName !== v;
            $('phone-ver').textContent = `YeYe홈 ${v || '?'}`;
            $('phone-state').textContent = app ? (newer ? `새 버전 ${app.versionName}이 있어요` : '최신 버전이에요') : '';
            renderPhone();
        }
        renderTheme();
        $('row-top').hidden = $('row-alerts').hidden && $('row-auto').hidden && $('row-theme').hidden;
    }
    // 화면: 자동(휴대폰이 어두우면 어둡게) · 밝게 · 어둡게. 예전 앱(1.69까지)은 위쪽 탭 줄이 못 따라와서 안 보임
    function renderTheme() {
        const now = window.siteTheme.get();
        $('row-theme').hidden = inApp && !window.LedgerApp.setTheme;
        $('theme-s').textContent = { auto: `${inApp ? '휴대폰' : '이 기기'} 설정을 따라가요`, light: '늘 밝은 화면이에요', dark: '늘 어두운 화면이에요' }[now];
        $('theme-seg').querySelectorAll('button').forEach(b => {
            b.classList.toggle('on', b.dataset.themeSet === now);
            b.setAttribute('aria-pressed', b.dataset.themeSet === now);
        });
    }
    $('theme-seg').addEventListener('click', e => {
        const b = e.target.closest('[data-theme-set]');
        if (b) window.siteTheme.set(b.dataset.themeSet);
    });
    window.addEventListener('site-theme-change', renderTheme);
    function renderAlertCount() {
        const n = window.siteAlerts.count();
        $('row-alerts').hidden = n == null;
        $('alerts-n').textContent = n ? `${n}개 켜짐` : '모두 꺼짐';
    }
    window.siteAlerts.onchange = renderAlertCount;
    // 결제 자동 기록 (이 휴대폰): 앱이 알려 준 상태 (1.11부터, 예전 앱이면 숨김)
    function renderPhone() {
        let s = null;
        try { s = window.LedgerApp.phoneState ? JSON.parse(window.LedgerApp.phoneState()) : null; } catch (e) { s = null; }
        // 위쪽 탭: 앱 1.58부터는 '위쪽 탭 편집'(고른 것만 위쪽, 나머지는 더보기), 1.54~1.57은 '카드 탭 보이기'
        let cardTab = null;
        const canEdit = !!(window.LedgerApp && window.LedgerApp.editTabs);
        try { cardTab = !canEdit && window.LedgerApp.cardTab ? window.LedgerApp.cardTab() : null; } catch (e) { cardTab = null; }
        $('ph-tabs').hidden = !canEdit;
        $('ph-cardtab-row').hidden = cardTab == null;
        if (cardTab != null) $('ph-cardtab').checked = !!cardTab;
        st.canAuto = !!s && s.access != null;
        $('row-auto').hidden = !st.canAuto;
        $('ph-battery').hidden = !st.canAuto || !s.access || s.battery !== false;   // 권한부터 켜야 하면 그것만
        if (!st.canAuto) return;
        const put = (id, text, ok) => { $(id).textContent = text; $(id).className = ok ? 'ok' : 'bad'; };
        put('row-auto-s', !s.access ? '꺼짐 · 눌러서 켜 주세요' : s.connected ? '켜짐 · 가계부에 연결됨' : '아직 가계부에 연결 안 됨', s.access && s.connected);
        put('ph-access-s', s.access ? `켜짐${s.battery ? ' · 배터리 제한 없음' : ''}` : '꺼짐 · 눌러서 켜 주세요', s.access);
        put('ph-link-s', s.connected ? '가계부에 연결됨' : '아직 연결 안 됨 · 눌러서 주소 넣기', s.connected);
        $('ph-ignore-n').textContent = s.ignores ? String(s.ignores) : '';
    }
    $('ph-tabs').addEventListener('click', () => {
        try { window.LedgerApp.editTabs(); } catch (err) { /* 예전 앱 */ }
    });
    $('ph-cardtab').addEventListener('change', e => {
        try { window.LedgerApp.setCardTab(e.target.checked); } catch (err) { /* 예전 앱 */ }
    });
    // 휴대폰에서 해야 하는 것(권한·연결·무시할 알림·보낸 앱·최근 알림)은 앱 화면에서, 줄마다 그 칸만 (1.13부터, 예전 앱은 전체 화면)
    $('set-view').addEventListener('click', e => {
        const row = e.target.closest('[data-phone]');
        if (!row) return;
        try {
            if (window.LedgerApp.openPhoneSection) window.LedgerApp.openPhoneSection(row.dataset.phone);
            else window.LedgerApp.openPhoneSettings();
        } catch (err) { /* 예전 앱 */ }
    });
    $('app-file').addEventListener('change', () => { $('app-upload').disabled = !$('app-file').files.length; $('app-msg').textContent = ''; });
    $('app-upload').addEventListener('click', async () => {
        const file = $('app-file').files[0];
        if (!file) return;
        $('app-upload').disabled = true;
        $('app-msg').classList.remove('ok');
        $('app-msg').textContent = '올리는 중…';
        let status = 0, data = {};
        try {
            const res = await fetch('/api/ledger/app-upload', { method: 'POST', credentials: 'same-origin',
                headers: { 'Content-Type': 'application/octet-stream' }, body: file });
            status = res.status;
            data = await res.json().catch(() => ({}));
        } catch (e) { data = { message: '연결이 끊겼어요.' }; }
        if (status !== 200) {
            $('app-upload').disabled = false;
            $('app-msg').textContent = String(data.message || '올리지 못했어요.').replace(/^❌\s*/, '');
            return;
        }
        $('app-msg').classList.add('ok');
        $('app-msg').textContent = `올렸어요: ${data.app.versionName}`;
        $('app-file').value = '';
        st.app = data.app;
        renderSettings();
    });
    $('update-check').addEventListener('click', () => {
        try { window.LedgerApp.checkUpdate(); } catch (e) { $('phone-state').textContent = '이 앱 버전에서는 새 버전을 확인할 수 없어요'; return; }
        $('phone-state').textContent = '새 버전 확인 중…';
        // 확인 결과는 앱이 알려 줌 (몇 번 물어봄)
        let n = 0;
        const t = setInterval(() => {
            let s = '';
            try { s = window.LedgerApp.updateText(); } catch (e) { /* 예전 앱 */ }
            if (s) $('phone-state').textContent = s;
            if (++n > 20 || (s && !/확인 중|받는 중/.test(s))) clearInterval(t);
        }, 700);
    });
    $('logout').addEventListener('click', async () => {
        await req('/api/ledger/session', { action: 'logout' });
        try { localStorage.removeItem('ledger_user'); localStorage.removeItem(CACHE_KEY); } catch (e) { /* 저장 불가 */ }
        // 앱 안이면 가계부·근무표 탭도 다시 읽음
        try { if (window.LedgerApp && window.LedgerApp.loggedOut) window.LedgerApp.loggedOut(); } catch (e) { /* 예전 앱 */ }
        if (inSettings()) history.replaceState(null, '', location.pathname);
        load.triedToken = true;     // 관리자 기기여도 방금 로그아웃했으면 자동으로 다시 로그인하지 않음
        load();
    });

    // 카드·대기함을 누르면 그 페이지로 (앱은 탭을 바꿈)
    document.addEventListener('click', e => {
        if (st.ordering) return;   // 순서 바꾸는 중엔 카드를 눌러도 가지 않음
        const go = e.target.closest('[data-go]');
        if (go) location.href = go.dataset.go;
    });
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') load(); });
    load();
})();
