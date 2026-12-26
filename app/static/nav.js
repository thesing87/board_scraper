// 모든 페이지 공통 바로가기 메뉴 + 통합 다크 모드(auto/light/dark) + 공유 버튼.
//  - 두 줄 메뉴(B안): 윗줄 사이트 기능, 아랫줄 'YeYe홈' 기능 (YeYe홈 기능이 둘 이상 보일 때). 묶음 칸 말고는 모두 한 번 탭으로 이동
//  - 묶음(GROUPS): 게시판·인기글·밈은 '커뮤니티', 유지비·충전기·주유비는 '자동차' 한 칸 (연한 파란 바탕에 이름 뒤 ›). 누르면 이동하지 않고 아래로 목록만 펼쳐지고, 고르면 그 화면으로.
//    묶음 안의 화면에서는 칸 이름이 지금 화면 이름으로 바뀌고('커뮤니티' 자리에 '밈'), 다른 화면으로 가면 돌아옴. 쓸 수 있는 것이 하나뿐이면 묶지 않고 그 이름 그대로
//  - 넓은 화면: 조용한 고스트 탭 + 현재 페이지 강조 알약 (폭이 모자라면 줄 안에서 줄바꿈)
//  - 휴대폰(<=820px): 줄마다 슬림 가로 스크롤 칩, 지금 페이지 칩이 보이게 자동 스크롤
'use strict';

