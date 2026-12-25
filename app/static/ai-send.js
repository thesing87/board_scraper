// Claude에게 파일 보내기 (/ai/send/{주소}, claude_files.py): 사진과 문서, 3D 파일을 모아 하나씩 올리고(PUT), 다 올리면 닫음(POST)
const $ = id => document.getElementById(id);
const MAX = { photo: 3, doc: 3, model: 3 }, WORDS = { photo: '사진은 3장', doc: '문서는 3개', model: '3D 파일은 3개' }, MODEL = /\.(blend|glb|fbx|obj|stl)$/i, MAX_MB = { doc: 20, model: 90 }, PHOTO_SIDE = 1536;       // claude_files.py·localai.py와 같게. 사진은 ai.js처럼 줄여서 보냄
const start = JSON.parse($('send').dataset.state), address = location.pathname.replace(/\/+$/, ''), closing = Date.now() + start.left * 1000;
const items = start.files.map(f => ({ ...f, state: 'sent' }));          // {kind: photo|doc|model, name, size, body, thumb, state: ready|busy|sent|bad, note}
let sending = false, adding = 0, ended = false;

const sizeText = n => n >= 1024 * 1024 ? (n / 1024 / 1024).toFixed(1) + 'MB' : Math.max(1, Math.round(n / 1024)) + 'KB';
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
const wrong = text => { $('wrong').textContent = text || ''; };
const CROSS = 'M6 6l12 12M18 6L6 18', CHECK = 'M4 12.5l5 5L20 6.5';
function icon(path, size) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), line = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    Object.entries({ width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2, 'stroke-linecap': 'round', 'aria-hidden': 'true' }).forEach(([k, v]) => svg.setAttribute(k, v));
    line.setAttribute('d', path);
    svg.appendChild(line);
    return svg;
}

function finish(title, text, good) {
    ended = true;
    $('pick').hidden = true;
    $('end').hidden = false;
    $('end').replaceChildren(...(good ? [icon(CHECK, 40)] : []), el('h1', '', title), el('p', 'note', text));
}
const sent = n => finish(n ? `${n}개를 보냈어요` : '이미 보낸 주소예요', n ? 'Claude로 돌아가 "보냈어"라고 말해 주세요.' : '더 보내려면 Claude에게 새 주소를 만들어 달라고 해 주세요.', !!n);
const late = () => finish('시간이 지났어요', 'Claude에게 파일 보낼 주소를 새로 만들어 달라고 해 주세요.');

function show() {
    $('list').replaceChildren(...items.map(f => {
        const row = el('li', 'is-' + f.state), text = el('div', 'name'), ext = (/\.([^.]{1,4})$/.exec(f.name) || ['', '파일'])[1];
        let thumb = el('span', 'thumb', f.kind === 'photo' ? '사진' : ext.toUpperCase());
        if (f.thumb) { thumb = el('img', 'thumb'); thumb.src = f.thumb; thumb.alt = ''; }
        text.append(el('b', '', f.name), el('small', '', f.note || { ready: sizeText(f.size), busy: '보내는 중', sent: '보냈어요' }[f.state]));
        row.append(thumb, text);
        if (!sending && f.state !== 'sent') {
            const drop = el('button', 'drop-one');
            drop.type = 'button';
            drop.setAttribute('aria-label', f.name + ' 빼기');
            drop.append(icon(CROSS, 18));
            drop.addEventListener('click', () => { items.splice(items.indexOf(f), 1); if (f.thumb) URL.revokeObjectURL(f.thumb); wrong(); show(); $('file').focus(); });
            row.append(drop);
        }
        return row;
    }));
    const ready = items.filter(f => f.state !== 'sent').length;
    $('go').hidden = !items.length;
    $('go').disabled = sending || adding > 0;
    $('go').textContent = sending ? '보내는 중' : ready ? `${ready}개 보내기` : '마치기';
    $('drop').hidden = sending;
}

