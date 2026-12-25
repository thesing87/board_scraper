// 로컬 AI 화면의 블렌더 맡기기: 켜고 끄는 줄, 고친 것끼리 묶은 작품 카드, 실행한 코드 창. ai.js가 부름. 서버는 localai_blender.py
'use strict';

window.aiBlender = (function () {
    const { request, esc } = window.aiPower;
    const $ = id => document.getElementById(id);
    const picked = new Map();      // 작품마다 보고 있는 모습 {작품: 답 번호}. 없으면 늘 가장 새 모습
    const url = (m, name) => `/api/ai/file/${m.id}/${name}`;

    // ---- 전원 칸의 스위치
    function box(el, show, fail) {
        el.innerHTML = '<span class="ai-away-text">블렌더 맡기기<small></small></span><button type="button" class="ai-switch" role="switch" aria-checked="false" aria-label="블렌더 맡기기"></button>';
        const button = el.querySelector('button'), say = el.querySelector('small');
        button.addEventListener('click', async () => {
            button.disabled = true;
            try { show((await request({ action: 'blender', on: button.getAttribute('aria-checked') !== 'true' })).status); } catch (e) { fail(e); }
            button.disabled = false;
            button.focus();
        });
        return s => {
            el.hidden = !s.paired || !!s.problem || !s.blender;
            if (el.hidden) return;
            button.setAttribute('aria-checked', String(s.blender.on));
            say.textContent = s.blender.problem || 'Claude가 블렌더로 만들고 고쳐요. 개인 파일과 인터넷은 막아 둬요';
        };
    }

    // ---- 작품: 이어서 고친 것들
    const isStep = m => m.role === 'assistant' && m.made && m.made.kind === 'blender';
    const workOf = m => m.made.work || m.id;
    const steps = (messages, work) => messages.filter(m => isStep(m) && workOf(m) === work);
    // 화면에 보일 줄들: 보통 말은 그대로 {m}, 한 작품은 가장 새 것이 있는 자리에 하나로 {work, steps}. 맡긴 말은 카드에 제목으로 있으므로 뺌
    function rows(messages) {
        const stepIds = new Set(messages.filter(isStep).map(m => m.id)), last = new Map();
        messages.filter(isStep).forEach(m => last.set(workOf(m), m.id));
        return messages.filter(m => isStep(m) ? last.get(workOf(m)) === m.id : !(m.role === 'user' && stepIds.has(m.id + 1)))
            .map(m => isStep(m) ? { id: m.id, work: workOf(m), steps: steps(messages, workOf(m)) } : { id: m.id, m });
    }
    // 보고 있는 모습. 다 된 것이 없으면 null
    function shown(messages, work) {
        const done = steps(messages, work).filter(m => m.state === 'done');
        return done.find(m => m.id === picked.get(work)) || done[done.length - 1] || null;
    }
    const pick = (messages, work, id) => {
        const done = steps(messages, work).filter(m => m.state === 'done');
        if (done.length && done[done.length - 1].id !== id) picked.set(work, id); else picked.delete(work);
    };
    // Claude가 준 주소(#m번호)로 열 때: 그 모습을 고르고, 그 카드의 번호를 돌려줌
    function focus(messages, id) {
        const m = messages.find(x => x.id === id);
        if (!m || !isStep(m)) return id;
        if (m.state === 'done') pick(messages, workOf(m), id);
        const all = steps(messages, workOf(m));
        return all[all.length - 1].id;
    }

    const COUNTS = ['첫', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열'];
    const label = m => m.made.work ? m.made.prompt : '처음 만듦';
    function when(t) {
        const minutes = Math.floor((Date.now() - new Date(t.replace(' ', 'T'))) / 60000);
        return minutes < 2 ? '방금' : minutes < 60 ? `${minutes}분 전` : t.slice(0, 10) === new Date().toLocaleDateString('sv') ? `오늘 ${t.slice(11, 16)}` : `${Number(t.slice(5, 7))}월 ${Number(t.slice(8, 10))}일`;
    }
    setInterval(() => document.querySelectorAll('.work [data-when]').forEach(el => { el.textContent = when(el.dataset.when); }), 30000);

    function html(row, messages, saves) {
        const done = row.steps.filter(m => m.state === 'done'), m = shown(messages, row.work), last = row.steps[row.steps.length - 1], at = done.indexOf(m);
        const name = esc(last.made.name || last.made.prompt), nth = done.length > 1 ? `${COUNTS[at] ? COUNTS[at] + ' 번째' : `${at + 1}번째`} 모습 · ` : '';
        const turn = m && m.files.includes('light.glb'), hero = m && m.files.includes('hero.jpg');
        const picture = hero ? `<img src="${url(m, 'hero.jpg')}" alt="${name}: ${esc(label(m))}">` : '<span>모습을 그리지 못했어요</span>';
        const doing = row.steps.length > 1 ? `${esc(label(last))} · ` : '';
        return `<div class="work"><div class="work-top"><b>${name}</b>${m ? `<small>${nth}<span data-when="${esc(m.updated_at)}">${when(m.updated_at)}</span></small>` : ''}</div>
            ${!m ? '' : turn ? `<button type="button" class="work-big" data-turn aria-label="${name} 돌려 보기">${picture}</button>` : `<div class="work-big">${picture}</div>`}
            ${done.length > 1 ? `<div class="work-steps" role="group" aria-label="고친 과정">${done.map(s => `<button type="button" class="work-step" data-step="${s.id}" aria-pressed="${s === m}">${
                s.files.includes('hero.jpg') ? `<img src="${url(s, 'hero.jpg')}" alt="" loading="lazy">` : '<i></i>'}<span>${esc(label(s))}</span></button>`).join('')}</div>` : ''}
            ${last.state === 'waiting' ? `<div class="msg-step"><span>${doing}${esc(last.step || '기다리는 중')}</span><button type="button" class="ai-act" data-cancel="${last.id}">취소</button></div>` : ''}
            ${last.state === 'error' ? `<div class="msg-error">${doing}${esc(last.error || '하지 못했어요.')}${done.length ? ' 앞의 모습은 그대로 있어요.' : ''}</div>` : ''}
            ${last.state === 'cancelled' ? `<div class="work-note">${doing}취소했어요</div>` : ''}
            <div class="msg-acts">${turn ? '<button type="button" class="ai-act is-main" data-turn>돌려 보기</button>' : ''}${m ? '<button type="button" class="ai-act" data-save aria-expanded="false">받기</button>' : ''}<button type="button" class="ai-act" data-code>실행한 코드</button></div>
            ${m ? saves(m) : ''}</div>`;
    }
    // 새로 그린 카드: 과정 줄을 보던 자리로. 가장 새 모습을 보고 있으면 끝으로
    function settle(el, before) {
        const line = el.querySelector('.work-steps');
        if (line) line.scrollLeft = line.querySelector('.work-step:last-child').getAttribute('aria-pressed') === 'true' ? line.scrollWidth : before;
    }

    // ---- 실행한 코드: 실패한 것까지 그 작품에서 돌린 모두를 골라 볼 수 있음
    let runs = [], asked = 0;
    async function openCode(messages, work, fail) {
        runs = steps(messages, work);
        const m = picked.has(work) ? shown(messages, work) : runs[runs.length - 1];
        $('code-run').hidden = runs.length < 2;
        $('code-run').innerHTML = runs.map(r => `<option value="${r.id}">${esc(label(r))}${{ error: ' (실패)', cancelled: ' (취소)', waiting: ' (하는 중)' }[r.state] || ''}</option>`).join('');
        $('code-run').value = String(m.id);
        if (await loadCode(m, fail)) $('code').showModal();
    }
    async function loadCode(m, fail) {
        const mine = ++asked;
        let script;
        try { script = (await request({ action: 'script', id: m.id })).script; } catch (e) { fail(e); return false; }
        if (mine !== asked) return false;
        const body = $('code-body');
        const add = (tag, cls, text) => { const el = document.createElement(tag); if (cls) el.className = cls; el.textContent = text; body.appendChild(el); };
        body.textContent = '';
        add('p', '', `${m.made.repair ? 'PC에 있는 3D 수정 도구가 고쳤어요.' : `‘${label(m)}’ 때 Claude가 보낸 코드예요.`}${m.made.seconds ? ` ${m.made.seconds >= 60 ? `${Math.floor(m.made.seconds / 60)}분 ` : ''}${m.made.seconds % 60}초 걸렸어요.` : ''}`);
        if (m.state === 'error') add('p', 'msg-error', m.error);
        add('pre', 'code', script);
        if (m.text) { add('h3', '', m.made.repair ? '도구가 잰 것' : '코드가 한 말'); add('pre', 'code', m.text); }
        body.scrollTop = 0;
        return true;
    }
    function start(fail) {
        $('code-run').addEventListener('change', () => loadCode(runs.find(r => r.id === Number($('code-run').value)), fail));
        $('code-close').addEventListener('click', () => $('code').close());
        $('code').addEventListener('click', e => { if (e.target === $('code')) $('code').close(); });      // 바깥을 누름
        $('code-copy').addEventListener('click', async () => {
            const code = $('code-body').querySelector('.code');
            try {
                await navigator.clipboard.writeText(code.textContent);
                $('code-copy').textContent = '복사했어요';
                setTimeout(() => { $('code-copy').textContent = '복사'; }, 1500);
            } catch (e) { getSelection().selectAllChildren(code); }
        });
    }
    return { box, rows, shown, pick, focus, html, settle, openCode, start };
})();
