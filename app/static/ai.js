// 로컬 AI 화면 (/ai/): 전원, 대화·그림·영상·소리·3D·도트 맡기기 (돌려 보기는 ai-model.js, 도트 창은 ai-dots.js, 블렌더 작품은 ai-blender.js), 지난 대화, Claude 연결. 서버는 localai.py·claude_link.py (/api/ai)
'use strict';

const $ = id => document.getElementById(id);
const { request, esc } = window.aiPower;
const MAX_PHOTOS = 3, PHOTO_SIDE = 1536;
const MAX_DOCS = 3, MAX_DOC_MB = 20;      // localai.py와 같게
const HINTS = { chat: '로컬 AI에게 말하기', image: '어떤 그림을 만들까요?', video: '어떤 영상을 만들까요? (몇 분 걸려요)', model: '무엇을 3D로 만들까요?' };
const DOT_HINTS = { item: '어떤 아이템을 만들까요?', hero: '어떤 캐릭터를 만들까요?' };
const SOUNDS = {      // 소리 종류: 서버의 mode, 고를 수 있는 길이(초, localai.py의 SOUNDS 안), 처음 길이
    song: { mode: 'music', hint: '어떤 노래를 만들까요? 가사는 알아서 써요', lengths: [30, 60, 120, 180, 240], usual: 60 },
    tune: { mode: 'music', hint: '어떤 연주곡을 만들까요?', lengths: [30, 60, 120, 180, 240], usual: 60 },
    sfx: { mode: 'sfx', hint: '어떤 소리를 만들까요? 예: 빗소리', lengths: [3, 5, 10, 30, 60], usual: 10 },
};
let status = { paired: true, pc: 'off' }, current = null, mode = 'chat', sound = 'song', ownWords = false, detail = 'fine', what = 'item', photos = [], docs = [], sending = false;
let statusTimer = null, talkTimer = null, ticket = 0;
const shown = new Map();     // 화면에 있는 말 {id: {el, key}} (바뀐 것만 다시 그림: 보던 영상이 끊기지 않게)

function fail(e) { $('error').textContent = e && e.message ? e.message : ''; }
const fileUrl = (m, name) => `/api/ai/file/${m.id}/${name}`;

// ---- 전원
function renderStatus() {
    const s = status, ai = window.aiPower.aiState(s);
    $('ai-summary').textContent = window.aiPower.summary(s);
    $('ai-dot').className = 'ai-dot ' + (s.problem ? 'is-bad' : window.aiPower.changing(s) ? 'is-busy' : ai === 'on' ? 'is-on' : '');
    const html = window.aiPower.buttons(s);
    if ($('ai-acts').innerHTML !== html) $('ai-acts').innerHTML = html;
    drawAway(s);
    drawBlender(s);
}
const drawAway = window.aiPower.awayBox($('ai-away'), next => { fail(); status = next; renderStatus(); }, fail);
const drawBlender = window.aiBlender.box($('ai-blender'), next => { fail(); status = next; renderStatus(); }, fail);
async function loadStatus() {
    clearTimeout(statusTimer);
    try {
        status = (await request({ action: 'status' })).status;
        renderStatus();
    } catch (e) {
        if (e.status === 401) { location.href = '/board/?next=/ai/'; return; }
        $('ai-summary').textContent = '상태를 확인하지 못했어요';
    }
    if (!document.hidden) statusTimer = setTimeout(loadStatus, window.aiPower.changing(status) ? 2000 : 6000);
}
$('ai-acts').addEventListener('click', async e => {
    const button = e.target.closest('[data-ai-act]');
    if (!button) return;
    button.disabled = true;
    fail();
    try {
        const next = await window.aiPower.act(button.dataset.aiAct, status);
        if (next) { status = next; renderStatus(); clearTimeout(statusTimer); statusTimer = setTimeout(loadStatus, 2000); }
    } catch (err) { fail(err); }
    button.disabled = false;
});

