// 관리자 페이지 (/admin/): 가입 요청 허락·거절, 회원마다 쓸 기능 켜고 끄기, 게시판을 켜면 볼 게시판, 게임을 켜면 할 게임 고르기,
// '같은 사람?' 합치기·따로 두기, 비밀번호 초기화·허락 취소·지우기, 관리자 권한 주기·빼기 (서버 /api/admin/users, accounts.py),
// 게임을 외부인에게 공유하는 손님 주소 끄기·켜기·바꾸기 (서버 /api/admin/games, guests.py).
// 관리자 인증은 관리자 아이디로 로그인한 쿠키, 또는 다른 화면과 같은 로그인 키(localStorage admin_token). 관리자 암호는 없어요.
// 관리자 권한을 주고 빼는 일과 그 사람을 바꾸는 일, FM키워드 줄 스크립트 키 만들기는 원래 관리자만 (서버가 막음)
'use strict';

(function () {
    const TOKEN_KEY = 'admin_token';
    const $ = id => document.getElementById(id);
    const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const day = text => text ? esc(String(text).slice(0, 10)) : '';
    const token = () => { try { return localStorage.getItem(TOKEN_KEY) || ''; } catch (e) { return ''; } };
    const setToken = value => { try { if (value) localStorage.setItem(TOKEN_KEY, value); else localStorage.removeItem(TOKEN_KEY); } catch (e) { /* 저장 불가 */ } };

    const st = { data: null, temp: null, busy: false, links: null, picks: {} };      // picks: {회원: 방금 고른 게임들} (서버에 닿을 때까지)

    async function postJson(url, body) {
        const res = await fetch(url, { method: 'POST', credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify(body) });
        let data = {};
        try { data = await res.json(); } catch (e) { /* 본문 없음 */ }
        return { status: res.status, data };
    }
    const msgOf = data => String((data && data.message) || '처리하지 못했어요.').replace(/^❌\s*/, '');
    function say(text, error) {
        $('app-msg').textContent = text || '';
        $('app-msg').classList.toggle('is-error', !!error);
    }

    // ==========================================
    // 로그인
    // ==========================================
    function showLogin(message) {
        $('app').hidden = true;
        $('need-login').hidden = false;
        $('login-error').textContent = message || '';
    }

    // ==========================================
    // 서버 요청: 답은 늘 바뀐 뒤의 사람 목록
    // ==========================================
    async function request(body, button) {
        if (button) button.disabled = true;
        try {
            const { status, data } = await postJson('/api/admin/users', { ...body, password: token() });
            if (status === 401) { const had = !!token(); setToken(''); showLogin(had ? '로그인이 풀렸어요. 다시 로그인해 주세요.' : ''); return null; }
            if (!data.success) { say(msgOf(data), true); render(); return null; }
            st.data = data;
            render();
            return data;
        } catch (e) {
            say('서버에 연결하지 못했어요.', true);
            return null;
        } finally {
            if (button) button.disabled = false;
        }
    }

    async function start() {
        $('need-login').hidden = true;
        if (!await request({ action: 'list' })) return;
        $('app').hidden = false;
        links({ action: 'list' });
    }

    /* 게임 손님 주소: 답은 늘 바뀐 뒤의 목록. 되었으면 true */
    async function links(body, button) {
        if (button) button.disabled = true;
        let data = {};
        try { ({ data } = await postJson('/api/admin/games', { ...body, password: token() })); } catch (e) { /* 아래에서 알림 */ }
        if (data.success) st.links = data.games; else if (body.action !== 'list') say(msgOf(data), true);
        renderLinks();
        return !!data.success;
    }

    // ==========================================
    // 그리기
    // ==========================================
    const findUser = id => [...st.data.pending, ...st.data.members].find(u => u.id === id);

    function featureChips(user) {
        const groups = [['site', '사이트', ''], ['yeye', 'YeYe홈', ' is-yeye']];
        return `<div class="features">${groups.map(([key, label, cls]) => `
            <div class="feature-group${cls}"><span class="feature-label">${label}</span><div class="chips">
                ${st.data.features.filter(f => f.group === key).map(f => `
                <label class="chip"><input type="checkbox" data-feature="${esc(f.key)}" data-user="${user.id}"${user.features.includes(f.key) ? ' checked' : ''}>${esc(f.label)}</label>`).join('')}
            </div></div>`).join('')}
            ${user.features.includes('board') ? boardChips(user) : ''}
            ${user.features.includes('games') ? gameTiles(user) : ''}
        </div>`;
    }

    function boardChips(user) {
        const groups = st.data.groups;
        return `<div class="groups${user.groups.length ? '' : ' is-empty-pick'}"><span class="groups-title">볼 게시판${user.groups.length ? '' : ' · 아직 고르지 않아 아무 게시판도 안 보여요'}</span>
            ${groups.length ? `<div class="chips">${groups.map(g => `
                <label class="chip"><input type="checkbox" data-group="${g.id}" data-user="${user.id}"${user.groups.includes(g.id) ? ' checked' : ''}>${esc(g.name)}</label>`).join('')}</div>`
                : '<span class="empty">만든 게시판이 없어요.</span>'}
        </div>`;
    }

    // 할 게임: 그림을 눌러 켜고 끔. '모든 게임'이면(null) 새로 생길 게임도 저절로 켜지고, 하나라도 끄면 고른 게임만
    const pickedGames = user => user.id in st.picks ? st.picks[user.id] : user.games;
    function gameTiles(user) {
        const games = st.data.games, picked = pickedGames(user), on = key => !picked || picked.includes(key), none = picked && !picked.length;
        return `<div class="groups user-games${none ? ' is-empty-pick' : ''}"><div class="games-head">
                <span class="groups-title">할 게임 · ${none ? '아직 고르지 않아 아무 게임도 안 보여요' : picked ? `${games.length}개 중 ${picked.length}개` : '모두'}</span>
                <label class="chip"><input type="checkbox" data-games-all data-user="${user.id}"${picked ? '' : ' checked'}>모든 게임 (새 게임도)</label></div>
            <div class="tiles">${games.map(g => `
                <label class="tile"><input type="checkbox" data-game="${esc(g.key)}" data-user="${user.id}"${on(g.key) ? ' checked' : ''}><img src="/${esc(g.key)}/${g.key === 'sudoku' ? 'card' : 'icon'}.webp" alt="" decoding="sync"><span>${esc(g.label)}</span></label>`).join('')}
            </div></div>`;
    }
    // 빨리 여러 개를 눌러도 빠지지 않게: 화면은 바로 바꾸고, 보내는 중이면 끝난 뒤에 마지막에 고른 것을 보냄
    async function saveGames(id, games) {
        const sending = id in st.picks;
        st.picks[id] = games;
        render();
        if (sending) return;
        let sent, ok;
        do {
            sent = st.picks[id];
            ok = await request({ action: 'games', user_id: id, games: sent });
        } while (ok && st.picks[id] !== sent);
        delete st.picks[id];
        render();
        if (ok) say('저장했어요.');
    }

    function who(user) {
        return `<div class="person-who">
            <span class="person-name">${esc(user.name)}<span class="person-id">${esc(user.login_id)}</span>${user.admin ? '<span class="tag is-admin">원래 관리자</span>' : user.manager ? '<span class="tag is-admin">관리자</span>' : ''}</span>`;
    }

    function renderPending() {
        const list = st.data.pending;
        $('pending-count').textContent = list.length ? `${list.length}명` : '';
        $('pending-list').innerHTML = list.length ? list.map(u => `
            <div class="person" data-person="${u.id}">
                <div class="person-head">
                    ${who(u)}
                        <span class="person-sub">${day(u.requested_at)} 요청${u.signup ? `<span class="tag is-from">${esc(u.signup.label)}에서 가입</span>` : ''}</span>
                        ${u.note ? `<span class="person-note">“${esc(u.note)}”</span>` : ''}
                    </div>
                    <div class="person-actions">
                        <button type="button" class="btn is-small is-primary" data-op="approve" data-user="${u.id}">${u.signup ? `허락하고 ${esc(u.signup.label)} 켜기` : '허락'}</button>
                        <button type="button" class="btn is-small is-danger" data-op="remove" data-kind="reject" data-user="${u.id}">거절</button>
                    </div>
                </div>
            </div>`).join('') : '<p class="empty">기다리는 가입 요청이 없어요.</p>';
    }

    function renderMembers() {
        const list = st.data.members;
        $('member-count').textContent = list.length ? `${list.length}명` : '';
        $('member-list').innerHTML = list.map(u => {
            if (u.admin) {
                return `<div class="person" data-person="${u.id}"><div class="person-head">${who(u)}
                    <span class="person-sub">아이디 ${esc(u.login_id)}로 로그인 · 모든 기능</span></div></div></div>`;
            }
            const temp = st.temp && st.temp.id === u.id
                ? `<div class="temp">임시 비밀번호 <code>${esc(st.temp.password)}</code> · 본인에게 알려 주고, 로그인한 뒤 바꾸게 해 주세요. (이 화면을 벗어나면 다시 볼 수 없어요)</div>` : '';
            const owner = !!st.data.owner;
            if (u.manager) {
                // 관리자 권한을 받은 회원: 모든 기능을 써서 기능 체크는 없음. 바꾸는 일은 원래 관리자만
                return `<div class="person is-manager" data-person="${u.id}">
                    <div class="person-head">
                        ${who(u)}
                            <span class="person-sub">자기 아이디로 로그인 · 모든 기능을 써요${u.last_seen ? ` · 마지막 접속 ${day(u.last_seen)}` : ''}</span>
                        </div>
                        ${owner ? `<div class="person-actions">
                            <button type="button" class="btn is-small" data-op="manager-off" data-user="${u.id}">관리자 권한 빼기</button>
                            <button type="button" class="btn is-small" data-op="reset" data-user="${u.id}">비밀번호 초기화</button>
                            <button type="button" class="btn is-small" data-op="revoke" data-user="${u.id}">허락 취소</button>
                            <button type="button" class="btn is-small is-danger" data-op="remove" data-user="${u.id}">지우기</button>
                        </div>` : '<span class="person-sub owner-only">원래 관리자만 바꿀 수 있어요</span>'}
                    </div>
                    ${temp}
                </div>`;
            }
            return `<div class="person" data-person="${u.id}">
                <div class="person-head">
                    ${who(u)}
                        <span class="person-sub">${day(u.approved_at)} 허락${u.last_seen ? ` · 마지막 접속 ${day(u.last_seen)}` : ''}
                            ${u.features.length ? '' : '<span class="tag is-none">켜진 기능 없음</span>'}</span>
                    </div>
                    <div class="person-actions">
                        ${owner ? `<button type="button" class="btn is-small is-manager-on" data-op="manager-on" data-user="${u.id}">관리자로 만들기</button>` : ''}
                        <button type="button" class="btn is-small" data-op="reset" data-user="${u.id}">비밀번호 초기화</button>
                        <button type="button" class="btn is-small" data-op="revoke" data-user="${u.id}">허락 취소</button>
                        <button type="button" class="btn is-small is-danger" data-op="remove" data-user="${u.id}">지우기</button>
                    </div>
                </div>
                ${featureChips(u)}
                ${temp}
            </div>`;
        }).join('') || '<p class="empty">허락한 사람이 없어요.</p>';
    }

    function renderSame() {
        const list = [...st.data.pending, ...st.data.members].filter(u => u.same_as);
        $('same-panel').hidden = !list.length;
        $('same-count').textContent = list.length ? `${list.length}건` : '';
        $('same-list').innerHTML = list.map(u => {
            const target = findUser(u.same_as.id);
            return `<div class="same">
                <div class="same-pair">
                    <span>게시판 회원 <b>${esc(u.name)}</b> <span class="person-id">${esc(u.login_id)}</span></span>
                    <span class="same-arrow">↔</span>
                    <span>기존 계정 <b>${esc(u.same_as.name)}</b>${target ? ` <span class="person-id">${esc(target.login_id)}</span>` : ''}</span>
                </div>
                <div class="person-actions">
                    <button type="button" class="btn is-small is-primary" data-op="merge" data-user="${u.id}" data-target="${u.same_as.id}">같은 사람 · 합치기</button>
                    <button type="button" class="btn is-small" data-op="apart" data-user="${u.id}">다른 사람 · 따로 두기</button>
                </div>
            </div>`;
        }).join('');
    }

    function renderLinks() {
        $('links-panel').hidden = !st.links;
        $('links-list').innerHTML = (st.links || []).map(g => `
            <div class="person" data-link="${esc(g.game)}">
                <div class="person-head">
                    <div class="person-who">
                        <span class="person-name">${esc(g.name)}<span class="tag ${g.on ? 'is-admin' : 'is-none'}">${g.on ? '열림' : '꺼 둠'}</span></span>
                        <span class="person-sub">${g.game === 'all' ? '주소 하나로 켜 둔 게임을 모두 할 수 있어요' : !g.saves ? '기록은 손님 기기에만 남아요' : g.guests ? `손님 ${g.guests}명 · 마지막 ${day(g.last)}` : '아직 기록을 남긴 손님이 없어요'}</span>
                    </div>
                    <div class="person-actions">
                        ${g.on ? `<button type="button" class="btn is-small" data-op="link-renew" data-game="${esc(g.game)}">새 주소로 바꾸기</button>` : ''}
                        <button type="button" class="btn is-small${g.on ? ' is-danger' : ''}" data-op="link-${g.on ? 'off' : 'on'}" data-game="${esc(g.game)}">${g.on ? '끄기' : '켜기'}</button>
                    </div>
                </div>
            </div>`).join('');
    }

    function renderScriptKey() {
        $('script-panel').hidden = !st.data.owner;
        $('script-state').textContent = st.data.script_key_set ? '키 있음' : '아직 없음';
        $('script-key').hidden = !st.scriptKey;
        if (st.scriptKey) {
            $('script-key').innerHTML = `새 키 <code>${esc(st.scriptKey)}</code> · FM키워드 줄의 '스크립트 키' 칸에 넣어 주세요. (이 화면을 벗어나면 다시 볼 수 없어요)`;
        }
    }

    function render() {
        if (!st.data) return;
        const at = document.activeElement, spot = at && at.matches('.user-games input') ? `.user-games input[data-user="${at.dataset.user}"]${at.dataset.game ? `[data-game="${at.dataset.game}"]` : '[data-games-all]'}` : '';
        draw();
        const again = spot && document.querySelector(spot);
        if (again) again.focus({ preventScroll: true });      // 자판으로 고르던 자리
    }
    function draw() {
        renderScriptKey();
        renderSame();
        renderPending();
        renderMembers();
    }

    // ==========================================
    // 누르기
    // ==========================================
    document.addEventListener('click', async e => {
        const button = e.target.closest('button[data-op]');
        if (!button) return;
        const userId = Number(button.dataset.user);
        const user = findUser(userId);
        const name = user ? user.name : '';
        const op = button.dataset.op;
        say('');
        if (op === 'approve') {
            // 가입한 페이지의 기능만 켜짐 (accounts.approve). 게시판은 볼 게시판도 골라야 글이 보임
            const from = user && user.signup;
            const done = !from ? `${name}님을 허락했어요. 아래 회원 목록에서 쓸 기능을 켜 주세요.`
                : `${name}님을 허락하고 ${from.label}만 켰어요.${from.key === 'board' ? ' 아래 회원 목록에서 볼 게시판을 골라 주세요.' : ''}`;
            if (await request({ action: 'approve', user_id: userId }, button)) say(done);
        } else if (op === 'remove') {
            const reject = button.dataset.kind === 'reject';
            const text = reject ? `${name}님의 가입 요청을 거절할까요?` : `${name}님을 지울까요? 다시 쓰려면 가입 요청부터 해야 해요.`;
            if (confirm(text)) await request({ action: 'remove', user_id: userId }, button);
        } else if (op === 'revoke') {
            if (confirm(`${name}님의 허락을 취소할까요? 로그인한 기기가 모두 끊기고 다시 허락을 기다려요. 쓴 기록과 켜 둔 기능은 남아요.`)) {
                await request({ action: 'revoke', user_id: userId }, button);
            }
        } else if (op === 'reset') {
            if (!confirm(`${name}님의 비밀번호를 초기화할까요? 임시 비밀번호를 만들고 로그인한 기기는 모두 끊어요.`)) return;
            st.temp = null;
            const data = await request({ action: 'reset', user_id: userId }, button);
            if (data && data.temp_password) { st.temp = { id: userId, password: data.temp_password }; render(); }
        } else if (op === 'merge') {
            const targetId = Number(button.dataset.target);
            const target = findUser(targetId);
            if (confirm(`${name}(${user ? user.login_id : ''})님을 ${target ? target.name : ''}님 계정으로 합칠까요? 게시판 회원 계정은 지워지고 기존 아이디로 로그인해요.`)) {
                await request({ action: 'merge', user_id: userId, target_id: targetId }, button);
            }
        } else if (op === 'manager-on') {
            if (confirm(`${name}님을 관리자로 만들까요? 자기 아이디로 로그인해 원래 관리자처럼 모든 기능(회원 관리·주식·노래·NAS 상태 등)을 써요. 관리자 권한을 주고 빼는 일은 원래 관리자만 해요.`)) {
                if (await request({ action: 'manager', user_id: userId, on: true }, button)) say(`${name}님을 관리자로 만들었어요. 다시 로그인하면 관리자 메뉴가 보여요.`);
            }
        } else if (op === 'manager-off') {
            if (confirm(`${name}님의 관리자 권한을 뺄까요? 바로 관리자 기능을 못 쓰고, 예전에 켜 둔 기능만 써요.`)) {
                if (await request({ action: 'manager', user_id: userId, on: false }, button)) say(`${name}님의 관리자 권한을 뺐어요.`);
            }
        } else if (op === 'script-key') {
            if (st.data.script_key_set && !confirm('새 키를 만들까요? 지금 FM키워드 줄에 넣어 둔 키는 바로 풀려요.')) return;
            st.scriptKey = null;
            const data = await request({ action: 'script-key' }, button);
            if (data && data.script_key) { st.scriptKey = data.script_key; render(); }
        } else if (op === 'apart') {
            await request({ action: 'apart', user_id: userId }, button);
        } else if (op.startsWith('link-')) {
            const action = op.slice(5), game = button.dataset.game, title = st.links.find(g => g.game === game).name;
            if (action === 'off' && !confirm(`'${title}'의 손님 주소를 끌까요? 이미 받은 사람도 바로 못 해요. 다시 켜면 같은 주소로 할 수 있어요.`)) return;
            if (action === 'renew' && !confirm(`'${title}'의 손님 주소를 새로 바꿀까요? 예전에 보낸 주소는 바로 막히고 되돌릴 수 없어요.`)) return;
            if (await links({ action, game }, button)) say({ off: `'${title}'의 손님 주소를 껐어요.`, on: `'${title}'의 손님 주소를 켰어요.`, renew: `'${title}'의 주소를 바꿨어요. 공유 버튼으로 새 주소를 보내 주세요.` }[action]);
        }
    });

    // 기능·게시판 체크는 바로 저장
    document.addEventListener('change', async e => {
        const box = e.target;
        if (!box.matches('input[data-user]')) return;
        const userId = Number(box.dataset.user);
        const person = box.closest('.person');
        say('');
        if (box.dataset.feature) {
            const features = [...person.querySelectorAll('input[data-feature]')].filter(b => b.checked).map(b => b.dataset.feature);
            const data = await request({ action: 'features', user_id: userId, features });
            if (data) say('저장했어요.');
        } else if (box.dataset.game) {
            saveGames(userId, [...person.querySelectorAll('input[data-game]')].filter(b => b.checked).map(b => b.dataset.game));
        } else if ('gamesAll' in box.dataset) {
            saveGames(userId, box.checked ? null : st.data.games.map(g => g.key));
        } else if (box.dataset.group) {
            const groups = [...person.querySelectorAll('input[data-group]')].filter(b => b.checked).map(b => Number(b.dataset.group));
            const data = await request({ action: 'groups', user_id: userId, groups });
            if (data) say('저장했어요.');
        }
    });

    // 로그인 키가 없어도 관리자 권한을 받은 회원은 로그인 쿠키로 들어와요 (안 되면 로그인 화면)
    start();
})();
