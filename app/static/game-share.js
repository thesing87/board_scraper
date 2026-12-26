// 게임을 외부인에게 공유하기 (게임 목록과 게임 화면들이 함께 씀)
// - 전체 공유: 목록 위의 '전체 공유'와 목록 위쪽 바의 '공유'. 주소 하나(/play/all/비밀글자)로 게임 목록이 열리고 켜 둔 게임을 모두 함
// - 공유 버튼: 목록은 카드마다, 게임은 첫 화면 오른쪽 위(앱과 전체화면)와 위쪽 바의 '공유'(브라우저). 누르면 '주소 복사 / 공유하기' 창
// - 보내는 것은 손님 주소(/play/게임/비밀글자, 서버 guests.py): 받은 사람은 로그인 없이 그 게임만 함. 관리자가 꺼 둔 게임은 보낼 수 없다고 알림
// - 손님 주소로 들어온 화면(html.guest)에서는 버튼 없이 window.GUEST만 알려 줌: 게임들은 이것을 보고 가족 순위 대신 내 기록을 보임.
//   전체 주소로 왔으면 html의 data-home이 손님의 게임 목록이라, 게임에서 그리로 돌아감. 손님의 회원가입·로그인은 game-join.js
'use strict';

(function () {
    window.GUEST = document.documentElement.classList.contains('guest');
    const home = window.GUEST ? document.documentElement.dataset.home : '/games/';
    window.GAME_BACK = home ? `<a class="to-list" href="${home}">‹ 게임</a>` : '<span class="to-list">손님으로 하는 중</span>';      // 첫 화면 왼쪽 위
    if (window.GUEST) return;

    const GAMES = { sudoku: '스도쿠', seogo: '서고의 밤', kkachi: '까치네 과일청', bagknight: '배낭 기사', submarine: '심해 잠수정', minicar: '거실 그랑프리', skyisle: '구름섬 날씨지기', hole: '꿀꺽 구멍', blackbell: '검은 종' };
    const svg = body => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
    const SHARE = svg('<circle cx="18" cy="5" r="2.5"></circle><circle cx="6" cy="12" r="2.5"></circle><circle cx="18" cy="19" r="2.5"></circle><path d="M8.2 10.8l7.6-4.4M8.2 13.2l7.6 4.4"></path>');
    const COPY = svg('<rect x="8.5" y="8.5" width="11" height="11.5" rx="2.5"></rect><path d="M15.5 8.5V6A2.5 2.5 0 0 0 13 3.5H7A2.5 2.5 0 0 0 4.5 6v7A2.5 2.5 0 0 0 7 15.5h1.5"></path>');
    const ALL = 'all';      // 게임 전부 (guests.py ALL)
    const HELLO = '받은 사람은 로그인 없이 바로 할 수 있어요', HELLO_ALL = '받은 사람은 로그인 없이 모든 게임을 할 수 있어요';
    let sheet = null, game = '', asking = null, back;      // asking: 주소를 묻는 중이거나 받은 것, back: 창을 열기 전의 뒤로가기

    /* ───────── 보내기 창 ───────── */
    const part = name => sheet.querySelector(`[data-part=${name}]`);
    function say(text, able = true) {
        part('note').textContent = text;
        for (const b of sheet.querySelectorAll('.share-two button')) b.disabled = !able;
    }
    /* 손님 주소. 꺼 두었거나 받지 못했으면 까닭을 적고 null */
    async function link() {
        asking ||= fetch('/api/games/links', { cache: 'no-store', credentials: 'same-origin' }).then(res => res.ok ? res.json() : Promise.reject(new Error(res.status)));
        try {
            const url = (await asking).links[game];
            if (!url) say(`${game === ALL ? '모든 게임의' : '이 게임은'} 손님 주소를 꺼 두었어요. 관리자 페이지에서 켤 수 있어요`, false);
            return url;
        } catch (e) {
            asking = null;
            say('주소를 받지 못했어요. 잠시 뒤에 다시 눌러 주세요');
            return null;
        }
    }
    async function copy(url, done) {
        const ok = await window.siteNav.copy(url, sheet);
        if (!ok) { say('복사하지 못했어요. 공유하기로 보내 주세요'); return; }
        sheet.close();
        window.siteNav.toast(done, 2600);
    }
    const DO = {
        copy: url => copy(url, '주소를 복사했어요. 대화방에 붙여 넣어 보내세요'),
        async share(url) {
            const name = GAMES[game] || '게임', text = `${name} 같이 해요!`;
            if (window.LedgerApp && window.LedgerApp.share) { window.LedgerApp.share(name, `${text}\n${url}`); sheet.close(); return; }      // YeYe홈 앱 (1.74부터)
            if (navigator.share) {
                try { await navigator.share({ title: name, text, url }); sheet.close(); return; } catch (e) { if (e.name === 'AbortError') return; }      // 공유 창을 그냥 닫음
            }
            await copy(url, '여기에는 공유 창이 없어 주소를 복사했어요');
        },
    };
    function make() {
        sheet = document.createElement('dialog');
        sheet.className = 'share-sheet';
        sheet.setAttribute('aria-labelledby', 'share-name');
        sheet.innerHTML = `<div class="share-box" tabindex="-1" autofocus>
            <div class="share-head"><img data-part="pic" alt=""><div><b id="share-name" data-part="name"></b><span data-part="note" role="status"></span></div>
                <button type="button" class="share-x" data-share="close" aria-label="닫기">${svg('<path d="M6 6l12 12M18 6 6 18"></path>')}</button></div>
            <div class="share-two"><button type="button" data-share="copy">${COPY}주소 복사</button><button type="button" class="main" data-share="share">${SHARE}공유하기</button></div></div>`;
        document.body.appendChild(sheet);
        sheet.addEventListener('click', async e => {
            if (e.target === sheet) { sheet.close(); return; }      // 창 밖
            const b = e.target.closest('[data-share]');
            if (!b) return;
            if (b.dataset.share === 'close') { sheet.close(); return; }
            const url = await link();
            if (url) await DO[b.dataset.share](url);
        });
        sheet.addEventListener('keydown', e => e.stopPropagation());      // 뒤의 게임이 엔터나 스페이스로 시작되지 않게
        sheet.addEventListener('close', () => { window.ledgerBack = back; });
    }
    function open(which) {
        if (!sheet) make();
        if (sheet.open) return;
        game = which;
        part('name').textContent = GAMES[game] || '모든 게임';
        const card = document.querySelector(`#game-${game} .game-art`);
        part('pic').src = card ? card.src : game === ALL ? '/games/share.jpg?v=1' : `/${game}/card.webp`;      // 목록이면 이미 받은 그림 그대로
        say(game === ALL ? HELLO_ALL : HELLO);
        asking = null;
        link();
        back = window.ledgerBack;
        window.ledgerBack = () => { sheet.close(); return true; };      // 앱의 뒤로가기는 창부터 닫음
        sheet.showModal();
    }

    /* ───────── 버튼 자리 ───────── */
    function button(which, cls = '') {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = `game-share ${cls}`.trim();
        b.title = '공유';
        b.setAttribute('aria-label', `${GAMES[which]} 공유`);
        b.innerHTML = SHARE;
        b.addEventListener('click', e => { e.stopPropagation(); open(which); });
        return b;
    }
    const here = (location.pathname.match(/^\/games\/([a-z]+)\/$/) || [])[1];
    if (GAMES[here]) {
        // 셋은 이미 있는 단추 줄의 끝에, 나머지는 화면 오른쪽 위에 얹음 (game-share.css)
        const row = document.querySelector('#port .side, #title .side, .app-back');
        (row || document.querySelector('#town, #home') || document.getElementById('stage')).appendChild(button(here, row ? (row.matches('.side') ? 'round' : 'in-row') : 'on-top'));
        window.siteNav.onShare = () => open(here);
        return;
    }
    const all = document.getElementById('share-all');
    if (all) all.addEventListener('click', () => open(ALL));      // 할 게임을 골라 준 회원에게는 없음 (guests.only_games)
    window.siteNav.onShare = () => open(ALL);
    for (const card of document.querySelectorAll('.games > .game')) {
        const slot = document.createElement('div');
        slot.className = 'game-slot';
        card.replaceWith(slot);
        slot.append(card, button(card.id.replace('game-', ''), 'on-card'));
    }
})();
