// 메모 (/memo/, YeYe홈 앱의 '메모' 탭): 서버 memo.py (/api/ledger/memo, 가계부 로그인)
// - 목록: 거르기(전체·나에게·알림·내가 쓴)·찾기, 고정 → 새 메모·알림 예정 → 그 밖. 체크리스트는 목록에서 바로 체크
//   왼쪽으로 밀면 고정·끝냄·지우기(지우기는 쓴 사람·관리자만)
// - 메모 열기(?open=id 또는 앱이 window.appOpenMemo): 열면 읽음. 체크·사진 크게·고정·다시 알림(나에게만)·끝냄·고치기·지우기
// - 쓰기·고치기 창: 글/체크리스트, 사진 4장(휴대폰에서 줄여 저장 뒤 올림), 받는 사람(안 고르면 모두), 알림(빠른 칩·날짜·시각·반복), 고정
// - 지난 메모(#past), 설정(#settings: 이 휴대폰 알림(앱 1.37부터), 지난 메모 보관 일수(모두 함께), 홈 카드 보이기(이 기기))
// - 앱에 안 읽은 수를 알림 (LedgerApp.setMemoBadge, 위쪽 탭의 빨간 수)
// - 알림바 고정 (서버): 메모 열기의 '알림바' → 고르는 줄(#bar-row) '모두에게'(볼 수 있는 사람 모두의 휴대폰, 앱 1.48부터) ·
//   '나에게만'(내 휴대폰들만) → action bar {scope}. 고정한 것을 다시 누르면 바로 내림 (모두에게 고정은 모두에게서)
//   앱에는 LedgerApp.setBarPin으로 바로 띄우게 하고(예전 앱 1.38~1.47은 누른 이 휴대폰에만), 메모를 다시 읽을 때마다 refreshBar로 서버에 맞춤
'use strict';

