// 충전기 빈자리 알림 (/charger/, 서버 ev_charger.py). 로그인 쿠키(관리자 기기는 로그인 키 localStorage admin_token)로 /api/ev-charger를 부름.
// '충전기' 기능을 받은 회원마다 자기가 등록한 충전기만. 알림은 원래 관리자는 텔레그램, 다른 회원은 YeYe홈 앱 알림 (답의 channel)
// 시·군·구 목록은 아파트 실거래가와 같은 apt-regions.js (시군구 코드 5자리)
'use strict';

const $ = id => document.getElementById(id);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const REGION_KEY = 'charger_region';
const REFRESH_MS = 60 * 1000;
let busy = false;
let channel = 'telegram';   // 알림이 가는 곳 (서버 답)

function token() {
    try { return localStorage.getItem('admin_token') || ''; } catch (e) { return ''; }
}

async function api(action, body = {}) {
    const res = await fetch('/api/ev-charger', {
        method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ action, ...body, password: token() })
    });
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (res.status === 401 || res.status === 403) {
        showLogin(res.status === 403);
        throw new Error(res.status === 403 ? '충전기 기능이 꺼져 있어요.' : '로그인이 필요해요.');
    }
    if (!res.ok || !data || !data.success) throw new Error((data && data.message || '처리하지 못했어요.').replace(/^❌\s*/, ''));
    return data;
}

function showLogin(denied) {
    $('need-login-title').textContent = denied ? '충전기 기능이 꺼져 있어요' : '로그인이 필요해요';
    $('need-login-text').textContent = denied ? "관리자에게 '충전기' 기능을 켜 달라고 해 주세요." : '처음이면 로그인 창에서 회원가입을 해 주세요.';
    // 로그인 창으로 바로 보내야 거기서 회원가입하면 충전기의 가입이 됨
    $('need-login-link').textContent = denied ? '대시보드로' : '아이디로 로그인';
    $('need-login-link').href = denied ? '/' : '/board/?next=/charger/';
    $('need-login').hidden = false;
    $('app').hidden = true;
}

// ---- 상태 표시
const BADGE = { '2': 'is-free', '3': 'is-busy' };
function badge(w) {
    if (w.error && !w.stat) return '<span class="badge is-error">확인 실패</span>';
    // 충전소 전체: 빈 대수/전체 대수
    if (w.kind === 'station' && w.total) return `<span class="badge ${BADGE[w.stat] || 'is-unknown'}">빈 ${w.free}/${w.total}대</span>`;
    return `<span class="badge ${BADGE[w.stat] || 'is-unknown'}">${esc(w.stat === '2' ? '비어 있음' : w.stat === '3' ? '사용 중' : w.stat_name)}</span>`;
}

// 업체·연락처·ID·설치 위치·이용 시간·이용 제한 한 줄 (o: 등록한 충전기 또는 찾은 충전소)
function infoHtml(o, code, cls) {
    const parts = [];
    if (o.busi || o.busi_call) parts.push(`🏢 ${esc(o.busi || '')}${o.busi_call ? ` <a href="tel:${esc(o.busi_call.replace(/[^\d+]/g, ''))}">☎ ${esc(o.busi_call)}</a>` : ''}`);
    if (code) parts.push(`<span class="mono">ID ${esc(code)}</span>`);
    if (o.location) parts.push(`📍 ${esc(o.location)}`);
    if (o.use_time) parts.push(`🕘 ${esc(o.use_time)}`);
    if (o.limit) parts.push(`<span class="warn">⛔ ${esc(o.limit)}</span>`);
    return parts.length ? `<div class="info ${cls}">${parts.join('<span class="sep">·</span>')}</div>` : '';
}

const watchTitle = w => w.kind === 'station' ? `${w.name} · 전체${w.total ? ` ${w.total}대` : ''}` : `${w.name} · ${w.chger_id}번`;

function minutesSince(ts) {
    // nowTsdt·statUpdDt: YYYYMMDDHHMMSS
    const m = /^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})$/.exec(ts || '');
    if (!m) return null;
    const t = new Date(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6]);
    const min = Math.floor((Date.now() - t) / 60000);
    return min >= 0 ? min : null;
}

const dur = min => min < 60 ? `${min}분` : `${Math.floor(min / 60)}시간 ${min % 60}분`;