// 사진은 긴 쪽 1536까지 줄인 JPEG로 (서버는 사진을 줄이지 못함)
async function smaller(file) {
    let bitmap;
    try { bitmap = await createImageBitmap(file); } catch (e) { throw new Error(`${file.name}: 읽을 수 없는 사진이에요. JPG나 PNG로 골라 주세요.`); }
    const scale = Math.min(1, PHOTO_SIDE / Math.max(bitmap.width, bitmap.height)), canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const pen = canvas.getContext('2d');
    pen.fillStyle = '#FFFFFF';
    pen.fillRect(0, 0, canvas.width, canvas.height);
    pen.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise(done => canvas.toBlob(done, 'image/jpeg', 0.86));
    if (!blob) throw new Error(`${file.name}: 읽을 수 없는 사진이에요.`);
    return blob;
}
async function add(files) {
    if (sending || ended) return;
    wrong();
    adding++;
    for (const file of files) {
        const kind = file.type.startsWith('image/') && file.type !== 'image/svg+xml' ? 'photo' : MODEL.test(file.name) ? 'model' : 'doc';
        try {
            if (items.filter(f => f.kind === kind).length >= MAX[kind]) throw new Error(`${WORDS[kind]}까지 보낼 수 있어요.`);
            if (!file.size) throw new Error(`${file.name}: 빈 파일이에요.`);
            if (kind !== 'photo' && file.size > MAX_MB[kind] * 1024 * 1024) throw new Error(`${file.name}: ${kind === 'doc' ? '문서는' : '3D 파일은'} 한 개에 ${MAX_MB[kind]}MB까지 보낼 수 있어요.`);
            const f = { kind, name: file.name, size: file.size, body: file, state: 'ready' };
            items.push(f);
            show();
            if (kind === 'photo') {
                try {
                    f.body = await smaller(file);
                    Object.assign(f, { size: f.body.size, thumb: URL.createObjectURL(f.body) });
                } catch (e) { if (items.includes(f)) items.splice(items.indexOf(f), 1); throw e; }
            }
        } catch (e) { wrong(e.message); }
        show();
    }
    adding--;
    show();
}

function put(f) {
    return new Promise((done, fail) => {
        const x = new XMLHttpRequest();
        x.open('PUT', `${address}/${encodeURIComponent(f.name)}`);
        x.setRequestHeader('Content-Type', 'application/octet-stream');
        x.upload.onprogress = e => {
            f.note = e.total && e.loaded < e.total ? `보내는 중 ${Math.floor(e.loaded / e.total * 100)}%` : '확인하는 중';
            const at = $('list').children[items.indexOf(f)];
            if (at) at.querySelector('small').textContent = f.note;
        };
        x.onload = () => { let got = {}; try { got = JSON.parse(x.responseText); } catch (e) { /* 서버 앞의 프록시가 답함 */ } x.status === 200 ? done() : fail(Object.assign(new Error(got.message || '보내지 못했어요. 다시 해 주세요.'), { gone: x.status === 410 })); };
        x.onerror = () => fail(new Error('인터넷 연결을 확인하고 다시 해 주세요.'));
        x.send(f.body);
    });
}
$('go').addEventListener('click', async () => {
    if (sending || adding) return;
    sending = true;
    wrong();
    for (const f of items.filter(f => f.state !== 'sent')) {
        Object.assign(f, { state: 'busy', note: '' });
        show();
        try {
            await put(f);
            Object.assign(f, { state: 'sent', note: '' });
        } catch (e) {
            Object.assign(f, { state: 'bad', note: e.message });
            if (e.gone || Date.now() > closing) { sending = false; late(); return; }
        }
    }
    const bad = items.filter(f => f.state === 'bad').length;
    if (!bad) {
        try {
            const res = await fetch(address, { method: 'POST' });
            if (res.ok) { sent((await res.json()).count); return; }
            wrong(((await res.json().catch(() => ({}))).message) || '마무리하지 못했어요. 다시 눌러 주세요.');
        } catch (e) { wrong('인터넷 연결을 확인하고 다시 눌러 주세요.'); }
    } else wrong(`${bad}개를 보내지 못했어요. 빼거나 다시 보내 주세요.`);
    sending = false;
    show();
});

$('file').addEventListener('change', e => { const files = [...e.target.files]; e.target.value = ''; add(files); });
addEventListener('paste', e => { if (e.clipboardData && e.clipboardData.files.length) add([...e.clipboardData.files]); });
let over = 0;
addEventListener('dragenter', () => { over++; $('drop').classList.add('is-over'); });
addEventListener('dragleave', () => { over = Math.max(0, over - 1); if (!over) $('drop').classList.remove('is-over'); });
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); over = 0; $('drop').classList.remove('is-over'); if (e.dataTransfer && e.dataTransfer.files.length) add([...e.dataTransfer.files]); });

function tick() {
    if (ended) return;
    const left = closing - Date.now();
    if (left <= 0) { if (!sending) late(); return; }
    $('left').textContent = left > 60000 ? `${Math.ceil(left / 60000)}분 남았어요.` : '곧 닫혀요.';
    setTimeout(tick, Math.min(left, 5000));
}
if (start.state === 'sent') sent(0);
else if (start.state === 'late') late();
else { $('pick').hidden = false; show(); tick(); }
