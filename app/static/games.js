// 게임 목록: 게임마다 진행 상태와 기록, 순서 바꾸기와 카드 크기. 스도쿠는 이 기기에 저장한 값을 읽고, 나머지는 계정에 저장한 값을 서버에 물어봄
'use strict';

(function () {
    const DIFFS = { easy: '쉬움', medium: '보통', hard: '어려움', expert: '전문가' };
    const SUDOKU = { 9: ['sudoku_state_v1', ''], 6: ['sudoku_state_6', '6-'], 4: ['sudoku_state_4', '4-'] };      // 판 크기마다 하던 판과 기록 이름 앞머리 (sudoku.js)
    const read = key => { try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch (e) { return null; } };
    const fmt = ms => { const s = Math.floor(ms / 1000); return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`; };

    // 게임 순서: 계정에 두고(/api/prefs 'games_order') 이 기기에도 둠(답이 오기 전의 첫 화면). 목록과 대시보드의 게임 카드가 같은 순서.
    // unsent는 아직 계정에 닿지 않은 순서: 연결이 끊겼거나 보내자마자 떠났을 때. 다음에 열면 계정 값으로 덮지 않고 다시 보냄
    const GAMES = ['sudoku', 'seogo', 'kkachi', 'bagknight', 'submarine', 'minicar', 'skyisle', 'hole', 'blackbell'];      // 처음 순서
    const ORDER_KEY = 'games_order_v1';
    const keep = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* 저장할 수 없는 기기 */ } };
    // 아는 게임만 한 번씩, 순서를 저장한 뒤에 새로 생긴 게임은 맨 뒤에
    const tidy = saved => [...new Set([...(Array.isArray(saved) ? saved : []).filter(g => GAMES.includes(g)), ...GAMES])];
    const prefs = body => fetch('/api/prefs', { method: 'POST', credentials: 'same-origin', keepalive: true, headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify(body) })
        .then(res => res.ok ? res.json() : Promise.reject(new Error(res.status)));
    const sendOrder = order => prefs({ action: 'set', key: 'games_order', value: order }).then(() => {
        const now = read(ORDER_KEY);
        if (now && String(now.order) === String(order)) keep(ORDER_KEY, { order });      // 보내는 사이에 또 바꿨으면 그것은 아직 안 닿은 것
    });
    window.gamesOrder = () => tidy((read(ORDER_KEY) || {}).order);
    // 계정에서 받은 순서(없으면 undefined)를 이 기기에
    window.gamesOrderTake = order => {
        const mine = read(ORDER_KEY);
        if (mine && mine.unsent) sendOrder(tidy(mine.order)).catch(() => {});
        else keep(ORDER_KEY, { order: tidy(order) });
    };

    // 요약들은 모양이 같고, 대시보드 카드(dashboard.js)와 홈 카드(yeye.js)도 씀
    window.sudokuSummary = function () {
        const last = read('sudoku_size'), size = SUDOKU[last] ? last : 9, [stateKey, pre] = SUDOKU[size], board = `${size}×${size}`;      // 마지막에 고른 크기 (열면 나오는 판)
        const state = read(stateKey), stats = read('sudoku_stats_v1') || {};
        const playing = state && state.status === 'playing' && DIFFS[state.diff];
        let filled = 0, empty = 0;
        if (playing) state.puzzle.forEach((g, i) => { if (!g) { empty++; if (state.values[i] && state.values[i] === state.solution[i]) filled++; } });
        const records = Object.keys(DIFFS).filter(d => stats[pre + d] && stats[pre + d].best != null).map(d => `${DIFFS[d]} ${fmt(stats[pre + d].best)}`);
        const won = Object.values(stats).reduce((n, s) => n + (s.won || 0), 0);
        return {
            playing: !!playing,
            status: playing ? `이어서 하기 · ${board} ${DIFFS[state.diff]} · ${fmt(state.elapsed || 0)} · ${empty ? Math.round(filled / empty * 100) : 0}% 채움`
                : '새 게임을 시작해 보세요',
            progress: playing && empty ? filled / empty : 0,
            mistakes: playing ? state.mistakes || 0 : 0,
            records: records.length ? `${board} 최고 기록 ${records.join(' · ')}` : '',
            won,
        };
    };

    // 계정에 저장한 게임 (서버 games.py·kkachi.py·bagknight.py·submarine.py·minicar.py·skyisle.py·hole.py·blackbell.py의 brief). 닿지 않거나 볼 수 없으면 null.
    // playing(run)은 하던 판의 한 줄과 진행 정도, idle(d)는 하던 판이 없을 때의 한 줄, score(best, d)는 최고 기록을 적는 법
    const kept = (game, playing, idle = () => '새 게임을 시작해 보세요', score = best => `최고 ${best.toLocaleString('ko-KR')}점`) => async () => {
        let d = null;
        try {
            const res = await fetch(`/api/games/${game}?brief=1`, { cache: 'no-store', credentials: 'same-origin' });
            if (!res.ok) return null;
            d = await res.json();
        } catch (e) { return null; }
        const { run, rank, best, where } = d;
        return {
            playing: !!run,
            status: idle(d),
            progress: 0,
            ...run && playing(run),
            records: [rank && !window.GUEST ? `이번 주 ${where || '가족'} ${rank}위` : '', best ? score(best, d) : ''].filter(Boolean).join(' · '),
        };
    };
    window.seogoSummary = kept('seogo', run => { const s = run.over ?? run.left; return { status: `레벨 ${run.level}, ${run.over == null ? '새벽까지' : '끝없는 밤'} ${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`, progress: 1 - run.left / 600 }; });
    window.kkachiSummary = kept('kkachi', run => ({ status: `${run.score.toLocaleString('ko-KR')}점, 가장 큰 과일 ${run.fruit}`, progress: run.big / 10 }));      // 막대는 수박(열째)까지
    window.bagknightSummary = kept('bagknight', run => ({ status: `${run.depth > 1 ? `깊이 ${run.depth}, ` : ''}${run.place}`, progress: run.room / 12 }));
    window.submarineSummary = kept('submarine', null, d => d.dives ? `${d.where_to}까지 열었어요, 전설의 보물 ${d.legends}/4` : '산호 바다에서 첫 잠수를 해 보세요', best => `한 번에 최고 ${best.toLocaleString('ko-KR')}`);
    window.minicarSummary = kept('minicar', null, d => d.races ? `${d.where_to}까지 열었어요, 모은 차 ${d.cars}/8` : '거실에서 첫 경주를 해 보세요', best => `메달 ${best}/4`);
    window.skyisleSummary = kept('skyisle', run => ({ status: `${run.place}, ${run.wave}번째 무리`, progress: Math.min(1, (run.wave - 1) / run.waves) }), d => d.plays ? `${d.where_to}까지 열었어요` : '첫 바람 언덕에서 샘을 지켜 보세요', (best, d) => `별 ${best}/${d.most}${d.sky ? `, 끝없는 하늘 ${d.sky}무리` : ''}`);
    window.holeSummary = kept('hole', null, d => d.plays ? `${d.where_to} ${d.pct}%까지 삼켰어요` : '거실에서 딸기부터 삼켜 보세요', (best, d) => `별 ${best}/${d.most}`);
    window.blackbellSummary = kept('blackbell', run => ({ status: `레벨 ${run.level}, ${run.place}`, progress: (run.floor - .5) / run.floors }), d => d.plays ? d.cleared ? d.deep ? `나락 깊이 ${d.deep}까지 내려갔어요` : '검은 종을 부쉈어요. 끝없는 나락이 열렸어요' : `${d.where_to}까지 열었어요` : '종소리를 따라 지하로 내려가 보세요', best => `레벨 ${best}`);

    if (!document.getElementById('games-tools')) return;
    const here = game => !!document.getElementById(`game-${game}`);      // 전체 주소로 온 손님(game-share.js)과 할 게임을 골라 준 회원의 목록에는 없는 게임이 있음
    if (window.LedgerApp) document.documentElement.classList.add('in-app');
    // 하던 게임 가운데 맨 위 하나만 굵은 테두리
    const ring = () => {
        const first = document.querySelector('.game.going');
        for (const card of document.querySelectorAll('.game')) card.classList.toggle('ybox', card === first);
    };
    const fill = (game, status, records, playing) => {
        document.getElementById(`${game}-status`).textContent = status;
        document.getElementById(`${game}-records`).textContent = records;
        document.getElementById(`${game}-play`).textContent = playing ? '이어서' : '시작';
        document.getElementById(`game-${game}`).classList.toggle('going', !!playing);
        ring();
    };
    function render() {
        const s = window.sudokuSummary();
        if (here('sudoku')) fill('sudoku', s.status, [s.records, s.won ? `완성 ${s.won}판` : ''].filter(Boolean).join(' · '), s.playing);
        for (const [game, ask, name] of [['seogo', window.seogoSummary, '하던 판'], ['kkachi', window.kkachiSummary, '담던 병'], ['bagknight', window.bagknightSummary, '하던 모험'], ['submarine', window.submarineSummary], ['minicar', window.minicarSummary], ['skyisle', window.skyisleSummary, '하던 판'], ['hole', window.holeSummary], ['blackbell', window.blackbellSummary, '하던 층']])
            if (here(game)) ask().then(g => { if (g) fill(game, (g.playing ? `${name}: ` : '') + g.status, g.records, g.playing); });
    }

    /* ───────── 순서와 크기 ───────── */
    const $ = id => document.getElementById(id);
    const list = document.querySelector('.games'), rows = $('game-rows');
    const slot = game => $(`game-${game}`).closest('.game-slot') || $(`game-${game}`);      // 공유 버튼과 함께 묶인 칸 (game-share.js)
    // 바꾼 순서. 이 목록에 없는 게임은 제자리에 둠 (나중에 켜 주면 그 자리에)
    const order = () => { const seen = [...rows.children].map(r => r.dataset.game); return window.gamesOrder().map(game => here(game) ? seen.shift() : game); };
    const FIRST = GAMES.filter(here), untouched = () => String(order().filter(here)) === String(FIRST);
    const arrange = () => window.gamesOrder().filter(here).forEach(game => list.appendChild(slot(game)));
    const GRIP = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="6" r="1.9"/><circle cx="15" cy="6" r="1.9"/><circle cx="9" cy="12" r="1.9"/><circle cx="15" cy="12" r="1.9"/><circle cx="9" cy="18" r="1.9"/><circle cx="15" cy="18" r="1.9"/></svg>';
    let ordering = false, touched = false, dirty = false, drag = null, back;      // touched: 이 화면에서 순서 바꾸기를 연 적이 있음, dirty: 계정에 보낼 것이 있음

    function setSize(size) {
        list.classList.toggle('small', size === 'small');
        for (const b of document.querySelectorAll('[data-size]')) b.setAttribute('aria-pressed', b.dataset.size === size);
    }
    $('games-tools').addEventListener('click', e => {
        const b = e.target.closest('[data-size]');
        if (!b) return;
        setSize(b.dataset.size);
        keep('games_size', b.dataset.size);      // 화면 크기가 기기마다 달라서 이 기기에만
    });

    function drawRows() {
        rows.innerHTML = window.gamesOrder().filter(here).map(game => {
            const card = $(`game-${game}`), name = card.querySelector('.game-title').textContent;
            return `<li class="game-row" data-game="${game}"><img src="${card.querySelector('.game-art').getAttribute('src')}" alt=""><span>${name}</span><button type="button" class="row-grip" aria-label="${name} 옮기기 (위·아래 화살표)">${GRIP}</button></li>`;
        }).join('');
        $('order-reset').disabled = untouched();
    }
    function changed() {
        const now = order();
        $('order-reset').disabled = untouched();
        if (String(now) === String(window.gamesOrder())) return;
        dirty = true;
        keep(ORDER_KEY, { order: now, unsent: true });
        arrange();
        ring();
    }
    function send() {
        if (!dirty) return;
        dirty = false;
        sendOrder(window.gamesOrder()).catch(() => window.siteNav.toast('지금은 이 기기에만 저장했어요. 다음에 열 때 계정에도 저장할게요', 3200));
    }
    function setOrdering(on) {
        if (on === ordering) return;
        drop();
        ordering = on;
        if (on) {
            touched = true;
            drawRows();
            back = window.ledgerBack;
            window.ledgerBack = () => { setOrdering(false); return true; };      // 앱의 뒤로가기는 순서 바꾸기부터 끝냄
        } else {
            window.ledgerBack = back;
            send();
        }
        list.classList.toggle('ordering', on);
        $('games-tools').hidden = on;
        $('order-bar').hidden = rows.hidden = !on;
        window.scrollTo(0, 0);
        $(on ? 'order-done' : 'order-btn').focus({ preventScroll: true });
    }
    const busy = window.appBusy;
    window.appBusy = () => ordering || !!(busy && busy());      // 앱의 좌우 밀기와 당겨서 새로고침을 막음
    $('order-btn').addEventListener('click', () => setOrdering(true));
    if (FIRST.length < 2) $('order-btn').style.display = 'none';      // 바꿀 순서가 없음
    $('order-done').addEventListener('click', () => setOrdering(false));
    $('order-reset').addEventListener('click', () => {
        slide(() => FIRST.forEach(game => rows.appendChild(rows.querySelector(`[data-game=${game}]`))));
        changed();
    });
    window.addEventListener('pagehide', send);      // '완료'를 누르지 않고 떠남

    // 자리를 바꾸고, 밀려난 줄은 옛 자리에서 새 자리로 미끄러짐 (끄는 줄은 손가락을 따라가므로 빼고)
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)');
    function slide(move) {
        const was = new Map([...rows.children].map(r => [r, r.offsetTop]));
        move();
        if (calm.matches) return;
        for (const [r, top] of was) {
            if (r.offsetTop !== top && !(drag && drag.row === r)) r.animate([{ transform: `translateY(${top - r.offsetTop}px)` }, { transform: 'none' }], { duration: 160, easing: 'ease-out' });
        }
    }
    // 끄는 줄을 손가락 자리에 두고, 가장 가까운 자리로 끼워 넣음 (줄 높이가 모두 같아서 몇 번째 자리인지 바로 셈)
    function follow() {
        const { row } = drag, all = [...rows.children], step = all[1].offsetTop - all[0].offsetTop;
        const top = drag.y - drag.grab - rows.getBoundingClientRect().top, from = all.indexOf(row);
        const to = Math.max(0, Math.min(all.length - 1, Math.round(top / step)));
        if (to !== from) slide(() => all[to][to > from ? 'after' : 'before'](row));
        row.style.transform = `translateY(${top - row.offsetTop}px)`;
    }
    // 화면 끝 가까이로 끌면 화면이 따라 넘어감 (가로로 든 휴대폰처럼 줄이 다 안 보일 때)
    function edge() {
        if (!drag) return;
        const top = document.querySelector('.site-top').getBoundingClientRect().bottom + 50, bottom = innerHeight - 50, before = scrollY;
        const by = drag.y < top ? drag.y - top : drag.y > bottom ? drag.y - bottom : 0;
        if (by) window.scrollBy(0, Math.max(-12, Math.min(12, by / 4)));
        if (scrollY !== before) follow();
        requestAnimationFrame(edge);
    }
    function drop() {
        if (!drag) return;
        const { row } = drag;
        drag = null;
        row.classList.remove('lifted');
        row.style.transform = '';
        changed();
    }
    rows.addEventListener('pointerdown', e => {
        const row = e.target.closest('.game-row');
        if (!row || drag || e.button || (e.pointerType !== 'mouse' && !e.target.closest('.row-grip'))) return;
        rows.setPointerCapture(e.pointerId);
        drag = { row, id: e.pointerId, y: e.clientY, grab: e.clientY - row.getBoundingClientRect().top };
        row.classList.add('lifted');
        requestAnimationFrame(edge);
    });
    rows.addEventListener('pointermove', e => { if (drag && e.pointerId === drag.id) { drag.y = e.clientY; follow(); } });
    for (const end of ['pointerup', 'pointercancel', 'lostpointercapture']) rows.addEventListener(end, e => { if (drag && e.pointerId === drag.id) drop(); });
    rows.addEventListener('keydown', e => {
        const row = e.target.closest('.game-row'), up = e.key === 'ArrowUp';
        if (!row || drag || (!up && e.key !== 'ArrowDown')) return;
        e.preventDefault();
        const other = up ? row.previousElementSibling : row.nextElementSibling;
        if (!other) return;
        slide(() => other[up ? 'before' : 'after'](row));
        row.querySelector('.row-grip').focus();
        changed();
    });

    setSize(read('games_size') === 'small' ? 'small' : 'big');
    arrange();
    if (!window.GUEST) prefs({ action: 'get', keys: ['games_order'] }).then(d => {
        if (touched) return;      // 답을 기다리는 사이에 바꾼 순서를 옛 순서로 덮지 않게
        window.gamesOrderTake((d.prefs || {}).games_order);
        arrange();
        ring();
    }).catch(() => {});      // 연결 끊김: 이 기기의 순서 그대로
    render();
    window.addEventListener('pageshow', e => { if (e.persisted) render(); });     // 게임에서 뒤로 돌아왔을 때
})();
