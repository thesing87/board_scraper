// 로컬 AI 화면 (/ai/): 전원, 대화·그림·영상·소리 맡기기, 지난 대화, Claude 연결. 서버는 localai.py·claude_link.py (/api/ai)
'use strict';

const $ = id => document.getElementById(id);
const { request, esc } = window.aiPower;
const MAX_PHOTOS = 3, PHOTO_SIDE = 1536;
const HINTS = { chat: '로컬 AI에게 말하기', image: '어떤 그림을 만들까요?', video: '어떤 영상을 만들까요? (몇 분 걸려요)' };
const SOUNDS = {      // 소리 종류: 서버의 mode, 고를 수 있는 길이(초, localai.py의 SOUNDS 안), 처음 길이
    song: { mode: 'music', hint: '어떤 노래를 만들까요? 가사는 알아서 써요', lengths: [30, 60, 120, 180, 240], usual: 60 },
    tune: { mode: 'music', hint: '어떤 연주곡을 만들까요?', lengths: [30, 60, 120, 180, 240], usual: 60 },
    sfx: { mode: 'sfx', hint: '어떤 소리를 만들까요? 예: 빗소리', lengths: [3, 5, 10, 30, 60], usual: 10 },
};
let status = { paired: true, pc: 'off' }, current = null, mode = 'chat', sound = 'song', ownWords = false, photos = [], sending = false;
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
}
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
function messageHtml(m) {
    if (m.role === 'user') {
        const pics = m.files.map(f => `<img src="${fileUrl(m, f)}" alt="붙인 사진" loading="lazy">`).join('');
        return (pics ? `<div class="msg-pics">${pics}</div>` : '') + esc(m.text);
    }
    let html = m.text ? `<div class="msg-text">${pretty(m.text)}</div>` : '';
    if (m.state === 'waiting') html += `<div class="msg-step"><span>${esc(m.step || '기다리는 중')}</span><button type="button" class="ai-act" data-cancel>취소</button></div>`;
    if (m.state === 'error') html += `<div class="msg-error">${esc(m.error || '하지 못했어요.')}</div>`;
    if (m.state === 'cancelled') html += '<div class="msg-step" style="--ai:var(--border-strong)">취소했어요</div>';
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
            <div class="msg-acts">${main.startsWith('image') ? '<button type="button" class="ai-act" data-reuse="image">이 그림 고치기</button><button type="button" class="ai-act" data-reuse="video">영상으로 만들기</button>' : ''}
            <a class="ai-act" href="${url}" download="local-ai-${m.id}.${ext}">받기</a></div>`;
    }
    return html;
}
function renderTalk() {
    const talk = $('talk'), list = current ? current.messages : [];
    const stick = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 160;
    if (!list.length) {
        shown.clear();
        talk.innerHTML = '<div class="ai-hello"><b>무엇을 할까요?</b>PC와 AI가 꺼져 있으면 알아서 켜고 시작해요.<br>대화에서 “눈 오는 한옥 마을 그려 줘”라고 말해도 돼요.</div>';
        return;
    }
    if (!shown.size) talk.innerHTML = '';
    const ids = new Set(list.map(m => m.id));
    for (const [id, item] of shown) if (!ids.has(id)) { item.el.remove(); shown.delete(id); }
    let added = false;
    list.forEach(m => {
        const key = JSON.stringify([m.text, m.state, m.step, m.error, m.files]);
        let item = shown.get(m.id);
        if (item && item.key === key) return;
        if (!item) {
            item = { el: document.createElement('div') };
            item.el.className = `msg is-${m.role}`;
            item.el.id = 'm' + m.id;
            talk.appendChild(item.el);
            shown.set(m.id, item);
            added = true;
        }
        item.key = key;
        item.el.innerHTML = messageHtml(m);
    });
    if (added || stick) window.scrollTo({ top: document.documentElement.scrollHeight });
}
async function openThread(id, focus) {
    const mine = ++ticket;
    clearTimeout(talkTimer);
    try {
        const got = (await request({ action: 'thread', id })).thread;
        if (mine !== ticket) return;
        if (!current || current.id !== got.id) { shown.clear(); $('talk').innerHTML = ''; }
        current = got;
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
    const m = el && current && current.messages.find(x => 'm' + x.id === el.id);
    if (!m) return;
    if (e.target.closest('[data-cancel]')) {
        e.target.closest('[data-cancel]').disabled = true;
        request({ action: 'cancel', id: m.id }).catch(fail);
    }
    const reuse = e.target.closest('[data-reuse]');
    if (reuse) {
        try {
            const name = m.files.includes('preview.jpg') ? 'preview.jpg' : m.files.find(f => f.startsWith('image.'));
            const res = await fetch(fileUrl(m, name), { credentials: 'same-origin' });
            if (!res.ok) throw new Error('그림을 불러오지 못했어요.');
            setMode(reuse.dataset.reuse);
            photos = [];
            await addPhoto(await res.blob());
            $('text').focus();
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
    if (mode === 'sound') $('text').placeholder = ownWords && sound === 'song' ? '어떤 분위기의 노래로 부를까요?' : SOUNDS[sound].hint;
    $('shape-box').hidden = mode === 'chat' || mode === 'sound' || !!photos.length;
    $('sound-box').hidden = mode !== 'sound';
    $('attach').hidden = mode === 'sound';
    $('words-btn').hidden = mode !== 'sound' || sound !== 'song';
    $('words').hidden = $('words-btn').hidden || !ownWords;
    $('words-btn').textContent = ownWords ? '가사 알아서 쓰기' : '가사 직접 쓰기';
    $('words-btn').setAttribute('aria-expanded', String(ownWords));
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
$('words-btn').addEventListener('click', () => { ownWords = !ownWords; showComposer(); if (ownWords) $('words').focus(); });

// 사진은 긴 쪽 1536까지 줄인 JPEG로
async function addPhoto(blob) {
    if (mode === 'sound') throw new Error('소리를 만들 때는 사진을 붙일 수 없어요.');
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
async function addPhotos(files) {
    fail();
    try { for (const f of files) await addPhoto(f); } catch (e) { fail(e); }
}
$('file').addEventListener('change', async e => { await addPhotos([...e.target.files]); e.target.value = ''; });
$('text').addEventListener('paste', e => {
    const files = [...(e.clipboardData ? e.clipboardData.files : [])].filter(f => f.type.startsWith('image/'));
    if (files.length) { e.preventDefault(); addPhotos(files); }
});
function grow() { const t = $('text'); t.style.height = 'auto'; t.style.height = t.scrollHeight + 'px'; }
$('text').addEventListener('input', grow);
// 넓은 화면(키보드)에서는 Enter로 보내고 Shift+Enter로 줄바꿈. 한글 조합 중 Enter는 보내지 않음
$('text').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && window.matchMedia('(pointer: fine)').matches) { e.preventDefault(); $('form').requestSubmit(); }
});
$('form').addEventListener('submit', async e => {
    e.preventDefault();
    const text = $('text').value.trim();
    if (sending) return;
    if (!text) { fail(new Error('할 말을 적어 주세요.')); $('text').focus(); return; }
    const isSong = mode === 'sound' && sound === 'song', words = isSong && ownWords ? $('words').value.trim() : null;
    if (words === '') { fail(new Error('가사를 적어 주세요.')); $('words').focus(); return; }
    const making = mode === 'sound' ? { mode: SOUNDS[sound].mode, seconds: Number($('seconds').value), lyrics: sound === 'tune' ? '' : words } : { mode };
    sending = $('send').disabled = true;
    fail();
    try {
        const got = await request({ action: 'send', ...making, text, thread_id: current ? current.id : null, pictures: photos.map(p => p.split(',')[1]),
                                    shape: mode === 'chat' || mode === 'sound' ? null : $('shape').value });
        $('text').value = $('words').value = '';
        photos = [];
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
    if (del && window.confirm('이 대화와 만든 그림·영상·소리를 지울까요? 되돌릴 수 없어요.')) {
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
renderTalk();
setSound(sound);
loadStatus();
openHash();