(function () {
    const svg = body => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
    const GRID = '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"></rect><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"></rect>'
        + '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"></rect><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"></rect>';
    const THEME_ICONS = {
        auto: svg('<rect x="3" y="4" width="18" height="12" rx="2"></rect><path d="M8 20h8M12 16v4"></path>'),
        light: svg('<circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"></path>'),
        dark: svg('<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>'),
    };
    // 다른 탭이나 창에서 아이디를 바꿨으면(account.js) 이 화면은 앞사람의 것: 하던 판·적던 글이 새 아이디로 저장되지 않게 더 보내지 않고 다시 읽음
    const TURN_KEY = 'account_turn';
    const lookUp = key => { try { return localStorage.getItem(key) || ''; } catch (e) { return ''; } };
    const turn = lookUp(TURN_KEY);
    const stale = () => lookUp(TURN_KEY) !== turn;
    const realFetch = window.fetch, realBeacon = navigator.sendBeacon;
    window.fetch = (...args) => {
        if (stale()) return new Promise(() => {});
        const answer = realFetch.apply(window, args);
        // YeYe홈 화면들의 로그인·로그아웃은 화면을 다시 읽지 않으므로, 끝나면 위쪽 바의 이름 단추도 새로
        if (args[0] === '/api/ledger/session' && /"action":"log(in|out)"/.test((args[1] || {}).body)) answer.then(askWho).catch(() => { /* 연결 끊김 */ });
        return answer;
    };
    const askWho = () => realFetch.call(window, '/api/board/session', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
        body: JSON.stringify({ action: 'me' }) }).then(res => res.ok ? res.json() : null).then(data => { if (data) sawAccount(data); });
    if (realBeacon) navigator.sendBeacon = (...args) => stale() || realBeacon.apply(navigator, args);
    window.addEventListener('storage', e => { if (e.key === TURN_KEY && stale()) location.reload(); });
    window.addEventListener('pageshow', e => { if (e.persisted && stale()) location.reload(); });

    const THEME_LABELS = { auto: '자동', light: '밝게', dark: '어둡게' };
    const THEME_ORDER = ['auto', 'light', 'dark'];
    const THEME_KEY = 'theme';
    const DARK_MQ = window.matchMedia('(prefers-color-scheme: dark)');

    // YeYe홈 앱(1.70부터): 고른 것은 앱이 기억하고(위쪽 탭 줄도 같이 바뀜), 휴대폰이 어두운지도 앱이 알려 줌 (앱의 웹 화면은 늘 밝다고 답하는 휴대폰이 있음)
    const APP = window.LedgerApp && window.LedgerApp.setTheme ? window.LedgerApp : null;
    function systemDark() {
        try { if (APP) return !!APP.systemDark(); } catch (e) { /* 아래로 */ }
        return DARK_MQ.matches;
    }
    function getTheme() {
        try {
            if (APP) { const a = APP.theme(); return THEME_ORDER.includes(a) ? a : 'auto'; }
            const v = localStorage.getItem(THEME_KEY);
            return THEME_ORDER.includes(v) ? v : 'auto';
        } catch (e) { return 'auto'; }
    }
    function applyTheme() {
        const pref = getTheme();
        const dark = pref === 'dark' || (pref === 'auto' && systemDark());
        document.documentElement.classList.toggle('theme-dark', dark);
        document.documentElement.dataset.theme = dark ? 'dark' : 'light';
        document.documentElement.dataset.themePref = pref;
        if (document.body) document.body.classList.toggle('theme-dark', dark);
        const meta = document.getElementById('theme-color') || document.querySelector('meta[name="theme-color"]');
        if (meta) {
            const lightDefault = meta.dataset.light || meta.getAttribute('content') || '#F4F5F7';
            if (!meta.dataset.light && lightDefault !== '#181B21') meta.dataset.light = lightDefault;
            meta.setAttribute('content', dark ? '#181B21' : (meta.dataset.light || '#F4F5F7'));
        }
        document.querySelectorAll('.site-theme-btn').forEach(btn => {
            const label = `테마: ${THEME_LABELS[pref]} (누르면 변경)`;
            btn.innerHTML = THEME_ICONS[pref];
            btn.title = label;
            btn.setAttribute('aria-label', label);
            btn.dataset.themePref = pref;
        });
    }
    function setTheme(pref) {
        if (!THEME_ORDER.includes(pref)) return;
        try { if (APP) APP.setTheme(pref); else localStorage.setItem(THEME_KEY, pref); } catch (e) { /* 저장 불가 */ }
        themeChanged();
    }
    function themeChanged() {
        applyTheme();
        window.dispatchEvent(new CustomEvent('site-theme-change', { detail: { theme: getTheme() } }));
    }
    function cycleTheme() {
        const cur = getTheme();
        const next = THEME_ORDER[(THEME_ORDER.indexOf(cur) + 1) % THEME_ORDER.length];
        setTheme(next);
        navToast(`화면 테마: ${THEME_LABELS[next]}`);
    }
    applyTheme();
    DARK_MQ.addEventListener('change', themeChanged);
    window.addEventListener('storage', e => { if (e.key === THEME_KEY) themeChanged(); });
    window.appThemeChanged = themeChanged;   // 앱: 다른 탭에서 골랐거나 휴대폰이 어두워졌을 때
    window.siteTheme = { get: getTheme, set: setTheme };

    // 스크립트가 직접 칠하는 색(근무·분류·사람 색): 밝을 때와 어두울 때 색을 함께 적어 두면 화면 모드를 바꿔도 다시 그리지 않아도 됨 (tokens.css의 --lt·--dk)
    const both = (light, dark) => `var(--lt, ${light}) var(--dk, ${dark})`;
    function hueSat(hex) {
        const [r, g, b] = [1, 3, 5].map(i => parseInt(String(hex).slice(i, i + 2), 16) / 255);
        const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
        if (!d) return [0, 0];
        const h = max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
        return [Math.round(h * 60), Math.round(d / (1 - Math.abs(max + min - 1)) * 100)];
    }
    const tone = (hex, most, k, l) => { const [h, s] = hueSat(hex); return `hsl(${h}, ${Math.round(Math.min(s, most) * k)}%, ${l}%)`; };
    window.siteTint = {
        both,
        bg: (hex, light) => both(light, tone(hex, 62, 0.72, 19)),      // 색 바탕
        ink: (hex, light) => both(light, tone(hex, 62, 1, 80)),        // 그 바탕 위 글씨
        text: (hex, light) => both(light, tone(hex, 75, 1, 74)),       // 바탕 없이 색만 있는 글씨
        row: (hex, light) => both(light, tone(hex, 50, 0.46, 14.5)),   // 줄 전체의 옅은 바탕
    };

    // 메뉴 한 칸으로 묶는 화면들 (ITEMS의 group)
    const GROUPS = {
        community: { label: '커뮤니티', color: '#185FA5', icon: '<path d="M4.5 5H15a1.5 1.5 0 0 1 1.5 1.5v6A1.5 1.5 0 0 1 15 14H9.5l-4 3.2V14h-1A1.5 1.5 0 0 1 3 12.5v-6A1.5 1.5 0 0 1 4.5 5z"></path><path d="M20.5 9.5V17a1.5 1.5 0 0 1-1.5 1.5h-.5V21l-3-2.5h-3"></path>' },
        car: { label: '자동차', color: '#0B7A5E', icon: '<path d="M4 16.5V12l2-5.5A2 2 0 0 1 7.9 5h8.2A2 2 0 0 1 18 6.5l2 5.5v4.5a.5.5 0 0 1-.5.5h-15a.5.5 0 0 1-.5-.5z"></path><path d="M4 12h16M6.5 17v2M17.5 17v2M7.5 14.5h.01M16.5 14.5h.01"></path>' },
    };
    const ITEMS = [
        { key: 'home', href: '/', label: '대시보드', short: '홈', color: '#2563EB', icon: GRID },
        { key: 'board', group: 'community', feature: 'board', href: '/board/#home', label: '게시판', short: '게시판', color: '#185FA5', icon: '<circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path>' },
        { key: 'popular', group: 'community', feature: 'board', href: '/board/#popular', label: '인기글', short: '인기글', color: '#C2410C', icon: '<path d="M12 3c.5 3 4 5.2 4 9.5a4 4 0 0 1-8 0c0-1.8.8-3 2-4 .2 1.7 1 2.6 2 2.8-.3-3 .2-5.6 0-8.3z"></path>' },
        { key: 'memes', group: 'community', feature: 'memes', href: '/memes/', label: '밈', short: '밈', color: '#E11D48', icon: '<circle cx="12" cy="12" r="8.5"></circle><path d="M8.5 14c.9 1.4 2.1 2 3.5 2s2.6-.6 3.5-2M9 9.5h.01M15 9.5h.01"></path>' },
        { key: 'apt', feature: 'apt', href: '/apt/', label: '실거래가', short: '실거래', color: '#993556', icon: '<rect x="5" y="3" width="14" height="18" rx="1.5"></rect><path d="M9 7h1.5M13.5 7H15M9 11h1.5M13.5 11H15M9 15h1.5M13.5 15H15"></path>' },
        { key: 'ev', group: 'car', feature: 'ev', href: '/ev/', label: '유지비', short: '유지비', color: '#0B7A5E', icon: '<path d="M13 3L5 14h6l-1 7 8-11h-6l1-7z"></path>' },
        { key: 'charger', group: 'car', feature: 'charger', href: '/charger/', label: '충전기', short: '충전기', color: '#0E9F6E', icon: '<path d="M7 3v5M13 3v5M5 8h10v4a5 5 0 0 1-10 0z"></path><path d="M10 17v2a2 2 0 0 0 2 2h3a3 3 0 0 0 3-3v-6"></path>' },
        { key: 'fuel', group: 'car', feature: 'fuel', href: '/fuel/', label: '주유비', short: '주유비', color: '#B4540A', icon: '<path d="M5 20V5.5A1.5 1.5 0 0 1 6.5 4h6A1.5 1.5 0 0 1 14 5.5V20"></path><path d="M3.5 20h12M7.5 7.5h4v3.5h-4z"></path><path d="M14 12h1.5a1.5 1.5 0 0 1 1.5 1.5V16a1.5 1.5 0 0 0 3 0V9l-3-3"></path>' },
        { key: 'comics', feature: 'comics', href: '/comics/', label: '만화', short: '만화', color: '#BE185D', icon: '<path d="M3 5.5C5.5 4.5 8.5 4.5 12 6c3.5-1.5 6.5-1.5 9-.5v13c-2.5-1-5.5-1-9 .5-3.5-1.5-6.5-1.5-9-.5z"></path><path d="M12 6v13.5"></path>' },
        { key: 'videos', feature: 'videos', secret: true, href: '/videos/', label: '동영상', short: '동영상', color: '#7C3AED', icon: '<rect x="3" y="5" width="18" height="14" rx="2.5"></rect><path d="M10 9.5v5l4.5-2.5z"></path>' },
        // 수집 통계(/stats/)는 메뉴에 없음: 관리자 페이지의 탭 (아래 .site-subnav), 허락받은 회원은 대시보드 카드로
        // 관리자만 (localai.py): 집 PC 전원과 로컬 AI
        { key: 'ai', adminOnly: true, href: '/ai/', label: '로컬 AI', short: 'AI', color: '#4F46E5', icon: '<rect x="6" y="6" width="12" height="12" rx="2.5"></rect><path d="M9.5 3v3M14.5 3v3M9.5 18v3M14.5 18v3M3 9.5h3M3 14.5h3M18 9.5h3M18 14.5h3"></path>' },
        // ---- 여기부터 YeYe홈 앱(안드로이드)의 탭과 같은 화면 (app: true)
        { key: 'yeye', app: true, feature: 'yeye', href: '/yeye/', label: '홈', short: '홈', title: 'YeYe홈', color: '#0F6E56', icon: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"></path>' },
        { key: 'stocks', app: true, feature: 'stocks', href: '/stocks/', label: '주식', short: '주식', color: '#C8463D', icon: '<path d="M3 17l6-6 4 4 8-8"></path><path d="M15 7h6v6"></path>' },
        { key: 'ledger', app: true, feature: 'ledger', href: '/ledger/', label: '가계부', short: '가계부', color: '#1D9E75', icon: '<rect x="3" y="6" width="18" height="13" rx="3"></rect><path d="M3 10h13a2 2 0 0 1 0 4h-1"></path>' },
        { key: 'card', app: true, feature: 'card', href: '/cards/', label: '카드', short: '카드', color: '#534AB7', icon: '<rect x="3" y="5" width="18" height="14" rx="2"></rect><path d="M3 10h18"></path>' },
        { key: 'duty', app: true, feature: 'duty', href: '/duty/', label: '근무표', short: '근무표', color: '#D4537E', icon: '<rect x="3.5" y="5" width="17" height="15" rx="2"></rect><path d="M3.5 10h17M8 3v4M16 3v4"></path>' },
        { key: 'memo', app: true, feature: 'memo', href: '/memo/', label: '메모', short: '메모', color: '#B48A00', icon: '<path d="M5 3h10l4 4v14H5z"></path><path d="M15 3v4h4M8.5 12h7M8.5 16h5"></path>' },
        { key: 'interior', app: true, feature: 'interior', href: '/interior/', label: '인테리어', short: '인테리어', color: '#0E7490', icon: '<path d="M3 11 12 4l9 7v9H3z"></path><path d="M9 20v-5h6v5"></path>' },
        { key: 'karaoke', app: true, feature: 'karaoke', href: '/karaoke/', label: '노래', short: '노래', color: '#DC2626', icon: '<rect x="9" y="3" width="6" height="11" rx="3"></rect><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"></path>' },
        { key: 'games', app: true, feature: 'games', href: '/games/', label: '게임', short: '게임', color: '#B45309', icon: '<rect x="2.5" y="7" width="19" height="11" rx="5.5"></rect><path d="M7 11v3M5.5 12.5h3M15.5 11.5h.01M17.5 13.8h.01"></path>' },
    ];
    const narrow = window.matchMedia('(max-width: 820px)');

    // 묶음 칸의 표시: 누르면 아래로 목록이 펼쳐짐 (펼친 동안은 화살표도 아래로, nav.css)
    const SUB_MARK = '<svg class="site-nav-more" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 5l7 7-7 7"></path></svg>';
    function itemHtml(item, current) {
        const on = item.key === current;
        return `<a class="site-nav-item${on ? ' is-current' : ''}" href="${item.href}" data-nav="${item.key}"${on ? ' aria-current="page"' : ''}`
            + `${item.title ? ` title="${item.title}" aria-label="${item.title}"` : ''} style="--nav-color:${item.color}">`
            + svg(item.icon)
            + `<span class="site-nav-long">${item.label}</span><span class="site-nav-short">${item.short}</span>`
            + `<span class="site-nav-badge" data-badge="${item.key}" hidden></span></a>`;
    }
    // 묶음 칸: 이동하지 않고 아래로 목록만 펼치는 단추. 안에 든 화면 이름들은 마우스를 올리면 보임.
    // 그 묶음 안의 화면에 있으면 묶음 이름 대신 지금 화면의 이름·아이콘·새 글 수 (밈 화면에서는 '커뮤니티' 자리에 '밈')
    function groupHtml(key, members, current) {
        const group = GROUPS[key], names = members.map(i => i.label).join(' · ');
        const here = members.find(i => i.key === current);
        const shown = here || { ...group, key, short: group.label };
        return `<button type="button" class="site-nav-item has-sub${here ? ' is-current' : ''}" data-nav="${shown.key}" data-group="${key}" aria-expanded="false"${here ? ' aria-current="page"' : ''}`
            + ` title="${here ? `${group.label}: ${names}` : names}" style="--nav-color:${shown.color}">`
            + svg(shown.icon)
            + `<span class="site-nav-long">${shown.label}</span><span class="site-nav-short">${shown.short}</span>`
            + `<span class="site-nav-badge" data-badge="${shown.key}" hidden></span>${SUB_MARK}</button>`;
    }

    // 메뉴 한 줄: 묶음은 첫 화면 자리에 한 칸으로
    function rowHtml(items, current) {
        return items.map((item, at) => {
            const members = items.filter(i => i.group && i.group === item.group);
            if (members.length < 2) return itemHtml(item, current);
            if (items.indexOf(members[0]) !== at) return '';
            return groupHtml(item.group, members, current);
        }).join('');
    }

    // 새 글 수: 메뉴를 다시 그려도 남게 기억해 둠. 접힌 묶음에는 그 안의 수를 더해서
    const badges = {};
    function paintBadges() {
        document.querySelectorAll('.site-nav [data-badge], .site-nav-menu [data-badge]').forEach(el => {
            const key = el.dataset.badge;
            const count = GROUPS[key] ? ITEMS.reduce((sum, i) => sum + (i.group === key ? badges[i.key] || 0 : 0), 0) : badges[key] || 0;
            el.hidden = !count;
            el.textContent = count > 99 ? '99+' : String(count || '');
        });
    }

    const REVEAL_TAPS = 5, REVEAL_WINDOW_MS = 3000;
    let revealed = false;

    function isAdmin() {
        try { return !!localStorage.getItem('admin_token'); } catch (e) { return false; }
    }

    const FEATURES_KEY = 'site_features';
    function features() {
        if (isAdmin()) return null;
        try {
            const saved = JSON.parse(localStorage.getItem(FEATURES_KEY) || 'null');
            return Array.isArray(saved) ? saved : null;
        } catch (e) { return null; }
    }

    // 휴대폰 칩 줄: 지금 페이지 칩이 줄 밖에 가려져 있으면 줄 가운데쯤 보이게 (이미 보이면 그대로)
    function revealCurrent(nav) {
        (nav.classList.contains('is-split') ? nav.querySelectorAll('.site-nav-row') : [nav]).forEach(row => {
            const cur = row.querySelector('.is-current');
            if (!cur) return;
            if (cur.offsetLeft >= row.scrollLeft && cur.offsetLeft + cur.offsetWidth <= row.scrollLeft + row.clientWidth) return;
            row.scrollLeft = Math.max(0, cur.offsetLeft - Math.max(0, row.clientWidth - cur.offsetWidth) / 2);
        });
    }

    const seesAll = () => isAdmin() || (features() || []).includes('*');
    // 이 기기에서 메뉴에 보일 화면들
    function shownItems(current) {
        const got = features() || [], admin = seesAll();
        return ITEMS.filter(item => item.key === current
            || (item.adminOnly ? admin : (!item.feature || admin || got.includes(item.feature)) && (!item.secret || revealed)));
    }

    // 묶음 칸을 누르면 그 아래에 뜨는 목록 (한 번에 하나, 지금 화면에는 ✓). 휴대폰 메뉴 줄은 가로로 넘기는 칸이라 안에 두면 잘려서 body에 띄움
    let menu = null;   // { key, nav, button, box, at(띄울 때 단추 자리) }
    function closeMenu(focusBack = false) {
        if (!menu) return;
        const { button, box } = menu;
        menu = null;
        box.remove();
        button.setAttribute('aria-expanded', 'false');
        button.removeAttribute('aria-controls');
        if (focusBack) button.focus({ preventScroll: true });
    }
    function openMenu(nav, key, focusFirst) {
        closeMenu();
        const button = nav.querySelector(`button[data-group="${key}"]`);
        if (!button) return;
        const box = document.createElement('div');
        box.id = box.className = 'site-nav-menu';
        box.setAttribute('role', 'group');
        box.setAttribute('aria-label', GROUPS[key].label);
        const current = nav.dataset.current || '';
        box.innerHTML = shownItems(current).filter(item => item.group === key)
            .map(item => `<a href="${item.href}" data-nav="${item.key}"${item.key === current ? ' aria-current="page"' : ''} style="--nav-color:${window.siteTint.text(item.color, item.color)}">${svg(item.icon)}<span>${item.label}</span>`
                + `<span class="site-nav-badge" data-badge="${item.key}" hidden></span></a>`).join('');
        document.body.appendChild(box);
        const at = button.getBoundingClientRect();
        box.style.top = `${at.bottom + 5}px`;
        box.style.left = `${Math.max(8, Math.min(at.left, document.documentElement.clientWidth - box.offsetWidth - 8))}px`;
        box.style.maxHeight = `${window.innerHeight - at.bottom - 13}px`;
        button.setAttribute('aria-expanded', 'true');
        button.setAttribute('aria-controls', box.id);
        menu = { key, nav, button, box, at };
        paintBadges();
        box.addEventListener('click', e => {
            const link = e.target.closest('a');
            if (!link) return;
            setTimeout(closeMenu);
            follow(e, link);
        });
        if (focusFirst) box.querySelector('a').focus({ preventScroll: true });
    }
    // 바깥을 누르거나(다른 사이트 글 iframe 포함), 화면이 움직여 단추 자리가 바뀌면 닫음
    document.addEventListener('pointerdown', e => {
        if (menu && !menu.box.contains(e.target) && !menu.button.contains(e.target)) closeMenu();
    }, true);
    window.addEventListener('blur', () => { if (document.activeElement && document.activeElement.tagName === 'IFRAME') closeMenu(); });
    const closeIfMoved = () => {
        if (!menu) return;
        const now = menu.button.getBoundingClientRect();
        if (Math.abs(now.left - menu.at.left) > 1 || Math.abs(now.bottom - menu.at.bottom) > 1) closeMenu();
    };
    window.addEventListener('scroll', closeIfMoved, { capture: true, passive: true });
    window.addEventListener('resize', closeIfMoved);
    // 키보드: Esc 닫기, ↑·↓ 옮기기, 목록 끝에서 Tab이면 닫고 메뉴의 다음 칸으로
    document.addEventListener('keydown', e => {
        if (!menu) return;
        const links = [...menu.box.querySelectorAll('a')];
        const at = links.indexOf(document.activeElement);
        if (e.key === 'Escape') closeMenu(true);
        else if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && (at >= 0 || document.activeElement === menu.button)) {
            const step = e.key === 'ArrowDown' ? 1 : -1;
            links[at < 0 ? (step > 0 ? 0 : links.length - 1) : (at + step + links.length) % links.length].focus();
        } else if (e.key === 'Tab' && at === (e.shiftKey ? 0 : links.length - 1)) {
            closeMenu(true);
            if (!e.shiftKey) return;
        } else return;
        e.preventDefault();
        e.stopPropagation();
    }, true);

    // 메뉴에서 고른 화면이 지금 페이지 안에 있으면(게시판 ↔ 인기글) 페이지를 다시 읽지 않고 그 보기로
    function follow(e, link) {
        const url = new URL(link.href);
        if (url.pathname !== window.location.pathname) return;
        const inPage = typeof window.siteNav.onSamePage === 'function';
        if (!inPage && !url.hash) return;
        e.preventDefault();
        closeMenu(true);
        if (inPage) {
            window.siteNav.onSamePage(link.dataset.nav);
        } else {
            window.location.hash = url.hash;
            window.location.reload();
        }
    }

    function render(nav) {
        const current = nav.dataset.current || '';
        const reopen = menu && menu.nav === nav ? { key: menu.key, focus: menu.box.contains(document.activeElement) } : null;
        closeMenu();
        // 다시 그려도 줄을 넘겨 둔 자리와 묶음 칸의 키보드 초점은 그대로
        const rows = () => [...nav.querySelectorAll('.site-nav-row')];
        const lefts = rows().map(row => row.scrollLeft);
        const focused = nav.contains(document.activeElement) && document.activeElement.dataset.group;
        const admin = seesAll();
        const shown = shownItems(current);
        const app = shown.filter(item => item.app);
        const split = app.length >= 2;
        const plain = split ? shown.filter(item => !item.app) : shown;

        nav.setAttribute('aria-label', '바로가기');
        nav.classList.toggle('is-split', split);
        nav.innerHTML = split
            ? `<div class="site-nav-row site-nav-row-site">${rowHtml(plain, current)}</div>`
            + `<div class="site-nav-row site-nav-row-app" role="group" aria-label="YeYe홈 앱">`
            + `<span class="site-nav-row-label" aria-hidden="true">YeYe홈</span>`
            + `${app.map(item => itemHtml(item, current)).join('')}</div>`
            : rowHtml(plain, current);
        rows().forEach((row, i) => { if (lefts[i]) row.scrollLeft = lefts[i]; });
        const back = focused && nav.querySelector(`button[data-group="${focused}"]`);
        if (back) back.focus({ preventScroll: true });
        paintBadges();
        // 관리자 페이지의 탭(회원 | 수집 통계): 통계만 허락받은 회원에게는 안 보임
        document.querySelectorAll('.site-subnav').forEach(tabs => { tabs.hidden = !admin; });
        if (admin) document.querySelectorAll('h1[data-admin-title]').forEach(h1 => { h1.textContent = h1.dataset.adminTitle; });
        const compact = () => {
            nav.classList.toggle('is-compact', narrow.matches);
            if (narrow.matches) revealCurrent(nav);
        };
        compact();
        if (reopen) openMenu(nav, reopen.key, reopen.focus);   // 펼친 사이 로그인 확인이 끝나 메뉴를 다시 그렸을 때
        if (nav.dataset.rendered) return;
        nav.dataset.rendered = '1';
        narrow.addEventListener('change', compact);
        nav.addEventListener('click', e => {
            const fold = e.target.closest('button[data-group]');
            if (fold) {
                if (menu && menu.button === fold) closeMenu();
                else openMenu(nav, fold.dataset.group, e.detail === 0);   // detail 0: 키보드로 누름
                return;
            }
            const link = e.target.closest('a[data-nav]');
            if (link) follow(e, link);
        });
    }

    // ---- 이 기기의 아이디들 (바꾸는 창은 account.js, 처음 열 때 읽음). 아이디와 이름만 기억하고 지금 쓰는 아이디가 맨 앞
    const HERE_KEY = 'accounts_here';
    const accountsHere = () => { try { return JSON.parse(lookUp(HERE_KEY) || '[]').filter(a => a && a.id && a.name); } catch (e) { return []; } };
    let me = isAdmin() || features() ? accountsHere()[0] || null : null, kit = null;      // 서버가 누구인지 답하기 전에는 마지막으로 알던 사람
    const FACES = ['#FFD43B', '#BFE3FF', '#FFD0DC', '#CDEBC5', '#E3D4FF', '#FFD9B0'];
    function face({ id, name }) {
        const color = FACES[[...String(id)].reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 9973, 7) % FACES.length];
        const first = ([...String(name)][0] || '?').replace(/[&<>"']/g, '?');
        return `<span class="acc-face" style="background:${color}" aria-hidden="true">${first}</span>`;
    }
    function paintWho() {
        document.querySelectorAll('.site-who').forEach(button => {
            button.hidden = !me;
            if (!me) return;
            button.innerHTML = face(me) + '<span></span>';
            button.lastChild.textContent = me.name;
            button.title = `${me.name}(${me.id}) · 아이디 바꾸기`;
            button.setAttribute('aria-label', `지금 ${me.name}. 아이디 바꾸기`);
        });
    }
    // 서버가 알려 준 지금 로그인한 사람 (세션 답의 role·login_id·name)
    function sawAccount(data) {
        me = data.role && data.login_id ? { id: data.login_id, name: data.name, admin: data.role === 'admin' } : null;
        if (me && !lookUp('account_short')) {
            try { localStorage.setItem(HERE_KEY, JSON.stringify([me, ...accountsHere().filter(a => a.id !== me.id)].slice(0, 8))); } catch (e) { /* 저장 불가 */ }
        }
        paintWho();
    }
    function accountKit() {
        kit = kit || new Promise((done, failed) => {
            const css = document.createElement('link'), js = document.createElement('script');
            css.rel = 'stylesheet';
            css.href = '/account.css';
            css.onload = () => document.head.appendChild(js);      // 모양을 읽은 뒤에 (맨 글자가 먼저 보이지 않게)
            js.src = '/account.js';
            js.onload = () => done(window.siteAccounts);
            css.onerror = js.onerror = () => { kit = null; failed(new Error('account')); };
            document.head.appendChild(css);
        });
        return kit;
    }
    function openAccounts(anchor) {
        return accountKit().then(accounts => accounts.open(me, anchor)).catch(() => navToast('지금은 열 수 없어요. 연결을 확인해 주세요', 2600));
    }

    window.siteNav = {
        onSamePage: null,
        toast: navToast,   // 화면 아래에 잠깐 뜨는 안내 (글, 보일 시간 ms)
        copy: copyText,
        onShare: null,
        getTheme,
        applyTheme,
        setTheme,
        cycleTheme,
        // 페이지를 다시 읽지 않고 지금 위치만 바꿈 (게시판 ↔ 인기글)
        setCurrent(key) {
            document.querySelectorAll('.site-nav[data-current]').forEach(nav => {
                if (nav.dataset.current === key) return;
                nav.dataset.current = key;
                render(nav);
            });
        },
        saveFeatures(list) {
            try {
                if (Array.isArray(list)) localStorage.setItem(FEATURES_KEY, JSON.stringify(list));
                else localStorage.removeItem(FEATURES_KEY);
            } catch (e) { /* 저장 불가 */ }
            document.querySelectorAll('.site-nav[data-current]').forEach(render);
        },
        features,
        // 로그인하면서 손님의 게임 기록이 계정으로 옮겨졌으면(guests.py move), 이 기기에 남은 사본(하던 판, 아직 못 보낸 결과)의 주인도 그 계정으로
        takeGuest({ moved, user_id }) {
            for (const [game, guest] of Object.entries(moved || {})) for (const name of ['who', 'me', 'run', 'unsent', 'v1']) {
                const key = `${game}-${name}`, own = x => { for (const k of ['who', 'me']) if (x && x[k] === guest) x[k] = user_id; };
                try {
                    let kept = JSON.parse(localStorage.getItem(key));
                    if (kept === null) continue;
                    if (kept === guest) kept = user_id; else [].concat(kept).forEach(own);
                    localStorage.setItem(key, JSON.stringify(kept));
                } catch (e) { /* 저장이 막혔거나 망가진 사본 */ }
            }
        },
        stale,
        face,
        sawAccount,
        openAccounts,
        accountKit,
        // 아이디를 바꾼 뒤에 갈 곳: 새 아이디로도 볼 수 있으면 이 화면, 아니면 대시보드(앱은 홈)
        afterSwitch({ role, features: got }) {
            const nav = document.querySelector('.site-nav[data-current]'), key = nav && nav.dataset.current;
            const item = ITEMS.find(i => i.key === key);
            if (role === 'admin' || key === 'home' || (item && item.feature && (got || []).includes(item.feature))) return location.pathname;
            return window.LedgerApp ? '/yeye/' : '/';
        },
        denied() {
            if (document.querySelector('.feature-denied')) return;
            const box = document.createElement('div');
            box.className = 'feature-denied';
            box.setAttribute('role', 'alert');
            box.innerHTML = '<div class="feature-denied-card"><b>관리자가 이 기능을 허락하지 않았어요</b>'
                + '<span>관리자가 허락하면 보여요.</span><a href="/">대시보드로</a><button type="button">아이디 바꾸기</button></div>';
            box.querySelector('button').addEventListener('click', () => openAccounts());
            document.body.appendChild(box);
        },
        setBadge(key, count) {
            badges[key] = count;
            paintBadges();
        }
    };

    document.querySelectorAll('.site-nav[data-current]').forEach(render);
    // 뒤로 가기로 되살아난 화면: 떠날 때 펼쳐 둔 목록은 닫음
    window.addEventListener('pageshow', e => { if (e.persisted) closeMenu(); });

    if (document.querySelector('.site-nav[data-current]')) {
        let token = '';
        try { token = localStorage.getItem('admin_token') || ''; } catch (e) { /* 읽을 수 없음 */ }
        fetch('/api/board/session', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
                                       body: JSON.stringify(token ? { action: 'me', token } : { action: 'me' }) })
            .then(res => res.ok ? res.json() : null)
            .then(data => {
                if (!data) return;
                sawAccount(data);
                let dropped = false;
                if (!token && data.token) {
                    try { localStorage.setItem('admin_token', data.token); } catch (e) { /* 저장 불가 */ }
                    window.siteNav.saveFeatures(['*']);
                    return;
                }
                if (token) {
                    if (data.token_ok !== false) return;
                    try { localStorage.removeItem('admin_token'); } catch (e) { /* 지우지 못함 */ }
                    dropped = true;
                }
                const list = data.role ? (data.role === 'admin' ? ['*'] : data.features || []) : null;
                const before = JSON.stringify(features());
                if (dropped || JSON.stringify(list) !== before) window.siteNav.saveFeatures(list);
            })
            .catch(() => { /* 오프라인 */ });
    }

    document.addEventListener('click', e => {
        const link = e.target.closest('a[data-relogin]');
        if (!link) return;
        e.preventDefault();
        try { localStorage.removeItem('admin_token'); } catch (err) { /* 지우지 못함 */ }
        window.siteNav.saveFeatures(null);
        fetch('/api/board/session', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
                                       body: JSON.stringify({ action: 'logout' }) })
            .catch(() => { /* 오프라인 */ })
            .then(() => { location.href = link.getAttribute('href'); });
    });

    function setRevealed(on) {
        if (revealed === on) return;
        revealed = on;
        document.querySelectorAll('.site-nav[data-current]').forEach(render);
    }

    const homeBrand = document.querySelector('.site-nav[data-current="home"]') && document.querySelector('.site-top-brand');
    if (homeBrand) {
        homeBrand.classList.add('site-top-secret');
        let taps = [];
        homeBrand.addEventListener('click', () => {
            const now = Date.now();
            taps = taps.filter(t => now - t < REVEAL_WINDOW_MS).concat(now);
            if (taps.length < REVEAL_TAPS || revealed || !(isAdmin() || (features() || []).some(f => f === 'videos' || f === '*'))) return;
            taps = [];
            setRevealed(true);
            document.querySelectorAll('.site-nav [data-nav]').forEach(a => {
                if (ITEMS.some(item => item.secret && item.key === a.dataset.nav)) a.classList.add('is-revealed');
            });
        });
        window.addEventListener('pageshow', e => { if (e.persisted) setRevealed(false); });
    }

    const SHARE_ICON = svg('<circle cx="18" cy="5" r="2.5"></circle><circle cx="6" cy="12" r="2.5"></circle><circle cx="18" cy="19" r="2.5"></circle>'
        + '<path d="M8.2 10.8l7.6-4.4M8.2 13.2l7.6 4.4"></path>');
    function navToast(message, ms = 1800) {
        let toast = document.querySelector('.nav-toast');
        if (!toast) {
            toast = document.createElement('div');
            toast.className = 'nav-toast';
            toast.setAttribute('role', 'status');
            document.body.appendChild(toast);
        }
        toast.textContent = message;
        toast.classList.add('is-shown');
        clearTimeout(toast.hideTimer);
        toast.hideTimer = setTimeout(() => toast.classList.remove('is-shown'), ms);
    }
    // host: 창(dialog)이 떠 있으면 그 안에 숨긴 입력칸을 두어야 골라짐
    async function copyText(text, host = document.body) {
        try {
            await navigator.clipboard.writeText(text);
            return true;
        } catch (e) {
            const area = document.createElement('textarea');
            area.value = text;
            area.setAttribute('readonly', '');
            area.style.cssText = 'position:fixed;top:0;left:0;opacity:0;';
            host.appendChild(area);
            area.select();
            let ok = false;
            try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
            area.remove();
            return ok;
        }
    }
    async function sharePage() {
        if (window.siteNav.onShare) { window.siteNav.onShare(); return; }     // 화면이 따로 보내는 것이 있음 (게임: game-share.js)
        const heading = document.querySelector('.site-top h1');
        const title = `${heading ? heading.textContent.trim() : document.title} · 키워드 모니터`;
        const url = window.location.href;
        if (navigator.share) {
            try { await navigator.share({ title, url }); } catch (e) { /* 공유 창을 닫음 */ }
            return;
        }
        navToast(await copyText(url) ? '주소를 복사했습니다' : '복사하지 못했습니다');
    }

    function createThemeButton() {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'site-theme-btn';
        btn.addEventListener('click', cycleTheme);
        return btn;
    }

    // 공통 상단 바(.site-top): 테마 전환 버튼 삽입
    document.querySelectorAll('.site-top .site-top-row').forEach(row => {
        let tools = row.querySelector('.site-top-tools');
        if (!tools) {
            tools = document.createElement('div');
            tools.className = 'site-top-tools';
            row.appendChild(tools);
        }
        if (!tools.querySelector('.site-theme-btn')) {
            tools.appendChild(createThemeButton());
        }
    });
    // 키워드 게시판(.topbar): 테마 전환 버튼 삽입
    document.querySelectorAll('.topbar .topbar-actions').forEach(actions => {
        if (!actions.querySelector('.site-theme-btn')) {
            actions.prepend(createThemeButton());
        }
    });
    // 공유 버튼 (data-no-share 제외)
    document.querySelectorAll('.site-top:not([data-no-share]) .site-top-row').forEach(row => {
        const tools = row.querySelector('.site-top-tools');
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'site-share-btn';
        button.title = '이 페이지 주소 공유';
        button.setAttribute('aria-label', '이 페이지 주소 공유');
        button.innerHTML = SHARE_ICON + '<span>공유</span>';
        button.addEventListener('click', sharePage);
        tools.appendChild(button);
    });
    // 지금 쓰는 아이디: 누르면 아이디 바꾸기. 손님 화면과 게임을 하는 화면에는 없음 (게임은 목록에서 바꿈)
    if (document.querySelector('.site-nav[data-current]') && !/^\/games\/[a-z]/.test(location.pathname)) {
        document.querySelectorAll('.site-top .site-top-tools, .topbar .topbar-actions').forEach(tools => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'site-who';
            button.addEventListener('click', () => openAccounts(button));
            tools.appendChild(button);
        });
        paintWho();
    }
    applyTheme();

    const top = document.querySelector('.site-top');
    if (top) {
        const mobile = window.matchMedia('(max-width: 820px)');
        let lastY = window.scrollY;
        const update = () => {
            const y = window.scrollY;
            const hide = mobile.matches && y > top.offsetHeight && y > lastY;
            const show = !mobile.matches || y <= top.offsetHeight || y < lastY - 4;
            if (hide) top.classList.add('is-hidden');
            else if (show) top.classList.remove('is-hidden');
            if (Math.abs(y - lastY) > 4 || hide || show) lastY = y;
            document.documentElement.style.setProperty('--site-top-offset', (top.classList.contains('is-hidden') ? 0 : top.offsetHeight) + 'px');
        };
        window.addEventListener('scroll', update, { passive: true });
        mobile.addEventListener('change', update);
        new ResizeObserver(update).observe(top);
        update();
    }

    const EXIT_WINDOW_MS = 2000;
    const EXIT_KEY = 'nav_exiting';
    const appLike = window.matchMedia('(max-width: 820px)').matches || window.matchMedia('(display-mode: standalone)').matches;
    if (!appLike) return;
    const EXIT_VALID_MS = 5000;
    const session = {
        get: () => { try { return Date.now() - Number(sessionStorage.getItem(EXIT_KEY) || 0) < EXIT_VALID_MS; } catch (e) { return false; } },
        set: on => { try { if (on) sessionStorage.setItem(EXIT_KEY, String(Date.now())); else sessionStorage.removeItem(EXIT_KEY); } catch (e) { /* 저장 불가 */ } },
    };
    const navType = (performance.getEntriesByType('navigation')[0] || {}).type;
    if (navType === 'navigate') session.set(false);
    const state = () => history.state || {};
    if (state().navDepth == null) history.replaceState({ ...state(), navDepth: history.length - 1 }, '', window.location.href);

    const continueExit = depth => {
        if (!session.get()) return false;
        if (depth > 0) { history.go(-depth); return true; }
        session.set(false);
        history.back();
        return true;
    };
    if (continueExit(state().navDepth)) return;

    const isHome = !!document.querySelector('.site-nav[data-current="home"]');
    let toast = null, toastTimer = 0;
    function showExitHint() {
        if (!toast) {
            toast = document.createElement('div');
            toast.className = 'nav-toast';
            toast.setAttribute('role', 'status');
            toast.textContent = '뒤로 버튼을 한 번 더 누르면 종료됩니다';
            document.body.appendChild(toast);
        }
        toast.classList.add('is-shown');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.classList.remove('is-shown'), EXIT_WINDOW_MS);
    }
    const HOME_BACK_KEY = 'nav_home_back_at';
    const homeBack = {
        fresh: () => { try { return Date.now() - Number(sessionStorage.getItem(HOME_BACK_KEY) || 0) < EXIT_WINDOW_MS; } catch (e) { return false; } },
        set: on => { try { if (on) sessionStorage.setItem(HOME_BACK_KEY, String(Date.now())); else sessionStorage.removeItem(HOME_BACK_KEY); } catch (e) { /* 저장 불가 */ } },
    };
    const exitAfterHomeBack = depth => {
        if (!homeBack.fresh()) return false;
        homeBack.set(false);
        session.set(true);
        continueExit(depth);
        return true;
    };
    if (!isHome && navType === 'back_forward' && exitAfterHomeBack(state().navDepth)) return;
    window.addEventListener('pageshow', e => {
        if (!e.persisted) return;
        if (session.get()) { continueExit(state().navDepth || 0); return; }
        if (!isHome) exitAfterHomeBack(state().navDepth || 0);
    });

    let armed = !!state().navGuard;
    const arm = () => {
        if (armed || !state().navHome) return;
        armed = true;
        homeBack.set(false);
        history.pushState({ navGuard: 1, navDepth: state().navDepth + 1 }, '', window.location.href);
    };
    if (isHome) {
        if (!state().navGuard) history.replaceState({ ...state(), navHome: 1 }, '', window.location.href);
        ['pointerup', 'touchend', 'click', 'keydown'].forEach(type => document.addEventListener(type, arm, { capture: true, passive: true }));
    }
    window.addEventListener('popstate', e => {
        const s = e.state || {};
        if (session.get()) { continueExit(s.navDepth || 0); return; }
        if (!isHome) { exitAfterHomeBack(s.navDepth || 0); return; }
        if (!s.navHome) return;
        armed = false;
        homeBack.set(true);
        showExitHint();
    });
})();

// YeYe홈 앱(1.30부터)이 손가락을 댈 때 물음: 아래로 끌면 새로고침해도 되는지('v').
window.appGesture = (x, y) => {
    try { if (window.appBusy && window.appBusy()) return ''; } catch (e) { return ''; }
    if ((window.scrollY || document.documentElement.scrollTop || 0) > 0) return '';
    for (let el = document.elementFromPoint(x, y); el && el !== document.body && el !== document.documentElement; el = el.parentElement) {
        const cs = getComputedStyle(el);
        if (/(auto|scroll)/.test(cs.overflowY) && el.scrollTop > 0) return '';
    }
    return 'v';
};
