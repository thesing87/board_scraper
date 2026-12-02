// 노래 녹음 (/karaoke/, YeYe홈 앱의 '노래' 탭): 서버 karaoke.py (/api/ledger/karaoke, 가계부 관리자만)
// - 목록: 녹음 시작(앱) · 녹음 기록(이 휴대폰에서 올리는 중인 것 먼저) · 즐겨찾기 곡
// - 녹음 중(앱): 시간·소리 크기 막대·다음 곡·지금 곡 제목·일시정지·녹음 끝·이번 녹음 곡 목록. 녹음은 앱(KaraokeRecorder)이 하고
//   페이지는 LedgerApp.karaokeState()를 읽어 그림 (녹음 중에는 0.15초마다, 아니면 2초마다 — 올리기 진행)
// - 듣기(#s-id, 즐겨찾기 곡은 #s-id-곡id): 녹음 파일 하나를 곡 경계대로. 파형(서버가 0.5초마다 계산)·10초·이전/다음 곡,
//   곡을 누르면 그 곡부터, 길게 누르거나 ⋯이면 제목·즐겨찾기·시작 자리 옮기기·앞 곡과 합치기·내려받기. '여기서 나누기'는 지금 재생 위치에서 새 곡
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
    const STAR = '<svg class="star-i" viewBox="0 0 24 24" aria-label="즐겨찾기"><path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.8-5.2 2.8 1-5.8-4.3-4.1 5.9-.9z"/></svg>';
    const CHEV = '<svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';
    const PLAY = '<svg class="play-i" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5l11 7-11 7z"/></svg>';
    const st = { me: null, list: null, view: 'list', s: null, peaks: null, rec: null, songIdx: -1, pendingSeek: null };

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
    function dtHtml(started) {
        const d = parseDay(started);
        return `<div class="dt"><b>${d.getDate()}</b><span>${d.getMonth() + 1}월 ${WD[d.getDay()]}</span></div>`;
    }
    const whenFull = s => { const d = parseDay(s); return `${d.getMonth() + 1}월 ${d.getDate()}일 (${WD[d.getDay()]}) ${s.slice(11, 16)}`; };

    // ==========================================
    // 불러오기
    // ==========================================
    async function load() {
        const { status, data } = await req('/api/ledger/karaoke');
        if (status === 401) {
            const token = storageGet('admin_token', '');
            if (token && !load.triedToken) {
                load.triedToken = true;
                if ((await req('/api/ledger/session', { action: 'login', password: token })).status === 200) { load(); return; }
            }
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
        if (!name || !password) { $('auth-msg').textContent = '이름과 비밀번호를 넣어 주세요.'; return; }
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
        const sub = [`${(u.songs || 0)}곡`, minutes(u.duration), mb(u.size || 0)].join(' · ');
        return `<div class="row local" data-client="${esc(u.client)}">${dtHtml(u.started_at)}<div class="grow"><b>${esc(u.title || dayName(u.started_at))}</b>`
            + `<div class="sub">${sub}${u.error ? ` · ${esc(u.error)}` : ''}</div>`
            + (u.state !== 'up' ? `<div class="acts"><button type="button" class="small" data-up="${esc(u.client)}">지금 올리기</button></div>` : '')
            + `</div>${pill}</div>`;
    }
    function renderList() {
        renderStart();
        const uploads = (st.rec && st.rec.uploads) || [];
        const sessions = st.list ? st.list.sessions : [];
        let html = uploads.map(localRow).join('');
        html += sessions.map(s => `<button type="button" class="row" data-s="${s.id}">${dtHtml(s.started_at)}<div class="grow"><b>${esc(nameOf(s))}</b>`
            + `<div class="sub">${s.songs}곡 · ${minutes(s.duration)} · ${mb(s.size)}</div></div>`
            + (s.status === 'processing' ? '<span class="pill wait">정리 중</span>' : s.favorites ? STAR : CHEV) + '</button>').join('');
        $('sessions').innerHTML = html || `<p class="none">${canRec ? '아직 녹음이 없어요 · 노래방에서 녹음 시작을 눌러 보세요' : '아직 녹음이 없어요'}</p>`;
        const favs = st.list ? st.list.favorites : [];
        $('fav-wrap').hidden = !favs.length;
        $('favs').innerHTML = favs.map(f => `<button type="button" class="row" data-fav="${f.session_id}-${f.id}">${STAR}<div class="grow"><b>${esc(f.title || `${f.n}번째 곡`)}</b>`
            + `<div class="sub">${esc(f.session_title || dayName(f.started_at))} · ${clock(f.end - f.start)}</div></div>${PLAY}</button>`).join('');
    }
    $('sessions').addEventListener('click', e => {
        const up = e.target.closest('[data-up]');
        if (up) { try { app.karaokeUploadNow(); } catch (err) { /* 예전 앱 */ } up.disabled = true; up.textContent = '올리는 중…'; return; }
        const row = e.target.closest('[data-s]');
        if (row) go(`#s-${row.dataset.s}`);
    });
    $('favs').addEventListener('click', e => {
        const row = e.target.closest('[data-fav]');
        if (row) go(`#s-${row.dataset.fav}`);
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
        openSheet('녹음을 끝낼까요?', `<p class="sub">녹음 ${clockLong(st.rec ? st.rec.elapsed : 0)} · 끝내면 NAS로 올려요 (Wi-Fi일 때, 지금 올리기도 돼요)</p>`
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
    // 듣기
    // ==========================================
    const audio = $('audio');
    async function openSession(id, songId) {
        if (!st.s || st.s.session.id !== id) {
            audio.pause();
            st.s = null; st.peaks = null; st.songIdx = -1;
            $('s-title').textContent = ''; $('s-meta').textContent = ''; $('songs').innerHTML = ''; $('wave').innerHTML = '';
            const { status, data } = await req(`/api/ledger/karaoke/session?id=${id}`);
            if (status !== 200) { $('s-msg').textContent = msgOf(data); return; }
            st.s = data;
            audio.src = `/api/ledger/karaoke/audio/${id}`;
            loadPeaks(id);
        }
        $('s-msg').textContent = '';
        renderSession();
        const song = songId ? st.s.items.find(x => x.id === songId) : null;
        if (song) playFrom(song.start);
        else if (st.songIdx < 0) setSong(0);
    }
    async function loadPeaks(id) {
        const { status, data } = await req(`/api/ledger/karaoke/peaks?id=${id}`);
        if (status === 200 && st.s && st.s.session.id === id) { st.peaks = data; drawWave(true); }
    }
    function renderSession() {
        const s = st.s.session;
        $('s-title').textContent = nameOf(s);
        $('s-meta').textContent = `${whenFull(s.started_at)} · ${st.s.items.length}곡 · ${minutes(s.duration)}`;
        $('p-wait').hidden = s.status !== 'processing';
        $('songs').innerHTML = st.s.items.map((g, i) => `<div class="song${i === st.songIdx ? ' now' : ''}" data-g="${i}"><span class="n">${g.n}</span>`
            + `<span class="t${g.title ? '' : ' empty'}">${esc(g.title || '제목 없음 · 눌러서 넣기')}</span>${g.favorite ? STAR : ''}`
            + `<span class="tm">${clock(g.end - g.start)}</span><button type="button" class="more" data-more="${i}" aria-label="고치기">⋯</button></div>`).join('');
        renderPlayer();
    }
    const songAt = t => { const items = st.s.items; let i = 0; while (i + 1 < items.length && items[i + 1].start <= t + 0.05) i++; return i; };
    const cur = () => st.s && st.s.items[Math.max(0, st.songIdx)];
    function setSong(i) {
        if (!st.s) return;
        i = Math.max(0, Math.min(st.s.items.length - 1, i));
        if (i === st.songIdx) return;
        st.songIdx = i;
        [...$('songs').children].forEach((el, k) => el.classList.toggle('now', k === i));
        renderPlayer();
        drawWave(true);
    }
    function renderPlayer() {
        const g = cur();
        if (!g) return;
        $('p-title').textContent = g.title || `${g.n}번째 곡`;
        $('p-star').classList.toggle('on', g.favorite);
        $('p-star').setAttribute('aria-pressed', g.favorite ? 'true' : 'false');
        $('p-len').textContent = clock(g.end - g.start);
        updateProgress();
    }
    const WAVE_N = () => Math.max(40, Math.min(160, Math.floor($('wave').clientWidth / 4) || 80));
    function drawWave(rebuild) {
        const g = cur();
        if (!g) return;
        const n = WAVE_N(), wave = $('wave');
        if (rebuild || wave.children.length !== n) {
            const p = st.peaks && st.peaks.peaks && st.peaks.peaks.length ? st.peaks : null;
            const vals = [];
            for (let k = 0; k < n; k++) {
                if (!p) { vals.push(8); continue; }
                const a = Math.floor((g.start + (g.end - g.start) * k / n) / p.step), b = Math.max(a + 1, Math.floor((g.start + (g.end - g.start) * (k + 1) / n) / p.step));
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
        const t = Math.max(0, Math.min(g.end - g.start, audio.currentTime - g.start));
        $('p-cur').textContent = clock(t);
        const bars = $('wave').children, upto = Math.round(t / Math.max(0.1, g.end - g.start) * bars.length);
        for (let k = 0; k < bars.length; k++) bars[k].classList.toggle('p', k < upto);
    }
    function playFrom(t) {
        if (audio.readyState < 1) { st.pendingSeek = t; } else audio.currentTime = t;
        setSong(songAt(t));
        updateProgress();
        audio.play().catch(() => { /* 사용자가 누르기 전 */ });
    }
    audio.addEventListener('loadedmetadata', () => { if (st.pendingSeek != null) { audio.currentTime = st.pendingSeek; st.pendingSeek = null; } });
    audio.addEventListener('timeupdate', () => { if (!st.s) return; const i = songAt(audio.currentTime); if (i !== st.songIdx) setSong(i); else updateProgress(); });
    const setPlayIcon = () => { $('p-play-i').innerHTML = audio.paused ? '<path d="M8 5l11 7-11 7z"/>' : '<path d="M8 5v14M16 5v14"/>'; $('p-play').setAttribute('aria-label', audio.paused ? '재생' : '일시정지'); };
    audio.addEventListener('play', setPlayIcon);
    audio.addEventListener('pause', setPlayIcon);
    audio.addEventListener('error', () => { if (st.s) $('s-msg').textContent = '녹음 파일을 열지 못했어요'; });
    $('p-play').addEventListener('click', () => {
        if (!audio.paused) { audio.pause(); return; }
        const g = cur();
        if (g && (audio.currentTime < g.start - 0.5 || audio.currentTime >= g.end - 0.2)) playFrom(g.start);
        else audio.play().catch(() => { $('s-msg').textContent = '재생하지 못했어요'; });
    });
    const seekBy = d => { const t = Math.max(0, Math.min((st.s ? st.s.session.duration : 0) - 0.2, audio.currentTime + d)); playFrom(t); };
    $('p-back10').addEventListener('click', () => seekBy(-10));
    $('p-fwd10').addEventListener('click', () => seekBy(10));
    $('p-prev').addEventListener('click', () => {
        const g = cur();
        if (!g) return;
        // 곡 앞부분(3초 안)이면 앞 곡으로, 아니면 이 곡 처음으로
        const i = audio.currentTime - g.start < 3 ? Math.max(0, st.songIdx - 1) : st.songIdx;
        playFrom(st.s.items[i].start);
    });
    $('p-next').addEventListener('click', () => { if (st.s && st.songIdx + 1 < st.s.items.length) playFrom(st.s.items[st.songIdx + 1].start); });
    // 파형을 누르거나 끌면 그 자리로
    function waveSeek(e) {
        const g = cur(), rect = $('wave').getBoundingClientRect();
        if (!g || !rect.width) return;
        const f = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
        const t = g.start + (g.end - g.start) * f;
        if (audio.readyState < 1) st.pendingSeek = t; else audio.currentTime = Math.min(t, g.end - 0.1);
        updateProgress();
    }
    $('wave').addEventListener('pointerdown', e => { waveSeek(e); $('wave').setPointerCapture(e.pointerId); waveSeek.drag = true; });
    $('wave').addEventListener('pointermove', e => { if (waveSeek.drag) waveSeek(e); });
    $('wave').addEventListener('pointerup', () => { waveSeek.drag = false; if (audio.paused) audio.play().catch(() => {}); });
    $('wave').addEventListener('pointercancel', () => { waveSeek.drag = false; });
    window.addEventListener('resize', () => { if (st.view === 'session') drawWave(true); });

    // 곡 줄: 누르면 그 곡부터, 길게 누르거나 ⋯이면 고치기
    let pressTimer = null, pressed = false;
    $('songs').addEventListener('pointerdown', e => {
        const row = e.target.closest('[data-g]');
        if (!row || e.target.closest('[data-more]')) return;
        pressed = false;
        clearTimeout(pressTimer);
        pressTimer = setTimeout(() => { pressed = true; songSheet(+row.dataset.g); }, 550);
    });
    ['pointerup', 'pointercancel', 'pointerleave'].forEach(t => $('songs').addEventListener(t, () => clearTimeout(pressTimer)));
    $('songs').addEventListener('contextmenu', e => e.preventDefault());
    $('songs').addEventListener('click', e => {
        const more = e.target.closest('[data-more]');
        if (more) { songSheet(+more.dataset.more); return; }
        const row = e.target.closest('[data-g]');
        if (!row || pressed) { pressed = false; return; }
        const g = st.s.items[+row.dataset.g];
        if (!g.title) { songSheet(+row.dataset.g, true); return; }
        playFrom(g.start);
    });

    async function songAct(action, more) {
        const { status, data } = await act(action, more);
        if (status !== 200) { $('sheet-wrap').hidden ? ($('s-msg').textContent = msgOf(data)) : ($('sheet-msg').textContent = msgOf(data)); return false; }
        const keepT = audio.currentTime;
        st.s = { session: data.session, items: data.items };
        st.songIdx = -1;
        renderSession();
        setSong(songAt(keepT));
        return true;
    }
    function songSheet(i, titleFirst) {
        const g = st.s.items[i];
        const t = audio.currentTime, inside = t > g.start + 1 && t < g.end - 1;
        openSheet(`${g.n}번째 곡 · ${clock(g.end - g.start)}`,
            `<div class="field"><input id="t-in" maxlength="60" placeholder="곡 제목" value="${esc(g.title)}"><button type="button" class="primary" id="t-ok">저장</button></div>`
            + `<button type="button" class="opt" data-o="play">▶ 이 곡 듣기</button>`
            + `<button type="button" class="opt" data-o="fav">${g.favorite ? '★ 즐겨찾기에서 빼기' : '☆ 즐겨찾기'}</button>`
            + (i > 0 ? `<button type="button" class="opt" data-o="start">⇤ 시작을 지금 재생 위치로<small>${clock(t)}</small></button>` : '')
            + (inside ? `<button type="button" class="opt" data-o="split">✂ 지금 재생 위치에서 나누기<small>${clock(t)}</small></button>` : '')
            + (i > 0 ? `<button type="button" class="opt" data-o="merge">⇡ 앞 곡과 합치기</button>` : '')
            + `<button type="button" class="opt" data-o="dl">⇩ 이 곡 내려받기</button>`
            + (canRec ? `<button type="button" class="opt" data-o="share">↗ 이 곡 공유</button>` : ''));
        const save = async () => { if (await songAct('song-title', { song: g.id, title: $('t-in').value.trim() })) closeSheet(); };
        $('t-ok').addEventListener('click', save);
        $('t-in').addEventListener('keydown', e => { if (e.key === 'Enter') save(); });
        if (titleFirst) setTimeout(() => $('t-in').focus(), 50);
        $('sheet-body').addEventListener('click', async e => {
            const o = e.target.closest('[data-o]');
            if (!o) return;
            const what = o.dataset.o;
            if (what === 'play') { closeSheet(); playFrom(g.start); }
            else if (what === 'fav') { if (await songAct('song-fav', { song: g.id, on: !g.favorite })) closeSheet(); }
            else if (what === 'start') { if (await songAct('song-start', { song: g.id, start: Math.round(t * 10) / 10 })) closeSheet(); }
            else if (what === 'split') { if (await songAct('split', { id: st.s.session.id, at: Math.round(t * 10) / 10 })) closeSheet(); }
            else if (what === 'merge') { if (await songAct('merge', { song: g.id })) closeSheet(); }
            else if (what === 'dl') { closeSheet(); download({ song: g.id }); }
            else if (what === 'share') { closeSheet(); share(g); }
        });
    }
    $('p-star').addEventListener('click', () => { const g = cur(); if (g) songAct('song-fav', { song: g.id, on: !g.favorite }); });
    $('split-btn').addEventListener('click', () => {
        if (!st.s) return;
        const t = Math.round(audio.currentTime * 10) / 10;
        openSheet('여기서 나누기', `<p class="sub">지금 재생 위치 ${clock(t)}에서 새 곡을 시작해요. 곡이 바뀐 자리에서 멈춘 뒤 눌러 주세요.</p>`
            + `<div class="field"><button type="button" class="grow" data-x>그만두기</button><button type="button" class="primary grow" id="split-ok">나누기</button></div>`);
        $('sheet-body').querySelector('[data-x]').addEventListener('click', closeSheet);
        $('split-ok').addEventListener('click', async () => { if (await songAct('split', { id: st.s.session.id, at: t })) closeSheet(); });
    });

    async function download(what) {
        $('s-msg').textContent = '';
        const { status, data } = await act('link', what);
        if (status !== 200) { $('s-msg').textContent = msgOf(data); return; }
        location.href = data.url;   // 열쇠 주소 (앱에서는 바깥 브라우저가 받음)
    }
    async function share(g) {
        $('s-msg').textContent = '';
        const { status, data } = await act('link', { song: g.id });
        if (status !== 200) { $('s-msg').textContent = msgOf(data); return; }
        try { app.karaokeShare(location.origin + data.url, `${g.title || `${g.n}번째 곡`}.m4a`); $('s-msg').className = 'msg ok'; $('s-msg').textContent = '공유할 파일을 받는 중이에요…'; setTimeout(() => { $('s-msg').className = 'msg'; $('s-msg').textContent = ''; }, 4000); }
        catch (e) { $('s-msg').textContent = '앱을 새 버전으로 바꿔 주세요'; }
    }
    $('dl-song').addEventListener('click', () => { const g = cur(); if (g) download({ song: g.id }); });
    $('share-song').addEventListener('click', () => { const g = cur(); if (g) share(g); });

    // 녹음 메뉴: 이름 바꾸기 · 전체 내려받기 · 지우기
    $('s-menu').addEventListener('click', () => {
        const s = st.s && st.s.session;
        if (!s) return;
        openSheet(nameOf(s), `<div class="field"><input id="n-in" maxlength="40" placeholder="코인노래방 · 홍대" value="${esc(s.title)}"><button type="button" class="primary" id="n-ok">이름 저장</button></div>`
            + `<button type="button" class="opt" data-o="dl">⇩ 녹음 전체 내려받기<small>${mb(s.size)}</small></button>`
            + `<button type="button" class="opt bad" data-o="del">녹음 지우기</button>`);
        $('n-ok').addEventListener('click', async () => {
            const { status, data } = await act('rename', { id: s.id, title: $('n-in').value.trim() });
            if (status !== 200) { $('sheet-msg').textContent = msgOf(data); return; }
            st.s.session = data.session; renderSession(); closeSheet(); load();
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
                    closeSheet(); audio.pause(); audio.removeAttribute('src'); st.s = null;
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
        const body = $('sheet-body').cloneNode(false);   // 지난 창의 듣기를 떼어냄
        $('sheet-body').replaceWith(body);
        body.innerHTML = html;
        $('sheet-msg').textContent = '';
        $('sheet-wrap').hidden = false;
    }
    function closeSheet() { $('sheet-wrap').hidden = true; }
    $('sheet-x').addEventListener('click', closeSheet);
    $('sheet-wrap').addEventListener('click', e => { if (e.target === $('sheet-wrap')) closeSheet(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('sheet-wrap').hidden) closeSheet(); });

    // ==========================================
    // 화면 옮기기 (#rec · #s-id · #s-id-곡id)
    // ==========================================
    function go(hash) { history.pushState(null, '', hash || location.pathname); applyHash(); }
    function applyHash() {
        const h = location.hash;
        const m = h.match(/^#s-(\d+)(?:-(\d+))?$/);
        const recording = st.rec && st.rec.recording;
        st.view = recording && (h === '#rec' || !m) ? 'rec' : m ? 'session' : 'list';
        $('list-view').hidden = st.view !== 'list';
        $('rec-view').hidden = st.view !== 'rec';
        $('session-view').hidden = st.view !== 'session';
        if (st.view === 'list') { renderList(); if (load.routed) load(); }   // 듣기에서 고친 것(즐겨찾기·곡 수)을 새로
        else if (st.view === 'rec') { renderRec.sig = ''; renderRec(); }
        else openSession(+m[1], m[2] ? +m[2] : null);
        window.scrollTo(0, 0);
    }
    window.addEventListener('popstate', applyHash);
    $('s-back').addEventListener('click', () => { if (history.state === null && document.referrer === '') go(''); else history.back(); });

    // 앱(YeYe홈)과
    window.appBusy = () => !$('sheet-wrap').hidden || !!waveSeek.drag;
    window.ledgerBack = () => {
        if (!$('sheet-wrap').hidden) { closeSheet(); return true; }
        if (st.view === 'session') { go(''); return true; }
        return false;
    };
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') { poll(); if (st.view === 'list') load(); } });
    if (canRec) { st.rec = readRec(); }
    load();
    poll();
})();
