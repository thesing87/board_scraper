// 모든 페이지 공통 바로가기 메뉴. 페이지의 <nav class="site-nav" data-current="키"> 자리(제목 줄 바로 아래)에 그림.
// 페이지마다 모양이 다르지 않도록 화면 폭으로만 정함
//  - 넓은 화면: 작은 버튼 한 줄 (지금 페이지는 파랑)
//  - 휴대폰: 아이콘 + 짧은 이름 아홉 칸 한 줄
//  - YeYe홈 앱 탭과 같은 화면(홈·주식·가계부·카드·근무표·메모·노래·게임)은 맨 뒤 'YeYe홈' 묶음으로 따로
'use strict';

(function () {
    const svg = body => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
    const GRID = '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"></rect><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"></rect>'
        + '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"></rect><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"></rect>';
    const ITEMS = [
        { key: 'home', href: '/', label: '대시보드', short: '홈', color: '#374151', icon: GRID },
        { key: 'board', feature: 'board', href: '/board/#home', label: '게시판', short: '게시판', color: '#185FA5', icon: '<circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path>' },
        { key: 'popular', feature: 'board', href: '/board/#popular', label: '인기글', short: '인기글', color: '#C2410C', icon: '<path d="M12 3c.5 3 4 5.2 4 9.5a4 4 0 0 1-8 0c0-1.8.8-3 2-4 .2 1.7 1 2.6 2 2.8-.3-3 .2-5.6 0-8.3z"></path>' },
        { key: 'memes', feature: 'memes', href: '/memes/', label: '밈', short: '밈', color: '#E11D48', icon: '<circle cx="12" cy="12" r="8.5"></circle><path d="M8.5 14c.9 1.4 2.1 2 3.5 2s2.6-.6 3.5-2M9 9.5h.01M15 9.5h.01"></path>' },
        { key: 'apt', feature: 'apt', href: '/apt/', label: '실거래가', short: '실거래', color: '#993556', icon: '<rect x="5" y="3" width="14" height="18" rx="1.5"></rect><path d="M9 7h1.5M13.5 7H15M9 11h1.5M13.5 11H15M9 15h1.5M13.5 15H15"></path>' },
        { key: 'ev', feature: 'ev', href: '/ev/', label: '유지비', short: '유지비', color: '#0F6E56', icon: '<path d="M13 3L5 14h6l-1 7 8-11h-6l1-7z"></path>' },
        // 충전기 빈자리 알림: 관리자 기기에서만 (서버도 관리자 로그인 키만 허락, ev_charger.py). 아이콘은 대시보드 카드와 같은 플러그
        { key: 'charger', adminOnly: true, href: '/charger/', label: '충전기', short: '충전기', color: '#0E9F6E', icon: '<path d="M7 3v5M13 3v5M5 8h10v4a5 5 0 0 1-10 0z"></path><path d="M10 17v2a2 2 0 0 0 2 2h3a3 3 0 0 0 3-3v-6"></path>' },
        { key: 'comics', feature: 'comics', href: '/comics/', label: '만화', short: '만화', color: '#BE185D', icon: '<path d="M3 5.5C5.5 4.5 8.5 4.5 12 6c3.5-1.5 6.5-1.5 9-.5v13c-2.5-1-5.5-1-9 .5-3.5-1.5-6.5-1.5-9-.5z"></path><path d="M12 6v13.5"></path>' },
        { key: 'videos', feature: 'videos', secret: true, href: '/videos/', label: '동영상', short: '동영상', color: '#7C3AED', icon: '<rect x="3" y="5" width="18" height="14" rx="2.5"></rect><path d="M10 9.5v5l4.5-2.5z"></path>' },
        { key: 'stats', feature: 'stats', href: '/stats/', label: '통계', short: '통계', color: '#5F5E5A', icon: '<path d="M5 20v-8M12 20V5M19 20v-5"></path>' },
        // ---- 여기부터 YeYe홈 앱(안드로이드)의 탭과 같은 화면 (app: true). 앱 탭 순서대로 두고, 바로가기 줄에서는 'YeYe홈' 묶음으로 맨 뒤에 모음
        // YeYe홈(근무표·가계부 요약, 아래 메뉴 '설정' = 앱 파일·로그아웃): 가계부와 같은 기기에서만
        { key: 'yeye', app: true, feature: 'yeye', href: '/yeye/', label: '홈', short: '홈', title: 'YeYe홈', color: '#0F6E56', icon: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"></path>' },
        // 주식: 관리자 기기에서만 (서버도 가계부 관리자 계정만 허락)
        { key: 'stocks', app: true, adminOnly: true, href: '/stocks/', label: '주식', short: '주식', color: '#C8463D', icon: '<path d="M3 17l6-6 4 4 8-8"></path><path d="M15 7h6v6"></path>' },
        // 가계부: 관리자 기기와 가계부에 로그인한 기기(ledger.js가 localStorage ledger_user를 남김)에서만
        { key: 'ledger', app: true, feature: 'ledger', href: '/ledger/', label: '가계부', short: '가계부', color: '#1D9E75', icon: '<rect x="3" y="6" width="18" height="13" rx="3"></rect><path d="M3 10h13a2 2 0 0 1 0 4h-1"></path>' },
        // 카드 실적: 가계부 계정마다 내 카드만 (예전 '카드 혜택 한도' /card/는 여기로)
        { key: 'card', app: true, feature: 'card', href: '/cards/', label: '카드', short: '카드', color: '#534AB7', icon: '<rect x="3" y="5" width="18" height="14" rx="2"></rect><path d="M3 10h18"></path>' },
        // 근무표: 가계부와 같은 계정이라 가계부와 같은 기기에서만
        { key: 'duty', app: true, feature: 'duty', href: '/duty/', label: '근무표', short: '근무표', color: '#D4537E', icon: '<rect x="3.5" y="5" width="17" height="15" rx="2"></rect><path d="M3.5 10h17M8 3v4M16 3v4"></path>' },
        // 메모: 가계부와 같은 계정이라 가계부와 같은 기기에서만
        { key: 'memo', app: true, feature: 'memo', href: '/memo/', label: '메모', short: '메모', color: '#B48A00', icon: '<path d="M5 3h10l4 4v14H5z"></path><path d="M15 3v4h4M8.5 12h7M8.5 16h5"></path>' },
        // 3D 인테리어 (앱 1.55부터 탭): 가계부 계정으로 함께 쓰는 도면이라 가계부와 같은 기기에서만
        { key: 'interior', app: true, feature: 'interior', href: '/interior/', label: '인테리어', short: '인테리어', color: '#0E7490', icon: '<path d="M3 11 12 4l9 7v9H3z"></path><path d="M9 20v-5h6v5"></path>' },
        // 노래 녹음: 관리자 기기에서만 (서버도 가계부 관리자 계정만 허락, 녹음은 앱에서)
        { key: 'karaoke', app: true, adminOnly: true, href: '/karaoke/', label: '노래', short: '노래', color: '#DC2626', icon: '<rect x="9" y="3" width="6" height="11" rx="3"></rect><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"></path>' },
        // 게임 (기록은 그 기기에만)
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

    // 숨은 메뉴(동영상): 관리자 기기여도 평소에는 안 보이고, 대시보드 제목을 3초 안에 5번 누르면 그 화면에서만 보임.
    // 어디에도 저장하지 않으므로 새로고침·다른 페이지·창을 닫았다 열면 다시 숨겨짐
    const REVEAL_TAPS = 5, REVEAL_WINDOW_MS = 3000;
    let revealed = false;

    function isAdmin() {
        try { return !!localStorage.getItem('admin_token'); } catch (e) { return false; }
    }

    // 관리자가 이 계정에 켜 준 기능 (accounts.py). 로그인 답·me 답을 localStorage site_features에 둠 (siteNav.saveFeatures).
    // 아직 모르면 null (서버에 물어본 뒤 다시 그림). 관리자 기기는 모두, 관리자로 로그인한 계정은 ['*']
    const FEATURES_KEY = 'site_features';
    function features() {
        if (isAdmin()) return null;
        try {
            const saved = JSON.parse(localStorage.getItem(FEATURES_KEY) || 'null');
            return Array.isArray(saved) ? saved : null;
        } catch (e) { return null; }
    }

    const NAV_MAX_COLS = 8;
    function render(nav) {
        const current = nav.dataset.current || '';
        // 관리자 전용 메뉴(주식·노래)는 관리자로 로그인한 기기(로그인 키가 있는 기기)에서만, 나머지는 관리자가 켜 준 기능만.
        // 그 페이지에 있을 때는 보임
        const got = features();
        const admin = isAdmin() || !!(got && got.includes('*'));
        const allowed = item => admin || (got ? got.includes(item.feature) : false);
        const shown = ITEMS.filter(item => item.key === current
            || (item.adminOnly ? admin : (!item.feature || allowed(item)) && (!item.secret || revealed)));
        // YeYe홈 앱 탭과 같은 화면은 맨 뒤에 'YeYe홈' 묶음으로 (넓은 화면: 초록 띠, 휴대폰: 아랫줄 초록 줄).
        // 이 기기에서 보이는 게 하나뿐이면(게임만) 묶지 않고 다른 항목과 같이 둠
        const app = shown.filter(item => item.app);
        const grouped = app.length >= 2;
        const plain = grouped ? shown.filter(item => !item.app) : shown;
        // 휴대폰: 한 줄에 최대 8칸 (칸이 너무 좁아지지 않게), 넘으면 아랫줄 왼쪽부터. 묶음은 그 아래 따로 한 줄
        nav.style.setProperty('--nav-cols', Math.min(plain.length, NAV_MAX_COLS));
        nav.style.setProperty('--nav-app-cols', app.length);
        const items = plain.map(item => itemHtml(item, current)).join('')
            + (grouped ? `<span class="site-nav-group" role="group" aria-label="YeYe홈 앱"><span class="site-nav-group-label" aria-hidden="true">YeYe홈</span>`
                + `<span class="site-nav-group-items">${app.map(item => itemHtml(item, current)).join('')}</span></span>` : '');
        nav.setAttribute('aria-label', '바로가기');
        nav.innerHTML = items;
        const compact = () => nav.classList.toggle('is-compact', narrow.matches);
        compact();
        if (nav.dataset.rendered) return;
        nav.dataset.rendered = '1';
        narrow.addEventListener('change', compact);
        // 같은 페이지 안의 다른 보기(게시판 ↔ 인기글): 페이지가 정한 처리(onSamePage)가 있으면 그것으로 보기만 바꾸고,
        // 없으면 # 부분만 바뀌어서는 페이지가 다시 읽히지 않으므로 새로 엶
        nav.addEventListener('click', e => {
            const link = e.target.closest('a[data-nav]');
            if (!link) return;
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

    window.siteNav = {
        // 같은 페이지 안의 메뉴를 눌렀을 때 페이지가 직접 처리 (키워드 게시판: 게시판·인기글 보기 바꾸기)
        onSamePage: null,
        // 지금 위치 표시 바꾸기 (키워드 게시판에서 인기글 보기면 '인기글')
        setCurrent(key) {
            document.querySelectorAll('.site-nav [data-nav]').forEach(a => {
                const on = a.dataset.nav === key;
                a.classList.toggle('is-current', on);
                if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
            });
        },
        // 서버가 알려 준 기능(로그인 답·me 답의 features)을 기억하고 메뉴를 다시 그림. 로그아웃이면 null
        saveFeatures(list) {
            try {
                if (Array.isArray(list)) localStorage.setItem(FEATURES_KEY, JSON.stringify(list));
                else localStorage.removeItem(FEATURES_KEY);
            } catch (e) { /* 저장 불가 */ }
            document.querySelectorAll('.site-nav[data-current]').forEach(render);
        },
        features,
        // 관리자가 켜 주지 않은 기능의 화면(서버가 403): 화면을 가리는 안내 (대시보드로·로그아웃)
        denied() {
            if (document.querySelector('.feature-denied')) return;
            const box = document.createElement('div');
            box.className = 'feature-denied';
            box.setAttribute('role', 'alert');
            box.innerHTML = '<div class="feature-denied-card"><b>관리자가 이 기능을 허락하지 않았어요</b>'
                + '<span>관리자가 허락하면 보여요.</span><a href="/">대시보드로</a></div>';
            document.body.appendChild(box);
        },
        // 메뉴 숫자 표시 (예: 대시보드가 받아 온 안 읽은 새 글 수)
        setBadge(key, count) {
            document.querySelectorAll(`.site-nav [data-badge="${key}"]`).forEach(el => {
                el.hidden = !count;
                el.textContent = count > 99 ? '99+' : String(count || '');
            });
        }
    };

    document.querySelectorAll('.site-nav[data-current]').forEach(render);

    // 관리자가 기능을 바꿨을 수 있으니 페이지를 열 때마다 한 번 물어봄.
    // 관리자 기기는 로그인 키가 아직 쓸 수 있는지도 물어봄 (관리자 권한을 받은 회원의 키는 권한을 빼거나 로그아웃하면 풀려서)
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
                    // 관리자로 로그인했는데 이 기기가 로그인 키를 몰랐으면 기억 (관리자 메뉴·관리 버튼이 보이게)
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

    // '아이디로 로그인' 링크(data-relogin): 다른 계정으로 로그인해 있으면 먼저 로그아웃하고 로그인 창으로
    // (관리자만 쓰는 곳에서 회원으로 로그인해 있을 때. 로그인 전이면 그냥 로그인 창으로)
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

    // 대시보드 제목(로고 포함)을 3초 안에 5번 누르기 → 숨은 메뉴가 보임 (관리자 기기만. 아닌 기기는 아무 일 없음)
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
        // 뒤로 가기로 돌아온 화면(브라우저가 기억해 둔 페이지)도 다시 숨김
        window.addEventListener('pageshow', e => { if (e.persisted) setRevealed(false); });
    }

    // ==========================================
    // 공유 버튼 (공통 상단 바의 오른쪽): 지금 페이지 주소를 휴대폰 공유 창으로, 공유 창이 없으면 주소 복사.
    // 페이지 안의 위치(실거래가 단지 상세 #w-… 등)도 주소에 그대로 들어감. 키워드 게시판은 제목 줄에 따로 있음
    // ==========================================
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
    // 관리자 전용 페이지(동영상)처럼 data-no-share인 상단 바에는 공유 버튼을 두지 않음
    document.querySelectorAll('.site-top:not([data-no-share]) .site-top-row').forEach(row => {
        let tools = row.querySelector('.site-top-tools');
        if (!tools) {
            tools = document.createElement('div');
            tools.className = 'site-top-tools';
            row.appendChild(tools);
        }
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'site-share-btn';
        button.title = '이 페이지 주소 공유';
        button.setAttribute('aria-label', '이 페이지 주소 공유');
        button.innerHTML = SHARE_ICON + '<span>공유</span>';
        button.addEventListener('click', sharePage);
        tools.appendChild(button);
    });

    // 공통 상단 바(.site-top): 휴대폰에서 아래로 내리면 숨기고 위로 올리면 다시 보임 (키워드 게시판 상단 바와 같은 동작).
    // 보이는 높이를 --site-top-offset으로 알려, 그 아래에 붙는 요소(유지비 요약 등)가 가려지지 않게 함
    const top = document.querySelector('.site-top');
    if (top) {
        const mobile = window.matchMedia('(max-width: 899px)');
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
    // ==========================================
    // 휴대폰·홈 화면 앱: 대시보드(홈)에서 뒤로 가기를 두 번 연달아 누르면 종료. 다른 페이지는 보통처럼 이전 화면으로.
    // ==========================================
    //  - 홈에서 화면을 누르면 [홈 → 지키는 칸] 두 칸을 둠. 뒤로 1번: 지키는 칸이 빠지면 안내 (칸은 화면을 다시 누르면 넣음)
    //  - 2초 안에 한 번 더: 이 탭의 첫 기록까지 한 번에 돌아간 뒤 한 칸 더 뒤로 → 앱의 첫 기록이므로 앱이 닫힘
    //    (홈에 오기 전에 다른 페이지를 거쳤어도 종료되게, 기록마다 몇 번째인지(navDepth)를 적어 둠)
    const EXIT_WINDOW_MS = 2000;
    const EXIT_KEY = 'nav_exiting';
    const appLike = window.matchMedia('(max-width: 899px)').matches || window.matchMedia('(display-mode: standalone)').matches;
    if (!appLike) return;
    // 종료하는 중 표시: 첫 기록이 다른 사이트면 그쪽으로 나가 버려 지울 기회가 없으므로, 몇 초 지나면 무효로 봄
    const EXIT_VALID_MS = 5000;
    const session = {
        get: () => { try { return Date.now() - Number(sessionStorage.getItem(EXIT_KEY) || 0) < EXIT_VALID_MS; } catch (e) { return false; } },
        set: on => { try { if (on) sessionStorage.setItem(EXIT_KEY, String(Date.now())); else sessionStorage.removeItem(EXIT_KEY); } catch (e) { /* 저장 불가 */ } },
    };
    // 새로 연 페이지(링크·주소 입력)면 종료 중이 아님
    const navType = (performance.getEntriesByType('navigation')[0] || {}).type;
    if (navType === 'navigate') session.set(false);
    const state = () => history.state || {};
    if (state().navDepth == null) history.replaceState({ ...state(), navDepth: history.length - 1 }, '', window.location.href);

    // 종료하려고 첫 기록까지 돌아온 경우: 한 칸 더 뒤로 (다른 페이지가 첫 기록이면 그 페이지를 열면서 여기로 옴)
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
    // 지키는 칸은 화면을 누른 뒤에만 넣음: 크롬은 화면을 누르지 않은 채 pushState로 칸을 넣으면 그 앞 칸(홈)을 뒤로 가기에서
    // 건너뛰어, 뒤로 한 번에 바로 종료됐음. 그래서 뒤로 1번(안내) 뒤에는 칸을 다시 넣지 않고, 화면을 다시 누르면 넣음
    //  - 뒤로 1번: 안내를 띄우고 그 시각을 기억 (지키는 칸은 없어짐)
    //  - 2초 안에 한 번 더: 홈 앞의 기록(다른 사이트면 그대로 종료, 이 사이트의 다른 페이지면 그 페이지가 이어서 종료 처리)
    //  - 그 사이 화면을 누르면 지키는 칸을 다시 넣어 처음부터
    // (앱을 열고 화면을 전혀 누르지 않은 채 뒤로 가면 한 번에 종료, 안내 뒤 2초가 지나 화면을 누르지 않고 뒤로 가면 이전 페이지로)
    const HOME_BACK_KEY = 'nav_home_back_at';
    const homeBack = {
        fresh: () => { try { return Date.now() - Number(sessionStorage.getItem(HOME_BACK_KEY) || 0) < EXIT_WINDOW_MS; } catch (e) { return false; } },
        set: on => { try { if (on) sessionStorage.setItem(HOME_BACK_KEY, String(Date.now())); else sessionStorage.removeItem(HOME_BACK_KEY); } catch (e) { /* 저장 불가 */ } },
    };
    // 홈에서 안내를 본 뒤 2초 안에 뒤로 가서 이 페이지로 왔으면 이어서 종료
    const exitAfterHomeBack = depth => {
        if (!homeBack.fresh()) return false;
        homeBack.set(false);
        session.set(true);
        continueExit(depth);
        return true;
    };
    if (!isHome && navType === 'back_forward' && exitAfterHomeBack(state().navDepth)) return;
    // 뒤로 가기로 이 페이지가 저장본(bfcache)에서 되살아난 경우도 같게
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
        // 지키는 칸이 빠짐: 안내만 (칸은 화면을 다시 누르면 넣음)
        armed = false;
        homeBack.set(true);
        showExitHint();
    });
})();

// YeYe홈 앱(1.30부터)이 손가락을 댈 때 물음: 아래로 끌면 새로고침해도 되는지('v'). 창·설정이 열려 있으면(페이지의 window.appBusy) 안 됨.
// 페이지가 맨 위가 아니거나 안쪽 스크롤 칸이 내려가 있으면 안 됨. 1.30~1.49 앱은 'h'·'r'이면 좌우로 밀어 탭을 넘겼는데, 이제 돌려주지 않아 넘기지 않음
window.appGesture = (x, y) => {
    try { if (window.appBusy && window.appBusy()) return ''; } catch (e) { return ''; }
    if ((window.scrollY || document.documentElement.scrollTop || 0) > 0) return '';
    for (let el = document.elementFromPoint(x, y); el && el !== document.body && el !== document.documentElement; el = el.parentElement) {
        const cs = getComputedStyle(el);
        if (/(auto|scroll)/.test(cs.overflowY) && el.scrollTop > 0) return '';
    }
    return 'v';
};