// ---- 대화 그리기
// 모델의 답: 글자를 모두 바꿔 넣은 뒤 코드·굵은 글씨·제목만 꾸밈
function pretty(text) {
    return esc(text).split(/```(?:[\w+-]*\n)?/).map((part, i) => i % 2 ? `<pre><code>${part.replace(/\n$/, '')}</code></pre>`
        : part.replace(/`([^`\n]+)`/g, '<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>')
            .replace(/^#{1,4} (.+)$/gm, '<b>$1</b>').replace(/^(\s*)[*-] /gm, '$1• ')).join('');
}
// 붙인 문서: 종류 딱지, 크기, AI가 어디까지 읽는지
const KINDS = { pdf: 'pdf', docx: 'doc', hwp: 'doc', hwpx: 'doc', xlsx: 'xls', xlsm: 'xls', xls: 'xls', csv: 'xls', tsv: 'xls', pptx: 'ppt' };
const kindHtml = d => `<i class="file-kind is-${KINDS[d.ext] || 'txt'}" aria-hidden="true">${esc(d.ext.slice(0, 4).toUpperCase())}</i>`;
const sizeText = n => n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024)).toLocaleString()}KB` : `${(n / 1024 / 1024).toFixed(1)}MB`;
const countText = d => !d.count ? '' : d.unit === '시트' ? `시트 ${d.count}개` : `${d.count}${d.unit}`;
// 긴 문서: how가 있으면 질문에 맞는 부분을 골라 읽은 것(보내기 전에는 아직 percent가 없음), 없으면 앞부분만 읽던 때의 기록
const readText = d => d.read.all ? '' : !d.read.percent ? '길어서 질문에 맞는 부분만 읽어요' : d.read.how ? `${d.read.how === 'ask' ? '질문에 맞는' : '앞부분과 군데군데'} ${d.read.percent}% 읽음` : d.read.upto && d.count ? `앞 ${d.read.upto}${d.unit}까지만 읽음` : `앞 ${d.read.percent}%만 읽음`;
const docInfo = d => [countText(d), sizeText(d.size), readText(d)].filter(Boolean).join(' · ');
const docHtml = (d, attr) => `<button type="button" class="file-card" ${attr} aria-label="${esc(d.name)} 열기">${kindHtml(d)}<span class="file-name"><b>${esc(d.name)}</b><small>${docInfo(d)}</small></span></button>`;

// 답 아래: 긴 문서에서 AI가 어디를 보고 답했는지
function readHtml(m) {
    const long = m.docs.filter(d => d.read && !d.read.all);
    if (!long.length || m.state === 'waiting') return '';
    const where = d => d.read.how === 'spread' ? '문서에서 꼭 집어 찾을 말이 없는 질문이라, 앞부분과 그 뒤 군데군데를 읽었어요'
        : d.read.parts.length ? d.read.parts.join('\n') + (d.read.more ? `\n외 ${d.read.more}곳` : '') : '질문과 같은 말이 나오는 부분을 읽었어요';
    return `<details class="msg-words"><summary>AI가 읽은 부분${long.length === 1 ? ` · 문서의 ${long[0].read.percent}%` : ''}</summary>${long.map(d =>
        esc((long.length > 1 ? `${d.name} · ${d.read.percent}%\n` : '') + where(d))).join('\n\n')}</details>`;
}
function messageHtml(m) {
    if (m.role === 'user') {
        const pics = m.files.map(f => `<img src="${fileUrl(m, f)}" alt="붙인 사진" loading="lazy">`).join('');
        const papers = m.docs.map(d => docHtml(d, `data-doc="${d.file}"`)).join('');
        return (papers ? `<div class="ai-files">${papers}</div>` : '') + (pics ? `<div class="msg-pics">${pics}</div>` : '') + esc(m.text);
    }
    let html = m.text && m.mode !== 'blender' ? `<div class="msg-text">${pretty(m.text)}</div>` : '';
    if (m.state === 'waiting') html += `<div class="msg-step"><span>${esc(m.step || '기다리는 중')}</span><button type="button" class="ai-act" data-cancel>취소</button></div>`;
    if (m.state === 'error') html += `<div class="msg-error">${esc(m.error || '하지 못했어요.')}</div>`;
    if (m.state === 'cancelled') html += '<div class="msg-step" style="--ai:var(--border-strong)">취소했어요</div>';
    html += readHtml(m);
    if (m.state === 'done' && m.made && ['dots', 'walk'].includes(m.made.kind)) return html + window.aiDots.html(m);
    if (m.state === 'done' && m.made && m.made.kind === 'parts') return html + partsHtml(m);
    if (m.made && m.files.includes('model.glb')) return html + modelHtml(m);
    const main = m.files.find(f => /^(image|video|sound)\./.test(f));
    if (m.made && main) {
        const url = fileUrl(m, main), poster = m.files.includes('preview.jpg') ? fileUrl(m, 'preview.jpg') : '';
        const alt = esc(m.made.prompt.slice(0, 200));
        const ext = main.split('.').pop();
        if (main.startsWith('sound')) {
            return html + `<div class="msg-made"><audio src="${url}" controls preload="metadata" aria-label="${alt}"></audio></div>
                ${m.made.lyrics ? `<details class="msg-words"><summary>가사</summary>${esc(m.made.lyrics)}</details>` : ''}
                <div class="msg-acts"><a class="ai-act" href="${url}" download="local-ai-${m.id}.${ext}">받기</a></div>`;
        }
        html += `<div class="msg-made">${main.startsWith('video')
            ? `<video src="${url}" ${poster ? `poster="${poster}"` : ''} controls loop playsinline preload="none" aria-label="${alt}"></video>`
            : `<a href="${url}" target="_blank" rel="noopener"><img src="${poster || url}" alt="${alt}" loading="lazy"></a>`}</div>
            <div class="msg-acts">${main.startsWith('image') ? '<button type="button" class="ai-act" data-reuse="image">이 그림 고치기</button><button type="button" class="ai-act" data-reuse="video">영상으로 만들기</button><button type="button" class="ai-act" data-reuse="model">3D로 만들기</button>' : ''}
            <a class="ai-act" href="${url}" download="local-ai-${m.id}.${ext}">받기</a></div>`;
    }
    return html;
}
// 3D 모델: 만든 그림, 네 방향에서 본 모습(누르면 돌려 보는 창), 받기
const SAVES = [['glb', 'GLB', '게임, 웹, 3D 보기'], ['blend', '블렌더 (.blend)', 'Blender에서 고치기'], ['stl', 'STL', '3D 프린트 · 가장 긴 쪽 10cm'], ['zip', '부품별 GLB (.zip)', '몸과 부품을 따로']];
const saveFile = ext => ext === 'zip' ? 'parts.zip' : 'model.' + ext;
const modelSizes = m => m.made.sizes || { glb: m.made.size, stl: m.made.faces && 84 + 50 * m.made.faces };      // 크기를 적지 않던 때의 결과도 있음
const modelSaves = m => `<div class="model-saves" hidden>${SAVES.filter(([ext]) => m.files.includes(saveFile(ext))).map(([ext, name, use]) =>
    `<a href="${fileUrl(m, saveFile(ext))}" download="local-ai-${m.id}.${ext}"><span><b>${name}</b><small>${ext === 'stl' && m.made.kind === 'blender' ? '3D 프린트 · 실제 크기' : use}</small></span><em>${modelSizes(m)[ext] ? sizeText(modelSizes(m)[ext]) : ''}</em></a>`).join('')}${
    m.files.filter(f => /^out\d+-/.test(f)).map(f => `<a href="${fileUrl(m, f)}" download="local-ai-${m.id}-${f}"><span><b>${esc(f.replace(/^out\d+-/, ''))}</b><small>코드가 따로 저장한 파일</small></span></a>`).join('')}</div>`;
const modelActs = m => `<button type="button" class="ai-act" data-save aria-expanded="false">받기</button>${
    m.files.includes('source.jpg') ? '<button type="button" class="ai-act" data-again>다시 만들기</button>' : ''}`;
function toggleSaves(button) {
    const box = button.closest('.msg, .ai-model-end').querySelector('.model-saves');
    box.hidden = !box.hidden;
    button.setAttribute('aria-expanded', String(!box.hidden));
    if (box.hidden) return;
    if (button.closest('dialog')) { box.scrollIntoView({ block: 'nearest' }); return; }
    const under = box.getBoundingClientRect().bottom + 10 - $('form').getBoundingClientRect().top;      // 아래에 붙어 있는 입력 칸에 가려지지 않게
    if (under > 0) window.scrollBy({ top: under });
}
const modelHtml = m => `${m.files.includes('source.jpg') ? `<div class="model-from"><a href="${fileUrl(m, 'source.jpg')}" target="_blank" rel="noopener"><img src="${fileUrl(m, 'source.jpg')}" alt="3D로 만든 그림" loading="lazy"></a>이 그림으로 만듦${m.made.tilt >= 1 ? ` · ${Math.round(m.made.tilt)}° 기울어진 것을 바로 세움` : ''}${m.made.repaint ? ' · 색을 다시 칠함' : m.made.repaint === false ? ' · 색은 다시 칠하지 못함' : ''}</div>` : ''}
    ${m.files.includes('views.jpg') ? `<div class="msg-made"><button type="button" class="model-views" data-turn aria-label="3D 모델 돌려 보기"><img src="${fileUrl(m, 'views.jpg')}" alt="${esc(m.made.prompt.slice(0, 200)) || '3D 모델'}을 앞, 왼쪽, 뒤, 오른쪽에서 본 모습" loading="lazy"><i>앞</i><i>왼쪽</i><i>뒤</i><i>오른쪽</i></button></div>` : ''}
    ${m.made.pieces && m.files.includes('part0.jpg') ? `<div class="part-strip">${['몸', ...m.made.pieces].map((name, i) => `<figure><img src="${fileUrl(m, `part${i}.jpg`)}" alt="" loading="lazy"><figcaption>${esc(name)}</figcaption></figure>`).join('')}</div>` : ''}
    <div class="msg-acts"><button type="button" class="ai-act is-main" data-turn>돌려 보기</button>${modelActs(m)}</div>${modelSaves(m)}`;
// 3D 부품 나누기: AI가 찾아 그린 부품을 확인하고 고르는 카드. 고른 것은 그대로 두고 다시 그리면 새 카드가 아래에 생김
const PLACES = { back: '등', waist_left: '허리 왼쪽', waist_right: '허리 오른쪽', waist_front: '허리 앞', right_hand: '오른손', left_hand: '왼손', head: '머리' };
const buildMinutes = (m, count) => Math.round((m.made.detail === 'fast' ? 3.5 : 4.5) + 1.3 * count + (m.made.repaint ? count + 1 : 0));
const partsHtml = m => {
    const found = m.made.parts;
    return `<div class="part-pick"><b>${found.length ? '따로 만들 부품을 확인해 주세요' : '따로 만들 부품을 찾지 못했어요'}</b>
        <p>${found.length ? '고르지 않은 것은 몸에 붙여 만들어요.' : '나누고 싶은 물건이 있으면 적어 주세요.'}</p>
        ${found.map((p, i) => `<label class="part-row"><input type="checkbox" data-part="${i + 1}" checked><img src="${fileUrl(m, `part${i + 1}.jpg`)}" alt="AI가 그린 ${esc(p.name)}"><span>${esc(p.name)}<small>${PLACES[p.place] || ''}</small></span></label>`).join('')}
        <div class="part-more"><input type="text" data-change maxlength="300" aria-label="고칠 점이나 빠진 부품" placeholder="${found.length ? '예: 배낭은 갈색 가죽으로' : '예: 허리의 도끼'}"><button type="button" class="ai-act" data-redraw>${found.length ? '다시 그리기' : '찾아 그리기'}</button></div>
        <div class="part-end">${found.length ? '<button type="button" class="ai-act is-main" data-build>만들기</button>' : ''}<button type="button" class="ai-act" data-whole>${found.length ? '나누지 않기' : '나누지 않고 만들기'}</button>
        ${found.length ? `<em>약 <span data-minutes>${buildMinutes(m, found.length)}</span>분</em>` : ''}</div></div>`;
};
async function partsAct(m, card, button) {
    const picks = [...card.querySelectorAll('[data-part]:checked')].map(x => Number(x.dataset.part));
    if (button.matches('[data-whole]')) { makeAgain(m, button); return; }
    if (button.matches('[data-build]') && !picks.length) { fail(new Error('따로 만들 부품을 하나는 골라 주세요. 나누지 않으려면 나누지 않기를 눌러 주세요.')); return; }
    button.disabled = true;
    fail();
    try { await sendNext(button.matches('[data-build]') ? { mode: 'model', text: '', from: m.id, picks } : { mode: 'parts', text: card.querySelector('[data-change]').value.trim(), from: m.id }); } catch (e) { fail(e); }
    button.disabled = false;
}
$('talk').addEventListener('change', e => {
    const card = e.target.closest('.part-pick'), m = card && current && current.messages.find(x => 'm' + x.id === card.closest('.msg').id);
    if (m && e.target.matches('[data-part]')) card.querySelector('[data-minutes]').textContent = buildMinutes(m, card.querySelectorAll('[data-part]:checked').length);
});
$('talk').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.isComposing && e.target.matches('[data-change]')) { e.preventDefault(); e.target.closest('.part-pick').querySelector('[data-redraw]').click(); }
});
function renderTalk() {
    const talk = $('talk'), list = current ? current.messages : [];
    const stick = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 160;
    if (!list.length) {
        shown.clear();
        talk.innerHTML = '<div class="ai-hello"><b>무엇을 할까요?</b>PC와 AI가 꺼져 있으면 알아서 켜고 시작해요.<br>대화에서 “눈 오는 한옥 마을 그려 줘”라고 말하거나<br>PDF·한글·엑셀 같은 문서를 붙이고 물어봐도 돼요.</div>';
        return;
    }
    if (!shown.size) talk.innerHTML = '';
    const rows = window.aiBlender.rows(list), nameOf = r => r.work ? 'work' + r.work : r.id;
    const ids = new Set(rows.map(nameOf));
    for (const [id, item] of shown) if (!ids.has(id)) { item.el.remove(); shown.delete(id); }
    let added = false;
    rows.forEach((r, i) => {
        const m = r.m, now = r.work && window.aiBlender.shown(list, r.work);
        const key = JSON.stringify(m ? [m.text, m.state, m.step, m.error, m.files] : [now && now.id, r.steps.map(s => [s.id, s.state, s.step, s.error])]);
        let item = shown.get(nameOf(r));
        if (!item) {
            item = { el: document.createElement('div') };
            item.el.className = `msg is-${m ? m.role : 'assistant'}`;
            shown.set(nameOf(r), item);
            added = true;
        }
        if (talk.children[i] !== item.el) talk.insertBefore(item.el, talk.children[i] || null);      // 새로 고친 작품은 카드가 그 자리로 내려옴
        if (item.key === key) return;
        item.key = key;
        item.el.id = 'm' + r.id;
        if (m) { item.el.innerHTML = messageHtml(m); return; }
        item.el.dataset.work = r.work;
        const line = item.el.querySelector('.work-steps'), left = line ? line.scrollLeft : 0;
        item.el.innerHTML = window.aiBlender.html(r, list, modelSaves);
        window.aiBlender.settle(item.el, left);
    });
    if (added || stick) window.scrollTo({ top: document.documentElement.scrollHeight });
    window.aiDots.refresh();
}
async function openThread(id, focus) {
    const mine = ++ticket;
    clearTimeout(talkTimer);
    try {
        const got = (await request({ action: 'thread', id })).thread;
        if (mine !== ticket) return;
        if (!current || current.id !== got.id) { shown.clear(); $('talk').innerHTML = ''; }
        current = got;
        if (focus) focus = window.aiBlender.focus(got.messages, focus);
        renderTalk();
        if (focus && $('m' + focus)) $('m' + focus).scrollIntoView({ block: 'center' });
        if (got.messages.some(m => m.state === 'waiting') && !document.hidden) talkTimer = setTimeout(() => openThread(id), 800);
        else loadStatus();
    } catch (e) {
        if (mine !== ticket) return;
        if (e.status) { fail(e); if (e.status === 400) newThread(); } else talkTimer = setTimeout(() => openThread(id), 3000);
    }
}
function newThread() {
    ticket++;
    clearTimeout(talkTimer);
    current = null;
    renderTalk();
}
$('talk').addEventListener('click', async e => {
    const el = e.target.closest('.msg');
    const work = el && current && Number(el.dataset.work);
    const m = work ? window.aiBlender.shown(current.messages, work) : el && current && current.messages.find(x => 'm' + x.id === el.id);
    const stop = e.target.closest('[data-cancel]'), step = e.target.closest('[data-step]');
    if (stop) {
        stop.disabled = true;
        request({ action: 'cancel', id: Number(stop.dataset.cancel) || m.id }).catch(fail);
    }
    if (step) {                                            // 작품의 그때 모습. 누른 단추가 새로 그려지므로 다시 고름
        window.aiBlender.pick(current.messages, work, Number(step.dataset.step));
        renderTalk();
        el.querySelector(`[data-step="${step.dataset.step}"]`).focus({ preventScroll: true });
    }
    if (e.target.closest('[data-code]')) { fail(); window.aiBlender.openCode(current.messages, work, fail); }
    if (!m) return;
    const paper = e.target.closest('[data-doc]');
    if (paper) {
        const d = m.docs.find(x => x.file === paper.dataset.doc);
        try {
            const res = await fetch(fileUrl(m, d.file + '.txt'), { credentials: 'same-origin' });
            if (!res.ok) throw new Error('문서를 불러오지 못했어요.');
            openDoc(d, await res.text(), fileUrl(m, d.file + '.bin'));
        } catch (err) { fail(err); }
    }
    const dotPick = e.target.closest('[data-dot]'), moreDots = e.target.closest('[data-more]');
    if (dotPick) window.aiDots.open(m, Number(dotPick.dataset.dot));
    if (e.target.closest('[data-walk]')) window.aiDots.open(m, null, 'walk');
    if (moreDots) {
        moreDots.disabled = true;
        try { fail(); await sendNext(await window.aiDots.more(m)); } catch (err) { fail(err); }
        moreDots.disabled = false;
    }
    const partButton = e.target.closest('[data-build], [data-redraw], [data-whole]');
    if (partButton) partsAct(m, partButton.closest('.part-pick'), partButton);
    if (e.target.closest('[data-turn]')) openModel(m);
    if (e.target.closest('[data-save]')) toggleSaves(e.target.closest('[data-save]'));
    if (e.target.closest('[data-again]')) makeAgain(m, e.target.closest('[data-again]'));
    const reuse = e.target.closest('[data-reuse]');
    if (reuse) {
        try {
            const name = m.files.includes('preview.jpg') ? 'preview.jpg' : m.files.find(f => f.startsWith('image.'));
            const res = await fetch(fileUrl(m, name), { credentials: 'same-origin' });
            if (!res.ok) throw new Error('그림을 불러오지 못했어요.');
            setMode(reuse.dataset.reuse);
            photos = [];
            await addPhoto(await res.blob());
            $(mode === 'model' ? 'send' : 'text').focus();
        } catch (err) { fail(err); }
    }
});

// ---- 말하기
function setMode(next) {
    mode = next;
    if (mode === 'sound') photos = [];
    document.querySelectorAll('[data-mode]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)));
    showComposer();
}
function showComposer() {
    const edit = mode === 'image' && photos.length;
    $('text').placeholder = edit ? '사진을 어떻게 고칠까요?' : mode === 'video' && photos.length ? '사진이 어떻게 움직일까요? (몇 분 걸려요)' : HINTS[mode];
    if (mode === 'dots') $('text').placeholder = photos.length ? '덧붙일 말 (없어도 돼요)' : DOT_HINTS[what];
    if (mode === 'sound') $('text').placeholder = ownWords && sound === 'song' ? '어떤 분위기의 노래로 부를까요?' : SOUNDS[sound].hint;
    $('shape-box').hidden = !['image', 'video'].includes(mode) || !!photos.length;
    $('detail-box').hidden = mode !== 'model';
    $('detail-box').classList.toggle('is-split', $('split').checked);      // 나눠 만들면 적힌 시간이 맞지 않아 숨김 (시간은 부품을 확인할 때)
    document.querySelectorAll('[data-detail] [data-time]').forEach(x => { x.textContent = Number(x.dataset.time) + ($('repaint').checked ? 2 : 0); });
    $('dots-box').hidden = mode !== 'dots';
    // 3D는 붙인 사진 그대로 만듦: 적던 글은 두었다가 사진을 빼거나 다른 것을 고르면 다시 보임
    $('text').hidden = mode === 'model' && !!photos.length;
    $('text-note').hidden = !$('text').hidden;
    $('text-note').textContent = $('split').checked ? '이 사진에서 나눌 부품을 찾아요' : '이 사진을 그대로 3D로 만들어요';
    $('sound-box').hidden = mode !== 'sound';
    $('attach').hidden = mode === 'sound';
    $('words-btn').hidden = mode !== 'sound' || sound !== 'song';
    $('words').hidden = $('words-btn').hidden || !ownWords;
    $('words-btn').textContent = ownWords ? '가사 알아서 쓰기' : '가사 직접 쓰기';
    $('words-btn').setAttribute('aria-expanded', String(ownWords));
    // 문서는 대화에만 (다른 것을 골라도 버리지 않고 두었다가 대화로 돌아오면 다시 보임).
    // 대화에서는 고를 수 있는 종류를 정해 두지 않음: 한글 문서는 휴대폰이 모르는 종류라 회색으로 막힘
    $('file').accept = mode === 'chat' ? '' : 'image/*';
    $('attach').title = $('file').ariaLabel = mode === 'chat' ? '파일 붙이기' : '사진 붙이기';
    $('docs').hidden = mode !== 'chat' || !docs.length;
    $('docs').innerHTML = docs.map((d, i) => `<span class="file-chip">${d.id ? docHtml(d, `data-show="${i}"`)
        : `<span class="file-card is-busy">${kindHtml(d)}<span class="file-name"><b>${esc(d.name)}</b><small>읽는 중</small></span></span>`}<button type="button" class="file-drop" data-undoc="${i}" aria-label="${esc(d.name)} 빼기">×</button></span>`).join('');
    $('photos').hidden = !photos.length;
    $('photos').innerHTML = photos.map((p, i) => `<span class="ai-photo"><img src="${p}" alt="붙인 사진 ${i + 1}"><button type="button" data-drop="${i}" aria-label="사진 ${i + 1} 빼기">×</button></span>`).join('');
}
document.querySelector('.ai-modes').addEventListener('click', e => { const b = e.target.closest('[data-mode]'); if (b) setMode(b.dataset.mode); });
$('photos').addEventListener('click', e => { const b = e.target.closest('[data-drop]'); if (b) { photos.splice(Number(b.dataset.drop), 1); showComposer(); } });

function setSound(next) {
    sound = next;
    document.querySelectorAll('[data-sound]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.sound === sound)));
    const { lengths, usual } = SOUNDS[sound];
    $('seconds').innerHTML = lengths.map(s => `<option value="${s}" ${s === usual ? 'selected' : ''}>${s < 60 ? s + '초' : s / 60 + '분'}</option>`).join('');
    showComposer();
}
$('sound-box').addEventListener('click', e => { const b = e.target.closest('[data-sound]'); if (b) setSound(b.dataset.sound); });
$('detail-box').addEventListener('click', e => {
    const b = e.target.closest('[data-detail]');
    if (!b) return;
    detail = b.dataset.detail;
    document.querySelectorAll('[data-detail]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
});
$('split').addEventListener('change', showComposer);
$('repaint').addEventListener('change', showComposer);
$('dots-box').addEventListener('click', e => {
    const b = e.target.closest('[data-what]');
    if (!b) return;
    what = b.dataset.what;
    document.querySelectorAll('[data-what]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    showComposer();
});
// 도트 창과 '네 장 더', 3D 부품 확인이 맡기는 일 (입력 칸의 글과 사진은 건드리지 않음)
async function sendNext(body) {
    if (sending) throw new Error('앞의 부탁을 보내는 중이에요. 잠시 뒤에 다시 눌러 주세요.');
    sending = true;
    try {
        await openThread((await request({ action: 'send', thread_id: current ? current.id : null, ...body })).thread_id);
        loadStatus();
    } finally { sending = false; }
}
window.aiDots.start({ messages: () => current ? current.messages : [], send: sendNext, cancel: id => request({ action: 'cancel', id }).catch(fail) });
$('words-btn').addEventListener('click', () => { ownWords = !ownWords; showComposer(); if (ownWords) $('words').focus(); });

// 사진은 긴 쪽 1536까지 줄인 JPEG로
async function addPhoto(blob) {
    if (mode === 'sound') throw new Error('소리를 만들 때는 사진을 붙일 수 없어요.');
    if (['model', 'dots'].includes(mode) && photos.length) throw new Error(`${mode === 'model' ? '3D는' : '도트는'} 사진 한 장으로 만들어요.`);
    if (photos.length >= MAX_PHOTOS) throw new Error(`사진은 ${MAX_PHOTOS}장까지 붙일 수 있어요.`);
    let bitmap;
    try { bitmap = await createImageBitmap(blob); } catch (e) { throw new Error('이 사진은 읽을 수 없어요. JPG나 PNG로 붙여 주세요.'); }
    const scale = Math.min(1, PHOTO_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const pen = canvas.getContext('2d');
    pen.fillStyle = '#FFFFFF';
    pen.fillRect(0, 0, canvas.width, canvas.height);
    pen.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    photos.push(canvas.toDataURL('image/jpeg', 0.86));
    showComposer();
}
// 문서는 고르자마자 올려 글자를 꺼냄: 읽지 못하는 문서면 보내기 전에 알려 줌
async function addDoc(file) {
    if (docs.length >= MAX_DOCS) throw new Error(`문서는 ${MAX_DOCS}개까지 붙일 수 있어요.`);
    if (file.size > MAX_DOC_MB * 1024 * 1024) throw new Error(`문서는 한 개에 ${MAX_DOC_MB}MB까지 붙일 수 있어요.`);
    const doc = { name: file.name, ext: (/\.([^.]+)$/.exec(file.name) || ['', ''])[1].toLowerCase() };
    docs.push(doc);
    showComposer();
    try {
        const res = await fetch('/api/ai/upload', { method: 'POST', credentials: 'same-origin', headers: { 'X-Name': encodeURIComponent(file.name), 'Content-Type': 'application/octet-stream' }, body: file });
        const got = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error((got.message || '문서를 올리지 못했어요.').replace(/^❌\s*/, ''));
        Object.assign(doc, got.doc);
    } catch (e) {
        docs = docs.filter(d => d !== doc);
        throw e instanceof TypeError ? new Error('문서를 올리지 못했어요. 인터넷 연결을 확인해 주세요.') : e;
    } finally { showComposer(); }
}
const isPhoto = f => f.type.startsWith('image/') && f.type !== 'image/svg+xml';
async function addFiles(files) {
    fail();
    try {
        for (const f of files) {
            if (isPhoto(f)) await addPhoto(f);
            else if (mode === 'chat') await addDoc(f);
            else throw new Error('문서는 대화에만 붙일 수 있어요.');
        }
    } catch (e) { fail(e); }
}
$('file').addEventListener('change', e => { const files = [...e.target.files]; e.target.value = ''; addFiles(files); });
$('text').addEventListener('paste', e => {
    // 워드·엑셀에서 복사한 글에는 그 모습의 그림도 함께 들어 있음: 글이 있으면 글로 붙임
    const files = [...(e.clipboardData ? e.clipboardData.files : [])];
    if (files.length && !e.clipboardData.getData('text/plain')) { e.preventDefault(); addFiles(files); }
});
$('docs').addEventListener('click', e => {
    const drop = e.target.closest('[data-undoc]'), show = e.target.closest('[data-show]');
    if (drop) { docs.splice(Number(drop.dataset.undoc), 1); showComposer(); }
    if (show) { const d = docs[Number(show.dataset.show)]; openDoc(d, d.text); }
});

// 문서 열기: 꺼낸 글. '[3쪽]'·'[시트: 이름]'·'[제목2: 이름]' 줄은 작은 제목으로, 탭이 있는 줄은 표로
function openDoc(d, text, url) {
    $('doc-kind').outerHTML = kindHtml(d).replace('<i ', '<i id="doc-kind" ');
    $('doc-name').textContent = d.name;
    $('doc-info').textContent = [d.read.all ? 'AI가 읽는 글' : '문서의 글', countText(d), readText(d)].filter(Boolean).join(' · ');
    $('doc-save').hidden = !url;
    if (url) { $('doc-save').href = url; $('doc-save').download = d.name; }
    const body = $('doc-body'), rows = [];
    body.textContent = '';
    const add = (tag, value) => { const el = document.createElement(tag); el.textContent = value; body.appendChild(el); return el; };
    const flush = () => {
        if (!rows.length) return;
        const table = add('div', '');
        table.className = 'ai-doc-table';
        table.appendChild(document.createElement('table')).append(...rows.splice(0).map(line => {
            const tr = document.createElement('tr');
            tr.append(...line.split('\t').map(cell => { const td = document.createElement('td'); td.textContent = cell; return td; }));
            return tr;
        }));
    };
    let words = [];
    const speak = () => { const said = words.join('\n').replace(/^\n+|\n+$/g, ''); if (said) add('p', said); words = []; };
    text.split('\n').forEach(line => {
        const mark = /^\[(\d+(?:쪽|장)|시트: .*|제목\d: .*)\]$/.exec(line);
        if (mark || !line.includes('\t')) flush();
        if (mark) { speak(); add('h3', mark[1].replace(/^(시트|제목\d): /, '')); }
        else if (line.includes('\t')) { speak(); rows.push(line); }
        else words.push(line);
    });
    flush();
    speak();
    if (d.cut) add('h3', '문서가 아주 길어 여기까지만 보관했어요');
    $('doc').showModal();
    body.scrollTop = 0;
}
$('doc-close').addEventListener('click', () => $('doc').close());
$('doc').addEventListener('click', e => { if (e.target === $('doc')) $('doc').close(); });      // 바깥을 누름

// 3D 모델 돌려 보기: 창을 열 때 보는 코드와 가벼운 모델(light.glb, 약 5MB)을 받음
let viewer = null, viewing = null;      // 띄운 모델, 지금 연 창 {m, stop(받기 그만두기)}
const faces = n => n >= 10000 ? `${Math.round(n / 10000)}만 면` : `${n}면`;
const tip = text => { $('model-tip').textContent = text; };
async function openModel(m) {
    const mine = viewing = { m, stop: new AbortController() };
    $('model-info').textContent = [m.made.faces && `약 ${faces(m.made.faces)}`, modelSizes(m).glb && `GLB ${sizeText(modelSizes(m).glb)}`].filter(Boolean).join(' · ');
    $('model-acts').innerHTML = modelActs(m);
    $('model-saves').innerHTML = modelSaves(m);
    $('model-stage').ariaLabel = `3D 모델: ${m.made.prompt.slice(0, 200) || '사진으로 만든 것'}`;
    document.querySelectorAll('[data-look]').forEach(b => { b.disabled = true; b.setAttribute('aria-pressed', String(b.dataset.look === 'color')); });
    tip('불러오는 중');
    $('model').showModal();
    try {
        const { show } = await import('/ai-model.js');
        const got = await show($('model-stage'), fileUrl(m, 'light.glb'), part => { if (viewing === mine) tip(part < 1 ? `불러오는 중 ${Math.round(part * 100)}%` : '펼치는 중'); }, mine.stop.signal);
        if (viewing !== mine) { if (got) got.close(); return; }
        viewer = got;
        document.querySelectorAll('[data-look]').forEach(b => { b.disabled = false; });
        tip(window.matchMedia('(pointer: fine)').matches ? '끌어서 돌리고 휠로 확대해요' : '끌어서 돌리고 두 손가락으로 확대해요');
    } catch (e) { if (viewing === mine) tip(e instanceof TypeError || !e.message ? '3D 모델을 불러오지 못했어요.' : e.message); }
}
$('model').addEventListener('close', () => {
    if (viewing) viewing.stop.abort();
    if (viewer) viewer.close();
    viewer = viewing = null;
});
$('model-close').addEventListener('click', () => $('model').close());
$('model').addEventListener('click', e => { if (e.target === $('model')) $('model').close(); });
$('model-stage').addEventListener('pointerdown', () => { if (viewer) tip(''); });
$('model-look').addEventListener('click', e => {
    const b = e.target.closest('[data-look]');
    if (!b || !viewer) return;
    viewer.look(b.dataset.look);
    document.querySelectorAll('[data-look]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
});
$('model-acts').addEventListener('click', e => {
    if (e.target.closest('[data-save]')) toggleSaves(e.target.closest('[data-save]'));
    const b = e.target.closest('[data-again]');
    if (!b || !viewing) return;
    const m = viewing.m;
    $('model').close();
    makeAgain(m, b);
});
// 같은 그림으로(나눠 만든 것은 같은 부품으로) 새로 만듦 (무작위 값이 달라 모양이 조금씩 다르게 나옴). 바로 세우기는 처음이나 지금 껐으면 끄고, 색 다시 칠하기는 처음이나 지금 켰으면 켬
async function makeAgain(m, button) {
    if (sending) return;
    if (m.made.pieces) {
        button.disabled = true;
        fail();
        try { await sendNext({ mode: 'model', text: '', from: m.made.from, picks: m.made.picks }); } catch (e) { fail(e); }
        button.disabled = false;
        return;
    }
    sending = button.disabled = true;
    fail();
    try {
        const res = await fetch(fileUrl(m, 'source.jpg'), { credentials: 'same-origin' });
        if (!res.ok) throw new Error('그림을 불러오지 못했어요.');
        const blob = await res.blob();
        const picture = await new Promise((done, bad) => { const r = new FileReader(); r.onload = () => done(r.result.split(',')[1]); r.onerror = bad; r.readAsDataURL(blob); });
        await openThread((await request({ action: 'send', mode: 'model', text: '', thread_id: current ? current.id : null, pictures: [picture], detail: m.made.detail,
                                            upright: m.made.upright !== false && $('upright').checked, repaint: 'repaint' in m.made || $('repaint').checked })).thread_id);
        loadStatus();
    } catch (e) { fail(e); }
    sending = button.disabled = false;
}
function grow() { const t = $('text'); t.style.height = 'auto'; t.style.height = t.scrollHeight + 'px'; }
$('text').addEventListener('input', grow);
// 넓은 화면(키보드)에서는 Enter로 보내고 Shift+Enter로 줄바꿈. 한글 조합 중 Enter는 보내지 않음
$('text').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && window.matchMedia('(pointer: fine)').matches) { e.preventDefault(); $('form').requestSubmit(); }
});
$('form').addEventListener('submit', async e => {
    e.preventDefault();
    const fromPhoto = mode === 'model' && photos.length > 0, text = fromPhoto ? '' : $('text').value.trim();
    if (sending) return;
    if (fromPhoto && photos.length > 1) { fail(new Error('3D는 사진 한 장으로 만들어요. 한 장만 남겨 주세요.')); return; }
    if (mode === 'dots' && photos.length > 1) { fail(new Error('도트는 사진 한 장으로 만들어요. 한 장만 남겨 주세요.')); return; }
    if (!text && !fromPhoto && !(mode === 'dots' && photos.length)) { fail(new Error(['model', 'dots'].includes(mode) ? '무엇을 만들지 적거나 사진을 붙여 주세요.' : '할 말을 적어 주세요.')); $('text').focus(); return; }
    const isSong = mode === 'sound' && sound === 'song', words = isSong && ownWords ? $('words').value.trim() : null;
    if (mode === 'chat' && docs.some(d => !d.id)) { fail(new Error('문서를 아직 읽는 중이에요. 잠시 뒤에 보내 주세요.')); return; }
    if (words === '') { fail(new Error('가사를 적어 주세요.')); $('words').focus(); return; }
    const making = mode === 'sound' ? { mode: SOUNDS[sound].mode, seconds: Number($('seconds').value), lyrics: sound === 'tune' ? '' : words } : mode === 'dots' ? { mode, what } : { mode: mode === 'model' && $('split').checked ? 'parts' : mode };
    sending = $('send').disabled = true;
    fail();
    try {
        const got = await request({ action: 'send', ...making, text, thread_id: current ? current.id : null, pictures: photos.map(p => p.split(',')[1]),
                                    docs: mode === 'chat' ? docs.map(d => d.id) : [],
                                    shape: ['image', 'video'].includes(mode) ? $('shape').value : null, detail: mode === 'model' ? detail : null, upright: $('upright').checked, repaint: $('repaint').checked });
        if (!fromPhoto) $('text').value = '';
        $('words').value = '';
        photos = [];
        if (mode === 'chat') docs = [];
        grow();
        showComposer();
        await openThread(got.thread_id);
        loadStatus();
    } catch (err) { fail(err); }
    sending = $('send').disabled = false;
});

// ---- 지난 대화 · Claude 연결
function toggle(button, box, load) {
    const open = $(box).hidden;
    [['list-btn', 'list'], ['claude-btn', 'claude']].forEach(([b, x]) => { $(x).hidden = x !== box || !open; $(b).setAttribute('aria-expanded', String(x === box && open)); });
    if (open) load().catch(fail);
}
const day = t => t.slice(0, 10) === new Date().toLocaleDateString('sv') ? t.slice(11, 16) : `${Number(t.slice(5, 7))}월 ${Number(t.slice(8, 10))}일`;
async function loadList() {
    const list = (await request({ action: 'threads' })).threads;
    $('list').innerHTML = list.map(t => `<div class="ai-item ${current && current.id === t.id ? 'is-current' : ''}">
        <button type="button" class="ai-open" data-open="${t.id}"><b>${esc(t.title)}</b><small>${t.busy ? '하는 중' : day(t.updated_at)}</small></button>
        <button type="button" class="ai-del" data-del="${t.id}" aria-label="${esc(t.title)} 지우기">지우기</button></div>`).join('') || '<p class="ai-none">아직 나눈 대화가 없어요.</p>';
}
$('list-btn').addEventListener('click', () => toggle('list-btn', 'list', loadList));
$('list').addEventListener('click', async e => {
    const open = e.target.closest('[data-open]'), del = e.target.closest('[data-del]');
    fail();
    if (open) { toggle('list-btn', 'list'); openThread(Number(open.dataset.open)); }
    if (del && window.confirm('이 대화와 만든 그림·영상·소리·3D·도트, 붙인 문서를 지울까요? 되돌릴 수 없어요.')) {
        try {
            await request({ action: 'delete', id: Number(del.dataset.del) });
            if (current && current.id === Number(del.dataset.del)) newThread();
            await loadList();
        } catch (err) { fail(err); }
    }
});
$('new-btn').addEventListener('click', () => { newThread(); $('text').focus(); });

function renderLinks(links) {
    $('links').innerHTML = links.map(l => `<div class="ai-link"><span>${esc(l.name)}<small>${esc(l.host)} · 마지막 사용 ${day(l.last_used)}</small></span>
        <button type="button" class="ai-act" data-unlink="${l.id}">연결 끊기</button></div>`).join('') || '<p class="ai-none" style="margin-left:0">아직 없어요.</p>';
}
async function loadLinks() {
    const got = await request({ action: 'links' });
    $('claude-url').textContent = got.url;
    renderLinks(got.links);
}
$('claude-btn').addEventListener('click', () => toggle('claude-btn', 'claude', loadLinks));
$('copy-btn').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText($('claude-url').textContent); window.siteNav.toast('주소를 복사했어요'); }
    catch (e) { getSelection().selectAllChildren($('claude-url')); }
});
$('links').addEventListener('click', async e => {
    const b = e.target.closest('[data-unlink]');
    if (!b || !window.confirm('이 Claude의 연결을 끊을까요?')) return;
    try { renderLinks((await request({ action: 'unlink', id: Number(b.dataset.unlink) })).links); } catch (err) { fail(err); }
});

// ---- 시작: Claude가 알려 준 주소(#m번호)면 그 결과로, 아니면 새 대화
async function openHash() {
    const found = /^#m(\d{1,12})$/.exec(location.hash);
    if (!found) return false;
    try {
        const id = Number(found[1]);
        await openThread((await request({ action: 'locate', id })).thread_id, id);
        return true;
    } catch (e) { fail(e); return false; }
}
document.addEventListener('visibilitychange', () => {
    if (document.hidden) return;
    loadStatus();
    if (current && current.messages.some(m => m.state === 'waiting')) openThread(current.id);
});
window.addEventListener('hashchange', openHash);
window.aiBlender.start(fail);
renderTalk();
setSound(sound);
loadStatus();
openHash();
