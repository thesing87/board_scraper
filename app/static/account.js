// 아이디 바꾸기: 이 기기에서 로그인했던 아이디 목록과, 비밀번호를 넣고 바꾸는 창
// - 여는 곳: 위쪽 바의 이름 단추(nav.js), YeYe홈의 '아이디 바꾸기'와 설정의 계정(yeye.js), '허락하지 않았어요' 안내(nav.js). 처음 열 때 nav.js가 이 파일을 읽음
// - 기기에는 아이디와 이름만 기억함(accounts_here). 다른 아이디의 로그인 값은 두지 않아서 바꿀 때마다 비밀번호를 넣음
// - 바꾸면 앞사람의 로그인은 서버가 끊고(web_server의 login, switch), 이 기기에만 있던 앞사람 것(스도쿠 판 등)은 따로 넣어 두었다가 그 아이디로 돌아오면 꺼냄
'use strict';

(function () {
    const HERE = 'accounts_here', KEPT = 'accounts_kept', TURN = 'account_turn', SHORT = 'account_short';      // SHORT: '로그인 유지'를 끈 기기. 목록에 남기지 않음
    const OWN = ['sudoku_state_v1', 'sudoku_state_6', 'sudoku_state_4', 'sudoku_stats_v1', 'sudoku_size', 'games_order_v1', 'dashboard_layout_v1', 'evice'];      // 사람마다 다른데 이 기기에 있는 것
    const DROP = ['home_cache', 'ledger_user', 'admin_token', 'site_features'];      // 앞사람의 것이라 버릴 것
    const get = key => { try { return localStorage.getItem(key); } catch (e) { return null; } };
    const put = (key, value) => { try { if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value); } catch (e) { /* 저장이 막힌 곳 */ } };
    const read = (key, none) => { try { return JSON.parse(get(key)) || none; } catch (e) { return none; } };
    const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const list = () => read(HERE, []).filter(a => a && a.id && a.name);
    const others = me => list().filter(a => !me || a.id !== me.id);
    const icon = body => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
    const X = icon('<path d="M6 6l12 12M18 6 6 18"></path>'), BACK = icon('<path d="M15 5l-7 7 7 7"></path>');

    /* ───────── 목록 ───────── */
    const text = a => `${window.siteNav.face(a)}<span class="acc-t">${esc(a.name)}<small>${a.admin ? '관리자' : esc(a.id)}</small></span>`;
    const otherRow = a => `<div class="acc-row"><button type="button" class="acc-go" data-acc="go" data-id="${esc(a.id)}">${text(a)}</button>`
        + `<button type="button" class="acc-x" data-acc="drop" data-id="${esc(a.id)}" aria-label="${esc(a.name)} 목록에서 빼기" title="목록에서 빼기">${X}</button></div>`;
    const ADD = '<div class="acc-row"><button type="button" class="acc-go" data-acc="add"><span class="acc-plus" aria-hidden="true">+</span><span class="acc-t">다른 아이디 더하기</span></button></div>';
    const rows = me => others(me).map(otherRow).join('') + ADD;

    /* ───────── 창 ───────── */
    let sheet = null, me = null, back, busy, straight = false, outside = false, redrawn = () => {};      // redrawn: 설정 화면의 목록을 다시 그림, straight: 목록을 거치지 않고 비밀번호 칸부터 엶, outside: 창 밖을 누르기 시작함
    const part = name => sheet.querySelector(`[data-part="${name}"]`);
    function make() {
        sheet = document.createElement('dialog');
        sheet.className = 'acc-sheet';
        sheet.setAttribute('aria-labelledby', 'acc-title');
        sheet.innerHTML = `<div class="acc-box" tabindex="-1" autofocus>
            <div class="acc-head"><button type="button" class="acc-x" data-acc="back" data-part="back" aria-label="아이디 목록으로">${BACK}</button><b id="acc-title" data-part="title"></b>
                <button type="button" class="acc-x" data-acc="close" aria-label="닫기">${X}</button></div>
            <div data-part="list"></div>
            <form data-part="form" autocomplete="on" novalidate><p data-part="about"></p>
                <label data-part="id">아이디<input name="login" autocomplete="username" autocapitalize="none" spellcheck="false" maxlength="20"></label>
                <label>비밀번호<input name="pw" type="password" autocomplete="current-password" maxlength="100"></label>
                <p class="acc-error" data-part="error" role="alert"></p>
                <button type="submit" class="acc-main">바꾸기</button></form></div>`;
        document.body.appendChild(sheet);
        sheet.addEventListener('pointerdown', e => { outside = e.target === sheet; });
        sheet.addEventListener('click', e => { if (e.target === sheet && outside) sheet.close(); else pressed(e); });
        sheet.addEventListener('keydown', e => e.stopPropagation());      // 뒤 화면의 단축키로 알지 않게
        sheet.addEventListener('close', () => { window.ledgerBack = back; window.appBusy = busy; part('form').pw.value = ''; });
        part('form').addEventListener('submit', e => { e.preventDefault(); submit(); });
    }
    function showList() {
        part('title').textContent = '아이디 바꾸기';
        part('list').innerHTML = (me ? `<div class="acc-row on">${text(me)}<span class="acc-now">✓ 지금</span></div>` : '') + rows(me)
            + (me ? '<button type="button" class="acc-out" data-acc="out">이 아이디 로그아웃</button>' : '');
        part('list').hidden = false;
        part('form').hidden = part('back').hidden = true;
    }
    /* 비밀번호 칸. who가 없으면 아이디부터 넣음 */
    function showForm(who) {
        const form = part('form');
        part('title').textContent = who ? `${who.name}님으로 바꾸기` : '다른 아이디 더하기';
        part('about').textContent = who ? '비밀번호를 넣으면 바뀌어요.' : '로그인하면 그 아이디로 바뀌고, 다음부터 목록에 보여요.';
        part('id').hidden = !!who;      // 숨겨도 비밀번호 관리자가 어느 아이디인지 알 수 있음
        part('error').textContent = '';
        form.login.value = who ? who.id : '';
        form.pw.value = '';
        part('list').hidden = true;
        form.hidden = false;
        part('back').hidden = straight;
        (who ? form.pw : form.login).focus();
    }
    function open(now, anchor, first) {
        if (!sheet) make();
        if (sheet.open) return;
        me = now;
        straight = first !== undefined;
        back = window.ledgerBack;
        busy = window.appBusy;
        window.ledgerBack = () => { if (part('form').hidden || straight) sheet.close(); else showList(); return true; };      // 앱의 뒤로가기는 창부터
        window.appBusy = () => true;      // 앱의 좌우 밀기와 당겨서 새로고침을 막음
        // 넓은 화면에서 단추를 눌러 열면 그 단추 아래에 펼침
        const drop = anchor && window.matchMedia('(min-width: 821px)').matches, at = drop && anchor.getBoundingClientRect();
        sheet.classList.toggle('is-drop', !!drop);
        sheet.style.top = drop ? `${at.bottom + 8}px` : '';
        sheet.style.right = drop ? `${Math.max(8, document.documentElement.clientWidth - at.right)}px` : '';
        sheet.showModal();
        if (straight) showForm(first); else showList();
    }

    /* 목록의 단추 (창과 설정 화면이 같이 씀). 다른 단추였으면 false */
    function pressed(e, now) {
        const b = e.target.closest('[data-acc]');
        if (!b) return false;
        const who = list().find(a => a.id === b.dataset.id);
        const inSheet = !!sheet && sheet.contains(b);
        if (b.dataset.acc === 'drop') {
            put(HERE, JSON.stringify(list().filter(a => a.id !== b.dataset.id)));
            redrawn();
            if (inSheet) { showList(); sheet.querySelector('.acc-box').focus(); }
        } else if (b.dataset.acc === 'go' || b.dataset.acc === 'add') {
            if (inSheet) showForm(who); else open(now, null, b.dataset.acc === 'go' ? who : null);
        } else if (b.dataset.acc === 'back') showList();
        else if (b.dataset.acc === 'close') sheet.close();
        else if (b.dataset.acc === 'out') { sheet.close(); logout(); }
        return true;
    }

    /* ───────── 바꾸기 ───────── */
    const post = body => fetch('/api/board/session', { method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify(body) }).then(res => res.json());
    async function submit() {
        const form = part('form'), button = form.querySelector('.acc-main'), id = form.login.value.trim();
        const fail = (message, field) => { part('error').textContent = message; field.focus(); };
        if (!id) return fail('아이디를 넣어 주세요.', form.login);
        if (!form.pw.value) return fail('비밀번호를 넣어 주세요.', form.pw);
        part('error').textContent = '';
        button.disabled = true;
        let data;
        try {
            data = await post({ action: 'login', switch: true, login_id: id, password: form.pw.value, remember: !get(SHORT) });
        } catch (e) { data = { message: '서버에 연결하지 못했어요. 잠시 뒤에 다시 해 주세요.' }; }
        button.disabled = false;
        if (!data.success) {
            form.pw.value = '';
            return fail(String(data.message || '바꾸지 못했어요.').replace(/^❌\s*/, ''), form.pw);
        }
        turnTo(data);
    }
    function turnTo(data) {
        const kept = read(KEPT, {}), mine = {};
        for (const key of OWN) if (get(key) !== null) mine[key] = get(key);
        if (me) kept[me.id] = mine;
        for (const key of [...OWN, ...DROP]) put(key, null);
        for (const [key, value] of Object.entries(kept[data.login_id] || {})) put(key, value);
        delete kept[data.login_id];
        put(KEPT, JSON.stringify(kept));
        window.siteNav.takeGuest(data);
        put('ledger_user', data.name);
        if (data.token) put('admin_token', data.token);      // 관리자 화면이 쓰는 로그인 키
        window.siteNav.saveFeatures(data.role === 'admin' ? ['*'] : data.features || []);
        window.siteNav.sawAccount(data);
        const there = window.siteNav.afterSwitch(data);
        put(TURN, String(Date.now()));      // 여기부터 이 화면과 다른 탭은 앞사람 것을 더 보내지 않음 (nav.js stale)
        // YeYe홈 앱: 다른 탭들을 다시 읽고, 알림 받을 사람·위젯·알림바의 메모도 새 아이디로
        for (const tell of ['loggedOut', 'loggedIn', 'dutyChanged', 'refreshBar']) {
            try { window.LedgerApp[tell](); } catch (e) { /* 앱이 아니거나 예전 앱 */ }
        }
        if (there === location.pathname) { history.replaceState(null, '', there); location.reload(); } else location.replace(there);
    }

    async function logout() {
        const own = document.getElementById('logout');      // YeYe홈·가계부·근무표는 자기 로그아웃 단추가 할 일을 다 함
        if (own) { own.click(); return; }
        try { await post({ action: 'logout' }); } catch (e) { window.siteNav.toast('서버에 연결하지 못했어요. 잠시 뒤에 다시 해 주세요', 2600); return; }
        for (const key of DROP) put(key, null);
        location.href = `/board/?next=${encodeURIComponent(location.pathname)}`;
    }

    window.siteAccounts = {
        open,
        /* 설정 화면의 계정 묶음에 다른 아이디들과 '다른 아이디 더하기'를 그림 */
        fill(box, now) {
            const draw = () => { box.innerHTML = rows(now); };
            draw();
            redrawn = draw;
            box.onclick = e => pressed(e, now);
        },
    };
})();
