'use strict';

// 아파트 실거래가 화면: 단지 찾아보기(누구나, #find-지역코드-단지) + 관심 단지 목록(#없음) → 단지를 누르면 상세(#w-관심단지ID).
// 관심 단지 추가·삭제·알림은 관리자 로그인 뒤. 금액은 서버가 만원 단위로 줌
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const ADMIN_TOKEN_KEY = 'admin_token';   // 키워드 게시판과 같은 로그인 키를 함께 씀
const PERIODS = [{ months: 12, label: '1년' }, { months: 24, label: '2년' }, { months: 0, label: '전체' }];

// lookup: 단지 찾아보기 (등록하지 않음). region: 고른 지역 {code, label}, complexes: 그 지역의 단지 목록 (최근 3년 거래),
// seq: 고른 단지, data: 그 단지의 거래(/api/apt/lookup), area: 보는 면적(null = 모든 면적),
// addArea: 추가할 면적 칩('' = 모든 면적, '84' 등, null = 안 고름), showAll: 거래 목록을 모두 펼침
const view = { data: null, detail: null, area: null, months: 24, managing: false,
               lookup: { region: null, complexes: [], seq: '', data: null, area: null, addArea: null, showAll: false, loading: false, addMsg: '' } };

function token() { try { return localStorage.getItem(ADMIN_TOKEN_KEY) || ''; } catch (e) { return ''; } }
function setToken(value) { try { value ? localStorage.setItem(ADMIN_TOKEN_KEY, value) : localStorage.removeItem(ADMIN_TOKEN_KEY); } catch (e) { /* 저장 불가 */ } }

// 만원 단위 금액을 '12억 3,000'처럼 (억 미만은 '9,500만')
function money(manwon) {
    const eok = Math.floor(manwon / 10000), rest = manwon % 10000;
    if (!eok) return rest.toLocaleString('ko-KR') + '만';
    return rest ? `${eok}억 ${rest.toLocaleString('ko-KR')}` : `${eok}억`;
}
function shortDate(iso) { return `${Number(iso.slice(5, 7))}/${Number(iso.slice(8, 10))}`; }
function areaLabel(area) { return area ? `${area}㎡` : '모든 면적'; }
function deltaHtml(diff, note) {
    if (diff == null) return '<span class="delta">직전 거래 없음</span>';
    if (!diff) return `<span class="delta">변동 없음${note || ''}</span>`;
    return `<span class="delta ${diff > 0 ? 'is-up' : 'is-down'}">${diff > 0 ? '▲' : '▼'} ${money(Math.abs(diff))}${note || ''}</span>`;
}

async function getJSON(url) {
    const res = await fetch(url, { headers: { 'Accept': 'application/json' } });
    if (!res.ok) throw new Error(res.status);
    return res.json();
}
async function postApt(body) {
    const res = await fetch('/api/apt', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                          body: JSON.stringify({ ...body, password: token() }) });
    if (res.status === 401) { setToken(''); renderManage(); renderLookup(); }
    return res.json();
}

// ---------- 목록 ----------
function sparkline(points) {
    if (points.length < 2) return '<svg class="spark" viewBox="0 0 84 28" aria-hidden="true"></svg>';
    const values = points.map(p => p.amount);
    const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
    const coords = points.map((p, i) => `${(i / (points.length - 1) * 80 + 2).toFixed(1)},${(24 - (p.amount - min) / span * 20).toFixed(1)}`);
    const last = values[values.length - 1], first = values[0];
    const color = last > first ? 'var(--up)' : last < first ? 'var(--down)' : 'var(--faint)';
    return `<svg class="spark" viewBox="0 0 84 28" role="img" aria-label="최근 1년 월 평균 거래가 추이: ${last > first ? '상승' : last < first ? '하락' : '보합'}">
        <polyline points="${coords.join(' ')}" fill="none" stroke="${color}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/></svg>`;
}

function renderStatus() {
    const data = view.data, el = $('status');
    el.classList.remove('is-bad');
    if (!data) { el.textContent = ''; return; }
    if (!data.configured) {
        el.classList.add('is-bad');
        el.textContent = '서버에 실거래가 인증키(APT_API_KEY)가 설정되지 않아 거래를 받아 오지 못합니다.';
    } else if (data.status && !data.status.ok) {
        el.classList.add('is-bad');
        el.textContent = `마지막 수집 실패 (${data.status.at.slice(5, 16)}): ${data.status.message}`;
    } else {
        el.textContent = data.status ? `마지막 확인 ${data.status.at.slice(5, 16)}` : '아직 거래를 받아 오지 않았습니다.';
    }
}

