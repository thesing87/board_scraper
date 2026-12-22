// 노래 녹음 (/karaoke/, YeYe홈 앱의 '노래' 탭): 서버 karaoke.py (/api/ledger/karaoke, '노래' 기능을 받은 회원마다 자기 녹음만)
// - 목록: 녹음 시작(앱) · 녹음 기록(이 휴대폰에서 올리는 중인 것 먼저) · 즐겨찾기 곡
// - 녹음 중(앱): 시간·소리 크기 막대·다음 곡·지금 곡 제목·일시정지·녹음 끝·이번 녹음 곡 목록. 녹음은 앱(KaraokeRecorder)이 하고
//   페이지는 LedgerApp.karaokeState()를 읽어 그림 (녹음 중에는 0.15초마다, 아니면 2초마다 — 올리기 진행)
// - 듣기(#s-id, 즐겨찾기 곡은 #s-id-곡id): 녹음 파일 하나를 곡 경계대로. 파형(서버가 0.5초마다 계산)·10초·이전/다음 곡,
//   곡을 누르면 그 곡부터, 한 곡이 끝나면 멈춤(다시 누르면 그 곡 처음부터). 듣기만 (고치기는 '편집'). 빼낸 구간(잡담 등)은 재생·곡 길이·내려받기에서 건너뜀
// - 편집(#e-id): 위에 붙은 재생 줄 · 곡마다 제목 칸·★·✂(곡 전체 빼기) · 곡 사이 경계 줄(경계 옮기기 창·합치기) · 빼낸 구간 줄(고치기·되살리기)
//   · 조용한 구간 추천 · 최근에 부른 곡 칩. 고치면 몇 초 동안 '되돌리기'(고치기 전 곡·구간을 restore로)
// - 앱 1.43부터 휴대폰 재생 컨트롤러(알림바·잠금 화면·이어폰 단추): LedgerApp.karaokeMedia로 상태, window.karaokeMediaCmd로 단추
// - 폴더 녹음(NAS music/녹음의 '날짜 제목' 파일을 날짜별로): 곡마다 파일이 따로 (재생 위치 = 곡 시작 + 그 파일 안 시간).
//   편집은 제목(= 파일 이름)·★만, 녹음 메뉴에 지우기·전체 내려받기 없음
// - 내려받기는 10분짜리 열쇠 주소(앱에서는 바깥 브라우저가 받음), 공유는 앱이 받아 공유 창(LedgerApp.karaokeShare)
'use strict';

