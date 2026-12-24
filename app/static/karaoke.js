// 노래 녹음 (/karaoke/, YeYe홈 앱의 '노래' 탭): 서버 karaoke.py (/api/ledger/karaoke, '노래' 기능을 받은 회원마다 자기 녹음만)
// - 목록: 녹음 시작(앱) · 녹음 기록(이 휴대폰에서 올리는 중인 것 먼저) · 즐겨찾기 곡
// - 녹음 중(앱): 시간·소리 크기 막대·다음 곡·지금 곡 제목·일시정지·녹음 끝·이번 녹음 곡 목록. 녹음은 앱(KaraokeRecorder)이 하고
//   페이지는 LedgerApp.karaokeState()를 읽어 그림 (녹음 중에는 0.15초마다, 아니면 2초마다 — 올리기 진행)
// - 듣기(#s-id, 즐겨찾기 곡은 #s-id-곡id): 녹음 파일 하나를 곡 경계대로. 파형(서버가 0.5초마다 계산)·10초·이전/다음 곡,
//   곡을 누르면 그 곡부터, 한 곡이 끝나면 멈춤(다시 누르면 그 곡 처음부터). 듣기만 (고치기는 '편집'). 빼낸 구간(잡담 등)은 재생·곡 길이·내려받기에서 건너뜀
//   음정이 계산된 곡은 파형 대신 곡 전체 음정 지도 · 앞뒤 3·5·10초 그래프 · 느리게·소절 반복·기준음 · 다시 들어 볼 곳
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
                + `<div class="sub">${s.title ? `${dayLong(s.started_at)} · ` : ''}${s.songs}곡 · ${minutes(s.duration - (s.cut || 0))}${s.kind === 'folder' ? '<span class="tag">폴더</span>' : ''}${anHtml(s.pitch)}</div>${chipsHtml(s, 'data-g')}</div>`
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
        const songs = r.songs || [], auto = !!r.phase;
        $('rec-count').textContent = `${songs.length}번째 곡`;
        $('rec-view').classList.toggle('auto', auto);
        if (auto) renderRecAuto(r, songs);
        $('meter').classList.toggle('quiet', auto && r.phase !== 'song');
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
        const sig = JSON.stringify(songs.map(s => [s.title, s.end])) + songs.length + (r.phase || '');
        const now = r.elapsed;
        if (renderRec.sig !== sig || renderRec.tick !== Math.floor(now)) {
            renderRec.sig = sig; renderRec.tick = Math.floor(now);
            $('rec-songs').innerHTML = songs.map((s, i) => {
                const live = i === songs.length - 1 && (!auto || r.phase === 'song');
                const from = auto && i === 0 ? r.first || 0 : s.at, end = s.end != null ? s.end : i + 1 < songs.length ? songs[i + 1].at : now;
                return `<div class="song${live ? ' live' : ''}" data-i="${i}"><span class="n">${i + 1}</span>`
                    + `<span class="t${s.title ? '' : ' empty'}">${esc(s.title || (live ? '지금 부르는 곡' : '제목 없음'))}</span><span class="tm">${clock(end - from)}</span></div>`;
            }).join('');
            // 첫 곡을 기다리는 동안에는 목록이 아직 없음
            $('rec-songs').hidden = $('rec-sect').hidden = auto && r.phase === 'wait';
        }
    }
    // 저절로 나누기 (앱 1.71부터): 지금이 첫 곡 기다림(wait)·노래(song)·곡 사이(gap) 중 무엇인지
    function renderRecAuto(r, songs) {
        const n = songs.length, title = n ? songs[n - 1].title : '', ending = r.ending != null && r.ending >= 0;
        let k, big, q = true, why, btn;
        if (r.phase === 'wait') {
            k = '첫 곡 기다리는 중'; big = '노래를 시작해 주세요';
            why = title ? `1번째 곡 제목: ${title}` : '반주가 나오면 1번째 곡으로 시작해요';
            btn = title ? '첫 곡 제목 고치기' : '첫 곡 제목 미리 넣기';
        } else if (r.phase === 'gap') {
            k = '곡 사이'; big = '다음 곡을 기다려요'; why = `${n}번째 곡이 끝났어요. 이 부분은 빼 둬요`; btn = '아직 안 끝났어요';
        } else {
            k = `${n}번째 곡`; q = !title; btn = title ? '제목 고치기' : '제목 넣기';
            big = title || (r.name === 'look' ? '듣는 중…' : r.name === 'new' ? '처음 부르는 곡' : '제목 없음');
            why = title ? (songs[n - 1].named === 'auto' ? '전에 부른 곡이라 제목을 넣었어요' : '') : r.name === 'look' ? '무슨 곡인지 알아보고 있어요' : '끝난 뒤에 제목을 넣어도 돼요';
        }
        if (ending) { why = `10분 동안 노래가 없어 ${r.ending}초 뒤 녹음을 끝내요`; btn = '계속 녹음'; }
        const put = (id, t) => { if ($(id).textContent !== t) $(id).textContent = t; };
        put('ra-dot', r.paused ? '일시정지' : '녹음 중');
        $('ra-dot').classList.toggle('paused', !!r.paused);
        put('ra-time', clockLong(r.elapsed));
        put('ra-k', k);
        put('ra-t', clock(Math.max(0, r.elapsed - (r.since || 0))));
        put('ra-title', big);
        $('ra-title').classList.toggle('q', q);
        put('ra-why', why);
        $('ra-why').classList.toggle('warn', ending);
        put('ra-btn', btn);
        $('ra-btn').dataset.do = ending ? 'keep' : r.phase === 'gap' ? 'notyet' : 'title';
        put('ra-split', r.phase === 'wait' ? '지금 시작' : '여기서 나누기');
    }
    $('ra-btn').addEventListener('click', () => {
        const what = $('ra-btn').dataset.do;
        if (what === 'title') { askRecTitle(); return; }
        try { if (what === 'keep') app.karaokeKeep(); else app.karaokeNotYet(); } catch (e) { /* 예전 앱 */ }
        poll();
    });
    $('ra-split').addEventListener('click', () => {
        const r = st.rec || {}, songs = r.songs || [], last = songs[songs.length - 1];
        // 방금 저절로 나눴으면 같은 자리를 누른 것 (앱도 이때는 나누지 않음: KaraokeRecorder.JUST_SPLIT)
        if (r.phase === 'song' && last && last.by === 'auto' && r.elapsed - last.at < 45) { toast(`방금 ${songs.length}번째 곡으로 나눴어요`); return; }
        try { app.karaokeNext(); } catch (e) { /* 예전 앱 */ }
        poll();
    });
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
    // 곡 안 지금 자리 (다른 파일을 여는 중이면 옮겨 갈 자리)
    const nowE = g => Math.max(0, Math.min(g.length, effOf(g, st.pendingSeek != null ? st.pendingSeek + (isFolder() ? g.start : 0) : nowT())));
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
            pit.id = pit.of = pit.data = pit.ts = null; renderPitchMeta();   // 듣던 녹음의 음정이 새 제목 아래 남아 보이지 않게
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
        refreshPitch();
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
        st.s = { ...st.s, session: data.session, items: data.items, cuts: data.cuts || [], suggest: data.suggest || [], recent: data.recent || [], ai: data.ai || null, auto: data.auto || null };
        st.songIdx = -1;
        pit.id = null;   // 경계·빼낸 구간이 바뀌었을 수 있어 음정(음역 요약)도 다시
        renderSession();
        setSong(isFolder() && loadedSong >= 0 ? loadedSong : songAt(nowT()));
    }
    function renderSession() {
        const s = st.s.session;
        $('s-title').textContent = nameOf(s);
        $('e-title').textContent = nameOf(s);
        $('s-meta').textContent = `${whenFull(s.started_at)} · ${s.kind === 'folder' ? '폴더 · ' : ''}${st.s.items.length}곡 · 노래 ${minutes(s.duration - (s.cut || 0))}${st.s.auto ? ' · 저절로 나눔' : s.cut ? ` (빼낸 구간 ${minutes(s.cut)})` : ''}`;
        $('p-wait').hidden = s.status !== 'processing';
        // 곡 목록: 곡과 빼낸 구간을 시각 순서로
        const rows = st.s.items.map((g, i) => ({ t: g.start, html: `<div class="song${i === st.songIdx ? ' now' : ''}" data-g="${i}"><span class="n">${g.n}</span>`
            + `<span class="t${g.title ? '' : ' empty'}">${esc(g.title || '제목 없음')}</span>${g.favorite ? STAR : ''}<span class="tm">${clock(g.length)}</span></div>` }));
        cutsOf().forEach(c => rows.push({ t: c.start + (c.start < 0.05 && c.label === '노래 시작 전' ? -0.001 : 0.001), html: `<div class="gap-row"><span>${AUTO_CUTS.includes(c.label) ? `${c.label} ${howLong(c.end - c.start)} 뺌` : `✂ 빼낸 구간 ${clock(c.end - c.start)}${c.label ? ` · ${esc(c.label)}` : ''}`}</span><span class="ln"></span></div>` }));
        rows.sort((a, b) => a.t - b.t);
        $('songs').innerHTML = rows.map(r => r.html).join('');
        renderPlayer();
        renderAsk();
        if (st.view === 'edit') renderEdit();
    }
    // ---- 저절로 나눈 녹음(karaoke_auto)에서 제목을 모르는 곡: 듣던 곡이 제목이 없으면 그 곡, 아니면 첫 곡부터 하나씩
    const AUTO_CUTS = ['곡 사이', '노래 시작 전', '노래 끝난 뒤'];
    const howLong = t => { t = Math.round(t); return t < 60 ? `${t}초` : `${Math.floor(t / 60)}분${t % 60 ? ` ${t % 60}초` : ''}`; };
    let askTimer = null;
    function renderAsk() {
        const auto = st.s.auto, ai = st.s.ai || {}, left = st.s.items.filter(g => !g.title), guess = ai.titles || [];
        const busy = !!auto && st.s.session.status === 'ready' && (auto.wait || (ai.status === 'running' && ai.phase === 'titles'));
        clearTimeout(askTimer);
        askTimer = busy || (st.s.session.status === 'processing' && !isFolder()) ? setTimeout(askAgain, 6000) : null;
        const g = left.length ? left.find(x => x === cur()) || left.find(x => guess.some(t => t.song === x.id)) || left[0] : null;
        const found = g && guess.find(t => t.song === g.id && !t.now);
        $('ask-box').hidden = !g || isFolder() || st.s.session.status !== 'ready' || !(auto || found);
        if ($('ask-box').hidden) return;
        const picks = found ? [found, ...(found.alts || [])].slice(0, 3) : [];
        $('ask-t').textContent = auto && auto.wait ? '무슨 곡인지 알아보고 있어요' : `${g.n}번 곡 제목을 골라 주세요`;
        $('ask-p').textContent = auto && auto.wait ? '전에 부른 곡이면 제목을 저절로 넣어요. 몇 분 걸려요.'
            : picks.length ? '처음 부른 곡이에요. AI 짐작이 맞으면 누르고, 아니면 직접 써요.'
                : busy ? '처음 부른 곡이에요. AI가 제목을 찾는 중이에요. 직접 써도 돼요.' : '처음 부른 곡이에요. 제목을 써 주세요.';
        if (left.length > 1 && !(auto && auto.wait)) $('ask-p').textContent += ` (제목 없는 곡 ${left.length}개)`;
        $('ask-row').innerHTML = picks.map((c, i) => `<button type="button"${i ? '' : ' class="top"'} data-ask="${esc(c.title)}">${esc(c.title)}${c.artist ? ` · ${esc(c.artist)}` : ''}</button>`).join('')
            + '<button type="button" data-own="1">직접 쓰기</button>';
        $('ask-row').dataset.song = g.id;
    }
    // 제목을 맞히는 동안: 다 됐는지 다시 봄 (창을 열어 두었으면 다음에)
    async function askAgain() {
        const sid = st.s && st.s.session.id;
        if (!sid || st.view !== 'session') return;
        const { status, data } = await req(`/api/ledger/karaoke/session?id=${sid}`);
        if (!st.s || st.s.session.id !== sid || st.view !== 'session') return;
        const same = status !== 200 || !$('sheet-wrap').hidden || JSON.stringify([data.session.status, data.items, data.cuts, data.auto, data.ai])
            === JSON.stringify([st.s.session.status, st.s.items, st.s.cuts, st.s.auto, st.s.ai]);
        if (same) { askTimer = setTimeout(askAgain, 6000); return; }
        const ready = st.s.session.status !== data.session.status;
        applyData(data);
        if (ready) loadPeaks(sid);
    }
    $('ask-row').addEventListener('click', e => {
        const b = e.target.closest('button'), g = st.s && st.s.items.find(x => x.id === +$('ask-row').dataset.song);
        if (!b || !g) return;
        const put = t => edit('song-title', { song: g.id, title: t }, `${g.n}번 제목을 '${t}'(으)로 넣었어요`);
        if (b.dataset.ask) { put(b.dataset.ask); return; }
        openSheet(`${g.n}번 곡 제목`, `<div class="field"><input id="t-in" maxlength="60" placeholder="곡 제목" enterkeyhint="done"><button type="button" class="primary" id="t-ok">저장</button></div>`);
        const save = async () => { const t = $('t-in').value.trim(); if (t && await put(t)) closeSheet(); };
        $('t-ok').addEventListener('click', save);
        $('t-in').addEventListener('keydown', ev => { if (ev.key === 'Enter') save(); });
        setTimeout(() => $('t-in') && $('t-in').focus(), 50);
    });
    function setSong(i) {
        if (!st.s) return;
        i = Math.max(0, Math.min(st.s.items.length - 1, i));
        if (i === st.songIdx) return;
        st.songIdx = i;
        if (ear.loop && cur().id !== ear.song) ear.loop = null;   // 소절 반복은 그 곡에서만
        $('songs').querySelectorAll('.song').forEach(el => el.classList.toggle('now', +el.dataset.g === i));
        markPlaying();
        renderPlayer();
        renderAsk();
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
        const e = nowE(g);
        $('p-cur').textContent = clock(e);
        if (!$('wave').hidden) {
            const bars = $('wave').children, upto = Math.round(e / Math.max(0.1, g.length) * bars.length);
            for (let k = 0; k < bars.length; k++) bars[k].classList.toggle('p', k < upto);
        }
        if (!pframe) drawGraphs(e);   // 재생 중에는 화면이 새로 그려질 때마다 (runFrames)
        runFrames();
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
        const col = PCOL[themeNow()];
        for (let k = lo; k <= hi; k++) if (BLACK.includes(((k % 12) + 12) % 12)) { g.fillStyle = col.black; g.fillRect(0, y(k) - row / 2, W, row); }
        for (let k = lo; k <= hi; k++) {
            if (((k % 12) + 12) % 12) continue;
            g.fillStyle = col.octave; g.fillRect(0, Math.round(y(k) + row / 2), W, 1);
            g.fillStyle = col.scale; g.fillText(noteName(k), 4, y(k));
        }
        const x = i => 30 + i / (v.length - 1) * (W - 38);
        g.lineWidth = 2.5; g.lineJoin = 'round'; g.lineCap = 'round'; g.strokeStyle = col.live;
        g.beginPath();
        let pen = false;
        v.forEach((p, i) => { if (p !== p) { pen = false; return; } if (pen) g.lineTo(x(i), y(p)); else g.moveTo(x(i), y(p)); pen = true; });
        g.stroke();
        if (m === m && v[v.length - 1] === v[v.length - 1]) {
            g.beginPath(); g.arc(x(v.length - 1), y(v[v.length - 1]), 4, 0, Math.PI * 2);
            g.fillStyle = col.bar[cls]; g.fill();
            g.lineWidth = 1.5; g.strokeStyle = '#fff'; g.stroke();
        }
    }

    // ==========================================
    // 목소리 음정 (NAS가 녹음을 받을 때 미리 계산, karaoke_pitch.py): /pitch?id=곡 → {state, step, start, v(음×10, 0=없음), sum}
    // 듣기 화면: 제목 아래 음역 · 파형 자리에 곡 전체 음정 지도 · 지금 자리 그래프(왼쪽 건반, 막대 색 = 정확·높음·낮음, 빨간 줄 위에 지금 음)
    //   · 재생 칸 아래 '다시 들어 볼 곳'. 음정이 없는 곡과 편집 화면에서는 파형만
    // ==========================================
    const PN = ['도', '도#', '레', '레#', '미', '파', '파#', '솔', '솔#', '라', '라#', '시'];
    const BLACK = [1, 3, 6, 8, 10];
    const pc = m => ((m % 12) + 12) % 12;
    const noteName = m => PN[pc(m)] + (Math.floor(m / 12) - 1);
    const PLEFT = 0.35, PKEY = 32, PTOP = 22;  // 그래프에서 지금 자리는 왼쪽에서 35% · 왼쪽 건반 폭, 위쪽 이름표 자리 (px, 음 이름이 이름표에 가리지 않게 비워 둠)
    const PROWS = { 3: 12, 5: 14, 10: 18 };    // 그래프에 보이는 초 → 위아래로 보이는 음 수 (이보다 넓게 부른 곳은 다 보이게 늘림)
    const PTAG = { ok: '#15803D', hi: '#DC2626', lo: '#2563EB', mid: '#475569' };   // 지금 음의 이름표·건반 (흰 글씨)
    // 지도·그래프 색 (밝은 화면 · 어두운 화면). bar: 정확·높음·낮음·짧은 음, soft: 조금 벗어난 음, past·next: 지도의 지난 곳·올 곳 [긴 음, 짧은 음]
    const PCOL = {
        light: { bar: { ok: '#15803D', hi: '#DC2626', lo: '#2563EB', mid: '#94A3B8' }, soft: { hi: '#F2A0A0', lo: '#93B4F8' },
            black: '#F1F2F5', octave: '#D9DCE1', ink: '#1F2937', halo: '255, 255, 255', name: '#111827', name2: '#475569', veil: 'rgba(251, 251, 252, .42)', cover: 'rgba(229, 231, 235, .72)',
            key: '#FFFFFF', key2: '#374151', keyText: '#4B5563', keyLine: '#D1D5DB', edge: '#E5E7EB', rest: '#525A66',
            win: '#FFFFFF', winLine: '#9CA3AF', scale: '#9CA3AF', live: '#1E40AF', best: '#B45309', old: '245, 158, 11', oldLine: '#D97706', past: ['#334155', '#A3AEBD'], next: ['#94A3B8', '#CBD3DD'] },
        dark: { bar: { ok: '#2FA866', hi: '#F26060', lo: '#5B97FA', mid: '#626D7C' }, soft: { hi: '#8A474B', lo: '#3D5F9E' },
            black: '#1C2028', octave: '#363C47', ink: '#E8EAED', halo: '18, 20, 25', name: '#E8EAED', name2: '#A4AAB4', veil: 'rgba(18, 20, 25, .42)', cover: 'rgba(52, 58, 69, .72)',
            key: '#2A2F38', key2: '#0B0D10', keyText: '#C3C7CE', keyLine: '#454C58', edge: '#363C47', rest: '#C3C7CE',
            win: '#343A46', winLine: '#6B7482', scale: '#7C8492', live: '#93C5FD', best: '#F5B563', old: '217, 142, 32', oldLine: '#D9912B', past: ['#D6D9DE', '#838B98'], next: ['#7C8492', '#4D5562'] }
    };
    // 음정 분석이 어디까지 됐나 (karaoke.analysis): 집 PC의 정밀 분석 · NAS의 간이 분석 · 하는 중. 목록과 듣기 화면이 같이 씀
    const AN = { pc: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>정밀분석완료', nas: '간이분석완료', run: '분석 중' };
    const anHtml = by => AN[by] ? `<span class="an ${by}">${AN[by]}</span>` : '';
    const themeNow = () => document.documentElement.classList.contains('theme-dark') ? 'dark' : 'light';
    let pspan = Number(storageGet('karaoke_span', '5'));   // 그래프에 보이는 초 (이 기기에 기억)
    if (!PROWS[pspan]) pspan = 5;
    // id: 읽는(읽은) 곡 · of: data가 어느 곡 것인지 · views·tags: 보이는 초마다 미리 정해 둔 음 범위·이름 자리 · on: 지도·그래프를 보이나
    const pit = { id: null, of: null, data: null, ts: null, ms: null, bars: [], phrases: [], off: [], share: null, views: {}, tags: {}, map: null, on: false, sig: '', timer: null };
    async function loadPitch(g) {
        if (!g) return;
        if (pit.id === g.id) { preparePitch(); return; }
        pit.id = g.id; pit.sig = '';
        if (past.of !== g.id) pastOff();   // 다른 곡으로: 지난번 소리는 끔
        if (pit.of !== g.id) { pit.of = null; pit.data = null; pit.ts = null; }   // 같은 곡을 다시 읽는 중(★를 누른 뒤 등)이면 보던 그림 그대로
        clearTimeout(pit.timer);
        renderPitchMeta();
        const olds = req(`/api/ledger/karaoke/past?id=${g.id}`);   // 겹쳐 볼 예전 녹음도 같이 물어봄 (단추 줄이 늦게 나와 재생 단추가 밀리지 않게)
        const { status, data } = await req(`/api/ledger/karaoke/pitch?id=${g.id}`);
        if (pit.id !== g.id) return;
        pit.of = g.id;
        pit.data = status === 200 && data ? data : { state: 'off' };
        // 아직 계산 중이거나 분석이 덜 끝났으면 30초마다 다시 (화면을 보고 있는 동안만)
        if (pit.data.state === 'wait' || pit.data.by === 'run') pit.timer = setTimeout(() => { if (pit.id === g.id && st.view !== 'list') refreshPitch(); }, 30000);
        preparePitch(true);
        loadPast(g, await olds);
    }
    // 읽어 둔 음정이 집 PC의 정밀 분석이 아니면 그사이 더 나은 것이 나왔을 수 있어 다시 읽음 (같은 곡 화면으로 돌아왔을 때 등). 읽는 동안은 보던 그대로
    function refreshPitch() {
        if (!st.s || !pit.data || pit.of !== pit.id || pit.data.by === 'pc' || !['wait', 'ready'].includes(pit.data.state)) return;
        pit.id = null; loadPitch(cur());
    }
    // 곡 안 시간(빼낸 구간을 뺀)으로 점을 옮겨 둠. 빼낸 구간·음 없는 곳은 NaN(선이 끊김)
    function preparePitch(force) {
        const g = cur(), d = pit.data;
        const sig = g && d ? `${g.id}|${g.start}|${g.end}|${cutsOf().map(c => c.start + '-' + c.end).join(',')}` : '';
        if (!force && sig === pit.sig) return;
        pit.sig = sig; pit.ts = null;
        if (g && d && d.state === 'ready' && d.sum) {
            const ts = [], ms = [];
            d.v.forEach((x, k) => {
                const r = d.start + k * d.step;
                if (r < g.start - 0.01 || r > g.end - 0.01) return;   // 끝 자리는 다음 곡의 첫 음
                const cut = cutsOf().some(c => r >= c.start && r < c.end);
                ts.push(effOf(g, r));
                ms.push(cut || !x ? NaN : x / 10);
            });
            Object.assign(pit, { ts, ms, bars: noteBars(ts, ms, d.step), phrases: phraseList(ts, ms, d.step), views: {}, tags: {}, map: null });
            reviewPitch();
        }
        renderPitchMeta();
        preparePast();
        updateProgress();
    }
    // 그래프가 보여 줄 음 범위: 보이는 span초의 음이 늘 다 들어가게, 되도록 안 움직이게
    //   (음역 요약에 한 음 여유로 고정했더니 204곡 중 203곡에서 가장 높은·낮은 음이 칸 밖으로 잘렸음.
    //    곡 전체 음에 맞춰 고정하면 잠깐 튄 음 하나 때문에 곡 내내 음표가 다닥다닥 붙음)
    //   곡을 다 알고 있으니 미리 정함: 1초 칸마다 그 1초 동안 보일 음의 아래·위 줄을 구하고 (위아래로 한 줄씩 여유: 음 이름·▲▼ 자리),
    //   이어지는 칸들을 한 범위로 묶되 '옮기는 횟수 + rows줄보다 넓은 줄 수 × 초 × VWIDE'의 합이 가장 작게 (뒤에서부터 계산).
    //   옮기는 칸은 앞뒤 범위에 모두 들어가게 묶으므로, 그 1초 동안 부드럽게 옮기는 중에도 잘리지 않음
    //   → [{t: 옮기기 시작하는 초, lo, hi: 맨 아래·위 줄의 음}, ...]
    const VWIDE = 0.02, VMAX = 300;   // VMAX: 한 범위로 묶어 보는 길이 (초, 곡을 안 나눈 몇 시간짜리 녹음에서 오래 걸리지 않게)
    function viewRanges(ts, ms, bars, span, rows) {
        const n = Math.floor(ts.length ? ts[ts.length - 1] : 0) + 1, lo = new Array(n).fill(Infinity), hi = new Array(n).fill(-Infinity);
        // t0~t1에 내는 음이 그래프에 보이는 동안의 칸들 (0.1초: 막대·선의 끝)
        const need = (t0, t1, a, b) => {
            const z = Math.min(n - 1, Math.floor(t1 + span * PLEFT + 0.1));
            for (let i = Math.max(0, Math.floor(t0 - span * (1 - PLEFT) - 0.1)); i <= z; i++) { lo[i] = Math.min(lo[i], a); hi[i] = Math.max(hi[i], b); }
        };
        ts.forEach((t, k) => { const m = ms[k]; if (m === m) need(t, t, Math.floor(m - 0.5), Math.ceil(m + 0.5)); });
        bars.forEach(b => need(b.t0, b.t1, b.m - 1, b.m + 1));   // 낮게 부른 음은 막대가 선보다 위에 있음
        const best = new Array(n + 1).fill(0), next = new Array(n).fill(n);
        for (let i = n - 1; i >= 0; i--) {
            let a = Infinity, b = -Infinity;
            best[i] = Infinity;
            for (let j = i; j < n && j <= i + VMAX; j++) {
                a = Math.min(a, lo[j]); b = Math.max(b, hi[j]);
                const wide = Math.max(0, b - a + 1 - rows) * (j - i + 1) * VWIDE;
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
            const p = out[out.length - 1], tall = Math.max(rows, b - a + 1), mid = p ? (p.lo + p.hi) / 2 : (a + b) / 2;
            const s = Math.min(a, Math.max(b - tall + 1, Math.round(mid - (tall - 1) / 2)));
            if (!p || p.lo !== s || p.hi !== s + tall - 1) out.push({ t: i, lo: s, hi: s + tall - 1 });
        }
        return out.length ? out : [{ t: 0, lo: 55, hi: 54 + rows }];
    }
    // 범위 v를 높이 H에 놓기: row = 한 음(줄)의 높이, y(음). 줄이 좁으면 맨 위·아래 음의 이름이 안 잘리게 위아래를 14px은 비움
    function rowsIn(v, H) {
        const n = v.hi - v.lo + 1, free = H - PTOP, row = Math.min(free / n, (free - 28) / (n - 2.34)), foot = (free - (n - 3) * row) / 2;
        return { row, y: m => H - foot - (m - v.lo - 1) * row };
    }
    const viewOf = () => pit.views[pspan] || (pit.views[pspan] = viewRanges(pit.ts, pit.ms, pit.bars, pspan, PROWS[pspan]));
    // 곡 안 e초에 보여 줄 범위 (옮기는 1초 동안은 앞 범위와 사이 값)
    function viewAt(vs, e) {
        let k = 0;
        while (k + 1 < vs.length && vs[k + 1].t <= e) k++;
        const v = vs[k], p = vs[k - 1], f = p ? Math.min(1, e - v.t) : 1, s = f * f * (3 - 2 * f);
        return s < 1 ? { lo: p.lo + (v.lo - p.lo) * s, hi: p.hi + (v.hi - p.hi) * s } : v;
    }
    // 음표 막대: 0.05초마다 오르내리는 값을 노래방 점수 화면처럼 '낸 음' 막대로 묶음
    //   0.15초 가운데값을 반음으로 반올림 → 같은 음끼리 묶음 → 0.1초도 안 되는 조각은 앞(없으면 뒤) 막대에 붙임
    //   (0.35초·0.15초로 묶었더니 지나가는 음이 사라지고 막대가 길어져 뭉쳐 보였음)
    //   막대마다 {t0, t1, d: 길이, m: 음, c: 그 음보다 몇 센트 높고 낮게 불렀나, long, cls: ok·hi·lo·mid, far: 많이 벗어남}
    //   - c: 미끄러져 들어오고 나가는 앞 25%·뒤 15%와 다른 음으로 넘어간 칸을 빼고, 남은 값 가운데 절반의 평균
    //     (막대 전체로 평균 냈더니 열에 하나는 ±50을 넘었음: 22센트 낮게 부른 음이 미끄러진 부분 때문에 +85로 나옴)
    //   - 0.3초가 안 되는 음은 맞고 틀림을 따지지 않음(mid). 재 보니 '정확' 비율이 아무 음이나 낸 것과 비슷했음 (38%, 우연이면 30%)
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
                const n = s.b - s.a, a = i + s.a + Math.floor(n * 0.25), z = Math.max(a + 1, i + s.b - Math.floor(n * 0.15));
                const near = ms.slice(a, z).filter(x => Math.abs(x - s.m) <= 0.75).sort((x, y) => x - y), cut = near.length >> 2, half = near.slice(cut, near.length - cut);
                const c = half.length ? Math.max(-50, Math.min(50, Math.round((half.reduce((x, y) => x + y, 0) / half.length - s.m) * 100))) : 0;
                const t0 = ts[i + s.a] - step / 2, t1 = ts[i + s.b - 1] + step / 2, d = t1 - t0, long = d >= 0.295;
                bars.push({ t0, t1, d, m: s.m, c, long, cls: !long ? 'mid' : Math.abs(c) <= 15 ? 'ok' : c > 0 ? 'hi' : 'lo', far: long && Math.abs(c) > 35 });
            }
            i = j;
        }
        return bars;
    }
    // t를 지나는(또는 t 뒤의 첫) 막대 자리 · t에 내는 음의 막대 (쉬는 중이면 null)
    function barIdx(t) {
        const bs = pit.bars;
        let a = 0, b = bs.length;
        while (a < b) { const m = (a + b) >> 1; if (bs[m].t1 < t) a = m + 1; else b = m; }
        return a;
    }
    function barAt(t) { const b = pit.bars[barIdx(t)]; return b && b.t0 <= t ? b : null; }
    // 소절: 0.4초 넘게 쉬면(빼낸 구간도) 나누고, 그래도 10초가 넘으면 안에서 가장 길게 쉰 곳(같으면 가운데에 가까운 곳)에서 더 나눔 → [[시작, 끝], ...]
    function phraseList(ts, ms, step) {
        const groups = [], out = [], gap = Math.round(0.4 / step);
        for (let k = 0; k < ms.length; k++) {     // [첫 칸, 끝 칸] 조각들을 쉰 길이로 묶음
            if (ms[k] !== ms[k]) continue;
            const g = groups[groups.length - 1], r = g && g[g.length - 1];
            if (r && k === r[1] + 1) r[1] = k;
            else if (r && k - r[1] - 1 <= gap) g.push([k, k]);
            else groups.push([[k, k]]);
        }
        const add = rs => {
            const t0 = ts[rs[0][0]] - step / 2, t1 = ts[rs[rs.length - 1][1]] + step / 2, far = i => Math.abs(ts[rs[i][0]] - (t0 + t1) / 2);
            let at = 0, most = 2;
            if (t1 - t0 > 10) for (let i = 1; i < rs.length; i++) {
                const n = rs[i][0] - rs[i - 1][1] - 1;
                if (n > most || (n === most && (!at || far(i) < far(at)))) { most = n; at = i; }
            }
            if (at) { add(rs.slice(0, at)); add(rs.slice(at)); } else if (t1 - t0 >= 0.395) out.push([t0, t1]);
        };
        groups.forEach(add);
        return out;
    }
    // e초가 든 소절 (쉬는 곳이면 방금 끝난 소절이나 다음 소절), 앞뒤로 0.3초씩 여유. 곡 끝에서는 곡이 끝나기 조금 전까지
    function phraseAt(e) {
        const ps = pit.phrases, p = ps.find(x => e >= x[0] && e < x[1]) || ps.find(x => e < x[1] + 0.3) || ps[ps.length - 1];
        return p ? [Math.max(0, p[0] - 0.3), Math.min(cur().length - 0.15, p[1] + 0.3)] : null;
    }
    // 되짚어 볼 것: 길게 낸 음의 시간을 정확·높음·낮음으로 나눈 % (합이 100) · 0.4초 넘게 끌면서 30센트 넘게 벗어난 음 가운데 심한 다섯 곳
    function reviewPitch() {
        const long = pit.bars.filter(b => b.long), sum = ['ok', 'hi', 'lo'].map(k => long.reduce((s, b) => s + (b.cls === k ? b.d : 0), 0));
        const all = sum[0] + sum[1] + sum[2], bad = b => Math.abs(b.c) * Math.min(1, b.d);
        pit.share = null;
        if (all) {
            const p = sum.map(x => x / all * 100), out = p.map(x => Math.floor(x));
            [0, 1, 2].sort((a, b) => p[b] - out[b] - p[a] + out[a]).slice(0, 100 - out[0] - out[1] - out[2]).forEach(i => { out[i]++; });
            pit.share = out;
        }
        pit.off = long.filter(b => b.d >= 0.395 && Math.abs(b.c) >= 30).sort((a, b) => bad(b) - bad(a)).slice(0, 5).sort((a, b) => a.t0 - b.t0);
    }
    function renderPitchMeta() {
        const d = pit.data, range = $('p-range'), wipe = cv => cv.getContext('2d').clearRect(0, 0, cv.width, cv.height);
        // 다음 곡의 음정을 읽는 동안(data 없음)은 칸을 그대로 두고 흐리게만: 곡을 바꿀 때마다 화면이 들썩이지 않게
        for (const id of ['p-range', 'p-spots', 'p-past', 'p-diff']) $(id).classList.toggle('busy', !d);
        if (!d) { wipe($('p-pitch-c')); wipe($('p-map')); }
        else {
            pit.on = !!pit.ts;
            range.hidden = d.state === 'off';
            range.innerHTML = d.state === 'wait' ? '<span class="wait">음정 계산 중…</span>' : !pit.on ? '<span class="wait">목소리 음정을 찾지 못했어요</span>'
                : `<span>음역 <b>${esc(d.sum.lo)} ~ ${esc(d.sum.hi)}</b></span><span>많이 낸 음 <b>${esc(d.sum.top)}</b></span>${anHtml(d.by)}`;
            $('p-pitch').hidden = !pit.on && d.state !== 'wait';
            $('p-pitch-wait').hidden = d.state !== 'wait';
            renderSpots();
        }
        const map = pit.on && st.view !== 'edit';
        $('p-key').hidden = !map;
        if ($('p-map').hidden === map) { $('p-map').hidden = !map; $('wave').hidden = map; if (!map) drawWave(); }   // 파형은 다시 보일 때 폭에 맞춰 새로
        renderEar();
        syncAwake();
    }
    function renderSpots() {
        const box = $('p-spots'), share = pit.on && pit.share;
        box.hidden = !share;
        if (!share) { box.innerHTML = ''; return; }
        const kinds = [['ok', '정확'], ['hi', '높음'], ['lo', '낮음']];
        box.innerHTML = `<div class="sp-h"><b>다시 들어 볼 곳</b>${pit.off.length ? '<span>누르면 그 소절부터 재생</span>' : ''}</div>`
            + `<div class="mix"><div aria-hidden="true">${kinds.map(([k], i) => share[i] ? `<i class="${k}" style="flex:${share[i]}"></i>` : '').join('')}</div>`
            + `<p>길게 낸 음 중 ${kinds.map(([, name], i) => `<span>${name} <b>${share[i]}%</b></span>`).join('')}</p></div>`
            + `<div class="sp-g">${pit.off.length ? '길게 끌면서 많이 벗어난 음 (숫자는 반음 = 100)' : '길게 끌면서 많이 벗어난 음은 없어요'}`
            + (pit.off.length ? `<div>${pit.off.map((b, i) => `<button type="button" class="${b.cls}" data-spot="${i}">${clock(b.t0)} <b>${noteName(b.m)}</b> <em>${b.c > 0 ? '▲' : '▼'} ${Math.abs(b.c)}</em></button>`).join('')}</div>` : '') + '</div>';
    }
    $('p-spots').addEventListener('click', ev => {
        const btn = ev.target.closest('[data-spot]'), g = cur(), b = btn && g && pit.ts && pit.off[+btn.dataset.spot];
        if (b) listenBar(b);
    });
    function listenBar(b) {
        const g = cur(), loop = phraseAt(b.t0);
        playFrom(rawOf(g, Math.max(loop[0], b.t0 - 2.5)));   // 소절 처음부터, 소절이 길면 그 음 2.5초 앞부터
        if (ear.loop) ear.loop = loop;
        // 그래프가 화면 밖이거나 위에 고정된 메뉴에 가리면 화면 가운데로
        const at = $('p-pitch').getBoundingClientRect(), top = document.querySelector('.site-top');
        if (at.top < (top ? top.getBoundingClientRect().bottom : 0) || at.bottom > innerHeight) $('p-pitch').scrollIntoView({ block: 'center', behavior: 'smooth' });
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
    // 캔버스를 칸 크기·화면 배율에 맞추고 비움
    function fitCanvas(cv) {
        const W = cv.clientWidth, H = cv.clientHeight, dpr = window.devicePixelRatio || 1, w = Math.round(W * dpr), h = Math.round(H * dpr);
        if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
        const c = cv.getContext('2d');
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
        c.clearRect(0, 0, W, H);
        return { c, W, H, dpr };
    }
    const fillPill = (c, x, y, w, h, r) => { c.beginPath(); c.roundRect(x, y, w, h, r); c.fill(); };
    // 음 이름 자리: 길게 낸 음부터 차례로, 막대 위에(짧은 음은 자리가 없으면 아래에). 먼저 놓은 이름·▲▼·다른 막대와 겹치면 뺌.
    //   곡 전체를 한 번에 정해 두어 그래프가 흘러가도 이름이 나왔다 사라졌다 하지 않음 → 막대마다 -1 위 · 1 아래 · 0 없음
    //   (긴 음에만 붙였더니 음표 열에 일곱이 이름 없이 회색 막대로만 보였음)
    const tagFont = long => long ? '700 11.5px sans-serif' : '600 10px sans-serif', barH = row => Math.min(row * 0.66, 11);
    function nameTags(c, GW, H) {
        const key = `${pspan}|${GW}|${H}`;
        if (pit.tags[key]) return pit.tags[key];
        const bs = pit.bars, vs = viewOf(), px = GW / pspan, side = new Int8Array(bs.length), put = [], width = {};
        const pos = bs.map(b => { const t = (b.t0 + b.t1) / 2, { row } = rowsIn(viewAt(vs, t), H); return { x: t * px, w: b.d * px / 2, y: -b.m * row, h: barH(row) / 2 }; });
        const mark = bs.map((b, k) => b.far ? { x: pos[k].x, y: pos[k].y + pos[k].h + 7, w: 4, h: 4 } : null);
        const hit = (q, x, y, w, h) => !!q && Math.abs(x - q.x) < w + q.w && Math.abs(y - q.y) < h + q.h;
        // 막대는 시간 순서라 옆으로 닿는 것만 봄 (이름은 폭 절반이 14px을 안 넘음)
        const free = (me, x, y, w) => {
            for (const s of [-1, 1]) for (let k = me + s; k >= 0 && k < bs.length && s * (pos[k].x - x) < w + Math.max(pos[k].w, 14); k += s)
                if (hit(pos[k], x, y, w, 4.5) || hit(mark[k], x, y, w, 5) || hit(put[k], x, y, w, 5)) return false;
            return true;
        };
        for (const k of bs.map((_, i) => i).sort((a, b) => bs[b].long - bs[a].long || bs[b].d - bs[a].d)) {
            const { m, long } = bs[k], p = pos[k], id = `${long}${pc(m)}`;
            if (!width[id]) { c.font = tagFont(long); width[id] = c.measureText(PN[pc(m)]).width / 2 + 0.5; }
            for (const s of long ? [-1] : [-1, 1]) {
                const y = p.y + s * (p.h + 8);
                if (!long && !free(k, p.x, y, width[id])) continue;
                put[k] = { x: p.x, y, w: width[id], h: 5 }; side[k] = s;
                break;
            }
        }
        return pit.tags[key] = side;
    }
    // 지금 음의 이름표: 길게 낸 음은 '정확'이나 몇 센트 높고(▲) 낮은지(▼), 짧은 음은 이름만
    const nowText = b => !b ? '쉬는 중' : !b.long ? noteName(b.m) : `${noteName(b.m)} ${b.cls === 'ok' ? '정확' : `${b.c > 0 ? '▲' : '▼'} ${Math.abs(b.c)}`}`;
    function drawPitch(e) {
        const { c, W, H } = fitCanvas($('p-pitch-c')), GW = W - PKEY, v = viewAt(viewOf(), e), { row, y } = rowsIn(v, H);
        const m0 = Math.floor(v.lo) - 1, m1 = Math.ceil(v.hi + PTOP / row) + 1, e0 = e - pspan * PLEFT, x = t => PKEY + (t - e0) / pspan * GW, px = Math.round(x(e)) + 0.5;
        const { ts, ms, bars } = pit, step = pit.data.step, bh = barH(row), tags = nameTags(c, GW, H), now = barAt(e), col = PCOL[themeNow()];
        const k0 = barIdx(e0 - 1);
        let k1 = k0;
        while (k1 < bars.length && bars[k1].t0 <= e0 + pspan + 1) k1++;
        c.textBaseline = 'middle'; c.lineJoin = c.lineCap = 'round';
        // 검은 건반 줄 · 도 줄
        c.fillStyle = col.black;
        for (let m = m0; m <= m1; m++) if (BLACK.includes(pc(m))) c.fillRect(PKEY, y(m) - row / 2, GW, row);
        c.fillStyle = col.octave;
        for (let m = m0; m <= m1; m++) if (!pc(m)) c.fillRect(PKEY, Math.round(y(m) + row / 2), GW, 1);
        // 예전 녹음과 겹쳐 보기: 내 막대 밑에 평소 음의 띠(많이 낸 음일수록 진하게) 또는 고른 녹음의 칸
        const old = pastNow(), near = b => b.t1 > e0 - 1 && b.t0 < e0 + pspan + 1;
        if (old) for (const b of old.bars) {
            if (!near(b)) continue;
            const x0 = x(b.t0), h = b.share ? row * 1.05 : bh + 5;
            c.fillStyle = `rgba(${col.old}, ${b.share ? 0.2 + 0.35 * b.share : 0.3})`; fillPill(c, x0, y(b.m) - h / 2, Math.max(x(b.t1) - x0, 3), h, 5);
            if (!b.share) { c.strokeStyle = col.oldLine; c.lineWidth = 1.4; c.stroke(); }
        }
        // 음표 막대: 색 = 정확·높음·낮음 (조금 벗어난 음은 연하게, 짧은 음은 회색) · 막대 사이 2px 띄움 (붙으면 덩어리로 보임)
        for (let k = k0; k < k1; k++) {
            const b = bars[k], x0 = x(b.t0) + 1;
            c.fillStyle = !b.far && col.soft[b.cls] || col.bar[b.cls];
            fillPill(c, x0, y(b.m) - bh / 2, Math.max(x(b.t1) - 1 - x0, 3), bh, 3);
        }
        // 그 위에 실제로 낸 음의 선: 0.05초마다 계산한 그대로. 음 없음·빼낸 구간·건너뛴 시간(빼낸 구간 경계)에서 끊음
        const line = new Path2D();
        let pen = false;
        for (let k = Math.max(0, pitchIdx(e0 - 1)); k < ts.length && ts[k] <= e0 + pspan + 1; k++) {
            const m = ms[k];
            if (m !== m || (k && ts[k] - ts[k - 1] > step * 1.5)) { pen = false; if (m !== m) continue; }
            if (pen) line.lineTo(x(ts[k]), y(m)); else line.moveTo(x(ts[k]), y(m));
            pen = true;
        }
        c.strokeStyle = `rgba(${col.halo}, .9)`; c.lineWidth = 3.5; c.stroke(line);
        c.strokeStyle = col.ink; c.lineWidth = 1.5; c.stroke(line);
        // 앞으로 올 곳은 흐리게. 음 이름과 ▲▼(많이 벗어난 음)는 흐리게 하지 않음
        c.fillStyle = col.veil; c.fillRect(px, 0, W - px, H);
        c.textAlign = 'center';
        for (let k = k0; k < k1; k++) {
            const b = bars[k], xm = (x(b.t0) + x(b.t1)) / 2;
            if (tags[k]) {
                const text = PN[pc(b.m)], yy = y(b.m) + tags[k] * (bh / 2 + 8);
                c.font = tagFont(b.long);
                c.strokeStyle = `rgba(${col.halo}, .95)`; c.lineWidth = 3; c.strokeText(text, xm, yy);
                c.fillStyle = b.long ? col.name : col.name2; c.fillText(text, xm, yy);
            }
            if (b.far) {
                const s = b.c > 0 ? -1 : 1, yy = y(b.m) + bh / 2 + 7;
                c.fillStyle = col.bar[b.cls];
                c.beginPath(); c.moveTo(xm - 4, yy - 3 * s); c.lineTo(xm + 4, yy - 3 * s); c.lineTo(xm, yy + 3.5 * s); c.fill();
            }
        }
        // 평소와 다르게 부른 음: 빨간 테두리와 평소 음 이름 (평소 음이 위면 아래에, 아래면 위에 적어 띠를 안 가리게)
        if (old && past.pick === 'usual') for (const b of old.diff) {
            if (!near(b)) continue;
            const x0 = x(b.t0) - 3, w = x(b.t1) + 3 - x0, text = `평소 ${PN[pc(b.u)]}`, xm = x0 + w / 2;
            c.strokeStyle = '#DC2626'; c.lineWidth = 2; c.beginPath(); c.roundRect(x0, y(b.m) - bh / 2 - 3.5, w, bh + 7, 7); c.stroke();
            c.font = '700 11.5px sans-serif';
            const tw = c.measureText(text).width + 12, yy = Math.max(PTOP + 10, Math.min(H - 11, b.u > b.m ? y(b.m) + bh / 2 + 17 : y(b.m) - bh / 2 - 27));
            c.fillStyle = '#B45309'; fillPill(c, xm - tw / 2, yy - 9, tw, 18, 6); c.fillStyle = '#fff'; c.fillText(text, xm, yy + 0.5);
        }
        // 소절 반복: 되풀이하는 곳 밖을 가림
        if (ear.loop) {
            const xa = x(ear.loop[0]), xb = x(ear.loop[1]);
            c.fillStyle = col.cover;
            if (xa > PKEY) c.fillRect(PKEY, 0, xa - PKEY, H);
            if (xb < W) c.fillRect(xb, 0, W - xb, H);
            c.fillStyle = col.name;
            for (const q of [xa, xb]) if (q > PKEY && q < W) c.fillRect(q - 1, 0, 2, H);
        }
        // 지금 자리: 빨간 줄과 실제로 내는 음의 점
        c.fillStyle = '#DC2626'; c.fillRect(px - 0.75, 0, 1.5, H);
        const m = ms[Math.min(ms.length - 1, pitchIdx(e - step / 2))];
        if (now && m === m) {
            c.beginPath(); c.arc(x(e), y(m), 5, 0, Math.PI * 2); c.fill();
            c.lineWidth = 2; c.strokeStyle = '#fff'; c.stroke();
        }
        // 왼쪽 건반: 지금 음의 건반에 그 색
        const tone = now && PTAG[now.cls];
        c.fillStyle = col.key; c.fillRect(0, 0, PKEY, H);
        c.textAlign = 'right';
        for (let k = m0; k <= m1; k++) {
            const lit = !!now && now.m === k, black = BLACK.includes(pc(k)), top = y(k) - row / 2;
            if (lit) { c.fillStyle = tone; c.fillRect(0, top, PKEY, row); }
            else if (black) { c.fillStyle = col.key2; fillPill(c, 0, top + 1, PKEY * 0.56, row - 2, [0, 2, 2, 0]); }
            if (pc(k) === 0 || pc(k) === 5) { c.fillStyle = col.keyLine; c.fillRect(0, Math.round(top + row), PKEY, 1); }   // 흰 건반끼리 붙은 곳 (시-도, 미-파)
            if (!lit && black || y(k) < 6 || y(k) > H - 5) continue;   // 가장자리에 반쯤 걸친 글자는 안 씀
            c.font = `${lit ? 700 : 400} ${Math.max(9.5, Math.min(11.5, row * 0.8))}px sans-serif`;
            c.fillStyle = lit ? '#fff' : col.keyText; c.fillText(lit || !pc(k) ? noteName(k) : PN[pc(k)], PKEY - 3, y(k) + 0.5);
        }
        c.fillStyle = col.edge; c.fillRect(PKEY - 1, 0, 1, H);
        // 빨간 줄 위 이름표 = 지금 음과 맞고 틀림 (막대 안에서는 바뀌지 않음)
        const text = nowText(now);
        c.font = `700 ${now ? 13.5 : 12}px sans-serif`; c.textAlign = 'center';
        const w = c.measureText(text).width + 16;
        c.fillStyle = tone || col.edge; fillPill(c, px - w / 2, 1, w, 21, 7);
        c.fillStyle = now ? '#fff' : col.rest; c.fillText(text, px, 12);
        c.textAlign = 'left';
    }
    // 곡 전체 음정 지도 (파형 자리): 지난 곳 진하게 · 짧은 음은 옅게 · 흰 칸 = 그래프에 보이는 곳 · 점 = 다시 들어 볼 곳.
    //   막대는 미리 두 벌(지난 곳·올 곳) 그려 두고 지금 자리에서 나눠 붙임 (몇 시간짜리 곡도 매번 다 그리지 않게)
    function drawMap(e) {
        const { c, W, H, dpr } = fitCanvas($('p-map')), len = Math.max(0.1, cur().length), x = t => t / len * W, theme = themeNow(), col = PCOL[theme];
        if (!pit.map || pit.map.W !== W || pit.map.H !== H || pit.map.dpr !== dpr || pit.map.theme !== theme) {
            const held = pit.bars.filter(b => b.long), all = (held.length ? held : pit.bars).map(b => b.m).sort((a, b) => a - b);
            const lo = all[Math.floor(all.length * 0.01)] - 1, hi = all[Math.floor(all.length * 0.99)] + 1;
            const y = m => H - 9 - (Math.max(lo, Math.min(hi, m)) - lo) / (hi - lo) * (H - 14);
            const layer = ([long, short]) => {
                const cv = document.createElement('canvas'), k = cv.getContext('2d');
                cv.width = Math.max(1, Math.round(W * dpr)); cv.height = Math.max(1, Math.round(H * dpr));
                k.setTransform(dpr, 0, 0, dpr, 0, 0);
                for (const b of pit.bars) { k.fillStyle = b.long ? long : short; k.fillRect(x(b.t0), y(b.m) - 1.5, Math.max(1.6, x(b.d)), 3); }
                return cv;
            };
            pit.map = { W, H, dpr, theme, y, past: layer(col.past), next: layer(col.next) };
        }
        const { y, past, next } = pit.map, at = Math.max(0, Math.min(past.width, Math.round(x(e) * dpr))), rest = past.width - at;
        c.fillStyle = col.win; c.strokeStyle = col.winLine; c.lineWidth = 1;
        c.beginPath(); c.roundRect(x(e - pspan * PLEFT), 0.5, Math.max(6, x(pspan)), H - 1, 3); c.fill(); c.stroke();
        if (at) c.drawImage(past, 0, 0, at, past.height, 0, 0, at / dpr, past.height / dpr);
        if (rest) c.drawImage(next, at, 0, rest, past.height, at / dpr, 0, rest / dpr, past.height / dpr);
        c.lineWidth = 1.5; c.strokeStyle = `rgb(${col.halo})`;
        for (const b of pit.off) { c.fillStyle = col.bar[b.cls]; c.beginPath(); c.arc(x(b.t0 + b.d / 2), y(b.m), 4, 0, Math.PI * 2); c.fill(); c.stroke(); }
        c.fillStyle = '#DC2626'; c.fillRect(Math.max(0, Math.min(W - 1.5, x(e) - 0.75)), 0, 1.5, H);
    }
    // 지금 자리로 지도·그래프·기준음을 맞춤. 재생하는 동안은 화면이 새로 그려질 때마다 (0.05초 시계로는 5초 그래프가 뚝뚝 끊겨 보임),
    //   120Hz 화면에서도 1초에 60번까지만 (배터리)
    let pframe = 0, pdrawn = 0;
    function drawGraphs(e) {
        if (pit.ts && st.view === 'session') { drawMap(e); drawPitch(e); }
        syncTone();
    }
    function runFrames() {
        if (pframe || audio.paused || !pit.ts || st.view !== 'session') return;
        pframe = requestAnimationFrame(now => {
            pframe = 0;
            const g = cur();
            if (!g) return;
            if (audio.paused || now - pdrawn > 12) { pdrawn = now; drawGraphs(nowE(g)); }
            runFrames();
        });
    }
    // 보이는 길이 바꾸기: 5초 → 3초(크게) → 10초(넓게)
    const renderSpan = () => { $('p-span').textContent = `앞뒤 ${pspan}초`; };
    renderSpan();
    $('p-span').addEventListener('click', () => {
        pspan = { 5: 3, 3: 10, 10: 5 }[pspan];
        storageSet('karaoke_span', String(pspan));
        renderSpan(); updateProgress();
    });
    // 누르면 그 자리로, 끌면 끈 만큼 앞뒤로 (오른쪽으로 끌면 앞으로 = 지난 곳). 위아래로 밀면 화면이 움직임 (CSS touch-action)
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
        if (!g || !pit.ts || ev.target.closest('button')) return;
        Object.assign(pdrag, { on: true, x0: ev.clientX, e0: nowE(g), moved: false });
        $('p-pitch').setPointerCapture(ev.pointerId);
    });
    $('p-pitch').addEventListener('pointermove', ev => {
        if (!pdrag.on) return;
        const dx = ev.clientX - pdrag.x0;
        if (Math.abs(dx) > 6) pdrag.moved = true;
        if (pdrag.moved) pitchSeekTo(pdrag.e0 - dx / ($('p-pitch').clientWidth - PKEY) * pspan);
    });
    $('p-pitch').addEventListener('pointerup', ev => {
        if (pdrag.on && !pdrag.moved) {
            const rect = $('p-pitch').getBoundingClientRect();
            pitchSeekTo(pdrag.e0 + ((ev.clientX - rect.left - PKEY) / (rect.width - PKEY) - PLEFT) * pspan);
        }
        pdrag.on = false;
    });
    $('p-pitch').addEventListener('pointercancel', () => { pdrag.on = false; });

    // ==========================================
    // 예전 녹음과 겹쳐 보기 (karaoke_past.py): /past?id=곡 → 같은 노래를 부른 예전 녹음들의 음정을 이번 곡의 시간·키로 옮긴 것
    //   · 네 번 넘게 맞으면 '평소 음'(예전 여러 번에서 가장 많이 낸 음)을 주황 띠로 깔고, 평소와 다르게 부른 긴 음에 빨간 테두리와 '평소 도'
    //   · 그보다 적거나 날짜를 고르면 그 녹음 하나를 주황 칸으로. '겹치지 않기'는 이 기기에 기억
    //   · 재생 칸 아래 '평소와(지난번과) 다르게 부른 곳', 지난번 소리로 듣기
    //   막대 색(정확·높음·낮음)은 가까운 반음과 견준 것이라, 반음 틀리게 불러도 그 음에 맞으면 '정확'으로 보임 → 이것으로 알 수 있음
    // ==========================================
    // MANY: 평소 음을 보이는 예전 녹음 수 · SHOW·MOST: 다르게 부른 곳에서 먼저 보이는·모두 펴도 보이는 줄 수
    // HALF: 녹음 하나와 이만큼도 안 맞으면 목록은 안 만듦 (61곡으로 재 보니 이보다 덜 맞는 8곡은 다르게 부른 곳이 30~126곳: 다른 반주이거나 전체가 달라 하나씩 짚는 뜻이 없음)
    const PAST_MANY = 4, PAST_SHOW = 4, PAST_MOST = 12, PAST_HALF = 0.5;
    // of: 어느 곡의 것인지 · takes: 예전 녹음들(최근부터, ms: 지금 그래프의 자리마다 낸 음) · pick: 'usual' · 녹음의 곡 id · 'off' · view: 그릴 것 · all: 다르게 부른 곳을 모두 폄
    //   on: 지난번 소리로 듣는 중 · el: 그 소리 (원래 재생은 소리만 끄고 그대로 → 옮기기·소절 반복·배속이 똑같이 됨) · lead: 옮긴 뒤 소리가 나기까지 걸리는 초
    const past = { of: null, step: 0.05, takes: [], pick: 'off', view: null, all: false, on: false, el: null, gain: null, lead: 0, aim: null, at: 0 };
    const pastTake = () => past.takes.find(t => t.id === past.pick) || past.takes[0];
    const pastNow = () => pit.on && past.of === pit.of && past.view ? past.view : null;
    function loadPast(g, { status, data }) {
        if (pit.id !== g.id) return;
        const d = pit.ts && status === 200 && data ? data : { takes: [] }, was = past.of === g.id ? past.pick : null;
        for (const t of d.takes) {
            const s = atob(t.v);
            t.line = Float32Array.from({ length: s.length }, (_, k) => { const b = s.charCodeAt(k); return b ? (b - 1) / d.per + d.lo : NaN; });
        }
        const on = past.on && was != null && d.takes.some(t => t.id === pastTake().id);
        const keep = was === 'usual' ? d.takes.length >= PAST_MANY : d.takes.some(t => t.id === was);
        if (!on) pastOff();
        Object.assign(past, { of: g.id, step: d.step || 0.05, takes: d.takes, all: was !== null && past.all,
            pick: !d.takes.length || storageGet('karaoke_past', '') === 'off' ? 'off' : keep ? was : d.takes.length >= PAST_MANY ? 'usual' : d.takes[0].id });
        preparePast();
        updateProgress();
    }
    // 예전 녹음의 음을 지금 그래프의 자리(pit.ts)로 옮기고 그릴 것을 정함
    function preparePast() {
        const wait = !pit.data || !!pit.ts && past.of !== pit.of;   // 새 곡의 예전 녹음을 받는 중: 앞 곡의 줄을 흐리게 둠 (화면이 들썩이지 않게)
        for (const id of ['p-past', 'p-diff']) $(id).classList.toggle('busy', wait);
        past.view = null;
        if (wait) return;
        if (pit.ts && past.of === pit.of && past.takes.length) {
            const ts = pit.ts, step = pit.data.step;
            for (const t of past.takes) {
                if (t.ts === ts) continue;
                t.ts = ts; t.bars = null;
                t.ms = ts.map((x, k) => { const m = t.line[Math.round(x / past.step)]; return m === undefined || (k && x - ts[k - 1] < step / 2) ? NaN : m; });   // 빼낸 구간은 시간이 안 감
            }
            if (past.pick === 'usual') past.view = { word: '평소', bars: usualBars(past.takes), diff: pastDiff(past.takes, true) };
            else if (past.pick !== 'off') {
                const t = pastTake();
                past.view = { word: t === past.takes[0] ? '지난번' : '그날', apart: t.fit <= PAST_HALF, bars: t.bars || (t.bars = noteBars(ts, t.ms, step)), diff: pastDiff([t], false) };
            }
        }
        renderPast();
    }
    // 평소 음: 자리마다 세 번 넘게, 절반 넘게 낸 음을 같은 음끼리 이은 띠 {t0, t1, m, share: 그 음을 낸 비율}
    function usualBars(takes) {
        const ts = pit.ts, step = pit.data.step, out = [];
        let run = null;
        const end = () => { if (run && run.n >= BAR_MIN) out.push({ t0: run.t0, t1: run.t1, m: run.m, share: run.sum / run.n }); run = null; };
        for (let k = 0; k < ts.length; k++) {
            const count = {};
            let all = 0, m = null;
            for (const t of takes) if (t.ms[k] === t.ms[k]) { const r = Math.round(t.ms[k]); all++; count[r] = (count[r] || 0) + 1; if (m === null || count[r] > count[m]) m = r; }
            if (m === null || count[m] < 3 || count[m] * 2 <= all) { end(); continue; }
            if (run && (run.m !== m || ts[k] - run.t1 > step)) end();
            if (!run) run = { t0: ts[k] - step / 2, m, n: 0, sum: 0 };
            run.t1 = ts[k] + step / 2; run.n++; run.sum += count[m] / all;
        }
        end();
        return out;
    }
    // 다르게 부른 곳: 길게 낸 음마다 예전 녹음이 그 자리에서 낸 음을 하나씩 셈 → 막대 + {u: 그때의 음, n: 그 음을 낸 녹음 수, all: 그 자리를 부른 녹음 수}
    //   - 그 둘레 0.1초까지 내 음을 절반 넘게 냈으면 같게 부른 것 (조금 일찍·늦게 부른 것은 다르다고 안 봄)
    //   - 여러 번(many): 나와 같은 음은 한 번까지, 다른 한 음에 세 번 넘게·열에 여섯 넘게 모였을 때만. 한 옥타브 차이는 음정 계산이 틀린 것일 때가 많아 뺌
    function pastDiff(takes, many) {
        const NEAR = 0.6, out = [];
        for (const b of pit.bars) {
            if (!b.long) continue;
            const mine = b.m + b.c / 100, a = pitchIdx(b.t0), z = Math.max(a + 1, pitchIdx(b.t1)), votes = [];
            let same = 0, all = 0;
            for (const t of takes) {
                const v = t.ms.slice(a, z).filter(x => x === x).sort((p, q) => p - q);
                if (v.length < (z - a) * 0.6) continue;
                all++;
                if (t.ms.slice(Math.max(0, a - 2), z + 2).filter(x => Math.abs(x - mine) <= NEAR).length * 2 >= z - a) same++;
                else votes.push(v[v.length >> 1]);
            }
            let best = [];
            for (const x of votes) { const c = votes.filter(y => Math.abs(y - x) <= NEAR); if (c.length > best.length) best = c; }
            if (!best.length || (many && (same > 1 || best.length < 3 || best.length < all * 0.6))) continue;
            const x = best.sort((p, q) => p - q)[best.length >> 1], u = Math.round(x), far = Math.abs(x - mine);
            if (far < 0.8 || far > (many ? 11 : 7) || u === b.m) continue;
            out.push({ ...b, u, n: best.length, all });
        }
        return out;
    }
    const pastDay = t => {
        const [y, m, d] = t.at.split(/[- ]/), now = st.s ? st.s.session.started_at.slice(0, 4) : y;
        return `${y !== now ? y + '년 ' : ''}${+m}월 ${+d}일${t.key ? ` · 키 ${t.key > 0 ? '+' : ''}${t.key}` : ''}`;
    };
    function renderPast() {
        const row = $('p-past'), show = pit.on && past.of === pit.of && past.takes.length > 0, v = pastNow(), diff = $('p-diff');
        row.hidden = !show;
        $('p-key-short').hidden = !!v; $('p-key-past').hidden = !v;
        diff.hidden = !v;
        if (!show) { diff.innerHTML = ''; return; }
        const n = past.takes.length, pick = $('past-pick');
        pick.innerHTML = (n >= PAST_MANY ? `<option value="usual">평소 음 (예전 ${n}번)</option>` : '')
            + past.takes.map((t, k) => `<option value="${t.id}">${k ? '' : '지난번 '}${pastDay(t)}</option>`).join('') + '<option value="off">겹치지 않기</option>';
        pick.value = String(past.pick);
        pick.classList.toggle('off', past.pick === 'off');
        const t = pastTake();
        $('past-play').textContent = past.on ? '이번 소리로 듣기' : t === past.takes[0] ? '지난번 소리 듣기' : '그날 소리 듣기';
        $('past-play').classList.toggle('on', past.on);
        $('past-play').setAttribute('aria-pressed', String(past.on));
        if (!v) { diff.innerHTML = ''; return; }
        $('p-key-past').lastElementChild.textContent = v.word === '평소' ? '평소 음' : v.word;
        // 많이 모인 음·길게 낸 음부터 고르고, 보이기는 부른 순서로
        const sure = b => b.d * b.n / b.all * Math.min(3, Math.abs(b.u - b.m - b.c / 100)), top = v.apart ? [] : [...v.diff].sort((a, b) => sure(b) - sure(a)).slice(0, PAST_MOST);
        const list = (past.all ? [...top] : top.slice(0, PAST_SHOW)).sort((a, b) => a.t0 - b.t0), rest = top.length - list.length;
        diff.innerHTML = `<div class="sp-h"><b>${v.word === '그날' ? '그날과' : v.word + (v.word === '평소' ? '와' : '과')} 다르게 부른 곳</b><span>${top.length ? '누르면 그 소절부터 재생' : ''}</span></div>`
            + (top.length ? `<div class="df-l">${list.map(b => `<button type="button" data-diff="${v.diff.indexOf(b)}"><b>${clock(b.t0)}</b><span>${noteName(b.m)} · <em>${v.word} ${noteName(b.u)}</em></span>${past.pick === 'usual' ? `<small>${b.all}번 중 ${b.n}번</small>` : ''}</button>`).join('')}</div>`
                + (past.all && v.diff.length > PAST_MOST ? `<p class="sub">다르게 부른 ${v.diff.length}곳 가운데 많이 다른 ${PAST_MOST}곳이에요</p>` : '')
                + (top.length > PAST_SHOW ? `<button type="button" class="link-btn" id="df-more">${rest ? `${rest}곳 더 보기` : '줄여 보기'}</button>` : '')
                : v.apart ? `<p class="sub">${v.word}과는 곡 전체가 많이 달라서 한 곳씩 고르지 않았어요. 반주가 다르거나 음정 분석이 덜 맞은 것일 수 있어요</p>`
                : `<p class="sub">길게 낸 음은 ${v.word === '평소' ? '평소처럼' : v.word + '처럼'} 불렀어요</p>`);
    }
    $('p-diff').addEventListener('click', ev => {
        if (ev.target.closest('#df-more')) { past.all = !past.all; renderPast(); return; }
        const btn = ev.target.closest('[data-diff]'), v = pastNow();
        if (btn && v && v.diff[+btn.dataset.diff]) listenBar(v.diff[+btn.dataset.diff]);
    });
    $('past-pick').addEventListener('change', ev => {
        const x = ev.target.value, was = pastTake();
        past.pick = x === 'usual' || x === 'off' ? x : +x;
        past.all = false;
        storageSet('karaoke_past', x === 'off' ? 'off' : null);
        if (past.on && pastTake() !== was) pastLoad();   // 듣는 중이면 고른 녹음의 소리로
        preparePast();
        updateProgress();
    });
    // 지난번 소리: 이번 곡의 e초에 그 녹음 파일의 어디인지 (그 녹음이 안 부른 곳이면 null)
    function pastAt(e) {
        const t = pastTake();
        let x = e - t.lag;
        if (x < 0) return null;
        for (const [a, b] of t.segs) { if (x < b - a) return a + x; x -= b - a; }
        return null;
    }
    // 숨은 재생기를 이번 재생에 맞춤. jump: 옮긴 뒤 (바로), 아니면 0.3초 넘게 어긋났을 때만 2초에 한 번까지 (자꾸 옮기면 끊겨 들림)
    function pastSync(jump) {
        const g = cur(), el = past.el;
        if (!past.on || !g || !el) return;
        const at = pastAt(nowE(g)), gap = at === null ? 0 : el.currentTime - at;
        // 조금 어긋난 것은 빠르기를 5%까지 바꿔 따라잡음 (음 높이는 그대로라 안 들림)
        el.playbackRate = ear.rate * (1 - (Math.abs(gap) < 0.03 ? 0 : Math.max(-0.05, Math.min(0.05, gap * 0.3))));
        if (el.readyState < 1) { past.aim = null; return; }   // 열리면 loadedmetadata에서 다시
        if (audio.paused || at === null) { if (!el.paused) el.pause(); if (at !== null && jump) el.currentTime = at; return; }
        if (jump || el.paused || Math.abs(gap) > 0.3 && performance.now() - past.at > 2000) {
            el.currentTime = at + past.lead * ear.rate; past.aim = at; past.at = performance.now();
        }
        if (el.paused) el.play().catch(() => {});
    }
    function pastEl() {
        if (past.el) return past.el;
        const el = past.el = document.createElement('audio');
        el.preload = 'auto';
        el.addEventListener('loadedmetadata', () => { applyVolume(); pastSync(true); });
        // 옮기고 소리가 나기까지 걸린 만큼 다음에는 앞질러 옮김
        el.addEventListener('playing', () => {
            const g = cur(), at = past.on && g && !audio.paused ? pastAt(nowE(g)) : null;
            if (at !== null && past.aim !== null) past.lead = Math.max(0, Math.min(1.5, past.lead + (at - el.currentTime) / ear.rate));
            past.aim = null;
        });
        el.addEventListener('error', () => { if (!past.on) return; pastOff(); $('s-msg').textContent = '지난번 녹음을 열지 못했어요'; });
        return el;
    }
    function pastLoad() {
        const el = pastEl(), src = pastTake().src;
        past.aim = null;
        if (el.getAttribute('src') !== src) el.src = src;
        el.defaultPlaybackRate = el.playbackRate = ear.rate;
        applyVolume();
        el.play().catch(() => {});   // 누른 순간에 틀어야 소리를 허락하는 브라우저가 있음 (자리를 맞추기 전에는 소리 0)
        pastSync(true);
    }
    function pastOff() {
        if (!past.on) return;
        past.on = false;
        past.el.pause();
        applyVolume();
        renderPast();
    }
    $('past-play').addEventListener('click', () => {
        if (past.on) { pastOff(); return; }
        if (!cur() || !past.takes.length) return;
        past.on = true;
        pastLoad();
        if (audio.paused) togglePlay();
        renderPast();
    });
    ['play', 'pause', 'seeked'].forEach(t => audio.addEventListener(t, () => pastSync(t === 'seeked')));
    audio.addEventListener('timeupdate', () => pastSync(false));
    // 시험·확인용
    window.karaokePast = () => ({ of: past.of, takes: past.takes.map(t => ({ id: t.id, at: t.at, lag: t.lag, key: t.key, fit: t.fit })), pick: past.pick, on: past.on, gain: past.gain ? past.gain.gain.value : null, bars: past.view ? past.view.bars : [],
        diff: past.view ? past.view.diff.map(b => [b.t0, b.m, b.u, b.n, b.all]) : [], el: past.el ? { src: past.el.getAttribute('src'), t: past.el.currentTime, paused: past.el.paused, volume: past.el.volume, want: cur() && past.takes.length ? pastAt(nowE(cur())) : null } : null });

    // ---- 귀로 확인 (듣기 화면): 느리게 듣기(음 높이는 그대로) · 지금 소절만 되풀이 · 기준음(길게 낸 음마다 그 음의 정확한 소리를 같이).
    //      소절·기준음은 음정이 있는 곡만. 다른 화면으로 가면 모두 꺼짐 (단추가 안 보이는 곳에서 느리게 나오거나 되풀이되지 않게)
    //      loop: 되풀이할 곳 [시작, 끝] (곡 안 초) · song: 그 곡 · on: 기준음을 내는 중 · src·gain: 울리는 피아노 음 하나 · m·v: 그 음과 크기
    //      bar·e·at: 마지막으로 친 막대·그때그때 곡 자리·친 때(ctx 초) · hits: 친 횟수(시험용) · bufs: 받아 둔 피아노 녹음 (ts: 그 음정으로 받음)
    const ear = { rate: 1, loop: null, song: null, tone: false, on: false, src: null, gain: null, m: null, v: 0, bar: null, e: 0, at: 0, hits: 0, bufs: {}, ts: null };
    const hz = m => 440 * 2 ** ((m - 69) / 12);
    function renderEar() {
        $('t-rate').textContent = `${ear.rate}배속`;
        $('t-loop').hidden = $('t-tone').hidden = !pit.on;
        $('t-rate').classList.toggle('on', ear.rate !== 1);
        for (const [id, on] of [['t-loop', !!ear.loop], ['t-tone', ear.tone]]) { $(id).classList.toggle('on', on); $(id).setAttribute('aria-pressed', String(on)); }
    }
    function setRate(r) {
        ear.rate = r;
        audio.defaultPlaybackRate = audio.playbackRate = r;   // default도: 다른 파일을 올리면 이 값으로 돌아감
        pastSync(true);
        renderEar();
        mediaSync();
    }
    function earOff() {
        if (ear.rate === 1 && !ear.loop && !ear.tone) return;
        ear.loop = null; ear.tone = false;
        setRate(1);
        syncTone();
    }
    // 되풀이하는 곳 밖으로 옮기면 옮긴 자리의 소절로
    function loopFollow(t) {
        const g = cur();
        if (!ear.loop || !g || !pit.ts || t < g.start || t >= g.end) return;
        const e = effOf(g, t);
        if (e < ear.loop[0] - 0.05 || e > ear.loop[1] + 0.05) ear.loop = phraseAt(e);
    }
    $('t-rate').addEventListener('click', () => setRate({ 1: 0.75, 0.75: 0.5, 0.5: 1 }[ear.rate]));
    $('t-loop').addEventListener('click', () => {
        const g = cur();
        ear.loop = ear.loop || !g || !pit.ts ? null : phraseAt(nowE(g));
        ear.song = g ? g.id : null;
        renderEar(); updateProgress();
    });
    $('t-tone').addEventListener('click', () => { ear.tone = !ear.tone; renderEar(); syncTone(); });
    // 기준음: 재생 중 길게 낸 음(0.3초 이상)에서만, 그 음이 시작될 때 피아노를 한 번 침. 짧은 음까지 다 쳐 봤더니 원하지 않아 뺌 (음정 연습과 같은 녹음, karaoke-live.js의 pianoNote).
    //   진짜 피아노는 1초면 20dB쯤 작아져 노래에 묻히므로 천천히 작아지게 고친 녹음(piano/long/, 6초)을 씀. 음이 그보다 길면(느리게 들을 때) 다시 침
    const TONE_VOL = 0.8, TONE_LONG = 5.5;
    function syncTone() {
        const g = cur();
        if (!ear.tone || !g || !pit.ts || st.view !== 'session' || audio.paused || document.visibilityState !== 'visible') { toneStop(); return; }
        if (!ear.on && !toneStart()) return;
        const ctx = vol.ctx, t = ctx.currentTime, live = audio.readyState > 2 && !audio.seeking;
        if (ear.ts !== pit.ts) {   // 새 곡: 나올 음을 미리 받음
            ear.ts = pit.ts; ear.bar = null;
            for (const m of new Set(pit.bars.filter(x => x.long).map(x => x.m))) pianoBuf(KaraokeLive.pianoNote(m).key);
        }
        // 스피커(특히 블루투스)로 나가기까지 걸리는 만큼 앞의 음을 냄. 녹음도 같은 ctx로 나가면(소리 키움) 똑같이 늦으므로 그대로
        const e = nowE(g) + (vol.gain ? 0 : (ctx.outputLatency || 0) * ear.rate);
        if (!live || e < ear.e - 0.15 || e > ear.e + 0.5) ear.bar = null;   // 옮겼거나 되풀이로 돌아감: 같은 음이라도 새로 침
        let b = live ? barAt(e) : null;
        // 늦는 시간이 조금씩 흔들려 막대 경계를 되넘어가도 앞 음을 또 치지 않게
        if (b && ear.bar && b !== ear.bar && b.t0 < ear.bar.t0) b = ear.bar;
        ear.e = e;
        const v = vol.muted ? 0 : TONE_VOL * Math.min(1, vol.level / 100);
        if (!b || !b.long || !v) { toneDamp(); if (!v) ear.bar = null; return; }
        if (b === ear.bar && t - ear.at < TONE_LONG) {
            if (ear.gain && v !== ear.v) { ear.gain.gain.setTargetAtTime(v, t, 0.02); ear.v = v; }
            return;
        }
        const note = KaraokeLive.pianoNote(b.m), buf = pianoBuf(note.key);
        if (buf === undefined) { toneDamp(); return; }   // 아직 받는 중: 다 받으면 그때부터
        toneDamp(0.02);   // 음이 바로 이어질 때 앞 음과 섞이지 않게 빨리
        const gain = ctx.createGain(); let src;
        if (buf) { src = ctx.createBufferSource(); src.buffer = buf; src.playbackRate.value = note.rate; gain.gain.value = v; }
        else {   // 녹음을 못 받으면 전자음 (배음을 넣은 소리: 삼각파는 휴대폰 스피커에서 낮은 음이 10dB쯤 작게 들림)
            src = ctx.createOscillator(); src.frequency.value = hz(b.m);
            src.setPeriodicWave(ctx.createPeriodicWave(new Float32Array(8), Float32Array.of(0, 1, 0.6, 0.45, 0.3, 0.2, 0.12, 0.07)));
            gain.gain.setValueAtTime(0, t); gain.gain.setTargetAtTime(v * 0.3, t, 0.02);
        }
        src.connect(gain); gain.connect(ctx.destination); src.onended = () => gain.disconnect();
        src.start();
        Object.assign(ear, { src, gain, m: b.m, v, bar: b, at: t, hits: ear.hits + 1 });
    }
    // 받아 둔 녹음 · undefined 받는 중 · null 못 받음 (10초 뒤에 다시 받아 봄)
    function pianoBuf(key) {
        const b = ear.bufs[key] || (ear.bufs[key] = { buf: undefined, busy: false, again: 0 });
        if (!b.buf && !b.busy && performance.now() >= b.again) {
            b.busy = true;
            KaraokeLive.loadPiano(key, true).then(x => { b.buf = x; }, () => { b.buf = null; b.again = performance.now() + 10000; }).then(() => { b.busy = false; });
        }
        return b.buf;
    }
    // 울리는 음을 건반에서 손을 뗀 것처럼 멈춤
    function toneDamp(tau = 0.05) {
        if (!ear.src) return;
        const { src, gain } = ear, t = vol.ctx.currentTime;
        gain.gain.cancelScheduledValues(t); gain.gain.setTargetAtTime(0, t, tau);
        src.stop(t + 0.35);
        Object.assign(ear, { src: null, gain: null, m: null, v: 0 });
    }
    function toneStart() {
        try {
            const ctx = audioCtx();
            if (ctx.state === 'suspended') ctx.resume().catch(() => {});
            Object.assign(ear, { on: true, bar: null, ts: null });
            return true;
        } catch (e) { ear.tone = false; renderEar(); return false; }   // Web Audio를 못 쓰는 기기
    }
    function toneStop() {
        if (!ear.on) return;
        toneDamp();
        Object.assign(ear, { on: false, bar: null });
        const ctx = vol.ctx, idle = () => !ear.on && !vol.gain;
        setTimeout(() => { if (idle()) ctx.suspend().then(() => { if (!idle()) ctx.resume(); }).catch(() => {}); }, 500);   // 안 쓰는 동안 쉬게 (배터리). 쉬러 가는 사이 다시 쓰면 깨움
    }
    document.addEventListener('visibilitychange', syncTone);
    // 밝은·어두운 화면이 바뀌면 그래프도 바로 (위쪽 단추 · 휴대폰 설정)
    window.addEventListener('site-theme-change', () => updateProgress());
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => setTimeout(updateProgress));
    // 시험·확인용: 지금 그래프가 보여 주는 것
    window.karaokePitch = () => {
        const g = cur(), e = g ? nowE(g) : 0, on = !!pit.ts && !!g, v = on ? viewAt(viewOf(), e) : null;
        return { on, e, span: pspan, now: on ? nowText(barAt(e)) : '', lo: v && v.lo, hi: v && v.hi, bars: pit.ts ? pit.bars.length : 0, notes: pit.ts ? pit.bars.map(b => [b.t0, b.m]) : [], share: pit.share,
            off: pit.off.map(b => [b.t0, noteName(b.m), b.c]), named: Object.values(pit.tags).map(t => t.filter(Boolean).length), phrases: pit.phrases,
            rate: ear.rate, loop: ear.loop, tone: ear.on ? { m: ear.m, v: ear.v, state: vol.ctx.state, hits: ear.hits, piano: !!ear.src && !!ear.src.buffer } : null };
    };
    // ---- 목록 아래 작은 재생 줄: 목록 화면이고 듣던 녹음(st.s)이 있으면. 재생·이전·다음은 듣기 화면 단추와 같고, 곡 이름을 누르면 듣기 화면으로
    function renderDock() {
        if (st.view === 'list' && st.shuffle && !st.s) return;   // 랜덤 다음 곡의 녹음을 읽는 동안은 줄을 그대로 (깜빡이지 않게)
        const g = st.s && cur(), on = st.view === 'list' && !!g && (isFolder() ? loadedSong >= 0 : !!audio.getAttribute('src'));
        if ($('dock').hidden === on) { $('dock').hidden = !on; document.body.classList.toggle('has-dock', on); }
        if (!on) return;
        const e = nowE(g), sh = st.shuffle;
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
    function seekTo(t) { setT(t); loopFollow(t); }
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
            if (ear.loop && g && effOf(g, t) >= ear.loop[1]) { setT(rawOf(g, ear.loop[0])); updateProgress(); return; }   // 소절 반복
            // 끝을 막 지난 때만 (다른 곡으로 옮긴 경우는 아래에서 지금 곡을 바꿈)
            if (g && t >= end - 0.06 && t < end + 0.6) {
                audio.pause(); setT(Math.max(g.start, end - 0.15)); updateProgress();
                if (st.shuffle) shufStep(1);   // 전체 랜덤: 다음 곡(다른 녹음일 수도)으로
                return;
            }   // 경계에 너무 붙으면 다음 곡으로 보여서 조금 앞
            const c = cutAt(t);
            if (c) { if (c.end >= dur() - 0.2) audio.pause(); else setT(c.end); return; }
        }
        if (ear.rate !== 1 && !audio.paused && Date.now() - (mediaSync.at || 0) > 5000) mediaSync();   // 앱의 컨트롤러는 진행바를 늘 1배로 움직임: 느리게 듣는 동안은 자주 맞춤
        const i = isFolder() ? Math.max(0, loadedSong) : songAt(t);   // 폴더 녹음은 올린 곡 파일이 지금 곡
        if (i !== st.songIdx) setSong(i); else updateProgress();
    }
    // ---- 볼륨 (0~200%, 이 기기에 기억): 100% 아래는 audio.volume, 100%를 넘기면 그때부터 Web Audio의 GainNode로 키움
    //      (한 번 GainNode로 보내면 되돌릴 수 없어 그 뒤로는 gain만 바꿈). 휴대폰 볼륨 단추는 휴대폰 전체 소리 그대로
    const vol = { level: Math.max(0, Math.min(200, Number(storageGet('karaoke_vol', '100')) || 0)), muted: storageGet('karaoke_mute', '') === '1', ctx: null, gain: null };
    if (!Number.isFinite(vol.level)) vol.level = 100;
    function audioCtx() {   // 소리 키움과 기준음이 같이 씀
        if (!vol.ctx) vol.ctx = new (window.AudioContext || window.webkitAudioContext)();
        return vol.ctx;
    }
    function boostGraph() {
        if (vol.gain) return true;
        try {
            vol.gain = audioCtx().createGain();
            vol.ctx.createMediaElementSource(audio).connect(vol.gain);
            vol.gain.connect(vol.ctx.destination);
            return true;
        } catch (e) { vol.gain = null; return false; }   // Web Audio를 못 쓰면 100%까지만
    }
    function applyVolume() {
        const v = vol.muted ? 0 : vol.level, mine = past.on ? 0 : v;   // 지난번 소리로 듣는 동안 이번 재생은 소리만 끔
        if (past.el) {
            if (v > 100 && past.on && !past.gain) try {
                past.gain = audioCtx().createGain();
                vol.ctx.createMediaElementSource(past.el).connect(past.gain);
                past.gain.connect(vol.ctx.destination);
            } catch (e) { past.gain = null; }
            const p = past.on && past.el.readyState > 0 ? v / 100 : 0;
            past.el.volume = past.gain ? 1 : Math.min(1, p);
            if (past.gain) past.gain.gain.value = p;
        }
        if (v > 100 && !vol.gain) boostGraph();
        if (vol.gain) {
            audio.volume = 1;
            vol.gain.gain.value = mine / 100;
            if (vol.ctx.state === 'suspended') vol.ctx.resume().catch(() => {});
        } else audio.volume = Math.min(1, mine / 100);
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
    audio.addEventListener('play', () => { if (vol.gain && vol.ctx.state === 'suspended') vol.ctx.resume().catch(() => {}); });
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
    audio.addEventListener('pause', syncTone);

    // ---- 휴대폰 재생 컨트롤러 (앱 1.43부터, 알림바·잠금 화면·이어폰 단추): 재생 상태를 알리고 누른 단추를 받음
    const canMedia = !!(app && app.karaokeMedia);
    function mediaSync() {
        if (!canMedia) return;
        mediaSync.at = Date.now();
        const g = cur();
        try {
            if (!st.s || !g || !audio.getAttribute('src')) { app.karaokeMedia('null'); return; }
            app.karaokeMedia(JSON.stringify({ playing: !audio.paused, title: `${g.n} · ${songName(g)}`, artist: nameOf(st.s.session),
                position: nowE(g), duration: g.length }));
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
        // 곡 끝까지 들었으면(녹음 끝 포함) 그 곡 처음부터 (소절 반복 중이면 그 소절 처음부터)
        if (g && (audio.ended || !audio.getAttribute('src') || t < g.start - 0.5 || t >= songEnd(g) - 0.3)) playFrom(ear.loop ? rawOf(g, ear.loop[0]) : g.start);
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
        const w = $('wave').hidden ? $('p-map') : $('wave');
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
    audio.addEventListener('ended', () => {   // 녹음·곡 파일 끝
        if (ear.loop && cur()) playFrom(rawOf(cur(), ear.loop[0]));
        else if (st.shuffle && !st.preview) shufStep(1);
    });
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
    // 파형(음정이 있는 곡은 음정 지도)을 누르거나 끌면 그 자리로
    function waveSeek(e) {
        const g = cur(), rect = e.currentTarget.getBoundingClientRect();
        if (!g || !rect.width) return;
        const f = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
        st.preview = null;
        seekTo(Math.min(rawOf(g, g.length * f), g.end - 0.1));
        updateProgress();
    }
    for (const el of [$('wave'), $('p-map')]) {
        el.addEventListener('pointerdown', e => { waveSeek(e); el.setPointerCapture(e.pointerId); waveSeek.drag = true; });
        el.addEventListener('pointermove', e => { if (waveSeek.drag) waveSeek(e); });
        // 놓아도 재생을 시작하지 않음 (멈춰 있으면 자리만 옮김, 재생 중이면 그 자리부터 계속)
        el.addEventListener('pointerup', () => { waveSeek.drag = false; });
        el.addEventListener('pointercancel', () => { waveSeek.drag = false; });
    }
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
            + `<button type="button" class="small" data-kind="${kind}" data-k="${k}"${kind === 'cuts' ? ' style="color:var(--lt, #B91C1C) var(--dk, #F87171)"' : ''}>${act}</button></div>`;
        const who = x => `${esc(x.title)}${x.artist ? ` · ${esc(x.artist)}` : ''}${x.sure === 'low' ? ' <span class="ai-low">?</span>' : ''}`;
        let html = `<p class="sub">AI가 녹음을 듣고 고른 곳이에요. 들어보고 하나씩 고르거나 모두 적용해요 · 원본은 그대로라 언제든 되살릴 수 있어요.</p>`;
        if ((a.cuts || []).length) html += `<div class="ai-h">노래가 아닌 곳 (빼기)</div>`
            + a.cuts.map((x, k) => `<div class="srow"><span class="grow">${clock(x.start)}–${clock(x.end)} (${clock(x.end - x.start)})</span>`
                + `<button type="button" class="small" data-hear='${JSON.stringify({ a: x.start, b: x.end, cut: 1 })}'>들어보기</button>`
                + `<button type="button" class="small" data-range="${k}">범위</button>`
                + `<button type="button" class="small" data-skip="${k}">안 빼기</button>`
                + `<button type="button" class="small" data-kind="cuts" data-k="${k}" style="color:var(--lt, #B91C1C) var(--dk, #F87171)">빼기</button></div>`).join('');
        if ((a.splits || []).length) html += `<div class="ai-h">새 곡이 시작하는 곳 (나누기)</div>`
            + a.splits.map((x, k) => row(`${clock(x.at)}부터 새 곡${x.title ? ` · ${esc(x.title)}` : ''}`, 'splits', k, '나누기',
                { a: Math.max(0, x.at - 15), b: Math.min(dur(), x.at + 15), mark: x.at, from: Math.max(0, x.at - 3) })).join('');
        const again = k => a.asking === k ? `<button type="button" class="chip" disabled>↻ 찾는 중…</button>`
            : `<button type="button" class="chip" data-retitle="${k}"${a.asking != null ? ' disabled' : ''}>↻ 다시 찾기</button>`;
        if ((a.titles || []).length || (a.others || []).length) {
            html += `<div class="ai-h">곡 제목 (가사로 찾은 것)<button type="button" class="link-btn" id="ai-retitle">모든 곡 다시 찾기</button></div>`;
            if (a.title_error) html += `<p class="hint-line" style="color:var(--lt, #B91C1C) var(--dk, #F87171)">${esc(a.title_error)}</p>`;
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
            + (q != null ? `<p class="hint-line">조용한 곳으로 맞추기 · <button type="button" class="link-btn" id="z-rec" style="color:var(--lt, #1D4ED8) var(--dk, #93C5FD)">${clockT(q)} 추천</button></p>` : ''));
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
            + `</select><button type="button" class="primary grow bad-btn" id="z-save" style="background:#B91C1C;border-color:#B91C1C;color:#fff">${o.cut ? '저장' : '이 구간 빼기'}</button></div>`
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
                + `<button type="button" class="small" data-hear="${k}">들어보기</button><button type="button" class="small" data-take="${k}" style="color:var(--lt, #B91C1C) var(--dk, #F87171)">빼기</button></div>`).join('')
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
                    + `<div class="field"><button type="button" class="grow" data-x>그만두기</button><button type="button" class="primary grow" id="del-ok" style="background:#DC2626;border-color:#DC2626;color:#fff">지우기</button></div>`;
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
        if (st.view !== 'session') { earOff(); pastOff(); }
        renderPitchMeta();   // 편집 화면에는 지도 대신 파형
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