// 최저~최고 막대: 최근 거래(빨강)와 최근 1년 평균(회색)이 그 사이 어디인지. 최고·최저는 모아 둔 전체 기간(최대 3년)
// 거래가 하나뿐(최고 = 최저)이면 막대 없이 숫자만
function rangeHtml(w) {
    if (!w.latest || w.peak == null || w.low == null) return '';
    const span = w.peak - w.low;
    const pos = v => (span ? (v - w.low) / span * 100 : 50).toFixed(1);
    const label = `최저 ${money(w.low)}, 최고 ${money(w.peak)} 사이에서 최근 거래 ${money(w.latest.amount)}`
        + (w.avg != null ? `, 최근 1년 평균 ${money(w.avg)}` : '');
    // 막대에는 표시만 두고, 금액은 아래 네 칸에 고정 (평균·최근 앞의 색 점이 막대 표시 색과 짝)
    return `<span class="range">
        ${span ? `<span class="range-bar" role="img" aria-label="${label}">${w.avg != null ? `<i class="mark is-avg" style="left:${pos(w.avg)}%"></i>` : ''}<i class="mark is-latest" style="left:${pos(w.latest.amount)}%"></i></span>` : ''}
        <span class="range-cells">
            <span class="cell">최저<b>${money(w.low)}</b></span>
            <span class="cell"><i class="dot is-avg"></i>평균<b>${w.avg != null ? money(w.avg) : '1년 거래 없음'}</b></span>
            <span class="cell"><i class="dot is-latest"></i>최근<b>${money(w.latest.amount)}</b></span>
            <span class="cell is-end">최고<b>${money(w.peak)}</b></span>
        </span>
    </span>`;
}

function renderList() {
    const watches = view.data.watches;
    if (!watches.length) {
        $('list-view').innerHTML = '<div class="empty">관심 단지가 없습니다.<br>위 \'단지 찾아보기\'에서 단지를 고른 뒤 \'관심 단지로 추가\'를 눌러 주세요.</div>';
        return;
    }
    $('list-view').innerHTML = watches.map(w => `
        <button type="button" class="watch-row" data-watch="${w.id}">
            <span class="watch-top">
                <span>
                    <span class="watch-name">${esc(w.name)}${w.record ? `<span class="new-tag is-record" title="이전 최고가보다 ${money(w.record_gain)} 높음 (최근 3년 기준)">신고가</span>`
                        : w.latest && w.latest.is_new ? '<span class="new-tag">새 거래</span>' : ''}</span>
                    <span class="watch-meta">${w.latest
                        ? `${areaLabel(w.area || Math.round(w.latest.area))} · ${shortDate(w.latest.date)} 계약 · ${w.latest.floor}층`
                        : `${areaLabel(w.area)} · ${w.synced ? '거래 없음' : '지난 거래를 받아 오는 중'}`}</span>
                </span>
                ${sparkline(w.spark)}
                <span class="watch-price">${w.latest ? `<span class="price">${money(w.latest.amount)}</span>${deltaHtml(w.diff)}` : '<span class="delta">–</span>'}</span>
            </span>
            ${rangeHtml(w)}
        </button>`).join('');
}

// ---------- 상세 ----------
function detailTrades() {
    return view.detail.trades.filter(t => view.area == null || Math.round(t.area) === view.area);
}

