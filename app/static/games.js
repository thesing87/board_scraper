// 게임 목록: 게임마다 진행 상태와 기록. 스도쿠는 이 기기에 저장한 값을 읽고, 나머지는 계정에 저장한 값을 서버에 물어봄
'use strict';

(function () {
    const DIFFS = { easy: '쉬움', medium: '보통', hard: '어려움', expert: '전문가' };
    const SUDOKU = { 9: ['sudoku_state_v1', ''], 6: ['sudoku_state_6', '6-'], 4: ['sudoku_state_4', '4-'] };      // 판 크기마다 하던 판과 기록 이름 앞머리 (sudoku.js)
    const read = key => { try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch (e) { return null; } };
    const fmt = ms => { const s = Math.floor(ms / 1000); return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`; };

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

    // 계정에 저장한 게임 (서버 games.py·kkachi.py·bagknight.py·submarine.py·minicar.py·skyisle.py의 brief). 닿지 않거나 볼 수 없으면 null.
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
            records: [rank ? `이번 주 ${where || '가족'} ${rank}위` : '', best ? score(best, d) : ''].filter(Boolean).join(' · '),
        };
    };
    window.seogoSummary = kept('seogo', run => ({ status: `레벨 ${run.level}, 새벽까지 ${Math.floor(run.left / 60)}:${String(run.left % 60).padStart(2, '0')}`, progress: 1 - run.left / 600 }));
    window.kkachiSummary = kept('kkachi', run => ({ status: `${run.score.toLocaleString('ko-KR')}점, 가장 큰 과일 ${run.fruit}`, progress: run.big / 10 }));      // 막대는 수박(열째)까지
    window.bagknightSummary = kept('bagknight', run => ({ status: `${run.depth > 1 ? `깊이 ${run.depth}, ` : ''}${run.place}`, progress: run.room / 12 }));
    window.submarineSummary = kept('submarine', null, d => d.dives ? `${d.where_to}까지 열었어요, 전설의 보물 ${d.legends}/4` : '산호 바다에서 첫 잠수를 해 보세요', best => `한 번에 최고 ${best.toLocaleString('ko-KR')}`);
    window.minicarSummary = kept('minicar', null, d => d.races ? `${d.where_to}까지 열었어요, 모은 차 ${d.cars}/8` : '거실에서 첫 경주를 해 보세요', best => `메달 ${best}/4`);
    window.skyisleSummary = kept('skyisle', run => ({ status: `${run.place}, ${run.wave}번째 무리`, progress: Math.min(1, (run.wave - 1) / run.waves) }), d => d.plays ? `${d.where_to}까지 열었어요` : '첫 바람 언덕에서 샘을 지켜 보세요', (best, d) => `별 ${best}/${d.most}${d.sky ? `, 끝없는 하늘 ${d.sky}무리` : ''}`);

    if (!document.getElementById('game-sudoku')) return;
    if (window.LedgerApp) document.documentElement.classList.add('in-app');
    const fill = (game, status, records, playing) => {
        document.getElementById(`${game}-status`).textContent = status;
        document.getElementById(`${game}-records`).textContent = records;
        document.getElementById(`${game}-play`).textContent = playing ? '이어서' : '시작';
        // 하던 게임 가운데 맨 위 하나만 굵은 테두리
        document.getElementById(`game-${game}`).classList.toggle('going', !!playing);
        const first = document.querySelector('.game.going');
        for (const card of document.querySelectorAll('.game')) card.classList.toggle('ybox', card === first);
    };
    function render() {
        const s = window.sudokuSummary();
        fill('sudoku', s.status, [s.records, s.won ? `완성 ${s.won}판` : ''].filter(Boolean).join(' · '), s.playing);
        for (const [game, ask, name] of [['seogo', window.seogoSummary, '하던 판'], ['kkachi', window.kkachiSummary, '담던 병'], ['bagknight', window.bagknightSummary, '하던 모험'], ['submarine', window.submarineSummary], ['minicar', window.minicarSummary], ['skyisle', window.skyisleSummary, '하던 판']])
            ask().then(g => { if (g) fill(game, (g.playing ? `${name}: ` : '') + g.status, g.records, g.playing); });
    }
    render();
    window.addEventListener('pageshow', e => { if (e.persisted) render(); });     // 게임에서 뒤로 돌아왔을 때
})();