// 충전소 전체: 안의 충전기마다 번호·상태·종류·출력·설치 위치·ID (펼쳐 보기, 1분마다 새로 그려도 펼친 것은 그대로)
const openUnits = new Set();
const UNIT_TEXT = { '1': '통신이상', '2': '비어 있음', '3': '사용 중', '4': '운영중지', '5': '점검중', '9': '상태미확인' };
function unitsHtml(w) {
    const list = w.kind === 'station' ? (w.chargers || []) : [];
    if (!list.length) return '';
    return `<details class="units" data-units="${esc(w.id)}"${openUnits.has(w.id) ? ' open' : ''}>
        <summary>충전기 ${list.length}대 하나씩 보기</summary>
        ${list.map(c => {
            const used = c.stat === '3' ? minutesSince(c.now_tsdt) : null;
            const when = used != null && used < 48 * 60 ? `${dur(used)}째 사용 중`
                : c.stat === '2' && c.freed_at ? `${c.freed_at.slice(5, 16).replace('-', '/')}에 비었음` : '';
            return `<div class="unit">
                <span class="unit-main"><b>${esc(c.chger_id)}번</b> ${esc([c.type, c.output && `${c.output}kW`, c.location].filter(Boolean).join(' · '))}
                    <span class="unit-sub"><span class="mono">ID ${esc(c.code)}</span>${when ? ` · ${esc(when)}` : ''}</span></span>
                <span class="badge ${BADGE[c.stat] || 'is-unknown'}">${esc(UNIT_TEXT[c.stat] || c.stat_name)}</span>
            </div>`;
        }).join('')}
    </details>`;
}

function note(w) {
    const parts = [];
    if (w.stat === '3') {
        const used = minutesSince(w.now_tsdt);
        if (used != null && used < 48 * 60) parts.push(`${dur(used)}째 꽂혀 있음`);
    }
    if (w.kind === 'station' && w.total) parts.push(`사용 중 ${w.busy}대${w.total - w.free - w.busy ? ` · 확인 불가 ${w.total - w.free - w.busy}대` : ''}`);
    if (w.stat === '2' && w.freed_at) parts.push(`${w.freed_at.slice(5, 16).replace('-', '/')}에 비었음`);
    if (w.checked_at) parts.push(`${w.checked_at.slice(11, 16)} 확인`);
    return parts.join(' · ');
}

function renderWatches(d) {
    const list = d.watches || [];
    $('watch-count').textContent = `${list.length}/${d.max}`;
    const push = d.channel === 'push', ready = push ? d.push : d.telegram;
    $('telegram-warn').textContent = push ? '알림 받을 휴대폰이 없어요. YeYe홈 앱에 이 계정으로 로그인하고 알림을 켜 주세요.'
        : '텔레그램이 연결되지 않아 알림을 보낼 수 없어요 (서버의 TELEGRAM_TOKEN·TELEGRAM_CHAT_ID).';
    $('telegram-warn').hidden = !!ready;
    $('test-btn').textContent = push ? '휴대폰 시험 알림' : '텔레그램 시험 알림';
    $('test-btn').disabled = !ready;
    $('intro-via').textContent = push ? 'YeYe홈 앱 알림으로' : '텔레그램으로';
    channel = d.channel;
    $('add-panel').hidden = !d.configured;
    $('need-key').hidden = !!d.configured;
    if (!list.length) {
        $('watch-list').innerHTML = '<p class="empty">아직 없어요. 아래에서 충전기를 찾아 등록하세요.</p>';
        return;
    }
    $('watch-list').innerHTML = list.map(w => `
        <div class="watch" data-id="${esc(w.id)}">
            <div class="watch-name">${esc(watchTitle(w))}</div>
            ${badge(w)}
            <div class="watch-sub">${esc([w.type, w.output && `${w.output}kW`, w.addr].filter(Boolean).join(' · '))}</div>
            ${infoHtml(w, w.code, 'watch-info')}
            ${w.error ? `<div class="watch-note is-error">${esc(w.error)}</div>` : ''}
            <div class="watch-note">${esc(note(w))}</div>
            ${unitsHtml(w)}
            <div class="watch-ctrl">
                <label class="switch"><input type="checkbox" data-set="on" ${w.on ? 'checked' : ''}>빈자리 알림</label>
                <label class="switch"><input type="checkbox" data-set="once" ${w.once ? 'checked' : ''}>한 번만</label>
                <button type="button" class="btn is-small is-danger" data-del>삭제</button>
            </div>
        </div>`).join('');
}

async function load() {
    // 로그인 키가 틀렸으면 다시 부르지 않음 (서버가 암호 실패를 세어 잠그므로)
    if (busy || !$('need-login').hidden) return;
    try {
        renderWatches(await api('list'));
    } catch (e) {
        if (!$('app').hidden) $('watch-list').innerHTML = `<p class="empty warn">${esc(e.message)}</p>`;
    }
}

$('watch-list').addEventListener('change', async e => {
    const input = e.target.closest('input[data-set]');
    if (!input) return;
    const id = input.closest('.watch').dataset.id;
    input.disabled = true;
    busy = true;
    try {
        const d = await api('set', { id, [input.dataset.set]: input.checked });
        busy = false;
        renderWatches(d);
    } catch (err) {
        busy = false;
        input.checked = !input.checked;
        input.disabled = false;
        alert(err.message);
    }
});

// 'toggle'은 위로 전달되지 않아 capture로 받음
$('watch-list').addEventListener('toggle', e => {
    const d = e.target.closest && e.target.closest('details[data-units]');
    if (d) d.open ? openUnits.add(d.dataset.units) : openUnits.delete(d.dataset.units);
}, true);

