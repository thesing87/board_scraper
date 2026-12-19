// 모든 페이지 공통 바로가기 메뉴 + 통합 다크 모드(auto/light/dark) + 공유 버튼 (C안).
//  - 넓은 화면: 조용한 고스트 탭 + 현재 페이지 강조 알약 + YeYe홈 ▾ 3x3 드롭다운 팝오버
//  - 휴대폰(<=820px): 슬림 1줄 가로 스크롤 칩 + YeYe홈 ▾ 바텀 시트
'use strict';

(function () {
    const svg = body => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
    const GRID = '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"></rect><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"></rect>'
        + '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"></rect><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"></rect>';
    const CHEV_DOWN = '<svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"></path></svg>';
    const THEME_ICONS = {
        auto: svg('<rect x="3" y="4" width="18" height="12" rx="2"></rect><path d="M8 20h8M12 16v4"></path>'),
        light: svg('<circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"></path>'),
        dark: svg('<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>'),
    };
    const THEME_LABELS = { auto: '자동', light: '밝게', dark: '어둡게' };
    const THEME_ORDER = ['auto', 'light', 'dark'];
    const THEME_KEY = 'theme';
    const DARK_MQ = window.matchMedia('(prefers-color-scheme: dark)');

    function getTheme() {
        try {
            const v = localStorage.getItem(THEME_KEY);
            return THEME_ORDER.includes(v) ? v : 'auto';
        } catch (e) { return 'auto'; }
    }
    function applyTheme() {
        const pref = getTheme();
        const dark = pref === 'dark' || (pref === 'auto' && DARK_MQ.matches);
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
        try { localStorage.setItem(THEME_KEY, pref); } catch (e) { /* 저장 불가 */ }
        applyTheme();
        window.dispatchEvent(new CustomEvent('site-theme-change', { detail: { theme: pref } }));
    }
    function cycleTheme() {
        const cur = getTheme();
        const next = THEME_ORDER[(THEME_ORDER.indexOf(cur) + 1) % THEME_ORDER.length];
        setTheme(next);
        navToast(`화면 테마: ${THEME_LABELS[next]}`);
    }
    applyTheme();
    DARK_MQ.addEventListener('change', applyTheme);
    window.addEventListener('storage', e => { if (e.key === THEME_KEY) applyTheme(); });

    const ITEMS = [
        { key: 'home', href: '/', label: '대시보드', short: '홈', color: '#2563EB', icon: GRID },
        { key: 'board', feature: 'board', href: '/board/#home', label: '게시판', short: '게시판', color: '#185FA5', icon: '<circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path>' },
        { key: 'popular', feature: 'board', href: '/board/#popular', label: '인기글', short: '인기글', color: '#C2410C', icon: '<path d="M12 3c.5 3 4 5.2 4 9.5a4 4 0 0 1-8 0c0-1.8.8-3 2-4 .2 1.7 1 2.6 2 2.8-.3-3 .2-5.6 0-8.3z"></path>' },
        { key: 'memes', feature: 'memes', href: '/memes/', label: '밈', short: '밈', color: '#E11D48', icon: '<circle cx="12" cy="12" r="8.5"></circle><path d="M8.5 14c.9 1.4 2.1 2 3.5 2s2.6-.6 3.5-2M9 9.5h.01M15 9.5h.01"></path>' },
        { key: 'apt', feature: 'apt', href: '/apt/', label: '실거래가', short: '실거래', color: '#993556', icon: '<rect x="5" y="3" width="14" height="18" rx="1.5"></rect><path d="M9 7h1.5M13.5 7H15M9 11h1.5M13.5 11H15M9 15h1.5M13.5 15H15"></path>' },
        { key: 'ev', feature: 'ev', href: '/ev/', label: '유지비', short: '유지비', color: '#0B7A5E', icon: '<path d="M13 3L5 14h6l-1 7 8-11h-6l1-7z"></path>' },
        { key: 'charger', feature: 'charger', href: '/charger/', label: '충전기', short: '충전기', color: '#0E9F6E', icon: '<path d="M7 3v5M13 3v5M5 8h10v4a5 5 0 0 1-10 0z"></path><path d="M10 17v2a2 2 0 0 0 2 2h3a3 3 0 0 0 3-3v-6"></path>' },
        { key: 'comics', feature: 'comics', href: '/comics/', label: '만화', short: '만화', color: '#BE185D', icon: '<path d="M3 5.5C5.5 4.5 8.5 4.5 12 6c3.5-1.5 6.5-1.5 9-.5v13c-2.5-1-5.5-1-9 .5-3.5-1.5-6.5-1.5-9-.5z"></path><path d="M12 6v13.5"></path>' },
        { key: 'videos', feature: 'videos', secret: true, href: '/videos/', label: '동영상', short: '동영상', color: '#7C3AED', icon: '<rect x="3" y="5" width="18" height="14" rx="2.5"></rect><path d="M10 9.5v5l4.5-2.5z"></path>' },
        { key: 'stats', feature: 'stats', href: '/stats/', label: '통계', short: '통계', color: '#475569', icon: '<path d="M5 20v-8M12 20V5M19 20v-5"></path>' },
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

    function itemHtml(item, current) {
        const on = item.key === current;
        return `<a class="site-nav-item${on ? ' is-current' : ''}" href="${item.href}" data-nav="${item.key}"${on ? ' aria-current="page"' : ''}`
            + `${item.title ? ` title="${item.title}" aria-label="${item.title}"` : ''} style="--nav-color:${item.color}">`
            + svg(item.icon)
            + `<span class="site-nav-long">${item.label}</span><span class="site-nav-short">${item.short}</span>`
            + `<span class="site-nav-badge" data-badge="${item.key}" hidden></span></a>`;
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

    let backdropEl = null;
    function getBackdrop() {
        if (!backdropEl) {
            backdropEl = document.createElement('div');
            backdropEl.className = 'site-nav-backdrop';
            backdropEl.hidden = true;
            backdropEl.addEventListener('click', () => closeAllGroups());
            document.body.appendChild(backdropEl);
        }
        return backdropEl;
    }
    function closeAllGroups() {
        document.querySelectorAll('.site-nav-group.is-open').forEach(g => {
            g.classList.remove('is-open');
            const btn = g.querySelector('.site-nav-group-toggle');
            const pop = g.querySelector('.site-nav-popover');
            if (btn) btn.setAttribute('aria-expanded', 'false');
            if (pop) pop.hidden = true;
        });
        if (backdropEl) {
            backdropEl.classList.remove('is-shown');
            backdropEl.hidden = true;
        }
    }
    function openGroup(group) {
        closeAllGroups();
        const btn = group.querySelector('.site-nav-group-toggle');
        const pop = group.querySelector('.site-nav-popover');
        if (!btn || !pop) return;
        group.classList.add('is-open');
        btn.setAttribute('aria-expanded', 'true');
        pop.hidden = false;
        if (narrow.matches) {
            const bd = getBackdrop();
            bd.hidden = false;
            requestAnimationFrame(() => bd.classList.add('is-shown'));
        }
    }

    let popSeq = 0;
    function render(nav) {
        const current = nav.dataset.current || '';
        const got = features();
        const admin = isAdmin() || !!(got && got.includes('*'));
        const allowed = item => admin || (got ? got.includes(item.feature) : false);
        const shown = ITEMS.filter(item => item.key === current
            || (item.adminOnly ? admin : (!item.feature || allowed(item)) && (!item.secret || revealed)));
        const app = shown.filter(item => item.app);
        const grouped = app.length >= 2;
        const plain = grouped ? shown.filter(item => !item.app) : shown;
        const activeApp = app.find(item => item.key === current);
        const popId = nav.dataset.popId || (nav.dataset.popId = `site-nav-pop-${++popSeq}`);

        const groupHtml = grouped
            ? `<span class="site-nav-group" role="group" aria-label="YeYe홈 앱">`
            + `<button type="button" class="site-nav-group-toggle${activeApp ? ' is-current-group' : ''}" aria-expanded="false" aria-controls="${popId}" aria-haspopup="menu">`
            + `<span class="site-nav-group-text">${activeApp ? `YeYe홈 · ${activeApp.short}` : 'YeYe홈'}</span>${CHEV_DOWN}</button>`
            + `<div class="site-nav-popover" id="${popId}" role="menu" hidden>`
            + `<div class="site-nav-pop-handle" aria-hidden="true"></div>`
            + `<div class="site-nav-pop-head"><span>YeYe홈 앱</span><button type="button" class="site-nav-pop-close" aria-label="닫기">×</button></div>`
            + `<div class="site-nav-group-items">${app.map(item => itemHtml(item, current)).join('')}</div>`
            + `</div></span>`
            : '';

        nav.setAttribute('aria-label', '바로가기');
        nav.innerHTML = plain.map(item => itemHtml(item, current)).join('') + groupHtml;
        const compact = () => {
            nav.classList.toggle('is-compact', narrow.matches);
            closeAllGroups();
        };
        compact();
        if (nav.dataset.rendered) return;
        nav.dataset.rendered = '1';
        narrow.addEventListener('change', compact);
        nav.addEventListener('click', e => {
            const toggle = e.target.closest('.site-nav-group-toggle');
            if (toggle) {
                e.stopPropagation();
                const group = toggle.closest('.site-nav-group');
                if (group.classList.contains('is-open')) closeAllGroups();
                else openGroup(group);
                return;
            }
            if (e.target.closest('.site-nav-pop-close')) {
                closeAllGroups();
                return;
            }
            const link = e.target.closest('a[data-nav]');
            if (!link) return;
            closeAllGroups();
            const url = new URL(link.href);
            if (url.pathname !== window.location.pathname) return;
            if (typeof window.siteNav.onSamePage === 'function') {
                e.preventDefault();
                window.siteNav.onSamePage(link.dataset.nav);
            } else if (url.hash) {
                e.preventDefault();
                window.location.hash = url.hash;
                window.location.reload();
            }
        });
    }

    document.addEventListener('click', e => {
        if (!e.target.closest('.site-nav-group')) closeAllGroups();
    });
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape') closeAllGroups();
    });

    window.siteNav = {
        onSamePage: null,
        getTheme,
        applyTheme,
        setTheme,
        cycleTheme,
        setCurrent(key) {
            document.querySelectorAll('.site-nav [data-nav]').forEach(a => {
                const on = a.dataset.nav === key;
                a.classList.toggle('is-current', on);
                if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
            });
            const activeApp = ITEMS.find(i => i.app && i.key === key);
            document.querySelectorAll('.site-nav-group-toggle').forEach(btn => {
                btn.classList.toggle('is-current-group', !!activeApp);
                const t = btn.querySelector('.site-nav-group-text');
                if (t) t.textContent = activeApp ? `YeYe홈 · ${activeApp.short}` : 'YeYe홈';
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
        denied() {
            if (document.querySelector('.feature-denied')) return;
            const box = document.createElement('div');
            box.className = 'feature-denied';
            box.setAttribute('role', 'alert');
            box.innerHTML = '<div class="feature-denied-card"><b>관리자가 이 기능을 허락하지 않았어요</b>'
                + '<span>관리자가 허락하면 보여요.</span><a href="/">대시보드로</a></div>';
            document.body.appendChild(box);
        },
        setBadge(key, count) {
            document.querySelectorAll(`.site-nav [data-badge="${key}"]`).forEach(el => {
                el.hidden = !count;
                el.textContent = count > 99 ? '99+' : String(count || '');
            });
        }
    };

    document.querySelectorAll('.site-nav[data-current]').forEach(render);

    if (document.querySelector('.site-nav[data-current]')) {
        let token = '';
        try { token = localStorage.getItem('admin_token') || ''; } catch (e) { /* 읽을 수 없음 */ }
        fetch('/api/board/session', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
                                       body: JSON.stringify(token ? { action: 'me', token } : { action: 'me' }) })
            .then(res => res.ok ? res.json() : null)
            .then(data => {
                if (!data) return;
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
    function navToast(message) {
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
        toast.hideTimer = setTimeout(() => toast.classList.remove('is-shown'), 1800);
    }
    async function copyText(text) {
        try {
            await navigator.clipboard.writeText(text);
            return true;
        } catch (e) {
            const area = document.createElement('textarea');
            area.value = text;
            area.setAttribute('readonly', '');
            area.style.cssText = 'position:fixed;top:0;left:0;opacity:0;';
            document.body.appendChild(area);
            area.select();
            let ok = false;
            try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
            area.remove();
            return ok;
        }
    }
    async function sharePage() {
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
    applyTheme();

    const top = document.querySelector('.site-top');
    if (top) {
        const mobile = window.matchMedia('(max-width: 820px)');
        let lastY = window.scrollY;
        const update = () => {
            const y = window.scrollY;
            const hide = mobile.matches && y > top.offsetHeight && y > lastY;
            const show = !mobile.matches || y <= top.offsetHeight || y < lastY - 4;
            if (hide) { top.classList.add('is-hidden'); closeAllGroups(); }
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
