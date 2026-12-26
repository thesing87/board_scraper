// 가계부: 관리자가 허락한 사람끼리 지출을 함께 기록하고 보기 (서버 ledger.py, API /api/ledger/*)
// - 로그인: 이름·비밀번호 → 가계부 API에만 쓰는 쿠키. 관리자 기기(대시보드 로그인 키가 있는 기기)는 자동으로 관리자 로그인
// - 기록은 그 달 것을 받아 일별·사람별 거르기는 화면에서. 내가 쓴 기록(관리자는 모두)을 누르면 고치기
// - 소비형태는 모두 함께 쓰고 색은 직접 고름 (정해진 12색 또는 원하는 색)
'use strict';

(function () {
    const $ = id => document.getElementById(id);
    const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const storageGet = (k, d) => { try { return localStorage.getItem(k) ?? d; } catch (e) { return d; } };
    const storageSet = (k, v) => { try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch (e) { /* 저장 불가 */ } };
    // 메뉴(nav.js)가 이 기기에서 가계부를 보이게 하는 표시
    const LEDGER_FLAG = 'ledger_user';
    const PRESET = ['#E24B4A', '#D85A30', '#EF9F27', '#C9B11A', '#639922', '#1D9E75', '#2BA7B8', '#378ADD', '#534AB7', '#9B5DE5', '#D4537E', '#888780'];
    // 사람마다 동그라미 색 (함께 쓰는 순서대로)
    const AVATAR = [['#EEEDFE', '#3C3489'], ['#E1F5EE', '#085041'], ['#FAEEDA', '#633806'], ['#E6F1FB', '#0C447C'], ['#FBEAF0', '#72243E'], ['#EAF3DE', '#27500A'], ['#FAECE7', '#712B13']];

    const won = n => `${Math.round(n).toLocaleString('ko-KR')}원`;
    const pad = n => String(n).padStart(2, '0');
    const ymd = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    // 지출 입력의 날짜: 칸에는 짧게 '11/23 (일)' (올해가 아니면 '25/12/31')
    function showUsedOn() {
        const v = $('used-on').value, el = $('used-on-show');
        if (!/^\d{4}-\d{2}-\d{2}$/.test(v)) { el.textContent = '날짜'; return; }
        const [y, m, d] = v.split('-').map(Number);
        el.textContent = y === new Date().getFullYear() ? `${m}/${d} (${'일월화수목금토'[new Date(y, m - 1, d).getDay()]})` : `${String(y).slice(2)}/${pad(m)}/${pad(d)}`;
    }
    function setUsedOn(v) { $('used-on').value = v; showUsedOn(); }
    const ym = d => ymd(d).slice(0, 7);
    function mix(hex, toWhite, f) {
        const c = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
        const t = toWhite ? 255 : 0;
        return '#' + c.map(v => Math.round(v + (t - v) * f).toString(16).padStart(2, '0')).join('');
    }
    const tint = window.siteTint;
    const chipBg = h => tint.bg(h, mix(h, true, 0.84)), chipFg = h => tint.ink(h, mix(h, false, 0.45));
    // 분류 아이콘: 고른 이모지, 없으면 이름으로 짐작, 그것도 없으면 이름 첫 글자
    const ICONS = ['🍚', '☕', '🍺', '🍜', '🍕', '🍗', '🍔', '🍣', '🍞', '🍰', '🍦', '🍎', '🧋', '🍷', '🏪', '🧺', '🏠', '💡', '📦', '🧴', '🧻', '🧹', '🛋️', '🔧', '💧', '🔥', '🌱', '🛍️', '💄', '👕', '👟', '👜', '💇', '🚌', '🚗', '✈️', '🚕', '🚇', '🚄', '⛽', '🅿️', '💊', '🏥', '🦷', '🏋️', '🎬', '📚', '🎮', '🎵', '🎤', '⚽', '⛳', '🏕️', '📺', '🎁', '👶', '🐶', '🎉', '💝', '💐', '🎂', '💒', '🙏', '🐱', '💳', '💰', '💵', '🏦', '🐷', '📈', '🛡️', '🧾', '💸', '📱', '💻', '💼'];
    const GUESS = [[/식|밥|외식|배달/, '🍚'], [/카페|커피/, '☕'], [/교통|버스|지하철|택시/, '🚌'], [/생활|마트|장보/, '🧺'], [/쇼핑|옷/, '🛍️'],
        [/의료|병원|약|건강/, '💊'], [/주거|월세|관리비|집/, '🏠'], [/통신|휴대폰|폰/, '📱'], [/경조|선물/, '🎁'], [/문화|여가|취미|영화/, '🎬'],
        [/교육|학원|책/, '📚'], [/반려|강아지|고양이|펫/, '🐶'], [/여행/, '✈️'], [/차|주유|주차/, '🚗'], [/공과|전기|가스|수도/, '💡'], [/술/, '🍺'],
        [/미용|화장/, '💄'], [/육아|아이/, '👶'], [/급여|월급/, '💰'], [/부수입/, '💵'], [/용돈/, '🎉'], [/이자|환급/, '🏦'],
        [/치킨/, '🍗'], [/피자/, '🍕'], [/간식|디저트/, '🍰'], [/빵/, '🍞'], [/과일/, '🍎'], [/편의점/, '🏪'], [/운동|헬스/, '🏋️'], [/치과/, '🦷'],
        [/게임/, '🎮'], [/구독|OTT|넷플릭스/i, '📺'], [/보험/, '🛡️'], [/저축|적금/, '🐷'], [/투자|주식/, '📈'], [/세금/, '🧾'], [/대출/, '💸'],
        [/기부|헌금/, '🙏'], [/데이트/, '💝'], [/꽃/, '💐'], [/생일/, '🎂']];
    function iconOf(c) {
        if (c.icon) return c.icon;
        const g = GUESS.find(([re]) => re.test(c.name || ''));
        return g ? g[1] : [...(c.name || '?')][0];
    }
    const catIcon = c => `<span class="ci" style="background:${chipBg(c.color)};color:${chipFg(c.color)}" aria-hidden="true">${esc(iconOf(c))}</span>`;
    // 휴대폰(손가락): 금액은 화면 아래 숫자 키패드로 (휴대폰 자판을 띄우지 않음)
    const touch = window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
    if (touch) document.documentElement.classList.add('touch');

    const st = {
        // mode: month(st.day의 달)·day(그날)·range(원하는 기간 st.range {from, to}, 'YYYY-MM-DD' 양 끝 포함)
        me: null, data: null, mode: 'month', day: new Date(), who: 0, range: null,
        // kind: 입력 중인 쪽(expense·income), sels: 쪽마다 고른 분류, type: 기록 거르기(all·expense·income), ana: 분석할 쪽
        kind: 'expense', sels: { expense: null, income: null }, type: 'all', ana: 'expense',
        // 합계 구역: totView(day: 이 달 달력·month: 올해 달마다), year·yearData(서버의 올해 합계)
        totView: 'day', year: new Date().getFullYear(), yearData: null,
        // split: 할부 나눠 보기 (이 기기에 기억, 서버가 할부 기록을 달마다 나눈 줄로 보냄)
        split: storageGet('ledgerSplit', '') === '1',
        // 자동 기록: 확인 대기함·가게 규칙·내 연결 상태, 대기함에서 고치는 중인 알림
        inbox: [], rules: [], hook: null, hookBase: '', ibDirty: {}, newCatFor: null, newCat: { name: '', color: null, msg: '' },
        addColor: null, addIcon: '', editId: null, ddIndex: -1,
        // 설정 > 분류: 고치는 분류(cedFor), 추가하는 쪽(caddKind)과 그 값
        cedFor: null, caddKind: null, cadd: { name: '', icon: '', color: null, msg: '' },
        // view: 아래 보기(list 내역·cal 달력·ana 분석), ibOpen: 펼쳐 고치는 대기함 항목
        view: 'list', ibOpen: new Set(),
        // 입력 창의 사진: items [{id}(올린 것) | {full, thumb, url}(저장할 때 올릴 것)], removed: 저장할 때 뺄 사진 id
        ph: { items: [], removed: [] }, histFor: null,
    };

    // ==========================================
    // 서버
    // ==========================================
    async function get(url) {
        const res = await fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
        let data = {};
        try { data = await res.json(); } catch (e) { /* 본문 없음 */ }
        return { status: res.status, data };
    }
    async function post(url, body) {
        const res = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
        let data = {};
        try { data = await res.json(); } catch (e) { /* 본문 없음 */ }
        return { status: res.status, data };
    }
    const msgOf = d => String((d && d.message) || '처리하지 못했어요.').replace(/^❌\s*/, '');

    // ==========================================
    // 로그인
    // ==========================================
    function showAuth(tab) {
        st.me = null;
        storageSet(LEDGER_FLAG, '');
        $('app').hidden = true;
        $('who-me').hidden = $('logout').hidden = $('set-open').hidden = true;
        $('app').classList.remove('settings-open');
        $('auth').hidden = false;
        setTab(tab || 'login');
    }
    function setTab(tab) {
        $('tab-login').setAttribute('aria-selected', String(tab === 'login'));
        $('tab-signup').setAttribute('aria-selected', String(tab === 'signup'));
        $('login-form').hidden = tab !== 'login';
        $('signup-form').hidden = tab !== 'signup';
        setAuthMsg('');
    }
    function setAuthMsg(text, ok) { $('auth-msg').textContent = text; $('auth-msg').classList.toggle('ok', !!ok); }
    $('tab-login').addEventListener('click', () => setTab('login'));
    $('tab-signup').addEventListener('click', () => setTab('signup'));

    $('login-form').addEventListener('submit', async e => {
        e.preventDefault();
        const name = $('login-name').value.trim(), password = $('login-pw').value;
        if (!name || !password) { setAuthMsg('아이디와 비밀번호를 넣어 주세요.'); return; }
        const { status, data } = await post('/api/ledger/session', { action: 'login', name, password });
        if (status !== 200) { setAuthMsg(msgOf(data)); return; }
        $('login-pw').value = '';
        start(data.user);
    });
    $('signup-form').addEventListener('submit', async e => {
        e.preventDefault();
        const loginId = $('su-id').value.trim().toLowerCase(), name = $('su-name').value.trim(), pw = $('su-pw').value, pw2 = $('su-pw2').value;
        if (!/^[a-z0-9]{4,20}$/.test(loginId)) { setAuthMsg('아이디는 영문 소문자·숫자 4~20자로 넣어 주세요.'); return; }
        if (!name) { setAuthMsg('보일 이름을 넣어 주세요.'); return; }
        if (pw.length < 6) { setAuthMsg('비밀번호는 6자 이상으로 넣어 주세요.'); return; }
        if (pw !== pw2) { setAuthMsg('비밀번호 확인이 다릅니다.'); return; }
        const { status, data } = await post('/api/ledger/session', { action: 'signup', login_id: loginId, name, password: pw });
        if (status !== 200) { setAuthMsg(msgOf(data)); return; }
        $('su-pw').value = $('su-pw2').value = '';
        $('login-name').value = data.login_id || loginId;
        setTab('login');
        setAuthMsg(data.message || '가입 요청을 보냈어요. 관리자가 허락하면 로그인할 수 있어요.', true);
    });
    $('logout').addEventListener('click', async () => {
        await post('/api/ledger/session', { action: 'logout' });
        showAuth('login');
    });

    // ==========================================
    // 시작
    // ==========================================
    function start(user) {
        st.me = user;
        storageSet(LEDGER_FLAG, user.name);
        $('auth').hidden = true;
        $('app').hidden = false;
        const av = avatarOf(user.id, user.name);
        $('who-me').innerHTML = `${av}<span>${esc(user.name)}</span>`;
        $('who-me').hidden = $('logout').hidden = false;
        setUsedOn(ymd(new Date()));
        $('set-open').hidden = false;
        renderSetTabs();
        if (location.hash.startsWith('#settings')) { st.setTab = location.hash.split('/')[1] || null; showSettings(true); }
        if (user.admin) loadPeople();
        load();
        loadInbox();
        if (location.hash === '#inbox') showInboxPage();
        // 앱 안이면 로그인됐다고 알림 (연결 전에도 로그인으로 새 버전을 확인)
        try { if (window.LedgerApp && window.LedgerApp.loggedIn) window.LedgerApp.loggedIn(); } catch (e) { /* 예전 앱 */ }
    }

    async function boot() {
        let { status, data } = await get('/api/ledger/me');
        if (status === 200) { start(data.user); return; }
        showAuth('login');
    }

    async function load() {
        const q = st.mode === 'range' ? `from=${st.range.from}&to=${st.range.to}` : `month=${ym(st.day)}`;
        const { status, data } = await get(`/api/ledger/state?${q}${st.split ? '&split=1' : ''}`);
        if (status === 401) { showAuth('login'); return; }
        if (status === 403) { if (window.siteNav) window.siteNav.denied(); return; }
        if (status !== 200) { $('entry-msg').textContent = '불러오지 못했어요. 잠시 뒤 다시 해 주세요.'; return; }
        applyState(data);
    }
    // 지금 보는 화면(달 또는 기간): 결제를 확정할 때 함께 보내 확정 답에 이 화면의 기록을 받아 옴
    const viewNow = () => ({ ...(st.mode === 'range' ? { from: st.range.from, to: st.range.to } : { month: ym(st.day) }), split: st.split });
    function applyState(data) {
        st.data = data;
        st.loadedAt = Date.now();
        if (st.totView === 'month') loadYear();
        renderAuto();
        for (const kind of ['expense', 'income']) {
            const list = data.categories.filter(c => c.kind === kind);
            if (!list.some(c => c.id === st.sels[kind])) st.sels[kind] = list.length ? list[0].id : null;
        }
        render();
        renderRecurring();
        if (st.cdFor != null) renderCatDetail();
        // 대기함이 먼저 와서 분류 목록 없이 칸만 열렸으면 이제 내용까지 (알림을 눌러 열 때 기록 쪽이 늦게 오는 일이 잦음)
        if (st.inbox) renderInbox();
        openPending();
        if (st.search && st.search.q) runSearch();   // 찾은 기록을 고치거나 지웠으면 결과도 새로
    }

    // ==========================================
    // 사람
    // ==========================================
    function memberIndex(id) {
        const list = (st.data && st.data.members) || [];
        const i = list.findIndex(m => m.id === id);
        return i < 0 ? id : i;
    }
    // 기록 칸의 사람 색: AVATAR와 같은 순서로 [칸 바탕(프로필 색보다 연하게), 왼쪽 띠, 글자, 둘째 줄 글자]
    const USER_TINT = [['#F7F6FF', '#AFA9EC', '#26215C', '#534AB7'], ['#F1FAF6', '#5DCAA5', '#04342C', '#0F6E56'], ['#FDF7EE', '#EF9F27', '#412402', '#854F0B'],
        ['#F3F8FD', '#85B7EB', '#042C53', '#185FA5'], ['#FDF5F8', '#ED93B1', '#4B1528', '#993556'], ['#F5F9EF', '#97C459', '#173404', '#3B6D11'],
        ['#FDF6F3', '#F0997B', '#4A1B0C', '#993C1D']];
    function userTint(id) {
        const [bg, band, ink, sub] = USER_TINT[memberIndex(id) % USER_TINT.length];
        return `--u-bg:${tint.row(band, bg)};--u-band:${band};--u-ink:${tint.both(ink, '#E8EAED')};--u-sub:${tint.both(sub, '#A4AAB4')}`;
    }
    function avatarOf(id, name) {
        const [bg, fg] = AVATAR[memberIndex(id) % AVATAR.length];
        const letter = [...((name || '?').trim() || '?')][0];   // 이름 첫 글자 (이모지 등 두 칸짜리 글자도 한 글자로)
        return `<span class="av" style="background:${tint.bg(fg, bg)};color:${tint.ink(fg, fg)}">${esc(letter)}</span>`;
    }
    const selected = () => st.sels[st.kind];
    const kindCats = () => st.data.categories.filter(c => c.kind === st.kind);
    const kindOf = e => catOf(e.category_id).kind || 'expense';
    const nameOf = id => ((st.data.members.find(m => m.id === id) || {}).name || '알 수 없음');
    const catOf = id => (st.data.categories.find(c => c.id === id) || { name: '알 수 없음', color: '#888780' });
    const recOf = id => ((st.data && st.data.recurring) || []).find(r => r.id === id);

    // ==========================================
    // 화면 그리기
    // ==========================================
    function inPeriod(e) {
        if (st.mode === 'range') return e.used_on >= st.range.from && e.used_on <= st.range.to;
        return st.mode === 'day' ? e.used_on === ymd(st.day) : e.used_on.slice(0, 7) === ym(st.day);
    }
    // 기간·사람으로 거른 기록 (요약·분석은 이것으로), 기록 목록은 여기에 지출·수입 거르기까지
    function scoped() { return st.data.entries.filter(e => inPeriod(e) && (!st.who || e.user_id === st.who)); }
    function shown() { return scoped().filter(e => st.type === 'all' || kindOf(e) === st.type); }

    function render() {
        if (st.me) $('who-me').innerHTML = `${avatarOf(st.me.id, st.me.name)}<span>${esc(st.me.name)}</span>`;
        renderEntryHead();
        renderCats();
        renderFilter();
        renderSummary();
        renderTotals();
        renderViews();
    }
    // 아래 메뉴: 내역·달력·분석 (설정이 열려 있으면 '설정'이 켜짐)
    function renderViews() {
        const on = $('app').classList.contains('settings-open') ? 'set' : st.view;
        document.querySelectorAll('#views [data-view]').forEach(b => {
            b.classList.toggle('on', b.dataset.view === on);
            if (b.dataset.view === on) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
        });
        document.querySelectorAll('#app .pane').forEach(p => { p.hidden = p.dataset.pane !== st.view; });
        if (st.view === 'cal') fitAmounts();   // 숨어 있을 때는 폭을 잴 수 없음
        foldInbox();
    }
    $('views').addEventListener('click', e => {
        const b = e.target.closest('[data-view]');
        if (!b) return;
        if (inboxOpen()) {
            st.ibFrom = 0;   // 다른 메뉴로 가면 맨 위부터
            closeInbox();
            // 닫기(history.back)가 끝난 뒤에 설정을 엶. 바로 열면 그 주소까지 같이 되돌아가 아무것도 안 열림
            if (b.dataset.view === 'set' && inboxOpen()) { window.addEventListener('popstate', () => openSettings(), { once: true }); return; }
        }
        if (b.dataset.view === 'set') { if (!$('app').classList.contains('settings-open')) openSettings(); else if (st.setTab) setBack(); return; }
        if ($('app').classList.contains('settings-open')) closeSettings();
        // 달력은 한 달 모양이라 기간으로 보던 중이면 그 기간 끝 달로
        if (b.dataset.view === 'cal' && st.mode === 'range') { st.view = 'cal'; window.scrollTo(0, 0); exitRange(); return; }
        if (st.view !== b.dataset.view) window.scrollTo(0, 0);
        st.view = b.dataset.view;
        st.dayFrom = null;
        renderViews();
    });

    function renderEntryHead() {
        const editing = st.editId != null, income = st.kind === 'income';
        $('entry').classList.toggle('editing', editing);
        $('entry').classList.toggle('income', income);
        $('kind-expense').classList.toggle('on', !income);
        $('kind-income').classList.toggle('on', income);
        $('kind-expense').setAttribute('aria-checked', String(!income));
        $('kind-income').setAttribute('aria-checked', String(income));
        $('entry-title').textContent = editing ? '기록 고치기' : income ? '수입 입력' : '지출 입력';
        $('edit-delete').hidden = !editing;
        $('inst-row').hidden = income;
        renderInstPer();
    }

    function chipHtml(c, extra) {
        return `<span class="dot" style="background:${c.color}"></span>${esc(c.name)}${extra || ''}`;
    }
    function renderCats() {
        const cats = kindCats();
        // 고른 분류 한 칸: 그림 · 이름 ⌄ (없으면 '골라 주세요'), 목록은 st.catOpen일 때만
        const cur = cats.find(c => c.id === selected());
        $('cat-pick').innerHTML = cur ? `${catIcon(cur)}<span class="cn" style="color:${chipFg(cur.color)}">${esc(cur.name)}</span><span class="chev" aria-hidden="true">⌄</span>`
            : `<span class="cn none">${st.kind === 'income' ? '수입 종류를 골라 주세요' : '분류를 골라 주세요'}</span><span class="chev" aria-hidden="true">⌄</span>`;
        $('cat-pick').style.background = cur ? chipBg(cur.color) : '';
        $('cat-pick').classList.toggle('open', !!st.catOpen);
        $('cat-pick').setAttribute('aria-expanded', String(!!st.catOpen));
        $('cat-list').hidden = !st.catOpen;
        $('cats').innerHTML = cats.map(c => `<span class="chip${c.id === selected() ? ' on' : ''}" data-cat="${c.id}" role="button" tabindex="0"
                style="color:${chipFg(c.color)}">${catIcon(c)}<span class="cn">${esc(c.name)}</span></span>`).join('')
            + '<span class="chip add" id="cat-add" role="button" tabindex="0"><span class="ci">＋</span><span class="cn">추가</span></span>';
        if (st.me) renderCatAdmin();
    }
    function palHtml(current, attr) {
        const cur = (current || '').toUpperCase();
        return PRESET.map(h => `<button type="button" class="sw${cur === h ? ' on' : ''}" ${attr}="${h}" style="background:${h}" aria-label="${h}">${cur === h ? '✓' : ''}</button>`).join('');
    }
    function iconsHtml(current, attr) {
        return ICONS.map(i => `<button type="button" class="ic${current === i ? ' on' : ''}" ${attr}="${i}" aria-label="${i}">${i}</button>`).join('');
    }

    function renderAddBox() {
        $('add-pal').innerHTML = palHtml(st.addColor, 'data-add-color');
        $('add-icons').innerHTML = iconsHtml(st.addIcon, 'data-add-icon');
        const name = $('new-name').value.trim() || '새 소비형태';
        const pv = $('new-preview');
        if (st.addColor) {
            pv.setAttribute('style', `background:${chipBg(st.addColor)};color:${chipFg(st.addColor)};cursor:default`);
            pv.innerHTML = chipHtml({ name, color: st.addColor });
        } else {
            pv.setAttribute('style', 'border:1px dashed #B6BBC4;color:#69717E;cursor:default');
            pv.textContent = name;
        }
    }

    function renderFilter() {
        $('type-seg').querySelectorAll('[data-type]').forEach(b => b.classList.toggle('on', b.dataset.type === st.type));
        $('ana-seg').querySelectorAll('[data-ana]').forEach(b => b.classList.toggle('on', b.dataset.ana === st.ana));
        const d = st.day;
        // 기간: 월별 '2026년 11월', 일별(달력에서 날짜를 누름) '11월 23일 (일)' — 누르면 이 달 전체로
        $('period').textContent = st.mode === 'range' ? rangeText(st.range) : st.mode === 'day'
            ? `${d.getMonth() + 1}월 ${d.getDate()}일 (${'일월화수목금토'[d.getDay()]})`
            : `${d.getFullYear()}년 ${d.getMonth() + 1}월`;
        $('period').classList.toggle('day', st.mode === 'day');
        $('period').classList.toggle('range', st.mode === 'range');
        $('range-x').hidden = st.mode !== 'range';
        const members = st.data.members;
        if (st.who && !members.some(m => m.id === st.who)) st.who = 0;
        $('inst-split').hidden = !(st.data.has_installments || st.split);
        $('inst-split').classList.toggle('on', st.split);
        $('inst-split').setAttribute('aria-pressed', String(st.split));
        $('people').innerHTML = `<button type="button" class="pp all${!st.who ? ' on' : ''}" data-who="0">전체</button>`
            + members.map(m => `<button type="button" class="pp${st.who === m.id ? ' on' : ''}" data-who="${m.id}">${esc(m.name)}</button>`).join('');
    }

    function renderSummary() {
        const scope = scoped(), list = shown();
        const sumOf = kind => scope.filter(e => kindOf(e) === kind).reduce((t, e) => t + e.amount, 0);
        const inSum = sumOf('income'), exSum = sumOf('expense'), left = inSum - exSum;
        const whoName = st.who ? nameOf(st.who) : '';
        const when = st.mode === 'range' ? '이 기간' : st.mode === 'day' ? '이날' : ym(st.day) === ym(new Date()) ? '이번 달' : `${st.day.getMonth() + 1}월`;
        // 총합(수입 − 지출)을 크게: 남으면 파랑 +, 모자라면 빨강(기호 없이), 0원이면 검정
        $('m-label').textContent = `${when} 총합${whoName ? ` · ${whoName}` : ''}`;
        $('m-total').innerHTML = signed(left);
        $('m-ex').textContent = won(exSum);
        $('m-in').textContent = `${inSum ? '+' : ''}${won(inSum)}`;
        // 수입 대비 지출 막대 (수입이 없으면 지출이 있을 때 가득)
        $('m-bar').style.width = `${inSum ? Math.min(100, Math.round(exSum / inSum * 100)) : exSum ? 100 : 0}%`;
        // 지난달과 비교 (달로 볼 때만): 지출 합계 차이
        const prev = prevScope();
        $('m-cmp').hidden = !prev;
        if (prev) {
            const d = exSum - prev.filter(e => kindOf(e) === 'expense').reduce((t, e) => t + e.amount, 0);
            const than = prev.sameDay ? `지난달 ${prev.sameDay}일까지보다` : '지난달보다';
            $('m-cmp').innerHTML = !d ? `<b class="cmp-eq">${than} 같아요</b>`
                : `<b class="${d > 0 ? 'cmp-up' : 'cmp-dn'}">${d > 0 ? '▲' : '▼'} ${won(Math.abs(d))}</b> ${than} ${d > 0 ? '더 썼어요' : '덜 썼어요'}`;
        }
        // 분석: 고른 쪽(지출·수입)의 분류별 합계 (지난달 그 분류와 차이·눈금)
        const sums = new Map(), prevSums = new Map();
        scope.filter(e => kindOf(e) === st.ana).forEach(e => sums.set(e.category_id, (sums.get(e.category_id) || 0) + e.amount));
        if (prev) prev.filter(e => kindOf(e) === st.ana).forEach(e => prevSums.set(e.category_id, (prevSums.get(e.category_id) || 0) + e.amount));
        const parts = [...sums.entries()].sort((a, b) => b[1] - a[1]);
        const total = parts.reduce((t, p) => t + p[1], 0);
        renderDonut(parts, total, whoName ? `${whoName} ${st.ana === 'income' ? '수입' : '지출'}` : st.ana === 'income' ? '수입' : '지출');
        const income = st.ana === 'income';
        const diffOf = id => {
            if (!prev) return '';
            const p = prevSums.get(id) || 0, d = sums.get(id) - p;
            if (!p) return '<span class="d cmp-new" title="지난달엔 없던 분류" aria-label="새로">N</span>';
            if (Math.abs(d) < Math.max(1000, p * 0.05)) return '<span class="d cmp-eq">비슷</span>';
            // 지출은 더 쓰면 빨강, 수입은 더 들어오면 초록
            return `<span class="d ${(d > 0) !== income ? 'cmp-up' : 'cmp-dn'}">${d > 0 ? '▲' : '▼'}${shortWon(Math.abs(d))}</span>`;
        };
        $('legend').innerHTML = parts.length ? parts.map(([id, v]) => {
            const c = catOf(id), pct = Math.round(v / total * 100), p = prevSums.get(id) || 0;
            const tick = prev && p ? `<u style="left:${Math.min(100, p / total * 100).toFixed(1)}%" title="지난달 ${won(p)}"></u>` : '';
            return `<div class="lg${st.cdFor != null && st.cdFor !== id ? ' dim' : ''}" data-cd="${id}" role="button" tabindex="0" aria-label="${esc(c.name)} 상세"><div class="lg-top">${catIcon(c)}<span class="n">${esc(c.name)}</span>${diffOf(id)}
                <span class="p">${pct}%</span><span class="w">${won(v)}</span></div><div class="lg-bar"><i style="width:${pct}%;background:${c.color}"></i>${tick}</div></div>`;
        }).join('') + (prev ? `<p class="lg-note">눈금 = 지난달${prev.sameDay ? ` ${prev.sameDay}일까지` : ''} 그 분류 · ▲ 늘어남 ▼ 줄어듦 · <span class="cmp-new">N</span> 지난달엔 없던 분류</p>` : '')
            : `<p class="empty">${st.ana === 'income' ? '수입' : '지출'} 기록이 없어요</p>`;
        renderList(list);
    }

    // 비교할 지난달 기록 (사람 거르기를 따름). 이번 달을 보는 중이면 지난달도 오늘 날짜까지만(sameDay), 일별로 볼 때는 비교 안 함(null)
    function prevScope() {
        const p = st.data.prev;
        if (st.mode !== 'month' || !p || p.month === ym(st.day)) return null;
        const now = new Date(), current = ym(st.day) === ym(now);
        const list = p.entries.filter(e => (!st.who || e.user_id === st.who) && (!current || +e.used_on.slice(8) <= now.getDate()));
        list.sameDay = current ? now.getDate() : 0;
        return list;
    }

    function renderDonut(parts, total, whoName) {
        const R = 70, r = 44, cx = 85, cy = 85;
        let svg = '';
        if (!total) svg = `<circle cx="85" cy="85" r="57" fill="none" stroke="var(--border)" stroke-width="26"/>`;
        else if (parts.length === 1) svg = `<circle cx="85" cy="85" r="57" fill="none" stroke="${catOf(parts[0][0]).color}" stroke-width="26"/>`;
        else {
            let a0 = -Math.PI / 2;
            const p = (g, rad) => [cx + rad * Math.cos(g), cy + rad * Math.sin(g)];
            parts.forEach(([id, v]) => {
                const a1 = a0 + v / total * Math.PI * 2, big = a1 - a0 > Math.PI ? 1 : 0;
                const [x1, y1] = p(a0, R), [x2, y2] = p(a1, R), [x3, y3] = p(a1, r), [x4, y4] = p(a0, r);
                svg += `<path d="M${x1} ${y1}A${R} ${R} 0 ${big} 1 ${x2} ${y2}L${x3} ${y3}A${r} ${r} 0 ${big} 0 ${x4} ${y4}Z" fill="${catOf(id).color}" stroke="var(--surface)" stroke-width="2"${st.cdFor != null && st.cdFor !== id ? ' class="dim"' : ''}><title>${esc(catOf(id).name)} ${won(v)}</title></path>`;
                a0 = a1;
            });
        }
        svg += `<text x="85" y="80" text-anchor="middle" font-size="12" fill="${tint.both('#5F6673', '#9BA3B0')}">${esc(whoName || '모두')}</text>
            <text x="85" y="101" text-anchor="middle" font-size="15" font-weight="700" fill="var(--text)">${won(total)}</text>`;
        $('donut').innerHTML = svg;
    }

    // 합계 금액: 남으면 파랑 +, 모자라면 빨강(가계부 숫자엔 − 기호를 쓰지 않음, 색으로만), 0이면 검정
    const signed = n => `<span class="${n < 0 ? 'minus' : n > 0 ? 'plus' : ''}">${n > 0 ? '+' : ''}${won(Math.abs(n))}</span>`;
    // 이름: 작은 사람 색 동그라미 첫 글자 + 이름 (기록 줄 아래쪽 작은 줄)
    function whoTag(id) {
        return `<span class="who-tag">${avatarOf(id, nameOf(id))}${esc(nameOf(id))}</span>`;
    }

    // ==========================================
    // 합계: 일별(이 달 달력)·월별(올해 달마다). 사람 거르기를 따름
    // ==========================================
    const shortWon = n => n >= 10000 ? `${(Math.round(n / 1000) / 10).toLocaleString('ko-KR')}만` : Math.round(n).toLocaleString('ko-KR');
    // 달력 칸(휴대폰은 폭 33px쯤)에 들어가게 짧게: 100만 원부터 소수점 없이, 1억부터 억
    const calWon = n => n >= 99995000 ? `${(Math.round(n / 1e7) / 10).toLocaleString('ko-KR')}억` : n >= 1000000 ? `${Math.round(n / 10000)}만` : shortWon(n);
    // 그래도 안 들어가는 금액(휴대폰 글자를 크게 쓰거나 아주 큰 돈)은 '…'로 자르지 않고 들어갈 만큼만 작게 (CSS의 --k). 달력은 칸마다, 월별 표는 모두 같은 크기로
    function fitAmounts() {
        const ratio = e => {
            const r = document.createRange(), c = getComputedStyle(e);
            r.selectNodeContents(e);
            return (e.getBoundingClientRect().width - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) - 0.2) / (r.getBoundingClientRect().width || 1);
        };
        const fit = (box, cells) => {
            box.style.removeProperty('--k');
            const k = Math.min(1, ...cells.map(ratio));
            if (k < 1) box.style.setProperty('--k', k.toFixed(3));
        };
        if ($('cal').offsetWidth) $('cal').querySelectorAll('.v').forEach(v => fit(v, [v]));
        if ($('mtable').offsetWidth) fit($('mtable').parentElement, [...$('mtable').querySelectorAll('td')]);
    }
    window.addEventListener('resize', fitAmounts);
    function renderTotals() {
        $('tot-seg').querySelectorAll('[data-tot]').forEach(b => b.classList.toggle('on', b.dataset.tot === st.totView));
        $('tot-day').hidden = st.totView !== 'day';
        $('tot-month').hidden = st.totView !== 'month';
        $('year-nav').hidden = st.totView !== 'month';
        if (st.totView === 'day') renderCalendar(); else renderYear();
    }
    function renderCalendar() {
        const y = st.day.getFullYear(), m = st.day.getMonth();
        const first = new Date(y, m, 1).getDay(), days = new Date(y, m + 1, 0).getDate();
        const sums = {};
        st.data.entries.filter(e => !st.who || e.user_id === st.who).forEach(e => {
            const s = sums[e.used_on] || (sums[e.used_on] = { in: 0, ex: 0 });
            s[kindOf(e) === 'income' ? 'in' : 'ex'] += e.amount;
        });
        const maxEx = Math.max(1, ...Object.values(sums).map(s => s.ex));
        const today = ymd(new Date()), selected = st.mode === 'day' ? ymd(st.day) : '';
        let html = '일월화수목금토'.split('').map((w, i) => `<span class="wk${i ? '' : ' sun'}">${w}</span>`).join('');
        for (let i = 0; i < first; i++) html += '<span class="dc blank"></span>';
        for (let d = 1; d <= days; d++) {
            const key = `${y}-${pad(m + 1)}-${pad(d)}`, s = sums[key] || { in: 0, ex: 0 };
            const cls = ['dc', s.in || s.ex ? '' : 'none', key === today ? 'today' : '', key === selected ? 'sel' : ''].filter(Boolean).join(' ');
            html += `<button type="button" class="${cls}" data-day="${key}" title="${m + 1}월 ${d}일${s.in ? ` 수입 ${won(s.in)}` : ''}${s.ex ? ` 지출 ${won(s.ex)}` : ''}">
                <span class="n">${d}</span>${s.in ? `<span class="v plus">${calWon(s.in)}</span>` : ''}${s.ex ? `<span class="v minus">${calWon(s.ex)}</span>` : ''}
                ${s.ex ? `<span class="heat" style="width:${Math.max(12, Math.round(s.ex / maxEx * 100))}%"></span>` : ''}</button>`;
        }
        $('cal').innerHTML = html;
        fitAmounts();
    }
    async function loadYear() {
        const year = st.year;
        const split = st.split;
        const { status, data } = await get(`/api/ledger/year?year=${year}${split ? '&split=1' : ''}`);
        if (status !== 200 || year !== st.year || split !== st.split) return;
        st.yearData = data;
        if (st.totView === 'month') renderYear();
    }
    function renderYear() {
        $('y-label').textContent = `${st.year}년`;
        const yd = st.yearData && st.yearData.year === st.year ? st.yearData : null;
        const months = Array.from({ length: 12 }, () => ({ in: 0, ex: 0 }));
        if (yd) yd.totals.filter(t => !st.who || t.user_id === st.who).forEach(t => {
            months[+t.month.slice(5, 7) - 1][t.kind === 'income' ? 'in' : 'ex'] += t.total;
        });
        const yIn = months.reduce((s, x) => s + x.in, 0), yEx = months.reduce((s, x) => s + x.ex, 0);
        const yl = st.year === new Date().getFullYear() ? '올해' : `${st.year}년`;
        document.querySelectorAll('#tot-month .yl').forEach(e => { e.textContent = `${yl} `; });
        $('y-who').textContent = st.who ? ` · ${nameOf(st.who)}` : '';
        $('y-in').textContent = `+${won(yIn)}`;
        $('y-ex').textContent = won(yEx);
        $('y-net').innerHTML = signed(yIn - yEx);
        const curM = st.day.getFullYear() === st.year ? st.day.getMonth() : -1;
        const max = Math.max(1, ...months.map(x => Math.max(x.in, x.ex)));
        const W = 360, H = 148, gw = W / 12;
        let svg = '';
        months.forEach((x, i) => {
            const gx = i * gw, hi = x.in / max * (H - 8), he = x.ex / max * (H - 8);
            if (i === curM) svg += `<rect x="${gx + 1}" y="0" width="${gw - 2}" height="${H + 4}" rx="4" fill="${tint.both('#FAEEDA', '#33291A')}"/>`;
            svg += `<g data-month="${i + 1}"><rect x="${gx}" y="0" width="${gw}" height="${H + 26}" fill="transparent"/>`
                + (x.in ? `<rect x="${gx + gw * 0.18}" y="${H - hi}" width="${gw * 0.3}" height="${hi}" rx="2" fill="#378ADD"><title>${i + 1}월 수입 ${won(x.in)}</title></rect>` : '')
                + (x.ex ? `<rect x="${gx + gw * 0.52}" y="${H - he}" width="${gw * 0.3}" height="${he}" rx="2" fill="#D85A30"><title>${i + 1}월 지출 ${won(x.ex)}</title></rect>` : '')
                + `<text x="${gx + gw / 2}" y="${H + 18}" text-anchor="middle" font-size="11" fill="${i === curM ? 'var(--text)' : tint.both('#5F6673', '#9BA3B0')}" font-weight="${i === curM ? 700 : 400}">${i + 1}월</text></g>`;
        });
        $('mbars').innerHTML = svg;
        // 휴대폰에서는 '원'(.w)을 숨김: 네 칸에 큰 금액이 다 들어가게
        const cell = (amount, cls) => `<td class="${cls}">${amount.replace('원', '<i class="w">원</i>')}</td>`;
        const cells = (a, b) => cell(`+${won(a)}`, 'plus') + cell(won(b), 'minus') + cell(signed(a - b), '');
        let rows = '';
        months.forEach((x, i) => {
            if (!x.in && !x.ex) return;
            rows += `<tr class="row${i === curM ? ' cur' : ''}" data-month="${i + 1}"><td>${i + 1}월</td>${cells(x.in, x.ex)}</tr>`;
        });
        rows += `<tr class="sum"><td>${yl}</td>${cells(yIn, yEx)}</tr>`;
        $('mtable').innerHTML = yd ? rows : '<tr><td colspan="4" class="hint">불러오는 중</td></tr>';
        fitAmounts();
    }
    $('tot-seg').addEventListener('click', e => {
        const b = e.target.closest('[data-tot]');
        if (!b || b.dataset.tot === st.totView) return;
        st.totView = b.dataset.tot;
        if (st.totView === 'month') { st.year = st.day.getFullYear(); loadYear(); }
        renderTotals();
    });
    $('y-prev').addEventListener('click', () => { st.year--; st.yearData = null; renderYear(); loadYear(); });
    $('y-next').addEventListener('click', () => { st.year++; st.yearData = null; renderYear(); loadYear(); });
    // 달력의 날짜: 그날 기록만 (다시 누르면 이 달 전체)
    $('cal').addEventListener('click', e => {
        const b = e.target.closest('[data-day]');
        if (!b) return;
        if (st.mode === 'day' && ymd(st.day) === b.dataset.day) { st.mode = 'month'; }
        else { st.mode = 'day'; const [y, m, d] = b.dataset.day.split('-').map(Number); st.day = new Date(y, m - 1, d); }
        // 앱의 뒤로가기로 돌아올 곳 (달력 탭·그 스크롤 위치)
        if (st.view !== 'list') st.dayFrom = { view: st.view, y: window.scrollY };
        st.view = 'list';   // 그날 내역이 보이게
        render();
    });
    // 월별의 달: 그 달을 월별로 보고 합계는 그 달 달력으로
    function openMonth(month) {
        const before = ym(st.day);
        st.day = new Date(st.year, month - 1, 1);
        st.mode = 'month';
        st.totView = 'day';
        if (ym(st.day) !== before) load(); else render();
    }
    $('mbars').addEventListener('click', e => { const g = e.target.closest('[data-month]'); if (g) openMonth(Number(g.dataset.month)); });
    $('mtable').addEventListener('click', e => { const r = e.target.closest('[data-month]'); if (r) openMonth(Number(r.dataset.month)); });

    function canEdit(e) { return st.me && (st.me.admin || e.user_id === st.me.id); }
    // 내역: 날짜별 묶음 ('24일 월요일' + 그날 합계). 한 줄은 분류 아이콘 · 메모(없으면 분류) · '분류 · 사람' · 금액,
    // 칸 바탕은 쓴 사람의 색. 내 기록은 누르면 고치기, 휴대폰에서 왼쪽으로 밀면 '지우기'
    function renderList(list) {
        if (!list.length) { $('list').innerHTML = '<p class="empty">기록이 없어요</p>'; return; }
        const days = [...new Set(list.map(e => e.used_on))];
        $('list').innerHTML = days.map(day => {
            const items = list.filter(e => e.used_on === day);
            const net = items.reduce((t, e) => t + (kindOf(e) === 'income' ? e.amount : -e.amount), 0);
            const [y, m, dd] = day.split('-').map(Number);
            // 기간으로 볼 때는 여러 달이라 '11월 28일', 해가 다르면 '2025년 12월 31일'
            const md = st.mode !== 'range' ? '' : `${y !== new Date().getFullYear() ? `${y}년 ` : ''}${m}월 `;
            const head = `<div class="dayh"><b>${md}${dd}일 ${'일월화수목금토'[new Date(y, m - 1, dd).getDay()]}요일</b><span class="net">${signed(net)}</span></div>`;
            return head + items.map(e => rowHtml(e)).join('');
        }).join('');
    }
    // 기록 한 줄 (내역·찾기 결과). mark: 찾은 글자를 노랗게, dated: 둘째 줄 앞에 날짜
    function rowHtml(e, mark, dated) {
        const c = catOf(e.category_id), mine = canEdit(e), income = c.kind === 'income';
        const hl = s => mark ? markText(s, mark) : esc(s);
        const day = dated ? `<span class="cat">${+e.used_on.slice(5, 7)}/${+e.used_on.slice(8)}</span><span class="sep">·</span>` : '';
        return `<div class="sw-row">
            <div class="it u${mine ? ' mine' : ''}${st.editId === e.id ? ' editing' : ''}" data-entry="${e.id}" style="${userTint(e.user_id)}"${mine ? ' role="button" tabindex="0"' : ''}>
            ${catIcon(c)}<span class="txt"><span class="memo${e.memo ? '' : ' no-memo'}">${hl(e.memo || c.name)}</span>
            <span class="line2">${day}${e.recurring_id ? '<span class="rp-mark" title="매달 반복">🔁</span>' : ''}${instMark(e)}<span class="cat">${hl(c.name)}</span><span class="sep">·</span>${whoTag(e.user_id)}</span></span>
            ${thumbHtml(e)}<span class="amt ${income ? 'plus' : 'minus'}">${income ? '+' : ''}${won(e.amount)}</span></div></div>`;
    }
    // 할부 표시: 나눠 보기면 몇 번째 몫인지 ('할부 2/3', 누르면 전체 금액 기록을 고침), 아니면 '3개월 할부'
    function instMark(e) {
        if (e.inst) return `<span class="inst-mark" title="${won(e.inst.amount)} ${e.inst.of}개월 할부 (${md(e.inst.used_on)} 결제)">할부 ${e.inst.no}/${e.inst.of}</span>`;
        return e.installments > 1 ? `<span class="inst-mark" title="결제한 달에 전체 금액">${e.installments}개월 할부</span>` : '';
    }
    // 사진이 있는 기록: 첫 사진 썸네일 (+남은 장 수). 누르면 크게 보기
    const photoUrl = (id, thumb) => `/api/ledger/photo/${id}${thumb ? '_t' : ''}.jpg`;
    function thumbHtml(e) {
        const ps = e.photos || [];
        if (!ps.length) return '';
        return `<button type="button" class="ph-th" data-view="${e.id}" aria-label="사진 ${ps.length}장 보기"><img src="${photoUrl(ps[0], true)}" alt="" loading="lazy">${ps.length > 1 ? `<b>+${ps.length - 1}</b>` : ''}</button>`;
    }
    // 찾은 글자를 노랗게 (띄어쓰기·대소문자 무시하고 맞춘 자리)
    function markText(s, q) {
        const key = q.replace(/\s+/g, '').toLowerCase();
        if (!key) return esc(s);
        const chars = [...s], flat = [], pos = [];
        chars.forEach((ch, i) => { if (!/\s/.test(ch)) { flat.push(ch.toLowerCase()); pos.push(i); } });
        const at = flat.join('').indexOf(key);
        if (at < 0) return esc(s);
        const a = pos[at], b = pos[at + [...key].length - 1] + 1;
        return esc(chars.slice(0, a).join('')) + `<mark>${esc(chars.slice(a, b).join(''))}</mark>` + esc(chars.slice(b).join(''));
    }

    // ==========================================
    // 모든 달에서 찾기: 치는 대로 잠깐 기다렸다가 서버에서 (메모·분류 이름·금액). 달마다 묶어 건수·합계
    // ==========================================
    function openSearch(on) {
        st.search = on ? (st.search || { q: '', entries: [], more: false }) : null;
        $('app').classList.toggle('searching', on);
        $('search-sec').hidden = !on;
        if (on) { window.scrollTo(0, 0); $('search-q').focus(); renderSearch(); }
        else { $('search-q').value = ''; render(); }
    }
    async function runSearch() {
        if (!st.search) return;
        const q = $('search-q').value.trim();
        if (!q) { st.search = { q: '', entries: [], more: false }; renderSearch(); return; }
        const seq = (st.searchSeq = (st.searchSeq || 0) + 1);
        const { status, data } = await get(`/api/ledger/search?q=${encodeURIComponent(q)}`);
        if (seq !== st.searchSeq || !st.search) return;   // 그 사이 더 쳤거나 닫음
        if (status === 401) { showAuth('login'); return; }
        if (status !== 200) { $('search-sum').textContent = '찾지 못했어요. 잠시 뒤 다시 해 주세요.'; return; }
        st.search = data;
        renderSearch();
    }
    function renderSearch() {
        const s = st.search;
        if (!s) return;
        if (!s.q) { $('search-sum').textContent = '모든 달의 기록에서 메모·가게·분류 이름·금액으로 찾아요.'; $('search-list').innerHTML = ''; return; }
        const list = s.entries;
        if (!list.length) { $('search-sum').textContent = ''; $('search-list').innerHTML = `<p class="empty">'${esc(s.q)}'에 맞는 기록이 없어요</p>`; return; }
        const sum = kind => list.filter(e => kindOf(e) === kind).reduce((t, e) => t + e.amount, 0);
        const ex = sum('expense'), inc = sum('income');
        const months = [...new Set(list.map(e => e.used_on.slice(0, 7)))];
        const thisYear = String(new Date().getFullYear());
        const monthName = m => `${m.slice(0, 4) === thisYear ? '' : `${m.slice(0, 4)}년 `}${+m.slice(5)}월`;
        const span = months.length > 1 ? ` · ${monthName(months[months.length - 1])}~${monthName(months[0])}` : '';
        $('search-sum').textContent = `${list.length}건${s.more ? '+ (최근 것만)' : ''}${ex ? ` · 지출 ${won(ex)}` : ''}${inc ? ` · 수입 ${won(inc)}` : ''}${span}`;
        $('search-list').innerHTML = months.map(m => {
            const items = list.filter(e => e.used_on.startsWith(m));
            const net = items.reduce((t, e) => t + (kindOf(e) === 'income' ? e.amount : -e.amount), 0);
            const [y, mo] = m.split('-').map(Number);
            return `<div class="mh"><b>${y === new Date().getFullYear() ? '' : `${y}년 `}${mo}월</b><span class="net">${signed(net)}</span></div>`
                + items.map(e => rowHtml(e, s.q, true)).join('');
        }).join('');
    }
    $('search-open').addEventListener('click', () => openSearch(true));
    $('search-close').addEventListener('click', () => openSearch(false));
    let searchWait = 0;
    $('search-q').addEventListener('input', () => { clearTimeout(searchWait); searchWait = setTimeout(runSearch, 250); });
    $('search-q').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); clearTimeout(searchWait); runSearch(); $('search-q').blur(); } });
    $('search-list').addEventListener('click', e => {
        const view = e.target.closest('[data-view]');
        if (view) { const x = st.search && st.search.entries.find(y => y.id === Number(view.dataset.view)); if (x) openViewer(x.photos.map(id => photoUrl(id)), 0); return; }
        const b = e.target.closest('[data-entry]');
        const entry = b && st.search && st.search.entries.find(x => x.id === Number(b.dataset.entry));
        if (entry && canEdit(entry)) startEdit(entry);
    });
    $('search-list').addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.it.mine')) { e.preventDefault(); e.target.click(); } });

    // 홈 탭 '최근 기록'에서 눌러 옴 (/ledger/?entry=id&day=YYYY-MM-DD): 그 달로 가서 내 기록이면 고치기, 아니면 그 줄을 반짝
    const opening = (() => {
        const q = new URLSearchParams(location.search), id = Number(q.get('entry')), day = q.get('day') || '';
        if (!id) return null;
        history.replaceState(history.state, '', location.pathname + location.hash);
        return /^\d{4}-\d{2}-\d{2}$/.test(day) ? { id, day } : { id, day: '' };
    })();
    if (opening && opening.day) { const [y, m, d] = opening.day.split('-').map(Number); st.day = new Date(y, m - 1, d); st.mode = 'month'; }
    function openPending() {
        if (!opening || opening.done) return;
        opening.done = true;
        const entry = st.data.entries.find(x => x.id === opening.id);
        if (!entry) return;
        st.view = 'list';
        st.type = 'all';
        st.who = 0;
        render();
        if (canEdit(entry)) { startEdit(entry); return; }
        const row = $('list').querySelector(`[data-entry="${entry.id}"]`);
        if (row) { row.scrollIntoView({ block: 'center' }); row.classList.add('flash'); }
    }

    // ==========================================
    // 입력·고치기
    // ==========================================
    function amountValue() { return parseInt(($('amount').value || '').replace(/[^0-9]/g, ''), 10) || 0; }
    if (touch) { $('amount').readOnly = true; $('amount').setAttribute('inputmode', 'none'); }
    function openEntry() {
        $('sheet-wrap').hidden = false;
        document.documentElement.classList.add('sheet-open');
        if (!touch) setTimeout(() => $('amount').focus(), 30);
    }
    function closeEntry() {
        $('sheet-wrap').hidden = true;
        st.catOpen = false;
        document.documentElement.classList.remove('sheet-open');
        $('memo-dd').hidden = true;
        $('addbox').hidden = true;
        if (st.editId != null) { clearForm(); setUsedOn(ymd(new Date())); }
        render();
    }
    $('fab').addEventListener('click', () => {
        if (st.editId != null) { clearForm(); setUsedOn(ymd(new Date())); }
        render();
        openEntry();
    });
    $('entry-close').addEventListener('click', closeEntry);
    $('sheet-wrap').addEventListener('click', e => { if (e.target === $('sheet-wrap')) closeEntry(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && $('pv').hidden && !$('sheet-wrap').hidden && $('memo-dd').hidden) closeEntry(); });
    $('keypad').addEventListener('click', e => {
        const b = e.target.closest('[data-key]');
        if (!b) return;
        let v = $('amount').value.replace(/[^0-9]/g, '');
        v = b.dataset.key === 'back' ? v.slice(0, -1) : (v + b.dataset.key).replace(/^0+/, '');
        $('amount').value = v;
        $('amount').dispatchEvent(new Event('input', { bubbles: true }));
    });
    $('amount').addEventListener('input', () => {
        $('entry-msg').textContent = '';
        const v = $('amount').value.replace(/[^0-9]/g, '').slice(0, 10);
        $('amount').value = v ? Number(v).toLocaleString('ko-KR') : '';
    });

    function clearForm() {
        st.editId = null;
        $('amount').value = '';
        $('memo').value = '';
        $('entry-msg').textContent = '';
        setPhotos([]);
        st.histFor = null;
        $('hist').hidden = true;
        $('ntc').hidden = true;
        showHist(false);
        showNtc(false);
        resetRepeat(null);
        $('inst').value = '1';
        renderInstPer();
    }

    $('save').addEventListener('click', async () => {
        const amount = amountValue();
        if (!amount) { $('entry-msg').textContent = '금액을 넣어 주세요.'; $('amount').focus(); return; }
        if (selected() == null) { $('entry-msg').textContent = st.kind === 'income' ? '수입 종류를 골라 주세요.' : '소비형태를 골라 주세요.'; st.catOpen = true; renderCats(); return; }
        const body = { amount, used_on: $('used-on').value || ymd(new Date()), category_id: selected(), memo: $('memo').value.trim(),
            installments: st.kind === 'expense' ? Number($('inst').value) || 1 : 1 };
        const editing = st.editId != null;
        if (!$('rp-new').hidden && $('rp-check').checked) Object.assign(body, { repeat_day: Number($('rp-day').value), repeat_at: $('rp-at').value, repeat_skip: $('rp-skip').checked });
        // 금액·날(매월 N일)·메모가 같은 반복 결제가 이미 있으면 새로 만들기 전에 물음 (같은 기록을 두 번 넣어 반복이 둘 생기는 것을 막음)
        if (body.repeat_day != null) {
            const dup = ((st.data && st.data.recurring) || []).find(r => r.amount === body.amount && r.day === body.repeat_day && (r.memo || '') === body.memo);
            if (dup) {
                const r = await ask({
                    title: '같은 반복 결제가 이미 있어요',
                    entry: `<b>${esc(dup.memo || catOf(dup.category_id).name)} · 매달 ${dup.day}일</b><span class="rp">🔁</span>`
                        + `<br><span class="sub">${esc(catOf(dup.category_id).name)} · ${won(dup.amount)} · ${dup.paused ? '멈춤' : `다음 ${md(dup.pay_on)}`}</span>`,
                    hint: '기록만 넣고 반복은 새로 만들지 않을까요?', note: true, no: '반복도 만들기', yes: '기록만 넣기',
                });
                if (!r) return;
                if (r.btn === 'yes') delete body.repeat_day;
            }
        }
        // 반복이 넣은 기록: 금액·분류·메모를 바꿨고 '다음 달부터도'면 반복도 같이 (날짜만 바꾼 것은 그 달만)
        const o = st.rpOrig;
        if (editing && !$('rp-linked').hidden && $('rp-future').checked && o
            && (o.amount !== body.amount || o.category_id !== body.category_id || (o.memo || '') !== body.memo)) body.apply_future = true;
        $('save').disabled = true;
        const { status, data } = await post('/api/ledger/entry', editing ? { action: 'edit', id: st.editId, ...body } : { action: 'add', ...body });
        if (status !== 200) $('save').disabled = false;
        if (status === 401) { showAuth('login'); return; }
        if (status !== 200) { $('entry-msg').textContent = msgOf(data); return; }
        if (st.ph.busy) { $('save').textContent = '사진 준비 중…'; await st.ph.busy; }
        const failed = await savePhotos(editing ? st.editId : data.id);
        $('save').disabled = false;
        $('save').textContent = '저장';
        if (failed) window.alert(`기록은 저장했지만 ${failed}`);
        clearForm();
        closeEntry();
        await load();
    });
    $('amount').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); $('save').click(); } });

    function startEdit(entry) {
        // 할부를 나눠 본 줄이면 원래 기록(전체 금액·결제한 날)을 고침
        if (entry.inst) entry = { ...entry, amount: entry.inst.amount, used_on: entry.inst.used_on };
        st.editId = entry.id;
        st.kind = kindOf(entry);
        st.sels[st.kind] = entry.category_id;
        $('addbox').hidden = true;
        $('amount').value = entry.amount.toLocaleString('ko-KR');
        setUsedOn(entry.used_on);
        $('memo').value = entry.memo || '';
        $('entry-msg').textContent = '';
        setPhotos((entry.photos || []).map(id => ({ id })));
        resetRepeat(entry);
        setInst(entry.installments || 1);
        loadHistory(entry.id);
        render();
        openEntry();
    }

    // ---------- 할부: 일시불·2~36개월, 고르면 옆에 한 달 몫 ('월 33,334원~', 나머지는 첫 달)
    $('inst').innerHTML = '<option value="1">일시불</option>' + Array.from({ length: 35 }, (_, i) => `<option value="${i + 2}">${i + 2}개월</option>`).join('');
    function setInst(n) { $('inst').value = String(n); renderInstPer(); }
    function renderInstPer() {
        const n = Number($('inst').value) || 1, amount = amountValue();
        $('inst-row').classList.toggle('on', n > 1);
        $('inst-per').textContent = n > 1 && amount ? `월 ${won(amount - Math.floor(amount / n) * (n - 1))}${amount % n ? `, 다음 달부터 ${won(Math.floor(amount / n))}` : ''}` : '';
    }
    $('inst').addEventListener('change', renderInstPer);
    $('amount').addEventListener('input', renderInstPer);
    $('inst-split').addEventListener('click', () => {
        st.split = !st.split;
        storageSet('ledgerSplit', st.split ? '1' : '');
        renderFilter();
        load();
        if (st.yearData) loadYear();
    });

    // ---------- 매달 반복: 새 기록·반복이 아닌 기록은 '🔁 매달 반복' + 매월 며칠(처음엔 날짜 칸의 날) 몇 시 + '쉬는 날이면 다음 평일에'
    // (직접 고르기 전까지 지출은 켜고 수입은 끔), 반복 결제가 넣은 기록은 '매월 25일 09:00 반복 · 반복 결제 고치기 ›'와 '다음 달부터도 이 금액·분류·메모로'
    const RP_AT = '09:00';
    $('rp-day').innerHTML = Array.from({ length: 31 }, (_, i) => `<option value="${i + 1}">${i + 1}</option>`).join('');
    const usedDay = () => +(($('used-on').value || ymd(new Date())).slice(8)) || 1;
    function resetRepeat(entry) {
        const rec = entry && entry.recurring_id ? recOf(entry.recurring_id) : null;
        st.rpDayTouched = st.rpSkipTouched = false;
        $('rp-at').value = RP_AT;
        st.rpFor = rec ? rec.id : null;
        st.rpOrig = entry ? { amount: entry.amount, category_id: entry.category_id, memo: entry.memo || '' } : null;
        $('rp-check').checked = false;
        $('rp-day-wrap').hidden = $('rp-skip-row').hidden = true;
        $('rp-new').hidden = !!rec;
        $('rp-linked').hidden = !rec;
        $('rp-future').checked = true;
        if (rec) $('rp-linked-text').textContent = `🔁 매월 ${rec.day}일 ${rec.at} 반복${rec.paused ? ' (멈춤)' : ''}`;
    }
    function setRepeat(on) {
        $('rp-check').checked = on;
        $('rp-day-wrap').hidden = $('rp-skip-row').hidden = !on;
        if (on && !st.rpDayTouched) $('rp-day').value = String(usedDay());
        syncRepeatSkip();
    }
    function syncRepeatSkip() { if (!st.rpSkipTouched) $('rp-skip').checked = st.kind !== 'income'; }
    $('rp-skip').addEventListener('change', () => { st.rpSkipTouched = true; });
    $('rp-check').addEventListener('change', () => setRepeat($('rp-check').checked));
    $('rp-day').addEventListener('change', () => { st.rpDayTouched = true; });
    for (const ev of ['input', 'change']) $('used-on').addEventListener(ev, () => { if ($('rp-check').checked && !st.rpDayTouched) $('rp-day').value = String(usedDay()); });
    $('rp-open').addEventListener('click', () => {
        const id = st.rpFor;
        closeEntry();
        st.recOpen = id;
        openSettings('repeat');
        renderRecurring();
    });

    // 설정 > 반복 결제: 한 줄씩 (아이콘 · 메모 · '매월 1일 09:00 · 분류 · 사람(남의 것만) · 다음 1/4(월)'(쉬는 날을 건너 옮겨졌으면 진하게, 멈춘 것은 '멈춤') · 금액).
    // 만든 사람·관리자는 줄을 누르면 금액·날·시간·쉬는 날이면·분류·메모 고치기 · 멈추기/다시 시작 · 지우기
    const dayW = v => `${md(v)}(${'일월화수목금토'[parseYmd(v).getDay()]})`;
    function renderRecurring() {
        if (!st.data) return;
        const list = st.data.recurring || [];
        $('row-repeat').textContent = list.length || '';
        if (!list.some(r => r.id === st.recOpen)) st.recOpen = null;
        if (!list.length) { $('rec-list').innerHTML = `<p class="none">아직 없어요. 입력 창에서 '🔁 매달 반복'을 켜거나 아래 버튼으로 만들어요.</p>`; return; }
        $('rec-list').innerHTML = list.map(r => {
            const c = catOf(r.category_id), income = c.kind === 'income', mine = canEdit(r);
            const next = r.paused ? '<span class="rec-paused">멈춤</span>' : `<span class="rec-next${r.pay_on !== r.next_on ? ' moved' : ''}">다음 ${dayW(r.pay_on)}</span>`;
            const who = st.me && r.user_id === st.me.id ? '' : `${esc(nameOf(r.user_id))} · `;
            return `<div class="rec-row${r.paused ? ' paused' : ''}${st.recOpen === r.id ? ' open' : ''}" data-rec="${r.id}"${mine ? ' role="button" tabindex="0"' : ''}>
                ${catIcon(c)}<span class="n"><b>${esc(r.memo || c.name)}</b><small>매월 ${r.day}일 ${r.at} · ${esc(c.name)} · ${who}${next}</small></span>
                <span class="amt ${income ? 'plus' : 'minus'}">${income ? '+' : ''}${won(r.amount)}</span></div>`
                + (st.recOpen === r.id && mine ? recEditHtml(r) : '');
        }).join('');
        renderRecNext();
    }
    // 고치는 칸 그대로면 다음에 언제 나갈지: 다음에 넣을 달의 그날(그 달에 없으면 말일)이 쉬는 날이고 '다음 평일에'면 그 뒤 첫 평일 (서버 ledger._pay_day와 같게)
    function renderRecNext() {
        const box = $('rec-next'), r = recOf(st.recOpen), at = box && $('rec-at').value;
        if (!box) return;
        box.hidden = !r || !!r.paused || !at;
        if (box.hidden) return;
        const day = Number($('rec-day').value), skip = $('rec-skip').checked, hol = st.data.holidays || {};
        const [y, m, d] = r.next_on.split('-').map(Number);
        const on = new Date(y, m - 1, day === r.day ? d : Math.min(day, new Date(y, m, 0).getDate())), first = ymd(on);
        const off = () => on.getDay() % 6 === 0 || !!hol[ymd(on)];
        const why = skip && off() ? hol[first] || '주말' : '';
        while (skip && off()) on.setDate(on.getDate() + 1);
        const pay = ymd(on), now = new Date(), today = ymd(now);
        if (pay < today || (pay === today && at <= `${pad(now.getHours())}:${pad(now.getMinutes())}`)) {
            box.innerHTML = `저장하면 <b>${dayW(pay)}</b> 날짜로 바로 들어가요`;
            return;
        }
        const code = why.charCodeAt(why.length - 1) - 0xAC00, vowel = code >= 0 && code < 11172 && code % 28 === 0;
        box.innerHTML = `다음 <b>${dayW(pay)} ${at}</b>` + (why ? ` · ${dayW(first)}은 ${esc(why)}${vowel ? '라' : '이라'} 미뤄요` : '');
    }
    function recEditHtml(r) {
        const kind = catOf(r.category_id).kind || 'expense';
        const cats = st.data.categories.filter(c => c.kind === kind)
            .map(c => `<option value="${c.id}"${c.id === r.category_id ? ' selected' : ''}>${esc(iconOf(c))} ${esc(c.name)}</option>`).join('');
        const days = Array.from({ length: 31 }, (_, i) => `<option value="${i + 1}"${i + 1 === r.day ? ' selected' : ''}>${i + 1}</option>`).join('');
        return `<div class="ced rec-ed">
            <div class="rec-f"><input id="rec-amount" inputmode="numeric" value="${r.amount.toLocaleString('ko-KR')}" aria-label="금액" autocomplete="off"><span>원</span></div>
            <div class="rec-f"><span>매월</span><select id="rec-day" aria-label="반복할 날">${days}</select><span>일</span><input type="time" id="rec-at" value="${r.at}" aria-label="나가는 시간"></div>
            <label class="rec-skip"><input type="checkbox" id="rec-skip"${r.skip_off ? ' checked' : ''}><span>쉬는 날이면 다음 평일에 <small>주말·공휴일</small></span></label>
            <p class="rec-nextbox" id="rec-next" hidden></p>
            <div class="rec-f"><select id="rec-cat" aria-label="분류">${cats}</select></div>
            <input id="rec-memo" value="${esc(r.memo)}" maxlength="60" placeholder="메모" aria-label="메모" autocomplete="off">
            <div class="ced-act"><button type="button" class="primary" data-rec-save>저장</button><button type="button" data-rec-pause>${r.paused ? '다시 시작' : '멈추기'}</button><button type="button" class="danger" data-rec-del>지우기</button></div>
            <p class="msg" id="rec-msg"></p></div>`;
    }
    async function recPost(body) {
        const { status, data } = await post('/api/ledger/recurring', body);
        if (status === 401) { showAuth('login'); return false; }
        if (status !== 200) { if ($('rec-msg')) $('rec-msg').textContent = msgOf(data); return false; }
        await load();   // 고친 날이 이미 지나 바로 들어간 기록도 내역에
        return true;
    }
    $('rec-list').addEventListener('click', async e => {
        const id = st.recOpen, r = recOf(id);
        if (e.target.closest('[data-rec-save]')) {
            const amount = parseInt($('rec-amount').value.replace(/[^0-9]/g, ''), 10) || 0;
            if (!amount) { $('rec-msg').textContent = '금액을 넣어 주세요.'; return; }
            const body = { action: 'edit', id, amount, day: Number($('rec-day').value), at: $('rec-at').value, skip_off: $('rec-skip').checked, category_id: Number($('rec-cat').value), memo: $('rec-memo').value.trim() };
            if (await recPost(body)) { st.recOpen = null; renderRecurring(); }
            return;
        }
        if (e.target.closest('[data-rec-pause]')) { if (r) await recPost({ action: r.paused ? 'resume' : 'pause', id }); return; }
        if (e.target.closest('[data-rec-del]')) {
            if (!r || !window.confirm(`'${r.memo || catOf(r.category_id).name}' 반복 결제를 지울까요?\n이미 들어간 기록은 그대로예요.`)) return;
            if (await recPost({ action: 'delete', id })) { st.recOpen = null; renderRecurring(); }
            return;
        }
        const row = e.target.closest('.rec-row[role="button"]');
        if (row) { const rid = Number(row.dataset.rec); st.recOpen = st.recOpen === rid ? null : rid; renderRecurring(); }
    });
    $('rec-list').addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.rec-row[role="button"]')) { e.preventDefault(); e.target.click(); } });
    $('rec-list').addEventListener('input', e => {
        if (['rec-day', 'rec-at', 'rec-skip'].includes(e.target.id)) renderRecNext();
        if (e.target.id !== 'rec-amount') return;
        const v = e.target.value.replace(/[^0-9]/g, '').slice(0, 10);
        e.target.value = v ? Number(v).toLocaleString('ko-KR') : '';
    });
    // '＋ 반복 결제 추가': 입력 창을 '🔁 매달 반복'이 켜진 채로 (오늘 날짜, 이번 기록도 함께 들어감)
    $('rec-add').addEventListener('click', () => {
        closeSettings();
        clearForm();
        setUsedOn(ymd(new Date()));
        render();
        setRepeat(true);
        openEntry();
    });

    // ---------- 사진: 원본 그대로에 휴대폰에서 만든 보기용(1600px)·썸네일(240px) JPEG를 더해 저장할 때 올림 (photo-kit.js)
    const PHOTO_MAX = 3;
    function setPhotos(items) {
        st.ph.items.forEach(p => { if (p.url) URL.revokeObjectURL(p.url); });
        st.ph = { items, removed: [] };
        $('photo-msg').textContent = '';
        renderPhotos();
    }
    function photoSrc(p, thumb) { return p.url || photoUrl(p.id, thumb); }
    // 사진 칸: 올린 사진·저장할 사진은 썸네일(누르면 크게, ✕로 빼기), 아직 준비 중인 사진은 ⏳ 자리
    function renderPhotos() {
        const items = st.ph.items;
        $('photos').innerHTML = items.map((p, i) => p.pending ? '<span class="ph-wrap"><span class="ph wait" role="img" aria-label="사진 준비 중">⏳</span></span>'
            : `<span class="ph-wrap"><button type="button" class="ph" data-ph-view="${i}" aria-label="사진 ${i + 1} 크게 보기"><img src="${photoSrc(p, true)}" alt=""></button>`
            + `<button type="button" class="ph-x" data-ph-del="${i}" aria-label="사진 ${i + 1} 빼기">✕</button></span>`).join('')
            + (items.length < PHOTO_MAX ? '<button type="button" class="ph-add" id="ph-add" aria-label="사진 붙이기">📷</button>' : '')
            + (items.length ? `<span class="ph-n">${items.length}/${PHOTO_MAX}</span>` : '');
    }
    renderPhotos();
    $('photos').addEventListener('click', e => {
        if (e.target.closest('#ph-add')) { $('photo-file').click(); return; }
        const del = e.target.closest('[data-ph-del]');
        if (del) {
            $('photo-msg').textContent = '';
            const [p] = st.ph.items.splice(Number(del.dataset.phDel), 1);
            if (p.id) st.ph.removed.push(p.id); else URL.revokeObjectURL(p.url);
            renderPhotos();
            return;
        }
        const v = e.target.closest('[data-ph-view]');
        if (v) {
            const ready = st.ph.items.filter(p => !p.pending), at = ready.indexOf(st.ph.items[Number(v.dataset.phView)]);
            openViewer(ready.map(p => photoSrc(p, false)), Math.max(0, at));
        }
    });
    const sizeOf = s => s >= 1048576 ? `${(s / 1048576).toFixed(1)}MB` : `${Math.max(1, Math.round(s / 1024))}KB`;
    function photoNote(text, wait) {
        $('photo-msg').textContent = text;
        $('photo-msg').classList.toggle('wait', !!wait);
    }
    // 받은 사진: 먼저 ⏳ 자리를 그리고 '사진 준비 중…', 썸네일·보기용이 되면 그 자리에 썸네일. 그사이 창을 닫으면 버림
    // (앱 1.51부터는 원본과 함께 화면이 못 여는 형식의 미리보기가 오므로 PhotoKit.group으로 한 장씩 묶음)
    $('photo-file').addEventListener('change', () => {
        const picked = PhotoKit.group([...$('photo-file').files]);
        $('photo-file').value = '';
        photoNote('');
        if (!picked.length) return;
        const ph = st.ph, room = PHOTO_MAX - ph.items.length;
        const slots = picked.slice(0, Math.max(0, room)).map(g => ({ pending: true, src: g }));
        ph.items.push(...slots);
        renderPhotos();
        let note = picked.length > room ? `사진은 ${PHOTO_MAX}장까지 붙일 수 있어요.` : '';
        if (slots.length) photoNote('사진 준비 중…', true);
        ph.busy = (async () => {
            for (const slot of slots) {
                const f = slot.src.file;
                try {
                    const made = await PhotoKit.make(slot.src);
                    if (made.big) note = `원본이 ${sizeOf(f.size)}라 너무 커서(${sizeOf(PhotoKit.ORIG_MAX)}까지) 줄인 사진만 올려요.`;
                    Object.assign(slot, made, { pending: false, src: null, url: URL.createObjectURL(made.full) });
                } catch (err) {
                    ph.items.splice(ph.items.indexOf(slot), 1);
                    // 무엇을 받았는지 함께 (안 될 때 알려 주시면 원인을 찾기 쉬움)
                    note = `이 사진은 열 수 없어요 (${f.type || '형식 모름'} · ${sizeOf(f.size || 0)}). 다른 사진을 골라 주세요.`;
                }
                if (st.ph === ph) renderPhotos();
            }
            if (st.ph === ph) photoNote(note);
        })();
    });
    // 앱(YeYe홈 1.29부터)이 사진을 넘긴 뒤, 또는 앱 화면으로 돌아왔을 때: 사진 칸을 다시 그림 (앱 안 화면이 바로 안 바뀌던 것)
    window.appPhotosArrived = () => { if (!$('sheet-wrap').hidden) renderPhotos(); };
    document.addEventListener('visibilitychange', () => { if (!document.hidden) window.appPhotosArrived(); });
    // 기록을 저장한 뒤: 뺀 사진 지우고 새 사진 올리기. 못 한 것이 있으면 그 이유
    async function savePhotos(entryId) {
        const adds = st.ph.items.filter(p => !p.id && !p.pending), removes = st.ph.removed;
        let failed = '';
        for (const id of removes) {
            const { status, data } = await post('/api/ledger/photo', { action: 'delete', id });
            if (status !== 200) failed = `사진을 빼지 못했어요: ${msgOf(data)}`;
        }
        for (let i = 0; i < adds.length; i++) {
            $('save').textContent = `사진 올리는 중… ${i + 1}/${adds.length}`;
            try {
                const res = await PhotoKit.upload(`/api/ledger/photo-upload?entry=${entryId}`, adds[i]);
                if (res.status !== 200) { let d = {}; try { d = await res.json(); } catch (e) { /* 본문 없음 */ } failed = `사진을 올리지 못했어요: ${msgOf(d)}`; }
            } catch (err) {
                failed = '사진을 올리지 못했어요 (연결이 끊겼어요).';
            }
        }
        return failed;
    }

    // ---------- 사진 크게 보기: 확대(두 손가락·두 번 탭·휠, 확대하면 원본으로)·원본 받기 (photo-kit.js)
    let pv = { urls: [], i: 0 };
    // 서버 사진의 원본 주소 (저장 전 사진은 없음)
    const origOf = u => { const m = /^\/api\/ledger\/photo\/(\d+)\.jpg/.exec(u); return m ? `/api/ledger/photo/${m[1]}_o.jpg` : null; };
    const zoom = PhotoKit.zoomer($('pv'), $('pv-img'), {
        onSwipe: d => viewerGo(d), canSwipe: () => pv.urls.length > 1, onBackdrop: () => closeViewer(),
    });
    function openViewer(urls, i) {
        if (!urls.length) return;
        pv = { urls, i };
        showViewer();
        $('pv').hidden = false;
    }
    function showViewer() {
        $('pv-img').hidden = false;
        // 서버 사진은 열 때마다 새로 (같은 화면에서 전에 본 사진이 지워졌어도 남은 사본이 뜨지 않게)
        const u = pv.urls[pv.i], o = origOf(u), v = Date.now();
        $('pv-img').src = u.startsWith('/api/') ? `${u}?v=${v}` : u;
        zoom.reset(o ? `${o}?v=${v}` : null);
        $('pv-dl').hidden = !o;
        $('pv-n').textContent = pv.urls.length > 1 ? `${pv.i + 1} / ${pv.urls.length}` : '';
        $('pv-prev').hidden = $('pv-next').hidden = pv.urls.length < 2;
    }
    // 사진을 못 받음 (다른 곳에서 지운 사진): 검은 화면 대신 안내, 내역을 새로 읽어 썸네일도 치움
    $('pv-img').addEventListener('error', () => {
        if ($('pv').hidden || !$('pv-img').getAttribute('src')) return;
        $('pv-img').hidden = true;
        $('pv-n').textContent = '이 사진은 지워졌어요';
        st.loadedAt = 0;
        refreshFromOutside();
    });
    const viewerGo = d => { pv.i = (pv.i + d + pv.urls.length) % pv.urls.length; showViewer(); };
    const closeViewer = () => { $('pv').hidden = true; $('pv-img').removeAttribute('src'); };
    $('pv-close').addEventListener('click', closeViewer);
    $('pv-prev').addEventListener('click', () => viewerGo(-1));
    $('pv-next').addEventListener('click', () => viewerGo(1));
    $('pv-dl').addEventListener('click', () => {
        const o = origOf(pv.urls[pv.i]);
        const msg = o && PhotoKit.download(`${o}?dl=1`);
        if (msg) $('pv-n').textContent = msg;
    });
    document.addEventListener('keydown', e => {
        if ($('pv').hidden) return;
        if (e.key === 'Escape') closeViewer();
        else if (e.key === 'ArrowLeft') viewerGo(-1);
        else if (e.key === 'ArrowRight') viewerGo(1);
    });

    // ---------- 수정 이력 (고치기 창)
    async function loadHistory(entryId) {
        st.histFor = entryId;
        $('hist').hidden = true;
        $('ntc').hidden = true;
        showHist(false);
        showNtc(false);
        const { status, data } = await get(`/api/ledger/history?entry=${entryId}`);
        if (st.histFor !== entryId || status !== 200) return;
        const list = data.history || [];
        $('hist-n').textContent = list.length;
        $('hist-list').innerHTML = list.map(histHtml).join('');
        $('hist').hidden = !list.length;
        // 대기함에서 확정한 기록: 📩 알림을 누르면 그때 받은 결제 알림 글 (묶인 알림이면 모두)
        const ntc = data.notices || [];
        $('ntc').textContent = ntc.length > 1 ? `📩 알림 ${ntc.length}` : '📩 알림';
        $('ntc-list').innerHTML = ntc.map(ntcHtml).join('');
        $('ntc').hidden = !ntc.length;
    }
    // 읽은 낱말을 칸마다 색으로 (설정 > 알림 읽는 법의 낱말 색과 같게), 위에 이 알림에서 읽은 칸만 이름표로
    const NTC_FIELDS = { amount: ['금액', 'r-amount'], merchant: ['가게', 'r-merchant'], card: ['카드', 'r-card'], when: ['날짜·시각', 'r-date'],
                         installments: ['할부', 'r-inst'], cancel: ['취소', 'r-cancel'] };
    // 묶인 결제(알림 둘 이상)는 기록 내용(가게·카드·날짜)을 가져온 알림에 '이 내용으로' (대기함과 같은 표시), 나머지는 흐리게.
    // 나머지 알림의 '이 내용으로' 단추를 누르면 기록 메모·날짜와 카드 탭 결제가 그 알림 내용으로 (확정한 뒤 다시 고르기)
    function ntcHtml(n, i, all) {
        const parts = n.parts || [[n.raw, null]];
        const read = Object.keys(NTC_FIELDS).filter(k => parts.some(p => p[1] === k));
        const keys = read.length ? `<span class="keys">${read.map(k => `<mark class="${NTC_FIELDS[k][1]}">${NTC_FIELDS[k][0]}</mark>`).join('')}</span>`
            : '<span class="keys none">읽은 낱말 없음</span>';
        const body = parts.map(([t, f]) => f && NTC_FIELDS[f] ? `<mark class="${NTC_FIELDS[f][1]}">${esc(t)}</mark>` : esc(t)).join('');
        const many = all.length > 1, base = many && n.base;
        const use = many && !base ? `<div class="use"><button type="button" data-ntc-use="${n.id}">이 내용으로</button></div>` : '';
        return `<div class="n${base ? ' base' : many ? ' other' : ''}"><small>${esc(n.source)} · ${md(n.received_at)} ${esc(n.received_at.slice(11, 16))}${base ? '<span class="base-tag">이 내용으로</span>' : ''}</small>${keys}<p>${body}</p>${use}</div>`;
    }
    function showNtc(on) {
        $('ntc-panel').hidden = !on;
        $('ntc').setAttribute('aria-expanded', String(on));
        $('ntc').classList.toggle('on', on);
    }
    $('ntc-list').addEventListener('click', async e => {
        const b = e.target.closest('[data-ntc-use]');
        if (!b || !st.editId) return;
        const entryId = st.editId;
        b.disabled = true;
        const { status, data } = await post('/api/ledger/entry', { action: 'use_notice', id: entryId, notice: Number(b.dataset.ntcUse) });
        if (status === 401) { showAuth('login'); return; }
        if (status !== 200) { b.disabled = false; $('entry-msg').textContent = msgOf(data); return; }
        if (st.editId !== entryId) return;
        // 고치기 창의 메모·날짜도 고른 알림 내용으로 (저장하지 않아도 이미 바뀜), 이력·알림 표시와 목록을 새로
        $('memo').value = data.memo || '';
        setUsedOn(data.used_on);
        $('entry-msg').textContent = '';
        await loadHistory(entryId);
        if (st.editId === entryId) showNtc(true);
        load();
    });
    $('ntc').addEventListener('click', () => {
        const on = $('ntc-panel').hidden;
        showNtc(on);
        if (on) $('ntc-panel').scrollIntoView({ block: 'nearest' });
    });
    // 🕘 n: 누르면 분류 줄 아래에 수정 이력 펼치기·접기
    function showHist(on) {
        $('hist-panel').hidden = !on;
        $('hist').setAttribute('aria-expanded', String(on));
        $('hist').classList.toggle('on', on);
    }
    $('hist').addEventListener('click', () => {
        const on = $('hist-panel').hidden;
        showHist(on);
        if (on) $('hist-panel').scrollIntoView({ block: 'nearest' });
    });
    const md = d => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;
    const memoText = m => m ? `'${esc(m)}'` : '없음';
    function histHtml(h) {
        const b = h.before, a = h.after, head = `${md(h.changed_at)} ${h.changed_at.slice(11, 16)} · ${esc(h.who || '?')}`;
        const money = e => `${e.kind === 'income' ? '+' : ''}${won(e.amount)}`;
        if (!b || !a) {
            const e = a || b;
            return `<div class="h"><small>${head} · ${a ? '넣음' : '지움'}</small>${md(e.used_on)} ${esc(e.category)} ${money(e)}${e.memo ? ` ${memoText(e.memo)}` : ''}${a && a.photos ? ` · 사진 ${a.photos}장` : ''}</div>`;
        }
        const parts = [];
        if (b.amount !== a.amount || b.kind !== a.kind) parts.push(`금액 ${money(b)} → <b>${money(a)}</b>`);
        if (b.used_on !== a.used_on) parts.push(`날짜 ${md(b.used_on)} → <b>${md(a.used_on)}</b>`);
        if (b.category !== a.category) parts.push(`분류 ${esc(b.category)} → <b>${esc(a.category)}</b>`);
        if ((b.memo || '') !== (a.memo || '')) parts.push(`메모 ${memoText(b.memo)} → <b>${memoText(a.memo)}</b>`);
        if (b.photos != null && a.photos != null && b.photos !== a.photos) parts.push(a.photos > b.photos ? `사진 ${a.photos - b.photos}장 더함` : `사진 ${b.photos - a.photos}장 뺌`);
        return `<div class="h"><small>${head} · 고침</small>${parts.join(' · ') || '바뀐 것 없음'}</div>`;
    }
    $('used-on').addEventListener('input', showUsedOn);
    $('used-on').addEventListener('change', showUsedOn);
    // 칸 어디를 눌러도 달력 (PC 크롬은 아이콘을 눌러야만 열림)
    $('used-on').addEventListener('click', e => { try { e.target.showPicker(); } catch (err) { /* 지원 안 함 */ } });
    $('edit-delete').addEventListener('click', async () => {
        if (st.editId != null && await deleteEntry(st.editId)) { clearForm(); closeEntry(); }
    });
    async function deleteEntry(id) {
        // 지울 기록을 확인 창에 보여 줌: 날짜 · 메모(없으면 소비형태) / 소비형태 · 금액 · 쓴 사람
        const e = st.data.entries.find(x => x.id === id) || (st.search && st.search.entries.find(x => x.id === id));
        const rec = e && e.recurring_id ? recOf(e.recurring_id) : null;
        let withRec = false;
        if (rec) {
            // 반복 결제와 이어진 기록: 반복도 지울지 고름. 그 반복의 기록이 이것 하나뿐이면(막 만들고 지우는 것) 반복도 지우기가 기본
            const only = (rec.entries || 0) <= 1, nx = md(rec.pay_on);
            const r = await ask({
                title: '이 기록을 지울까요?', entry: entryCard(e, rec),
                opts: [
                    { v: 'one', t: '이 기록만 지우기', d: rec.paused ? '반복 결제는 멈춘 채로 남아요.' : `반복 결제는 그대로, ${nx}에 또 들어가요.` },
                    { v: 'rec', t: only ? '반복 결제도 지우기' : '반복 결제도 그만두기',
                      d: (rec.paused ? '멈춰 둔 반복 결제도 없어져요.' : `${nx}부터 더 들어가지 않아요.`) + (only ? '' : ' 지난 기록은 남아요.') },
                ],
                def: only ? 'rec' : 'one', hint: '지우면 되돌릴 수 없어요.', no: '취소', yes: '지우기', danger: true,
            });
            if (!r || r.btn !== 'yes') return false;
            withRec = r.choice === 'rec';
        } else {
            let detail = '';
            if (e) {
                const c = catOf(e.category_id), income = c.kind === 'income';
                detail = `

${+e.used_on.slice(5, 7)}월 ${+e.used_on.slice(8)}일 · ${e.memo || c.name}
`
                    + `${c.name} · ${income ? '+' : ''}${won(e.amount)} · ${nameOf(e.user_id)}

지우면 되돌릴 수 없어요.`;
            }
            if (!window.confirm('이 기록을 지울까요?' + detail)) return false;
        }
        const { status, data } = await post('/api/ledger/entry', withRec ? { action: 'delete', id, with_recurring: true } : { action: 'delete', id });
        if (status !== 200) { const m = msgOf(data); if (!$('sheet-wrap').hidden) $('entry-msg').textContent = m; else window.alert(m); return false; }
        await load();
        return true;
    }
    function entryCard(e, rec) {
        const c = catOf(e.category_id), income = c.kind === 'income';
        return `<b>${+e.used_on.slice(5, 7)}월 ${+e.used_on.slice(8)}일 · ${esc(e.memo || c.name)}</b>`
            + (rec ? `<span class="rp">🔁 매달 ${rec.day}일</span>` : '')
            + `<br><span class="sub">${esc(c.name)} · ${income ? '+' : ''}${won(e.amount)} · ${esc(nameOf(e.user_id))}</span>`;
    }

    // ---- 묻는 창: ask({title, entry(html), opts:[{v,t,d}], def, hint, note, no, yes, danger}) → {btn: 'yes'|'no', choice} 또는 null(닫음)
    let askDone = null;
    function ask(o) {
        if (askDone) askDone(null);
        $('ask-title').textContent = o.title;
        $('ask-entry').innerHTML = o.entry || '';
        $('ask-entry').hidden = !o.entry;
        $('ask-opts').innerHTML = (o.opts || []).map(x => `<label class="ask-opt"><input type="radio" name="ask-opt" value="${x.v}"${x.v === o.def ? ' checked' : ''}>`
            + `<span><div class="t">${esc(x.t)}</div><div class="d">${esc(x.d)}</div></span></label>`).join('');
        $('ask-hint').textContent = o.hint || '';
        $('ask-hint').classList.toggle('note', !!o.note);
        $('ask-no').textContent = o.no;
        $('ask-yes').textContent = o.yes;
        $('ask-yes').className = o.danger ? 'del' : 'primary';
        $('ask-wrap').hidden = false;
        document.documentElement.classList.add('sheet-open');
        $('ask-yes').focus();
        return new Promise(res => { askDone = res; });
    }
    function closeAsk(btn) {
        if (!askDone) return;
        const done = askDone, c = document.querySelector('#ask-opts input:checked');
        askDone = null;
        $('ask-wrap').hidden = true;
        if ($('sheet-wrap').hidden && $('cd-wrap').hidden && $('rg-wrap').hidden) document.documentElement.classList.remove('sheet-open');
        done(btn ? { btn, choice: c ? c.value : null } : null);
    }
    $('ask-yes').addEventListener('click', () => closeAsk('yes'));
    $('ask-no').addEventListener('click', () => closeAsk('no'));
    $('ask-wrap').addEventListener('click', e => { if (e.target === $('ask-wrap')) closeAsk(null); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('ask-wrap').hidden) { e.stopImmediatePropagation(); closeAsk(null); } }, true);

    // ==========================================
    // 소비형태: 고르기·추가·색과 이름 바꾸기
    // ==========================================
    // 입력 창의 '편집' → 설정 > 분류
    $('cat-edit').addEventListener('click', () => { closeEntry(); openSettings('cats'); });
    function openAddBox() {
        st.addColor = null; st.addIcon = '';
        $('new-name').value = '';
        $('add-msg').textContent = '';
        $('addbox').hidden = false;
        renderAddBox();
        $('new-name').focus();
    }
    $('new-name').addEventListener('input', () => { $('add-msg').textContent = ''; renderAddBox(); });
    $('add-custom').addEventListener('input', e => { st.addColor = e.target.value.toUpperCase(); $('add-msg').textContent = ''; renderAddBox(); });
    $('add-cancel').addEventListener('click', () => { $('addbox').hidden = true; });
    $('add-ok').addEventListener('click', async () => {
        const name = $('new-name').value.trim();
        if (!name) { $('add-msg').textContent = '이름을 넣어 주세요.'; return; }
        if (!st.addColor) { $('add-msg').textContent = '색을 골라 주세요.'; return; }
        const { status, data } = await post('/api/ledger/category', { action: 'add', name, color: st.addColor, kind: st.kind, icon: st.addIcon });
        if (status !== 200) { $('add-msg').textContent = msgOf(data); return; }
        st.sels[st.kind] = data.id;
        $('addbox').hidden = true;
        st.catOpen = false;
        load();
    });

    // 분류 고치기 (설정 > 분류): name·color·icon 중 준 것만 바꿈
    async function saveCategory(id, { name, color, icon } = {}) {
        const c = st.data.categories.find(x => x.id === id);
        const { status, data } = await post('/api/ledger/category', { action: 'edit', id, name: name != null ? name : c.name, color: color || c.color, ...(icon ? { icon } : {}) });
        if (status !== 200) { const m = $('ced-msg'); if (m) m.textContent = msgOf(data); return false; }
        if (name != null) c.name = name.trim().replace(/\s+/g, ' ');
        if (color) c.color = color; if (icon) c.icon = icon;
        return true;
    }

    // 입력 창의 분류: 누르면 고르기, '＋ 추가'
    $('cats').addEventListener('click', e => {
        if (e.target.closest('#cat-add')) { openAddBox(); return; }
        const chip = e.target.closest('[data-cat]');
        if (!chip) return;
        st.sels[st.kind] = Number(chip.dataset.cat);
        $('addbox').hidden = true;
        st.catOpen = false;
        renderCats();
    });
    // 고른 분류 한 칸을 누르면 목록 펼치기·접기
    $('cat-pick').addEventListener('click', () => {
        st.catOpen = !st.catOpen;
        if (!st.catOpen) $('addbox').hidden = true;
        renderCats();
        if (st.catOpen) $('cat-list').scrollIntoView({ block: 'nearest' });
    });
    $('cats').addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.chip')) { e.preventDefault(); e.target.click(); } });

    // ==========================================
    // 설정 > 분류: 지출·수입 목록, 줄을 누르면 이름·아이콘·색 고치기·지우기, ⋮⋮를 끌어 순서 바꾸기, 쪽마다 '＋ 추가'
    // ==========================================
    function cedHtml(c) {
        return `<div class="ced" data-ced="${c.id}">
            <input id="ced-name" value="${esc(c.name)}" maxlength="12" aria-label="분류 이름">
            <div class="icons">${iconsHtml(iconOf(c), 'data-ced-icon')}</div>
            <div class="pal">${palHtml(c.color, 'data-ced-color')}</div>
            <label class="custom"><input type="color" id="ced-custom" value="${c.color.toLowerCase()}"> 다른 색</label>
            <div class="ced-act"><button type="button" class="primary" data-ced-save>완료</button><button type="button" class="danger" data-ced-del>지우기</button></div>
            <p class="msg" id="ced-msg"></p></div>`;
    }
    function caddHtml(kind) {
        const a = st.cadd, c = a.color;
        return `<div class="ced" data-cadd-form="${kind}">
            <div class="cadd-top"><span class="ci" style="background:${c ? chipBg(c) : 'var(--soft)'};color:${c ? chipFg(c) : 'var(--muted)'}">${esc(a.icon || '＋')}</span>
                <input id="cadd-name" value="${esc(a.name)}" maxlength="12" placeholder="이름" aria-label="새 분류 이름" autocomplete="off"></div>
            <div class="icons">${iconsHtml(a.icon, 'data-cadd-icon')}</div>
            <div class="pal">${palHtml(c, 'data-cadd-color')}</div>
            <div class="ced-act"><button type="button" class="primary" data-cadd-save>추가</button><button type="button" data-cadd-cancel>취소</button></div>
            <p class="msg" id="cadd-msg">${esc(a.msg)}</p></div>`;
    }
    // 순서 바꾸기 손잡이: 가로줄 셋 (글자 ⋮⋮는 휴대폰 글꼴에서 뭉개져 보여 그림으로)
    const GRIP = '<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><path d="M4 6h12M4 10h12M4 14h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
    function renderCatAdmin() {
        if (!st.data) return;
        const used = new Set(st.data.categories.map(c => c.id));
        if (st.cedFor != null && !used.has(st.cedFor)) st.cedFor = null;
        $('row-cats').textContent = st.data.categories.length;
        $('cat-admin').innerHTML = [['expense', '지출'], ['income', '수입']].map(([kind, word]) => {
            const list = st.data.categories.filter(c => c.kind === kind);
            return `<p class="set-cap">${word}</p><div class="set-grp cat-list" data-kind="${kind}">${list.map(c => `
                <div class="cat-row" data-cid="${c.id}"><div class="set-row" data-ced-open="${c.id}" role="button" tabindex="0">${catIcon(c)}<span class="n">${esc(c.name)}</span>
                    <span class="drag" data-drag aria-label="끌어서 순서 바꾸기">${GRIP}</span></div>${st.cedFor === c.id ? cedHtml(c) : ''}</div>`).join('')}
                ${st.caddKind === kind ? caddHtml(kind) : `<button type="button" class="set-row add-row-btn" data-cadd="${kind}"><span class="ci none">＋</span><span class="n">${word} 분류 추가</span></button>`}</div>`;
        }).join('');
    }
    $('cat-admin').addEventListener('click', async e => {
        const ced = e.target.closest('[data-ced]');
        if (ced) {
            const id = Number(ced.dataset.ced);
            const sw = e.target.closest('[data-ced-color]'), ic = e.target.closest('[data-ced-icon]');
            if (sw && await saveCategory(id, { name: $('ced-name').value, color: sw.dataset.cedColor })) render();
            else if (ic && await saveCategory(id, { name: $('ced-name').value, icon: ic.dataset.cedIcon })) render();
            else if (e.target.closest('[data-ced-save]') && await saveCategory(id, { name: $('ced-name').value })) { st.cedFor = null; render(); }
            else if (e.target.closest('[data-ced-del]')) {
                if (!window.confirm(`'${catOf(id).name}' 분류를 지울까요?`)) return;
                const { status, data } = await post('/api/ledger/category', { action: 'delete', id });
                if (status !== 200) { $('ced-msg').textContent = msgOf(data); return; }
                st.cedFor = null;
                load();
            }
            return;
        }
        const form = e.target.closest('[data-cadd-form]');
        if (form) {
            const kind = form.dataset.caddForm;
            st.cadd.name = $('cadd-name').value;
            const sw = e.target.closest('[data-cadd-color]'), ic = e.target.closest('[data-cadd-icon]');
            if (sw) { st.cadd.color = sw.dataset.caddColor; st.cadd.msg = ''; renderCatAdmin(); }
            else if (ic) { st.cadd.icon = ic.dataset.caddIcon; renderCatAdmin(); }
            else if (e.target.closest('[data-cadd-cancel]')) { st.caddKind = null; renderCatAdmin(); }
            else if (e.target.closest('[data-cadd-save]')) {
                const name = st.cadd.name.trim();
                const say = t => { st.cadd.msg = t; $('cadd-msg').textContent = t; };
                if (!name) return say('이름을 넣어 주세요.');
                if (!st.cadd.color) return say('색을 골라 주세요.');
                const { status, data } = await post('/api/ledger/category', { action: 'add', name, color: st.cadd.color, kind, icon: st.cadd.icon });
                if (status !== 200) return say(msgOf(data));
                st.caddKind = null;
                load();
            }
            return;
        }
        const add = e.target.closest('[data-cadd]');
        if (add) {
            st.caddKind = add.dataset.cadd; st.cedFor = null;
            st.cadd = { name: '', icon: '', color: null, msg: '' };
            renderCatAdmin();
            $('cadd-name').focus();
            return;
        }
        if (e.target.closest('[data-drag]')) return;
        const open = e.target.closest('[data-ced-open]');
        if (open) {
            const id = Number(open.dataset.cedOpen);
            st.cedFor = st.cedFor === id ? null : id; st.caddKind = null;
            renderCatAdmin();
        }
    });
    $('cat-admin').addEventListener('keydown', e => {
        if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-ced-open]')) { e.preventDefault(); e.target.click(); }
        if (e.key === 'Enter' && e.target.id === 'ced-name') { e.preventDefault(); $('cat-admin').querySelector('[data-ced-save]').click(); }
    });
    // '다른 색': 고르는 동안 미리 보이고, 손을 떼면(change) 저장
    $('cat-admin').addEventListener('input', e => {
        if (e.target.id !== 'ced-custom') return;
        const ci = e.target.closest('.cat-row').querySelector('.ci'), h = e.target.value;
        ci.style.background = chipBg(h); ci.style.color = chipFg(h);
    });
    $('cat-admin').addEventListener('change', async e => {
        if (e.target.id !== 'ced-custom') return;
        const id = Number(e.target.closest('[data-ced]').dataset.ced);
        if (await saveCategory(id, { name: $('ced-name').value, color: e.target.value.toUpperCase() })) render();
    });
    // 손잡이를 끌어 같은 쪽(지출·수입) 안에서 순서 바꾸기 → 놓으면 저장, 끌지 않고 톡 누르면 그 분류를 고치는 칸 열기
    let drag = null;
    $('cat-admin').addEventListener('pointerdown', e => {
        const h = e.target.closest('[data-drag]');
        if (!h) return;
        e.preventDefault();
        const row = h.closest('.cat-row');
        drag = { row, list: row.parentElement, id: e.pointerId, y: e.clientY, moved: false };
        h.setPointerCapture(e.pointerId);
        row.classList.add('dragging');
    });
    $('cat-admin').addEventListener('pointermove', e => {
        if (!drag || e.pointerId !== drag.id) return;
        if (!drag.moved && Math.abs(e.clientY - drag.y) < 6) return;   // 손가락 떨림은 끌기 아님
        drag.moved = true;
        const rows = [...drag.list.querySelectorAll(':scope > .cat-row')].filter(r => r !== drag.row);
        const before = rows.find(r => { const b = r.getBoundingClientRect(); return e.clientY < b.top + b.height / 2; });
        if (before) { if (before !== drag.row.nextElementSibling) drag.list.insertBefore(drag.row, before); }
        else { const last = rows[rows.length - 1]; if (last && last.nextElementSibling !== drag.row) last.after(drag.row); }
    });
    async function endDrag(e) {
        if (!drag || e.pointerId !== drag.id) return;
        const { row, moved } = drag;
        drag = null;
        row.classList.remove('dragging');
        if (!moved) {
            if (e.type !== 'pointerup') return;
            const id = Number(row.dataset.cid);
            st.cedFor = st.cedFor === id ? null : id; st.caddKind = null;
            renderCatAdmin();
            return;
        }
        await saveCatOrder();
    }
    $('cat-admin').addEventListener('pointerup', endDrag);
    $('cat-admin').addEventListener('pointercancel', endDrag);
    async function saveCatOrder() {
        // 지출 다음 수입 순으로 모든 분류 번호
        const ids = [...$('cat-admin').querySelectorAll('.cat-row')].map(r => Number(r.dataset.cid));
        const before = st.data.categories.map(c => c.id);
        if (ids.join() === before.join()) return;
        const { status } = await post('/api/ledger/category', { action: 'reorder', ids });
        if (status === 200) {
            st.data.categories.sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id));
            render();
        } else renderCatAdmin();
    }
    window.ledgerMoveCategory = async (id, to) => {   // 시험용: 분류를 같은 쪽의 to번째로 옮기고 저장
        const row = $('cat-admin').querySelector(`.cat-row[data-cid="${id}"]`), list = row.parentElement;
        const rows = [...list.querySelectorAll(':scope > .cat-row')].filter(r => r !== row);
        if (rows[to]) list.insertBefore(row, rows[to]); else rows[rows.length - 1].after(row);
        await saveCatOrder();
    };
    $('addbox').addEventListener('click', e => {
        const sw = e.target.closest('[data-add-color]');
        if (sw) { st.addColor = sw.dataset.addColor; $('add-msg').textContent = ''; renderAddBox(); }
        const ic = e.target.closest('[data-add-icon]');
        if (ic) { st.addIcon = ic.dataset.addIcon; renderAddBox(); }
    });
    document.addEventListener('click', e => {
        if (!e.target.closest('.memo-wrap')) $('memo-dd').hidden = true;
    });

    // ==========================================
    // 메모: 최근 메모 드롭다운 (고르면 그 메모에 썼던 소비형태도 함께)
    // ==========================================
    // 메모 자동완성 (지출 입력의 메모·대기함의 가게 칸): 비어 있으면 최근 메모, 글자를 치면 지금까지 쓴 모든 메모에서
    // 앞에서부터 맞는 것 먼저, 그다음 최근 순 (띄어쓰기·대소문자 무시). kind를 주면 그쪽(지출·수입) 분류로 쓴 메모만
    const memoKey = s => (s || '').replace(/\s+/g, '').toLowerCase();
    function memoSearch(q, kind) {
        const key = memoKey(q);
        const all = ((st.data && st.data.memos) || []).filter(m => !kind || catOf(m.category_id).kind === kind);
        if (!key) return all.slice(0, 6);
        const hit = all.map(m => [m, memoKey(m.memo).indexOf(key)]).filter(([m, at]) => at >= 0 && memoKey(m.memo) !== key);
        return [...hit.filter(([, at]) => at === 0), ...hit.filter(([, at]) => at > 0)].slice(0, 6).map(([m]) => m);
    }
    // 목록 한 줄: 맞는 글자는 노랗게 (띄어쓰기 없이 그대로 들어 있을 때)
    function memoItemHtml(m, q, attr, active) {
        const c = catOf(m.category_id), at = q ? m.memo.indexOf(q.trim()) : -1, n = q.trim().length;
        const label = at >= 0 && n ? `${esc(m.memo.slice(0, at))}<mark>${esc(m.memo.slice(at, at + n))}</mark>${esc(m.memo.slice(at + n))}` : esc(m.memo);
        return `<button type="button" class="${active ? 'act' : ''}" ${attr}><span class="m">${label}</span>
            <span class="dot" style="background:${c.color}"></span><span class="k">${esc(c.name)}</span></button>`;
    }
    function memoMatches() { return memoSearch($('memo').value, st.kind); }
    function renderMemoDd() {
        const list = memoMatches(), q = $('memo').value;
        if (!list.length) { $('memo-dd').hidden = true; return; }
        $('memo-dd').innerHTML = (q.trim() ? '' : '<div class="dd-h">최근 메모</div>')
            + list.map((m, i) => memoItemHtml(m, q, `data-memo="${i}"`, i === st.ddIndex)).join('');
        $('memo-dd').hidden = false;
    }
    function useMemo(i) {
        const m = memoMatches()[i];
        if (!m) return;
        $('memo').value = m.memo;
        if (st.data.categories.some(c => c.id === m.category_id)) { st.sels[st.kind] = m.category_id; renderCats(); }
        $('memo-dd').hidden = true;
        st.ddIndex = -1;
    }
    $('memo').addEventListener('focus', () => { st.ddIndex = -1; renderMemoDd(); });
    $('memo').addEventListener('input', () => { st.ddIndex = -1; renderMemoDd(); });
    $('memo').addEventListener('keydown', e => {
        const n = $('memo-dd').hidden ? 0 : memoMatches().length;
        if (e.key === 'ArrowDown' && n) { st.ddIndex = Math.min(n - 1, st.ddIndex + 1); renderMemoDd(); e.preventDefault(); }
        else if (e.key === 'ArrowUp' && n) { st.ddIndex = Math.max(0, st.ddIndex - 1); renderMemoDd(); e.preventDefault(); }
        else if (e.key === 'Enter') { e.preventDefault(); if (n && st.ddIndex >= 0) useMemo(st.ddIndex); else { $('memo-dd').hidden = true; $('save').click(); } }
        else if (e.key === 'Escape') { $('memo-dd').hidden = true; }
    });
    // 누르는 순간 메모 칸에서 포커스가 빠져 목록이 닫히지 않게 mousedown에서 고름
    $('memo-dd').addEventListener('mousedown', e => {
        const b = e.target.closest('[data-memo]');
        if (b) { e.preventDefault(); useMemo(Number(b.dataset.memo)); }
    });

    // ==========================================
    // 거르기·기록 누르기
    // ==========================================
    function moveDay(delta) {
        if (st.mode === 'range') { shiftRange(delta); return; }
        const before = ym(st.day);
        if (st.mode === 'day') st.day.setDate(st.day.getDate() + delta);
        else st.day = new Date(st.day.getFullYear(), st.day.getMonth() + delta, 1);
        if (ym(st.day) !== before) load(); else render();
    }
    $('prev').addEventListener('click', () => moveDay(-1));
    $('next').addEventListener('click', () => moveDay(1));
    // 일별(달력에서 날짜를 누른 때)이면 기간을 눌러 이 달 전체로
    // 그 밖에는 기간 고르기 창
    $('period').addEventListener('click', () => { if (st.mode === 'day') { st.mode = 'month'; render(); } else openRange(); });
    $('range-x').addEventListener('click', () => exitRange());

    // ---- 원하는 기간 (st.mode 'range'): 기간 창에서 빠른 버튼(바로 보기) 또는 시작일–끝일 + '이 기간 보기'.
    // 꼭 한 달(1일–말일)이면 그 달 보기로(지난달 비교·달력 그대로). ‹ ›는 같은 길이만큼(달 단위면 그 달 수만큼) 옮김
    const parseYmd = v => { const [y, m, d] = v.split('-').map(Number); return new Date(y, m - 1, d); };
    const DAY_MS = 86400000, RANGE_MAX_DAYS = 3660;
    const daysOf = r => Math.round((parseYmd(r.to) - parseYmd(r.from)) / DAY_MS) + 1;
    // 1일부터 말일까지면 몇 달인지, 아니면 0
    function wholeMonths(r) {
        const a = parseYmd(r.from), b = parseYmd(r.to);
        if (a.getDate() !== 1 || b.getDate() !== new Date(b.getFullYear(), b.getMonth() + 1, 0).getDate()) return 0;
        return (b.getFullYear() - a.getFullYear()) * 12 + b.getMonth() - a.getMonth() + 1;
    }
    // '9월 1일 – 11월 29일', 달 단위면 '9–11월', 한 해 전체면 '2025년', 올해가 아닌 날이 끼면 '25.12.1 – 26.2.28'
    function rangeText(r) {
        const a = parseYmd(r.from), b = parseYmd(r.to), now = new Date().getFullYear(), months = wholeMonths(r);
        if (months === 12 && a.getMonth() === 0) return `${a.getFullYear()}년`;
        if (months && a.getFullYear() === b.getFullYear()) return `${a.getFullYear() === now ? '' : `${a.getFullYear()}년 `}${a.getMonth() + 1}–${b.getMonth() + 1}월`;
        if (r.from === r.to) return `${a.getFullYear() === now ? '' : `${a.getFullYear()}년 `}${a.getMonth() + 1}월 ${a.getDate()}일`;
        const yr = a.getFullYear() !== now || b.getFullYear() !== now;
        const one = d => yr ? `${String(d.getFullYear()).slice(2)}.${d.getMonth() + 1}.${d.getDate()}` : `${d.getMonth() + 1}월 ${d.getDate()}일`;
        return `${one(a)} – ${one(b)}`;
    }
    function presetRange(key) {
        const t = new Date(), y = t.getFullYear(), m = t.getMonth(), today = ymd(t);
        const first = (yy, mm) => ymd(new Date(yy, mm, 1)), last = (yy, mm) => ymd(new Date(yy, mm + 1, 0));
        return ({
            this: { from: first(y, m), to: last(y, m) }, last: { from: first(y, m - 1), to: last(y, m - 1) },
            '3m': { from: first(y, m - 2), to: today }, '6m': { from: first(y, m - 5), to: today },
            year: { from: `${y}-01-01`, to: today }, lastyear: { from: `${y - 1}-01-01`, to: `${y - 1}-12-31` },
        })[key];
    }
    function rangeInputs() {
        let from = $('rg-from').value, to = $('rg-to').value;
        if (from && to && from > to) [from, to] = [to, from];
        return { from, to };
    }
    function renderRangeSheet() {
        const r = rangeInputs();
        $('rg-quick').querySelectorAll('[data-rg]').forEach(b => {
            const p = presetRange(b.dataset.rg);
            b.classList.toggle('on', p.from === r.from && p.to === r.to);
        });
        $('rg-info').textContent = r.from && r.to ? `${daysOf(r).toLocaleString('ko-KR')}일 · 날짜를 직접 고쳐도 돼요` : '시작일과 끝일을 골라 주세요';
        $('rg-msg').textContent = '';
    }
    function openRange() {
        const y = st.day.getFullYear(), m = st.day.getMonth();
        const r = st.mode === 'range' ? st.range : { from: ymd(new Date(y, m, 1)), to: ymd(new Date(y, m + 1, 0)) };
        $('rg-from').value = r.from;
        $('rg-to').value = r.to;
        renderRangeSheet();
        $('rg-wrap').hidden = false;
        document.documentElement.classList.add('sheet-open');
    }
    function closeRange() {
        $('rg-wrap').hidden = true;
        if ($('sheet-wrap').hidden && $('cd-wrap').hidden) document.documentElement.classList.remove('sheet-open');
    }
    function setRange(r) {
        closeCatDetail();
        st.dayFrom = null;
        if (wholeMonths(r) === 1) {
            const a = parseYmd(r.from);
            st.mode = 'month'; st.range = null; st.day = new Date(a.getFullYear(), a.getMonth(), 1);
        } else {
            st.mode = 'range'; st.range = { from: r.from, to: r.to }; st.day = parseYmd(r.to);
        }
        load();
    }
    function applyRange(r) {
        if (!r.from || !r.to) { $('rg-msg').textContent = '시작일과 끝일을 골라 주세요'; return; }
        if (daysOf(r) > RANGE_MAX_DAYS) { $('rg-msg').textContent = '10년까지 볼 수 있어요'; return; }
        closeRange();
        window.scrollTo(0, 0);
        setRange(r);
    }
    function exitRange() {
        const to = st.range ? parseYmd(st.range.to) : st.day;
        st.mode = 'month'; st.range = null; st.day = new Date(to.getFullYear(), to.getMonth(), 1);
        closeCatDetail();
        load();
    }
    function shiftRange(delta) {
        const r = st.range, months = wholeMonths(r), a = parseYmd(r.from);
        if (months) {
            const s = new Date(a.getFullYear(), a.getMonth() + months * delta, 1);
            setRange({ from: ymd(s), to: ymd(new Date(s.getFullYear(), s.getMonth() + months, 0)) });
        } else {
            const n = daysOf(r) * delta, b = parseYmd(r.to);
            setRange({ from: ymd(new Date(a.getFullYear(), a.getMonth(), a.getDate() + n)), to: ymd(new Date(b.getFullYear(), b.getMonth(), b.getDate() + n)) });
        }
    }
    $('rg-quick').addEventListener('click', e => { const b = e.target.closest('[data-rg]'); if (b) applyRange(presetRange(b.dataset.rg)); });
    ['rg-from', 'rg-to'].forEach(id => $(id).addEventListener('change', renderRangeSheet));
    $('rg-ok').addEventListener('click', () => applyRange(rangeInputs()));
    $('rg-close').addEventListener('click', closeRange);
    $('rg-wrap').addEventListener('click', e => { if (e.target === $('rg-wrap')) closeRange(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('rg-wrap').hidden) closeRange(); });

    // ---- 엑셀로 내보내기: 지금 보는 기간(달·그날·원하는 기간)·사람·모두/지출/수입 그대로. 서버가 10분짜리 받기 주소를 주면 그 주소로
    // (앱에서는 받기를 바깥 브라우저가 하므로 로그인 쿠키 대신 주소가 열쇠)
    function exportBounds() {
        if (st.mode === 'range') return st.range;
        if (st.mode === 'day') { const d = ymd(st.day); return { from: d, to: d }; }
        const y = st.day.getFullYear(), m = st.day.getMonth();
        return { from: ymd(new Date(y, m, 1)), to: ymd(new Date(y, m + 1, 0)) };
    }
    $('export').addEventListener('click', async () => {
        const btn = $('export');
        if (btn.disabled) return;
        btn.disabled = true;
        $('export-label').textContent = '만드는 중';
        let res = { status: 0, data: {} };
        try {
            const r = exportBounds();
            res = await post('/api/ledger/export', { from: r.from, to: r.to, who: st.who || 0, type: st.type });
        } catch (e) { /* 연결 끊김 */ }
        btn.disabled = false;
        $('export-label').textContent = '엑셀';
        if (res.status === 401) { showAuth('login'); return; }
        if (res.status !== 200 || !res.data.url) { window.alert(res.status ? msgOf(res.data) : '연결이 끊겼어요. 잠시 뒤 다시 해 주세요.'); return; }
        const a = document.createElement('a');
        a.href = res.data.url;
        document.body.appendChild(a);
        a.click();
        a.remove();
    });
    function setKind(kind) {
        if (st.kind === kind) return;
        st.kind = kind;
        $('addbox').hidden = true;
        $('memo-dd').hidden = true;
        syncRepeatSkip();
        render();
        if (!touch) $('amount').focus();
    }
    $('kind-expense').addEventListener('click', () => setKind('expense'));
    $('kind-income').addEventListener('click', () => setKind('income'));
    $('type-seg').addEventListener('click', e => { const b = e.target.closest('[data-type]'); if (b) { st.type = b.dataset.type; render(); } });
    $('ana-seg').addEventListener('click', e => { const b = e.target.closest('[data-ana]'); if (b) { st.ana = b.dataset.ana; render(); } });
    $('people').addEventListener('click', e => {
        const b = e.target.closest('[data-who]');
        if (b) { st.who = Number(b.dataset.who); render(); }
    });
    $('list').addEventListener('click', async e => {
        const view = e.target.closest('[data-view]');
        if (view) { const x = st.data.entries.find(y => y.id === Number(view.dataset.view)); if (x) openViewer(x.photos.map(id => photoUrl(id)), 0); return; }
        const b = e.target.closest('[data-entry]');
        if (!b) return;
        const entry = st.data.entries.find(x => x.id === Number(b.dataset.entry));
        if (entry && canEdit(entry)) startEdit(entry);
    });
    $('list').addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.it.mine')) { e.preventDefault(); e.target.click(); } });

    // ==========================================
    // 관리자: 사용자 허락
    // ==========================================
    async function loadPeople() {
        const { status, data } = await get('/api/ledger/admin');
        if (status === 200) renderPeople(data);
    }
    // 가입 요청 허락·기능 켜기는 관리자 페이지(/admin/)에서. 여기는 기다리는 사람 수만 알려 줌
    function renderPeople(data) {
        const n = data.pending.length;
        $('pending-count').hidden = !n;
        $('pending-count').textContent = n;
        $('set-dot').hidden = !n;
        $('set-dot').textContent = n;
        $('pending-note').textContent = (n ? `허락을 기다리는 사람이 ${n}명 있어요. ` : '')
            + '가입 요청 허락, 사람마다 쓸 기능(가계부·카드·근무표·메모·인테리어·홈)은 관리자 페이지에서 정해요.';
    }

    // ==========================================
    // 결제 알림 자동 기록: 확인 대기함·내 휴대폰 연결·가게 이름 규칙
    // ==========================================
    // 확정·버리기는 누르자마자 줄을 숨기고(ibGone) 서버 답은 뒤에서. 답이 늦게 오거나 순서가 바뀌어도 예전 목록으로 되돌아가지 않게
    // 요청마다 번호(ibSeq)를 매겨 마지막으로 그린 것(ibShown)보다 앞선 답은 그리지 않음.
    // ibGone: id → 0(서버에 보내는 중) 또는 끝났을 때의 번호 (그 뒤에 보낸 요청의 답이 오면 더 숨길 필요 없음)
    let ibSeq = 0, ibShown = 0;
    const ibGone = new Map(), ibKeep = {}, ibDiscarding = {};
    function ibAccept(seq) {
        if (seq < ibShown) return false;
        ibShown = seq;
        for (const [id, s] of ibGone) if (s && seq > s) ibGone.delete(id);
        return true;
    }
    async function loadInbox() {
        const seq = ++ibSeq;
        const { status, data } = await get('/api/ledger/inbox');
        if (status !== 200 || !ibAccept(seq)) return;
        st.inbox = data.items; st.rules = data.rules; st.names = data.names || []; st.hook = data.hook; st.hookBase = data.hook_base; st.discarded = data.discarded || [];
        st.parseRules = data.parse_rules || []; st.unread = data.unread || []; st.parseSettings = data.parse_settings || null;
        if (data.send) st.send = data.send;
        renderApp(data.app);
        renderInbox(); renderAuto();
    }
    function applyInbox(data) {
        if (data.items) st.inbox = data.items;
        if (data.rules) st.rules = data.rules;
        if (data.names) st.names = data.names;
        if (data.discarded) st.discarded = data.discarded;
        if (data.parse_rules) st.parseRules = data.parse_rules;
        if (data.unread) st.unread = data.unread;
        if (data.parse_settings) st.parseSettings = data.parse_settings;
        if (data.send) st.send = data.send;
        renderInbox(); renderAuto();
    }
    const expenseCats = () => (st.data ? st.data.categories.filter(c => c.kind !== 'income') : []);
    function ruleFor(merchant) {
        const key = (merchant || '').replace(/\(주\)|㈜|주식회사|\s+/g, '').toLowerCase();
        return st.rules.find(r => key.includes(r.pattern.replace(/\s+/g, '').toLowerCase()));
    }
    function suggestPattern(merchant) {
        const words = (merchant || '').replace(/\(주\)|㈜|주식회사/g, '').trim().split(/\s+/);
        if (words.length >= 2 && /(점|지점|역점|센터)$/.test(words[words.length - 1])) words.pop();
        return (words[0] && words[0].length >= 2 ? words[0] : words.join(' ')).slice(0, 20);
    }
    // 버린 알림 (최근 30일, 최근 버린 순): 설정 > 버린 알림 탭에만 (탭에 개수), 되살리면 대기함으로
    function renderTrash() {
        const list = st.discarded || [];
        $('tab-trash-n').hidden = !list.length;
        $('tab-trash-n').textContent = list.length;
        if (!list.length) { $('trash-list').innerHTML = '<p class="none">버린 알림이 없어요.</p>'; return; }
        const ago = at => {
            const min = Math.max(0, Math.round((Date.now() - new Date(at.replace(' ', 'T'))) / 60000));
            return min < 1 ? '방금' : min < 60 ? `${min}분 전` : min < 1440 ? `${Math.floor(min / 60)}시간 전` : `${Math.floor(min / 1440)}일 전`;
        };
        // YeYe홈 앱 1.9 이상 안에서만: '이런 알림 안 받기' → 앱의 낱말 고르기 창 (무시할 표현은 휴대폰에만 저장)
        const canIgnore = appCanIgnore();
        $('trash-list').innerHTML = list.map(x => `
            <div class="tr"><div class="m"><b>${x.cancel ? '취소 ' : ''}${won(x.amount)}</b> ${esc(x.merchant || '가게 이름 없음')}
                <small>${+x.used_on.slice(5, 7)}/${+x.used_on.slice(8)} ${esc(x.used_time)} · ${esc(x.card || '카드')} · ${ago(x.discarded_at)} ${x.taken_by ? `${esc(x.taken_by)}님이 확정해서 뺌` : x.sent_to ? `${esc(x.sent_to)}님에게 보냄` : '버림'}</small></div>
                <span class="bt">${canIgnore && x.raw ? `<button type="button" data-ignore="${x.id}">이런 알림 안 받기</button>` : ''}
                <button type="button" data-restore="${x.id}">되살리기</button></span></div>`).join('');
    }
    function appCanIgnore() { try { return !!window.LedgerApp && typeof window.LedgerApp.pickIgnore === 'function'; } catch (e) { return false; } }
    $('trash-list').addEventListener('click', async e => {
        const ig = e.target.closest('[data-ignore]');
        if (ig) {
            const x = (st.discarded || []).find(d => d.id === Number(ig.dataset.ignore));
            try { if (x) window.LedgerApp.pickIgnore(x.raw); } catch (err) { /* 예전 앱 */ }
            return;
        }
        const b = e.target.closest('[data-restore]');
        if (b && await inboxPost({ action: 'restore', id: Number(b.dataset.restore) })) { ibGone.delete(Number(b.dataset.restore)); renderInbox(); }
    });
    // 버린 직후·따로 나눈 직후 5초 동안 '되돌리기' (undoAction: 누르면 할 일)
    let undoTimer = null, undoAction = null;
    function showUndoMsg(msg, action) {
        clearTimeout(undoTimer);
        $('undo-msg').textContent = msg;
        undoAction = action;
        $('undo').hidden = false;
        undoTimer = setTimeout(() => { $('undo').hidden = true; undoAction = null; }, 5000);
    }
    function showUndo(item) {
        const id = item.id;
        showUndoMsg(`'${item.merchant || '가게 이름 없음'} ${won(item.amount)}'을 버렸어요`, async () => {
            if (ibDiscarding[id]) await ibDiscarding[id];   // 버리기를 아직 보내는 중이면 끝난 뒤에 되살림
            if (await inboxPost({ action: 'restore', id })) { ibGone.delete(id); renderInbox(); }
        });
    }
    $('undo-btn').addEventListener('click', async () => {
        clearTimeout(undoTimer);
        $('undo').hidden = true;
        const action = undoAction;
        undoAction = null;
        if (action) await action();
    });

    // 대기함 항목은 늘 고치는 모드: 금액·가게·날짜 칸이 열려 있고, 칸을 벗어나면 바로 저장, 확정하면 고친 값으로 기록.
    // 아직 저장하지 않은 칸(st.ibDirty)은 1분마다 대기함을 새로 받아 다시 그려도 친 값 그대로.
    // 분류 칩 끝의 '＋ 새 분류'로 그 항목 안에서 지출 분류를 만들고 바로 고름 (st.newCatFor)
    const ibField = (id, f) => $(`ib-${f}-${id}`);
    function ibValues(id) {
        const a = ibField(id, 'amount');
        if (!a) return null;
        return { amount: parseInt((a.value || '').replace(/[^0-9]/g, ''), 10) || 0, merchant: ibField(id, 'merchant').value, used_on: ibField(id, 'date').value };
    }
    const ibChanged = (item, v) => !!v && (v.amount !== item.amount || v.merchant.trim().replace(/\s+/g, ' ') !== (item.merchant || '') || v.used_on !== item.used_on);
    const markDirty = input => { const b = input.closest('[data-item]'); if (b) st.ibDirty[b.dataset.item] = true; };
    function nbPreviewHtml() {
        const c = st.newCat.color, name = esc(st.newCat.name.trim() || '새 분류');
        return c ? `<span class="chip" style="cursor:default;background:${chipBg(c)};color:${chipFg(c)}"><span class="dot" style="background:${c}"></span>${name}</span>`
            : `<span class="hint">색을 고르면 미리 보여요</span>`;
    }
    // ↪ 다른 사람에게 보내기: 줄 둘째 줄(날짜·카드) 오른쪽 ↪ ✓ ✕ 중 하나. 누르면 줄 바로 아래에 함께 쓰는 사람(나 빼고) 칩,
    // 하나를 누르면 바로 그 사람 대기함으로 (내 것은 버린 알림으로)
    const sendTargets = () => ((st.data && st.data.members) || []).filter(m => !st.me || m.id !== st.me.id);
    function sendPicker(x) {
        if (st.ibSend !== x.id) return '';
        return `<div class="ib-pick"><span class="q">누구에게 보낼까요?</span>
            ${sendTargets().map(m => `<button type="button" class="pp" data-ib-to="${m.id}">${esc(m.name)}</button>`).join('')}
            <button type="button" class="pp rule" data-ib-always>이런 알림은 늘 ›</button>
            <button type="button" class="pp cancel" data-ib-send-cancel>취소</button></div>`;
    }
    /** 보내기: 줄을 바로 숨기고 보냄 (고친 금액·가게·날짜도 함께). 거절되면 줄을 되돌림 */
    async function sendIb(item, to) {
        const id = item.id, v = item.cancel ? null : ibValues(id), wasOpen = st.ibOpen.has(id);
        const name = (sendTargets().find(m => m.id === to) || {}).name || '';
        st.ibSend = null; ibGone.set(id, 0); st.ibOpen.delete(id); renderInbox();
        const data = await inboxPost({ action: 'send', id, to, ...(ibChanged(item, v) ? v : {}) });
        if (!data) { ibGone.delete(id); if (wasOpen) st.ibOpen.add(id); renderInbox(); return; }
        ibGone.set(id, ibSeq); delete st.ibDirty[id]; delete ibKeep[id];
        renderInbox();
        $('inbox-msg').textContent = `↪ '${item.merchant || '가게 이름 없음'} ${won(item.amount)}'을 ${data.sent_to || name}님에게 보냈어요`;
        $('inbox-msg').classList.add('ok');
    }
    const ibItems = () => (st.inbox || []).filter(x => !ibGone.has(x.id));
    /** 확인할 결제는 내역에서만 펼침. 달력·분석(과 달력에서 연 그날 내역)에서는 한 줄 — 몇 건만 쌓여도 달력·그래프가 한 화면 넘게 밀려 메뉴를 눌러도 그대로인 것 같았음 */
    function foldInbox() {
        const n = ibItems().length, page = inboxOpen(), fold = !page && (st.view !== 'list' || !!st.dayFrom);
        $('inbox-sec').hidden = fold || (!n && !page);
        $('ib-bar').hidden = !fold || !n;
        $('ib-bar-n').textContent = n;
    }
    function renderInbox() {
        renderTrash(); renderTaken();
        const items = ibItems();
        // 다시 그려도 그대로 둘 것: 저장 전인 칸 값(확정이 거절돼 다시 보일 때는 숨기기 전에 적어 둔 값), 새 분류 이름, 커서가 있던 칸
        const typed = {};
        items.forEach(x => {
            if (!st.ibDirty[x.id]) return;
            if (ibField(x.id, 'amount')) typed[x.id] = { amount: ibField(x.id, 'amount').value, merchant: ibField(x.id, 'merchant').value, used_on: ibField(x.id, 'date').value };
            else if (ibKeep[x.id]) typed[x.id] = ibKeep[x.id];
        });
        if (st.newCatFor != null && $('nb-name')) st.newCat.name = $('nb-name').value;
        if (st.newCatFor != null && !items.some(x => x.id === st.newCatFor)) st.newCatFor = null;
        const act = document.activeElement;
        const focus = act && act.id && $('inbox').contains(act) ? act.id : '';
        foldInbox();
        $('inbox-count').textContent = items.length;
        $('ib-page-n').textContent = items.length ? `${items.length}건` : '';
        $('ib-empty').hidden = !!items.length;
        $('inbox-all').hidden = !items.length;
        if (!items.length) $('inbox').innerHTML = '';
        if (!items.length || !st.data) return;
        $('inbox').innerHTML = items.map(x => {
            const day = `${+x.used_on.slice(5, 7)}/${+x.used_on.slice(8)}`;
            const t = typed[x.id];
            const shop = t ? t.merchant : x.merchant;
            const rule = !x.cancel && ruleFor(shop);
            // 고른 분류가 없으면 지난 기록의 추천 (같은 가게로 가장 많이 쓴 분류, 그대로 확정하면 그 분류로)
            const sug = !x.cancel && x.category_id == null && x.suggest && catOf(x.suggest.category_id).id != null ? x.suggest : null;
            const cat = x.category_id != null ? x.category_id : sug ? sug.category_id : null;
            const open = st.ibOpen.has(x.id);
            let note;
            if (x.cancel) note = x.match ? `<span class="note bad">${+x.match.used_on.slice(5, 7)}/${+x.match.used_on.slice(8)} 같은 결제를 찾았어요 · 확정하면 지워요</span>`
                : '<span class="note bad">맞는 기록이 없어요 · 확정하면 알림만 지워요</span>';
            else if (sug) note = `<span class="note rec">추천 ${esc(catOf(sug.category_id).name)} · '${esc(sug.memo)}' ${sug.count}번</span>`;
            else if (x.category_id == null) note = '<span class="note">분류를 골라 주세요</span>';
            else note = rule && rule.category_id === x.category_id ? `<span class="note">규칙 "${esc(rule.pattern)}" → ${esc(catOf(x.category_id).name)}</span>` : '';
            const c = cat != null ? catOf(cat) : null;
            // 금액이 비슷한(10%·1,000원 안) 반복 결제가 앞뒤 3일 안에 있음 (알림 이름이 달라도): 두 번 기록하지 않게 버리기 쉽게. 금액이 다르면 차이도
            const rr = !x.cancel && x.recurring;
            const rpDiff = rr && rr.diff ? ` · ${won(Math.abs(rr.diff))} ${rr.diff > 0 ? '더 나옴' : '덜 나옴'}` : '';
            const rp = (x.shared ? `<div class="ib-sent">⇄ ${x.sent_by ? `${esc(x.sent_by)}님과 같이 받은 결제예요` : `${esc(x.shared)}님 대기함에도 있어요`} · 먼저 확정한 사람 것으로 적어요</div>`
                : x.sent_by ? `<div class="ib-sent">↪ ${esc(x.sent_by)}님이 보낸 결제예요</div>` : '')
                + (rr ? `<div class="ib-rp">🔁 ${md(rr.used_on)}에 '${esc(rr.memo || '반복 결제')}'(으)로 ${rr.done ? '이미 기록됨' : '기록될 예정'}${rpDiff} · 버려도 돼요</div>` : '')
                + mergedLine(x);
            // 두 줄: 윗줄 가게 이름(넓게)·금액, 아랫줄 날짜·카드·분류와 오른쪽에 ↪ 보내기 · ✓ 확정 · ✕ 버리기
            const row = `<div class="ib-row" data-ib-toggle role="button" tabindex="0" aria-expanded="${open}">
                ${c ? catIcon(c) : `<span class="ci none" aria-hidden="true">${x.cancel ? '↩' : '?'}</span>`}
                <span class="ib-m">
                    <span class="ib-l1"><span class="shop">${esc(shop || '가게 이름 없음')}</span>
                        <span class="amt${x.cancel ? ' cancel' : ''}">${x.cancel ? '취소 ' : ''}${won(x.amount)}</span></span>
                    <span class="ib-l2"><small>${day} ${esc(x.used_time)} · ${esc(x.card || '카드')}${x.installments > 1 ? ` · <b class="inst-mark">${x.installments}개월 할부</b>` : ''}${c ? ` · ${esc(c.name)}` : ''}</small>
                        <span class="ib-acts">${sendTargets().length ? `<button type="button" class="ib-send${st.ibSend === x.id ? ' on' : ''}" data-ib-send aria-label="다른 사람에게 보내기" aria-expanded="${st.ibSend === x.id}">↪</button>` : ''}
                        <button type="button" class="ib-ok" data-ib-ok aria-label="${x.cancel ? '취소 확정' : '확정'}"${!x.cancel && cat == null ? ' disabled' : ''}>✓</button>
                        <button type="button" class="ib-x" data-ib-del aria-label="버리기">✕</button></span></span>
                </span></div>${sendPicker(x)}`;
            // 접힌 채로도 분류는 바로 고를 수 있게: 분류가 없으면 줄 아래에 분류 한 줄 (옆으로 밀기)
            const quick = !x.cancel && cat == null ? `<div class="ib-quick">${expenseCats().map(c => `<span class="chip" data-ib-cat="${c.id}"
                style="background:${chipBg(c.color)};color:${chipFg(c.color)}">${esc(iconOf(c))} ${esc(c.name)}</span>`).join('')}</div>` : '';
            const names = namesRow(x, shop, cat);
            if (!open) return `<div class="ib${ibFlash === x.id ? ' flash' : ''}" data-item="${x.id}">${row}${rp}${names}${quick}</div>`;
            // 금액·가게 칸 오른쪽 X: 한 번에 지우고 바로 입력 (글자가 있을 때만 보임). 휴대폰은 윗줄 금액·날짜, 아랫줄 가게 한 줄 전부
            const fields = x.cancel ? '' : `<div class="edit">
                <span class="clr-wrap e-amt"><input id="ib-amount-${x.id}" data-f="amount" inputmode="numeric" value="${esc(t ? t.amount : x.amount.toLocaleString('ko-KR'))}" placeholder="금액" aria-label="금액">
                    <button type="button" class="clr" data-clear="ib-amount-${x.id}" aria-label="금액 지우기">✕</button></span>
                <span class="clr-wrap e-shop"><input id="ib-merchant-${x.id}" data-f="merchant" value="${esc(shop)}" maxlength="60" placeholder="가게 이름" aria-label="가게" autocomplete="off">
                    <button type="button" class="clr" data-clear="ib-merchant-${x.id}" aria-label="가게 이름 지우기">✕</button><div class="dd" hidden></div></span>
                <input id="ib-date-${x.id}" data-f="date" class="e-date" type="date" value="${esc(t ? t.used_on : x.used_on)}" aria-label="날짜"></div>
                <span class="note">가게 이름을 고치면 분류와 함께 기억해 두고, 다음에 같은 가게 알림이 오면 그 이름·분류로 바꿔요</span>`;
            const chips = x.cancel ? '' : `<div class="cats">${expenseCats().map(c => `<span class="chip${c.id === cat ? ' on' : ''}" data-ib-cat="${c.id}"
                style="background:${chipBg(c.color)};color:${chipFg(c.color)}"><span class="dot" style="background:${c.color}"></span>${esc(c.name)}</span>`).join(' ')}
                <span class="chip add${st.newCatFor === x.id ? ' on' : ''}" data-nb-open role="button" tabindex="0">＋ 새 분류</span></div>`;
            const newCat = st.newCatFor === x.id ? `<div class="nb">
                <input id="nb-name" value="${esc(st.newCat.name)}" maxlength="12" placeholder="새 분류 이름 (예: 생활용품)" aria-label="새 분류 이름" autocomplete="off">
                <div class="pal">${palHtml(st.newCat.color, 'data-nb-color')}</div>
                <div class="nb-act"><button type="button" class="small primary" data-nb-save>만들고 고르기</button><button type="button" class="small" data-nb-cancel>취소</button>
                    <span id="nb-prev">${nbPreviewHtml()}</span></div>
                <p class="msg" id="nb-msg">${esc(st.newCat.msg || '')}</p></div>` : '';
            const canRule = !x.cancel && cat != null && shop && !(rule && rule.category_id === cat);
            // 앱 안이면 이 알림 원문으로 바로 거를 표현 고르기 (앱의 '이런 알림 안 받기' 창)
            const canIgnore = appCanIgnore() && x.raw;
            const btns = (canRule ? `<button type="button" class="small" data-ib-rule>"${esc(suggestPattern(shop))}"는 늘 ${esc(catOf(cat).name)}</button>` : '')
                + (canIgnore ? '<button type="button" class="small" data-ib-ignore>이런 알림 안 받기</button>' : '')
                + (x.raw ? '<button type="button" class="small" data-ib-parse>🧩 이 알림 읽는 법 고치기</button>' : '');
            // 기억한 이름이 미리 들어간 결제: 이 가게(알림의 원래 이름)는 자동 추천 끄기 (네이버페이처럼 가게가 매번 다른 곳)
            const offBox = x.auto_name && x.original ? `<div class="ib-off"><span>'${esc(x.original)}' 결제는 가게가 매번 달라요?</span>
                <button type="button" class="small" data-ib-off>이 가게 자동 추천 끄기</button></div>` : '';
            return `<div class="ib open" data-item="${x.id}">${row}${rp}${names}<div class="body">
                ${note}${fields}${offBox}${chips}${newCat}${(x.notices || []).length ? noticesHtml(x) : `<span class="raw">${esc(x.raw)}</span>`}
                ${btns ? `<div class="btns">${btns}</div>` : ''}</div></div>`;
        }).join('');
        if (focus && $(focus)) $(focus).focus();
    }
    // 전에 바꾼 가게 이름이 여럿이면 줄 아래에 '이름 · 분류' 칩 (서버가 가장 많이 쓴 것을 미리 넣어 둠, 원래 이름도 끝에).
    // 누르면 이름·분류가 함께 바뀌고 칩 줄은 사라짐 (✓로 확정)
    const ibNamePicked = new Set();
    function namesRow(x, shop, cat) {
        const ns = x.names || [];
        if (x.cancel || ns.length < 2 || ibNamePicked.has(x.id)) return '';
        return `<div class="ib-names"><span class="cap">전에 바꾼 이름</span><div class="list">${ns.map((n, i) => {
            const c = n.category_id != null ? catOf(n.category_id) : null, has = c && c.id != null;
            const on = n.name === shop && (n.category_id == null || n.category_id === cat);
            const style = has ? ` style="background:${chipBg(c.color)};color:${chipFg(c.color)}"` : '';
            return `<span class="chip nm${on ? ' on' : ''}${has ? '' : ' plain'}" data-ib-name="${i}" role="button" tabindex="0"${style}>${has ? `${esc(iconOf(c))} ` : ''}${esc(n.name)}${n.original ? ' <i>(원래 이름)</i>' : ''}${has ? ` · ${esc(c.name)}` : ''}</span>`;
        }).join('')}</div></div>`;
    }
    async function pickIbName(item, i) {
        const n = (item.names || [])[i];
        if (!n) return;
        ibNamePicked.add(item.id);
        const before = { merchant: item.merchant, category_id: item.category_id };
        const extra = { merchant: n.name, ...(n.category_id != null ? { category_id: n.category_id } : {}) };
        const f = ibField(item.id, 'merchant');
        if (f) f.value = n.name;
        Object.assign(item, extra); renderInbox();
        if (!await saveIbFields(item.id, extra)) {
            ibNamePicked.delete(item.id);
            const now = (st.inbox || []).find(x => x.id === item.id);
            if (now) { Object.assign(now, before); if (f) f.value = before.merchant; renderInbox(); }
        }
    }
    // 같은 결제로 묶인 알림 (서버가 네이버페이·카드사 알림처럼 같은 금액이 5분 안에 다른 곳에서 오면 한 줄로 묶음):
    // 줄 아래 파란 한 줄, 펼치면 원문 칸 자리에 받은 알림 모두 ('이 내용으로'·'따로 나누기')
    function mergedLine(x) {
        const m = x.merged || [];
        if (!m.length) return '';
        const names = [...new Set(m)].map(esc).join('·');
        return `<div class="ib-mg">🔗 ${names} 알림${m.length > 1 ? ` ${m.length}개` : ''}도 같은 결제라 묶었어요</div>`;
    }
    function noticesHtml(x) {
        return `<div class="src"><div class="src-h">받은 알림 ${x.notices.length}개</div>${x.notices.map(n => `<div class="src-i">
            <div class="src-t">${esc(n.source)}${n.base ? '<span class="base">이 내용으로</span>' : ''}<span class="time">${esc(n.time)}</span></div>
            <p>${esc(n.raw)}</p>
            ${n.base ? '' : `<div class="src-a"><button type="button" data-ib-use="${n.id}">이 내용으로</button><button type="button" data-ib-split="${n.id}">따로 나누기</button></div>`}
            </div>`).join('')}</div>`;
    }
    // 따로 나눈 알림의 새 줄을 잠깐 파란 테두리로
    let ibFlash = null, ibFlashTimer = null;
    async function splitNotice(item, noticeId) {
        const n = (item.notices || []).find(v => v.id === noticeId);
        // 줄의 대표 알림을 나누면 서버가 대표 내용으로 쓰던 알림(없으면 다음으로 받은 알림)에 줄을 넘김 → 되돌리기는 그 줄로
        const others = (item.notices || []).filter(v => v.id !== noticeId);
        const into = noticeId === item.id ? (others.find(v => v.base) || others[0] || {}).id : item.id;
        if (!n || into == null) return;
        if (noticeId === item.id && st.ibOpen.delete(item.id)) st.ibOpen.add(into);
        if (!await inboxPost({ action: 'split', id: noticeId })) return;
        clearTimeout(ibFlashTimer);
        ibFlash = noticeId;
        renderInbox();
        ibFlashTimer = setTimeout(() => { ibFlash = null; renderInbox(); }, 1600);
        showUndoMsg(`${n.source} 알림을 따로 나눴어요`, async () => {
            ibFlash = null;
            await inboxPost({ action: 'merge', id: noticeId, into, base: n.base });
        });
    }
    async function inboxPost(body) {
        $('inbox-msg').textContent = ''; $('inbox-msg').classList.remove('ok');
        const seq = ++ibSeq;
        let res;
        try { res = await post('/api/ledger/inbox', body); } catch (e) { res = { status: 0, data: { message: '연결이 안 돼요. 잠시 뒤 다시 해 주세요.' } }; }
        const { status, data } = res;
        if (status !== 200) { $('inbox-msg').textContent = msgOf(data); return null; }
        if (ibAccept(seq)) applyInbox(data);
        return data;
    }
    /** 칸을 벗어날 때: 바뀐 금액·가게·날짜를 바로 저장 (extra: 함께 바꿀 분류). 저장했으면 true */
    async function saveIbFields(id, extra) {
        const item = (st.inbox || []).find(x => x.id === id), v = ibValues(id);
        if (!item || (!ibChanged(item, v) && !extra)) { delete st.ibDirty[id]; return true; }
        if (!await inboxPost({ action: 'update', id, ...(ibChanged(item, v) ? v : {}), ...(extra || {}) })) return false;
        delete st.ibDirty[id];
        return true;
    }
    /** ✓ 확정: 줄을 바로 숨기고 보냄. 답에 지금 화면의 기록이 함께 와서 목록·합계도 한 번에. 거절되면 줄을 그대로 되돌림 */
    async function confirmIb(item) {
        const id = item.id, v = item.cancel ? null : ibValues(id), wasOpen = st.ibOpen.has(id);
        if (st.ibDirty[id] && ibField(id, 'amount')) ibKeep[id] = { amount: ibField(id, 'amount').value, merchant: ibField(id, 'merchant').value, used_on: ibField(id, 'date').value };
        ibGone.set(id, 0); st.ibOpen.delete(id); renderInbox();
        const data = await inboxPost({ action: 'confirm', id, ...(ibChanged(item, v) ? v : {}), view: viewNow() });
        if (!data) { ibGone.delete(id); if (wasOpen) st.ibOpen.add(id); renderInbox(); return; }
        ibGone.set(id, ibSeq); delete st.ibDirty[id]; delete ibKeep[id];
        renderInbox();
        if (data.state) applyState(data.state); else load();
    }
    /** ✕ 버리기: 줄을 바로 숨기고 '되돌리기'도 바로. 거절되면 되돌림 */
    function discardIb(item) {
        const id = item.id, wasOpen = st.ibOpen.has(id);
        ibGone.set(id, 0); st.ibOpen.delete(id); renderInbox();
        showUndo(item);
        const p = ibDiscarding[id] = inboxPost({ action: 'discard', id }).then(data => {
            delete ibDiscarding[id];
            if (!data) { ibGone.delete(id); if (wasOpen) st.ibOpen.add(id); clearTimeout(undoTimer); $('undo').hidden = true; renderInbox(); return; }
            ibGone.set(id, ibSeq); delete st.ibDirty[id];
            renderInbox();
        });
        return p;
    }
    /** 분류 칩: 바로 고른 것으로 보이고 저장은 뒤에서. 거절되면 원래 분류로 */
    async function pickIbCat(item, catId) {
        const before = item.category_id;
        item.category_id = catId; renderInbox();
        if (!await saveIbFields(item.id, { category_id: catId })) {
            const now = (st.inbox || []).find(x => x.id === item.id);
            if (now && now.category_id === catId) { now.category_id = before; renderInbox(); }
        }
    }
    async function createIbCategory(id) {
        const name = $('nb-name').value.trim();
        st.newCat.name = name;
        const msg = t => { st.newCat.msg = t; $('nb-msg').textContent = t; };
        if (!name) return msg('이름을 넣어 주세요.');
        if (!st.newCat.color) return msg('색을 골라 주세요.');
        const { status, data } = await post('/api/ledger/category', { action: 'add', name, color: st.newCat.color, kind: 'expense' });
        if (status !== 200) return msg(msgOf(data));
        st.newCatFor = null;
        await load();                                   // 새 분류를 받아 옴 (지출 입력·다른 항목에서도 바로)
        await saveIbFields(id, { category_id: data.id });
    }
    $('inbox').addEventListener('click', async e => {
        const clear = e.target.closest('[data-clear]');
        if (clear) {
            const input = $(clear.dataset.clear);
            input.value = '';
            input.focus();
            markDirty(input);
            if (input.dataset.f === 'merchant') { st.ibDdQuiet = false; renderIbDd(input); }
            return;
        }
        const box = e.target.closest('[data-item]');
        if (!box) return;
        const id = Number(box.dataset.item), item = st.inbox.find(x => x.id === id);
        if (!item) return;
        if (e.target.closest('[data-ib-ignore]')) { try { window.LedgerApp.pickIgnore(item.raw); } catch (err) { /* 예전 앱 */ } return; }
        if (e.target.closest('[data-ib-parse]')) { openParseFor(item); return; }
        if (e.target.closest('[data-ib-off]')) { await nameOffIb(item); return; }
        const use = e.target.closest('[data-ib-use]');
        if (use) { await saveIbFields(id); delete st.ibDirty[id]; await inboxPost({ action: 'use', id, notice: Number(use.dataset.ibUse) }); return; }
        const split = e.target.closest('[data-ib-split]');
        if (split) { await saveIbFields(id); await splitNotice(item, Number(split.dataset.ibSplit)); return; }
        const sw = e.target.closest('[data-nb-color]');
        if (sw) { st.newCat.color = sw.dataset.nbColor; st.newCat.msg = ''; renderInbox(); return; }
        if (e.target.closest('[data-nb-open]')) {
            st.newCatFor = st.newCatFor === id ? null : id;
            st.newCat = { name: '', color: null, msg: '' };
            renderInbox();
            if (st.newCatFor != null) $('nb-name').focus();
            return;
        }
        if (e.target.closest('[data-nb-cancel]')) { st.newCatFor = null; renderInbox(); return; }
        if (e.target.closest('[data-nb-save]')) { await createIbCategory(id); return; }
        const chip = e.target.closest('[data-ib-cat]');
        if (chip) { await pickIbCat(item, Number(chip.dataset.ibCat)); return; }
        const nm = e.target.closest('[data-ib-name]');
        if (nm) { await pickIbName(item, Number(nm.dataset.ibName)); return; }
        // 확정은 고친 금액·가게·날짜도 함께 (서버가 고친 뒤 확정)
        if (e.target.closest('[data-ib-ok]')) { await confirmIb(item); return; }
        if (e.target.closest('[data-ib-del]')) { await discardIb(item); return; }
        if (e.target.closest('[data-ib-send]')) { st.ibSend = st.ibSend === id ? null : id; renderInbox(); return; }
        if (e.target.closest('[data-ib-send-cancel]')) { st.ibSend = null; renderInbox(); return; }
        const to = e.target.closest('[data-ib-to]');
        if (to) { await sendIb(item, Number(to.dataset.ibTo)); return; }
        // '이런 알림은 늘': 이 결제의 알림 글(대표 내용 알림)을 본보기로 설정 > 상대방에게 보내기의 규칙 만들기 ('늘 카페'는 아래 data-ib-rule)
        if (e.target.closest('[data-ib-always]')) {
            const base = (item.notices || []).find(n => n.base);
            st.ibSend = null; renderInbox();
            if (inboxOpen()) $('app').classList.remove('inbox-open');   // 결제 확인 화면이 설정을 가리지 않게 (뒤로 가면 popstate가 다시 엶)
            openSettings('send'); srOpen(null, base ? base.raw : item.raw);
            return;
        }
        // 줄(가게·금액)을 누르면 펼치고 접기 (칸 값은 접기 전에 저장)
        if (e.target.closest('[data-ib-toggle]')) {
            if (st.ibOpen.has(id)) { await saveIbFields(id); st.ibOpen.delete(id); } else st.ibOpen.add(id);
            renderInbox();
            return;
        }
        // '"가게"는 늘 카페': 가게 규칙 (다음부터 그 가게는 이 분류로)
        if (e.target.closest('[data-ib-rule]')) {
            const cat = item.category_id != null ? item.category_id : item.suggest ? item.suggest.category_id : null;
            const v = ibValues(id);
            const { status, data } = await post('/api/ledger/rule', { action: 'add', pattern: suggestPattern(v ? v.merchant : item.merchant), category_id: cat });
            if (status !== 200) { $('inbox-msg').textContent = msgOf(data); return; }
            applyInbox(data);
        }
    });
    // '이 가게 자동 추천 끄기': 그 가게의 대기 결제가 모두 알림의 원래 이름으로 돌아감 (5초 동안 되돌리기, 다시 켜기는 설정 > 가게 이름)
    async function nameOffIb(item) {
        if (!await saveIbFields(item.id)) return;
        delete ibKeep[item.id];
        const { status, data } = await post('/api/ledger/rule', { action: 'name_off', id: item.id, off: true });
        if (status !== 200) { $('inbox-msg').textContent = msgOf(data); return; }
        const f = ibField(item.id, 'merchant');
        if (f) f.value = item.original;
        applyInbox(data);
        const key = data.key;
        showUndoMsg(`'${item.original}' 자동 추천을 껐어요 · 설정 › 가게 이름에서 다시 켤 수 있어요`, async () => {
            const r = await post('/api/ledger/rule', { action: 'name_off', key, off: false });
            if (r.status !== 200) { $('inbox-msg').textContent = msgOf(r.data); return; }
            applyInbox(r.data);
        });
    }
    // 칸을 벗어나면(또는 날짜를 고르면) 바로 저장
    $('inbox').addEventListener('change', e => {
        if (!e.target.dataset || !e.target.dataset.f) return;
        saveIbFields(Number(e.target.closest('[data-item]').dataset.item));
    });
    // 대기함 가게 칸 자동완성: 누르면 최근 메모, 치면 지난 메모 전체에서. 고르면 가게 이름이 그 메모로,
    // 분류를 아직 안 골랐으면(추천 포함) 그 메모의 지출 분류도 함께
    st.ibDdIndex = -1;
    const isShop = el => !!el && !!el.dataset && el.dataset.f === 'merchant';
    const ddOf = input => input.parentElement.querySelector('.dd');
    function renderIbDd(input) {
        if (!isShop(input)) return;
        const dd = ddOf(input), list = memoSearch(input.value, 'expense');
        // 고른 직후(다시 그려 커서가 돌아와도)는 닫아 둠, 다시 치거나 누르면 열림
        if (!list.length || document.activeElement !== input || st.ibDdQuiet) { dd.hidden = true; return; }
        dd.innerHTML = (input.value.trim() ? '' : '<div class="dd-h">최근 메모</div>')
            + list.map((m, i) => memoItemHtml(m, input.value, `data-ibmemo="${i}"`, i === st.ibDdIndex)).join('');
        dd.hidden = false;
    }
    async function useIbMemo(i, input) {
        const m = memoSearch(input.value, 'expense')[i];
        if (!m) return;
        input.value = m.memo;
        ddOf(input).hidden = true;
        st.ibDdIndex = -1;
        st.ibDdQuiet = true;
        markDirty(input);
        const id = Number(input.closest('[data-item]').dataset.item), item = (st.inbox || []).find(x => x.id === id);
        const useCat = item && !item.cancel && item.category_id == null && st.data.categories.some(c => c.id === m.category_id && c.kind === 'expense');
        await saveIbFields(id, useCat ? { category_id: m.category_id } : null);
    }
    $('inbox').addEventListener('focusin', e => { if (isShop(e.target)) { st.ibDdIndex = -1; renderIbDd(e.target); } });
    $('inbox').addEventListener('pointerdown', e => { if (isShop(e.target)) { st.ibDdQuiet = false; const t = e.target; setTimeout(() => renderIbDd(t), 0); } });
    $('inbox').addEventListener('focusout', e => { if (isShop(e.target)) ddOf(e.target).hidden = true; });
    $('inbox').addEventListener('keydown', e => {
        if (e.target.id === 'nb-name' && e.key === 'Enter') { e.preventDefault(); createIbCategory(Number(e.target.closest('[data-item]').dataset.item)); return; }
        if (!e.target.dataset || !e.target.dataset.f) return;
        const open = isShop(e.target) && !ddOf(e.target).hidden;
        if (!open) { if (e.key === 'Enter') { e.preventDefault(); e.target.blur(); } return; }   // Enter: 칸을 벗어나 저장
        const n = memoSearch(e.target.value, 'expense').length;
        if (e.key === 'ArrowDown' && n) { st.ibDdIndex = Math.min(n - 1, st.ibDdIndex + 1); renderIbDd(e.target); e.preventDefault(); }
        else if (e.key === 'ArrowUp' && n) { st.ibDdIndex = Math.max(0, st.ibDdIndex - 1); renderIbDd(e.target); e.preventDefault(); }
        else if (e.key === 'Enter') { e.preventDefault(); if (st.ibDdIndex >= 0) useIbMemo(st.ibDdIndex, e.target); else { ddOf(e.target).hidden = true; e.target.blur(); } }
        else if (e.key === 'Escape') { ddOf(e.target).hidden = true; }
    });
    // 누르는 순간 가게 칸에서 포커스가 빠져 목록이 닫히지 않게 mousedown에서 고름
    $('inbox').addEventListener('mousedown', e => {
        const b = e.target.closest('[data-ibmemo]');
        if (b) { e.preventDefault(); useIbMemo(Number(b.dataset.ibmemo), b.closest('.clr-wrap').querySelector('input')); }
    });
    $('inbox').addEventListener('input', e => {
        if (e.target.id === 'nb-name') { st.newCat.name = e.target.value; st.newCat.msg = ''; $('nb-prev').innerHTML = nbPreviewHtml(); return; }
        if (!e.target.dataset || !e.target.dataset.f) return;
        markDirty(e.target);
        if (isShop(e.target)) { st.ibDdIndex = -1; st.ibDdQuiet = false; renderIbDd(e.target); return; }
        if (e.target.dataset.f !== 'amount') return;
        const v = e.target.value.replace(/[^0-9]/g, '').slice(0, 10);
        e.target.value = v ? Number(v).toLocaleString('ko-KR') : '';
    });
    $('inbox-all').addEventListener('click', async () => {
        const data = await inboxPost({ action: 'confirm_all', view: viewNow() });
        if (data) { $('inbox-msg').textContent = data.confirmed ? '' : '분류를 고른 결제가 없어요'; if (data.state) applyState(data.state); else load(); }
    });

    // ---- YeYe홈 앱 안에서 열었을 때 (앱이 window.LedgerApp을 넣어 줌)
    const inApp = !!window.LedgerApp;
    if (inApp) document.documentElement.classList.add('in-app');
    const appConnected = () => { try { return !!window.LedgerApp.connected(); } catch (e) { return false; } };
    // 휴대폰 연결 카드: 앱 안이면 이 휴대폰 앱이 연결됐는지, 앱 밖이면 연결 주소(어느 휴대폰이든)가 있는지
    const lastText = h => h && h.last_used ? `마지막 알림 ${+h.last_used.slice(5, 7)}/${+h.last_used.slice(8, 10)} ${h.last_used.slice(11, 16)}` : '';
    function renderAppConnect() {
        const h = st.hook;
        let on, title, sub;
        if (inApp) {
            on = appConnected();
            $('app-hint').hidden = on || !!window.LedgerApp.setTheme;   // 1.70부터는 앱의 위쪽 안내 줄이 같은 말을 함
            let ver = '';
            try { ver = window.LedgerApp.version(); } catch (e) { /* 예전 앱 */ }
            title = on ? '이 휴대폰이 연결됐어요' : '아직 연결되지 않았어요';
            sub = on ? [`이 휴대폰 앱(${ver})`, lastText(h)].filter(Boolean).join(' · ') : '연결하면 결제 알림이 확인할 결제로 와요';
            $('app-connect-btn').textContent = on ? '다시 연결' : '연결하기';
            $('app-connect-btn').className = on ? 'wide app-only' : 'primary wide app-only';
        } else {
            on = !!h;
            title = on ? '휴대폰이 연결됐어요' : '아직 연결되지 않았어요';
            sub = on ? lastText(h) || '아직 받은 알림 없음' : '휴대폰에 YeYe홈 앱을 받아 연결하세요';
        }
        $('conn-card').classList.toggle('on', on);
        $('conn-ico').textContent = on ? '✓' : '!';
        $('conn-title').textContent = title;
        $('app-connect-state').textContent = sub;
        $('row-hook').textContent = on ? ['연결됨', lastText(h)].filter(Boolean).join(' · ') : '연결 안 됨';
        $('row-hook').classList.toggle('ok', on);
    }
    $('phone-settings-btn').addEventListener('click', () => {
        try { if (window.LedgerApp.openPhoneSettings) window.LedgerApp.openPhoneSettings(); else window.LedgerApp.openSettings(); } catch (e) { /* 예전 앱 */ }
    });
    $('app-connect-btn').addEventListener('click', async () => {
        if (st.hook && !window.confirm('새 연결 주소를 만들어 이 앱에 넣어요. 예전 연결 주소(다른 휴대폰·매크로드로이드)는 더 못 써요. 할까요?')) return;
        $('app-connect-btn').disabled = true;
        const { status, data } = await post('/api/ledger/hook-key', { action: 'create' });
        $('app-connect-btn').disabled = false;
        if (status !== 200) { $('app-connect-state').textContent = msgOf(data); return; }
        st.hook = data.hook;
        let ok = false;
        try { ok = window.LedgerApp.connect(data.url); } catch (e) { /* 예전 앱 */ }
        renderAuto();
        if (!ok) $('app-connect-state').textContent = '앱에 넣지 못했어요 · 앱을 새로 받아 주세요';
    });

    function renderAuto() {
        if (!st.data) return;
        renderAppConnect();
        const h = st.hook;
        const statusText = { saved: '정상', ignored: '결제 알림이 아니라 넘김', duplicate: '같은 알림이 또 와서 넘김', too_many: '너무 많이 와서 넘김', sent: '가족카드 결제라 바로 보냄', merged: '같은 결제로 묶음' };
        $('hook-state').textContent = !h ? '아직 연결 주소를 만들지 않았어요.'
            : `연결 주소 만든 때 ${h.created_at.slice(5, 16)} (…${h.hint}) · ${h.last_used ? `마지막으로 받은 알림 ${h.last_used.slice(5, 16)} · ${statusText[h.last_status] || h.last_status}` : '아직 받은 알림 없음'}`;
        $('hook-create').textContent = h ? '연결 주소 새로 만들기' : '연결 주소 만들기';
        const cats = expenseCats();
        const cur = $('rule-cat').value;
        $('rule-cat').innerHTML = cats.map(c => `<option value="${c.id}">${esc(iconOf(c))} ${esc(c.name)}</option>`).join('');
        if (cats.some(c => String(c.id) === cur)) $('rule-cat').value = cur;
        $('row-rules').textContent = st.rules.length || '';
        // 한 줄: 가게 글자 · 아이콘 분류 · ✕
        $('rules').innerHTML = st.rules.length ? st.rules.map(r => {
            const c = catOf(r.category_id);
            return `<div class="set-row rule"><span class="n">${esc(r.pattern)}</span><span class="rc" style="color:${chipFg(c.color)}">${esc(iconOf(c))} ${esc(c.name)}</span>
                <button type="button" class="x" data-rule-del="${r.id}" aria-label="'${esc(r.pattern)}' 규칙 지우기">✕</button></div>`;
        }).join('') : '<p class="none">아직 없어요 · 확인할 결제에서 "○○는 늘 ○○"로도 만들어요</p>';
        renderNames();
        renderSend();
        prRender();
    }
    // 설정 > 가게 이름: 대기함에서 고친 가게 이름을 가게(알림의 원래 이름)별로. 이름마다 분류·확정 횟수·✕, 제목 옆 '모두 지우기'
    function renderNames() {
        const gs = st.names || [];
        $('row-names').textContent = gs.length || '';
        // 가게마다 '자동 추천' 스위치: 끄면 그 가게 알림은 이름·분류를 미리 넣지 않고 고쳐도 기억하지 않음 (기억한 이름은 흐리게 남겨 둠)
        $('names-list').innerHTML = gs.length ? gs.map((g, gi) => `<div class="nm-g${g.off ? ' off' : ''}">
            <div class="nm-h"><span class="t">${esc(g.original)}</span>
                <span class="nm-sw-l" aria-hidden="true">자동 추천</span>
                <label class="nm-sw"><input type="checkbox" role="switch" data-nm-off="${gi}"${g.off ? '' : ' checked'} aria-label="${esc(g.original)} 자동 추천"><span></span></label>
                <button type="button" class="link-btn" data-nm-all="${gi}">모두 지우기</button></div>
            ${g.off ? `<p class="nm-offnote">꺼 둠 · ${esc(g.original)} 알림은 이름·분류를 미리 넣지 않고, 고쳐도 기억하지 않아요. 다시 켜면 기억한 이름이 돌아와요</p>` : ''}
            ${g.names.length ? `<div class="set-grp">${g.names.map((n, ni) => {
                const c = n.category_id != null ? catOf(n.category_id) : null, has = c && c.id != null;
                return `<div class="set-row rule nm"><span class="n">${esc(n.name)}${n.original ? ' <i>(원래)</i>' : ''}</span>
                    <span class="rc"${has ? ` style="color:${chipFg(c.color)}"` : ''}>${has ? `${esc(iconOf(c))} ${esc(c.name)}` : '분류 없음'}</span>
                    <span class="cnt">${n.uses}번</span>
                    <button type="button" class="x" data-nm-del="${gi}:${ni}" aria-label="'${esc(n.name)}' 지우기">✕</button></div>`;
            }).join('')}</div>` : ''}</div>`).join('')
            : '<div class="set-grp"><p class="none">아직 없어요 · 확인할 결제에서 가게 이름을 고치면 여기에 생겨요</p></div>';
    }
    $('names-list').addEventListener('change', async e => {
        const sw = e.target.closest('[data-nm-off]');
        if (!sw) return;
        const g = st.names[Number(sw.dataset.nmOff)];
        if (!g) return;
        $('names-msg').textContent = '';
        sw.disabled = true;
        const { status, data } = await post('/api/ledger/rule', { action: 'name_off', key: g.key, off: !sw.checked });
        sw.disabled = false;
        if (status !== 200) { sw.checked = !sw.checked; $('names-msg').textContent = msgOf(data); return; }
        applyInbox(data); renderNames();
    });
    $('names-list').addEventListener('click', async e => {
        const one = e.target.closest('[data-nm-del]'), all = e.target.closest('[data-nm-all]');
        if (!one && !all) return;
        let body;
        if (one) {
            const [gi, ni] = one.dataset.nmDel.split(':').map(Number), g = st.names[gi], n = g && g.names[ni];
            if (!n) return;
            body = { action: 'name_delete', key: g.key, name: n.name };
        } else {
            const g = st.names[Number(all.dataset.nmAll)];
            if (!g || !window.confirm(`'${g.original}'의 기억한 이름을 모두 지울까요?`)) return;
            body = { action: 'name_delete', key: g.key };
        }
        $('names-msg').textContent = '';
        const { status, data } = await post('/api/ledger/rule', body);
        if (status !== 200) { $('names-msg').textContent = msgOf(data); return; }
        applyInbox(data); renderNames();
    });

    // ==========================================
    // 설정 > 상대방에게 보내기: 내 휴대폰으로 온 결제 알림 글에 고른 낱말이 모두 있으면 나만 · 바로 보내기 · 같이 보내기 (서버 ledger.py).
    // 규칙 목록(낱말 칩 · 방식 세 칸 · 받는 사람 · ✕)과 만들기 화면(최근 알림을 골라 낱말을 누름, '알림 읽는 법'처럼).
    // 대기함 ↪의 '이런 알림은 늘'은 그 결제 알림 글을 본보기로 만들기 화면을 엶
    // ==========================================
    st.send = null; st.sr = null;
    const SR_MODES = [['mine', '나만'], ['forward', '바로 보내기'], ['share', '같이 보내기']];
    const SR_DESC = { mine: '내 대기함에만', forward: '님 대기함으로만, 나는 보낸 알림으로', share: '님과 두 사람 대기함에 다' };
    const SR_RECENT_SHOWN = 6;
    const srNorm = t => String(t || '').replace(/\s+/g, '').toLowerCase();
    const srPeople = () => (st.send && st.send.people) || [];
    const srName = id => (srPeople().find(p => p.id === id) || {}).name || '';
    const srMatches = (words, raw) => { const n = srNorm(raw); return words.length > 0 && words.every(w => srNorm(w) && n.includes(srNorm(w))); };
    const srDay = at => at ? `${+String(at).slice(5, 7)}/${+String(at).slice(8, 10)} ${String(at).slice(11, 16)}` : '';
    function srSeg(mode, attr) {
        return SR_MODES.map(([k, label]) => `<button type="button" role="radio" aria-checked="${mode === k}" class="${mode === k ? 'on' : ''}"
            ${attr}="${k}"${k !== 'mine' && !srPeople().length ? ' disabled' : ''}>${label}</button>`).join('');
    }
    function renderSend() {
        if (!$('sr-rules')) return;
        const sd = st.send || { rules: [], people: [], recent: [] };
        $('row-send').textContent = sd.rules.length || '';
        $('sr-home').hidden = !!st.sr;
        $('sr-edit').hidden = !st.sr;
        $('sr-rules').innerHTML = sd.rules.length ? sd.rules.map(r => {
            const toChips = r.mode !== 'mine' && srPeople().length > 1 ? `<div class="sr-to">받는 사람 ${srPeople().map(p => `<button type="button" class="pp${p.id === r.to ? ' on' : ''}"
                data-sr-to="${r.id}:${p.id}" aria-pressed="${p.id === r.to}">${esc(p.name)}</button>`).join('')}</div>`
                : r.mode !== 'mine' ? `<p class="sr-desc">${esc(r.to_name || '')}${SR_DESC[r.mode]}</p>` : `<p class="sr-desc">${SR_DESC.mine}</p>`;
            return `<div class="sr-card" data-sr-rule="${r.id}">
                <div class="sr-h"><span class="sr-words">${r.words.map(w => `<span class="sr-w">${esc(w)}</span>`).join('')}</span>
                    <button type="button" class="link-btn" data-sr-edit="${r.id}">고치기</button>
                    <button type="button" class="x" data-sr-del="${r.id}" aria-label="규칙 지우기">✕</button></div>
                <div class="sr-seg" role="radiogroup" aria-label="보내는 방식">${srSeg(r.mode, 'data-sr-mode')}</div>
                ${toChips}
                <p class="sr-hits">${r.hits ? `지금까지 ${r.hits}번 맞음${r.last_hit ? ` · 마지막 ${srDay(r.last_hit)}` : ''}` : '아직 맞은 알림 없음'}</p></div>`;
        }).join('') : '<div class="set-grp"><p class="none">아직 없어요 · 아래에서 알림을 골라 만들거나, 확인할 결제의 ↪에서 \'이런 알림은 늘\'로 만들어요</p></div>';
        if (st.sr) srRenderEdit();
    }
    function srOpen(rule, sample) {
        const recent = (st.send && st.send.recent) || [];
        const raw = sample || (rule && rule.sample) || (recent[0] && recent[0].raw) || '';
        st.sr = { id: rule ? rule.id : null, sample: '', tokens: [], sel: new Set(), extra: rule ? [...rule.words] : [], more: false,
                  mode: rule ? rule.mode : (srPeople().length ? 'share' : 'mine'), to: rule && rule.to ? rule.to : (srPeople()[0] || {}).id || null };
        srSetSample(raw);
        $('sr-edit-msg').textContent = '';
        renderSend(); window.scrollTo(0, 0);
    }
    function srClose() { st.sr = null; renderSend(); window.scrollTo(0, 0); }
    function srSetSample(raw) {
        const sr = st.sr;
        const keep = [...sr.extra, ...[...sr.sel].map(i => sr.tokens[i] && sr.tokens[i].t).filter(Boolean)];
        sr.sample = prText(raw);
        sr.tokens = prTokens(sr.sample);
        sr.sel = new Set();
        sr.tokens.forEach((x, i) => { if (!x.sp && keep.includes(x.t)) sr.sel.add(i); });
        sr.extra = keep.filter(w => !sr.tokens.some((x, i) => sr.sel.has(i) && x.t === w));
    }
    const srWords = () => [...st.sr.extra, ...[...st.sr.sel].sort((a, b) => a - b).map(i => st.sr.tokens[i].t)];
    function srRenderEdit() {
        const sr = st.sr, sd = st.send || { recent: [], people: [] };
        let recent = sd.recent || [];
        if (sr.sample && !recent.some(r => prText(r.raw) === sr.sample)) recent = [{ raw: sr.sample, source: '', at: '', amount: null, merchant: '' }, ...recent];
        const shown = sr.more ? recent : recent.slice(0, SR_RECENT_SHOWN);
        $('sr-pick').innerHTML = shown.length ? shown.map((r, i) => `<div class="pr-un${prText(r.raw) === sr.sample ? ' on' : ''}" data-sr-pick="${i}" role="button" tabindex="0">
            <span class="src"><span>${esc(r.source || '알림')}${r.at ? ` · ${srDay(r.at)}` : ''}${r.amount != null ? ` · ${won(r.amount)}` : ''}${r.merchant ? ` · ${esc(r.merchant)}` : ''}</span></span>
            <span class="raw">${esc(r.raw)}</span></div>`).join('')
            + (!sr.more && recent.length > SR_RECENT_SHOWN ? `<button type="button" class="link-btn sr-more" data-sr-more>최근 알림 ${recent.length - SR_RECENT_SHOWN}개 더 보기</button>` : '')
            : '<p class="none">최근 30일 동안 받은 결제 알림이 없어요</p>';
        st.sr.shown = shown;
        $('sr-tok').innerHTML = (sr.extra.length ? `<div class="sr-extra">${sr.extra.map((w, i) => `<button type="button" class="on" data-sr-extra="${i}" aria-pressed="true">${esc(w)} ✕</button>`).join('')}</div>` : '')
            + (sr.tokens.length ? sr.tokens.map((x, i) => x.sp ? (x.nl ? '<span class="br"></span>' : '')
                : `<button type="button" class="${sr.sel.has(i) ? 'on' : ''}" data-sr-tok="${i}" aria-pressed="${sr.sel.has(i)}">${esc(x.t)}</button>`).join('')
                : '<p class="none">위에서 알림을 골라 주세요</p>');
        const words = srWords();
        const hit = (sd.recent || []).filter(r => srMatches(words, r.raw)).length;
        $('sr-match').textContent = words.length ? `고른 낱말: ${words.join(' + ')} · 최근 알림 ${(sd.recent || []).length}개 중 ${hit}개가 맞아요` : '알림을 알아볼 낱말을 하나 이상 눌러 주세요';
        $('sr-mode').innerHTML = srSeg(sr.mode, 'data-sr-emode');
        const ppl = srPeople();
        $('sr-to').innerHTML = sr.mode === 'mine' ? `<p class="sr-desc">${SR_DESC.mine}</p>`
            : !ppl.length ? '<p class="sr-desc">함께 쓰는 사람이 없어 보낼 수 없어요</p>'
            : `받는 사람 ${ppl.map(p => `<button type="button" class="pp${p.id === sr.to ? ' on' : ''}" data-sr-eto="${p.id}" aria-pressed="${p.id === sr.to}">${esc(p.name)}</button>`).join('')}
                <span class="sr-desc">${sr.to ? esc(srName(sr.to)) + SR_DESC[sr.mode] : ''}</span>`;
        $('sr-save').disabled = !words.length || (sr.mode !== 'mine' && !sr.to);
    }
    async function srPost(body, msgEl) {
        msgEl.textContent = '';
        const { status, data } = await post('/api/ledger/rule', body);
        if (status !== 200) { msgEl.textContent = msgOf(data); return null; }
        if (data.send) st.send = data.send;
        return data;
    }
    $('sr-new').addEventListener('click', () => srOpen(null, ''));
    $('sr-cancel').addEventListener('click', srClose);
    $('sr-save').addEventListener('click', async () => {
        const sr = st.sr;
        if (!sr) return;
        $('sr-save').disabled = true;
        const data = await srPost({ action: 'send_save', id: sr.id, words: srWords(), mode: sr.mode, to: sr.mode === 'mine' ? null : sr.to, sample: sr.sample }, $('sr-edit-msg'));
        if (!data) { srRenderEdit(); return; }
        st.sr = null; renderSend(); window.scrollTo(0, 0);
        $('sr-msg').textContent = '규칙을 저장했어요. 다음 알림부터 그대로 해요';
        $('sr-msg').classList.add('ok');
    });
    $('sr-rules').addEventListener('click', async e => {
        const card = e.target.closest('[data-sr-rule]');
        const rule = card && ((st.send && st.send.rules) || []).find(r => r.id === Number(card.dataset.srRule));
        if (!rule) return;
        $('sr-msg').classList.remove('ok');
        if (e.target.closest('[data-sr-edit]')) { srOpen(rule, rule.sample); return; }
        if (e.target.closest('[data-sr-del]')) {
            if (!window.confirm(`'${rule.words.join(' + ')}' 규칙을 지울까요?`)) return;
            if (await srPost({ action: 'send_delete', id: rule.id }, $('sr-msg'))) renderSend();
            return;
        }
        const m = e.target.closest('[data-sr-mode]'), t = e.target.closest('[data-sr-to]');
        if (!m && !t) return;
        const mode = m ? m.dataset.srMode : rule.mode;
        const to = t ? Number(t.dataset.srTo.split(':')[1]) : (rule.to || (srPeople()[0] || {}).id || null);
        if (mode === rule.mode && to === rule.to) return;
        if (await srPost({ action: 'send_save', id: rule.id, words: rule.words, mode, to: mode === 'mine' ? null : to }, $('sr-msg'))) renderSend();
    });
    $('sr-edit').addEventListener('click', e => {
        const sr = st.sr;
        if (!sr) return;
        const pick = e.target.closest('[data-sr-pick]');
        if (pick) { const r = sr.shown[Number(pick.dataset.srPick)]; if (r) { srSetSample(r.raw); srRenderEdit(); } return; }
        if (e.target.closest('[data-sr-more]')) { sr.more = true; srRenderEdit(); return; }
        const tok = e.target.closest('[data-sr-tok]');
        if (tok) { const i = Number(tok.dataset.srTok); sr.sel.has(i) ? sr.sel.delete(i) : sr.sel.add(i); srRenderEdit(); return; }
        const ex = e.target.closest('[data-sr-extra]');
        if (ex) { sr.extra.splice(Number(ex.dataset.srExtra), 1); srRenderEdit(); return; }
        const em = e.target.closest('[data-sr-emode]');
        if (em && !em.disabled) { sr.mode = em.dataset.srEmode; srRenderEdit(); return; }
        const et = e.target.closest('[data-sr-eto]');
        if (et) { sr.to = Number(et.dataset.srEto); srRenderEdit(); }
    });
    $('sr-edit').addEventListener('keydown', e => {
        if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-sr-pick]')) { e.preventDefault(); e.target.click(); }
    });
    // 같이 받은 결제를 상대방이 먼저 확정해 내 대기함에서 뺐으면 대기함 위에 한 줄씩 (✕로 닫으면 다시 안 보임)
    function renderTaken() {
        const list = (st.send && st.send.taken) || [];
        $('ib-taken').hidden = !list.length;
        $('ib-taken').innerHTML = list.length ? `<div class="ib-taken">${list.slice(0, 3).map(x => `<p>⇄ ${esc(x.by)}님이 '${esc(x.merchant || '가게 이름 없음')} ${won(x.amount)}'을 확정해서 대기함에서 뺐어요</p>`).join('')}
            ${list.length > 3 ? `<p>외 ${list.length - 3}건</p>` : ''}<button type="button" class="x" data-taken-seen aria-label="닫기">✕</button></div>` : '';
    }
    $('ib-taken').addEventListener('click', async e => {
        if (!e.target.closest('[data-taken-seen]')) return;
        if (st.send) st.send.taken = [];
        renderTaken();
        const { status, data } = await post('/api/ledger/rule', { action: 'send_taken_seen' });
        if (status === 200 && data.send) st.send = data.send;
    });

    // ==========================================
    // 설정 > 알림 읽는 법: 내가 만든 카드 알림 형식 (서버 ledger_parse.py가 기본 읽기보다 먼저) · 읽지 못한 알림.
    // 만들기·고치기: 본보기 알림을 골라 낱말을 눌러 금액·가게 등을 정하면 형식 글('…{금액}원 … {가게} 누적{*}원')을 만들고,
    // 서버에 본보기·최근 알림으로 시험해 본 뒤 저장. 형식 글은 '만들어진 형식 보기'에서 직접 고칠 수도
    // ==========================================
    const PR_ROLES = [['amount', '금액'], ['merchant', '가게'], ['date', '날짜·시각'], ['card', '카드'], ['vary', '매번 바뀜'], ['', '지우기']];
    const PR_TOKEN = { amount: '금액', merchant: '가게', date: '날짜', time: '시각', card: '카드', vary: '*' };
    const PR_FROM = { '금액': 'amount', '가게': 'merchant', '날짜': 'date', '시각': 'time', '카드': 'card', '*': 'vary' };
    const PR_PAT = { amount: '\\d{1,3}(?:,\\d{3})+|\\d+', date: '\\d{1,2}[/.-]\\d{1,2}(?:\\s*\\([월화수목금토일]\\))?', time: '\\d{1,2}:\\d{2}',
        merchant: '[^\\n]+?', card: '[^\\n]+?', vary: '[\\s\\S]*?' };
    st.parseRules = []; st.unread = []; st.pr = null; st.pd = null; st.parseSettings = null;
    // 알림 읽는 법 안의 화면(형식 만들기·기본 읽기·목록 하나)도 주소 한 칸씩 (#settings/parse 그대로, state.prView):
    // ←·앱·브라우저의 뒤로가기가 한 칸 위 화면으로 (전체 설정으로 빠지지 않게)
    function prPush(view) {
        const s = history.state || {};
        history.pushState({ ...s, navDepth: (s.navDepth || 0) + 1, ledgerSettings: 1, ledgerSet: (s.ledgerSet || 0) + 1, prView: view }, '', '#settings/parse');
    }
    // 안쪽 화면을 닫음: 주소 칸을 쌓았으면 뒤로 (popstate가 화면을 맞춤), 아니면 fallback으로 바로
    function prLeave(fallback) {
        if ((history.state || {}).prView) { history.back(); return; }
        fallback(); prRender(); window.scrollTo(0, 0);
    }
    // 뒤로가기로 온 알림 읽는 법 화면
    function prFromHistory() {
        const v = (history.state || {}).prView || '';
        if (!v) { st.pr = null; st.pd = null; }
        else if (v === 'def') { st.pr = null; st.pd = { view: 'home' }; }
        else if (v.startsWith('list:')) { st.pr = null; if (!st.pd || st.pd.key !== v.slice(5)) pdOpen(v.slice(5), false); }
        else if (v === 'edit' && !st.pr) st.pd = null;
        prRender(); window.scrollTo(0, 0);
    }
    const prText = t => String(t || '').replace(/\r/g, '\n').replace(/[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]/g, '').trim();
    // 알림 글 → 낱말 (띄어쓰기·숫자 덩어리·나머지 글자로 나눔: '누적404,790원' → 누적 · 404,790 · 원)
    function prTokens(text) {
        return [...text.matchAll(/\d[\d,]*(?:[/.:-]\d+)*|[^\s\d]+|\s+/g)].map(m => /^\s+$/.test(m[0])
            ? { t: m[0], sp: true, nl: m[0].includes('\n'), at: m.index } : { t: m[0], role: '', at: m.index });
    }
    // 처음 고른 본보기: 날짜·시각, '원' 앞 첫 금액, 지금 읽은 가게 이름과 같은 낱말들을 미리 칠해 둠
    function prAuto(tokens, merchant) {
        const w = tokens.filter(x => !x.sp);
        w.forEach(x => { if (/^\d{1,2}[/.-]\d{1,2}$/.test(x.t)) x.role = 'date'; else if (/^\d{1,2}:\d{2}$/.test(x.t)) x.role = 'time'; });
        const amt = w.findIndex((x, i) => !x.role && /^\d[\d,]*$/.test(x.t) && w[i + 1] && /^원/.test(w[i + 1].t)
            && !/(누적|잔액|한도|잔여|총|합계|포인트|캐시백|할인)$/.test(i ? w[i - 1].t : ''));
        if (amt >= 0) w[amt].role = 'amount';
        const m = (merchant || '').replace(/\s+/g, '');
        if (m) {
            for (let i = 0; i < w.length; i++) {
                let joined = '';
                for (let j = i; j < w.length && joined.length < m.length; j++) {
                    joined += w[j].t;
                    if (joined === m) { for (let k = i; k <= j; k++) if (!w[k].role) w[k].role = 'merchant'; return; }
                }
            }
        }
    }
    // 낱말 → 형식 글 (이어진 같은 역할은 한 덩어리)
    function prTemplate(tokens) {
        let out = '', last = null;
        for (const x of tokens) {
            if (x.sp) { out += x.nl ? '\n' : ' '; continue; }
            if (x.role) {
                if (last === x.role) { out = out.replace(/\s+$/, ''); continue; }
                out += `{${PR_TOKEN[x.role]}}`; last = x.role;
            } else { out += x.t; last = null; }
        }
        return out.trim();
    }
    // 형식 글 → 정규식 (서버 ledger_parse.compile_template과 같게): 고친 형식을 다시 열 때 본보기 낱말을 칠하는 데만
    function prRegex(tpl) {
        const parts = tpl.split(/\{(금액|가게|날짜|시각|카드|\*)\}/), names = {}, pieces = [];
        const esc_ = c => c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        parts.forEach((p, i) => {
            if (i % 2 === 0) {
                const lit = p.replace(/\s+/g, '');
                if (lit) pieces.push([...lit.matchAll(/\d+|\D/g)].map(m => /^\d/.test(m[0]) ? '\\d+' : esc_(m[0])).join('\\s*'));
                return;
            }
            const role = PR_FROM[p];
            names[`g${i}`] = role;
            pieces.push(`(?<g${i}>${PR_PAT[role]})`);
        });
        const lastRole = parts.length > 1 && !parts[parts.length - 1].trim() ? PR_FROM[parts[parts.length - 2]] : null;
        const tail = ['merchant', 'card', 'vary'].includes(lastRole) ? '\\s*(?=\\n|$)' : '';
        try { return { re: new RegExp(pieces.join('\\s*') + tail, 'd'), names }; } catch (e) { return null; }
    }
    function prRolesFrom(tokens, text, tpl) {
        const rx = prRegex(tpl), m = rx && rx.re.exec(text);
        if (!m || !m.indices || !m.indices.groups) return false;
        for (const [g, span] of Object.entries(m.indices.groups)) {
            if (!span) continue;
            for (const x of tokens) if (!x.sp && x.at >= span[0] && x.at + x.t.length <= span[1]) x.role = rx.names[g];
        }
        return true;
    }
    const prTpl = () => (st.pr.tpl != null ? st.pr.tpl : prTemplate(st.pr.tokens));
    const prDay = d => (d || '').slice(5, 10).replace('-', '/');
    // 본보기 정하기 (merchant: 지금 읽은 가게 이름 — 미리 칠하기용)
    function prSetSample(text, merchant) {
        const pr = st.pr;
        pr.sample = prText(text);
        pr.tokens = prTokens(pr.sample);
        pr.tpl = null;
        if (pr.rule && prRolesFrom(pr.tokens, pr.sample, pr.rule.template)) {
            if (pr.sample === prText(pr.rule.sample)) pr.tpl = pr.rule.template;
        } else {
            prAuto(pr.tokens, merchant);
            if (pr.rule) pr.tpl = pr.rule.template;
        }
        pr.test = null;
        prRender(); prTestSoon();
    }
    // 편집 열기: rule(고칠 형식, 없으면 새로), sample·merchant(본보기 알림·지금 읽은 가게)
    function prStart(rule, sample, merchant, src) {
        st.pd = null;
        if ((history.state || {}).prView !== 'edit') prPush('edit');
        st.pr = { rule: rule || null, id: rule ? rule.id : null, src: src || (sample ? 'given' : 'inbox'), sample: '', tokens: [], role: 'amount', tpl: null, test: null };
        $('pr-name').value = rule ? rule.name : ''; $('pr-card').value = rule ? rule.card : ''; $('pr-skip').checked = !!(rule && rule.skip);
        $('pr-reapply').checked = true; $('pr-msg').textContent = ''; $('pr-paste').value = '';
        if (sample || (rule && rule.sample)) prSetSample(sample || rule.sample, merchant);
        else prRender();
        window.scrollTo(0, 0);
    }
    function openParseFor(item) {
        const base = (item.notices || []).find(n => n.base);
        const rule = st.parseRules.find(r => r.id === item.parse_rule);
        if (inboxOpen()) $('app').classList.remove('inbox-open');
        openSettings('parse');
        prStart(rule, base ? base.raw : item.raw, item.merchant);
    }
    function prRender() {
        const rules = st.parseRules || [], un = st.unread || [];
        $('row-parse').textContent = rules.length || '';
        $('row-parse-sub').textContent = un.length ? `카드사 알림 형식 · 읽지 못한 알림 ${un.length}` : '카드사 알림 형식';
        const pr = st.pr, pd = pr ? null : st.pd, ps = st.parseSettings;
        $('pr-home').hidden = !!(pr || pd); $('pr-edit').hidden = !pr;
        $('pr-def').hidden = !(pd && pd.view === 'home'); $('pr-list').hidden = !(pd && pd.view === 'list');
        $('pr-def-sub').textContent = ps && ps.changed ? `고친 것 ${ps.changed}` : '코드에 정해 둔 낱말 목록 · 특수 읽기';
        if (pd) { pdRender(); return; }
        if (!pr) {
            $('pr-rules').innerHTML = rules.length ? rules.map(r => `<div class="set-row rule pr-r">
                <span class="n" data-pr-edit="${r.id}" role="button" tabindex="0">${esc(r.name)}<small class="${r.enabled ? '' : 'off'}">${!r.enabled ? '꺼 둠 · ' : ''}${r.skip ? '결제 알림 아님으로 넘김 · ' : ''}${r.hits ? `${r.hits}번 읽음 · 마지막 ${prDay(r.last_hit)}` : '아직 읽은 알림 없음'}</small></span>
                <input type="checkbox" class="pr-sw" data-pr-on="${r.id}"${r.enabled ? ' checked' : ''} aria-label="'${esc(r.name)}' 켜기">
                <button type="button" class="x" data-pr-del="${r.id}" aria-label="'${esc(r.name)}' 지우기">✕</button></div>`).join('')
                : '<p class="none">아직 없어요 · 잘못 읽힌 결제나 아래 읽지 못한 알림으로 만들어요</p>';
            $('pr-unread').innerHTML = un.length ? un.map(u => `<div class="pr-un" data-pr-un="${u.id}" role="button" tabindex="0">
                <span class="src"><span>${esc(u.source || '알림')} · ${prDay(u.created_at)} ${esc((u.created_at || '').slice(11, 16))}</span>
                <button type="button" class="x" data-pr-undel="${u.id}" aria-label="이 알림 지우기">✕</button></span>
                <span class="raw">${esc(u.raw)}</span><span class="go">이 알림으로 형식 만들기 ›</span></div>`).join('')
                : '<p class="none">없어요</p>';
            return;
        }
        document.querySelectorAll('#pr-src [data-src]').forEach(b => b.classList.toggle('on', b.dataset.src === pr.src));
        $('pr-paste').hidden = pr.src !== 'paste';
        const pick = pr.src === 'inbox' ? (st.inbox || []).map(x => {
            const base = (x.notices || []).find(n => n.base), raw = base ? base.raw : x.raw;
            return { raw, merchant: x.merchant, head: `${esc(x.card || '카드')} · ${prDay(x.used_on)} ${esc(x.used_time)} · ${won(x.amount)} · ${esc(x.merchant || '가게 없음')}` };
        }) : pr.src === 'unread' ? un.map(u => ({ raw: u.raw, merchant: '', head: `${esc(u.source || '알림')} · ${prDay(u.created_at)}` })) : [];
        pr.pick = pick;
        $('pr-pick').hidden = pr.src === 'paste' || pr.src === 'given';
        $('pr-pick').innerHTML = pick.length ? pick.map((p, i) => `<div class="pr-un${prText(p.raw) === pr.sample ? ' on' : ''}" data-pr-pick="${i}" role="button" tabindex="0">
            <span class="src"><span>${p.head}</span></span><span class="raw">${esc(p.raw)}</span></div>`).join('')
            : `<p class="none">${pr.src === 'inbox' ? '확인할 결제가 없어요' : '읽지 못한 알림이 없어요'}</p>`;
        $('pr-mark').hidden = !pr.sample;
        $('pr-roles').innerHTML = PR_ROLES.map(([k, label]) => `<button type="button" class="${k ? `r-${k}` : ''}${pr.role === k ? ' on' : ''}" data-pr-role="${k}">${label}</button>`).join('');
        $('pr-tok').innerHTML = pr.tokens.map((x, i) => x.sp ? (x.nl ? '<span class="br"></span>' : '')
            : `<button type="button" class="${x.role ? `r-${x.role}` : ''}" data-pr-tok="${i}">${esc(x.t)}</button>`).join('');
        if (document.activeElement !== $('pr-tpl')) $('pr-tpl').value = pr.sample ? prTpl() : '';
        prRenderTest();
        $('pr-save').disabled = !pr.sample || !prTpl();
    }
    function prRenderTest() {
        const pr = st.pr, t = pr && pr.test;
        if (!pr || !pr.sample) { $('pr-test').innerHTML = ''; return; }
        if (!t) { $('pr-test').innerHTML = '<p class="hint">시험해 보는 중…</p>'; return; }
        if (t.error) { $('pr-test').innerHTML = `<p class="msg">${esc(t.error)}</p>`; return; }
        const s = t.sample, skip = $('pr-skip').checked;
        const cell = (p, k) => !p ? '' : k === 'amount' ? won(p.amount) + (p.cancel ? ' (취소)' : '') : k === 'when' ? `${prDay(p.used_on)} ${p.time}` : esc(p[k] || '');
        let html = '';
        if (s && !s.matched) html += '<p class="msg">본보기 알림이 이 형식에 맞지 않아요. 칠한 낱말이나 형식 글을 확인해 주세요.</p>';
        else if (s && skip) html += `<p>이 알림을 <b>결제 알림이 아니라고 넘겨요</b>${s.now ? ` (지금은 ${won(s.now.amount)} · ${esc(s.now.merchant)}로 읽음)` : ''}</p>`;
        else if (s) {
            html += '<table><tr><th></th><th>지금(기본)</th><th>새 형식</th></tr>' + [['amount', '금액'], ['merchant', '가게'], ['when', '날짜'], ['card', '카드']].map(([k, label]) => {
                const a = cell(s.now, k), b = cell(s.rule, k);
                return `<tr><td>${label}</td><td class="${s.now && a !== b ? 'old' : ''}">${a || '못 읽음'}</td><td class="${a !== b ? 'diff' : ''}">${b || '—'}</td></tr>`;
            }).join('') + '</table>';
        }
        const r = t.recent;
        if (r) {
            const fmt = p => p ? `${won(p.amount)} · ${esc(p.merchant)}` : '못 읽음';
            html += `<p class="sum">최근 받은 알림 ${r.total}개 중 맞음 ${r.matched}개${r.matched ? ` · 읽는 법이 바뀌는 것 ${r.changed.length}개` : ''}</p>`
                + r.changed.map(c => `<div class="chg">${prDay(c.created_at)} · <span class="old">${fmt(c.now)}</span> → <b>${skip ? '넘김' : fmt(c.rule)}</b></div>`).join('');
        }
        $('pr-test').innerHTML = html;
    }
    let prTimer = 0, prSeq = 0;
    function prTestSoon() { clearTimeout(prTimer); prTimer = setTimeout(prTest, 350); }
    async function prTest() {
        const pr = st.pr;
        if (!pr || !pr.sample) return;
        const seq = ++prSeq;
        const { status, data } = await post('/api/ledger/rule', { action: 'parse_test', id: pr.id, template: prTpl(), card: $('pr-card').value,
            skip: $('pr-skip').checked, sample: pr.sample });
        if (seq !== prSeq || st.pr !== pr) return;
        pr.test = status === 200 ? data.test : { error: msgOf(data) };
        prRenderTest();
    }
    $('pr-edit').addEventListener('click', e => {
        const pr = st.pr;
        if (!pr) return;
        const src = e.target.closest('[data-src]');
        if (src) { pr.src = src.dataset.src; prRender(); return; }
        const pick = e.target.closest('[data-pr-pick]');
        if (pick) { const p = pr.pick[Number(pick.dataset.prPick)]; if (p) prSetSample(p.raw, p.merchant); return; }
        const role = e.target.closest('[data-pr-role]');
        if (role) { pr.role = role.dataset.prRole; prRender(); return; }
        const tok = e.target.closest('[data-pr-tok]');
        if (tok) {
            const x = pr.tokens[Number(tok.dataset.prTok)];
            let r = pr.role;
            // '날짜·시각'은 낱말 모양으로 날짜·시각을 나눔
            if (r === 'date' && /^\d{1,2}:\d{2}$/.test(x.t)) r = 'time';
            x.role = x.role === r ? '' : r;
            pr.tpl = null; pr.test = null;
            prRender(); prTestSoon();
        }
    });
    $('pr-paste').addEventListener('input', () => { if (st.pr) { clearTimeout(prTimer); prTimer = setTimeout(() => prSetSample($('pr-paste').value, ''), 500); } });
    $('pr-tpl').addEventListener('input', () => { if (!st.pr) return; st.pr.tpl = $('pr-tpl').value; st.pr.test = null; $('pr-save').disabled = !st.pr.tpl.trim(); prTestSoon(); });
    $('pr-skip').addEventListener('change', () => { if (st.pr) { st.pr.test = null; prRenderTest(); prTestSoon(); } });
    $('pr-card').addEventListener('input', () => { if (st.pr) prTestSoon(); });
    $('pr-cancel').addEventListener('click', () => prLeave(() => { st.pr = null; }));
    $('pr-save').addEventListener('click', async () => {
        const pr = st.pr;
        if (!pr) return;
        $('pr-msg').textContent = '';
        $('pr-save').disabled = true;
        const { status, data } = await post('/api/ledger/rule', { action: 'parse_save', id: pr.id, name: $('pr-name').value, template: prTpl(),
            card: $('pr-card').value, skip: $('pr-skip').checked, sample: pr.sample, reapply: $('pr-reapply').checked });
        $('pr-save').disabled = false;
        if (status !== 200) { $('pr-msg').textContent = msgOf(data); return; }
        applyInbox(data);
        prLeave(() => { st.pr = null; });
        const done = [data.reread ? `확인할 결제 ${data.reread}개를 다시 읽었어요` : '', data.added ? `읽지 못한 알림 ${data.added}개를 확인할 결제에 넣었어요` : ''].filter(Boolean);
        $('pr-home-msg').className = 'msg ok';
        $('pr-home-msg').textContent = ['저장했어요', ...done].join(' · ');
        window.scrollTo(0, 0);
    });
    $('pr-new').addEventListener('click', () => { $('pr-home-msg').textContent = ''; prStart(null, '', '', 'inbox'); });
    $('pr-home').addEventListener('click', async e => {
        const msg = $('pr-home-msg');
        const edit = e.target.closest('[data-pr-edit]'), del = e.target.closest('[data-pr-del]'), undel = e.target.closest('[data-pr-undel]'), un = e.target.closest('[data-pr-un]');
        let body = null;
        if (edit) { const r = st.parseRules.find(x => x.id === Number(edit.dataset.prEdit)); if (r) { msg.textContent = ''; prStart(r, '', '', 'given'); } return; }
        if (del) {
            const r = st.parseRules.find(x => x.id === Number(del.dataset.prDel));
            if (!r || !window.confirm(`'${r.name}' 형식을 지울까요? 이미 들어온 결제는 그대로예요.`)) return;
            body = { action: 'parse_delete', id: r.id };
        } else if (undel) body = { action: 'unread_delete', id: Number(undel.dataset.prUndel) };
        else if (un) {
            const u = st.unread.find(x => x.id === Number(un.dataset.prUn));
            if (u) { msg.textContent = ''; prStart(null, u.raw, '', 'unread'); }
            return;
        }
        if (!body) return;
        msg.className = 'msg'; msg.textContent = '';
        const { status, data } = await post('/api/ledger/rule', body);
        if (status !== 200) { msg.textContent = msgOf(data); return; }
        applyInbox(data);
    });
    $('pr-home').addEventListener('change', async e => {
        const on = e.target.closest('[data-pr-on]');
        if (!on) return;
        const { status, data } = await post('/api/ledger/rule', { action: 'parse_toggle', id: Number(on.dataset.prOn), enabled: on.checked });
        if (status !== 200) { $('pr-home-msg').textContent = msgOf(data); on.checked = !on.checked; return; }
        applyInbox(data);
    });

    // ---- 설정 > 알림 읽는 법 > 기본 읽기: 코드의 낱말 목록(더하기·빼기)·특수 읽기(켜기·끄기)·최대 길이. 고친 것만 서버에 (모두 함께 씀)
    const pdBadge = l => (l.add.length || l.remove.length) ? `<span class="pd-badge">${l.add.length ? `+${l.add.length}` : ''}${l.add.length && l.remove.length ? ' ' : ''}${l.remove.length ? `−${l.remove.length}` : ''}</span>` : '';
    const pdList = key => (st.parseSettings.lists || []).find(l => l.key === key);
    function pdRender() {
        const ps = st.parseSettings, pd = st.pd;
        if (!ps) return;
        if (pd.view === 'home') {
            const m = ps.max;
            $('pd-lists').innerHTML = ps.lists.map(l => {
                const words = l.defaults.filter(w => !l.remove.includes(w)).concat(l.add);
                return `<button type="button" class="set-row" data-pd-list="${l.key}"><span class="n">${esc(l.title)}<small>${esc(words.slice(0, 4).join('·'))}${words.length > 4 ? ' …' : ''} ${words.length}개${pdBadge(l)}</small></span><span class="chev">›</span></button>`;
            }).join('') + `<button type="button" class="set-row" data-pd-list="${m.key}"><span class="n">${esc(m.title)}<small>${m.value}자${m.value !== m.default ? `<span class="pd-badge">기본 ${m.default}자</span>` : ''}</small></span><span class="chev">›</span></button>`;
            $('pd-flags').innerHTML = ps.flags.map(f => `<label class="set-row"><span class="n">${esc(f.title)}${f.on !== f.default ? '<span class="pd-badge">바꿈</span>' : ''}</span>
                <input type="checkbox" class="pr-sw" data-pd-flag="${f.key}"${f.on ? ' checked' : ''}></label>`).join('');
            $('pd-reset-all').disabled = !ps.changed;
            return;
        }
        const isMax = pd.key === ps.max.key, l = isMax ? null : pdList(pd.key);
        $('pl-desc').innerHTML = isMax ? `<b>${esc(ps.max.title)}</b> — ${esc(ps.max.desc)}` : `<b>${esc(l.title)}</b> — ${esc(l.desc)}`;
        $('pl-chips').hidden = isMax; $('pl-add').hidden = isMax; $('pl-num').hidden = !isMax;
        if (isMax) {
            if (document.activeElement !== $('pl-max')) $('pl-max').value = pd.value;
            $('pl-max-hint').textContent = `자 (기본 ${ps.max.default}, ${ps.max.min}~${ps.max.max})`;
        } else {
            $('pl-chips').innerHTML = l.defaults.map((w, i) => { const gone = pd.remove.includes(w);
                return `<button type="button" class="${gone ? 'del' : ''}" data-pl-def="${i}" aria-label="'${esc(w)}' ${gone ? '되살리기' : '빼기'}">${esc(w)}<i>${gone ? '↺' : '✕'}</i></button>`; }).join('')
                + pd.add.map((w, i) => `<button type="button" class="add" data-pl-new="${i}" aria-label="'${esc(w)}' 지우기">${esc(w)}<i>✕</i></button>`).join('');
        }
        $('pl-reset').disabled = isMax ? ps.max.value === ps.max.default : !(l.add.length || l.remove.length);
        const t = pd.test;
        const fmt = p => p ? `${won(p.amount)}${p.cancel ? ' 취소' : ''} · ${esc(p.merchant || '가게 없음')}${p.card ? ` · ${esc(p.card)}` : ''}` : '결제 알림 아님';
        $('pl-test').innerHTML = !t ? '<p class="hint">시험해 보는 중…</p>' : t.error ? `<p class="msg">${esc(t.error)}</p>`
            : `<p class="sum">최근 받은 알림 ${t.total}개 중 읽는 법이 바뀌는 것 ${t.count}개</p>`
              + t.changed.map(c => `<div class="chg">${prDay(c.created_at)} · <span class="old">${fmt(c.now)}</span> → <b>${fmt(c.new)}</b></div>`).join('');
    }
    const pdValue = () => (st.pd.key === st.parseSettings.max.key ? Number($('pl-max').value) : { add: st.pd.add, remove: st.pd.remove });
    let pdTimer = 0, pdSeq = 0;
    function pdTestSoon() { clearTimeout(pdTimer); pdTimer = setTimeout(pdTest, 350); }
    async function pdTest() {
        const pd = st.pd;
        if (!pd || pd.view !== 'list') return;
        const seq = ++pdSeq;
        const { status, data } = await post('/api/ledger/rule', { action: 'setting_test', key: pd.key, value: pdValue() });
        if (seq !== pdSeq || st.pd !== pd) return;
        pd.test = status === 200 ? data.test : { error: msgOf(data) };
        pdRender();
    }
    function pdOpen(key, push = true) {
        const ps = st.parseSettings;
        if (key === ps.max.key) st.pd = { view: 'list', key, value: ps.max.value, add: [], remove: [], test: null };
        else { const l = pdList(key); st.pd = { view: 'list', key, add: [...l.add], remove: [...l.remove], test: null }; }
        $('pl-msg').textContent = ''; $('pl-word').value = '';
        if (push) prPush(`list:${key}`);
        prRender(); pdTestSoon(); window.scrollTo(0, 0);
    }
    async function pdPost(body, okMsg) {
        const { status, data } = await post('/api/ledger/rule', body);
        if (status !== 200) return msgOf(data);
        applyInbox(data);
        if (st.pd && st.pd.view === 'list') prLeave(() => { st.pd = { view: 'home' }; });
        $('pd-msg').className = 'msg ok'; $('pd-msg').textContent = okMsg;
        window.scrollTo(0, 0);
        return '';
    }
    $('pr-def-open').addEventListener('click', () => { st.pd = { view: 'home' }; $('pd-msg').textContent = ''; prPush('def'); prRender(); window.scrollTo(0, 0); });
    $('pd-back').addEventListener('click', () => prLeave(() => { st.pd = null; }));
    $('pd-lists').addEventListener('click', e => { const b = e.target.closest('[data-pd-list]'); if (b) pdOpen(b.dataset.pdList); });
    $('pd-flags').addEventListener('change', async e => {
        const f = e.target.closest('[data-pd-flag]');
        if (!f) return;
        const err = await pdPost({ action: 'setting_save', key: f.dataset.pdFlag, value: f.checked }, f.checked ? '켰어요' : '껐어요');
        if (err) { f.checked = !f.checked; $('pd-msg').className = 'msg'; $('pd-msg').textContent = err; }
    });
    $('pd-reset-all').addEventListener('click', async () => {
        if (!window.confirm('기본 읽기에서 고친 것을 모두 지우고 기본값으로 돌릴까요?')) return;
        const err = await pdPost({ action: 'setting_reset' }, '모두 기본값으로 돌렸어요');
        if (err) { $('pd-msg').className = 'msg'; $('pd-msg').textContent = err; }
    });
    $('pl-chips').addEventListener('click', e => {
        const pd = st.pd, def = e.target.closest('[data-pl-def]'), neu = e.target.closest('[data-pl-new]');
        if (def) {
            const w = pdList(pd.key).defaults[Number(def.dataset.plDef)];
            pd.remove = pd.remove.includes(w) ? pd.remove.filter(x => x !== w) : [...pd.remove, w];
        } else if (neu) pd.add.splice(Number(neu.dataset.plNew), 1);
        else return;
        pd.test = null; pdRender(); pdTestSoon();
    });
    function pdAddWord() {
        const pd = st.pd, w = $('pl-word').value.replace(/\s+/g, ' ').trim(), l = pdList(pd.key);
        if (!w) return;
        if (l.defaults.includes(w)) pd.remove = pd.remove.filter(x => x !== w);
        else if (!pd.add.includes(w)) pd.add.push(w);
        $('pl-word').value = '';
        pd.test = null; pdRender(); pdTestSoon();
    }
    $('pl-add-btn').addEventListener('click', pdAddWord);
    $('pl-word').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); pdAddWord(); } });
    $('pl-max').addEventListener('input', () => { if (st.pd) { st.pd.value = Number($('pl-max').value); st.pd.test = null; pdTestSoon(); } });
    $('pl-cancel').addEventListener('click', () => prLeave(() => { st.pd = { view: 'home' }; }));
    $('pl-save').addEventListener('click', async () => {
        $('pl-msg').textContent = '';
        const err = await pdPost({ action: 'setting_save', key: st.pd.key, value: pdValue() }, '저장했어요');
        if (err) $('pl-msg').textContent = err;
    });
    $('pl-reset').addEventListener('click', async () => {
        $('pl-msg').textContent = '';
        const err = await pdPost({ action: 'setting_reset', key: st.pd.key }, '기본값으로 돌렸어요');
        if (err) $('pl-msg').textContent = err;
    });
    $('hook-create').addEventListener('click', async () => {
        if (st.hook && !window.confirm('새로 만들면 지금 연결 주소는 더 못 써요. 휴대폰 설정도 새 주소로 바꿔야 해요. 만들까요?')) return;
        const { status, data } = await post('/api/ledger/hook-key', { action: 'create' });
        if (status !== 200) { $('hook-state').textContent = msgOf(data); return; }
        st.hook = data.hook;
        $('hook-url').value = data.url;
        $('hook-url-box').hidden = false;
        $('hook-more').open = true;
        renderAuto();
        $('hook-state').textContent = '이 주소는 지금 한 번만 보여요. 복사해서 휴대폰 설정에 넣으세요.';
    });
    $('hook-copy').addEventListener('click', async () => {
        $('hook-url').select();
        try { await navigator.clipboard.writeText($('hook-url').value); $('hook-copy').textContent = '복사됨'; }
        catch (e) { document.execCommand && document.execCommand('copy'); $('hook-copy').textContent = '복사됨'; }
        setTimeout(() => { $('hook-copy').textContent = '복사'; }, 1500);
    });
    $('hook-test').addEventListener('click', async () => {
        if (!await inboxPost({ action: 'test' })) return;
        closeSettings();
        setTimeout(() => $('inbox-sec').scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
    });
    $('rule-add').addEventListener('click', async () => {
        const pattern = $('rule-pattern').value.trim();
        $('rule-msg').textContent = '';
        const { status, data } = await post('/api/ledger/rule', { action: 'add', pattern, category_id: Number($('rule-cat').value) });
        if (status !== 200) { $('rule-msg').textContent = msgOf(data); return; }
        $('rule-pattern').value = '';
        applyInbox(data);
    });
    $('rules').addEventListener('click', async e => {
        const b = e.target.closest('[data-rule-del]');
        if (!b) return;
        const { status, data } = await post('/api/ledger/rule', { action: 'delete', id: Number(b.dataset.ruleDel) });
        if (status === 200) applyInbox(data);
    });
    // ---- YeYe홈 앱 받기 (앱 밖에서만 보임). 올리기는 전체 설정(/yeye/#settings)으로 옮김
    const kb = n => n >= 1048576 ? `${(n / 1048576).toFixed(1)}MB` : `${Math.max(1, Math.round(n / 1024))}KB`;
    function renderApp(app) {
        $('app-get').hidden = !app;
        $('app-none').hidden = !!app;
        const text = app ? `${app.versionName} · ${kb(app.size)} · ${app.uploaded_at.slice(5, 10).replace('-', '/')} 올림` : '';
        $('app-info').textContent = text;
    }
    // ==========================================
    // 분석: 분류 줄을 누르면 그 분류의 상세 (아래에서 올라오는 창). 지금 보는 달(일별이면 그날)·사람 거르기 그대로.
    // 합계 · 지난달 차이(같은 날까지) · 건수·평균·가장 큼 · 날짜별 막대(달로 볼 때) · 기록(큰 것부터, 내 기록은 누르면 고치기)
    // ==========================================
    function openCatDetail(id) {
        st.cdFor = id;
        renderCatDetail();
        if (st.cdFor == null) return;
        $('cd-wrap').hidden = false;
        document.documentElement.classList.add('sheet-open');
        $('cd').scrollTop = 0;
        renderSummary();   // 그래프·목록에서 고른 분류만 진하게
    }
    function closeCatDetail() {
        const was = st.cdFor != null;
        st.cdFor = null;
        $('cd-wrap').hidden = true;
        if ($('sheet-wrap').hidden) document.documentElement.classList.remove('sheet-open');
        if (was && st.data) renderSummary();
    }
    function renderCatDetail() {
        const id = st.cdFor;
        if (id == null || !st.data) return;
        const c = catOf(id), income = c.kind === 'income';
        const items = scoped().filter(e => e.category_id === id)
            .sort((a, b) => b.amount - a.amount || (a.used_on < b.used_on ? 1 : a.used_on > b.used_on ? -1 : b.id - a.id));
        if (!items.length) { closeCatDetail(); return; }
        const total = items.reduce((t, e) => t + e.amount, 0);
        const d = st.day, when = st.mode === 'range' ? rangeText(st.range) : st.mode === 'day' ? `${d.getMonth() + 1}/${d.getDate()}` : `${d.getMonth() + 1}월`;
        $('cd-ico').innerHTML = catIcon(c);
        $('cd-title').textContent = `${c.name} · ${when}${st.who ? ` · ${nameOf(st.who)}` : ''}`;
        $('cd-total').textContent = `${income ? '+' : ''}${won(total)}`;
        $('cd-total').className = `cd-total ${income ? 'plus' : 'minus'}`;
        // 지난달 (이번 달이면 같은 날까지) 그 분류와 차이 — 분석의 ▲▼와 같은 기준
        const prev = prevScope();
        let cmp = '';
        if (prev) {
            const p = prev.filter(e => e.category_id === id).reduce((t, e) => t + e.amount, 0), diff = total - p;
            const than = `지난달${prev.sameDay ? ` ${prev.sameDay}일까지` : ''}`;
            if (!p) cmp = `<span class="cmp-new">N</span> ${than}${prev.sameDay ? '는' : '엔'} 없던 분류`;
            else if (Math.abs(diff) < Math.max(1000, p * 0.05)) cmp = `<span class="cmp-eq">${than}와 비슷</span> (${won(p)})`;
            else cmp = `<b class="${(diff > 0) !== income ? 'cmp-up' : 'cmp-dn'}">${diff > 0 ? '▲' : '▼'} ${won(Math.abs(diff))}</b> ${than}보다`;
        }
        $('cd-cmp').innerHTML = cmp;
        $('cd-stat').innerHTML = `<span><b>${items.length}건</b></span><span>평균 <b>${won(Math.round(total / items.length))}</b></span>`
            + (items.length > 1 ? `<span>가장 큼 <b>${won(items[0].amount)}</b></span>` : '');
        // 날짜별 막대 (달로 볼 때만): 날마다 그 분류 합계, 가장 큰 날 = 가득
        $('cd-chart').hidden = st.mode !== 'month';
        if (st.mode === 'month') {
            const last = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate(), byDay = new Array(last + 1).fill(0);
            items.forEach(e => { byDay[+e.used_on.slice(8)] += e.amount; });
            const max = Math.max(...byDay);
            $('cd-days').innerHTML = byDay.slice(1).map((v, i) => `<i${v ? ` style="height:${Math.max(8, Math.round(v / max * 100))}%;background:${c.color}"` : ''} title="${i + 1}일${v ? ` ${won(v)}` : ''}"></i>`).join('');
            $('cd-axis').innerHTML = `<span>1일</span><span>15일</span><span>${last}일</span>`;
        }
        $('cd-list').innerHTML = items.map(e => rowHtml(e, null, true)).join('');
    }
    $('legend').addEventListener('click', e => {
        const row = e.target.closest('[data-cd]');
        if (row) openCatDetail(Number(row.dataset.cd));
    });
    $('legend').addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-cd]')) { e.preventDefault(); e.target.click(); } });
    $('cd-close').addEventListener('click', closeCatDetail);
    $('cd-wrap').addEventListener('click', e => { if (e.target === $('cd-wrap')) closeCatDetail(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('cd-wrap').hidden && $('sheet-wrap').hidden && $('pv').hidden) closeCatDetail(); });
    // 상세의 기록: 내 기록은 상세를 닫고 고치기, 사진 썸네일은 크게 보기, 남의 기록은 그대로
    $('cd-list').addEventListener('click', e => {
        const view = e.target.closest('[data-view]');
        if (view) { const x = st.data.entries.find(y => y.id === Number(view.dataset.view)); if (x) openViewer(x.photos.map(pid => photoUrl(pid)), 0); return; }
        const row = e.target.closest('.it.mine[data-entry]');
        if (!row) return;
        const entry = st.data.entries.find(x => x.id === Number(row.dataset.entry));
        if (!entry) return;
        closeCatDetail();
        startEdit(entry);
    });
    $('cd-list').addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.it.mine')) { e.preventDefault(); e.target.click(); } });

    // ---- 앱의 뒤로가기: 열려 있는 것을 하나 닫으면 true (닫을 게 없으면 false → 앱이 '한 번 더 누르면 종료' 안내)
    // 앱(1.30부터)이 좌우 밀기·끌어내려 새로고침 전에 물음 (nav.js의 appGesture): 무언가 열려 있으면 true
    window.appBusy = () => !$('ask-wrap').hidden || !$('pv').hidden || $('app').classList.contains('settings-open') || !$('memo-dd').hidden
        || !$('addbox').hidden || !$('sheet-wrap').hidden || !$('cd-wrap').hidden || !$('rg-wrap').hidden;
    window.ledgerBack = () => {
        if (!$('ask-wrap').hidden) { closeAsk(null); return true; }
        if (!$('pv').hidden) { closeViewer(); return true; }
        if (!$('memo-dd').hidden) { $('memo-dd').hidden = true; return true; }
        if (!$('addbox').hidden) { $('addbox').hidden = true; return true; }
        if (!$('rg-wrap').hidden) { closeRange(); return true; }
        if (!$('cd-wrap').hidden && $('sheet-wrap').hidden) { closeCatDetail(); return true; }
        // 입력·고치기 창: 펼친 분류 목록·수정 이력부터 접고, 그다음 창을 닫음
        if (!$('sheet-wrap').hidden) {
            if (st.catOpen) { st.catOpen = false; renderCats(); return true; }
            if (!$('hist-panel').hidden) { showHist(false); return true; }
            if (!$('ntc-panel').hidden) { showNtc(false); return true; }
            closeEntry(); return true;
        }
        // 설정: 그 페이지에서 펼친 분류 고치기·추가, 반복 결제 고치기부터 접음
        if ($('app').classList.contains('settings-open')) {
            if (st.cedFor != null || st.caddKind) { st.cedFor = null; st.caddKind = null; renderCatAdmin(); return true; }
            if (st.recOpen != null) { st.recOpen = null; renderRecurring(); return true; }
            setBack(); return true;
        }
        if (st.newCatFor != null) { st.newCatFor = null; renderInbox(); return true; }
        if (st.search) { openSearch(false); return true; }
        // 결제 확인: 펼친 결제를 먼저 접음 (접을 때처럼 고친 것은 저장)
        if (inboxOpen() && st.ibOpen.size) {
            const ids = [...st.ibOpen];
            (async () => {
                for (const id of ids) { await saveIbFields(id); st.ibOpen.delete(id); }
                renderInbox();
            })();
            return true;
        }
        if (inboxOpen()) { closeInbox(); return true; }
        // 달력에서 날짜를 눌러 연 그날 내역 → 달력 탭 (그 달 전체로, 보던 자리로)
        if (st.dayFrom && st.view === 'list') {
            const from = st.dayFrom;
            st.dayFrom = null;
            st.mode = 'month';
            st.view = from.view;
            render();
            window.scrollTo(0, from.y);
            return true;
        }
        // 아래 메뉴의 달력·분석 탭 → 내역 탭 (첫 탭에서만 앱이 홈 탭으로)
        if (st.view !== 'list') { st.view = 'list'; window.scrollTo(0, 0); renderViews(); return true; }
        // 하루 보기 → 그 달 보기, 기간 보기 → 그 기간 끝 달
        if (st.mode === 'day') { st.mode = 'month'; render(); return true; }
        if (st.mode === 'range') { exitRange(); return true; }
        return false;
    };
    // ==========================================
    // 설정 (머리줄 '설정' → 같은 페이지의 #settings): 목록(휴대폰 연결 · 가게 규칙 · 버린 알림 · 분류 · 함께 쓰는 사람 · 전체 설정),
    // 줄을 누르면 그 페이지(#settings/hook 등). 주소에 한 칸씩 넣어 두므로 ←·브라우저·앱의 뒤로가기로 목록, 다시 메인
    // ==========================================
    const SET_TITLES = { hook: '휴대폰 연결', send: '상대방에게 보내기', rules: '가게 규칙', names: '가게 이름', parse: '알림 읽는 법', trash: '버린 알림', repeat: '반복 결제', cats: '분류', users: '함께 쓰는 사람' };
    function renderSetTabs() {
        const admin = !!(st.me && st.me.admin);
        if (!SET_TITLES[st.setTab] || (!admin && st.setTab === 'users')) st.setTab = null;
        const tab = st.setTab;
        document.querySelectorAll('#set-view .admin-only').forEach(b => { if (!b.classList.contains('set-pane')) b.hidden = !admin; });
        $('set-home').hidden = !!tab;
        $('set-title').textContent = tab ? SET_TITLES[tab] : '가계부 설정';
        document.querySelectorAll('#set-view .set-pane').forEach(p => { p.hidden = p.dataset.pane !== tab; });
    }
    function showSettings(on) {
        $('app').classList.toggle('settings-open', on);
        if (on) { renderSetTabs(); window.scrollTo(0, 0); }
        renderViews();
    }
    // 설정 안에서 쌓은 주소 칸 수 (메인 → #settings 1, → #settings/hook 2)
    const setLevel = () => (history.state || {}).ledgerSet || 0;
    function pushSet(tab) {
        const s = history.state || {};
        history.pushState({ ...s, navDepth: (s.navDepth || 0) + 1, ledgerSettings: 1, ledgerSet: (s.ledgerSet || 0) + 1 }, '', tab ? `#settings/${tab}` : '#settings');
    }
    // ← (앱의 뒤로가기도): 페이지면 목록으로, 목록이면 메인으로
    function setBack() {
        if (st.setTab === 'send' && st.sr) { srClose(); return; }
        if (st.setTab) {
            if (setLevel() >= 2) { history.back(); return; }
            history.replaceState(history.state, '', '#settings');
            st.setTab = null; renderSetTabs(); window.scrollTo(0, 0);
        } else closeSettings();
    }
    // 앱(YeYe홈)이 부름: 위쪽 '설정' → 가계부 설정 (로그인 전이면 false → 앱이 자기 설정을 엶)
    window.appOpenSettings = () => { if (!st.me) return false; openSettings(); return true; };
    window.appOpenHook = () => { if (!st.me) return false; openSettings('hook'); return true; };   // 앱(1.70부터) 위쪽 안내 줄 '눌러서 연결하기'
    // ---- 결제 확인 화면 (#inbox): 홈 탭의 '확인할 결제'를 눌러 옴. 주소에 #inbox 한 칸을 넣어 ←·뒤로가기로 가계부 첫 화면
    const inboxOpen = () => $('app').classList.contains('inbox-open');
    function setInboxPage(on) {
        $('app').classList.toggle('inbox-open', on);
        if (on) window.scrollTo(0, 0);
        renderInbox();
        // 한 줄(ib-bar)을 눌러 왔으면 보던 자리로, 다른 메뉴로 가면 맨 위로. 브라우저가 popstate 뒤에 예전 스크롤로 되돌려서 그다음에 한 번 더
        if (!on && st.ibFrom != null) {
            const y = st.ibFrom;
            st.ibFrom = null;
            window.scrollTo(0, y);
            setTimeout(() => window.scrollTo(0, y));
        }
    }
    function showInboxPage() {
        if (location.hash === '#inbox') history.replaceState(history.state, '', location.pathname + location.search);
        if (st.search) openSearch(false);
        if ($('app').classList.contains('settings-open')) { st.setTab = null; showSettings(false); }
        if (!inboxOpen()) {
            const s = history.state || {};
            history.pushState({ ...s, navDepth: (s.navDepth || 0) + 1, ledgerInbox: 1 }, '', '#inbox');
        }
        setInboxPage(true);
        loadInbox();
    }
    function closeInbox() {
        if (!inboxOpen()) return;
        if ((history.state || {}).ledgerInbox && location.hash === '#inbox') { history.back(); return; }
        if (location.hash === '#inbox') history.replaceState(history.state, '', location.pathname + location.search);
        setInboxPage(false);
    }
    $('ib-back').addEventListener('click', closeInbox);
    $('ib-bar').addEventListener('click', () => { st.ibFrom = window.scrollY; showInboxPage(); });
    // 앱(YeYe홈)이 부름: 가계부 탭이 이미 열려 있을 때 홈 탭의 '확인할 결제'를 누름
    window.appShowInbox = () => { if (st.me) showInboxPage(); };
    function openSettings(tab) {
        if (!location.hash.startsWith('#settings')) pushSet(null);
        if (tab && st.setTab !== tab) pushSet(tab);
        st.setTab = tab || st.setTab || null;
        if (!tab && setLevel() === 1) st.setTab = null;
        showSettings(true);
    }
    function closeSettings() {
        const lv = setLevel();
        if (location.hash.startsWith('#settings') && lv > 0) { history.go(-lv); return; }
        if (location.hash.startsWith('#settings')) history.replaceState(history.state, '', location.pathname + location.search);
        st.setTab = null;
        showSettings(false);
    }
    window.addEventListener('popstate', () => {
        if (!st.me) return;
        if (inboxOpen() !== (location.hash === '#inbox')) { setInboxPage(location.hash === '#inbox'); if (inboxOpen()) loadInbox(); }
        const on = location.hash.startsWith('#settings');
        st.setTab = on ? location.hash.split('/')[1] || null : null;
        if (st.setTab !== 'send' && st.sr) { st.sr = null; renderSend(); }
        showSettings(on);
        if (st.setTab === 'parse') prFromHistory();
    });
    $('set-open').addEventListener('click', () => {
        // 허락을 기다리는 사람이 있으면 그 페이지부터
        openSettings(!$('set-dot').hidden ? 'users' : null);
    });
    $('set-back').addEventListener('click', setBack);
    $('app-hint-btn').addEventListener('click', () => openSettings('hook'));
    $('set-home').addEventListener('click', e => {
        const b = e.target.closest('[data-tab]');
        if (!b) return;
        pushSet(b.dataset.tab);
        st.setTab = b.dataset.tab;
        if (st.setTab === 'parse') { st.pr = null; st.pd = null; $('pr-home-msg').textContent = ''; prRender(); }
        if (st.setTab === 'send') { st.sr = null; $('sr-msg').textContent = ''; renderSend(); }
        renderSetTabs();
        window.scrollTo(0, 0);
    });

    // 다른 화면에 갔다 오면(휴대폰에서 결제 뒤 열었을 때 등) 대기함을 새로
    // 내역도 새로: 다른 기기에서 바꾼 것(지운 사진 등)이 앱 화면에 그대로 남지 않게. 방금 읽었으면 건너뜀
    function refreshFromOutside() {
        if (!st.me) return;
        loadInbox();
        if (Date.now() - (st.loadedAt || 0) > 3000) load();
    }
    document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshFromOutside(); });
    // 앱(YeYe홈)이 다른 탭에서 이 탭으로 올 때 부름 (이름은 홈 탭 것과 같이 씀)
    window.homeRefresh = refreshFromOutside;
    setInterval(() => { if (!document.hidden && st.me) loadInbox(); }, 60000);

    boot();
})();