$('watch-list').addEventListener('click', async e => {
    const btn = e.target.closest('[data-del]');
    if (!btn) return;
    const id = btn.closest('.watch').dataset.id;
    if (!confirm('이 충전기를 목록에서 지울까요?')) return;
    btn.disabled = true;
    try { renderWatches(await api('delete', { id })); } catch (err) { btn.disabled = false; alert(err.message); }
});

$('test-btn').addEventListener('click', async () => {
    $('test-btn').disabled = true;
    try { await api('test'); alert(channel === 'push' ? '보냈어요. 휴대폰 알림을 확인해 보세요.' : '보냈어요. 텔레그램을 확인해 보세요.'); } catch (err) { alert(err.message); }
    $('test-btn').disabled = false;
});
$('refresh-btn').addEventListener('click', load);

// ---- 지역 고르기 (apt-regions.js의 APT_REGIONS: [코드, 시도, 시군구])
function fillRegions() {
    const regions = typeof APT_REGIONS !== 'undefined' ? APT_REGIONS : [];
    const sidos = [...new Set(regions.map(r => r[1]))];
    let saved = null;
    try { saved = localStorage.getItem(REGION_KEY); } catch (e) { saved = null; }
    const savedRow = regions.find(r => r[0] === saved);
    $('sido').innerHTML = sidos.map(s => `<option>${esc(s)}</option>`).join('');
    if (savedRow) $('sido').value = savedRow[1];
    const fillGu = () => {
        $('sigungu').innerHTML = regions.filter(r => r[1] === $('sido').value)
            .map(r => `<option value="${r[0]}">${esc(r[2])}</option>`).join('');
    };
    fillGu();
    if (savedRow) $('sigungu').value = savedRow[0];
    $('sido').addEventListener('change', fillGu);
}

function setMsg(text, error = false) {
    $('find-msg').textContent = text;
    $('find-msg').classList.toggle('is-error', error);
}

const STAT_TEXT = { '1': '통신이상', '2': '비어 있음', '3': '사용 중', '4': '운영중지', '5': '점검중', '9': '상태미확인' };

$('find-form').addEventListener('submit', async e => {
    e.preventDefault();
    const zscode = $('sigungu').value, q = $('find-q').value.trim();
    try { localStorage.setItem(REGION_KEY, zscode); } catch (err) { /* 저장 못 해도 찾기는 함 */ }
    $('find-btn').disabled = true;
    setMsg('찾는 중… (지역 전체를 받아 오느라 몇 초 걸려요)');
    $('find-results').innerHTML = '';
    try {
        const { stations } = await api('find', { zscode, q });
        setMsg(stations.length ? `${stations.length}곳을 찾았어요. 알림 받을 충전기를 등록하세요.` : '찾은 충전소가 없어요. 다른 말로 찾아보세요.');
        $('find-results').innerHTML = stations.map(s => `
            <div class="station">
                <div class="station-head">
                    <span><span class="station-name">${esc(s.name)}</span>
                    <span class="station-addr">${esc(s.addr)} · 빈 ${s.chargers.filter(c => c.stat === '2').length}/${s.chargers.length}대</span>
                    ${infoHtml(s, s.stat_id, 'station-info')}</span>
                    <button type="button" class="btn is-small is-primary" data-add data-stat="${esc(s.stat_id)}" data-chger="all" data-z="${esc(zscode)}">전체 ${s.chargers.length}대 등록</button>
                </div>
                ${s.chargers.map(c => `
                    <div class="charger-row">
                        <span class="c-info"><b>${esc(c.chger_id)}번</b> ${esc([c.type, c.output && `${c.output}kW`, !s.location && c.location].filter(Boolean).join(' · '))}<span class="c-id">ID ${esc(s.stat_id)}-${esc(c.chger_id)}</span></span>
                        <span class="badge ${BADGE[c.stat] || 'is-unknown'}">${esc(STAT_TEXT[c.stat] || '알 수 없음')}</span>
                        <button type="button" class="btn is-small" data-add data-stat="${esc(s.stat_id)}" data-chger="${esc(c.chger_id)}" data-z="${esc(zscode)}">등록</button>
                    </div>`).join('')}
            </div>`).join('');
    } catch (err) {
        setMsg(err.message, true);
    }
    $('find-btn').disabled = false;
});

$('find-results').addEventListener('click', async e => {
    const btn = e.target.closest('[data-add]');
    if (!btn) return;
    btn.disabled = true;
    try {
        renderWatches(await api('add', { stat_id: btn.dataset.stat, chger_id: btn.dataset.chger, zscode: btn.dataset.z }));
        btn.textContent = '등록됨';
        setMsg('등록했어요. 위 목록에서 빈자리 알림을 켜세요.');
    } catch (err) {
        btn.disabled = false;
        setMsg(err.message, true);
    }
});

// ---- 시작
if (!token()) {
    showLogin();
} else {
    $('app').hidden = false;
    fillRegions();
    load();
    setInterval(() => { if (!document.hidden) load(); }, REFRESH_MS);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });
}
