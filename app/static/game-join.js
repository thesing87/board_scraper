// 손님으로 게임하는 화면의 회원가입과 로그인 (서버 guests.py가 로그인하지 않은 손님에게만 붙임. game-share.js 뒤, 게임의 스크립트보다 먼저 읽음)
// - 단추: 위쪽 바의 오른쪽 끝, 게임 목록 맨 위의 안내 상자, 위쪽 바가 없는 전체화면에서는 게임 첫 화면 왼쪽 위의 '손님으로 하는 중' 자리
//   (전체 주소로 온 손님은 그 자리에 '‹ 게임'이 있어, 목록에서 가입함)
// - 누르면 하던 화면 위에 창이 뜸. 가입은 다른 화면과 같은 가입 요청이고, 관리자가 허락하면 게임만 켜짐 (accounts.PAGE_FEATURES)
// - 로그인하면 이 기기에서 손님으로 하던 기록이 계정으로 옮겨지고 (guests.move), 화면을 다시 열어 가족이 보는 원래 화면으로 감
'use strict';

(function () {
    const root = document.documentElement;
    const ASKED = 'games-asked';      // 이 기기에서 가입 요청을 보낸 아이디. 있으면 단추가 '로그인'이 됨
    const asked = () => { try { return localStorage.getItem(ASKED) || ''; } catch (e) { return ''; } };
    const remember = id => { try { if (id) localStorage.setItem(ASKED, id); else localStorage.removeItem(ASKED); } catch (e) { /* 저장이 막힌 곳 */ } };
    const label = () => asked() ? '로그인' : '회원가입';
    const X = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"></path></svg>';
    let sheet = null, view = '', back, after = null;      // back: 창을 열기 전의 뒤로가기, after: 창을 닫은 뒤에 할 일

    /* ───────── 단추 자리 ───────── */
    const button = () => `<button type="button" class="join-btn join-open">${label()}</button>`;
    const corner = cls => `<span class="${cls} join-open" role="button" tabindex="0">${label()}</span>`;      // 게임 첫 화면의 것. 게임들이 자기 화면의 button을 모두 큰 단추로 바꾸므로 span으로
    const list = document.querySelector('main.games');
    root.classList.add('can-join', list ? 'join-list' : 'join-game');
    document.querySelector('.site-top-tools').insertAdjacentHTML('beforeend', button());
    if (list) list.insertAdjacentHTML('afterbegin', `<section class="join-band"><div><b></b><span></span></div>${button()}</section>`);
    for (const s of document.querySelectorAll('span.to-list, span.app-back-btn')) s.outerHTML = corner(s.className);
    function paint() {
        const id = asked();
        for (const b of document.querySelectorAll('.join-open')) b.textContent = label();
        if (!root.dataset.home) window.GAME_BACK = corner('to-list');      // 첫 화면을 스크립트로 그리는 게임 (서고의 밤, 까치네 과일청)
        if (!list) return;
        list.querySelector('.join-band b').textContent = id ? '가입 요청을 보냈어요' : '회원이 되면 순위에도 올라요';
        list.querySelector('.join-band span').textContent = id ? `관리자가 허락하면 아이디 ${id}로 로그인할 수 있어요` : '지금까지의 기록은 그대로 가져가고, 거실 그랑프리와 검은 종은 여럿이 함께 할 수 있어요';
    }
    paint();
    document.addEventListener('click', e => {
        if (!e.target.closest('.join-open')) return;
        e.stopPropagation();      // 뒤의 게임이 자기 단추로 알지 않게
        open();
    }, true);
    document.addEventListener('keydown', e => {
        if ((e.key !== 'Enter' && e.key !== ' ') || !e.target.closest || !e.target.closest('span.join-open')) return;
        e.preventDefault();
        e.stopPropagation();
        open();
    }, true);

    /* ───────── 창 ───────── */
    const $ = name => sheet.querySelector(`[name="${name}"]`), part = name => sheet.querySelector(`[data-part="${name}"]`);
    const field = (name, text, more, about = '') => `<label>${text}<input name="${name}" ${more}>${about}</label>`;
    const ID = 'autocomplete="username" autocapitalize="none" spellcheck="false" maxlength="20"';
    const VIEWS = {
        signup: ['게임 회원가입', () => '관리자가 허락하면 게임만 쓸 수 있어요. 그동안은 손님으로 계속 하면 돼요.'],
        login: ['로그인', () => '손님으로 하던 기록은 계정으로 옮겨져요. 계정에 이미 기록이 있는 게임은 그대로 둬요.'],
        done: ['가입 요청을 보냈어요', () => `관리자가 허락하면 아이디 ${asked()}로 로그인할 수 있어요. 그동안은 손님으로 계속 하면 돼요.`],
        wait: ['아직 게임을 쓸 수 없어요', () => '로그인은 됐지만 이 아이디에는 게임이 켜져 있지 않아요. 관리자에게 켜 달라고 해 주세요. 그동안은 손님으로 계속 하면 돼요.'],
    };
    function make() {
        sheet = document.createElement('dialog');
        sheet.className = 'share-sheet join-sheet';
        sheet.setAttribute('aria-labelledby', 'join-title');
        sheet.innerHTML = `<div class="share-box" tabindex="-1" autofocus>
            <div class="join-head"><h2 id="join-title"></h2><button type="button" class="share-x" data-join="close" aria-label="닫기">${X}</button></div>
            <p class="join-say" data-part="say"></p>
            <form data-view="signup" novalidate>
                ${field('new-id', '아이디', `${ID} placeholder="영문 소문자·숫자 4~20자"`, '<small data-part="id-note" aria-live="polite"></small>')}
                ${field('new-name', '이름', 'autocomplete="nickname" maxlength="20" placeholder="순위에 보일 이름"')}
                ${field('new-pw', '비밀번호', 'type="password" autocomplete="new-password" maxlength="100" placeholder="6자 이상"')}
                ${field('new-pw2', '비밀번호 확인', 'type="password" autocomplete="new-password" maxlength="100"')}
                ${field('new-note', '<span>관리자에게 한마디 <i>(선택)</i></span>', 'maxlength="100" autocomplete="off" placeholder="누구인지 알려 주세요"')}
                <p class="join-error" role="alert" hidden></p>
                <button type="submit" class="join-go">가입 요청</button>
                <p class="join-turn">이미 회원이면 <button type="button" data-join="login">로그인</button></p>
            </form>
            <form data-view="login" novalidate>
                ${field('my-id', '아이디', ID)}
                ${field('my-pw', '비밀번호', 'type="password" autocomplete="current-password" maxlength="100"')}
                <p class="join-error" role="alert" hidden></p>
                <button type="submit" class="join-go">로그인</button>
                <p class="join-turn">처음이면 <button type="button" data-join="signup">회원가입</button></p>
            </form>
            <button type="button" class="join-go" data-view="done wait" data-join="close">게임 계속하기</button></div>`;
        document.body.appendChild(sheet);
        sheet.addEventListener('click', e => {
            const b = e.target.closest('[data-join]'), to = e.target === sheet ? 'close' : b && b.dataset.join;      // 창 밖을 눌러도 닫음
            if (to === 'close') { if (e.target !== sheet || !typed()) sheet.close(); } else if (to) turn(to);
        });
        sheet.addEventListener('submit', e => { e.preventDefault(); SEND[view](); });
        $('new-id').addEventListener('change', check);
        // 뒤의 게임이 글쇠와 손가락질을 제 것으로 알지 않게
        for (const name of ['keydown', 'keyup', 'keypress', 'pointerdown', 'pointerup', 'pointermove', 'mousedown', 'mouseup', 'touchstart', 'touchmove', 'touchend', 'wheel', 'contextmenu', 'selectstart', 'dragstart']) sheet.addEventListener(name, e => e.stopPropagation());
        sheet.addEventListener('close', () => {
            window.ledgerBack = back;
            for (const n of ['new-pw', 'new-pw2', 'my-pw']) $(n).value = '';
            if (after) after();
        });
    }
    const typed = () => [...sheet.querySelectorAll(`form[data-view="${view}"] input`)].some(i => i.value);      // 적던 것이 있으면 창 밖을 잘못 눌러도 닫지 않음
    function turn(to) {
        view = to;
        for (const v of sheet.querySelectorAll('[data-view]')) v.hidden = !v.dataset.view.split(' ').includes(view);
        sheet.querySelector('#join-title').textContent = VIEWS[view][0];
        part('say').textContent = VIEWS[view][1]();
        fail('');
        if (view === 'login' && !$('my-id').value) $('my-id').value = asked();
        const first = sheet.querySelector(`form[data-view="${view}"] input`);
        if (first && matchMedia('(hover: hover)').matches) (first.value ? $('my-pw') : first).focus();      // 휴대폰에서는 누르기 전에 자판이 창을 가리지 않게
        else sheet.querySelector('.share-box').focus();
    }
    function open() {
        if (!sheet) make();
        if (sheet.open) return;
        back = window.ledgerBack;
        window.ledgerBack = () => { sheet.close(); return true; };
        sheet.showModal();
        turn(asked() ? 'login' : 'signup');
    }

    /* ───────── 보내기 ───────── */
    function fail(text, name) {
        for (const p of sheet.querySelectorAll('.join-error')) { p.textContent = (text || '').replace(/^❌\s*/, ''); p.hidden = !text; }
        if (name) $(name).focus();
    }
    async function ask(body) {
        const res = await fetch('/api/board/session', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
        return res.json();
    }
    async function send(body, done) {
        const go = sheet.querySelector(`form[data-view="${view}"] .join-go`);
        go.disabled = true;
        fail('');
        try {
            const data = await ask(body);
            if (data.success) done(data); else fail(data.message);
        } catch (e) {
            fail('연결하지 못했어요. 잠시 뒤에 다시 눌러 주세요.');
        }
        go.disabled = false;
    }
    const ID_RE = /^[a-z0-9]{4,20}$/, ID_SAY = '영문 소문자·숫자 4~20자로 넣어 주세요.';
    /* 아이디 칸을 벗어나면 모양과 이미 쓰는지 바로 알려 줌 */
    async function check() {
        const id = $('new-id').value = $('new-id').value.trim().toLowerCase();
        const say = (text, cls = '') => { part('id-note').textContent = text; part('id-note').className = cls; };
        say('');
        if (!id) return;
        if (!ID_RE.test(id)) { say(ID_SAY, 'bad'); return; }
        try {
            const { taken } = await ask({ action: 'check', login_id: id });
            if ($('new-id').value === id) say(taken ? '이미 쓰고 있는 아이디예요.' : '쓸 수 있는 아이디예요.', taken ? 'bad' : 'ok');
        } catch (e) { /* 보낼 때 다시 봄 */ }
    }
    const SEND = {
        signup() {
            const id = $('new-id').value.trim().toLowerCase(), name = $('new-name').value.trim(), password = $('new-pw').value;
            if (!ID_RE.test(id)) return fail(`아이디는 ${ID_SAY}`, 'new-id');
            if (!name) return fail('이름을 넣어 주세요.', 'new-name');
            if (password.length < 6) return fail('비밀번호는 6자 이상으로 넣어 주세요.', 'new-pw');
            if (password !== $('new-pw2').value) return fail('비밀번호 확인이 맞지 않아요.', 'new-pw2');
            return send({ action: 'signup', login_id: id, name, password, note: $('new-note').value.trim(), page: '/games/' }, data => {
                remember(data.login_id);
                for (const i of sheet.querySelectorAll('input')) i.value = '';
                part('id-note').textContent = '';
                paint();
                turn('done');
            });
        },
        login() {
            const id = $('my-id').value.trim(), password = $('my-pw').value;
            if (!id) return fail('아이디를 넣어 주세요.', 'my-id');
            if (!password) return fail('비밀번호를 넣어 주세요.', 'my-pw');
            return send({ action: 'login', login_id: id, password }, data => {
                remember('');
                if (data.token) try { localStorage.setItem('admin_token', data.token); } catch (e) { /* 저장이 막힌 곳 */ }      // 관리자 화면이 쓰는 로그인 키 (app-admin.js와 같음)
                window.siteNav.saveFeatures(data.role === 'admin' ? ['*'] : data.features || []);
                window.siteNav.takeGuest(data);
                if ((data.features || []).includes('games')) { location.reload(); return; }      // 서버가 가족이 보는 원래 화면으로 보냄
                after = () => location.reload();
                turn('wait');
            });
        },
    };
})();