(function () {
    const $ = id => document.getElementById(id);
    const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const pad = n => String(n).padStart(2, '0');
    const WD = '일월화수목금토';
    const app = window.LedgerApp || null;
    if (app) document.documentElement.classList.add('in-app');
    const storageGet = (k, d) => { try { return localStorage.getItem(k) ?? d; } catch (e) { return d; } };
    const storageSet = (k, v) => { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { /* 저장 불가 */ } };
    const st = { me: null, data: null, past: null, filter: 'all', q: '', view: 'list', openId: null, edit: null };
    // 사람 색 (가계부의 사람 순서와 같은 차례)
    const COLORS = ['#7F77DD', '#1D9E75', '#EF9F27', '#378ADD', '#D4537E', '#639922', '#D85A30'];
    const memberIndex = id => { const i = (st.data ? st.data.members : []).findIndex(m => m.id === id); return i < 0 ? (id || 0) : i; };
    const colorOf = id => COLORS[memberIndex(id) % COLORS.length];
    const nameOf = id => { const m = (st.data ? st.data.members : []).find(x => x.id === id); return m ? m.name : '?'; };
    const whoHtml = (id, extra) => `<span class="who"><i style="background:${colorOf(id)}"></i>${id === st.me.id ? '나' : esc(nameOf(id))}${extra ? ` · ${esc(extra)}` : ''}</span>`;
    const photoUrl = (id, thumb) => `/api/ledger/memo-photo/${id}${thumb ? '_t' : ''}.jpg`;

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
    const act = (action, id, more) => req('/api/ledger/memo', { action, id, ...(more || {}) });

    // ---------- 시각 표시
    const parseWhen = s => { const [d, t] = s.split(' '); const [y, m, dd] = d.split('-').map(Number); const [hh, mm] = t.split(':').map(Number); return new Date(y, m - 1, dd, hh, mm); };
    const ymd = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const hm = d => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
    const whenStr = d => `${ymd(d)} ${hm(d)}`;
    function whenLabel(s) {
        const d = parseWhen(s), t = new Date(), day0 = new Date(t.getFullYear(), t.getMonth(), t.getDate());
        const diff = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - day0) / 86400000);
        const day = diff === 0 ? '오늘' : diff === 1 ? '내일' : diff > 1 && diff < 7 ? WD[d.getDay()] : `${d.getMonth() + 1}/${d.getDate()}`;
        return `${day} ${hm(d)}`;
    }
    function untilLabel(s) {
        const min = Math.round((parseWhen(s) - new Date()) / 60000);
        if (min < 0) return '';
        if (min < 60) return `${Math.max(1, min)}분 뒤`;
        if (min < 24 * 60) return `${Math.round(min / 60)}시간 뒤`;
        return '';
    }
    const soon = s => s && parseWhen(s) - new Date() < 24 * 3600 * 1000;
    function agoLabel(s) {
        if (!s) return '';
        const d = new Date(s.replace(' ', 'T')), min = Math.round((new Date() - d) / 60000);
        if (min < 1) return '방금';
        if (min < 60) return `${min}분 전`;
        const t = new Date(), y = new Date(t.getFullYear(), t.getMonth(), t.getDate() - 1);
        if (d.toDateString() === t.toDateString()) return `${Math.floor(min / 60)}시간 전`;
        if (d.toDateString() === y.toDateString()) return '어제';
        return d.getFullYear() === t.getFullYear() ? `${d.getMonth() + 1}/${d.getDate()}` : `${String(d.getFullYear()).slice(2)}/${d.getMonth() + 1}/${d.getDate()}`;
    }
    const shortTime = s => s ? `${+s.slice(5, 7)}/${+s.slice(8, 10)} ${s.slice(11, 16)}` : '';
    const REPEAT = { day: '매일', week: '매주', month: '매달' };
    // 알림: 시간보다 몇 분 먼저 (0은 정시)
    const ALERT_PRESETS = [0, 10, 30, 60, 180, 1440], ALERTS_MAX = 5;
    function beforeLabel(min) {
        if (!min) return '정시';
        const d = Math.floor(min / 1440), h = Math.floor(min % 1440 / 60), mm = min % 60;
        return [d ? `${d}일` : '', h ? `${h}시간` : '', mm ? `${mm}분` : ''].filter(Boolean).join(' ') + ' 전';
    }
    // 목록·자세히의 알림 꼬리: 정시만이면 없음, 알림 없음은 🔕
    const alertsLabel = m => !m.alerts || !m.alerts.length ? '🔕 알림 없음'
        : m.alerts.length === 1 && !m.alerts[0] ? '' : '🔔 ' + [...m.alerts].sort((a, b) => b - a).map(beforeLabel).join(', ');

    // ---------- 불러오기
    // 체크: 누른 횟수(n), 답을 기다리는 수(wait), 방금 다 끝낸 메모(done)
    const chk = { n: 0, wait: 0, done: 0 };
    async function load() {
        const n = chk.n;
        const { status, data } = await req('/api/ledger/memo');
        if (status === 401) {
            st.me = null;
            $('app').hidden = true;
            $('auth').hidden = false;
            return;
        }
        if (status === 403) { if (window.siteNav) window.siteNav.denied(); return; }
        if (status !== 200) { $('list-msg').textContent = status ? '불러오지 못했어요 · 잠시 뒤 다시 해 주세요' : '연결이 안 돼요 · 인터넷을 확인해 주세요'; return; }
        if (n !== chk.n || chk.wait) return;   // 읽는 사이에 체크를 눌렀음: 옛 내용이라 버림 (방금 누른 칸이 풀려 보임). 그 체크의 답이 오면 다시 읽음
        $('list-msg').textContent = '';
        st.me = data.user;
        st.data = data;
        // 앱이 서버에서 새로 읽어 알림바를 맞춤 (체크·고치기·끝냄 뒤에도 이 load를 거침)
        try {
            if (barShared || (canBar && barIds().size)) app.refreshBar();
        } catch (e) { /* 예전 앱 */ }
        $('auth').hidden = true;
        $('app').hidden = false;
        badge();
        handleOpenParam();
        render();
        if (st.view === 'past') loadPast();
        takeShared();
        return true;
    }
    async function loadPast() {
        const { status, data } = await req('/api/ledger/memo?view=past');
        if (status === 200) { st.past = data.memos; renderPast(); }
    }
    window.memoRefresh = load;
    function badge() {
        const n = st.data.memos.filter(m => !m.read).length;
        try { if (app && app.setMemoBadge) app.setMemoBadge(n); } catch (e) { /* 예전 앱 */ }
    }
    // 예전 앱(1.38~1.47)이 이 휴대폰에만 고정한 메모. 브라우저면 빈 것. 앱 1.48부터는 서버의 m.bar를 따름(barShared)
    const canBar = !!(app && app.setBarPin), barShared = !!(app && app.barShared);
    function barIds() {
        try { return canBar ? new Set(JSON.parse(app.barPinned())) : new Set(); } catch (e) { return new Set(); }
    }
    function barText(m) {
        if (m.kind === 'check') {
            const left = m.items.filter(i => i.checked_by == null);
            return [`${m.title || '체크리스트'} · ${m.items.length - left.length}/${m.items.length}`, left.map(i => `☐ ${i.text}`).join(' · ')];
        }
        if (m.title) return [m.title, m.body];
        const [first, ...rest] = m.body.trim().split(/\n/);
        return [first || '메모', rest.join('\n').trim()];
    }
    const findMemo = id => (st.data ? st.data.memos : []).find(m => m.id === id) || (st.past || []).find(m => m.id === id);

    // ---------- 로그인
    $('login-form').addEventListener('submit', async e => {
        e.preventDefault();
        const name = $('login-name').value.trim(), password = $('login-pw').value;
        if (!name || !password) { $('auth-msg').textContent = '아이디와 비밀번호를 넣어 주세요.'; return; }
        const { status, data } = await req('/api/ledger/session', { action: 'login', name, password });
        if (status !== 200) { $('auth-msg').textContent = msgOf(data); return; }
        $('login-pw').value = '';
        storageSet('ledger_user', data.user.name);
        try { if (app && app.loggedIn) app.loggedIn(); } catch (err) { /* 예전 앱 */ }
        load();
    });

    // ==========================================
    // 보기 바꾸기: 목록 · 지난 메모(#past) · 설정(#settings) · 메모 열기(#m아이디)
    // ==========================================
    function viewFromHash() {
        const h = location.hash;
        if (h === '#past') return { view: 'past' };
        if (h === '#settings') return { view: 'set' };
        const m = /^#m(\d+)$/.exec(h);
        if (m) return { view: 'detail', id: Number(m[1]) };
        return { view: 'list' };
    }
    function go(hash) {
        if (location.hash === hash) return;
        history.pushState({ memo: 1 }, '', hash || (location.pathname + location.search));
        applyHash();
    }
    function back() {
        if ((history.state || {}).memo) history.back();
        else { history.replaceState(null, '', location.pathname); applyHash(); }
    }
    function applyHash() {
        const v = viewFromHash();
        closeSwipes();
        st.view = v.view;
        st.openId = v.id || null;
        if (v.view === 'detail' && st.data && !findMemo(v.id)) { st.view = 'list'; st.openId = null; }
        if (st.view === 'past' && !st.past) loadPast();
        render();
        window.scrollTo(0, 0);
    }
    window.addEventListener('popstate', () => { if (st.me) applyHash(); });
    $('mnav').addEventListener('click', e => {
        const b = e.target.closest('[data-mv]');
        if (!b) return;
        const to = { list: '', past: '#past', set: '#settings' }[b.dataset.mv];
        if (b.dataset.mv === 'list' && st.view === 'list') { window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
        if (b.dataset.mv === 'past') loadPast();
        if (to) { if (st.view === 'list') go(to); else { history.replaceState({ memo: 1 }, '', to); applyHash(); } }
        else back();
    });
    // ?open=아이디 (홈 카드에서): 그 메모를 열고 주소에서 뺌
    function handleOpenParam() {
        const p = new URLSearchParams(location.search), id = Number(p.get('open'));
        if (!id) { applyHashSilently(); return; }
        history.replaceState(null, '', location.pathname);
        if (findMemo(id)) { history.pushState({ memo: 1 }, '', `#m${id}`); }
        applyHashSilently();
    }
    function applyHashSilently() {
        const v = viewFromHash();
        st.view = v.view;
        st.openId = v.id || null;
        if (v.view === 'detail' && !findMemo(v.id)) { st.view = 'list'; st.openId = null; }
    }
    // 앱이 부름: 알림을 눌러 이 메모 열기
    window.appOpenMemo = async id => {
        id = Number(id);
        if (!st.data || !findMemo(id)) await load();
        if (!findMemo(id)) { await loadPast(); }
        if (!findMemo(id)) return;
        closeSheet(true);
        if (st.view === 'detail') history.replaceState({ memo: 1 }, '', `#m${id}`); else history.pushState({ memo: 1 }, '', `#m${id}`);
        applyHash();
    };

    function render() {
        if (!st.me || !st.data) return;
        const v = st.view;
        if (v !== 'list') stay.clear();
        $('list-view').hidden = v !== 'list';
        $('past-view').hidden = v !== 'past';
        $('set-view').hidden = v !== 'set';
        $('detail-view').hidden = v !== 'detail';
        const nv = v === 'detail' ? 'list' : v;
        document.querySelectorAll('#mnav [data-mv]').forEach(b => b.classList.toggle('on', b.dataset.mv === nv));
        if (v === 'list') renderList();
        else if (v === 'past') renderPast();
        else if (v === 'set') renderSettings();
        else if (v === 'detail') renderDetail();
    }

    // ==========================================
    // 목록
    // ==========================================
    const toMe = m => m.private && m.to.includes(st.me.id) && !m.mine;
    const FILTERS = [['all', '전체', () => true], ['me', '나에게', toMe], ['alarm', '예정', m => !!(m.remind_at || m.snooze)], ['mine', '내가 쓴', m => m.mine]];
    function matches(m, q) {
        if (!q) return true;
        const text = [m.title, m.body, ...m.items.map(i => i.text)].join('\n').toLowerCase().replace(/\s+/g, '');
        return text.includes(q.toLowerCase().replace(/\s+/g, ''));
    }
    // 목록에서 체크하면 읽은 메모가 되지만, 목록을 보고 있는 동안에는 새 메모 자리에 그대로 둠 (손가락 밑에 다른 메모가 오지 않게)
    const stay = new Set(), seen = m => m.read && !stay.has(m.id);
    function settle() {   // 다른 화면에 갔다 오면 제자리로
        if (!stay.size) return;
        stay.clear();
        if (st.view === 'list') render();
    }
    function renderList() {
        const all = st.data.memos;
        $('filters').innerHTML = FILTERS.map(([k, label, fn]) => {
            const n = all.filter(fn).length;
            return `<button type="button" class="f${st.filter === k ? ' on' : ''}" data-f="${k}">${label}${n ? `<span class="n">${n}</span>` : ''}</button>`;
        }).join('');
        const fn = FILTERS.find(f => f[0] === st.filter)[2];
        const list = all.filter(m => fn(m) && matches(m, st.q));
        if (!list.length) {
            $('memos').innerHTML = `<p class="none">${st.q ? '찾는 메모가 없어요' : all.length ? '여기에 맞는 메모가 없어요' : '아직 메모가 없어요 · 아래 ＋ 메모로 써 보세요'}</p>`;
            return;
        }
        const pinned = list.filter(m => m.pinned);
        const hot = list.filter(m => !m.pinned && (!seen(m) || m.remind_at || m.snooze))
            .sort((a, b) => (seen(a) - seen(b)) || String(a.snooze || a.remind_at || '9').localeCompare(String(b.snooze || b.remind_at || '9')) || b.id - a.id);
        const rest = list.filter(m => !pinned.includes(m) && !hot.includes(m));
        let html = pinned.map(cardHtml).join('');
        if (hot.length) html += `<div class="sect">새 메모 · 다가오는 일</div>` + hot.map(cardHtml).join('');
        if (rest.length) html += (pinned.length || hot.length ? '<div class="sect">그 밖</div>' : '') + rest.map(cardHtml).join('');
        $('memos').innerHTML = html;
    }
    function metaHtml(m, past) {
        const chips = [];
        // 한 줄 요약: 시간(노랑) | 반복·알림 수·알림바·다시 알림 | 체크·사진 | 받는 사람(고른 메모만). 읽음은 열었을 때
        const groups = [];
        if (past) groups.push(`<span class="mt done">${m.done_by ? `${m.done_by === st.me.id ? '내가' : esc(nameOf(m.done_by)) + '님이'} 끝냄` : '시간 지남'} ${shortTime(m.done_at)}</span>`);
        else if (m.remind_at) groups.push(`<span class="mt when${soon(m.remind_at) ? ' soon' : ''}">🕒 ${whenLabel(m.remind_at)}${untilLabel(m.remind_at) ? ` · ${untilLabel(m.remind_at)}` : ''}</span>`);
        const a = [];
        if (m.repeat) a.push(REPEAT[m.repeat]);
        if (!past && m.remind_at && m.alerts) a.push(!m.alerts.length ? '🔕' : m.alerts.length === 1 && !m.alerts[0] ? '' : `🔔${m.alerts.length}`);
        if (!past && m.bar) a.push('📌 알림바');
        if (!past && m.snooze) a.push(`⏰ 나에게 ${whenLabel(m.snooze)}`);
        const b = [];
        if (m.kind === 'check') b.push(`☑ ${m.items.filter(i => i.checked_by != null).length}/${m.items.length}`);
        if (m.photos.length && m.kind === 'check') b.push(`🖼${m.photos.length}`);
        for (const g of [a.filter(Boolean), b]) if (g.length) groups.push(`<span class="mt">${g.join(' · ')}</span>`);
        if (m.private) groups.push(toChip(m));
        return groups.join('<span class="mt-sp">|</span>') + (!m.mine && !m.read ? '<span class="read">누르면 읽음</span>' : '');
    }
    function toChip(m) {
        if (!m.private) return '<span class="chip all">모두</span>';
        if (m.to.length === 1 && m.to[0] === st.me.id) return `<span class="chip to me">🔒 ${m.mine ? '나만' : '나에게'}</span>`;
        if (!m.mine && m.to.includes(st.me.id)) return `<span class="chip to me">🔒 나에게${m.to.length > 1 ? ` 외 ${m.to.length - 1}` : ''}</span>`;
        return `<span class="chip to">🔒 ${m.to.filter(u => u !== st.me.id).map(u => esc(nameOf(u))).join('·')}${m.to.includes(st.me.id) ? '·나' : ''}에게</span>`;
    }
    // 받은 사람이 읽었는지 (내가 쓴 메모만): 받는 사람을 고른 메모는 그 사람들, 모두면 읽은 사람
    function readHtml(m) {
        if (!m.mine) return m.read ? '' : '<span class="read">누르면 읽음</span>';
        const others = (m.private ? m.to : st.data.members.map(x => x.id)).filter(u => u !== st.me.id);
        const done = others.filter(u => m.reads[String(u)]);
        if (!others.length) return '';
        if (done.length === others.length) return `<span class="read ok">${others.length === 1 ? esc(nameOf(others[0])) + ' ' : ''}읽음 ✓</span>`;
        return done.length ? `<span class="read">${done.map(u => esc(nameOf(u))).join('·')} 읽음</span>` : '<span class="read">안 읽음</span>';
    }
    const CL_SHOWN = 4;
    function checklistHtml(m, all) {
        const items = all ? m.items : m.items.slice(0, CL_SHOWN);
        return `<ul class="cl${all && !m.done_at ? ' tap' : ''}">${items.map(i => `<li class="${i.checked_by != null ? 'on' : ''}"><button type="button" class="cb${i.checked_by != null ? ' on' : ''}" data-check="${m.id}:${i.id}" aria-label="${esc(i.text)} ${i.checked_by != null ? '체크 풀기' : '체크'}">${i.checked_by != null ? '✓' : ''}</button><span class="it">${esc(i.text)}</span>${i.checked_by != null ? `<small>${i.checked_by === st.me.id ? '나' : esc(nameOf(i.checked_by))}${all ? ' ' + shortTime(i.checked_at).slice(-5) : ''}</small>` : ''}</li>`).join('')}`
            + (!all && m.items.length > CL_SHOWN ? `<li class="more">…${m.items.length - CL_SHOWN}개 더</li>` : '') + '</ul>';
    }
    function cardHtml(m, past) {
        const thumb = m.photos.length && m.kind === 'text' ? `<span class="thumb"><img src="${photoUrl(m.photos[0], true)}" alt="" loading="lazy">${m.photos.length > 1 ? `<span class="n">${m.photos.length}</span>` : ''}</span>` : '';
        const body = m.kind === 'check' ? `${m.title ? `<p class="t">${esc(m.title)}</p>` : ''}${checklistHtml(m, false)}` : `${m.title ? `<p class="t">${esc(m.title)}</p>` : ''}<p>${esc(m.body)}</p>`;
        const acts = past === true ? '' : `<div class="acts"><button type="button" class="a-pin" data-act="pin">📌<br>${m.pinned ? '고정 풀기' : '고정'}</button>`
            + `<button type="button" class="a-done" data-act="done">✓<br>끝냄</button>${m.can_edit ? '<button type="button" class="a-del" data-act="del">🗑<br>지우기</button>' : ''}</div>`;
        return `<div class="sw" data-id="${m.id}">${acts}
            <div class="memo${m.pinned && past !== true ? ' pin' : ''}${!m.read ? ' unread' : ''}" style="--u:${colorOf(m.user_id)}" role="button" tabindex="0">
            <div class="top">${whoHtml(m.user_id)}${m.pinned && past !== true ? '<span>📌</span>' : ''}<span class="tm">${agoLabel(m.created_at)}</span></div>
            <div class="row2"><div class="tx">${body}</div>${thumb}</div>
            <div class="meta">${metaHtml(m, past === true)}</div></div></div>`;
    }
    $('filters').addEventListener('click', e => { const b = e.target.closest('[data-f]'); if (b) { st.filter = b.dataset.f; renderList(); } });
    $('search-btn').addEventListener('click', () => { $('search-box').hidden = !$('search-box').hidden; if (!$('search-box').hidden) $('search').focus(); });
    $('search').addEventListener('input', () => { st.q = $('search').value.trim(); renderList(); });
    $('search-x').addEventListener('click', () => { $('search').value = ''; st.q = ''; $('search-box').hidden = true; renderList(); });

    // 목록·지난 메모에서: 체크 / 밀어서 나온 단추 / 칸을 누르면 열기
    async function onListClick(e) {
        const cb = e.target.closest('[data-check]');
        if (cb) { e.stopPropagation(); const [mid, iid] = cb.dataset.check.split(':').map(Number); toggleCheck(mid, iid); return; }
        const sw = e.target.closest('.sw');
        if (!sw) return;
        const id = Number(sw.dataset.id), a = e.target.closest('[data-act]');
        if (a) { closeSwipes(); swipeAction(id, a.dataset.act); return; }
        if (sw.classList.contains('open')) { closeSwipes(); return; }
        if (swipeMoved) return;
        go(`#m${id}`);
    }
    $('memos').addEventListener('click', onListClick);
    $('past').addEventListener('click', onListClick);

    async function swipeAction(id, kind) {
        const m = findMemo(id);
        if (!m) return;
        let r;
        if (kind === 'pin') r = await act('pin', id, { pinned: !m.pinned });
        else if (kind === 'done') r = await act('done', id);
        else if (kind === 'del') {
            if (!confirm(`이 메모를 지울까요?\n${m.title || m.body.slice(0, 40) || '체크리스트'}`)) return;
            r = await act('delete', id);
        }
        if (r && r.status !== 200) { $('list-msg').textContent = msgOf(r.data); return; }
        await load();
    }
    async function toggleCheck(mid, iid) {
        const m = findMemo(mid);
        const item = m && m.items.find(i => i.id === iid);
        if (!item) return;
        const checked = item.checked_by == null;
        // 바로 그림 (답을 기다리지 않음), 틀리면 다시 읽음
        item.checked_by = checked ? st.me.id : null;
        item.checked_at = checked ? whenStr(new Date()) + ':00' : null;
        if (!m.read) stay.add(mid);
        render();
        chk.n++;
        chk.wait++;
        const { status, data } = await act('check', mid, { item_id: iid, checked });
        chk.wait--;
        // 안내는 화면 아래에 띄움 (목록이 길면 목록 끝의 list-msg는 안 보이고, 다시 읽을 때 지워짐)
        if (status !== 200) window.siteNav.toast(msgOf(data), 2500);
        else if (data.done) chk.done = mid;
        if (chk.wait || !await load()) return;   // 이어서 누르는 중이면 마지막 답이 온 뒤에 한 번만 다시 읽음
        if (chk.done && !st.data.memos.some(x => x.id === chk.done)) {
            if (st.view === 'list' && location.hash) back();   // 연 화면에서 끝냄: 주소의 #m도 되돌림 ('끝냄' 단추처럼)
            window.siteNav.toast('다 끝냈어요 · 지난 메모로 옮겼어요', 2500);
        }
        chk.done = 0;
    }

    // ---------- 왼쪽으로 밀기 (휴대폰): 단추 셋(또는 둘)이 나옴, 다른 곳을 누르면 닫힘
    let swipe = null, swipeMoved = false;
    function closeSwipes(except) {
        document.querySelectorAll('.sw.open').forEach(s => { if (s !== except) { s.classList.remove('open'); s.querySelector('.memo').style.transform = ''; } });
    }
    const actsWidth = sw => (sw.querySelector('.acts') ? sw.querySelector('.acts').offsetWidth : 0);
    document.addEventListener('touchstart', e => {
        const sw = e.target.closest('.sw');
        if (!sw || !sw.querySelector('.acts') || e.target.closest('[data-check]')) { if (!e.target.closest('.sw.open')) closeSwipes(); return; }
        swipe = { sw, x: e.touches[0].clientX, y: e.touches[0].clientY, dx: 0, on: false, base: sw.classList.contains('open') ? -actsWidth(sw) : 0 };
        swipeMoved = false;
    }, { passive: true });
    document.addEventListener('touchmove', e => {
        if (!swipe) return;
        const dx = e.touches[0].clientX - swipe.x, dy = e.touches[0].clientY - swipe.y;
        if (!swipe.on) {
            if (Math.abs(dy) > 10 && Math.abs(dy) > Math.abs(dx)) { swipe = null; return; }
            if (Math.abs(dx) < 10) return;
            if (dx > 0 && !swipe.base) { swipe = null; return; }   // 닫힌 칸을 오른쪽으로: 아무것도 안 함
            swipe.on = true;
            closeSwipes(swipe.sw);
            swipe.sw.classList.add('moving');
        }
        swipeMoved = true;
        const w = actsWidth(swipe.sw);
        swipe.dx = Math.max(-w - 20, Math.min(0, swipe.base + dx));
        swipe.sw.querySelector('.memo').style.transform = `translateX(${swipe.dx}px)`;
    }, { passive: true });
    document.addEventListener('touchend', () => {
        if (!swipe) return;
        const s = swipe;
        swipe = null;
        if (!s.on) return;
        s.sw.classList.remove('moving');
        const w = actsWidth(s.sw), open = s.dx < -w / 2;
        s.sw.classList.toggle('open', open);
        s.sw.querySelector('.memo').style.transform = open ? `translateX(${-w}px)` : '';
        setTimeout(() => { swipeMoved = false; }, 50);
    });

    // ==========================================
    // 지난 메모
    // ==========================================
    function renderPast() {
        if (st.view !== 'past') return;
        const days = st.data.keep_days;
        $('past-hint').textContent = days ? `끝냈거나 울린 메모예요. ${days}일이 지나면 저절로 지워요 (고정한 건 빼고).` : '끝냈거나 울린 메모예요.';
        if (!st.past) { $('past').innerHTML = '<p class="none">불러오는 중…</p>'; return; }
        $('past').innerHTML = st.past.length ? st.past.map(m => cardHtml(m, true)).join('') : '<p class="none">지난 메모가 없어요</p>';
    }

    // ==========================================
    // 메모 열기
    // ==========================================
    const ICON = {
        pin: '<svg viewBox="0 0 24 24"><path d="M12 17v5M5 10l7-7 7 7-4 1-3 6-3-6z"/></svg>',
        bar: '<svg viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M4 9h16M8 6h4"/></svg>',
        bell: '<svg viewBox="0 0 24 24"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/></svg>',
        done: '<svg viewBox="0 0 24 24"><path d="M5 12l5 5L20 7"/></svg>',
        undo: '<svg viewBox="0 0 24 24"><path d="M9 14L4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/></svg>',
        edit: '<svg viewBox="0 0 24 24"><path d="M4 20l4-1 11-11-3-3L5 16z"/></svg>',
        del: '<svg viewBox="0 0 24 24"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg>',
    };
    let readSent = {};
    function renderDetail() {
        const m = findMemo(st.openId);
        if (!m) { st.view = 'list'; render(); return; }
        if (!m.read && !readSent[m.id]) {
            readSent[m.id] = true;
            m.read = true;
            act('read', m.id).then(() => { badge(); });
            badge();
        }
        const past = !!m.done_at;
        $('detail-to').innerHTML = toChip(m);
        const checked = m.items.filter(i => i.checked_by != null).length;
        let html = `${whoHtml(m.user_id, shortTime(m.created_at))}`;
        if (m.kind === 'check') {
            html += `${m.title ? `<h3>${esc(m.title)}</h3>` : ''}<div class="prog"><i style="width:${m.items.length ? Math.round(checked / m.items.length * 100) : 0}%"></i></div>${checklistHtml(m, true)}`;
        } else {
            html += `${m.title ? `<h3>${esc(m.title)}</h3>` : ''}<div class="body">${esc(m.body)}</div>`;
        }
        if (m.photos.length) html += `<div class="pics">${m.photos.map((p, i) => `<button type="button" class="thumb" data-pv="${i}"><img src="${photoUrl(p, true)}" alt="사진 ${i + 1}"></button>`).join('')}</div>`;
        const rows = [];
        if (past) rows.push(['', `<b>${m.done_by ? `${m.done_by === st.me.id ? '내가' : esc(nameOf(m.done_by)) + '님이'} 끝냄` : '시간 지남'} · ${shortTime(m.done_at)}</b>`, '지난 메모']);
        rows.push(['시간', m.remind_at ? `<b>🕒 ${whenLabel(m.remind_at)}${m.repeat ? ` · ${REPEAT[m.repeat]}` : ''}</b>` : '<b>없음</b>']);
        if (m.remind_at) rows.push(['알림', `<b>${alertsLabel(m) || '🔔 정시'}</b>`]);
        if (!past && m.bar_all) {
            const by = m.bar_by ? ` · ${m.bar_by === st.me.id ? '내가' : esc(nameOf(m.bar_by)) + '님이'} 고정` : '';
            rows.push(['알림바', `<b class="bar-on">모두의 알림바에 고정 중${by}</b>`]);
        } else if (!past && m.bar) rows.push(['알림바', '<b class="bar-on">내 알림바에만 고정 중</b>']);
        if (m.snooze) rows.push(['나에게 다시 알림', `<b>${whenLabel(m.snooze)}<button type="button" class="x" id="unsnooze">취소</button></b>`]);
        const others = (m.private ? m.to : st.data.members.map(x => x.id)).filter(u => u !== m.user_id);
        if (m.mine && others.length) {
            rows.push(['읽음', `<b>${others.map(u => m.reads[String(u)] ? `<span class="ok">${esc(nameOf(u))} ${shortTime(m.reads[String(u)])} ✓</span>` : `${esc(nameOf(u))} 안 읽음`).join('<br>')}</b>`]);
        }
        html += `<div class="info">${rows.map(r => `<div><span>${r[2] || r[0]}</span>${r[1]}</div>`).join('')}</div>`;
        $('detail').innerHTML = html;
        const btn = (k, label, icon, cls) => `<button type="button" data-d="${k}"${cls ? ` class="${cls}"` : ''}>${icon}${label}</button>`;
        $('detail-acts').innerHTML = [
            btn('pin', m.pinned ? '고정 풀기' : '고정', ICON.pin, m.pinned ? 'on' : ''),
            past ? '' : btn('bar', '알림바', ICON.bar, m.bar ? 'on' : ''),
            past ? '' : btn('snooze', '다시 알림', ICON.bell),
            past ? btn('undone', '다시 꺼내기', ICON.undo) : btn('done', '끝냄', ICON.done),
            m.can_edit ? btn('edit', '고치기', ICON.edit) : '',
            m.can_edit ? btn('del', '지우기', ICON.del, 'del') : '',
        ].join('');
        if (!$('snooze-row').dataset.for || Number($('snooze-row').dataset.for) !== m.id) $('snooze-row').hidden = true;
        $('snooze-row').dataset.for = m.id;
        if (m.bar || past || Number($('bar-row').dataset.for) !== m.id) $('bar-row').hidden = true;
        $('bar-row').dataset.for = m.id;
        $('detail-msg').textContent = '';
    }
    $('detail-back').addEventListener('click', back);
    $('detail').addEventListener('click', async e => {
        const cb = e.target.closest('[data-check]');
        // 글씨를 눌러도 체크. 지난 메모는 칸만 (잘못 눌러 도로 꺼내지지 않게)
        const li = e.target.closest('.cl.tap li'), box = cb || (li && li.querySelector('[data-check]'));
        if (box) { const [mid, iid] = box.dataset.check.split(':').map(Number); toggleCheck(mid, iid); return; }
        const pv = e.target.closest('[data-pv]');
        if (pv) { const m = findMemo(st.openId); openViewer(m.photos.map(p => photoUrl(p, false)), Number(pv.dataset.pv)); return; }
        if (e.target.closest('#unsnooze')) { await act('unsnooze', st.openId); await load(); }
    });
    $('detail-acts').addEventListener('click', async e => {
        const b = e.target.closest('[data-d]');
        if (!b) return;
        const m = findMemo(st.openId), k = b.dataset.d;
        if (!m) return;
        let r;
        if (k === 'pin') r = await act('pin', m.id, { pinned: !m.pinned });
        else if (k === 'snooze') { $('bar-row').hidden = true; $('snooze-row').hidden = !$('snooze-row').hidden; return; }
        else if (k === 'bar') {
            // 고정한 것은 바로 내림, 아니면 모두에게·나에게만 고르는 줄
            if (m.bar) { setBar(m, false, m.bar_all ? 'all' : 'me'); return; }
            $('snooze-row').hidden = true;
            $('bar-row').hidden = !$('bar-row').hidden;
            return;
        }
        else if (k === 'done') { r = await act('done', m.id); if (r.status === 200) { await load(); back(); return; } }
        else if (k === 'undone') r = await act('undone', m.id);
        else if (k === 'edit') { openSheet(m); return; }
        else if (k === 'del') {
            if (!confirm('이 메모를 지울까요? 되돌릴 수 없어요.')) return;
            r = await act('delete', m.id);
            if (r.status === 200) { await load(); if (st.past) loadPast(); back(); return; }
        }
        if (r && r.status !== 200) { $('detail-msg').textContent = msgOf(r.data); return; }
        await load();
        if (st.past) await loadPast();
        render();
    });
    async function setBar(m, on, scope) {
        const r = await act('bar', m.id, { on, scope });
        if (r.status !== 200) { $('detail-msg').textContent = msgOf(r.data); return; }
        // 앱: 바로 띄우거나 내림 (알림 권한도 물음). 예전 앱은 서버를 따르지 않아 누른 이 휴대폰에만
        if (canBar) { try { const [title, body] = barText(m); app.setBarPin(m.id, on, title, body); } catch (e) { /* 예전 앱 */ } }
        $('bar-row').hidden = true;
        await load();
        render();
        const where = scope === 'all' ? '모두의 알림바' : '내 알림바';
        $('detail-msg').classList.add('ok');
        $('detail-msg').textContent = on ? `${where}에 고정했어요` : `${where}에서 내렸어요`;
        clearTimeout(setBar.t);     // 바로 앞 안내의 지우기가 이 안내를 지우지 않게
        setBar.t = setTimeout(() => { $('detail-msg').textContent = ''; $('detail-msg').classList.remove('ok'); }, 2000);
    }
    $('bar-row').addEventListener('click', e => {
        const b = e.target.closest('[data-bar]'), m = findMemo(st.openId);
        if (b && m) setBar(m, true, b.dataset.bar);
    });
    $('snooze-row').addEventListener('click', async e => {
        const b = e.target.closest('[data-snooze]');
        if (!b) return;
        const v = b.dataset.snooze;
        const { status, data } = await act('snooze', st.openId, v === 'morning' ? { at: 'morning' } : { minutes: Number(v) });
        if (status !== 200) { $('detail-msg').textContent = msgOf(data); return; }
        $('snooze-row').hidden = true;
        await load();
    });

    // ---------- 사진 크게 보기: 확대(두 손가락·두 번 탭·휠, 확대하면 원본으로)·좌우로 넘기기·원본 받기 (photo-kit.js)
    let pv = { urls: [], i: 0 };
    const origOf = u => { const m = /^\/api\/ledger\/memo-photo\/(\d+)\.jpg/.exec(u); return m ? `/api/ledger/memo-photo/${m[1]}_o.jpg` : null; };
    const zoom = PhotoKit.zoomer($('pv'), $('pv-img'), {
        onSwipe: d => viewerGo(d), canSwipe: () => pv.urls.length > 1, onBackdrop: () => closeViewer(),
    });
    function openViewer(urls, i) {
        if (!urls.length) return;
        pv = { urls, i };
        showViewer();
        $('pv').hidden = false;
    }
    function showViewer() {
        const u = pv.urls[pv.i], o = origOf(u);
        $('pv-img').src = u;
        zoom.reset(o);
        $('pv-dl').hidden = !o;
        $('pv-n').textContent = pv.urls.length > 1 ? `${pv.i + 1} / ${pv.urls.length}` : '';
        $('pv-prev').hidden = $('pv-next').hidden = pv.urls.length < 2;
    }
    const viewerGo = d => { pv.i = (pv.i + d + pv.urls.length) % pv.urls.length; showViewer(); };
    const closeViewer = () => { $('pv').hidden = true; $('pv-img').removeAttribute('src'); };
    $('pv-close').addEventListener('click', closeViewer);
    $('pv-prev').addEventListener('click', () => viewerGo(-1));
    $('pv-next').addEventListener('click', () => viewerGo(1));
    $('pv-dl').addEventListener('click', () => {
        const o = origOf(pv.urls[pv.i]);
        const msg = o && PhotoKit.download(`${o}?dl=1`);
        if (msg) $('pv-n').textContent = msg;
    });
    document.addEventListener('keydown', e => {
        if ($('pv').hidden) return;
        if (e.key === 'Escape') closeViewer();
        else if (e.key === 'ArrowLeft') viewerGo(-1);
        else if (e.key === 'ArrowRight') viewerGo(1);
    });

    // ==========================================
    // 쓰기·고치기 창
    // ==========================================
    const PHOTO_MAX = 4;
    function openSheet(m) {
        st.edit = {
            id: m ? m.id : null, kind: m ? m.kind : 'text', to: m ? [...m.to] : [], remind: m ? m.remind_at : null, repeat: m ? m.repeat : '',
            photos: m ? m.photos.map(id => ({ id })) : [], removed: [], custom: !!(m && m.remind_at),
            alerts: m && m.alerts ? [...m.alerts] : [0],
        };
        $('sh-alert-cust').hidden = true;
        $('sh-title').textContent = m ? '메모 고치기' : '새 메모';
        $('sh-body').value = m && m.kind === 'text' ? m.body : '';
        $('sh-title-in').value = m ? m.title : '';
        st.edit.items = m && m.kind === 'check' ? m.items.map(i => ({ id: i.id, text: i.text, checked: i.checked_by != null })) : [{ text: '' }];
        if (m && m.kind === 'text' && m.title) $('sh-body').value = `${m.title}\n${m.body}`.trim();
        $('sh-pin').checked = !!(m && m.pinned);
        st.edit.open = null;
        $('sh-msg').textContent = '';
        $('photo-msg').textContent = '';
        $('sh-save').disabled = false;
        $('sh-save').textContent = '저장';
        renderSheet();
        $('sheet-wrap').hidden = false;
        if (!m) setTimeout(() => $('sh-body').focus(), 50);
    }
    function closeSheet(force) {
        if ($('sheet-wrap').hidden) return;
        if (!force && st.edit && st.edit.busy) return;
        $('sheet-wrap').hidden = true;
        if (st.edit) st.edit.photos.forEach(p => { if (p.url) URL.revokeObjectURL(p.url); });
        st.edit = null;
    }
    $('add-btn').addEventListener('click', () => openSheet(null));
    $('sh-cancel').addEventListener('click', () => closeSheet());
    $('sheet-wrap').addEventListener('click', e => { if (e.target === $('sheet-wrap')) closeSheet(); });
    function renderSheet() {
        const ed = st.edit;
        document.querySelectorAll('#sh-kind [data-kind]').forEach(b => b.classList.toggle('on', b.dataset.kind === ed.kind));
        $('sh-text-box').hidden = ed.kind !== 'text';
        $('sh-check-box').hidden = ed.kind !== 'check';
        renderItems();
        renderSheetPhotos();
        // 받는 사람: 모두 + 사람마다 (나는 '나')
        const members = st.data.members;
        $('sh-to').innerHTML = `<button type="button" class="sg${ed.to.length ? '' : ' on'}" data-to="all">모두</button>`
            + members.map(u => `<button type="button" class="sg${ed.to.includes(u.id) ? ' on' : ''}" data-to="${u.id}"><i style="background:${colorOf(u.id)}"></i>${u.id === st.me.id ? '나' : esc(u.name)}</button>`).join('');
        const others = ed.to.filter(u => u !== st.me.id);
        $('sh-to-note').textContent = !ed.to.length ? '' : !others.length ? '🔒 나만 볼 수 있어요.'
            : `🔒 ${others.map(nameOf).join('·')}${others.length === ed.to.length ? '와 나' : ', 나'}만 볼 수 있어요.${ed.id ? '' : ` 저장하면 ${others.map(nameOf).join('·')}에게 바로 '새 메모' 알림이 가요.`}`;
        renderQuick();
    }
    // 받는 사람·시간·고정 칩: 정한 내용을 칩에, 누르면 그 아래 펼침 (하나만)
    function renderOpts() {
        const ed = st.edit;
        if (!ed) return;
        const toLabel = !ed.to.length ? '👥 모두' : '🔒 ' + ed.to.map(u => u === st.me.id ? '나' : esc(nameOf(u))).join('·');
        let when = '🕒 시간';
        if (ed.remind) {
            when = `🕒 ${whenLabel(ed.remind)}${ed.repeat ? ` · ${REPEAT[ed.repeat]}` : ''}`;
            if (!ed.alerts.length) when += ' · 🔕';
            else if (!(ed.alerts.length === 1 && !ed.alerts[0])) when += ` · 🔔 ${[...ed.alerts].sort((x, y) => y - x).map(beforeLabel).join(', ')}`;
        }
        const set = (id, html, on, open) => {
            const b = $(id);
            b.innerHTML = html + (open ? ' ▴' : '');
            b.classList.toggle('set', on && !open);
            b.classList.toggle('open', !!open);
            b.setAttribute('aria-expanded', open ? 'true' : 'false');
        };
        set('opt-to', toLabel, ed.to.length > 0, ed.open === 'to');
        set('opt-when', when, !!ed.remind, ed.open === 'when');
        set('opt-pin', $('sh-pin').checked ? '📌 고정' : '📌', $('sh-pin').checked, false);
        $('pn-to').hidden = ed.open !== 'to';
        $('pn-when').hidden = ed.open !== 'when';
    }
    $('sh-opts').addEventListener('click', e => {
        const b = e.target.closest('.oc');
        if (!b || !st.edit) return;
        if (b.id === 'opt-pin') $('sh-pin').checked = !$('sh-pin').checked;
        else st.edit.open = st.edit.open === b.dataset.opt ? null : b.dataset.opt;
        renderOpts();
    });
    $('sh-kind').addEventListener('click', e => {
        const b = e.target.closest('[data-kind]');
        if (!b || !st.edit) return;
        const ed = st.edit;
        if (b.dataset.kind === ed.kind) return;
        // 글 ↔ 체크리스트: 쓴 것을 옮겨 줌 (글의 줄 → 항목, 항목 → 줄)
        if (b.dataset.kind === 'check') {
            const lines = $('sh-body').value.split('\n').map(s => s.replace(/^[-•☐☑\s]+/, '').trim()).filter(Boolean);
            if (lines.length > 1 && !$('sh-title-in').value) $('sh-title-in').value = '';
            if (lines.length) ed.items = lines.map(text => ({ text }));
        } else {
            const lines = ed.items.map(i => i.text.trim()).filter(Boolean);
            if (lines.length && !$('sh-body').value.trim()) $('sh-body').value = [$('sh-title-in').value.trim(), ...lines].filter(Boolean).join('\n');
        }
        ed.kind = b.dataset.kind;
        renderSheet();
    });
    function renderItems() {
        const ed = st.edit;
        if (!ed.items.length || ed.items[ed.items.length - 1].text.trim()) ed.items.push({ text: '' });
        $('sh-items').innerHTML = ed.items.map((it, i) => `<div class="row"><span class="cb${it.checked ? ' on' : ''}">${it.checked ? '✓' : ''}</span>`
            + `<input data-item="${i}" value="${esc(it.text)}" maxlength="80" placeholder="${i === ed.items.length - 1 ? '＋ 항목 (엔터로 다음 줄)' : ''}" enterkeyhint="next">`
            + (i < ed.items.length - 1 ? `<button type="button" class="x" data-item-x="${i}" aria-label="항목 빼기">✕</button>` : '') + '</div>').join('');
    }
    $('sh-items').addEventListener('input', e => {
        const inp = e.target.closest('[data-item]');
        if (!inp) return;
        const i = Number(inp.dataset.item), ed = st.edit;
        ed.items[i].text = inp.value;
        if (i === ed.items.length - 1 && inp.value.trim()) {
            // 마지막 칸에 쓰기 시작하면 아래에 빈 칸 하나 더 (지금 칸은 그대로 두고 덧붙임)
            ed.items.push({ text: '' });
            const row = document.createElement('div');
            row.className = 'row';
            row.innerHTML = `<span class="cb"></span><input data-item="${i + 1}" maxlength="80" placeholder="＋ 항목 (엔터로 다음 줄)" enterkeyhint="next">`;
            inp.placeholder = '';
            inp.insertAdjacentHTML('afterend', `<button type="button" class="x" data-item-x="${i}" aria-label="항목 빼기">✕</button>`);
            $('sh-items').appendChild(row);
        }
    });
    $('sh-items').addEventListener('keydown', e => {
        const inp = e.target.closest('[data-item]');
        if (!inp || e.key !== 'Enter' || e.isComposing) return;
        e.preventDefault();
        const next = $('sh-items').querySelector(`[data-item="${Number(inp.dataset.item) + 1}"]`);
        if (next) next.focus();
    });
    $('sh-items').addEventListener('click', e => {
        const x = e.target.closest('[data-item-x]');
        if (!x) return;
        st.edit.items.splice(Number(x.dataset.itemX), 1);
        renderItems();
    });
    $('sh-to').addEventListener('click', e => {
        const b = e.target.closest('[data-to]');
        if (!b) return;
        const ed = st.edit;
        if (b.dataset.to === 'all') ed.to = [];
        else {
            const id = Number(b.dataset.to);
            ed.to = ed.to.includes(id) ? ed.to.filter(u => u !== id) : [...ed.to, id];
        }
        renderSheet();
    });

    // ---------- 알림: 빠른 칩(없음·1시간 뒤·오늘 18시·내일 8시) 또는 날짜·시각 직접, 반복
    function quickChoices() {
        const now = new Date(), out = [['none', '없음', null]];
        const h1 = new Date(now.getTime() + 3600 * 1000);
        h1.setSeconds(0, 0);
        out.push(['h1', '1시간 뒤', whenStr(h1)]);
        const t18 = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 18, 0);
        if (t18 - now > 10 * 60 * 1000) out.push(['t18', '오늘 18시', whenStr(t18)]);
        out.push(['m8', '내일 8시', whenStr(new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 8, 0))]);
        out.push(['custom', '직접', null]);
        return out;
    }
    function renderQuick() {
        const ed = st.edit, chs = quickChoices();
        const pick = !ed.remind ? 'none' : ed.custom ? 'custom' : (chs.find(c => c[2] === ed.remind) || ['custom'])[0];
        $('sh-quick').innerHTML = chs.map(([k, label]) => `<button type="button" class="sg${k === pick ? ' on' : ''}" data-q="${k}">${label}</button>`).join('');
        $('sh-when').hidden = !ed.remind;
        if (ed.remind) {
            $('sh-date').value = ed.remind.slice(0, 10);
            $('sh-time').value = ed.remind.slice(11, 16);
            const d = parseWhen(ed.remind);
            $('sh-date-label').textContent = `${d.getFullYear()}. ${d.getMonth() + 1}. ${d.getDate()}. (${WD[d.getDay()]})`;
        }
        $('sh-repeat').value = ed.repeat || '';
        renderAlerts();
    }
    // ---------- 알림: 알림 없음·정시·10분 전…·직접 (여럿), 실제로 알릴 때를 아래에
    function renderAlerts() {
        const ed = st.edit;
        $('sh-alert-box').hidden = !ed.remind;
        renderOpts();
        if (!ed.remind) return;
        const own = ed.alerts.filter(a => !ALERT_PRESETS.includes(a));
        $('sh-alerts').innerHTML = `<button type="button" class="sg${ed.alerts.length ? '' : ' on'}" data-al="none">알림 없음</button>`
            + ALERT_PRESETS.map(a => `<button type="button" class="sg${ed.alerts.includes(a) ? ' on' : ''}" data-al="${a}">${beforeLabel(a)}</button>`).join('')
            + own.map(a => `<button type="button" class="sg on" data-al="${a}" aria-label="${beforeLabel(a)} 빼기">${beforeLabel(a)} ✕</button>`).join('')
            + `<button type="button" class="sg${$('sh-alert-cust').hidden ? '' : ' on'}" data-al="custom">직접…</button>`;
        const t = parseWhen(ed.remind).getTime(), now = Date.now();
        const times = [...ed.alerts].sort((a, b) => b - a).map(a => t - a * 60000).filter(x => x >= now - 60000);
        $('sh-alert-hint').textContent = !ed.alerts.length ? '' : times.length
            ? `🔔 ${times.map(x => whenLabel(whenStr(new Date(x)))).join(', ')}에 알림` + (times.length < ed.alerts.length ? ' (이미 지난 때는 건너뜀)' : '')
            : '고른 알림은 모두 이미 지났어요';
    }
    $('sh-alerts').addEventListener('click', e => {
        const b = e.target.closest('[data-al]');
        if (!b) return;
        const ed = st.edit, k = b.dataset.al;
        if (k === 'none') ed.alerts = [];
        else if (k === 'custom') $('sh-alert-cust').hidden = !$('sh-alert-cust').hidden;
        else {
            const a = Number(k);
            if (ed.alerts.includes(a)) ed.alerts = ed.alerts.filter(x => x !== a);
            else if (ed.alerts.length < ALERTS_MAX) ed.alerts = [...ed.alerts, a];
            else { $('sh-msg').textContent = `알림은 ${ALERTS_MAX}개까지 정할 수 있어요.`; return; }
        }
        $('sh-msg').textContent = '';
        renderAlerts();
    });
    $('sh-alert-add').addEventListener('click', () => {
        const ed = st.edit, n = Math.round(Number($('sh-alert-n').value)), a = n * Number($('sh-alert-u').value);
        if (!(n >= 1) || a > 30 * 1440) { $('sh-msg').textContent = '알림은 1분 전부터 30일 전까지 정할 수 있어요.'; return; }
        if (!ed.alerts.includes(a)) {
            if (ed.alerts.length >= ALERTS_MAX) { $('sh-msg').textContent = `알림은 ${ALERTS_MAX}개까지 정할 수 있어요.`; return; }
            ed.alerts = [...ed.alerts, a];
        }
        $('sh-msg').textContent = '';
        $('sh-alert-cust').hidden = true;
        renderAlerts();
    });
    $('sh-quick').addEventListener('click', e => {
        const b = e.target.closest('[data-q]');
        if (!b) return;
        const ed = st.edit, c = quickChoices().find(x => x[0] === b.dataset.q);
        if (c[0] === 'none') { ed.remind = null; ed.repeat = ''; ed.custom = false; }
        else if (c[0] === 'custom') {
            ed.custom = true;
            if (!ed.remind) { const t = new Date(Date.now() + 3600 * 1000); t.setMinutes(0, 0, 0); ed.remind = whenStr(t); }
        } else { ed.remind = c[2]; ed.custom = false; }
        renderQuick();
    });
    const whenChanged = () => {
        const ed = st.edit;
        if (!$('sh-date').value || !$('sh-time').value) return;
        ed.remind = `${$('sh-date').value} ${$('sh-time').value.slice(0, 5)}`;
        ed.custom = true;
        renderQuick();
    };
    $('sh-date').addEventListener('change', whenChanged);
    // 날짜 칸 어디를 눌러도 날짜 고르기 창 — 투명한 칸이 상자를 덮고 있어 클릭은 늘 그 칸으로 오는데,
    // PC 크롬은 칸 안 달력 아이콘을 눌러야만 열리므로 직접 엶 (휴대폰도 같은 창이 한 번만 열림)
    document.querySelector('.date-box').addEventListener('click', e => {
        e.preventDefault();
        try { $('sh-date').showPicker(); } catch (err) { $('sh-date').focus(); }
    });
    $('sh-time').addEventListener('change', whenChanged);
    $('sh-repeat').addEventListener('change', () => { st.edit.repeat = $('sh-repeat').value; });

    // ---------- 사진 (가계부와 같이: 원본 그대로에 휴대폰에서 만든 보기용 1600px·썸네일 240px JPEG를 더해, 저장한 뒤 올림. photo-kit.js)
    function renderSheetPhotos() {
        const ed = st.edit;
        $('sh-photos').innerHTML = ed.photos.map((p, i) => p.pending ? '<span class="ph-wait" role="img" aria-label="사진 준비 중">⏳</span>'
            : `<span class="ph-wrap"><span class="thumb"><img src="${p.url || photoUrl(p.id, true)}" alt=""></span><button type="button" class="ph-x" data-ph-del="${i}" aria-label="사진 ${i + 1} 빼기">✕</button></span>`).join('')
            + (ed.photos.length < PHOTO_MAX ? `<button type="button" class="addpic" id="ph-add" aria-label="사진 붙이기"><svg viewBox="0 0 24 24"><rect x="3" y="6" width="18" height="14" rx="2"/><circle cx="12" cy="13" r="3.5"/><path d="M9 6l1.5-2h3L15 6"/></svg>사진</button>` : '');
    }
    $('sh-photos').addEventListener('click', e => {
        if (e.target.closest('#ph-add')) { $('photo-file').click(); return; }
        const del = e.target.closest('[data-ph-del]');
        if (!del) return;
        const [p] = st.edit.photos.splice(Number(del.dataset.phDel), 1);
        if (p.id) st.edit.removed.push(p.id); else if (p.url) URL.revokeObjectURL(p.url);
        renderSheetPhotos();
    });
    const sizeOf = n => n >= 1048576 ? `${(n / 1048576).toFixed(1)}MB` : `${Math.max(1, Math.round(n / 1024))}KB`;
    $('photo-file').addEventListener('change', () => {
        const files = [...$('photo-file').files];
        $('photo-file').value = '';
        addPhotos(files);
    });
    // 고른 사진(앱이 붙인 미리보기 포함)을 작성 창에. more: 앱이 공유로 받았지만 넘기지 않은 사진 수
    function addPhotos(files, more = 0) {
        const picked = PhotoKit.group(files);
        const ed = st.edit;
        if (!picked.length || !ed) return;
        const room = PHOTO_MAX - ed.photos.length;
        const slots = picked.slice(0, Math.max(0, room)).map(g => ({ pending: true, src: g }));
        ed.photos.push(...slots);
        renderSheetPhotos();
        $('photo-msg').textContent = slots.length ? '사진 준비 중…' : '';
        let note = picked.length > room || more > 0 ? `사진은 ${PHOTO_MAX}장까지 붙일 수 있어요.` : '';
        ed.busyPhotos = (async () => {
            for (const slot of slots) {
                const f = slot.src.file;
                try {
                    const made = await PhotoKit.make(slot.src);
                    if (made.big) note = `원본이 ${sizeOf(f.size)}라 너무 커서(${sizeOf(PhotoKit.ORIG_MAX)}까지) 줄인 사진만 올려요.`;
                    Object.assign(slot, made, { pending: false, src: null, url: URL.createObjectURL(made.full) });
                } catch (err) {
                    ed.photos.splice(ed.photos.indexOf(slot), 1);
                    note = `이 사진은 열 수 없어요 (${f.type || '형식 모름'} · ${sizeOf(f.size || 0)}). 다른 사진을 골라 주세요.`;
                }
                if (st.edit === ed) renderSheetPhotos();
            }
            if (st.edit === ed) $('photo-msg').textContent = note;
        })();
    }

    // ---------- 다른 앱의 '공유하기' → 메모 (YeYe홈 1.57부터): 받은 글·사진으로 새 메모 작성 창을 채워 엶. 저장은 사람이
    //   info = {text, photos: [{url, name, type}], more}. 사진 url은 앱이 내주는 같은 사이트 주소(/__yeye_share/…)
    //   로그인 전이면 들고 있다가 로그인 뒤(load)에
    let sharedIn = null;
    window.appShareMemo = info => {
        sharedIn = info || null;
        if (st.me && st.data) takeShared();
        return true;
    };
    async function takeShared() {
        const info = sharedIn;
        sharedIn = null;
        if (!info) return;
        if (!(st.edit && !st.edit.id && st.edit.kind === 'text')) { closeSheet(true); openSheet(null); }   // 쓰던 새 글 메모가 있으면 거기에 덧붙임
        const ed = st.edit;
        const box = $('sh-body'), text = String(info.text || '').trim();
        if (text) box.value = ((box.value.trim() ? box.value.trimEnd() + '\n' : '') + text).slice(0, box.maxLength > 0 ? box.maxLength : 2000);
        const list = Array.isArray(info.photos) ? info.photos : [];
        if (!list.length) return;
        $('photo-msg').textContent = '사진 준비 중…';
        const files = [];
        for (const p of list) {
            try {
                const r = await fetch(p.url, { credentials: 'same-origin' });
                if (!r.ok) continue;
                const blob = await r.blob();
                files.push(new File([blob], p.name || 'photo.jpg', { type: p.type || blob.type || 'image/jpeg' }));
            } catch (err) { /* 못 받은 사진은 뺌 */ }
        }
        if (st.edit !== ed) return;
        if (!files.length) { $('photo-msg').textContent = '공유한 사진을 열 수 없어요. 사진 단추로 다시 골라 주세요.'; return; }
        addPhotos(files, Number(info.more) || 0);
    }
    // 앱(YeYe홈)이 사진을 넘긴 뒤 다시 그림
    window.appPhotosArrived = () => { if (st.edit) renderSheetPhotos(); };

    // ---------- 저장
    $('sh-save').addEventListener('click', async () => {
        const ed = st.edit;
        if (!ed || ed.busy) return;
        const body = { kind: ed.kind, to: ed.to, remind_at: ed.remind, repeat: ed.remind ? ed.repeat : '', alerts: ed.alerts, pinned: $('sh-pin').checked };
        if (ed.kind === 'text') { body.body = $('sh-body').value; body.title = ''; }
        else {
            body.title = $('sh-title-in').value;
            body.items = ed.items.filter(i => i.text.trim()).map(i => (i.id ? { id: i.id, text: i.text } : { text: i.text }));
        }
        ed.busy = true;
        $('sh-save').disabled = true;
        $('sh-msg').textContent = '';
        if (ed.busyPhotos) { $('sh-save').textContent = '사진 준비 중…'; await ed.busyPhotos; }
        $('sh-save').textContent = '저장 중…';
        const { status, data } = await act(ed.id ? 'edit' : 'add', ed.id, body);
        if (status !== 200) {
            ed.busy = false;
            $('sh-save').disabled = false;
            $('sh-save').textContent = '저장';
            $('sh-msg').textContent = msgOf(data);
            $('sh-msg').scrollIntoView({ block: 'nearest' });
            return;
        }
        const id = ed.id || data.id;
        const failed = await savePhotos(id, ed);
        ed.busy = false;
        closeSheet(true);
        await load();
        if (failed) { $(st.view === 'detail' ? 'detail-msg' : 'list-msg').textContent = failed; }
    });
    async function savePhotos(id, ed) {
        let failed = '';
        for (const pid of ed.removed) {
            const { status, data } = await act('photo-delete', pid);
            if (status !== 200) failed = `사진을 빼지 못했어요: ${msgOf(data)}`;
        }
        const adds = ed.photos.filter(p => !p.id && !p.pending);
        for (let i = 0; i < adds.length; i++) {
            $('sh-save').textContent = `사진 올리는 중… ${i + 1}/${adds.length}`;
            try {
                const res = await PhotoKit.upload(`/api/ledger/memo-photo-upload?memo=${id}`, adds[i]);
                if (res.status !== 200) { let d = {}; try { d = await res.json(); } catch (e) { /* 본문 없음 */ } failed = `사진을 올리지 못했어요: ${msgOf(d)}`; }
            } catch (err) { failed = '사진을 올리지 못했어요 (연결이 끊겼어요).'; }
        }
        return failed;
    }

    // ==========================================
    // 설정
    // ==========================================
    function phoneState() {
        try { return app && app.phoneState ? JSON.parse(app.phoneState()) : null; } catch (e) { return null; }
    }
    function renderSettings() {
        const s = phoneState();
        const has = !!(s && s.memoPush != null);
        $('push-card').hidden = !has;
        $('push-web').hidden = !!app;
        if (has) {
            $('ps-alarm').checked = !!s.memoAlarm;
            $('ps-new').checked = !!s.memoNew;
            $('ps-done').checked = !!s.memoDone;
            const off = s.memoPush && !s.notifyAllowed;
            $('ps-alarm-s').textContent = off ? '휴대폰 알림 권한이 꺼져 있어요 · 껐다 켜면 물어봐요' : '정한 시각이 되면 알려 줘요';
            $('ps-alarm-s').className = off ? 'bad' : '';
        } else if (app) {
            // 예전 앱: 알림 칸 대신 안내
            $('push-web').hidden = false;
            $('push-web').querySelector('.hint').textContent = '앱을 새 버전으로 바꾸면 여기서 메모 알림을 켜고 끌 수 있어요. (지금은 근무표 변경 알림과 함께 와요)';
        }
        $('keep-days').value = String(st.data.keep_days);
        $('past-n').textContent = st.data.past_count ? `${st.data.past_count}개` : '';
        $('home-card').checked = storageGet('home_memo_hidden', '') !== '1';
    }
    [['ps-alarm', 'alarm'], ['ps-new', 'new'], ['ps-done', 'done']].forEach(([id, kind]) => $(id).addEventListener('change', e => {
        try { app.setMemoPushOn(kind, e.target.checked); } catch (err) { /* 예전 앱 */ }
        setTimeout(renderSettings, 300);
    }));
    $('keep-days').addEventListener('change', async () => {
        const { status, data } = await act('keep', null, { days: Number($('keep-days').value) });
        $('set-msg').classList.toggle('ok', status === 200);
        $('set-msg').textContent = status === 200 ? '저장했어요' : msgOf(data);
        setTimeout(() => { $('set-msg').textContent = ''; }, 2000);
        if (status === 200) st.data.keep_days = Number($('keep-days').value);
    });
    $('go-past').addEventListener('click', () => { history.replaceState({ memo: 1 }, '', '#past'); applyHash(); });
    $('home-card').addEventListener('change', e => storageSet('home_memo_hidden', e.target.checked ? null : '1'));

    // ==========================================
    // 앱(YeYe홈)과
    // ==========================================
    window.appBusy = () => !$('sheet-wrap').hidden || !$('pv').hidden || !!document.querySelector('.sw.open');
    window.ledgerBack = () => {
        if (!$('pv').hidden) { closeViewer(); return true; }
        if (!$('sheet-wrap').hidden) { closeSheet(); return true; }
        if (document.querySelector('.sw.open')) { closeSwipes(); return true; }
        if (!$('search-box').hidden) { $('search-x').click(); return true; }
        if (st.view !== 'list') { back(); return true; }
        return false;
    };
    window.appTabHidden = () => { closeSwipes(); settle(); };
    document.addEventListener('visibilitychange', () => { settle(); if (document.visibilityState === 'visible' && !st.edit) load(); });
    // 시각 표시(몇 분 뒤)가 맞게 1분마다 다시 그림
    setInterval(() => { if (st.me && !st.edit && st.view === 'list') renderList(); }, 60000);
    load();
})();