// 거래가 추이 그래프를 el에 그림. period: 최근 몇 개월 (0 = 전체)
function drawChart(el, trades, period) {
    const valid = trades.filter(t => !t.canceled);
    let shown = valid;
    if (period) {
        const from = new Date(); from.setMonth(from.getMonth() - period);
        const cut = from.toISOString().slice(0, 10);
        shown = valid.filter(t => t.date >= cut);
    }
    if (!shown.length) { el.innerHTML = '<div class="empty">이 기간에 거래가 없습니다.</div>'; return; }
    // 그림 크기를 실제 칸 너비에 맞춤 (좁은 화면에서 눈금 글자가 함께 줄어 안 보이지 않게)
    const W = Math.max(280, Math.round(el.clientWidth || 640)), H = W < 480 ? 200 : 230, L = 50, R = 14, T = 12, B = 26;
    const time = iso => new Date(iso + 'T00:00:00').getTime();
    const times = shown.map(t => time(t.date));
    let t0 = Math.min(...times), t1 = Math.max(...times);
    if (t1 - t0 < 86400000 * 30) { t0 -= 86400000 * 15; t1 += 86400000 * 15; }
    const amounts = shown.map(t => t.amount);
    // 눈금: 5천만·1억·2억·5억 단위 중 4~6칸이 되는 값
    const lo = Math.min(...amounts), hi = Math.max(...amounts);
    const step = [1000, 2500, 5000, 10000, 20000, 50000, 100000].find(s => (hi - lo) / s <= 5) || 100000;
    const y0 = Math.floor(lo / step) * step, y1 = Math.max(Math.ceil(hi / step) * step, y0 + step);
    const x = t => L + (t - t0) / (t1 - t0) * (W - L - R);
    const y = a => T + (y1 - a) / (y1 - y0) * (H - T - B);
    const ticks = [];
    for (let v = y0; v <= y1; v += step) ticks.push(v);
    // 월 평균을 이은 추이선 (거래가 한 달에 여러 건이어도 한 점)
    const months = {};
    shown.forEach(t => { (months[t.date.slice(0, 7)] = months[t.date.slice(0, 7)] || []).push(t); });
    const trend = Object.keys(months).sort().map(m => {
        const list = months[m];
        return `${x(list.reduce((s, t) => s + time(t.date), 0) / list.length).toFixed(1)},${y(list.reduce((s, t) => s + t.amount, 0) / list.length).toFixed(1)}`;
    });
    // 아래 날짜: 처음·가운데·끝
    const xLabels = [t0, (t0 + t1) / 2, t1].map(t => { const d = new Date(t); return { t, text: `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, '0')}` }; });
    const latest = shown[0];
    const ordered = shown.slice().reverse();
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="거래가 추이 그래프. 점 하나가 거래 한 건, 선은 월 평균. 아래 표에 같은 내용이 있습니다.">
        ${ticks.map(v => `<line class="grid-line" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="axis-text" x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${money(v)}</text>`).join('')}
        ${xLabels.map((l, i) => `<text class="axis-text" x="${x(l.t)}" y="${H - 6}" text-anchor="${['start', 'middle', 'end'][i]}">${l.text}</text>`).join('')}
        ${trend.length > 1 ? `<polyline class="trend" points="${trend.join(' ')}"/>` : ''}
        ${ordered.map((t, i) => `<circle class="dot${t === latest ? ' is-latest' : ''}" data-i="${i}" cx="${x(time(t.date)).toFixed(1)}" cy="${y(t.amount).toFixed(1)}" r="${t === latest ? 5.5 : 4}"/>`).join('')}
        ${ordered.map((t, i) => `<circle class="hit" data-i="${i}" cx="${x(time(t.date)).toFixed(1)}" cy="${y(t.amount).toFixed(1)}" r="12" tabindex="0" role="img" aria-label="${t.date} ${Math.round(t.area)}㎡ ${t.floor}층 ${money(t.amount)}"/>`).join('')}
    </svg>`;
    el.querySelectorAll('.hit').forEach(hit => {
        const trade = ordered[Number(hit.dataset.i)];
        const dot = el.querySelector(`.dot[data-i="${hit.dataset.i}"]`);
        const show = () => {
            const tip = $('tip');
            tip.innerHTML = `${trade.date} · ${Math.round(trade.area)}㎡ ${trade.floor}층 · <b>${money(trade.amount)}</b>`;
            tip.hidden = false;
            const r = dot.getBoundingClientRect();
            tip.style.left = Math.min(Math.max(8, r.left + r.width / 2 - tip.offsetWidth / 2), window.innerWidth - tip.offsetWidth - 8) + 'px';
            tip.style.top = Math.max(8, r.top - tip.offsetHeight - 8) + 'px';
            dot.classList.add('is-active');
        };
        const hide = () => { $('tip').hidden = true; dot.classList.remove('is-active'); };
        hit.addEventListener('pointerenter', show);
        hit.addEventListener('pointerleave', hide);
        hit.addEventListener('focus', show);
        hit.addEventListener('blur', hide);
        hit.addEventListener('click', show);
    });
}
window.addEventListener('scroll', () => { $('tip').hidden = true; }, { passive: true });

// 최근 거래가 같은 면적(㎡ 반올림)의 다른 거래보다 비싸면 이전 최고가와의 차이 (아니면 0)
function recordGain(latest, valid) {
    const others = valid.filter(t => t !== latest && Math.round(t.area) === Math.round(latest.area)).map(t => t.amount);
    return others.length && latest.amount > Math.max(...others) ? latest.amount - Math.max(...others) : 0;
}

// 면적 칩 (상세는 data-area, 찾아보기는 data-larea)
function areaChipsHtml(d, current, attr) {
    return [{ area: null, count: d.trades.length }, ...d.areas].map(a => `
        <button type="button" class="chip" ${attr}="${a.area == null ? '' : a.area}" aria-pressed="${a.area === current}">${a.area == null ? '모든 면적' : a.area + '㎡'}<small>${a.count}</small></button>`).join('');
}
// 최근 거래가(직전 대비·신고가)와 면적·층·계약일, 최고가·최저가·최근 1년 칸. valid: 취소 빼고 최근 계약 순 (하나 이상)
function headlineHtml(d, valid) {
    const latest = valid[0], prev = valid[1];
    const peak = valid.reduce((best, t) => (!best || t.amount > best.amount ? t : best), null);
    const low = valid.reduce((best, t) => (!best || t.amount < best.amount ? t : best), null);
    const yearAgo = new Date(); yearAgo.setFullYear(yearAgo.getFullYear() - 1);
    const lastYear = valid.filter(t => t.date >= yearAgo.toISOString().slice(0, 10));
    return `
            <div class="headline" style="margin-top:14px">
                <span class="big">${money(latest.amount)}</span>
                ${prev ? deltaHtml(latest.amount - prev.amount, ' (직전 거래 대비)') : ''}
                ${recordGain(latest, valid) ? `<span class="new-tag is-record" title="같은 면적의 이전 최고가보다 ${money(recordGain(latest, valid))} 높음 (최근 3년 기준)">신고가</span>` : ''}
            </div>
            <div class="headline-sub">${Math.round(latest.area)}㎡ · ${latest.floor}층 · ${latest.date} 계약${latest.dealing ? ' · ' + esc(latest.dealing) : ''}${d.umd ? ' · ' + esc(d.umd) : ''}${d.build_year ? ` · ${d.build_year}년 준공` : ''}</div>
            <div class="tiles">
                <div class="tile"><span class="tile-label">최고가</span><span class="tile-value">${money(peak.amount)}</span><span class="tile-note">${peak.date} · ${peak.floor}층</span></div>
                <div class="tile"><span class="tile-label">최저가</span><span class="tile-value">${money(low.amount)}</span><span class="tile-note">${low.date} · ${low.floor}층</span></div>
                <div class="tile"><span class="tile-label">최근 1년 거래</span><span class="tile-value">${lastYear.length}건</span><span class="tile-note">${lastYear.length ? '평균 ' + money(Math.round(lastYear.reduce((s, t) => s + t.amount, 0) / lastYear.length)) : '거래 없음'}</span></div>
            </div>`;
}
function tradeTableHtml(trades) {
    return `<div class="table-wrap"><table>
                <thead><tr><th>계약일</th><th class="num">면적</th><th class="num">층</th><th class="num">거래 금액</th><th></th></tr></thead>
                <tbody>${trades.map(t => `<tr class="${t.canceled ? 'is-canceled' : ''}">
                    <td>${t.date}</td><td class="num">${t.area}㎡</td><td class="num">${t.floor}</td><td class="num amount">${money(t.amount)}</td>
                    <td class="note">${t.canceled ? '계약 해제' : t.is_new ? '<span class="new-tag">새 거래</span>' : esc(t.dealing === '직거래' ? '직거래' : '')}</td></tr>`).join('')}</tbody>
            </table></div>`;
}

function renderDetail() {
    const d = view.detail;
    const trades = detailTrades();
    const valid = trades.filter(t => !t.canceled);
    const latest = valid[0];
    $('page-title').textContent = d.name;
    $('detail-view').innerHTML = `
        <section class="panel">
            <div class="chips" role="group" aria-label="전용면적">${areaChipsHtml(d, view.area, 'data-area')}</div>
            ${latest ? headlineHtml(d, valid) : `<div class="empty">${d.synced ? '이 면적의 거래가 없습니다.' : '지난 거래를 받아 오는 중입니다. 잠시 뒤 다시 열어 주세요.'}</div>`}
        </section>
        ${latest ? `<section class="panel">
            <div class="panel-head"><h2>거래가 추이</h2>
                <div class="seg" role="group" aria-label="기간">${PERIODS.map(p => `<button type="button" class="seg-btn" data-months="${p.months}" aria-pressed="${p.months === view.months}">${p.label}</button>`).join('')}</div>
            </div>
            <div class="chart" id="chart"></div>
            <div class="chart-legend"><span><i></i>거래 한 건</span><span><i class="is-latest"></i>가장 최근 거래</span><span><i class="is-line"></i>월 평균</span></div>
        </section>` : ''}
        <section class="panel">
            <div class="panel-head"><h2>거래 목록</h2><span class="status">${trades.length}건</span></div>
            ${trades.length ? tradeTableHtml(trades) : '<div class="empty">거래가 없습니다.</div>'}
        </section>`;
    if (latest) drawChart($('chart'), trades, view.months);
}

async function openDetail(id) {
    $('list-view').hidden = true;
    $('lookup').hidden = true;
    $('manage-view').hidden = true;
    $('manage-btn').hidden = true;
    $('detail-view').hidden = false;
    $('detail-view').innerHTML = '<section class="panel"><div class="skeleton"></div></section>';
    $('back-link').setAttribute('href', '#');
    try {
        view.detail = await getJSON('/api/apt/detail?id=' + id);
    } catch (e) {
        $('detail-view').innerHTML = '<section class="panel"><div class="empty">단지를 찾을 수 없습니다.</div></section>';
        return;
    }
    // 관심 면적으로 시작 (그 면적 거래가 없으면 모든 면적)
    view.area = view.detail.areas.some(a => a.area === view.detail.area) ? view.detail.area : null;
    renderDetail();
    window.scrollTo({ top: 0 });
}

function openList() {
    view.detail = null;
    $('page-title').textContent = '아파트 실거래가';
    $('detail-view').hidden = true;
    $('list-view').hidden = false;
    $('lookup').hidden = false;
    $('manage-btn').hidden = false;
    $('manage-view').hidden = !view.managing;
    $('back-link').setAttribute('href', '/');
    $('tip').hidden = true;
}

function route() {
    const match = /^#w-(\d+)$/.exec(location.hash);
    const find = /^#find-(\d{5})(?:-(.+))?$/.exec(location.hash);
    if (match) { openDetail(match[1]); return; }
    openList();
    if (find) restoreLookup(find[1], find[2] ? decodeURIComponent(find[2]) : '');
}

// ---------- 관리 ----------
function renderManage() {
    const loggedIn = !!token();
    $('login-box').hidden = loggedIn;
    $('manage-box').hidden = !loggedIn;
    if (!loggedIn || !view.data) return;
    $('watch-manage').innerHTML = view.data.watches.length ? view.data.watches.map(w => `
        <div class="manage-row">
            <span class="manage-name">${esc(w.name)}<small>${areaLabel(w.area)} · ${esc(w.umd)} · ${w.lawd_cd}</small></span>
            <label class="check"><input type="checkbox" data-alert="${w.id}" ${w.alert ? 'checked' : ''}> 새 거래 알림</label>
            <button type="button" class="btn-text" data-delete="${w.id}" data-name="${esc(w.name)}">삭제</button>
        </div>`).join('') : '<div class="empty">등록한 단지가 없습니다.</div>';
}

async function load() {
    try {
        view.data = await getJSON('/api/apt');
    } catch (e) {
        $('list-view').innerHTML = '<div class="empty">실거래가를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.</div>';
        return;
    }
    renderStatus();
    renderList();
    renderManage();
    renderLookup();
}

$('list-view').addEventListener('click', e => {
    const row = e.target.closest('[data-watch]');
    if (row) location.hash = 'w-' + row.dataset.watch;
});
$('detail-view').addEventListener('click', e => {
    const chip = e.target.closest('[data-area]');
    const seg = e.target.closest('[data-months]');
    if (chip) { view.area = chip.dataset.area === '' ? null : Number(chip.dataset.area); renderDetail(); }
    else if (seg) { view.months = Number(seg.dataset.months); renderDetail(); }
});
$('manage-btn').addEventListener('click', () => {
    view.managing = !view.managing;
    $('manage-btn').setAttribute('aria-pressed', String(view.managing));
    $('manage-view').hidden = !view.managing;
    renderManage();
});
// 관리자 로그인 (관리 칸과 찾아보기의 '로그인하고 추가'가 함께 씀). 실패하면 Error
async function login(password) {
    const res = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                            body: JSON.stringify({ password }) });
    const data = await res.json();
    if (!data.success) throw new Error(data.message || '로그인하지 못했습니다.');
    setToken(data.token);
    renderManage();
}
$('login-form').addEventListener('submit', async e => {
    e.preventDefault();
    $('login-msg').textContent = '';
    try {
        await login($('login-pwd').value);
        $('login-pwd').value = '';
        renderLookup();
    } catch (err) {
        $('login-msg').textContent = err.message || '로그인하지 못했습니다.';
    }
});
// ---------- 지역 고르기: 시·군·구 이름(띄어쓰기·'시도' 이름도 함께 찾음) 또는 코드 5자리 ----------
const REGION_LIMIT = 30;
const squash = s => String(s || '').replace(/\s+/g, '').toLowerCase();
const regionLabel = r => [r[1], r[2]].filter(Boolean).join(' ');
function matchRegions(text) {
    const q = squash(text);
    if (!q) return [];
    if (/^\d{5}$/.test(q)) {
        const known = APT_REGIONS.find(r => r[0] === q);
        return [known || [q, '지역 코드', q]];
    }
    // 낱말마다 들어 있어야 함 (예: '수원 영통' → 수원시 영통구). 시·군·구 이름이 낱말로 시작하면 앞에
    const words = text.trim().split(/\s+/).map(squash);
    return APT_REGIONS
        .filter(r => words.every(w => squash(r[1] + r[2]).includes(w)))
        .sort((a, b) => Number(!squash(a[2]).startsWith(words[0])) - Number(!squash(b[2]).startsWith(words[0])))
        .slice(0, REGION_LIMIT);
}
let regionMatches = [], regionActive = -1;
function renderRegionList() {
    const list = $('region-list'), input = $('region-input');
    const open = regionMatches.length > 0 || squash(input.value).length > 0;
    list.hidden = !open || input.classList.contains('is-picked');
    input.setAttribute('aria-expanded', String(!list.hidden));
    document.querySelector('.apt').classList.toggle('is-picking', !list.hidden);
    list.innerHTML = regionMatches.length ? regionMatches.map((r, i) => `
        <button type="button" class="combo-option${i === regionActive ? ' is-active' : ''}" role="option" data-region="${i}" aria-selected="${i === regionActive}">
            <span>${esc(regionLabel(r))}</span><small>${r[0]}</small></button>`).join('')
        : '<div class="combo-empty">맞는 지역이 없습니다. 시·군·구 이름이나 코드 5자리를 넣어 주세요.</div>';
    placeRegionList();
}
// 목록이 화면 아래로 잘리지 않게: 지역 칸이 화면 아래쪽에 있으면 칸을 화면 위쪽으로 올리고,
// 목록 높이는 실제로 보이는 높이(휴대폰은 키보드를 뺀 높이)에 맞춤. 아래 자리가 너무 좁으면 위로 펼침
const LIST_GAP = 8, LIST_MIN = 160, LIST_MAX = 320;
function visibleHeight() { return window.visualViewport ? window.visualViewport.height : window.innerHeight; }
function placeRegionList() {
    const list = $('region-list'), input = $('region-input');
    if (list.hidden) return;
    let rect = input.getBoundingClientRect();
    if (visibleHeight() - rect.bottom - LIST_GAP < LIST_MIN + 40) {
        window.scrollBy({ top: rect.top - 72 });
        rect = input.getBoundingClientRect();
    }
    const below = visibleHeight() - rect.bottom - LIST_GAP * 2;
    const above = rect.top - LIST_GAP * 2;
    const up = below < LIST_MIN && above > below;
    list.classList.toggle('is-up', up);
    list.style.maxHeight = Math.max(120, Math.min(LIST_MAX, up ? above : below)) + 'px';
}
if (window.visualViewport) window.visualViewport.addEventListener('resize', () => placeRegionList());
window.addEventListener('resize', () => placeRegionList());
// ---------- 단지 찾아보기: 지역 → 단지 → 그 단지의 거래 (누구나, 등록하지 않음). 관심 단지로 추가만 관리자 로그인 ----------
const L = view.lookup;
const LOOKUP_ROWS = 3;   // 거래 목록은 처음에 최근 몇 건만 ('모두 보기'로 펼침)

// 주소에 남겨 새로고침·뒤로가기 해도 다시 열리게 (방문 기록은 늘리지 않음)
function setFindHash() {
    const hash = L.region ? `#find-${L.region.code}${L.seq ? '-' + encodeURIComponent(L.seq) : ''}` : '';
    if (location.hash !== hash) history.replaceState(null, '', hash || location.pathname + location.search);
}
async function getLookup(params) {
    const res = await fetch('/api/apt/lookup?' + new URLSearchParams(params), { headers: { 'Accept': 'application/json' } });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.success) throw new Error(data.message || '실거래가를 받아 오지 못했습니다. 잠시 후 다시 시도해 주세요.');
    return data;
}
// 지역을 고르면 그 지역의 단지 목록을 받음. seq를 주면 받은 뒤 그 단지를 엶 (주소에서 되살릴 때)
async function pickRegion(region, seq) {
    const input = $('region-input');
    L.region = { code: region[0], label: regionLabel(region) };
    input.value = L.region.label;
    input.classList.add('is-picked');
    regionMatches = [];
    renderRegionList();
    Object.assign(L, { complexes: [], seq: seq || '', data: null, loading: true, addMsg: '' });
    $('complex-filter').value = '';
    $('search-msg').textContent = '';
    setFindHash();
    renderComplexSelect();
    renderLookup();
    const code = L.region.code;
    try {
        const data = await getLookup({ lawd_cd: code });
        if (!L.region || L.region.code !== code) return;   // 그 사이 다른 지역을 고름
        L.complexes = data.results;
        if (!L.complexes.length) $('search-msg').textContent = '이 지역에서 최근 3년 동안 거래된 아파트가 없습니다.';
    } catch (err) {
        if (!L.region || L.region.code !== code) return;
        $('search-msg').textContent = err.message;
        L.seq = '';
        setFindHash();
    }
    L.loading = false;
    renderComplexSelect();
    if (L.seq) pickComplex(L.seq);
    else renderLookup();
}
function renderComplexSelect() {
    const q = squash($('complex-filter').value);
    const shown = L.complexes.filter(c => !q || squash(c.name + c.umd).includes(q));
    const select = $('complex-select');
    select.disabled = !L.complexes.length;
    $('complex-filter').hidden = !L.complexes.length;
    const first = L.loading && !L.complexes.length ? '단지 목록을 불러오는 중…'
        : L.complexes.length ? `단지 고르기 (${shown.length}곳)` : L.region ? '단지 없음' : '단지 고르기';
    select.innerHTML = `<option value="">${first}</option>`
        + shown.map(c => `<option value="${esc(c.apt_seq)}" ${L.seq === c.apt_seq ? 'selected' : ''}>${esc(c.name)} · ${esc(c.umd)} (3년 ${c.count}건)</option>`).join('');
    // 거른 결과가 하나뿐이면 바로 고름
    if (q && shown.length === 1 && L.seq !== shown[0].apt_seq) {
        select.value = shown[0].apt_seq;
        pickComplex(shown[0].apt_seq);
    }
}
async function pickComplex(seq) {
    Object.assign(L, { seq, data: null, showAll: false, addMsg: '', loading: !!seq });
    setFindHash();
    renderLookup();
    if (!seq) return;
    const code = L.region.code;
    try {
        const data = await getLookup({ lawd_cd: code, apt_seq: seq });
        if (L.seq !== seq || !L.region || L.region.code !== code) return;
        L.data = data;
        // 거래가 가장 많은 면적으로 시작하고, 추가할 면적도 그 면적으로 (이미 관심 단지면 고르지 않음)
        const top = data.areas.reduce((best, a) => (!best || a.count > best.count ? a : best), null);
        L.area = top ? top.area : null;
        followArea();
        $('search-msg').textContent = '';
    } catch (err) {
        if (L.seq !== seq) return;
        $('search-msg').textContent = err.message;
    }
    L.loading = false;
    renderLookup();
}
function closeLookup() {
    Object.assign(L, { seq: '', data: null, addMsg: '', loading: false });
    $('complex-select').value = '';
    setFindHash();
    renderLookup();
}
// 주소(#find-지역-단지)에서 되살림: 이미 같은 것을 보고 있으면 그대로
function restoreLookup(code, seq) {
    if (L.region && L.region.code === code && (L.complexes.length || L.loading)) {
        if (L.seq !== seq) { $('complex-select').value = seq; pickComplex(seq); }
        return;
    }
    pickRegion(APT_REGIONS.find(r => r[0] === code) || [code, '지역 코드', code], seq);
}
function lookupTrades() {
    return L.data ? L.data.trades.filter(t => L.area == null || Math.round(t.area) === L.area) : [];
}
// 이 단지를 이미 관심 단지로 등록했는지 (면적마다 하나씩 등록할 수 있음)
function lookupWatches() {
    return view.data && L.region ? view.data.watches.filter(w => w.lawd_cd === L.region.code && w.apt_seq === L.seq) : [];
}
// 추가할 수 있는 면적: '' = 모든 면적, '84' 등 (이미 등록한 면적은 뺌)
function addOptions() {
    const taken = new Set(lookupWatches().map(w => w.area == null ? '' : String(w.area)));
    return ['', ...L.data.areas.map(a => String(a.area))].filter(a => !taken.has(a));
}
function followArea() {
    const want = L.area == null ? '' : String(L.area);
    L.addArea = addOptions().includes(want) ? want : null;
}
const addLabel = a => (a === '' ? '모든 면적' : a + '㎡');
function addBarHtml() {
    const watches = lookupWatches(), options = addOptions();
    const head = watches.length
        ? `<div class="add-head">✓ ${watches.map(w => areaLabel(w.area)).join(', ')}로 관심 단지에 있어요</div>
           <a class="btn-ghost" href="#w-${watches[0].id}">관심 단지 상세로 가기 ›</a>
           ${options.length ? '<p class="hint">다른 면적으로 하나 더 추가할 수 있습니다.</p>' : ''}`
        : '<div class="add-head">＋ 관심 단지로 추가</div>';
    if (!options.length) return `<div class="addbar is-done">${head}</div>`;
    const action = L.addArea == null ? '<p class="hint">추가할 면적을 골라 주세요.</p>'
        : token() ? `<button type="button" class="btn-add" data-addnow>${addLabel(L.addArea)}로 관심 단지에 추가</button>`
        : `<form class="row-form add-login" data-addlogin>
               <input type="password" id="add-pwd" autocomplete="current-password" placeholder="관리자 암호" aria-label="관리자 암호">
               <button type="submit" class="btn-add">로그인하고 추가</button></form>
           <p class="hint">추가·삭제만 관리자 암호가 필요합니다. 찾아보기는 누구나 됩니다.</p>`;
    return `<div class="addbar${watches.length ? ' is-done' : ''}">${head}
        <div class="chips" role="group" aria-label="추가할 면적">${options.map(a => `
            <button type="button" class="chip" data-addarea="${a}" aria-pressed="${a === L.addArea}">${addLabel(a)}</button>`).join('')}</div>
        ${action}${L.addMsg ? `<p class="form-msg" role="alert">${esc(L.addMsg)}</p>` : ''}</div>`;
}
function renderLookup() {
    const el = $('lookup-view');
    if (!L.region || (!L.seq && !L.loading)) { el.innerHTML = ''; return; }
    if (L.loading) {
        el.innerHTML = `<div class="lookup-loading" aria-busy="true"><div class="skeleton is-line"></div><div class="skeleton is-line is-short"></div>
            <p class="hint">${L.complexes.length ? '그 단지의 거래를 꺼내는 중입니다.'
                : '이 지역의 3년 거래를 받는 중입니다. 처음 고른 지역은 10~20초 걸리고, 한 번 받은 지역은 하루 동안 바로 열립니다.'}</p></div>`;
        return;
    }
    if (!L.data) { el.innerHTML = ''; return; }
    const d = L.data, trades = lookupTrades(), valid = trades.filter(t => !t.canceled);
    el.innerHTML = `
        <div class="lookup-head"><b class="lookup-name">${esc(d.name)}</b><span class="lookup-tag">찾아본 단지</span>
            <button type="button" class="btn-text lookup-close" data-close>✕ 닫기</button></div>
        <div class="chips lookup-areas" role="group" aria-label="전용면적">${areaChipsHtml(d, L.area, 'data-larea')}</div>
        ${valid.length ? headlineHtml(d, valid) + `
            <div class="chart lookup-chart" id="lookup-chart"></div>
            <div class="chart-legend"><span><i></i>거래 한 건</span><span><i class="is-latest"></i>가장 최근 거래</span><span><i class="is-line"></i>월 평균</span></div>`
            : '<div class="empty">이 면적은 최근 3년 동안 거래가 없습니다.</div>'}
        ${trades.length ? `<div class="lookup-table">${tradeTableHtml(L.showAll ? trades : trades.slice(0, LOOKUP_ROWS))}</div>
            ${trades.length > LOOKUP_ROWS ? `<button type="button" class="more-btn" data-showall>${L.showAll ? '접기' : `거래 ${trades.length}건 모두 보기`}</button>` : ''}` : ''}
        ${addBarHtml()}`;
    if (valid.length) drawChart($('lookup-chart'), trades, 0);
}
async function addLookup() {
    const d = L.data;
    const data = await postApt({ action: 'add', lawd_cd: L.region.code, apt_seq: L.seq, name: d.name, umd: d.umd || '',
                                 area: L.addArea === '' ? null : Number(L.addArea) });
    if (!data.success) { L.addMsg = data.message || '추가하지 못했습니다.'; renderLookup(); return; }
    // 추가하면 찾아보기를 닫고, 관심 단지 목록에서 새 줄을 잠깐 표시
    closeLookup();
    await load();
    const row = document.querySelector(`#list-view [data-watch="${data.id}"]`);
    if (row) {
        row.classList.add('is-added');
        row.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
        setTimeout(() => row.classList.remove('is-added'), 2500);
    }
    setTimeout(load, 8000);   // 지난 거래를 받아 온 뒤 다시
}
$('lookup-view').addEventListener('click', async e => {
    const chip = e.target.closest('[data-larea]');
    const addChip = e.target.closest('[data-addarea]');
    const addNow = e.target.closest('[data-addnow]');
    if (e.target.closest('[data-close]')) closeLookup();
    else if (chip) { L.area = chip.dataset.larea === '' ? null : Number(chip.dataset.larea); followArea(); renderLookup(); }
    else if (addChip) { L.addArea = addChip.dataset.addarea; L.addMsg = ''; renderLookup(); }
    else if (e.target.closest('[data-showall]')) { L.showAll = !L.showAll; renderLookup(); }
    else if (addNow) { addNow.disabled = true; await addLookup(); }
});
$('lookup-view').addEventListener('submit', async e => {
    if (!e.target.matches('[data-addlogin]')) return;
    e.preventDefault();
    e.target.querySelector('button').disabled = true;
    try {
        await login($('add-pwd').value);
    } catch (err) {
        L.addMsg = err.message || '로그인하지 못했습니다.';
        renderLookup();
        return;
    }
    await addLookup();
});
$('region-input').addEventListener('input', e => {
    e.target.classList.remove('is-picked');
    Object.assign(L, { region: null, complexes: [], seq: '', data: null, loading: false, addMsg: '' });
    $('search-msg').textContent = '';
    setFindHash();
    renderComplexSelect();
    renderLookup();
    regionMatches = matchRegions(e.target.value);
    regionActive = regionMatches.length ? 0 : -1;
    renderRegionList();
});
$('region-input').addEventListener('focus', e => {
    if (!e.target.classList.contains('is-picked')) { regionMatches = matchRegions(e.target.value); renderRegionList(); }
    else e.target.select();
});
$('region-input').addEventListener('keydown', e => {
    if (e.key === 'Escape') { closeRegionList(); return; }
    if (!regionMatches.length) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        regionActive = (regionActive + (e.key === 'ArrowDown' ? 1 : -1) + regionMatches.length) % regionMatches.length;
        renderRegionList();
        $('region-list').querySelector('.is-active')?.scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'Enter') {
        e.preventDefault();
        pickRegion(regionMatches[Math.max(0, regionActive)]);
    } else if (e.key === 'Escape') {
        closeRegionList();
    }
});
// 목록을 누르는 동안 입력칸이 포커스를 잃어 목록이 먼저 닫히지 않게 mousedown에서 고름
$('region-list').addEventListener('mousedown', e => {
    const opt = e.target.closest('[data-region]');
    if (!opt) return;
    e.preventDefault();
    pickRegion(regionMatches[Number(opt.dataset.region)]);
});
function closeRegionList() {
    $('region-list').hidden = true;
    $('region-input').setAttribute('aria-expanded', 'false');
    document.querySelector('.apt').classList.remove('is-picking');
}
$('region-input').addEventListener('blur', () => setTimeout(closeRegionList, 150));
$('complex-filter').addEventListener('input', renderComplexSelect);
$('complex-select').addEventListener('change', e => pickComplex(e.target.value));
$('manage-view').addEventListener('click', async e => {
    const del = e.target.closest('[data-delete]');
    if (del) {
        if (!window.confirm(`'${del.dataset.name}'을(를) 삭제할까요? 모아 둔 거래도 함께 지워집니다.`)) return;
        const data = await postApt({ action: 'delete', id: Number(del.dataset.delete) });
        if (!data.success && data.message) window.alert(data.message);
        await load();
    }
});
$('manage-view').addEventListener('change', async e => {
    if (!e.target.dataset.alert) return;
    const data = await postApt({ action: 'alert', id: Number(e.target.dataset.alert), enabled: e.target.checked });
    if (!data.success) e.target.checked = !e.target.checked;
});
window.addEventListener('hashchange', route);
let resizeTimer = null;
window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
        if (view.detail && $('chart')) drawChart($('chart'), detailTrades(), view.months);
        else if ($('lookup-chart')) drawChart($('lookup-chart'), lookupTrades(), 0);
    }, 150);
});

load().then(route);
