// 도트 (로컬 AI 화면 ai.js가 씀): 대화 속 네 장 고르기와 걷는 모습, 크기와 방향을 바꿔 보고 받는 도트 창. 만드는 일은 localai.py의 dots·walk
'use strict';

window.aiDots = (() => {
    const $ = id => document.getElementById(id);
    const { esc } = window.aiPower;
    const SIZES = [32, 48, 64], WALK = 64, FRAMES = 8;      // pc_agent/dots.py와 같게
    const VIEWS = { 'back-left': ['왼쪽 위', 315], back: ['위', 0], 'back-right': ['오른쪽 위', 45], left: ['왼쪽', 270], none: null, right: ['오른쪽', 90],
        'front-left': ['왼쪽 아래', 225], front: ['아래', 180], 'front-right': ['오른쪽 아래', 135] };      // 방향판의 자리 순서, 이름과 화살표 각도
    const AGAIN = { right: '오른쪽·왼쪽', front: '아래쪽', back: '위쪽', 'front-right': '아래 대각선', 'back-right': '위 대각선' };      // 다시 만드는 단위 (localai.py의 WALK_AGAIN)
    const TWIN = { left: 'right', 'front-left': 'front-right', 'back-left': 'back-right' };      // 뒤집어 만든 방향의 원래 방향
    let page = null;      // ai.js가 넘겨줌: messages() 지금 대화의 말들, send(보낼 것) 맡기기, cancel(번호)
    let now = null;       // 연 창 {id, pick, size, look, view, walk(대화에서 고른 예전 걷기), saves, error, busy}

    const url = (id, name) => `/api/ai/file/${id}/${name}`;
    const dot = (id, pick, n, side, alt) => `<img class="dot" src="${url(id, `dot${pick}_${n}.png`)}" width="${side}" height="${side}" alt="${alt}">`;
    const walker = (m, view, side) => `<i class="dot-walk" style="--side:${side}px;--ms:${m.made.ms * FRAMES}ms;background-image:url(${url(m.id, `walk-${view}.png`)})" role="img" aria-label="${VIEWS[view][0]}으로 걷는 모습"></i>`;
    const usual = made => made.what === 'hero' ? 64 : 48;
    const button = (label, attr, main) => `<button type="button" class="ai-act${main ? ' is-main' : ''}" ${attr}>${label}</button>`;
    const find = id => page.messages().find(m => m.id === id);

    // ---- 대화 속
    function html(m) {
        if (m.made.kind === 'walk') {
            const all = m.made.views, side = all.length > 2 ? WALK : WALK * 2;
            return `<button type="button" class="dot-walks" data-walk aria-label="도트 창에서 보기">${all.map(v => `<span>${walker(m, v, side)}<small>${VIEWS[v][0]}</small></span>`).join('')}</button>
                <div class="msg-acts">${button('도트 창 열기', 'data-walk')}</div>`;
        }
        const n = usual(m.made), side = n * (n === 64 ? 2 : 3);
        return `<div class="dot-say">마음에 드는 것을 누르세요</div>
            <div class="dot-picks">${m.made.colors.map((_, i) => `<button type="button" class="dot-pick" data-dot="${i + 1}" aria-label="${i + 1}번째 크게 보기">${dot(m.id, i + 1, n, side, '')}</button>`).join('')}</div>
            <div class="msg-acts">${button('네 장 더 만들기', 'data-more')}</div>`;
    }

    // ---- 도트 창
    // 이 캐릭터의 걷기: 고른 것이나 가장 나중에 된 것, 지금 만드는 것, 마지막이 실패면 그 이유
    function walksOf(id, pick, walk) {
        const all = page.messages().filter(m => m.role === 'assistant' && m.made && m.made.kind === 'walk' && m.made.from === id && m.made.pick === pick);
        const last = all[all.length - 1], done = all.filter(m => m.state === 'done');
        return { made: done.find(m => m.id === walk) || done[done.length - 1] || null, older: done.length > 1 && !walk, busy: all.find(m => m.state === 'waiting'),
            error: last && last.state === 'error' ? last.error : '' };
    }
    const choose = (label, list, on, attr) => `<div class="ai-kinds" role="group" aria-label="${label}">${list.map(([v, t]) => `<button type="button" ${attr}="${v}" aria-pressed="${v === on}">${t}</button>`).join('')}</div>`;
    const arrow = turn => `<svg viewBox="0 0 24 24" aria-hidden="true" style="transform:rotate(${turn}deg)"><path d="M12 19V5M6 11l6-6 6 6"></path></svg>`;

    function standEnd(m) {
        const { pick, size } = now;
        return `<div class="dot-thumbs" role="group" aria-label="네 장 중 고르기">${m.made.colors.map((_, i) => `<button type="button" class="dot-pick" data-pick="${i + 1}" aria-pressed="${i + 1 === pick}" aria-label="${i + 1}번째">${dot(m.id, i + 1, 64, 64, '')}</button>`).join('')}</div>
            <div class="dot-row"><span>크기</span>${choose('크기', SIZES.map(n => [n, `${n}칸`]), size, 'data-size')}</div>
            <p>${size}×${size} · 색 ${m.made.colors[pick - 1][size]}가지 · 배경 투명</p>
            <div class="msg-acts"><a class="ai-act is-main" href="${url(m.id, `dot${pick}_${size}.png`)}" download="dot-${m.id}-${pick}-${size}.png">PNG 받기</a>${button('네 장 더 만들기', 'data-more')}</div>`;
    }
    function walkEnd(walks) {
        const { made, older, busy, error } = walks, views = made ? made.made.views : [];
        const work = busy ? `<div class="msg-step"><span>${esc(busy.step || '기다리는 중')}</span>${button('취소', `data-stop="${busy.id}"`)}</div>` : '';
        const wrong = !busy && error ? `<p class="msg-error">${esc(error)}</p>` : '';
        if (!made) return work || `${wrong}<p>오른쪽과 왼쪽으로 걷는 모습을 만들어요. 3분쯤 걸려요.</p><div class="msg-acts">${button('걷기 만들기', 'data-make', true)}</div>`;
        const saves = [['스프라이트 시트 (PNG)', `게임에 넣기 · 한 칸 ${WALK}×${WALK}`, `${WALK * FRAMES}×${WALK * views.length}`, 'sheet.png', `walk-${made.id}.png`],
            ['GIF', '움직이는 그림으로 보기 · 지금 보는 방향', '384×384', `walk-${now.view}.gif`, `walk-${made.id}-${now.view}.gif`]];
        const full = views.length === 8, one = TWIN[now.view] || now.view;
        return `<div class="dot-dirs"><div class="dot-pad" role="group" aria-label="걷는 방향">${Object.entries(VIEWS).map(([v, at]) => !at ? '<span></span>'
            : `<button type="button" data-view="${v}" ${views.includes(v) ? `aria-label="${at[0]}" aria-pressed="${v === now.view}"` : `disabled aria-label="${at[0]}, 아직 없음"`}>${arrow(at[1])}</button>`).join('')}</div>
            <div><p>${full ? '여덟 방향을 모두 만들었어요.' : views.length > 2 ? `${views.length}방향을 만들었어요.` : '오른쪽과 왼쪽을 만들었어요.'} 한 방향에 ${FRAMES}장이에요.${older && made.made.again ? ' 바꾸기 전 걷기는 대화에서 눌러 볼 수 있어요.' : ''}</p>${wrong}${work || (full ? '' : button('나머지 방향 만들기 · 10분', 'data-make'))}</div></div>
            <div class="msg-acts">${button('받기', `data-save aria-expanded="${!!now.saves}"`, true)}${busy ? '' : button(`${AGAIN[one]} 다시 만들기 · 3분`, `data-again="${one}"`)}</div>
            <div class="model-saves" ${now.saves ? '' : 'hidden'}>${saves.map(([name, use, size, file, as]) => `<a href="${url(made.id, file)}" download="${as}"><span><b>${name}</b><small>${use}</small></span><em>${size}</em></a>`).join('')}</div>`;
    }
    // 바뀐 것만 다시 그림: 만드는 동안에는 자주 불리므로 움직임과 초점이 끊기지 않게
    const drawn = new Map();
    function put(el, next) {
        if (drawn.get(el) === next) return;
        const on = el.contains(document.activeElement) && [...document.activeElement.attributes].find(a => a.name.startsWith('data-'));
        drawn.set(el, next);
        el.innerHTML = next;
        const again = on && (el.querySelector(`[${on.name}="${on.value}"]:not(:disabled)`) || $('dots-close'));
        if (again) again.focus();
    }
    function render() {
        const m = now && find(now.id);
        if (!m) { if ($('dots').open) $('dots').close(); return; }
        const hero = m.made.what === 'hero', walks = hero ? walksOf(m.id, now.pick, now.walk) : {};
        const walking = now.look === 'walk', made = walking && walks.made;
        if (made && !made.made.views.includes(now.view)) now.view = made.made.views.includes('right') ? 'right' : made.made.views[0];
        $('dots-name').textContent = m.made.prompt || '사진으로 만든 도트';
        put($('dots-end'), (hero ? `<div class="dot-row">${choose('모습', [['stand', '서 있기'], ['walk', '걷기']], now.look, 'data-look')}</div>` : '')
            + (walking ? walkEnd(walks) : standEnd(m)) + (now.error ? `<p class="msg-error" role="alert">${esc(now.error)}</p>` : ''));
        const n = walking ? WALK : now.size, stage = $('dots-stage');
        const side = n * Math.max(1, Math.floor(Math.min(stage.clientWidth, stage.clientHeight) / n));      // 점이 고르게 보이도록 정수 배로만
        const show = s => made ? walker(made, now.view, s) : dot(m.id, now.pick, n, s, '');
        put(stage, `${show(side)}<span class="dot-real">${show(n)}<small>실제 크기</small></span>`);
        document.querySelectorAll('#dots-end button[data-make], #dots-end button[data-more], #dots-end button[data-again]').forEach(b => { b.disabled = !!now.busy; });
    }
    function open(m, pick, look) {
        const from = m.made.kind === 'walk' ? find(m.made.from) : m;
        if (!from || !from.made) return;
        const n = m.made.kind === 'walk' ? m.made.pick : pick;
        now = { id: from.id, pick: n, size: usual(from.made), look: look || 'stand', view: m.made.again || 'right', walk: m.made.kind === 'walk' ? m.id : null };
        $('dots').showModal();
        render();
    }
    async function ask(body, close) {
        if (now.busy) return;
        const mine = now;
        Object.assign(mine, { busy: true, error: '' });
        render();
        try {
            await page.send(body);
            mine.walk = null;      // 새로 만든 것이 나오면 그것을 보임
            if (close) $('dots').close();
        } catch (e) { mine.error = e.message; }
        mine.busy = false;
        if (now === mine) render();
    }

    // 같은 부탁으로 네 장 더. 사진으로 만든 것이면 그 사진을 다시 보냄
    async function more(m) {
        const list = page.messages(), before = list[list.indexOf(m) - 1], photo = before && before.role === 'user' && before.files[0], pictures = [];
        if (photo) {
            const res = await fetch(url(before.id, photo), { credentials: 'same-origin' });
            if (!res.ok) throw new Error('사진을 불러오지 못했어요.');
            const blob = await res.blob();
            pictures.push(await new Promise((done, bad) => { const r = new FileReader(); r.onload = () => done(r.result.split(',')[1]); r.onerror = bad; r.readAsDataURL(blob); }));
        }
        return { mode: 'dots', text: m.made.prompt, what: m.made.what, pictures };
    }

    function start(given) {
        page = given;
        $('dots-close').addEventListener('click', () => $('dots').close());
        $('dots').addEventListener('click', e => { if (e.target === $('dots')) $('dots').close(); });      // 바깥을 누름
        $('dots').addEventListener('close', () => { now = null; ['dots-stage', 'dots-end'].forEach(id => put($(id), '')); });
        window.addEventListener('resize', () => { if (now) render(); });
        $('dots-end').addEventListener('click', async e => {
            const hit = name => { const b = e.target.closest(`[data-${name}]`); return b && b.dataset[name]; };
            if (!now) return;
            if (hit('pick')) Object.assign(now, { pick: Number(hit('pick')), walk: null });
            else if (hit('size')) now.size = Number(hit('size'));
            else if (hit('look')) now.look = hit('look');
            else if (hit('view')) now.view = hit('view');
            else if (e.target.closest('[data-save]')) now.saves = !now.saves;
            else if (e.target.closest('[data-make]')) {
                const { made } = walksOf(now.id, now.pick, now.walk);
                ask(made ? { mode: 'walk', from: made.id } : { mode: 'walk', from: now.id, pick: now.pick });
                return;
            } else if (hit('again')) {
                ask({ mode: 'walk', from: walksOf(now.id, now.pick, now.walk).made.id, view: hit('again') });
                return;
            } else if (e.target.closest('[data-more]')) {
                try { ask(await more(find(now.id)), true); } catch (err) { now.error = err.message; render(); }
                return;
            } else if (hit('stop')) { page.cancel(Number(hit('stop'))); return; }
            else return;
            now.error = '';
            render();
        });
    }
    return { start, html, open, more, refresh: () => { if (now) render(); } };
})();