(function () {
    const $ = id => document.getElementById(id);
    const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const pad = n => String(n).padStart(2, '0');
    const WD = '일월화수목금토';
    const app = window.LedgerApp || null;
    const canRec = !!(app && app.karaokeState);
    if (canRec) document.documentElement.classList.add('in-app');
    const storageGet = (k, d) => { try { return localStorage.getItem(k) ?? d; } catch (e) { return d; } };
    const storageSet = (k, v) => { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { /* 저장 불가 */ } };
    const STAR = '<svg class="star-i" viewBox="0 0 24 24" aria-label="즐겨찾기"><path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.8-5.2 2.8 1-5.8-4.3-4.1 5.9-.9z"/></svg>';
    const CHEV = '<svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';
    const PLAY = '<svg class="play-i" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5l11 7-11 7z"/></svg>';
    const st = { me: null, list: null, view: 'list', s: null, peaks: null, rec: null, songIdx: -1, pendingSeek: null, q: '', found: null, shuffle: null };

    async function req(url, body) {
        let res;
        try {
            res = await fetch(url, body ? { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
                : { credentials: 'same-origin', headers: { Accept: 'application/json' } });
        } catch (e) { return { status: 0, data: { message: '연결이 끊겼어요.' } }; }
        let data = {};
        try { data = await res.json(); } catch (e) { /* 본문 없음 */ }
        return { status: res.status, data };
    }
    const msgOf = d => String((d && d.message) || '처리하지 못했어요.').replace(/^❌\s*/, '');
    const act = (action, more) => req('/api/ledger/karaoke', { action, ...(more || {}) });

    // ---------- 표시
    const clock = sec => { sec = Math.max(0, Math.floor(sec || 0)); const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60; return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`; };
    const clockLong = sec => { sec = Math.max(0, Math.floor(sec || 0)); return `${pad(Math.floor(sec / 3600))}:${pad(Math.floor(sec % 3600 / 60))}:${pad(sec % 60)}`; };
    function minutes(sec) {
        const m = Math.round((sec || 0) / 60);
        if (m < 60) return `${Math.max(m, sec > 0 ? 1 : 0)}분`;
        return `${Math.floor(m / 60)}시간${m % 60 ? ` ${m % 60}분` : ''}`;
    }
    const mb = b => b >= 1e9 ? `${(b / 1e9).toFixed(1)}GB` : `${Math.max(1, Math.round(b / 1e6))}MB`;
    const parseDay = s => new Date(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10));
    const dayName = s => `${+s.slice(5, 7)}월 ${+s.slice(8, 10)}일 녹음`;
    const nameOf = s => s.title || dayName(s.started_at);
    // 녹음 기록의 날짜: 왼쪽 칸은 날짜 숫자 크게 + 요일(토 파랑·일 빨강), 첫 줄은 '12월 3일 목요일 밤 9:04'
    function dtHtml(started) {
        const d = parseDay(started), w = d.getDay();
        return `<div class="day${w === 6 ? ' sat' : w === 0 ? ' sun' : ''}"><b>${d.getDate()}</b><span>${WD[w]}</span></div>`;
    }
    const dayLong = s => { const d = parseDay(s); return `${d.getMonth() + 1}월 ${d.getDate()}일 ${WD[d.getDay()]}요일`; };
    // 시각은 '밤 9:04' (폴더 녹음처럼 시각을 모르면 00:00 → 빼고)
    function timeWord(s) {
        const hh = +s.slice(11, 13), mm = s.slice(14, 16);
        if (!s.slice(11, 16) || (hh === 0 && mm === '00')) return '';
        const part = hh < 6 ? '새벽' : hh < 11 ? '아침' : hh < 17 ? '낮' : hh < 20 ? '저녁' : '밤';
        return `${part} ${hh % 12 || 12}:${mm}`;
    }
    // 첫 줄: 이름이 있으면 이름(날짜는 둘째 줄), 없으면 날짜 + 시각
    function rowHead(started, title) {
        return title ? `<b class="d">${esc(title)}</b>`
            : `<b class="d">${dayLong(started)}${timeWord(started) ? ` <small>${timeWord(started)}</small>` : ''}</b>`;
    }
    // 녹음 줄 아래 곡 칩: 부른 순서대로 모든 곡 (제목 없으면 'N번째 곡', ★ 곡은 노랗게). 누르면 그 곡부터 듣기
    function chipsHtml(s, attr) {
        const t = s.titles || [];
        if (!t.length) return '';
        return `<div class="chips">${t.map((g, i) => `<span class="chip${g.f ? ' fav' : ''}${g.t ? '' : ' none'}" ${attr}="${s.id}-${g.id}">`
            + `${g.f ? '★ ' : ''}${g.t ? esc(g.t) : `${i + 1}번째 곡`}</span>`).join('')}</div>`;
    }
    const monthKey = s => s.slice(0, 7);
    const monthName = s => `${s.slice(0, 4)}년 ${+s.slice(5, 7)}월`;
    const whenFull = s => { const d = parseDay(s); return `${d.getMonth() + 1}월 ${d.getDate()}일 (${WD[d.getDay()]}) ${s.slice(11, 16)}`; };

    // ==========================================
    // 불러오기
    // ==========================================
    async function load() {
        const { status, data } = await req('/api/ledger/karaoke');
        if (status === 401) {
            $('app').hidden = true; $('denied').hidden = true; $('auth').hidden = false;
            return;
        }
        if (status === 403) { $('app').hidden = true; $('auth').hidden = true; $('denied').hidden = false; return; }
        if (status !== 200) { $('list-msg').textContent = status ? '불러오지 못했어요 · 잠시 뒤 다시 해 주세요' : '연결이 안 돼요 · 인터넷을 확인해 주세요'; return; }
        $('list-msg').textContent = '';
        st.list = data;
        $('auth').hidden = true; $('denied').hidden = true; $('app').hidden = false;
        if (!load.routed) { load.routed = true; applyHash(); } else renderList();
    }
    window.karaokeRefresh = load;

    $('login-form').addEventListener('submit', async e => {
        e.preventDefault();
        const name = $('login-name').value.trim(), password = $('login-pw').value;
        if (!name || !password) { $('auth-msg').textContent = '아이디와 비밀번호를 넣어 주세요.'; return; }
        const { status, data } = await req('/api/ledger/session', { action: 'login', name, password });
        $('login-pw').value = '';
        if (status !== 200) { $('auth-msg').textContent = msgOf(data); return; }
        try { if (app && app.loggedIn) app.loggedIn(); } catch (err) { /* 예전 앱 */ }
        load();
    });

    // ==========================================
    // 앱의 녹음 상태 (녹음 중·올리기)
    // ==========================================
    function readRec() {
        if (!canRec) return null;
        try { return JSON.parse(app.karaokeState()); } catch (e) { return null; }
    }
    let pollTimer = null, lastUploads = '';
    function poll() {
        clearTimeout(pollTimer);
        const r = readRec();
        if (r) {
            const was = st.rec;
            st.rec = r;
            if (r.recording && st.view !== 'rec') { history.replaceState(null, '', '#rec'); applyHash(); }
            else if (!r.recording && st.view === 'rec') { history.replaceState(null, '', location.pathname); applyHash(); }
            if (st.view === 'rec') renderRec();
            // 올리기 목록이 바뀌면 목록을 다시 그림, 다 올라간 녹음이 생기면 서버 목록을 새로
            const sig = JSON.stringify((r.uploads || []).map(u => [u.client, u.state, Math.floor((u.sent || 0) / 2e6), u.error]));
            if (sig !== lastUploads) {
                const doneBefore = was && (was.uploads || []).length > (r.uploads || []).length;
                lastUploads = sig;
                if (st.view === 'list' && st.list) renderList();
                if (doneBefore) load();
            }
            if (st.view === 'list') renderStart();
        }
        if (document.visibilityState === 'visible') pollTimer = setTimeout(poll, r && r.recording ? 150 : 2000);
    }

    // ==========================================
    // 목록
    // ==========================================
    function renderStart() {
        if (!canRec) return;
        const r = st.rec;
        const hours = r && r.free > 0 ? Math.floor(r.free / (r.bytesPerHour || 58e6)) : null;
        $('rec-sub').textContent = `화면을 꺼도 계속 녹음돼요${hours != null ? ` · 남은 공간 약 ${hours}시간` : ''}`;
    }
    function localRow(u) {
        const pct = u.size ? Math.floor((u.sent || 0) * 100 / u.size) : 0;
        const pill = u.state === 'error' ? `<span class="pill bad">못 올림</span>`
            : u.state === 'up' ? `<span class="pill">올리는 중 ${pct}%</span>`
                : `<span class="pill wait">${u.unmetered === false ? 'Wi-Fi 기다림' : '올릴 차례'}</span>`;
        const sub = [...(u.title ? [dayLong(u.started_at)] : []), `${(u.songs || 0)}곡`, minutes(u.duration), mb(u.size || 0)].join(' · ');
        return `<div class="row local" data-client="${esc(u.client)}">${dtHtml(u.started_at)}<div class="grow">${rowHead(u.started_at, u.title)}`
            + `<div class="sub">${sub}${u.error ? ` · ${esc(u.error)}` : ''}</div>`
            + (u.state !== 'up' ? `<div class="acts"><button type="button" class="small" data-up="${esc(u.client)}">지금 올리기</button></div>` : '')
            + `</div>${pill}</div>`;
    }
    // 목록에서 바로 이름 바꾸기: 연필을 누르면 그 줄이 입력 칸 (저장·그만두기·이름 지우기), 다른 줄은 흐리게
    function renameRow(s) {
        return `<div class="row ed" data-rn-row="${s.id}">${dtHtml(s.started_at)}<div class="grow">`
            + `<input id="rn-in" maxlength="40" placeholder="코인노래방 · 홍대" value="${esc(s.title)}" enterkeyhint="done" aria-label="녹음 이름">`
            + `<div class="rn-btns"><button type="button" class="small primary" data-rn-save>✓ 저장</button><button type="button" class="small" data-rn-cancel>그만두기</button>`
            + (s.title ? `<button type="button" class="small" data-rn-clear>이름 지우기</button>` : '') + `</div>`
            + `<p class="rn-hint">비우면 날짜로 보여요 · Enter 저장</p><p class="msg" id="rn-msg" role="alert"></p></div></div>`;
    }
    function startRename(id) {
        st.renaming = id;
        renderList(true);
        const i = $('rn-in');
        if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length); }
    }
    function stopRename() {
        if (st.renaming == null) return;
        st.renaming = null;
        renderList(true);
    }
    async function saveRename(title) {
        const id = st.renaming;
        if (id == null) return;
        const { status, data } = await act('rename', { id, title });
        if (status !== 200) { if ($('rn-msg')) $('rn-msg').textContent = msgOf(data); return; }
        const s = st.list && st.list.sessions.find(x => x.id === id);
        if (s) s.title = data.session.title;
        if (st.s && st.s.session.id === id) st.s.session.title = data.session.title;
        st.renaming = null;
        renderList(true);
    }

    function renderList(force) {
        if (!force && st.renaming != null && $('rn-in')) return;   // 이름을 쓰는 중에는 다시 그리지 않음 (올리기 진행·새로 읽기)
        renderStart();
        const uploads = (st.rec && st.rec.uploads) || [];
        const sessions = st.list ? st.list.sessions : [];
        let html = uploads.map(localRow).join('');
        // 달마다 머리줄 ('2026년 12월 · 2번 · 18곡'), 녹음 줄은 날짜를 크게
        const months = {};
        sessions.forEach(s => { const m = months[monthKey(s.started_at)] = months[monthKey(s.started_at)] || { n: 0, songs: 0 }; m.n++; m.songs += s.songs; });
        let lastMonth = '';
        html += sessions.map(s => {
            const mk = monthKey(s.started_at), head = mk !== lastMonth
                ? `<div class="mh" data-month="${mk}"><b>${monthName(s.started_at)}</b><span>${months[mk].n}번 · ${months[mk].songs}곡</span></div>` : '';
            lastMonth = mk;
            if (s.id === st.renaming) return head + renameRow(s);
            return head + `<div class="row" data-s="${s.id}" role="link" tabindex="0">${dtHtml(s.started_at)}<div class="grow">${rowHead(s.started_at, s.title)}`
                + `<div class="sub">${s.title ? `${dayLong(s.started_at)} · ` : ''}${s.songs}곡 · ${minutes(s.duration - (s.cut || 0))}${s.kind === 'folder' ? '<span class="tag">폴더</span>' : ''}</div>${chipsHtml(s, 'data-g')}</div>`
                + `<button type="button" class="pen" data-rn="${s.id}" aria-label="이름 바꾸기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/></svg></button>`
                + (s.status === 'processing' ? '<span class="pill wait">정리 중</span>' : s.favorites ? STAR : CHEV) + '</div>';
        }).join('');
        $('sessions').innerHTML = html || `<p class="none">${canRec ? '아직 녹음이 없어요 · 노래방에서 녹음 시작을 눌러 보세요' : '아직 녹음이 없어요'}</p>`;
        $('sessions').classList.toggle('renaming', st.renaming != null);
        renderShufBtn();
        const favs = st.list ? st.list.favorites : [];
        $('fav-wrap').hidden = !favs.length;
        $('favs').innerHTML = favs.map(f => `<button type="button" class="row" data-fav="${f.session_id}-${f.id}">${STAR}<div class="grow"><b>${esc(f.title || `${f.n}번째 곡`)}</b>`
            + `<div class="sub">${esc(f.session_title || dayName(f.started_at))} · ${clock(f.length != null ? f.length : f.end - f.start)}</div></div>${PLAY}</button>`).join('');
    }
    $('sessions').addEventListener('click', e => {
        if (st.renaming != null) {
            if (e.target.closest('[data-rn-save]')) saveRename($('rn-in').value.trim());
            else if (e.target.closest('[data-rn-clear]')) saveRename('');
            else if (e.target.closest('[data-rn-cancel]') || !e.target.closest('.ed')) stopRename();
            return;
        }
        const up = e.target.closest('[data-up]');
        if (up) { try { app.karaokeUploadNow(); } catch (err) { /* 예전 앱 */ } up.disabled = true; up.textContent = '올리는 중…'; return; }
        const pen = e.target.closest('[data-rn]');
        if (pen) { startRename(+pen.dataset.rn); return; }
        const chip = e.target.closest('[data-g]');
        if (chip) { go(`#s-${chip.dataset.g}`); return; }
        const row = e.target.closest('[data-s]');
        if (row) go(`#s-${row.dataset.s}`);
    });
    $('sessions').addEventListener('keydown', e => {
        if (e.target.id === 'rn-in') {
            if (e.key === 'Enter') { e.preventDefault(); saveRename(e.target.value.trim()); }
            else if (e.key === 'Escape') stopRename();
        } else if (e.key === 'Enter' && e.target.matches('[data-s]')) go(`#s-${e.target.dataset.s}`);
    });
    // 이름을 쓰는 중 목록 바깥(녹음 시작 칸·즐겨찾기 등)을 누르면 그만둠
    document.addEventListener('pointerdown', e => {
        if (st.renaming != null && st.view === 'list' && !e.target.closest('.ed')) stopRename();
    }, true);
    $('favs').addEventListener('click', e => {
        const row = e.target.closest('[data-fav]');
        if (row) go(`#s-${row.dataset.fav}`);
    });

    // ---- 노래 찾기: 치는 대로(0.2초 쉬면) 서버에서 곡 제목·녹음 이름을 찾음. 대소문자·띄어쓰기는 가리지 않음
    const normQ = t => (t || '').toLowerCase().replace(/\s+/g, '');
    // 찾은 글자를 노랗게 (띄어쓰기를 건너뛰고 맞춘 자리를 원래 글자에 다시 맞춤)
    function markHit(text, q) {
        const key = normQ(q);
        if (!key) return esc(text);
        const idx = [];
        let flat = '';
        [...text].forEach((ch, i) => { if (!/\s/.test(ch)) { flat += ch.toLowerCase(); idx.push(i); } });
        const chars = [...text], at = flat.indexOf(key);
        if (at < 0) return esc(text);
        const a = idx[at], b = idx[at + key.length - 1] + 1;
        return esc(chars.slice(0, a).join('')) + '<mark>' + esc(chars.slice(a, b).join('')) + '</mark>' + esc(chars.slice(b).join(''));
    }
    const shortDay = s => { const d = parseDay(s); return `${d.getMonth() + 1}월 ${d.getDate()}일 ${WD[d.getDay()]}`; };
    function renderSearch() {
        const r = st.found, on = !!normQ(st.q);
        $('search-res').hidden = !on;
        $('list-main').hidden = on;
        $('q-clear').hidden = !st.q;
        if (!on) { $('search-res').innerHTML = ''; return; }
        if (!r || r.q !== st.q) { if (!$('search-res').innerHTML) $('search-res').innerHTML = '<p class="none">찾는 중…</p>'; return; }
        const songs = r.songs.map(g => `<button type="button" class="row hit" data-hit="${g.session_id}-${g.id}"><span class="num">${g.n}</span><div class="grow">`
            + `<b>${markHit(g.title, r.q)}${g.favorite ? STAR : ''}</b>`
            + `<div class="sub">${[shortDay(g.started_at), g.kind === 'folder' ? '폴더' : esc(g.session_title), clock(g.length)].filter(Boolean).join(' · ')}</div></div>${PLAY}</button>`).join('');
        const nSess = new Set(r.songs.map(g => g.session_id)).size;
        const sess = r.sessions.map(s => `<button type="button" class="row" data-hit="${s.id}">${dtHtml(s.started_at)}<div class="grow"><b class="d">${markHit(s.title, r.q)}</b>`
            + `<div class="sub">${dayLong(s.started_at)} · ${s.songs}곡 · ${minutes(s.duration - (s.cut || 0))}</div>${chipsHtml(s, 'data-hit')}</div>${CHEV}</button>`).join('');
        $('search-res').innerHTML = (!songs && !sess ? `<p class="none">'${esc(r.q.trim())}'(이)라는 노래나 녹음이 없어요</p>` : '')
            + (songs ? `<div class="sect sect-row"><span>곡 ${r.songs.length}${r.more ? '+' : ''}개 · ${nSess}번의 녹음</span><span>최근부터</span></div>${songs}` : '')
            + (sess ? `<div class="sect">녹음 이름 ${r.sessions.length}개</div>${sess}` : '');
    }
    async function runSearch() {
        const q = st.q, seq = runSearch.seq = (runSearch.seq || 0) + 1;
        if (!normQ(q)) { st.found = null; renderSearch(); return; }
        const { status, data } = await req(`/api/ledger/karaoke/search?q=${encodeURIComponent(q)}`);
        if (seq !== runSearch.seq) return;   // 그 사이 더 쳤으면 버림
        st.found = status === 200 ? data : { q, songs: [], sessions: [], more: false };
        renderSearch();
    }
    function setQuery(q) {
        st.q = q;
        if ($('q').value !== q) $('q').value = q;
        clearTimeout(setQuery.timer);
        renderSearch();
        setQuery.timer = setTimeout(runSearch, normQ(q) ? 200 : 0);
    }
    $('q').addEventListener('input', e => setQuery(e.target.value));
    $('q').addEventListener('keydown', e => {
        if (e.key === 'Enter') { e.preventDefault(); e.target.blur(); }
        else if (e.key === 'Escape') { setQuery(''); }
    });
    $('q-clear').addEventListener('click', () => { setQuery(''); $('q').focus(); });
    $('search-res').addEventListener('click', e => {
        const row = e.target.closest('[data-hit]');
        if (row) go(`#s-${row.dataset.hit}`);
    });
    $('rec-start').addEventListener('click', () => {
        let res = '';
        try { res = app.karaokeStart(); } catch (e) { res = '앱을 새 버전으로 바꿔 주세요'; }
        $('rec-msg').textContent = res && res !== 'ok' && res !== 'perm' ? res : '';
        setTimeout(poll, 300);
    });

    // ==========================================
    // 녹음 중
    // ==========================================
    const METER_N = 18, levels = [];
    $('meter').innerHTML = '<i></i>'.repeat(METER_N);
    function renderRec() {
        const r = st.rec;
        if (!r) return;
        $('rec-time').textContent = clockLong(r.elapsed);
        $('rec-state').textContent = r.paused ? '일시정지' : '녹음 중';
        $('rec-state').classList.toggle('paused', !!r.paused);
        $('rec-pause').textContent = r.paused ? '계속 녹음' : '일시정지';
        const songs = r.songs || [];
        $('rec-count').textContent = `${songs.length}번째 곡`;
        // 소리 크기: 최근 값들을 막대로 (꽉 찬 소리는 빨강 — 소리가 찢어지는 중)
        levels.push(r.paused ? 0 : r.amp || 0);
        while (levels.length > METER_N) levels.shift();
        const bars = $('meter').children;
        for (let i = 0; i < METER_N; i++) {
            const a = levels[i - (METER_N - levels.length)] || 0;
            const h = a > 0 ? Math.max(6, Math.min(100, (20 * Math.log10(a / 32767) + 45) / 45 * 100)) : 6;
            bars[i].style.height = h + '%';
            bars[i].className = a >= 32000 ? 'r' : a >= 22000 ? 'y' : '';
        }
        // 지금 부르는 음 (앱 1.65부터 note·pitch가 옴)
        $('rec-pitch').hidden = !Array.isArray(r.pitch);
        if (Array.isArray(r.pitch)) renderRecPitch(r);
        const sig = JSON.stringify(songs.map(s => s.title)) + songs.length;
        const now = r.elapsed;
        if (renderRec.sig !== sig || renderRec.tick !== Math.floor(now)) {
            renderRec.sig = sig; renderRec.tick = Math.floor(now);
            $('rec-songs').innerHTML = songs.map((s, i) => {
                const end = i + 1 < songs.length ? songs[i + 1].at : now, live = i === songs.length - 1;
                return `<div class="song${live ? ' live' : ''}" data-i="${i}"><span class="n">${i + 1}</span>`
                    + `<span class="t${s.title ? '' : ' empty'}">${esc(s.title || (live ? '지금 부르는 곡' : '제목 없음'))}</span><span class="tm">${clock(end - s.at)}</span></div>`;
            }).join('');
        }
    }
    $('rec-next').addEventListener('click', () => { try { app.karaokeNext(); } catch (e) { /* 예전 앱 */ } poll(); });
    $('rec-pause').addEventListener('click', () => { try { app.karaokePause(!(st.rec && st.rec.paused)); } catch (e) { /* 예전 앱 */ } poll(); });
    $('rec-stop').addEventListener('click', () => {
        openSheet('녹음을 끝낼까요?', `<p class="sub">녹음 ${clockLong(st.rec ? st.rec.elapsed : 0)} · 끝내면 바로 NAS로 올려요</p>`
            + `<div class="field"><button type="button" class="grow" data-x>계속 녹음</button><button type="button" class="primary grow" id="stop-ok">녹음 끝</button></div>`);
        $('sheet-body').querySelector('[data-x]').addEventListener('click', closeSheet);
        $('stop-ok').addEventListener('click', () => { try { app.karaokeStop(); } catch (e) { /* 예전 앱 */ } closeSheet(); setTimeout(poll, 300); });
    });
    function askRecTitle(i) {
        const songs = (st.rec && st.rec.songs) || [];
        if (i == null) i = songs.length - 1;
        if (i < 0) return;
        openSheet(`${i + 1}번째 곡 제목`, `<div class="field"><input id="t-in" maxlength="60" placeholder="밤양갱" value="${esc(songs[i] ? songs[i].title : '')}"><button type="button" class="primary" id="t-ok">저장</button></div>`);
        const save = () => { try { app.karaokeTitle(i, $('t-in').value.trim()); } catch (e) { /* 예전 앱 */ } closeSheet(); renderRec.sig = ''; poll(); };
        $('t-ok').addEventListener('click', save);
        $('t-in').addEventListener('keydown', e => { if (e.key === 'Enter') save(); });
        setTimeout(() => $('t-in').focus(), 50);
    }
    $('rec-title').addEventListener('click', () => askRecTitle());
    $('rec-songs').addEventListener('click', e => { const row = e.target.closest('[data-i]'); if (row) askRecTitle(+row.dataset.i); });

    // ==========================================
    // 듣기 · 편집 공통: 빼낸 구간을 뺀 곡 시간
    // ==========================================
    const audio = $('audio');
    const SVG_STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.8-5.2 2.8 1-5.8-4.3-4.1 5.9-.9z"/></svg>';
    const SVG_CUT = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><path d="M8 8l12 10M8 16L20 6"/></svg>';
    const SVG_SPK = '<svg viewBox="0 0 24 24" aria-hidden="true" style="width:14px;height:14px;fill:#fff;stroke:#fff"><path d="M4 10v4h4l5 4V6L8 10z"/></svg>';
    const LABELS = ['', '잡담', '마이크 테스트', '조용한 구간', '노래 고르기'];
    const clockT = t => { t = Math.max(0, t || 0); return `${Math.floor(t / 60)}:${pad(Math.floor(t % 60))}.${Math.floor(t * 10 % 10)}`; };
    const round1 = t => Math.round(t * 10) / 10;
    const cutsOf = () => (st.s ? st.s.cuts : []);
    const dur = () => (st.s ? st.s.session.duration : 0);
    // [a, b]에서 빼낸 구간을 뺀 조각들
    function segs(a, b) {
        const out = [];
        let pos = a;
        for (const c of cutsOf()) {
            if (c.end <= pos || c.start >= b) continue;
            if (c.start > pos) out.push([pos, c.start]);
            pos = Math.max(pos, c.end);
        }
        if (pos < b) out.push([pos, b]);
        return out;
    }
    const cutAt = t => cutsOf().find(c => t >= c.start - 0.01 && t < c.end - 0.05);
    // 곡 안에서 빼낸 구간을 뺀 시간 ↔ 녹음 파일의 시각
    function effOf(g, t) {
        let e = 0;
        for (const [a, b] of segs(g.start, g.end)) { if (t <= a) break; e += Math.min(t, b) - a; }
        return e;
    }
    function rawOf(g, e) {
        const sg = segs(g.start, g.end);
        for (const [a, b] of sg) { if (e <= b - a) return a + e; e -= b - a; }
        return sg.length ? sg[sg.length - 1][1] : g.start;
    }
    // 곡이 끝나는 자리 (끝부분이 빼낸 구간이면 그 앞)
    const songEnd = g => { const sg = segs(g.start, g.end); return sg.length ? sg[sg.length - 1][1] : g.start; };
    const songAt = t => { const items = st.s.items; let i = 0; while (i + 1 < items.length && items[i + 1].start <= t + 0.05) i++; return i; };
    const cur = () => st.s && st.s.items[Math.max(0, st.songIdx)];
    const songName = g => g.title || `${g.n}번째 곡`;
    const snap = () => ({ items: st.s.items.map(g => ({ id: g.id, start: g.start, title: g.title, favorite: g.favorite })),
        cuts: st.s.cuts.map(c => ({ start: c.start, end: c.end, label: c.label })) });

    // 폴더 녹음(NAS music/녹음): 곡마다 파일(src)이 따로 → 녹음 안 시간 = 그 곡 시작 + 그 파일 안 시간
    const isFolder = () => !!(st.s && st.s.session.kind === 'folder');
    let loadedSong = -1;   // 폴더 녹음에서 지금 audio에 올린 곡
    function nowT() {
        if (!isFolder()) return audio.currentTime;
        const g = st.s.items[loadedSong];
        return g ? g.start + audio.currentTime : 0;
    }
    function setT(t) {
        if (!isFolder()) { if (audio.readyState < 1) st.pendingSeek = t; else audio.currentTime = t; return; }
        const i = songAt(t), g = st.s.items[i];
        if (i !== loadedSong || !audio.getAttribute('src')) {
            const was = !audio.paused;
            loadedSong = i;
            st.pendingSeek = Math.max(0, t - g.start);
            audio.src = g.src;
            if (was) audio.play().catch(() => {});
            return;
        }
        if (audio.readyState < 1) st.pendingSeek = t - g.start; else audio.currentTime = Math.max(0, t - g.start);
    }

    async function openSession(id, songId) {
        if (!st.s || st.s.session.id !== id) {
            audio.pause();
            st.s = null; st.peaks = null; st.songIdx = -1; st.lastTitle = null; st.pendingSeek = null;
            ['s-title', 's-meta', 'e-title'].forEach(k => { $(k).textContent = ''; });
            $('songs').innerHTML = ''; $('wave').innerHTML = ''; $('edit-rows').innerHTML = '';
            const { status, data } = await req(`/api/ledger/karaoke/session?id=${id}`);
            if (status !== 200) { $(st.view === 'edit' ? 'e-msg' : 's-msg').textContent = msgOf(data); return; }
            st.s = data;
            loadedSong = -1;
            if (isFolder()) { audio.removeAttribute('src'); audio.load(); }   // 곡을 고르면 그 곡 파일을 올림
            else audio.src = `/api/ledger/karaoke/audio/${id}`;
            loadPeaks(id);
        }
        $('s-msg').textContent = ''; $('e-msg').textContent = '';
        renderSession();
        const song = songId ? st.s.items.find(x => x.id === songId) : null;
        if (song) playFrom(song.start);
        else if (st.songIdx < 0) setSong(0);
    }
    async function loadPeaks(id) {
        const { status, data } = await req(`/api/ledger/karaoke/peaks?id=${id}`);
        if (status === 200 && st.s && st.s.session.id === id) { st.peaks = data; drawWave(true); }
    }
    // 고친 뒤 서버가 준 녹음으로 다시 그림 (듣던 자리는 그대로)
    function applyData(data) {
        st.s = { ...st.s, session: data.session, items: data.items, cuts: data.cuts || [], suggest: data.suggest || [], recent: data.recent || [], ai: data.ai || null };
        st.songIdx = -1;
        pit.id = null;   // 경계·빼낸 구간이 바뀌었을 수 있어 음정(음역 요약)도 다시
        renderSession();
        setSong(isFolder() && loadedSong >= 0 ? loadedSong : songAt(nowT()));
    }
    function renderSession() {
        const s = st.s.session;
        $('s-title').textContent = nameOf(s);
        $('e-title').textContent = nameOf(s);
        $('s-meta').textContent = `${whenFull(s.started_at)} · ${s.kind === 'folder' ? '폴더 · ' : ''}${st.s.items.length}곡 · 노래 ${minutes(s.duration - (s.cut || 0))}${s.cut ? ` (빼낸 구간 ${minutes(s.cut)})` : ''}`;
        $('p-wait').hidden = s.status !== 'processing';
        // 곡 목록: 곡과 빼낸 구간을 시각 순서로
        const rows = st.s.items.map((g, i) => ({ t: g.start, html: `<div class="song${i === st.songIdx ? ' now' : ''}" data-g="${i}"><span class="n">${g.n}</span>`
            + `<span class="t${g.title ? '' : ' empty'}">${esc(g.title || '제목 없음')}</span>${g.favorite ? STAR : ''}<span class="tm">${clock(g.length)}</span></div>` }));
        cutsOf().forEach(c => rows.push({ t: c.start + 0.001, html: `<div class="gap-row"><span>✂ 빼낸 구간 ${clock(c.end - c.start)}${c.label ? ` · ${esc(c.label)}` : ''}</span><span class="ln"></span></div>` }));
        rows.sort((a, b) => a.t - b.t);
        $('songs').innerHTML = rows.map(r => r.html).join('');
        renderPlayer();
        if (st.view === 'edit') renderEdit();
    }
    function setSong(i) {
        if (!st.s) return;
        i = Math.max(0, Math.min(st.s.items.length - 1, i));
        if (i === st.songIdx) return;
        st.songIdx = i;
        $('songs').querySelectorAll('.song').forEach(el => el.classList.toggle('now', +el.dataset.g === i));
        markPlaying();
        renderPlayer();
        drawWave(true);
    }
    function renderPlayer() {
        const g = cur();
        if (!g) return;
        if (typeof mediaSync === 'function') setTimeout(mediaSync, 0);   // 곡·제목이 바뀌면 컨트롤러에도
        $('p-title').textContent = songName(g);
        $('p-star').classList.toggle('on', g.favorite);
        $('p-star').setAttribute('aria-pressed', g.favorite ? 'true' : 'false');
        $('p-len').textContent = clock(g.length);
        updateProgress();
    }
    const WAVE_N = () => Math.max(40, Math.min(160, Math.floor($('wave').clientWidth / 4) || 80));
    // 지금 곡의 파형 (빼낸 구간을 뺀 시간으로 고르게)
    function drawWave(rebuild) {
        const g = cur();
        if (!g) return;
        const n = WAVE_N(), wave = $('wave');
        if (rebuild) loadPitch(g);
        if (rebuild || wave.children.length !== n) {
            const p = st.peaks && st.peaks.peaks && st.peaks.peaks.length ? st.peaks : null;
            const vals = [];
            for (let k = 0; k < n; k++) {
                if (!p || g.length <= 0) { vals.push(8); continue; }
                const a = Math.floor(rawOf(g, g.length * k / n) / p.step), b = Math.max(a + 1, Math.floor(rawOf(g, g.length * (k + 1) / n) / p.step));
                let m = 0;
                for (let j = a; j < b && j < p.peaks.length; j++) m = Math.max(m, p.peaks[j]);
                vals.push(Math.max(6, m));
            }
            wave.classList.toggle('flat', !p);
            wave.innerHTML = vals.map(v => `<i style="height:${v}%"></i>`).join('');
        }
        updateProgress();
    }
    function updateProgress() {
        const g = cur();
        if (!g) return;
        const e = Math.max(0, Math.min(g.length, effOf(g, nowT())));
        $('p-cur').textContent = clock(e);
        const bars = $('wave').children, upto = Math.round(e / Math.max(0.1, g.length) * bars.length);
        for (let k = 0; k < bars.length; k++) bars[k].classList.toggle('p', k < upto);
        drawPitch(e);
        renderDock();
    }

    // ---- 녹음 중 지금 음: 앱이 녹음하면서 0.05초마다 계산 (KaraokePcm·LivePitch, 웹의 음정 연습과 같은 계산)
    //      note: 지금 음(MIDI, 없으면 null) · pitch: 최근 5초 음 × 10 (0 = 음 없음)
    const rpi = { lo: 55, hi: 67, sig: '' };
    function renderRecPitch(r) {
        const m = r.paused ? NaN : typeof r.note === 'number' ? r.note : NaN;
        let n = '–', c = r.paused ? '일시정지' : '쉬는 중', cls = 'rest';
        if (m === m) {
            const near = Math.round(m), cents = Math.round((m - near) * 100);
            n = noteName(near);
            cls = Math.abs(cents) <= 15 ? 'ok' : cents > 0 ? 'hi' : 'lo';
            c = cls === 'ok' ? '정확' : cents > 0 ? `▲ +${cents}` : `▼ ${cents}`;
        }
        const sig = n + c;
        if (rpi.sig !== sig) {
            rpi.sig = sig;
            $('rp-n').textContent = n; $('rp-n').className = cls;
            $('rp-c').textContent = c; $('rp-c').className = 'c ' + cls;
        }
        const box = $('rp-cv').parentElement, cv = $('rp-cv');
        if (box.offsetParent === null) return;
        const W = box.clientWidth, H = box.clientHeight, dpr = window.devicePixelRatio || 1;
        if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
        const g = cv.getContext('2d');
        g.setTransform(dpr, 0, 0, dpr, 0, 0);
        g.clearRect(0, 0, W, H);
        const v = r.pitch.map(x => x ? x / 10 : NaN);
        let mn = Infinity, mx = -Infinity;
        for (const x of v) if (x === x) { mn = Math.min(mn, x); mx = Math.max(mx, x); }
        // 보여 줄 음 범위는 부른 음을 따라가되 밖으로 나갈 때만 옮김 (흔들리지 않게)
        if (mn <= mx && (mn < rpi.lo + 0.5 || mx > rpi.hi - 0.5 || rpi.hi - rpi.lo > Math.max(12, mx - mn + 6))) {
            const span = Math.max(10, Math.ceil(mx - mn) + 4), mid = (mn + mx) / 2;
            rpi.lo = Math.round(mid - span / 2); rpi.hi = rpi.lo + span;
        }
        const lo = rpi.lo, hi = rpi.hi, row = H / (hi - lo + 1), y = x => H - (x - lo + 0.5) * row;
        g.font = '9.5px sans-serif'; g.textBaseline = 'middle';
        for (let k = lo; k <= hi; k++) if (BLACK.includes(((k % 12) + 12) % 12)) { g.fillStyle = '#F1F2F5'; g.fillRect(0, y(k) - row / 2, W, row); }
        for (let k = lo; k <= hi; k++) {
            if (((k % 12) + 12) % 12) continue;
            g.fillStyle = '#D9DCE1'; g.fillRect(0, Math.round(y(k) + row / 2), W, 1);
            g.fillStyle = '#9CA3AF'; g.fillText(noteName(k), 4, y(k));
        }
        const x = i => 30 + i / (v.length - 1) * (W - 38);
        g.lineWidth = 2.5; g.lineJoin = 'round'; g.lineCap = 'round'; g.strokeStyle = '#1E40AF';
        g.beginPath();
        let pen = false;
        v.forEach((p, i) => { if (p !== p) { pen = false; return; } if (pen) g.lineTo(x(i), y(p)); else g.moveTo(x(i), y(p)); pen = true; });
        g.stroke();
        if (m === m && v[v.length - 1] === v[v.length - 1]) {
            g.beginPath(); g.arc(x(v.length - 1), y(v[v.length - 1]), 4, 0, Math.PI * 2);
            g.fillStyle = cls === 'ok' ? '#15803D' : cls === 'hi' ? '#DC2626' : '#2563EB'; g.fill();
            g.lineWidth = 1.5; g.strokeStyle = '#fff'; g.stroke();
        }
    }

    // ==========================================
    // 목소리 음정 (NAS가 녹음을 받을 때 미리 계산, karaoke_pitch.py): /pitch?id=곡 → {state, step, start, v(음×10, 0=없음), sum}
    // 제목 아래 음역 · 파형 아래 지금 자리 앞뒤 10초 그래프 (위아래는 보이는 음을 따라감) · 시간 줄 가운데 지금 음
    // ==========================================
    const PN = ['도', '도#', '레', '레#', '미', '파', '파#', '솔', '솔#', '라', '라#', '시'];
    const BLACK = [1, 3, 6, 8, 10];
    const noteName = m => PN[((m % 12) + 12) % 12] + (Math.floor(m / 12) - 1);
    const PSPAN = 10, PLEFT = 0.35;     // 그래프 창 (초) · 지금 자리는 왼쪽에서 35%
    const pit = { id: null, data: null, ts: null, ms: null, bars: [], view: [], sig: '', timer: null };
    async function loadPitch(g) {
        if (!g) return;
        if (pit.id === g.id) { preparePitch(); return; }
        pit.id = g.id; pit.data = null; pit.ts = null; pit.sig = '';
        clearTimeout(pit.timer);
        renderPitchMeta();
        const { status, data } = await req(`/api/ledger/karaoke/pitch?id=${g.id}`);
        if (pit.id !== g.id) return;
        pit.data = status === 200 && data ? data : { state: 'off' };
        // 아직 계산 중이면 30초마다 다시 (화면을 보고 있는 동안만)
        if (pit.data.state === 'wait') pit.timer = setTimeout(() => { if (pit.id === g.id && st.view !== 'list') { pit.id = null; loadPitch(cur()); } }, 30000);
        preparePitch(true);
    }
    // 곡 안 시간(빼낸 구간을 뺀)으로 점을 옮겨 둠. 빼낸 구간·음 없는 곳은 NaN(선이 끊김)
    function preparePitch(force) {
        const g = cur(), d = pit.data;
        const sig = g && d ? `${g.id}|${g.start}|${g.end}|${cutsOf().map(c => c.start + '-' + c.end).join(',')}` : '';
        if (!force && sig === pit.sig) return;
        pit.sig = sig; pit.ts = null;
        if (g && d && d.state === 'ready') {
            const ts = [], ms = [];
            d.v.forEach((x, k) => {
                const r = d.start + k * d.step;
                if (r < g.start - 0.01 || r > g.end) return;
                const cut = cutsOf().some(c => r >= c.start && r < c.end);
                ts.push(effOf(g, r));
                ms.push(cut || !x ? NaN : x / 10);
            });
            pit.ts = ts; pit.ms = ms; pit.bars = noteBars(ts, ms, d.step); pit.view = viewRanges(ts, ms);
        }
        renderPitchMeta();
        updateProgress();
    }
    // 그래프가 보여 줄 음 범위: 보이는 10초의 음이 늘 다 들어가게, 되도록 안 움직이게
    //   (음역 요약에 한 음 여유로 고정했더니 204곡 중 203곡에서 가장 높은·낮은 음이 칸 밖으로 잘렸음.
    //    곡 전체 음에 맞춰 고정하면 잠깐 튄 음 하나 때문에 곡 내내 음표가 다닥다닥 붙음)
    //   곡을 다 알고 있으니 미리 정함: 1초 칸마다 그 1초 동안 보일 음의 아래·위 줄을 구하고 (아래 한 줄, 위는 '앞뒤 10초' 글자 자리까지 두 줄 여유),
    //   이어지는 칸들을 한 범위로 묶되 '옮기는 횟수 + VROWS줄보다 넓은 줄 수 × 초 × VWIDE'의 합이 가장 작게 (뒤에서부터 계산).
    //   옮기는 칸은 앞뒤 범위에 모두 들어가게 묶으므로, 그 1초 동안 부드럽게 옮기는 중에도 잘리지 않음
    //   → [{t: 옮기기 시작하는 초, lo, hi: 맨 아래·위 줄의 음}, ...]
    const VROWS = 20, VWIDE = 0.02, VMAX = 300;   // VMAX: 한 범위로 묶어 보는 길이 (초, 곡을 안 나눈 몇 시간짜리 녹음에서 오래 걸리지 않게)
    function viewRanges(ts, ms) {
        const n = Math.floor(ts.length ? ts[ts.length - 1] : 0) + 1, lo = new Array(n).fill(Infinity), hi = new Array(n).fill(-Infinity);
        ts.forEach((t, k) => {
            const m = ms[k];
            if (m !== m) return;
            // 이 음이 그래프에 보이는 동안의 칸들 (0.1초: 막대·선의 끝)
            const b = Math.min(n - 1, Math.floor(t + PSPAN * PLEFT + 0.1));
            for (let i = Math.max(0, Math.floor(t - PSPAN * (1 - PLEFT) - 0.1)); i <= b; i++) {
                lo[i] = Math.min(lo[i], Math.floor(m - 0.5)); hi[i] = Math.max(hi[i], Math.ceil(m + 0.5) + 1);
            }
        });
        const best = new Array(n + 1).fill(0), next = new Array(n).fill(n);
        for (let i = n - 1; i >= 0; i--) {
            let a = Infinity, b = -Infinity;
            best[i] = Infinity;
            for (let j = i; j < n && j <= i + VMAX; j++) {
                a = Math.min(a, lo[j]); b = Math.max(b, hi[j]);
                const wide = Math.max(0, b - a + 1 - VROWS) * (j - i + 1) * VWIDE;
                if (wide >= best[i]) break;
                const all = j === n - 1 ? wide : j > i ? wide + 1 + best[j] : Infinity;   // 끝까지 한 범위로 · j칸에서 다음 범위로
                if (all < best[i]) { best[i] = all; next[i] = j === n - 1 ? n : j; }
            }
        }
        const out = [];
        for (let i = 0; i < n; i = next[i]) {
            let a = Infinity, b = -Infinity;
            for (let j = i; j <= Math.min(n - 1, next[i]); j++) { a = Math.min(a, lo[j]); b = Math.max(b, hi[j]); }
            if (a === Infinity) continue;   // 목소리 없는 곳은 앞 범위 그대로
            // 앞 범위에서 가장 덜 옮긴 자리로
            const p = out[out.length - 1], rows = Math.max(VROWS, b - a + 1), mid = p ? (p.lo + p.hi) / 2 : (a + b) / 2;
            const s = Math.min(a, Math.max(b - rows + 1, Math.round(mid - (rows - 1) / 2)));
            if (!p || p.lo !== s || p.hi !== s + rows - 1) out.push({ t: i, lo: s, hi: s + rows - 1 });
        }
        return out.length ? out : [{ t: 0, lo: 55, hi: 54 + VROWS }];
    }
    // 곡 안 e초에 보여 줄 범위 (옮기는 1초 동안은 앞 범위와 사이 값)
    function viewAt(e) {
        const vs = pit.view;
        let k = 0;
        while (k + 1 < vs.length && vs[k + 1].t <= e) k++;
        const v = vs[k], p = vs[k - 1], f = p ? Math.min(1, e - v.t) : 1, s = f * f * (3 - 2 * f);
        return s < 1 ? { lo: p.lo + (v.lo - p.lo) * s, hi: p.hi + (v.hi - p.hi) * s } : v;
    }
    // 음표 막대: 0.05초마다 오르내리는 값을 노래방 점수 화면처럼 '낸 음' 막대로 묶음
    //   0.15초 가운데값을 반음으로 반올림 → 같은 음끼리 묶음 → 0.1초도 안 되는 조각은 앞(없으면 뒤) 막대에 붙임
    //   (0.35초·0.15초로 묶었더니 지나가는 음이 사라지고 막대가 길어져 뭉쳐 보였음)
    //   막대마다 {t0, t1, m: 음, c: 그 음보다 평균 몇 센트 높고 낮게 불렀나}
    const BAR_MIN = 2;
    function noteBars(ts, ms, step) {
        const bars = [];
        let i = 0;
        while (i < ms.length) {
            if (ms[i] !== ms[i]) { i++; continue; }
            let j = i + 1;
            while (j < ms.length && ms[j] === ms[j] && ts[j] - ts[j - 1] <= step * 1.5) j++;
            const q = [];
            for (let k = i; k < j; k++) {
                const w = ms.slice(Math.max(i, k - 1), Math.min(j, k + 2)).sort((a, b) => a - b);
                q.push(Math.round(w[w.length >> 1]));
            }
            const segs = [];
            let carry = -1;
            for (let k = 0; k < q.length;) {
                let e = k + 1;
                while (e < q.length && q[e] === q[k]) e++;
                const a = carry >= 0 ? carry : k;
                carry = -1;
                if (e - k < BAR_MIN && segs.length) segs[segs.length - 1].b = e;
                else if (e - k < BAR_MIN && e < q.length) carry = a;
                else if (segs.length && segs[segs.length - 1].m === q[k]) segs[segs.length - 1].b = e;
                else segs.push({ a, b: e, m: q[k] });
                k = e;
            }
            if (!segs.length && j - i >= BAR_MIN) segs.push({ a: 0, b: j - i, m: q[(j - i) >> 1] });
            for (const s of segs) {
                let sum = 0;
                for (let k = i + s.a; k < i + s.b; k++) sum += ms[k];
                bars.push({ t0: ts[i + s.a] - step / 2, t1: ts[i + s.b - 1] + step / 2, m: s.m, c: Math.round((sum / (s.b - s.a) - s.m) * 100) });
            }
            i = j;
        }
        return bars;
    }
    // t를 지나는(또는 t 뒤의 첫) 막대 자리
    function barIdx(t) {
        const bs = pit.bars;
        let a = 0, b = bs.length;
        while (a < b) { const m = (a + b) >> 1; if (bs[m].t1 < t) a = m + 1; else b = m; }
        return a;
    }
    function renderPitchMeta() {
        const d = pit.data, state = d ? d.state : 'loading';
        const range = $('p-range'), box = $('p-pitch');
        range.hidden = state === 'off' || state === 'loading';
        if (state === 'wait') range.innerHTML = '<span class="wait">음정 계산 중…</span>';
        else if (state === 'none' || (state === 'ready' && !d.sum)) range.innerHTML = '<span class="wait">목소리 음정을 찾지 못했어요</span>';
        else if (state === 'ready') range.innerHTML = `<span>음역 <b>${esc(d.sum.lo)} ~ ${esc(d.sum.hi)}</b></span><span>많이 낸 음 <b>${esc(d.sum.top)}</b></span>`;
        box.hidden = !(state === 'wait' || (state === 'ready' && d.sum));
        $('p-pitch-wait').hidden = state !== 'wait';
        if (state !== 'ready') $('p-note').innerHTML = '';
        syncAwake();
    }
    // 음정 그래프를 보는 동안은 화면을 켜 둠: 앱(1.67부터)은 LedgerApp.keepScreenOn, 브라우저는 Wake Lock
    const awake = { on: false, lock: null };
    function syncAwake() {
        const want = st.view === 'session' && !$('p-pitch').hidden && document.visibilityState === 'visible';
        if (app && app.keepScreenOn) {
            if (want !== awake.on) { try { app.keepScreenOn(want); } catch (e) { /* 예전 앱 */ } }
        } else if (navigator.wakeLock) {
            if (want && !awake.lock) {
                const p = navigator.wakeLock.request('screen').then(l => {
                    l.addEventListener('release', () => { if (awake.lock === p) awake.lock = null; });   // 화면을 내리면 저절로 풀림
                    return l;
                }).catch(() => { if (awake.lock === p) awake.lock = null; return null; });
                awake.lock = p;
            } else if (!want && awake.lock) {
                const p = awake.lock; awake.lock = null;
                p.then(l => l && l.release()).catch(() => {});
            }
        }
        awake.on = want;
    }
    // 정렬된 ts에서 t 이상인 첫 자리
    function pitchIdx(t) {
        const ts = pit.ts;
        let a = 0, b = ts.length;
        while (a < b) { const m = (a + b) >> 1; if (ts[m] < t) a = m + 1; else b = m; }
        return a;
    }
    function drawPitch(e) {
        const box = $('p-pitch');
        if (box.hidden || !pit.ts || box.offsetParent === null) return;
        const cv = $('p-pitch-c'), W = box.clientWidth, H = box.clientHeight, dpr = window.devicePixelRatio || 1;
        if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
        const c = cv.getContext('2d');
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
        c.clearRect(0, 0, W, H);
        const { lo, hi } = viewAt(e), row = H / (hi - lo + 1), y = m => H - (m - lo + 0.5) * row, m0 = Math.floor(lo), m1 = Math.ceil(hi);
        c.font = '9.5px sans-serif'; c.textBaseline = 'middle';
        for (let m = m0; m <= m1; m++) {
            if (BLACK.includes(((m % 12) + 12) % 12)) { c.fillStyle = '#F1F2F5'; c.fillRect(0, y(m) - row / 2, W, row); }
        }
        for (let m = m0; m <= m1; m++) {
            if (((m % 12) + 12) % 12) continue;
            c.fillStyle = '#D9DCE1'; c.fillRect(0, Math.round(y(m) + row / 2), W, 1);
            c.fillStyle = '#9CA3AF'; c.fillText(noteName(m), 4, y(m));
        }
        const e0 = e - PSPAN * PLEFT, x = t => (t - e0) / PSPAN * W, ts = pit.ts, ms = pit.ms, step = pit.data.step;
        // 흐린 선: 0.05초마다 계산한 그대로 (막대 뒤에서 음을 끌어올리고 흔든 모양만 보이게)
        c.lineWidth = 1.5; c.lineJoin = 'round'; c.lineCap = 'round';
        c.strokeStyle = 'rgba(30, 64, 175, .4)';
        c.beginPath();
        let pen = false;
        for (let k = Math.max(0, pitchIdx(e0 - 1)); k < ts.length && ts[k] <= e0 + PSPAN + 1; k++) {
            const m = ms[k];
            // 음 없음·빼낸 구간·건너뛴 시간(빼낸 구간 경계)에서 끊음
            if (m !== m || (k && ts[k] - ts[k - 1] > step * 1.5)) { pen = false; continue; }
            if (pen) c.lineTo(x(ts[k]), y(m)); else c.moveTo(x(ts[k]), y(m));
            pen = true;
        }
        c.stroke();
        // 음표 막대: 지난 곳은 진하게, 앞으로 올 곳은 흐리게 (지금 자리에서 나눔). 얇게(6px 이하) · 막대 사이 2px 띄움 (붙으면 덩어리로 보임)
        const bh = Math.max(3, Math.min(row * 0.42, 6)), br = Math.min(3, bh / 2), bs = pit.bars;
        for (let k = barIdx(e0 - 1); k < bs.length && bs[k].t0 <= e0 + PSPAN + 1; k++) {
            const b = bs[k], x0 = x(b.t0) + 1, x1 = Math.max(x(b.t1) - 1, x0 + 3), yy = y(b.m) - bh / 2, xn = Math.max(x0, Math.min(x1, x(e)));
            if (xn > x0) { c.fillStyle = '#1E40AF'; c.beginPath(); c.roundRect(x0, yy, xn - x0, bh, xn < x1 ? [br, 0, 0, br] : br); c.fill(); }
            if (x1 > xn) { c.fillStyle = '#A5B4CF'; c.beginPath(); c.roundRect(xn, yy, x1 - xn, bh, xn > x0 ? [0, br, br, 0] : br); c.fill(); }
        }
        const px = Math.round(x(e)) + 0.5;
        c.fillStyle = '#DC2626'; c.fillRect(px - 0.75, 0, 1.5, H);
        // 지금 음: 지금 자리를 지나는 막대 (막대 안에서는 음 이름·센트가 바뀌지 않음)
        const bk = barIdx(e), bar = bk < bs.length && bs[bk].t0 <= e ? bs[bk] : null;
        if (bar) {
            c.beginPath(); c.arc(x(e), y(bar.m), 4, 0, Math.PI * 2); c.fillStyle = '#DC2626'; c.fill();
            c.lineWidth = 1.5; c.strokeStyle = '#fff'; c.stroke();
        }
        const note = $('p-note');
        let html;
        if (!bar) html = '쉬는 중';
        else {
            const n = bar.m, cents = bar.c;
            const cls = Math.abs(cents) <= 15 ? 'ok' : cents > 0 ? 'hi' : 'lo';
            html = `<b>${noteName(n)}</b><span class="c ${cls}">${cls === 'ok' ? '정확' : cents > 0 ? `▲ +${cents}` : `▼ ${cents}`}</span>`;
        }
        if (note.innerHTML !== html) { note.innerHTML = html; note.classList.toggle('rest', !bar); }
    }
    // 누르면 그 자리로, 끌면 끈 만큼 앞뒤로 (오른쪽으로 끌면 앞으로 = 지난 곳)
    const pdrag = { on: false, x0: 0, e0: 0, moved: false };
    function pitchSeekTo(e) {
        const g = cur();
        if (!g) return;
        st.preview = null;
        seekTo(Math.min(rawOf(g, Math.max(0, Math.min(g.length, e))), g.end - 0.1));
        updateProgress();
    }
    $('p-pitch').addEventListener('pointerdown', ev => {
        const g = cur();
        if (!g) return;
        Object.assign(pdrag, { on: true, x0: ev.clientX, e0: Math.max(0, Math.min(g.length, effOf(g, nowT()))), moved: false });
        $('p-pitch').setPointerCapture(ev.pointerId);
    });
    $('p-pitch').addEventListener('pointermove', ev => {
        if (!pdrag.on) return;
        const dx = ev.clientX - pdrag.x0;
        if (Math.abs(dx) > 6) pdrag.moved = true;
        if (pdrag.moved) pitchSeekTo(pdrag.e0 - dx / $('p-pitch').clientWidth * PSPAN);
    });
    $('p-pitch').addEventListener('pointerup', ev => {
        if (pdrag.on && !pdrag.moved) {
            const rect = $('p-pitch').getBoundingClientRect();
            pitchSeekTo(pdrag.e0 + ((ev.clientX - rect.left) / rect.width - PLEFT) * PSPAN);
        }
        pdrag.on = false;
    });
    $('p-pitch').addEventListener('pointercancel', () => { pdrag.on = false; });
    // ---- 목록 아래 작은 재생 줄: 목록 화면이고 듣던 녹음(st.s)이 있으면. 재생·이전·다음은 듣기 화면 단추와 같고, 곡 이름을 누르면 듣기 화면으로
    function renderDock() {
        if (st.view === 'list' && st.shuffle && !st.s) return;   // 랜덤 다음 곡의 녹음을 읽는 동안은 줄을 그대로 (깜빡이지 않게)
        const g = st.s && cur(), on = st.view === 'list' && !!g && (isFolder() ? loadedSong >= 0 : !!audio.getAttribute('src'));
        if ($('dock').hidden === on) { $('dock').hidden = !on; document.body.classList.toggle('has-dock', on); }
        if (!on) return;
        const e = Math.max(0, Math.min(g.length, effOf(g, nowT()))), sh = st.shuffle;
        $('d-title').textContent = `${g.n} · ${songName(g)}`;
        $('d-sub').textContent = [sh ? `랜덤 ${sh.pos + 1}/${sh.q.length}` : '', nameOf(st.s.session), `${clock(e)} / ${clock(g.length)}`].filter(Boolean).join(' · ');
        $('d-pg').style.width = `${(g.length > 0 ? e / g.length * 100 : 0).toFixed(1)}%`;
        $('d-play-i').innerHTML = audio.paused ? '<path d="M8 5l11 7-11 7z"/>' : '<path d="M8 5v14M16 5v14"/>';
        $('d-play').setAttribute('aria-label', audio.paused ? '재생' : '일시정지');
    }
    // 재생: 빼낸 구간은 건너뜀. 경계·구간 창의 들어보기(st.preview)는 그 창이 정한 대로
    function playFrom(t) {
        const c = cutAt(t);
        if (c) t = c.end;
        st.preview = null;
        seekTo(t);
        setSong(songAt(t));
        updateProgress();
        audio.play().catch(() => { /* 사용자가 누르기 전 */ });
    }
    function seekTo(t) { setT(t); }
    function tick() {
        if (!st.s) return;
        if (st.pendingSeek != null) return;   // 새 파일이 아직 안 열려 옮길 자리를 기다리는 중: 0초를 보고 곡을 바꾸거나 '곡 끝'으로 착각하지 않게
        const t = nowT();
        if (st.preview) {
            const p = st.preview;
            if (p.jumpAt != null && t >= p.jumpAt && t < p.jumpTo) { setT(p.jumpTo); return; }
            if (t >= p.until) { audio.pause(); st.preview = null; }
        } else if (!audio.paused) {
            // 한 곡만: 지금 곡이 끝나면(끝이 빼낸 구간이면 그 앞에서) 멈추고 그 곡 끝에 둠 → 재생을 누르면 그 곡 처음부터
            const g = cur(), end = g ? songEnd(g) : dur();
            // 끝을 막 지난 때만 (다른 곡으로 옮긴 경우는 아래에서 지금 곡을 바꿈)
            if (g && t >= end - 0.06 && t < end + 0.6) {
                audio.pause(); setT(Math.max(g.start, end - 0.15)); updateProgress();
                if (st.shuffle) shufStep(1);   // 전체 랜덤: 다음 곡(다른 녹음일 수도)으로
                return;
            }   // 경계에 너무 붙으면 다음 곡으로 보여서 조금 앞
            const c = cutAt(t);
            if (c) { if (c.end >= dur() - 0.2) audio.pause(); else setT(c.end); return; }
        }
        const i = isFolder() ? Math.max(0, loadedSong) : songAt(t);   // 폴더 녹음은 올린 곡 파일이 지금 곡
        if (i !== st.songIdx) setSong(i); else updateProgress();
    }
    // ---- 볼륨 (0~200%, 이 기기에 기억): 100% 아래는 audio.volume, 100%를 넘기면 그때부터 Web Audio의 GainNode로 키움
    //      (한 번 GainNode로 보내면 되돌릴 수 없어 그 뒤로는 gain만 바꿈). 휴대폰 볼륨 단추는 휴대폰 전체 소리 그대로
    const vol = { level: Math.max(0, Math.min(200, Number(storageGet('karaoke_vol', '100')) || 0)), muted: storageGet('karaoke_mute', '') === '1', ctx: null, gain: null };
    if (!Number.isFinite(vol.level)) vol.level = 100;
    function boostGraph() {
        if (vol.gain) return true;
        try {
            const AC = window.AudioContext || window.webkitAudioContext;
            vol.ctx = new AC();
            vol.gain = vol.ctx.createGain();
            vol.ctx.createMediaElementSource(audio).connect(vol.gain);
            vol.gain.connect(vol.ctx.destination);
            return true;
        } catch (e) { vol.gain = null; return false; }   // Web Audio를 못 쓰면 100%까지만
    }
    function applyVolume() {
        const v = vol.muted ? 0 : vol.level;
        if (v > 100 && !vol.gain) boostGraph();
        if (vol.gain) {
            audio.volume = 1;
            vol.gain.gain.value = v / 100;
            if (vol.ctx.state === 'suspended') vol.ctx.resume().catch(() => {});
        } else audio.volume = Math.min(1, v / 100);
        const r = $('v-range');
        r.value = String(vol.level);
        r.style.setProperty('--va', `${Math.min(vol.level, 100) / 2}%`);
        r.style.setProperty('--vb', `${vol.level / 2}%`);
        $('v-pct').textContent = vol.muted ? '끔' : `${vol.level}%`;
        $('v-pct').classList.toggle('boost', !vol.muted && vol.level > 100);
        $('v-mute').classList.toggle('off', vol.muted || vol.level === 0);
        $('v-mute').setAttribute('aria-pressed', vol.muted ? 'true' : 'false');
        $('v-mute').setAttribute('aria-label', vol.muted ? '소리 켜기' : '음소거');
        $('v-icon').innerHTML = vol.muted || vol.level === 0 ? '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M17 9l5 6M22 9l-5 6"/>'
            : '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16 9a4 4 0 0 1 0 6"/>' + (vol.level > 60 ? '<path d="M18.5 6.5a7.5 7.5 0 0 1 0 11"/>' : '');
    }
    $('v-range').addEventListener('input', e => {
        vol.level = Math.max(0, Math.min(200, Number(e.target.value) || 0));
        vol.muted = false;
        storageSet('karaoke_vol', String(vol.level)); storageSet('karaoke_mute', null);
        applyVolume();
    });
    $('v-mute').addEventListener('click', () => {
        vol.muted = !vol.muted;
        if (!vol.muted && vol.level === 0) vol.level = 100;   // 0에서 켜면 원래 크기로
        storageSet('karaoke_mute', vol.muted ? '1' : null); storageSet('karaoke_vol', String(vol.level));
        applyVolume();
    });
    audio.addEventListener('play', () => { if (vol.ctx && vol.ctx.state === 'suspended') vol.ctx.resume().catch(() => {}); });
    window.karaokeVolume = () => ({ level: vol.level, muted: vol.muted, element: audio.volume, gain: vol.gain ? vol.gain.gain.value : null });
    applyVolume();

    audio.addEventListener('loadedmetadata', () => { if (st.pendingSeek != null) { audio.currentTime = st.pendingSeek; st.pendingSeek = null; } });
    audio.addEventListener('timeupdate', tick);
    let tickTimer = null;
    function setPlayIcon() {
        const icon = audio.paused ? '<path d="M8 5l11 7-11 7z"/>' : '<path d="M8 5v14M16 5v14"/>';
        $('p-play-i').innerHTML = icon;
        $('p-play').setAttribute('aria-label', audio.paused ? '재생' : '일시정지');
        clearInterval(tickTimer);
        if (!audio.paused) tickTimer = setInterval(tick, 50);   // 빼낸 구간 건너뛰기·곡 끝에서 멈추기를 정확히 (다음 곡이 들리지 않게) 자주
        markPlaying();
        renderDock();
    }
    audio.addEventListener('play', setPlayIcon);
    audio.addEventListener('pause', setPlayIcon);

    // ---- 휴대폰 재생 컨트롤러 (앱 1.43부터, 알림바·잠금 화면·이어폰 단추): 재생 상태를 알리고 누른 단추를 받음
    const canMedia = !!(app && app.karaokeMedia);
    function mediaSync() {
        if (!canMedia) return;
        const g = cur();
        try {
            if (!st.s || !g || !audio.getAttribute('src')) { app.karaokeMedia('null'); return; }
            app.karaokeMedia(JSON.stringify({ playing: !audio.paused, title: `${g.n} · ${songName(g)}`, artist: nameOf(st.s.session),
                position: Math.max(0, Math.min(g.length, effOf(g, nowT()))), duration: g.length }));
        } catch (e) { /* 예전 앱 */ }
    }
    ['play', 'pause', 'seeked', 'ended'].forEach(t => audio.addEventListener(t, mediaSync));
    window.karaokeMediaCmd = (cmd, arg) => {
        if (!st.s) return;
        if (cmd === 'play') { if (audio.paused) togglePlay(); }
        else if (cmd === 'pause') audio.pause();
        else if (cmd === 'next') $('p-next').click();
        else if (cmd === 'prev') $('p-prev').click();
        else if (cmd === 'fwd') seekBy(10);
        else if (cmd === 'back') seekBy(-10);
        else if (cmd === 'seek') {
            // 컨트롤러의 진행바는 지금 곡 안 시간 (빼낸 구간을 뺀)
            const g = cur();
            if (g) { st.preview = null; seekTo(Math.min(rawOf(g, Math.max(0, +arg || 0)), songEnd(g) - 0.1)); updateProgress(); }
        }
        mediaSync();
    };
    try { if (canMedia) app.karaokeMedia('null'); } catch (e) { /* 예전 앱 */ }   // 페이지를 다시 읽었으면 지난 컨트롤러는 닫음
    audio.addEventListener('error', () => { st.pendingSeek = null; if (st.s) $(st.view === 'edit' ? 'e-msg' : 's-msg').textContent = '녹음 파일을 열지 못했어요'; });
    function togglePlay() {
        if (!audio.paused) { audio.pause(); return; }
        st.preview = null;
        const g = cur(), t = nowT();
        // 곡 끝까지 들었으면(녹음 끝 포함) 그 곡 처음부터
        if (g && (audio.ended || !audio.getAttribute('src') || t < g.start - 0.5 || t >= songEnd(g) - 0.3)) playFrom(g.start);
        else audio.play().catch(() => { $('s-msg').textContent = '재생하지 못했어요'; });
    }
    function seekBy(d) {
        let t = Math.max(0, Math.min(dur() - 0.2, nowT() + d));
        for (let c = cutAt(t), k = 0; c && k < 20; c = cutAt(t), k++) t = d < 0 ? Math.max(0, c.start - 0.1) : c.end;
        st.preview = null;
        seekTo(t);
        setSong(songAt(t));
        updateProgress();
        if (audio.paused) audio.play().catch(() => {});
    }
    $('p-play').addEventListener('click', togglePlay);
    $('d-play').addEventListener('click', togglePlay);
    $('d-prev').addEventListener('click', () => $('p-prev').click());
    $('d-next').addEventListener('click', () => $('p-next').click());
    $('d-open').addEventListener('click', () => { if (st.s) go(`#s-${st.s.session.id}`); });   // 곡 주소(#s-id-곡id)로 가면 그 곡 처음부터라 녹음 주소로
    $('p-back10').addEventListener('click', () => seekBy(-10));
    $('p-fwd10').addEventListener('click', () => seekBy(10));
    $('p-prev').addEventListener('click', () => {
        const g = cur();
        if (!g) return;
        // 랜덤 재생 중: 곡 앞부분이면 랜덤 순서의 앞 곡, 아니면 이 곡 처음
        if (st.shuffle) { if (effOf(g, nowT()) < 3 && st.shuffle.pos > 0) shufStep(-1); else playFrom(g.start); return; }
        // 곡 앞부분(3초 안)이면 앞 곡으로, 아니면 이 곡 처음으로
        const i = effOf(g, nowT()) < 3 ? Math.max(0, st.songIdx - 1) : st.songIdx;
        playFrom(st.s.items[i].start);
    });
    $('p-next').addEventListener('click', () => {
        if (st.shuffle) { shufStep(1); return; }
        if (st.s && st.songIdx + 1 < st.s.items.length) playFrom(st.s.items[st.songIdx + 1].start);
    });

    // ---- 키보드 단축키 (PC): 듣기·편집 화면에서 단추와 똑같이. 글 쓰는 칸·아래 창·이름 바꾸기·파형 끌기 중에는 쉼
    //      글자 키는 e.code로 (한글 입력 상태여도 K·M). 누르면 파형 위에 잠깐 표시, 눌린 단추도 잠깐 표시
    const KBD_ICON = {
        play: '<path d="M8 5l11 7-11 7z" fill="#fff"/>', pause: '<path d="M8 5v14M16 5v14"/>',
        back: '<path d="M4 12a8 8 0 1 0 2.5-5.8M4 4v4h4"/>', fwd: '<path d="M20 12a8 8 0 1 1-2.5-5.8M20 4v4h-4"/>',
        prev: '<path d="M19 5l-9 7 9 7zM6 5v14"/>', next: '<path d="M5 5l9 7-9 7zM18 5v14"/>',
        vol: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16 9a4 4 0 0 1 0 6"/>',
        volHi: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a7.5 7.5 0 0 1 0 11"/>',
        mute: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M17 9l5 6M22 9l-5 6"/>',
    };
    function kbdFlash(icon, text, red) {
        let el = $('kbd-flash');
        if (!el) { el = document.createElement('div'); el.id = 'kbd-flash'; el.className = 'kbd-flash'; el.setAttribute('aria-live', 'polite'); $('player').appendChild(el); }
        const w = $('wave');
        el.style.top = `${w.offsetTop + w.offsetHeight / 2}px`;
        el.innerHTML = (icon ? `<svg viewBox="0 0 24 24" aria-hidden="true">${KBD_ICON[icon]}</svg>` : '') + `<span></span>`;
        el.lastChild.textContent = text;
        el.classList.toggle('red', !!red);
        el.hidden = false;
        clearTimeout(kbdFlash.t);
        kbdFlash.t = setTimeout(() => { el.hidden = true; }, 800);
    }
    function kbdHit(id) {
        const b = $(id);
        b.classList.add('kbd-hit');
        clearTimeout(b._kbdT);
        b._kbdT = setTimeout(() => b.classList.remove('kbd-hit'), 250);
    }
    function kbdHelp() {
        const k = s => `<kbd>${s}</kbd>`;
        openSheet('키보드 단축키', `<table class="kbd-keys">
            <tr><td>${k('Space')}<span class="or">또는</span>${k('K')}</td><td>재생 · 일시정지</td></tr>
            <tr><td>${k('←')} ${k('→')}</td><td>10초 뒤로 · 앞으로</td></tr>
            <tr><td>${k('Shift')}+${k('←')} ${k('→')}</td><td>이전 곡 · 다음 곡<span class="sub">곡 앞 3초 안이면 앞 곡, 아니면 이 곡 처음</span></td></tr>
            <tr><td>${k('↑')} ${k('↓')}</td><td>볼륨 10%씩 (0~200%)</td></tr>
            <tr><td>${k('M')}</td><td>소리 끄기 · 켜기</td></tr>
            <tr><td>${k('Home')}</td><td>지금 곡 처음부터</td></tr>
            <tr><td>${k('?')}</td><td>이 목록</td></tr></table>
            <p class="hint-line">글을 쓰는 칸에 있을 때는 키가 글로 들어가요. 바깥을 한 번 누르거나 Esc를 누른 뒤 쓰면 돼요.</p>`);
    }
    $('kbd-help').addEventListener('click', kbdHelp);
    function kbdSkip(d) {
        const before = st.s && st.s.session.id, idx = st.songIdx, shuf = !!st.shuffle;
        $(d > 0 ? 'p-next' : 'p-prev').click();
        kbdHit(d > 0 ? 'p-next' : 'p-prev');
        const g = cur(), same = st.s && st.s.session.id === before;
        const label = d > 0 ? '다음 곡' : '이전 곡';
        if (same && g && st.songIdx !== idx) kbdFlash(d > 0 ? 'next' : 'prev', `${label} · ${g.n} · ${songName(g)}`);
        else if (shuf || !same) kbdFlash(d > 0 ? 'next' : 'prev', label);
        else if (d < 0) kbdFlash('prev', '곡 처음부터');
        else kbdFlash('', '마지막 곡이에요');
    }
    document.addEventListener('keydown', e => {
        if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
        if ((st.view !== 'session' && st.view !== 'edit') || !st.s || !cur()) return;
        if (!$('sheet-wrap').hidden || st.renaming != null || waveSeek.drag) return;
        const t = e.target;
        if (t && t.closest && t.closest('input, textarea, select, [contenteditable=""], [contenteditable="true"]')) return;
        const code = e.code, key = e.key;
        if (code === 'Space' || code === 'KeyK') {
            const wasPaused = audio.paused;
            togglePlay(); kbdHit('p-play');
            kbdFlash(wasPaused ? 'play' : 'pause', wasPaused ? '재생' : '일시정지');
        } else if ((key === 'ArrowLeft' || key === 'ArrowRight') && e.shiftKey) {
            kbdSkip(key === 'ArrowRight' ? 1 : -1);
        } else if (key === 'ArrowLeft' || key === 'ArrowRight') {
            const f = key === 'ArrowRight';
            seekBy(f ? 10 : -10); kbdHit(f ? 'p-fwd10' : 'p-back10');
            kbdFlash(f ? 'fwd' : 'back', f ? '10초 앞으로' : '10초 뒤로');
        } else if (key === 'ArrowUp' || key === 'ArrowDown') {
            if (e.shiftKey) return;
            vol.level = Math.max(0, Math.min(200, Math.round(vol.level / 10) * 10 + (key === 'ArrowUp' ? 10 : -10)));
            vol.muted = false;
            storageSet('karaoke_vol', String(vol.level)); storageSet('karaoke_mute', null);
            applyVolume();
            kbdFlash(vol.level === 0 ? 'mute' : vol.level > 60 ? 'volHi' : 'vol', `볼륨 ${vol.level}%${vol.level > 100 ? ' · 키움' : ''}`, vol.level > 100);
        } else if (code === 'KeyM' && !e.shiftKey) {
            $('v-mute').click();
            kbdFlash(vol.muted ? 'mute' : 'volHi', vol.muted ? '소리 끔' : `소리 켬 · ${vol.level}%`);
        } else if (key === 'Home' && !e.shiftKey) {
            playFrom(cur().start); kbdHit('p-play');
            kbdFlash('prev', '곡 처음부터');
        } else if (key === '?' || (code === 'Slash' && e.shiftKey)) {
            kbdHelp();
        } else return;
        e.preventDefault();
    });
    window.karaokeKbdFlash = () => { const el = $('kbd-flash'); return el && !el.hidden ? el.textContent : null; };

    // ---- 전체 랜덤 재생: 모든 녹음의 곡(목록이 준 songs)을 섞어 하나씩. 다른 녹음의 곡이면 그 녹음을 열고 그 곡부터
    //      (화면 기록은 바꿔치기라 뒤로 = 목록). 목록으로 돌아오면 화면은 그대로 두고 아래 재생 줄로 이어 들음.
    //      한 바퀴 돌면 멈춤. 편집으로 가거나 '랜덤 끄기'면 끝
    const SHUF_MODES = { all: ['모든 곡', () => true], fav: ['즐겨찾기 곡', x => x.f], titled: ['제목 있는 곡', x => !!x.t] };
    const shufPool = mode => ((st.list && st.list.songs) || []).filter(SHUF_MODES[mode][1]);
    function renderShufBtn() {
        const n = shufPool('all').length;
        $('shuf').hidden = !n;
        $('shuf-n').textContent = `${n}곡`;
    }
    function shufStart(mode) {
        const q = shufPool(mode).slice();
        if (!q.length) return;
        for (let i = q.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [q[i], q[j]] = [q[j], q[i]]; }
        st.shuffle = { mode, q, pos: 0, at: 0 };
        shufPlay(true);
    }
    function shufPlay(start) {
        const it = st.shuffle.q[st.shuffle.pos];
        renderShuf();
        if (st.view === 'session' && st.s && st.s.session.id === it.s) {
            const g = st.s.items.find(x => x.id === it.id);
            if (g) { history.replaceState(null, '', `#s-${it.s}-${it.id}`); playFrom(g.start); return; }   // 같은 녹음이어도 주소는 지금 곡으로
        }
        if (st.view === 'list' && !start) { openSession(it.s, it.id); return; }   // 처음 시작은 듣기 화면으로   // 목록에서 듣는 중: 화면은 그대로, 재생 줄만 바뀜
        const hash = `#s-${it.s}-${it.id}`;
        if (st.view === 'session') history.replaceState(null, '', hash); else history.pushState(null, '', hash);
        applyHash();
    }
    function shufStep(d) {
        const sh = st.shuffle;
        if (!sh || Date.now() - sh.at < 700) return;   // 곡 끝(시계)과 ended가 겹쳐도 한 번만
        sh.at = Date.now();
        if (sh.pos + d >= sh.q.length) {   // 한 바퀴 다 들음
            audio.pause();
            const n = sh.q.length;
            shufStop();
            $('s-msg').textContent = `랜덤 재생 ${n}곡을 다 들었어요`;
            return;
        }
        sh.pos = Math.max(0, sh.pos + d);
        shufPlay();
    }
    function shufStop() {
        st.shuffle = null;
        renderShuf();
    }
    function renderShuf() {
        const sh = st.shuffle;
        $('shuf-bar').hidden = !sh;
        $('p-nextup').hidden = !sh;
        if (!sh) return;
        $('shuf-pos').textContent = `${SHUF_MODES[sh.mode][0]} 랜덤 ${sh.pos + 1} / ${sh.q.length}`;
        const nx = sh.q[sh.pos + 1], s = nx && st.list && st.list.sessions.find(x => x.id === nx.s);
        $('p-nextup').textContent = nx ? `다음: ${nx.t || '제목 없음'}${s ? ` · ${shortDay(s.started_at)}` : ''}` : '마지막 곡이에요';
    }
    audio.addEventListener('ended', () => { if (st.shuffle && !st.preview) shufStep(1); });   // 녹음·곡 파일 끝
    $('shuf-off').addEventListener('click', shufStop);
    $('shuf-go').addEventListener('click', () => shufStart('all'));
    $('shuf-menu').addEventListener('click', () => {
        openSheet('랜덤 재생', Object.entries(SHUF_MODES).map(([k, [name]]) => {
            const n = shufPool(k).length;
            return `<button type="button" class="opt" data-shuf="${k}"${n ? '' : ' disabled'}>${name}${k === 'all' ? ' 섞기' : '만'}<small>${n}곡</small></button>`;
        }).join(''));
        $('sheet-body').addEventListener('click', e => {
            const b = e.target.closest('[data-shuf]');
            if (b && !b.disabled) { closeSheet(); shufStart(b.dataset.shuf); }
        });
    });
    window.karaokeShuffle = () => st.shuffle && { mode: st.shuffle.mode, pos: st.shuffle.pos, ids: st.shuffle.q.map(x => x.id) };
    // 파형을 누르거나 끌면 그 자리로
    function waveSeek(e) {
        const g = cur(), rect = $('wave').getBoundingClientRect();
        if (!g || !rect.width) return;
        const f = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
        st.preview = null;
        seekTo(Math.min(rawOf(g, g.length * f), g.end - 0.1));
        updateProgress();
    }
    $('wave').addEventListener('pointerdown', e => { waveSeek(e); $('wave').setPointerCapture(e.pointerId); waveSeek.drag = true; });
    $('wave').addEventListener('pointermove', e => { if (waveSeek.drag) waveSeek(e); });
    // 놓아도 재생을 시작하지 않음 (멈춰 있으면 자리만 옮김, 재생 중이면 그 자리부터 계속)
    $('wave').addEventListener('pointerup', () => { waveSeek.drag = false; });
    $('wave').addEventListener('pointercancel', () => { waveSeek.drag = false; });
    window.addEventListener('resize', () => { if (st.view === 'session' || st.view === 'edit') drawWave(true); });
    // 곡 줄을 누르면 그 곡부터
    $('songs').addEventListener('click', e => {
        const row = e.target.closest('[data-g]');
        if (row) playFrom(st.s.items[+row.dataset.g].start);
    });

    // ==========================================
    // 고치기 (되돌리기 알림)
    // ==========================================
    function showMsg(text) {
        $(!$('sheet-wrap').hidden ? 'sheet-msg' : st.view === 'edit' ? 'e-msg' : 's-msg').textContent = text;
    }
    async function edit(action, params, msg) {
        const before = snap(), sid = st.s.session.id;
        const { status, data } = await act(action, params);
        if (status !== 200) { showMsg(msgOf(data)); return false; }
        if (!st.s || st.s.session.id !== sid) return true;
        $('s-msg').textContent = ''; $('e-msg').textContent = '';
        applyData(data);
        if (msg) toast(msg, { id: sid, ...before });
        return true;
    }
    let toastTimer = null, toastUndo = null;
    function toast(text, undo) {
        $('toast-text').textContent = text;
        $('toast-undo').hidden = !undo;
        toastUndo = undo || null;
        $('toast').hidden = false;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { $('toast').hidden = true; toastUndo = null; }, undo ? 7000 : 2500);
    }
    $('toast-undo').addEventListener('click', async () => {
        const undo = toastUndo;
        $('toast').hidden = true;
        if (!undo) return;
        const { status, data } = undo.fn ? await undo.fn() : await act('restore', undo);
        if (status !== 200) { showMsg(msgOf(data)); return; }
        if (st.s && st.s.session.id === (undo.id || data.session.id)) applyData(data);
        if (st.aiSheet) aiSheet();
        toast('되돌렸어요');
    });
    // 재생 위치에서 바로: 여기서 나누기 · 구간 빼기 · 경계를 여기로 (편집 화면 재생 칸 아래 칩)
    document.addEventListener('click', e => {
        const b = e.target.closest('[data-tool]');
        if (!b || !st.s) return;
        const t = round1(nowT());
        if (b.dataset.tool === 'split') edit('split', { id: st.s.session.id, at: t }, `${clock(t)}에서 곡을 나눴어요`);
        else if (b.dataset.tool === 'cut') cutSheet({ start: t, end: Math.min(dur(), t + 15) });
        else if (b.dataset.tool === 'here') {
            // 가장 가까운 경계(첫 곡 시작 빼고)를 지금 자리로
            const items = st.s.items;
            let best = -1;
            for (let i = 1; i < items.length; i++) if (best < 0 || Math.abs(items[i].start - t) < Math.abs(items[best].start - t)) best = i;
            if (best < 0) { showMsg('옮길 경계가 없어요 · 먼저 곡을 나눠 주세요'); return; }
            edit('song-start', { song: items[best].id, start: t }, `${best}번 → ${best + 1}번 경계를 ${clock(t)}로 옮겼어요`);
        }
    });
    $('p-star').addEventListener('click', () => { const g = cur(); if (g) edit('song-fav', { song: g.id, on: !g.favorite }); });

    // ==========================================
    // 편집 화면
    // ==========================================
    function markPlaying() {
        if (st.view !== 'edit') return;
        $('edit-rows').querySelectorAll('.erow').forEach(row => {
            const i = +row.dataset.i, on = i === st.songIdx, no = row.querySelector('.no');
            row.classList.toggle('play', on);
            no.innerHTML = on && !audio.paused ? SVG_SPK : String(st.s.items[i].n);
        });
    }
    function renderEdit() {
        const items = st.s.items, cuts = cutsOf();
        // 제목만 바뀌었으면 다시 그리지 않음 (입력 중인 칸이 그대로 남게)
        const folder = isFolder();
        $('edit-view').classList.toggle('folder', folder);   // 폴더 녹음: 나누기·빼기 칩과 경계·빼기 줄을 숨김 (CSS)
        const sig = JSON.stringify([items.map(g => [g.id, g.start, g.length, g.favorite]), cuts, st.s.suggest, folder]);
        if (renderEdit.sig !== sig || !$('edit-rows').children.length) {
            renderEdit.sig = sig;
            const focusId = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.title : null;
            let html = '';
            items.forEach((g, i) => {
                html += `<div class="erow" data-i="${i}"><button type="button" class="no" data-play="${i}" aria-label="${g.n}번 곡 처음부터">${g.n}</button>`
                    + `<input data-title="${g.id}" value="${esc(g.title)}" placeholder="${folder ? '곡 제목 (파일 이름)' : '곡 제목'}" maxlength="60" enterkeyhint="done">`
                    + `<span class="len">${clock(g.length)}</span>`
                    + `<button type="button" class="ic${g.favorite ? ' on' : ''}" data-fav="${g.id}" aria-label="즐겨찾기" aria-pressed="${g.favorite}">${SVG_STAR}</button>`
                    + (folder ? '' : `<button type="button" class="ic del" data-rm="${g.id}" aria-label="${g.n}번 곡 전체 빼기">${SVG_CUT}</button>`) + '</div>';
                cuts.filter(c => c.start >= g.start && c.start < g.end).forEach(c => {
                    html += `<div class="cutrow"><span class="grow">✂ 빼낸 구간 ${clock(c.start)}–${clock(c.end)} (${clock(c.end - c.start)})${c.label ? ` · ${esc(c.label)}` : ''}</span>`
                        + `<button type="button" class="chip" data-cutfix="${c.id}">고치기</button><button type="button" class="chip" data-cutback="${c.id}">되살리기</button></div>`;
                });
                const next = items[i + 1];
                if (next && !folder) html += `<div class="ebnd"><span class="t">${clock(next.start)}</span><span class="ln"></span>`
                    + `<button type="button" class="chip" data-bnd="${i + 1}">경계 옮기기</button><button type="button" class="chip red" data-merge="${next.id}">합치기</button></div>`;
            });
            $('edit-rows').innerHTML = html;
            if (focusId) { const el = $('edit-rows').querySelector(`[data-title="${focusId}"]`); if (el) el.focus(); }
        } else {
            $('edit-rows').querySelectorAll('[data-title]').forEach(el => {
                const g = items.find(x => String(x.id) === el.dataset.title);
                if (g && el !== document.activeElement) el.value = g.title;
            });
        }
        const sg = isFolder() ? [] : st.s.suggest || [];
        $('sugg').hidden = !sg.length;
        $('sugg-text').textContent = `곡 사이 조용한 구간 ${sg.length}곳 (${minutes(sg.reduce((n, x) => n + x.end - x.start, 0))})`;
        renderAi();
        renderRecent();
        markPlaying();
    }
    // 최근에 부른 곡: 누르면 고르던 곡(없으면 제목 없는 첫 곡)의 제목으로
    function recentTarget() {
        const items = st.s.items;
        const last = items.find(g => g.id === st.lastTitle);
        return last || items.find(g => !g.title) || null;
    }
    function renderRecent() {
        const list = (st.s.recent || []), target = recentTarget();
        $('recent-wrap').hidden = !list.length;
        $('recent-hint').textContent = target ? `최근에 부른 곡 · 누르면 ${target.n}번 제목으로` : '최근에 부른 곡';
        $('recent').innerHTML = list.map(t => `<button type="button" class="chip" data-recent="${esc(t)}">${esc(t)}</button>`).join('');
    }
    $('edit-rows').addEventListener('focusin', e => {
        const el = e.target.closest('[data-title]');
        if (el) { st.lastTitle = +el.dataset.title; renderRecent(); }
    });
    $('edit-rows').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches('[data-title]')) e.target.blur(); });
    $('edit-rows').addEventListener('change', e => {
        const el = e.target.closest('[data-title]');
        if (!el) return;
        const g = st.s.items.find(x => String(x.id) === el.dataset.title);
        if (g && el.value.trim() !== g.title) edit('song-title', { song: g.id, title: el.value.trim() });
    });
    $('edit-rows').addEventListener('click', e => {
        const t = e.target.closest('button');
        if (!t) return;
        const d = t.dataset, g = id => st.s.items.find(x => x.id === +id);
        if (d.play != null) playFrom(st.s.items[+d.play].start);
        else if (d.fav) edit('song-fav', { song: +d.fav, on: !g(d.fav).favorite });
        else if (d.rm) edit('song-remove', { song: +d.rm }, `${g(d.rm).n}번 곡을 뺐어요`);
        else if (d.merge) edit('merge', { song: +d.merge }, `${g(d.merge).n}번 곡을 앞 곡과 합쳤어요`);
        else if (d.bnd) boundarySheet(+d.bnd);
        else if (d.cutback) edit('cut-remove', { cut: +d.cutback }, '구간을 되살렸어요');
        else if (d.cutfix) { const c = cutsOf().find(x => x.id === +d.cutfix); if (c) cutSheet({ start: c.start, end: c.end, cut: c }); }
    });
    $('recent').addEventListener('click', e => {
        const b = e.target.closest('[data-recent]'), target = recentTarget();
        if (!b || !target) return;
        st.lastTitle = target.id;
        edit('song-title', { song: target.id, title: b.dataset.recent }, `${target.n}번 제목을 '${b.dataset.recent}'(으)로 넣었어요`);
    });
    $('sugg-go').addEventListener('click', suggestSheet);

    $('s-edit').addEventListener('click', () => { if (st.s) go(`#e-${st.s.session.id}`); });
    const backToListen = () => { if (st.s) go(`#s-${st.s.session.id}`); };
    $('e-back').addEventListener('click', backToListen);
    $('e-done').addEventListener('click', backToListen);

    // ==========================================
    // AI 정리 (Gemini가 녹음을 듣고 노래 아닌 구간·곡 경계·제목 제안, 서버 karaoke_ai.py)
    // ==========================================
    const autoTitle = t => !t.now && t.sure !== 'low';   // 모두 적용에 들어가는 제목 (빈 곡에 확신 높은 것)
    const aiCount = a => (a.cuts || []).length + (a.splits || []).length + (a.titles || []).length;
    function aiSummary(a, forAll) {
        const out = [], c = a.cuts || [], t = (a.titles || []).filter(x => !forAll || autoTitle(x));
        if (c.length) out.push(`뺄 구간 ${c.length}곳 (${clock(c.reduce((n, x) => n + x.end - x.start, 0))})`);
        if ((a.splits || []).length) out.push(`새 곡 경계 ${a.splits.length}곳`);
        if (t.length) out.push(`곡 제목 ${t.length}곡`);
        return out.join(' · ');
    }
    let aiTimer = null;
    function renderAi() {
        const a = st.s && !isFolder() ? st.s.ai : null;
        $('ai-box').hidden = !a;
        clearTimeout(aiTimer); aiTimer = null;
        if (!a) return;
        let text, btn = '', btn2 = '';
        if (a.status === 'running') {
            text = a.phase === 'titles' ? `AI가 곡 제목을 찾는 중… (${a.done}/${a.total}곡 · 가사를 받아써 검색)`
                : `AI가 노래 부분을 찾는 중…${a.total ? ` (${a.done}/${a.total} 조각 · 20분 조각마다 1~2분)` : ''}`;
        } else if (a.status === 'error') { text = a.error || 'AI가 듣지 못했어요.'; btn = '다시'; }
        else if (a.status === 'done' && a.asking != null) {
            const x = [...(a.titles || []), ...(a.others || [])].find(t => t.k === a.asking);
            text = `AI가 ${x ? `${x.n}번 ` : ''}곡 제목을 다시 찾는 중…`;
            btn = aiCount(a) ? '살펴보기' : '';
        } else if (a.status === 'done') {
            const n = aiCount(a);
            text = n ? `AI 제안 · ${aiSummary(a)}` : `AI가 노래 ${a.songs}곡을 찾았어요 · 제안을 모두 반영했어요`;
            btn = n || (a.others || []).length ? '살펴보기' : '다시 찾기';   // 제안이 없어도 곡마다 제목 다시 찾기는 창에서
            btn2 = !a.by_song ? '제목 다시 찾기' : !n && btn === '살펴보기' ? '처음부터 다시' : '';
        } else { text = 'AI로 노래 부분 찾기 · 멘트·반주만 나오는 곳·빈 부분을 골라 주고 곡 제목도 찾아요 (녹음을 구글 Gemini 무료 등급으로 보내요)'; btn = '찾기'; }
        $('ai-text').textContent = text;
        $('ai-go').textContent = btn; $('ai-go').hidden = !btn;
        $('ai-go2').textContent = btn2; $('ai-go2').hidden = !btn2;
        const busy = a.status === 'running' || a.asking != null;
        $('ai-box').classList.toggle('busy', busy);
        if (busy) {
            // 듣는 중이면 8초마다 다시 물어봄 (편집 화면에 있을 때만)
            const sid = st.s.session.id;
            aiTimer = setTimeout(async () => {
                if (!st.s || st.s.session.id !== sid || st.view !== 'edit') return;
                const { status, data } = await req(`/api/ledger/karaoke/session?id=${sid}`);
                if (status === 200 && st.s && st.s.session.id === sid) {
                    st.s.ai = data.ai || null;
                    renderAi();
                    if (st.aiSheet && st.s.ai && st.s.ai.asking == null) aiSheet();   // 제목을 다 찾았으면 열린 창도 새로
                }
            }, 8000);
        }
    }
    async function aiStart(more) {
        const sid = st.s.session.id;
        const { status, data } = await act('ai-start', { id: sid, ...more });
        if (status !== 200) { showMsg(msgOf(data)); return false; }
        if (st.s && st.s.session.id === data.session.id) applyData(data);
        return true;
    }
    $('ai-go').addEventListener('click', async () => {
        const a = st.s && st.s.ai;
        if (!a) return;
        if (a.status === 'done' && (aiCount(a) || (a.others || []).length || a.asking != null)) { aiSheet(); return; }
        $('ai-go').disabled = true;
        await aiStart({ again: a.status === 'done' });
        $('ai-go').disabled = false;
    });
    $('ai-go2').addEventListener('click', async () => {
        $('ai-go2').disabled = true;
        await aiStart($('ai-go2').textContent === '처음부터 다시' ? { again: true } : { titles: true });
        $('ai-go2').disabled = false;
    });
    function aiSheet() {
        const a = st.s.ai, sid = st.s.session.id;
        if (!a || (!aiCount(a) && !(a.others || []).length)) { closeSheet(); return; }
        const row = (text, kind, k, act, hear) => `<div class="srow"><span class="grow">${text}</span>`
            + (hear ? `<button type="button" class="small" data-hear='${JSON.stringify(hear)}'>들어보기</button>` : '')
            + `<button type="button" class="small" data-kind="${kind}" data-k="${k}"${kind === 'cuts' ? ' style="color:#B91C1C"' : ''}>${act}</button></div>`;
        const who = x => `${esc(x.title)}${x.artist ? ` · ${esc(x.artist)}` : ''}${x.sure === 'low' ? ' <span class="ai-low">?</span>' : ''}`;
        let html = `<p class="sub">AI가 녹음을 듣고 고른 곳이에요. 들어보고 하나씩 고르거나 모두 적용해요 · 원본은 그대로라 언제든 되살릴 수 있어요.</p>`;
        if ((a.cuts || []).length) html += `<div class="ai-h">노래가 아닌 곳 (빼기)</div>`
            + a.cuts.map((x, k) => `<div class="srow"><span class="grow">${clock(x.start)}–${clock(x.end)} (${clock(x.end - x.start)})</span>`
                + `<button type="button" class="small" data-hear='${JSON.stringify({ a: x.start, b: x.end, cut: 1 })}'>들어보기</button>`
                + `<button type="button" class="small" data-range="${k}">범위</button>`
                + `<button type="button" class="small" data-skip="${k}">안 빼기</button>`
                + `<button type="button" class="small" data-kind="cuts" data-k="${k}" style="color:#B91C1C">빼기</button></div>`).join('');
        if ((a.splits || []).length) html += `<div class="ai-h">새 곡이 시작하는 곳 (나누기)</div>`
            + a.splits.map((x, k) => row(`${clock(x.at)}부터 새 곡${x.title ? ` · ${esc(x.title)}` : ''}`, 'splits', k, '나누기',
                { a: Math.max(0, x.at - 15), b: Math.min(dur(), x.at + 15), mark: x.at, from: Math.max(0, x.at - 3) })).join('');
        const again = k => a.asking === k ? `<button type="button" class="chip" disabled>↻ 찾는 중…</button>`
            : `<button type="button" class="chip" data-retitle="${k}"${a.asking != null ? ' disabled' : ''}>↻ 다시 찾기</button>`;
        if ((a.titles || []).length || (a.others || []).length) {
            html += `<div class="ai-h">곡 제목 (가사로 찾은 것)<button type="button" class="link-btn" id="ai-retitle">모든 곡 다시 찾기</button></div>`;
            if (a.title_error) html += `<p class="hint-line" style="color:#B91C1C">${esc(a.title_error)}</p>`;
            a.titles.forEach((x, k) => {
                const g = st.s.items.find(i => i.id === x.song);
                html += `<div class="trow" data-trow="${k}">`
                    + row(x.now ? `${x.n}번 AI 후보 <b>${who(x)}</b><span class="ai-now">지금 제목: ${esc(x.now)}</span>` : `${x.n}번 ← <b>${who(x)}</b>`, 'titles', k, x.now ? '바꾸기' : '넣기',
                        g ? { a: g.start, b: g.end } : null)
                    + (x.lyrics ? `<div class="ai-tsub">들린 가사: “${esc(x.lyrics)}”</div>` : '')
                    + `<div class="ai-alts">${(x.alts || []).map((c, j) => `<button type="button" class="chip" data-alt="${k}" data-j="${j}">${who(c)}</button>`).join('')}`
                    + `<button type="button" class="chip" data-write="${k}">✎ 직접 쓰기</button>${again(x.k)}</div></div>`;
            });
            if ((a.others || []).length) html += `<div class="ai-tsub" style="padding-top:8px">다른 곡 제목도 하나씩 다시 찾을 수 있어요</div><div class="ai-alts">`
                + a.others.map(x => a.asking === x.k ? `<button type="button" class="chip" disabled>${x.n}번 ↻ 찾는 중…</button>`
                    : `<button type="button" class="chip" data-retitle="${x.k}"${a.asking != null ? ' disabled' : ''}>${x.n}번 ${x.title ? esc(x.title) : '제목 없음'} ↻</button>`).join('') + `</div>`;
        }
        const all = aiSummary(a, true);
        html += all ? `<button type="button" class="wide primary" id="ai-all">모두 적용 (${all})</button>` : '';
        if ((a.titles || []).some(x => !autoTitle(x))) html += `<p class="hint-line">'?'(짐작)·바꾸기 제목은 모두 적용에 넣지 않아요</p>`;
        openSheet('AI 제안', html);
        st.aiSheet = true;
        const setTitle = async (k, title) => {
            if (await edit('ai-apply', { id: sid, kind: 'titles', i: k, title }, `${a.titles[k].n}번 제목을 '${title}'(으)로 넣었어요`)) aiSheet();
        };
        $('sheet-body').addEventListener('click', async e => {
            const b = e.target.closest('button');
            if (!b || !st.s || st.s.session.id !== sid) return;
            if (b.dataset.hear) rpOpen(b.closest('.srow'), JSON.parse(b.dataset.hear));
            else if (b.dataset.range != null) {
                const x = a.cuts[+b.dataset.range];
                cutSheet({ start: x.start, end: x.end, ai: +b.dataset.range, orig: x });
            } else if (b.dataset.skip != null) {
                const x = a.cuts[+b.dataset.skip];
                const { status, data } = await act('ai-skip', { id: sid, i: +b.dataset.skip });
                if (status !== 200) { $('sheet-msg').textContent = msgOf(data); return; }
                applyData(data);
                toast(`${clock(x.start)}–${clock(x.end)}은 빼지 않기로 했어요`, { fn: () => act('ai-skip', { id: sid, start: x.start, end: x.end, back: true }) });
                aiSheet();
            } else if (b.dataset.retitle != null) {
                const { status, data } = await act('ai-title', { id: sid, k: +b.dataset.retitle });
                if (status !== 200) { $('sheet-msg').textContent = msgOf(data); return; }
                applyData(data);
                aiSheet();
            } else if (b.dataset.own) {
                // 직접 쓰기 칸이 열려 있으면 줄의 단추도 쓴 제목으로 (AI 후보가 들어가지 않게)
                const v = $('ai-own') ? $('ai-own').value.trim() : '';
                if (v) setTitle(+b.dataset.k, v); else $('sheet-msg').textContent = '제목을 써 주세요.';
            } else if (b.dataset.kind) {
                const kind = b.dataset.kind, k = +b.dataset.k;
                const msg = kind === 'cuts' ? 'AI가 고른 구간을 뺐어요' : kind === 'splits' ? 'AI가 고른 자리에서 곡을 나눴어요' : `${a.titles[k].n}번 제목을 '${a.titles[k].title}'(으)로 넣었어요`;
                if (await edit('ai-apply', { id: sid, kind, i: k }, msg)) aiSheet();
            } else if (b.dataset.alt != null) setTitle(+b.dataset.alt, a.titles[+b.dataset.alt].alts[+b.dataset.j].title);
            else if (b.dataset.write != null) {
                const k = +b.dataset.write, box = b.parentElement;
                box.innerHTML = `<div class="field grow"><input id="ai-own" maxlength="60" placeholder="곡 제목" value="${esc(a.titles[k].now || a.titles[k].title)}" enterkeyhint="done">`
                    + `<button type="button" class="primary" id="ai-own-save">저장</button></div>`;
                const main = box.closest('.trow').querySelector('[data-kind="titles"]');
                main.textContent = '저장'; main.dataset.own = '1';
                const inp = $('ai-own');
                inp.focus(); inp.select();
                const save = () => { if (inp.value.trim()) setTitle(k, inp.value.trim()); };
                $('ai-own-save').addEventListener('click', save);
                inp.addEventListener('keydown', ev => { if (ev.key === 'Enter') save(); });
            } else if (b.id === 'ai-retitle') {
                if (await aiStart({ titles: true })) closeSheet();
            } else if (b.id === 'ai-all') {
                if (await edit('ai-apply', { id: sid }, `AI 제안을 적용했어요 (${all})`)) closeSheet();
            }
        });
    }

    // ==========================================
    // 구간 재생 막대 (제안 창 안의 '들어보기'): 그 구간만의 막대 · 누르거나 끌어 옮기기 · ±10초 · 구간 끝에서 멈춤
    // · 빼기 구간은 '뺀 채로 이어 듣기'(앞 3초 → 건너뛰고 → 뒤 3초) · 나누기는 경계 자리 표시. 같은 '들어보기'를 다시 누르면 닫힘
    // ==========================================
    let rp = null;
    function rpClose() {
        if (!rp) return;
        clearInterval(rp.timer);
        rp.el.remove();
        rp.row.classList.remove('hearing');
        const hb = rp.row.querySelector('[data-hear]');
        if (hb) hb.textContent = '들어보기';
        rp = null;
    }
    function rpOpen(row, o) {
        const same = rp && rp.row === row;
        rpClose();
        if (same) { st.preview = null; audio.pause(); return; }
        const el = document.createElement('div');
        el.className = 'rp';
        const pos = t => `${Math.max(0, Math.min(100, (t - o.a) / (o.b - o.a) * 100))}%`;
        el.innerHTML = `<div class="rp-bar">${o.mark != null ? `<span class="rp-mark" style="left:${pos(o.mark)}"></span>` : ''}<span class="rp-fill"></span><span class="rp-head"></span></div>`
            + `<div class="rp-row"><button type="button" class="small rp-play" data-rp="play" aria-label="재생·멈춤"></button>`
            + `<button type="button" class="small" data-rp="-10">−10초</button><button type="button" class="small" data-rp="10">+10초</button>`
            + (o.cut ? `<button type="button" class="small" data-rp="skip">뺀 채로 이어 듣기</button>` : '')
            + `<span class="rp-t"></span></div>`;
        row.after(el);
        row.classList.add('hearing');
        const hb = row.querySelector('[data-hear]');
        if (hb) hb.textContent = '닫기';
        rp = { ...o, row, el, pos };
        const bar = el.querySelector('.rp-bar');
        const at = e => { const r = bar.getBoundingClientRect(); return o.a + (o.b - o.a) * Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)); };
        bar.addEventListener('pointerdown', e => { bar.setPointerCapture(e.pointerId); rp.drag = true; rpPlay(at(e)); });
        bar.addEventListener('pointermove', e => { if (rp && rp.drag) rpSeek(at(e)); });
        ['pointerup', 'pointercancel'].forEach(t => bar.addEventListener(t, () => { if (rp) rp.drag = false; }));
        el.addEventListener('click', e => {
            const b = e.target.closest('[data-rp]');
            if (!b || !rp) return;
            const t = nowT(), d = b.dataset.rp;
            if (d === 'play') {
                if (!audio.paused) { audio.pause(); st.preview = null; rpShow(); }
                else rpPlay(t < rp.a || t >= rp.b - 0.3 ? rp.a : t);
            } else if (d === 'skip') preview(rp.a - 3, rp.b + 3, rp.a, rp.b);
            else rpSeek(t + Number(d));
        });
        rp.timer = setInterval(rpShow, 200);
        rpPlay(o.from != null ? o.from : o.a);
    }
    ['play', 'pause'].forEach(t => audio.addEventListener(t, () => rpShow()));   // 멈춤·재생 단추 모양을 바로
    const rpClamp = t => Math.max(rp.a, Math.min(rp.b - 0.3, t));
    function rpPlay(t) {
        st.preview = { until: rp.b };
        seekTo(rpClamp(t));
        audio.play().catch(() => {});
        rpShow();
    }
    function rpSeek(t) {
        if (!audio.paused) st.preview = { until: rp.b };
        seekTo(rpClamp(t));
        rpShow();
    }
    function rpShow() {
        if (!rp) return;
        if (!rp.el.isConnected) { rpClose(); return; }
        const t = Math.max(rp.a, Math.min(rp.b, nowT()));
        rp.el.querySelector('.rp-fill').style.width = rp.pos(t);
        rp.el.querySelector('.rp-head').style.left = rp.pos(t);
        rp.el.querySelector('.rp-t').textContent = `${clock(t)} / ${clock(rp.b)}`;
        rp.el.querySelector('.rp-play').textContent = audio.paused ? '▶' : '❚❚';
    }

    // ==========================================
    // 확대 파형 (경계·구간 창): 정한 시간 범위의 막대
    // ==========================================
    const ZOOM_N = 60;
    function zoomBars(w0, w1) {
        const p = st.peaks && st.peaks.peaks && st.peaks.peaks.length ? st.peaks : null;
        let html = '';
        for (let k = 0; k < ZOOM_N; k++) {
            const a = w0 + (w1 - w0) * k / ZOOM_N, b = w0 + (w1 - w0) * (k + 1) / ZOOM_N;
            let m = 8;
            if (p) { m = 0; for (let j = Math.floor(a / p.step); j < Math.max(Math.floor(a / p.step) + 1, Math.floor(b / p.step)) && j < p.peaks.length; j++) m = Math.max(m, p.peaks[j]); }
            html += `<i style="height:${Math.max(5, m)}%"></i>`;
        }
        return html;
    }
    const pct = (t, w0, w1) => `${Math.max(0, Math.min(100, (t - w0) / (w1 - w0) * 100))}%`;
    // 가장 조용한 자리 (파형이 없으면 null)
    function quietest(a, b) {
        const p = st.peaks && st.peaks.peaks;
        if (!p || !p.length || b - a < 1) return null;
        let best = null;
        for (let j = Math.ceil(a / st.peaks.step); j * st.peaks.step <= b && j < p.length; j++) if (best == null || p[j] < p[best]) best = j;
        return best == null ? null : round1((best + 0.5) * st.peaks.step);
    }
    function zoomDrag(zoom, onPick) {
        const at = e => { const r = zoom.getBoundingClientRect(); return Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)); };
        zoom.addEventListener('pointerdown', e => { zoom.setPointerCapture(e.pointerId); zoomDrag.drag = true; onPick(at(e), true); });
        zoom.addEventListener('pointermove', e => { if (zoomDrag.drag) onPick(at(e), false); });
        ['pointerup', 'pointercancel'].forEach(t => zoom.addEventListener(t, () => { zoomDrag.drag = false; }));
    }
    function preview(from, until, jumpAt, jumpTo) {
        st.preview = { until, jumpAt, jumpTo };
        seekTo(Math.max(0, from));
        audio.play().catch(() => {});
    }

    // 경계 고치기: 앞 곡 끝 ↔ 이 곡 시작 (앞뒤 15초를 크게)
    function boundarySheet(i) {
        const items = st.s.items, g = items[i], prev = items[i - 1];
        if (!g || !prev) return;
        const lo = prev.start + 1, hi = g.end - 1;
        let val = g.start;
        const w0 = Math.max(0, val - 15), w1 = Math.min(dur(), val + 15);
        const q = quietest(Math.max(lo, w0), Math.min(hi, w1));
        openSheet(`${prev.n}번 → ${g.n}번 곡 경계`,
            `<p class="sub">빨간 선을 끌어 곡이 바뀌는 자리에 맞춰요 · 앞뒤 15초</p>`
            + `<div class="zoom" id="zoom">${zoomBars(w0, w1)}<span class="side-a" id="z-side"></span><span class="line" id="z-line"></span></div>`
            + `<div class="zl"><span>${prev.n}번 ${esc(songName(prev))} 끝</span><b id="z-val"></b><span>${g.n}번 ${esc(songName(g))} 시작</span></div>`
            + `<div class="nud"><button type="button" data-d="-1">−1초</button><button type="button" data-d="-0.2">−0.2초</button><button type="button" data-d="0.2">+0.2초</button><button type="button" data-d="1">+1초</button></div>`
            + `<button type="button" class="wide" id="z-listen">🎧 경계 앞뒤 들어보기 (3초씩)</button>`
            + `<button type="button" class="wide primary" id="z-save">이 자리로 저장</button>`
            + (q != null ? `<p class="hint-line">조용한 곳으로 맞추기 · <button type="button" class="link-btn" id="z-rec" style="color:#1D4ED8">${clockT(q)} 추천</button></p>` : ''));
        const show = () => {
            $('z-line').style.left = pct(val, w0, w1);
            $('z-side').style.width = pct(val, w0, w1);
            $('z-val').textContent = clockT(val);
        };
        const set = v => { val = round1(Math.max(lo, Math.min(hi, v))); show(); };
        show();
        zoomDrag($('zoom'), f => set(w0 + (w1 - w0) * f));
        $('sheet-body').querySelectorAll('[data-d]').forEach(b => b.addEventListener('click', () => set(val + +b.dataset.d)));
        $('z-listen').addEventListener('click', () => preview(val - 3, val + 3));
        if (q != null) $('z-rec').addEventListener('click', () => set(q));
        $('z-save').addEventListener('click', async () => {
            if (Math.abs(val - g.start) < 0.05) { closeSheet(); return; }
            if (await edit('song-start', { song: g.id, start: val }, `${prev.n}번 → ${g.n}번 경계를 ${clockT(val)}로 옮겼어요`)) closeSheet();
        });
    }

    // 구간 빼기 (새로 · 고치기): 두 손잡이로 범위, 뺀 채로 이어 들어보기
    function cutSheet(o) {
        let a = round1(o.start), b = round1(Math.max(o.end, o.start + 0.5)), sel = 'a';
        const d = dur();
        const w0 = Math.max(0, a - 10), w1 = Math.min(d, Math.max(b + 10, w0 + 30));
        const others = cutsOf().filter(c => !o.cut || c.id !== o.cut.id).filter(c => c.end > w0 && c.start < w1);
        const aiLabel = o.ai != null ? 'AI: 노래 아님' : null;
        openSheet(o.cut ? '빼낸 구간 고치기' : o.ai != null ? 'AI 제안 · 뺄 범위 고르기' : '구간 빼기',
            `<p class="sub">양쪽 빨간 손잡이를 끌어 뺄 곳을 정해요 · 원본은 그대로라 언제든 되살릴 수 있어요</p>`
            + `<div class="zoom" id="zoom">${zoomBars(w0, w1)}`
            + others.map(c => `<span class="exist" style="left:${pct(c.start, w0, w1)};right:calc(100% - ${pct(c.end, w0, w1)})"></span>`).join('')
            + `<span class="range" id="z-range"></span><span class="line" id="z-a"></span><span class="line" id="z-b"></span></div>`
            + `<div class="zl"><span>시작 <b id="z-av"></b></span><span id="z-len"></span><span>끝 <b id="z-bv"></b></span></div>`
            + `<div class="seg"><button type="button" data-sel="a">시작 조정</button><button type="button" data-sel="b">끝 조정</button></div>`
            + `<div class="nud"><button type="button" data-d="-1">−1초</button><button type="button" data-d="-0.2">−0.2초</button><button type="button" data-d="0.2">+0.2초</button><button type="button" data-d="1">+1초</button></div>`
            + `<button type="button" class="wide" id="z-listen">🎧 뺀 채로 이어 들어보기</button>`
            + `<div class="field" style="margin-top:8px"><select id="z-label" aria-label="구간 이름">${LABELS.map(l => `<option value="${esc(l)}"${(o.cut ? o.cut.label : '') === l ? ' selected' : ''}>${l ? `이름: ${esc(l)}` : '이름 없음'}</option>`).join('')}`
            + (o.cut && o.cut.label && !LABELS.includes(o.cut.label) ? `<option value="${esc(o.cut.label)}" selected>이름: ${esc(o.cut.label)}</option>` : '')
            + (aiLabel ? `<option value="${esc(aiLabel)}" selected>이름: ${esc(aiLabel)}</option>` : '')
            + `</select><button type="button" class="primary grow bad-btn" id="z-save" style="background:#B91C1C;border-color:#B91C1C">${o.cut ? '저장' : '이 구간 빼기'}</button></div>`
            + (o.cut ? `<button type="button" class="wide" id="z-back">되살리기 (빼지 않기)</button>` : '')
            + (o.ai != null ? `<button type="button" class="wide" id="z-ai">← AI 제안으로 (빼지 않고)</button>` : ''));
        const show = () => {
            $('z-a').style.left = pct(a, w0, w1); $('z-b').style.left = pct(b, w0, w1);
            $('z-range').style.left = pct(a, w0, w1); $('z-range').style.right = `calc(100% - ${pct(b, w0, w1)})`;
            $('z-av').textContent = clockT(a); $('z-bv').textContent = clockT(b);
            $('z-len').textContent = `${clock(b - a)} 빼기`;
            $('z-a').classList.toggle('sel', sel === 'a'); $('z-b').classList.toggle('sel', sel === 'b');
            $('sheet-body').querySelectorAll('[data-sel]').forEach(x => x.classList.toggle('on', x.dataset.sel === sel));
        };
        const set = (which, v) => {
            if (which === 'a') a = round1(Math.max(0, Math.min(b - 0.5, v)));
            else b = round1(Math.min(d, Math.max(a + 0.5, v)));
            show();
        };
        show();
        zoomDrag($('zoom'), (f, start) => {
            const t = w0 + (w1 - w0) * f;
            if (start) sel = Math.abs(t - a) <= Math.abs(t - b) ? 'a' : 'b';
            set(sel, t);
        });
        $('sheet-body').querySelectorAll('[data-sel]').forEach(x => x.addEventListener('click', () => { sel = x.dataset.sel; show(); }));
        $('sheet-body').querySelectorAll('[data-d]').forEach(x => x.addEventListener('click', () => set(sel, (sel === 'a' ? a : b) + +x.dataset.d)));
        $('z-listen').addEventListener('click', () => preview(a - 3, b + 3, a, b));
        $('z-save').addEventListener('click', async () => {
            const label = $('z-label').value, msg = `${clock(b - a)} 구간을 뺐어요`;
            const ok = o.cut ? await edit('cut-update', { cut: o.cut.id, start: a, end: b, label }, '빼낸 구간을 고쳤어요')
                : o.ai != null ? await edit('ai-apply', { id: st.s.session.id, kind: 'cuts', i: o.ai, start: a, end: b, label }, msg)
                : await edit('cut-add', { id: st.s.session.id, start: a, end: b, label }, msg);
            if (ok && o.ai != null && toastUndo) {
                // 되돌리면 빼낸 구간과 함께 AI 제안도 다시 (치운 범위 되살리기)
                const u = toastUndo, x = o.orig;
                toastUndo = { ...u, fn: async () => { await act('ai-skip', { id: u.id, start: x.start, end: x.end, back: true }); return act('restore', u); } };
            }
            if (ok) { st.preview = null; if (o.ai != null) aiSheet(); else closeSheet(); }
        });
        if (o.ai != null) $('z-ai').addEventListener('click', () => { st.preview = null; audio.pause(); aiSheet(); });
        if (o.cut) $('z-back').addEventListener('click', async () => { if (await edit('cut-remove', { cut: o.cut.id }, '구간을 되살렸어요')) closeSheet(); });
    }

    // 조용한 구간 추천: 하나씩 들어보고 빼거나, 모두 빼기
    function suggestSheet() {
        const sg = st.s.suggest || [];
        if (!sg.length) return;
        openSheet(`조용한 구간 ${sg.length}곳`, `<p class="sub">곡 사이 소리가 작은 곳이에요. 들어보고 노래가 아니면 빼 주세요.</p>`
            + sg.map((x, k) => `<div class="srow"><span class="grow">${clock(x.start)}–${clock(x.end)} (${clock(x.end - x.start)})</span>`
                + `<button type="button" class="small" data-hear="${k}">들어보기</button><button type="button" class="small" data-take="${k}" style="color:#B91C1C">빼기</button></div>`).join('')
            + `<button type="button" class="wide primary" id="sg-all">모두 빼기 (${minutes(sg.reduce((n, x) => n + x.end - x.start, 0))})</button>`);
        $('sheet-body').addEventListener('click', async e => {
            const b = e.target.closest('button');
            if (!b) return;
            if (b.dataset.hear != null) { const x = sg[+b.dataset.hear]; rpOpen(b.closest('.srow'), { a: x.start, b: x.end, cut: 1 }); }
            else if (b.dataset.take != null) {
                const x = sg[+b.dataset.take];
                if (await edit('cut-add', { id: st.s.session.id, start: x.start, end: x.end, label: '조용한 구간' }, `${clock(x.end - x.start)} 구간을 뺐어요`)) {
                    if ((st.s.suggest || []).length) suggestSheet(); else closeSheet();
                }
            } else if (b.id === 'sg-all') {
                const before = snap(), sid = st.s.session.id;
                let data = null;
                for (const x of sg) {
                    const r = await act('cut-add', { id: sid, start: x.start, end: x.end, label: '조용한 구간' });
                    if (r.status !== 200) { $('sheet-msg').textContent = msgOf(r.data); break; }
                    data = r.data;
                }
                if (data && st.s && st.s.session.id === sid) {
                    applyData(data);
                    toast(`조용한 구간 ${sg.length}곳을 뺐어요`, { id: sid, ...before });
                    closeSheet();
                }
            }
        });
    }

    async function download(what) {
        showMsg('');
        const { status, data } = await act('link', what);
        if (status !== 200) { showMsg(msgOf(data)); return; }
        location.href = data.url;   // 열쇠 주소 (앱에서는 바깥 브라우저가 받음)
    }
    async function share(g) {
        $('s-msg').textContent = '';
        const { status, data } = await act('link', { song: g.id });
        if (status !== 200) { $('s-msg').textContent = msgOf(data); return; }
        try { app.karaokeShare(location.origin + data.url, `${songName(g)}.m4a`); toast('공유할 파일을 받는 중이에요…'); }
        catch (e) { $('s-msg').textContent = '앱을 새 버전으로 바꿔 주세요'; }
    }
    $('dl-song').addEventListener('click', () => { const g = cur(); if (g) download({ song: g.id }); });
    $('share-song').addEventListener('click', () => { const g = cur(); if (g) share(g); });

    // 녹음 메뉴: 이름 바꾸기 · 전체 내려받기 · 지우기
    $('s-menu').addEventListener('click', () => {
        const s = st.s && st.s.session;
        if (!s) return;
        openSheet(nameOf(s), `<div class="field"><input id="n-in" maxlength="40" placeholder="코인노래방 · 홍대" value="${esc(s.title)}"><button type="button" class="primary" id="n-ok">이름 저장</button></div>`
            + (s.kind === 'folder' ? `<p class="sub">NAS music/녹음 폴더의 파일 ${st.s.items.length}개예요. 곡 제목을 고치면 파일 이름도 바뀌어요. 파일 지우기는 폴더에서 해 주세요.</p>`
                : `<button type="button" class="opt" data-o="dl">⇩ 녹음 전체 내려받기<small>${mb(s.size)}</small></button>`
                + `<button type="button" class="opt bad" data-o="del">녹음 지우기</button>`));
        $('n-ok').addEventListener('click', async () => {
            const { status, data } = await act('rename', { id: s.id, title: $('n-in').value.trim() });
            if (status !== 200) { $('sheet-msg').textContent = msgOf(data); return; }
            applyData(data); closeSheet(); load();
        });
        $('sheet-body').addEventListener('click', e => {
            const o = e.target.closest('[data-o]');
            if (!o) return;
            if (o.dataset.o === 'dl') { closeSheet(); download({ id: s.id }); }
            else if (o.dataset.o === 'del') {
                $('sheet-body').innerHTML = `<p class="sub">${esc(nameOf(s))} (${st.s.items.length}곡 · ${minutes(s.duration)})을 NAS에서 지워요. 되돌릴 수 없어요.</p>`
                    + `<div class="field"><button type="button" class="grow" data-x>그만두기</button><button type="button" class="primary grow" id="del-ok" style="background:#DC2626;border-color:#DC2626">지우기</button></div>`;
                $('sheet-body').querySelector('[data-x]').addEventListener('click', closeSheet);
                $('del-ok').addEventListener('click', async () => {
                    const { status, data } = await act('delete', { id: s.id });
                    if (status !== 200) { $('sheet-msg').textContent = msgOf(data); return; }
                    closeSheet(); audio.pause(); audio.removeAttribute('src'); st.s = null; loadedSong = -1; mediaSync();
                    st.list = { ...st.list, sessions: data.sessions, favorites: data.favorites };
                    go('');
                });
            }
        });
    });

    // ==========================================
    // 아래 창
    // ==========================================
    function openSheet(title, html) {
        $('sheet-title').textContent = title;
        rpClose();
        st.aiSheet = false;
        const body = $('sheet-body').cloneNode(false);   // 지난 창의 듣기를 떼어냄
        $('sheet-body').replaceWith(body);
        body.innerHTML = html;
        $('sheet-msg').textContent = '';
        $('sheet-wrap').hidden = false;
    }
    function closeSheet() {
        $('sheet-wrap').hidden = true;
        st.aiSheet = false;
        rpClose();
        if (st.preview) { st.preview = null; audio.pause(); }   // 창의 들어보기는 창을 닫으면 멈춤
    }
    $('sheet-x').addEventListener('click', closeSheet);
    $('sheet-wrap').addEventListener('click', e => { if (e.target === $('sheet-wrap')) closeSheet(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('sheet-wrap').hidden) closeSheet(); });

    // ==========================================
    // 화면 옮기기 (#rec · #s-id · #s-id-곡id · #e-id 편집)
    // ==========================================
    function go(hash) { history.pushState(null, '', hash || location.pathname); applyHash(); }
    function applyHash() {
        const h = location.hash;
        const m = h.match(/^#([se])-(\d+)(?:-(\d+))?$/);
        const recording = st.rec && st.rec.recording;
        st.view = recording && (h === '#rec' || !m) ? 'rec' : m ? (m[1] === 'e' ? 'edit' : 'session') : h === '#practice' ? 'practice' : 'list';
        $('list-view').hidden = st.view !== 'list';
        $('prac-view').hidden = st.view !== 'practice';
        const live = window.KaraokeLive;   // 음정 연습 (karaoke-live.js): 이 화면에 있는 동안만 마이크
        if (live && live.open) { if (st.view === 'practice') { if (!audio.paused) audio.pause(); live.open(); } else live.close(); }
        $('rec-view').hidden = st.view !== 'rec';
        $('session-view').hidden = st.view !== 'session';
        $('edit-view').hidden = st.view !== 'edit';
        syncAwake();
        $('toast').hidden = true;
        if (st.view !== 'session' && st.view !== 'list' && st.shuffle) shufStop();   // 편집·녹음으로 가면 랜덤 끝 (목록에서는 아래 재생 줄로 이어 들음)
        // 재생 칸은 하나: 편집 화면이면 위쪽 고정 자리로, 아니면 듣기 화면으로 옮김 (폭이 달라 파형은 다시 그림)
        const home = st.view === 'edit' ? $('player-edit') : $('player-home');
        if ($('player').previousElementSibling !== home) home.after($('player'));
        if (st.s && (st.view === 'edit' || st.view === 'session')) requestAnimationFrame(() => drawWave(true));
        if (st.view === 'list') { renderList(); if (load.routed) load(); if (normQ(st.q)) runSearch(); }   // 결과도 새로 (즐겨찾기·제목을 고쳤을 수 있음)   // 듣기에서 고친 것(즐겨찾기·곡 수)을 새로
        else if (st.view === 'rec') { renderRec.sig = ''; renderRec(); }
        else if (st.view === 'practice') { /* karaoke-live.js가 그림 */ }
        else { renderEdit.sig = ''; openSession(+m[2], m[3] ? +m[3] : null); }
        renderDock();
        window.scrollTo(0, 0);
    }
    window.addEventListener('popstate', applyHash);
    $('s-back').addEventListener('click', () => go(''));
    $('prac-start').addEventListener('click', () => go('#practice'));
    $('pr-back').addEventListener('click', () => go(''));

    // 앱(YeYe홈)과
    window.appBusy = () => !$('sheet-wrap').hidden || !!waveSeek.drag || !!zoomDrag.drag || st.renaming != null;
    window.ledgerBack = () => {
        if (!$('sheet-wrap').hidden) { closeSheet(); return true; }
        if (st.renaming != null) { stopRename(); return true; }
        if (st.view === 'edit') { go(`#s-${st.s ? st.s.session.id : ''}`); return true; }
        if (st.view === 'session' || st.view === 'practice') { go(''); return true; }
        if (st.view === 'list' && st.q) { setQuery(''); return true; }   // 찾는 중이면 뒤로 = 찾기 끝
        return false;
    };
    document.addEventListener('visibilitychange', syncAwake);   // 화면이 꺼졌다 켜지면 브라우저 Wake Lock은 풀려 있어 다시
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') { poll(); if (st.view === 'list') load(); } });
    if (canRec) { st.rec = readRec(); }
    load();
    poll();
})();
