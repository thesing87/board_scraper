// 주유비 (/fuel/, 서버 fuel.py): 지도와 싼 순위, 자주 가는 곳, 변동 기록. 로그인 쿠키(관리자 기기는 로그인 키 admin_token)로 /api/fuel을 부름.
// 첫 화면, #h{id} 변동 기록, #add 등록 창. 주소의 # 뒤로 나눠 뒤로 가기로 닫힘
'use strict';

const $ = id => document.getElementById(id);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = n => Number(n).toLocaleString('ko-KR');
const wonHtml = n => `${num(n)}<i>원</i>`;
const distText = m => m == null ? '' : m < 1000 ? `${m}m` : `${(m / 1000).toFixed(1)}km`;
const km = m => `${m / 1000}km`;
const SHORT = { B034: '고급' };
const RANGES = { 7: ['1주', '한 주'], 30: ['1달', '한 달'], 90: ['3달', '석 달'], 365: ['1년', '일 년'] };
const FIRST = 5;                    // 순위·바뀐 날을 처음에 보이는 줄 수
const STALE_MS = 10 * 60 * 1000;    // 이만큼 지나 다시 보면 새로 받음
const st = { home: null, prod: 'B027', pick: null, look: null, sort: 'price', open: '', all: false, at: 0, seq: 0, hist: null, histSeq: 0, range: 30, logAll: false, steps: 0 };
let map = null, addMap = null;

const store = (key, value) => {
    try {
        if (value === undefined) return JSON.parse(localStorage.getItem(key) || 'null');
        localStorage.setItem(key, JSON.stringify(value));
    } catch (e) { /* 저장 불가 */ }
    return null;
};

async function api(action, body = {}) {
    let token = '';
    try { token = localStorage.getItem('admin_token') || ''; } catch (e) { /* 읽을 수 없음 */ }
    let res;
    try {
        res = await fetch('/api/fuel', { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
                                         body: JSON.stringify({ action, ...body, password: token }) });
    } catch (e) { throw new Error('인터넷 연결을 확인해 주세요.'); }
    const data = await res.json().catch(() => null);
    if (res.status === 401 || res.status === 403) {
        showLogin(res.status === 403);
        throw new Error(res.status === 403 ? '주유비 기능이 꺼져 있어요.' : '로그인이 필요해요.');
    }
    if (!res.ok || !data || !data.success) throw new Error((data && data.message || '처리하지 못했어요.').replace(/^❌\s*/, ''));
    return data;
}

function showLogin(denied) {
    $('need-login-title').textContent = denied ? '주유비 기능이 꺼져 있어요' : '로그인이 필요해요';
    $('need-login-text').textContent = denied ? "관리자에게 '주유비' 기능을 켜 달라고 해 주세요." : '처음이면 로그인 창에서 회원가입을 해 주세요.';
    $('need-login-link').textContent = denied ? '대시보드로' : '아이디로 로그인';
    $('need-login-link').href = denied ? '/' : '/board/?next=/fuel/';
    $('need-login').hidden = false;
    $('home').hidden = $('hist').hidden = true;
    if ($('add').open) $('add').close();
}

function say(id, text, bad = true) {
    $(id).textContent = text || '';
    $(id).classList.toggle('is-error', !!text && bad);
}

const press = (box, test) => box.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', test(b)));
const spotOf = id => st.home && st.home.spots.find(s => s.id === id);
const oil = () => (st.home && st.home.prods[st.prod]) || '';
const mapLink = s => `https://map.kakao.com/link/to/${encodeURIComponent(String(s.name).replace(/[,/]/g, ' '))},${s.lat},${s.lon}`;

// ==========================================
// 첫 화면
// ==========================================
function setHome(data) {
    st.home = data;
    st.prod = data.prod;
    st.at = Date.now();
    $('need-login').hidden = true;
    $('need-key').hidden = data.configured;
    renderHome();
    route();
}

async function loadHome(prod) {
    const data = await api('home', prod ? { prod } : {});
    setHome(data);
    if (!data.configured) return;
    const saved = store('fuel_pick');
    if (!st.pick || (st.pick.spot && !spotOf(st.pick.spot))) {
        st.pick = saved && (saved.sigun || spotOf(saved.spot)) ? saved : data.spots.length ? { spot: data.spots[0].id } : null;
    }
    await look();
}

function renderHome() {
    const h = st.home;
    $('prods').innerHTML = Object.entries(h.prods).map(([k, v]) => `<button type="button" data-prod="${k}">${esc(SHORT[k] || v)}</button>`).join('');
    press($('prods'), b => b.dataset.prod === st.prod);
    renderChips();
    $('spots').innerHTML = h.spots.length ? h.spots.map(spotHtml).join('')
        : '<p class="empty">집이나 회사 둘레, 단골 주유소를 등록하면 여기에서 값과 변동을 바로 볼 수 있어요.</p>';
    $('add-open').hidden = h.spots.length >= h.max;
    $('no-phone').hidden = !!h.channel || !h.spots.some(s => s.alert);
}

function renderChips() {
    const p = st.pick || {}, region = store('fuel_region');
    const chip = (on, data, text) => `<button type="button" class="chip" ${data} aria-pressed="${!!on}">${esc(text)}</button>`;
    $('chips').innerHTML = st.home.spots.map(s => chip(p.spot === s.id, `data-spot="${s.id}"`, `${s.icon} ${s.name}`)).join('')
        + chip(p.here, 'data-here="1"', '📍 지금 여기') + chip(p.sigun || p.region, 'data-region="1"', `${region ? region.name : '지역'} 전체 ▾`);
    $('region').hidden = !(p.sigun || p.region);
    // 고른 칸이 보이게 줄을 옆으로 밀어 둠
    const box = $('chips'), on = box.querySelector('[aria-pressed=true]');
    if (on) box.scrollLeft = Math.max(0, Math.min(on.offsetLeft - box.offsetLeft - 16, Math.max(box.scrollLeft, on.offsetLeft - box.offsetLeft + on.offsetWidth + 16 - box.clientWidth)));
}

function diffHtml(s) {
    if (s.diff == null) return '<div class="d same">오늘부터 기록</div>';
    const than = Math.round((new Date().setHours(0, 0, 0, 0) - toDay(s.diff_day)) / DAY) === 1 ? '어제' : md(s.diff_day);
    return s.diff ? `<div class="d ${s.diff < 0 ? 'down' : 'up'}" title="${than}보다">${s.diff < 0 ? '▼' : '▲'} ${num(Math.abs(s.diff))}</div>` : `<div class="d same">${than}와 같음</div>`;
}

function spark(values) {
    if (values.length < 2) return '<span class="gap"></span>';
    const lo = Math.min(...values), hi = Math.max(...values), n = values.length - 1;
    const p = values.map((v, i) => [3 + 50 * i / n, hi === lo ? 15 : 25 - 20 * (v - lo) / (hi - lo)]);
    return `<svg viewBox="0 0 58 30" aria-hidden="true"><path d="M${p.map(a => a.map(v => v.toFixed(1)).join(' ')).join('L')}" fill="none" style="stroke:var(--avg-line)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
        <circle cx="${p[n][0]}" cy="${p[n][1]}" r="3.6" style="fill:var(--fuel);stroke:var(--surface)" stroke-width="1.2"/></svg>`;
}

function spotHtml(s) {
    const small = s.kind === 'place' ? km(s.radius) : '단골', bell = s.alert ? ' 🔔' : '';
    const head = `<span class="ic" aria-hidden="true">${esc(s.icon)}</span><div class="t">${esc(s.name)}<small>${small}${bell}</small></div>`;
    if (!s.price) return `<button type="button" class="spot off" data-spot="${s.id}">${head}<div class="s">${esc(s.error)}</div></button>`;
    const sub = s.kind === 'place' ? [s.station, distText(s.dist)].filter(Boolean).join(' · ') : shortAddr(s.addr || '');
    return `<button type="button" class="spot" data-spot="${s.id}">${head}${spark(s.spark)}<div class="won">${wonHtml(s.price)}</div><div class="s">${esc(sub)}</div>${diffHtml(s)}</button>`;
}

// ---- 지도와 순위
async function look() {
    const p = st.pick, seq = ++st.seq;
    renderChips();
    if (!p || p.region) {
        st.look = null;
        $('map').hidden = $('avg').hidden = $('sort').hidden = $('more').hidden = true;
        $('stations').innerHTML = '';
        $('look-title').textContent = '주유소 찾기';
        say('look-msg', p ? '시·도와 시·군·구를 골라 주세요.' : '위에서 지금 여기나 지역을 고르거나, 자주 가는 곳을 등록해 주세요.', false);
        if (p) loadRegions();
        return;
    }
    if (p.sigun) loadRegions();
    say('look-msg', '받는 중…', false);
    try {
        const body = p.spot ? { spot: p.spot } : p.sigun ? { sigun: p.sigun } : { lat: p.lat, lon: p.lon, radius: 3000 };
        const data = await api('look', { prod: st.prod, ...body });
        if (seq !== st.seq) return;
        st.look = data;
        st.open = '';
        st.all = false;
        if (!data.center) st.sort = 'price';
        say('look-msg', data.empty, false);
        renderLook(true);
        if (!p.here) store('fuel_pick', p);
    } catch (e) {
        if (seq === st.seq) say('look-msg', e.message);
    }
}

function lookTitle() {
    const p = st.pick, s = p.spot && spotOf(p.spot), region = store('fuel_region');
    if (s) return s.kind === 'place' ? `${s.name} 둘레 ${km(s.radius)}` : `${s.name} 둘레 ${km(st.look.radius)}`;
    return p.sigun ? `${region ? region.name : '지역'} 전체` : `지금 여기 둘레 ${km(st.look.radius)}`;
}

const sorted = () => [...st.look.stations].sort((a, b) => st.sort === 'dist' ? a.dist - b.dist : a.price - b.price || (a.dist || 0) - (b.dist || 0));

function renderLook(refit) {
    const l = st.look, p = st.pick, list = sorted(), cheapest = l.stations.length ? l.stations[0].price : 0;
    $('look-title').textContent = lookTitle();
    $('sort').hidden = !l.center || list.length < 2;
    press($('sort'), b => b.dataset.sort === st.sort);
    $('avg').hidden = !l.avg;
    if (l.avg) {
        $('avg-name').textContent = `${l.avg.name} 평균`;
        $('avg-price').textContent = `${num(l.avg.price)}원`;
    }
    const at = list.findIndex(s => s.id === st.open), shown = st.all ? list : list.slice(0, Math.max(FIRST, at + 1));
    $('stations').innerHTML = shown.map((s, i) => stationHtml(s, i, s.price === cheapest)).join('');
    $('more').hidden = shown.length >= list.length;
    $('more').textContent = `${list.length}곳 모두 보기`;
    $('src').textContent = `유가 정보: 한국석유공사 오피넷 · ${clock(l.at)}에 받음`;
    // 지도
    $('map').hidden = false;
    if (!map) map = new FuelMap($('map'), { onTap: id => choose(id, true) });
    const s = p.spot && spotOf(p.spot), favs = new Set(st.home.spots.map(x => x.uni_id).filter(Boolean));
    // 단골 주유소를 볼 때는 가운데가 그 주유소라 자리 표시 대신 값(★)이 보이게
    map.setCircle(l.center, l.radius, s ? (s.kind === 'place' ? s.icon : undefined) : p.here ? '' : undefined);
    map.setPins([...l.stations].map((x, i) => ({
        id: x.id, lat: x.lat, lon: x.lon, text: (favs.has(x.id) ? '★ ' : '') + num(x.price), cls: (x.price === cheapest && i < 3 ? 'best' : '') + (favs.has(x.id) ? ' fav' : ''),
        label: `${x.name} ${num(x.price)}원` })), st.open);
    if (refit) l.center ? map.show(...l.center, l.radius) : map.showAll(l.stations);
    renderCard();
}

const clock = at => {
    const d = new Date(at * 1000), t = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
    return d.toDateString() === new Date().toDateString() ? t : `${d.getMonth() + 1}/${d.getDate()} ${t}`;
};

function stationHtml(s, i, best) {
    const gap = st.look.avg ? st.look.avg.price - s.price : 0, open = st.open ? s.id === st.open : i === 0;
    const parts = [s.addr && esc(shortAddr(s.addr)), distText(s.dist), gap > 0 ? `<span class="save">평균보다 ${num(gap)}원 싸요</span>` : gap < 0 ? `평균보다 ${num(-gap)}원 비싸요` : ''].filter(Boolean);
    const fav = st.home.spots.some(x => x.uni_id === s.id);
    return `<div class="st${best ? ' best' : ''}" data-id="${esc(s.id)}"><span class="no">${i + 1}</span>
        <div class="t"><button type="button" class="open" aria-expanded="${open}">${esc(s.name)}</button>${s.brand ? `<span class="brand">${esc(s.brand)}</span>` : ''}</div><div class="won">${wonHtml(s.price)}</div>
        <div class="s">${parts.join(' · ')}</div>${open ? `<div class="acts">${s.lat ? `<a class="b go" href="${esc(mapLink(s))}" target="_blank" rel="noopener noreferrer">길찾기</a>` : ''}
        <button type="button" class="b" data-fav ${fav ? 'disabled' : ''}>${fav ? '★ 자주 가는 곳' : '☆ 자주 가는 곳'}</button>${s.tel ? `<a class="b" href="tel:${esc(s.tel.replace(/[^\d+]/g, ''))}">전화</a>` : ''}</div>` : ''}</div>`;
}

// '경기 수원시 영통구 예시로 101 (매탄동)' → '예시로 101': 지역은 제목에 있음
const shortAddr = a => a.replace(/\s*\(.*\)\s*$/, '').replace(/^\S+\s+(\S+[시군구]\s+){1,2}/, '');

function renderCard() {
    const old = $('map').querySelector('.card');
    if (old) old.remove();
    const s = st.open && st.look && st.look.stations.find(x => x.id === st.open);
    if (!s || !st.fromMap) return;
    const card = document.createElement('div');
    card.className = 'card';
    card.innerHTML = `<div class="t">${esc(s.name)}</div><div class="s">${[s.brand, distText(s.dist), s.addr && shortAddr(s.addr)].filter(Boolean).map(esc).join(' · ')}</div>
        <div class="won">${wonHtml(s.price)}</div>${s.lat ? `<a class="b go" href="${esc(mapLink(s))}" target="_blank" rel="noopener noreferrer">길찾기</a>` : ''}`;
    $('map').append(card);
}

// 지도나 순위에서 주유소를 고름 (지도의 빈 곳을 누르면 풂)
async function choose(id, fromMap) {
    st.open = id || '';
    st.fromMap = fromMap;
    renderLook(false);
    const s = st.look.stations.find(x => x.id === id);
    if (!s || (s.addr && s.tel) || s.asked) return;
    s.asked = true;
    try {
        const d = (await api('station', { id })).station;
        for (const k of ['addr', 'tel', 'brand']) s[k] = s[k] || d[k];
        if (st.look.stations.includes(s)) renderLook(false);
    } catch (e) { /* 주소 없이 보임 */ }
}

// ---- 지역 고르기
async function loadRegions() {
    const now = store('fuel_region') || {};
    try {
        if (!$('sido').options.length) options($('sido'), (await api('areas')).areas, '시·도');
        if (now.sido && $('sido').value !== now.sido) $('sido').value = now.sido;
        await loadSigun(now.sigun);
    } catch (e) { say('look-msg', e.message); }
}
function options(box, list, first) {
    box.innerHTML = `<option value="">${first}</option>` + list.map(a => `<option value="${esc(a.code)}">${esc(a.name)}</option>`).join('');
}
async function loadSigun(sigun) {
    const sido = $('sido').value, box = $('sigun');
    if (box.dataset.sido !== sido) {
        box.dataset.sido = sido;
        options(box, sido ? (await api('areas', { sido })).areas : [], '시·군·구');
    }
    if (sigun && [...box.options].some(o => o.value === sigun)) box.value = sigun;
}

function here() {
    if (!navigator.geolocation || !isSecureContext) return Promise.reject(new Error('이 주소에서는 위치를 쓸 수 없어요. https 주소로 열어 주세요.'));
    return new Promise((ok, no) => navigator.geolocation.getCurrentPosition(p => ok({ lat: p.coords.latitude, lon: p.coords.longitude }),
        e => no(new Error(e.code === 1 ? '위치를 쓰게 허락해 주세요.' : '지금 위치를 알아내지 못했어요. 잠시 뒤 다시 해 주세요.')),
        { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 }));
}

// ==========================================
// 변동 기록
// ==========================================
const DAY = 86400000;
const toDay = s => new Date(`${s}T00:00:00`);
const md = s => { const d = toDay(s); return `${d.getMonth() + 1}/${d.getDate()}`; };

async function showHist(id) {
    const s = spotOf(id);
    if (!s) { location.replace('#'); return; }
    $('home').hidden = true;
    $('hist').hidden = false;
    $('hist-name').textContent = `${s.name}${s.kind === 'place' ? ` 둘레 ${km(s.radius)}` : ''} · ${oil()}`;
    $('set-form').dataset.id = id;
    $('set-name').value = s.name;
    $('set-alert').checked = !!s.alert;
    $('set-prod').textContent = `${st.home.prods[s.alert ? s.alert_prod : st.prod]}가`;
    $('set-form').dataset.prod = s.alert ? s.alert_prod : st.prod;
    $('set-target').value = s.target || suggest(s.price);
    $('set-target-row').hidden = !s.alert;
    say('set-msg', '');
    st.logAll = false;
    window.scrollTo(0, 0);
    await loadHist(id);
}
const suggest = price => price ? Math.floor((price - 1) / 10) * 10 : '';

async function loadHist(id) {
    $('ranges').innerHTML = Object.entries(RANGES).map(([k, v]) => `<button type="button" data-range="${k}">${v[0]}</button>`).join('');
    press($('ranges'), b => +b.dataset.range === st.range);
    const seq = ++st.histSeq;
    try {
        const h = await api('history', { spot: id, prod: st.prod, days: st.range });
        if (seq !== st.histSeq) return;
        st.hist = h;
        renderHist(spotOf(id));
    } catch (e) {
        if (seq === st.histSeq) $('chart').innerHTML = `<p class="empty">${esc(e.message)}</p>`;
    }
}

function renderHist(s) {
    const h = st.hist, pts = h.points, last = pts[pts.length - 1], word = RANGES[h.days][1], short = !h.first || h.first > h.since;
    $('hist-price').innerHTML = last ? wonHtml(last.price) : '';
    $('ins').hidden = $('since').hidden = true;
    if (!last) {
        $('hist-diff').innerHTML = $('leg').innerHTML = $('log').innerHTML = '';
        $('chart').innerHTML = `<p class="empty">${esc((s && s.error) || '아직 기록이 없어요.')}</p>`;
        $('log-more').hidden = true;
        return;
    }
    const d = last.price - pts[0].price;
    $('hist-diff').innerHTML = pts.length < 2 ? '' : `${short ? `${md(pts[0].day)}보다` : `${word} 전보다`}<b class="${d < 0 ? 'down' : d ? 'up' : 'same'}">${d ? `${d < 0 ? '▼' : '▲'} ${num(Math.abs(d))}원` : '같아요'}</b>`;
    $('leg').innerHTML = `<span><i style="background:var(--fuel)"></i>${esc(s.kind === 'place' ? `${s.name} 둘레 최저가` : s.name)}</span>`
        + (h.avg.length ? `<span><i style="background:var(--avg-line)"></i>${esc(h.avg_name || '지역')} 평균</span>` : '');
    drawChart();
    // 한 줄 요약
    const low = pts.reduce((a, p) => p.price <= a.price ? p : a), changed = pts.some(p => p.price !== last.price);
    if (changed) {
        const now = low.price === last.price, span = short ? '기록한 동안' : `${word} 동안`;
        $('ins').hidden = false;
        $('ins').classList.toggle('plain', !now);
        $('ins').textContent = now ? (short ? '지금이 기록한 뒤로 가장 싸요' : `지금이 ${word} 중 가장 싸요`) : `${span} 가장 쌌던 날은 ${md(low.day)}, ${num(low.price)}원이에요`;
    }
    if (short) {
        $('since').hidden = false;
        $('since').textContent = `${md(h.first || h.today)}부터 날마다 기록하고 있어요. 그 전의 값은 받을 수 없어요.`;
    }
    renderLog();
}

function renderLog() {
    const pts = st.hist.points, rows = [];
    for (let i = 1; i < pts.length; i++) {
        if (pts[i].price !== pts[i - 1].price || pts[i].name !== pts[i - 1].name) rows.unshift({ ...pts[i], d: pts[i].price - pts[i - 1].price });
    }
    const shown = st.logAll ? rows : rows.slice(0, FIRST);
    $('log').innerHTML = shown.map(r => `<div class="log"><span>${md(r.day)}</span><div>${esc(r.name)}</div>
        <div class="d ${r.d < 0 ? 'down' : r.d ? 'up' : 'same'}">${r.d ? `${r.d < 0 ? '▼' : '▲'} ${num(Math.abs(r.d))}` : '같음'}</div><b>${num(r.price)}원</b></div>`).join('')
        || '<p class="empty">아직 바뀐 날이 없어요.</p>';
    $('log-more').hidden = shown.length >= rows.length;
}

function drawChart() {
    const h = st.hist, box = $('chart'), W = Math.max(260, box.clientWidth), H = 200, L = 40, R = 14, T = 14, B = 24;
    // 기록이 기간보다 짧으면 기록이 시작된 날부터
    const from = toDay([h.points[0].day, ...h.avg.slice(0, 1).map(p => p.day)].sort()[0]), days = Math.round((toDay(h.today) - from) / DAY);
    if (days < 1) {
        st.chart = null;
        box.innerHTML = '<p class="empty">오늘부터 날마다 기록해요. 내일부터 선이 그려져요.</p>';
        return;
    }
    const all = [...h.points, ...h.avg].map(p => p.price), hi0 = Math.max(...all), lo0 = Math.min(...all), pad = Math.max(8, (hi0 - lo0) * .18);
    const step = [5, 10, 20, 25, 50, 100, 200, 500].find(s => (hi0 - lo0 + 2 * pad) / s <= 4.2) || 1000;
    const lo = Math.floor((lo0 - pad) / step) * step, hi = Math.ceil((hi0 + pad * .4) / step) * step;
    const x = i => L + (W - L - R) * i / days, y = v => T + (H - T - B) * (hi - v) / (hi - lo);
    const idx = s => Math.max(0, Math.round((toDay(s) - from) / DAY));
    // 바뀐 날에만 층이 지는 선. 오늘까지 이어 그음
    const line = pts => `M${x(idx(pts[0].day)).toFixed(1)} ${y(pts[0].price).toFixed(1)}` + pts.slice(1).map(p => `H${x(idx(p.day)).toFixed(1)}V${y(p.price).toFixed(1)}`).join('') + `H${x(days).toFixed(1)}`;
    const ticks = [];
    for (let v = lo; v <= hi; v += step) ticks.push(v);
    const n = Math.min(4, days + 1), marks = Array.from({ length: n }, (_, k) => Math.round(days * k / Math.max(1, n - 1)));
    const at = i => { const d = new Date(from); d.setDate(d.getDate() + i); return d; };
    const stroke = 'fill="none" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"';
    const end = (p, r, color) => `<circle cx="${x(days)}" cy="${y(p.price)}" r="${r}" style="fill:${color};stroke:var(--surface)" stroke-width="2"/>`;
    const last = h.points[h.points.length - 1], mean = h.avg[h.avg.length - 1];
    const under = (p, gap) => { const v = y(p.price) + gap; return v > H - B - 2 ? y(p.price) - 10 : v; };
    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(`${md(h.since)}부터 오늘까지의 값. 지금 ${num(last.price)}원`)}">`
        + ticks.map(v => `<path d="M${L} ${y(v)}H${W - R}" style="stroke:var(--grid)"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${num(v)}</text>`).join('')
        + marks.map((i, k) => `<text x="${x(i)}" y="${H - 6}" text-anchor="${k === 0 ? 'start' : k === n - 1 ? 'end' : 'middle'}">${at(i).getMonth() + 1}/${at(i).getDate()}</text>`).join('');
    if (mean) svg += `<path d="${line(h.avg)}" ${stroke} style="stroke:var(--avg-line)"/>`;
    svg += `<path d="${line(h.points)}" ${stroke} style="stroke:var(--fuel)"/>`;
    // 두 값이 가까우면 평균의 숫자는 위로
    if (mean) svg += end(mean, 4, 'var(--avg-line)') + `<text x="${W - R}" y="${mean.price > last.price && y(last.price) - y(mean.price) < 44 ? y(mean.price) - 9 : under(mean, 19)}" text-anchor="end">평균 ${num(mean.price)}</text>`;
    svg += end(last, 5, 'var(--fuel)') + `<text class="v" x="${W - R + 6}" y="${mean && mean.price <= last.price ? y(last.price) - 11 : under(last, 21)}" text-anchor="end">${num(last.price)}</text>`;
    svg += `<g id="cross" display="none"><path id="cross-line" d="M0 ${T}V${H - B}" style="stroke:var(--faint)"/><circle id="cross-dot" r="4.5" style="fill:var(--fuel);stroke:var(--surface)" stroke-width="2"/></g></svg>`;
    box.innerHTML = svg + '<div class="tip" id="tip" hidden></div>';
    const on = (pts, i) => { let got = null; for (const p of pts) if (idx(p.day) <= i) got = p; return got; };
    st.chart = { W, L, R, days, x, y, at: i => at(i), low: i => on(h.points, i), avg: i => on(h.avg, i) };
}

function cross(e) {
    const c = st.chart, svg = $('chart').querySelector('svg');
    if (!c || !svg) return;
    const box = svg.getBoundingClientRect(), k = c.W / box.width;
    const i = Math.max(0, Math.min(c.days, Math.round(((e.clientX - box.left) * k - c.L) / (c.W - c.L - c.R) * c.days))), p = c.low(i), m = c.avg(i);
    if (!p) return;
    $('cross').setAttribute('display', '');
    $('cross-line').setAttribute('transform', `translate(${c.x(i)} 0)`);
    $('cross-dot').setAttribute('cx', c.x(i));
    $('cross-dot').setAttribute('cy', c.y(p.price));
    const tip = $('tip'), d = c.at(i);
    tip.hidden = false;
    tip.innerHTML = `${d.getMonth() + 1}/${d.getDate()} · <b>${num(p.price)}원</b>${p.name ? `<br>${esc(p.name)}` : ''}${m ? `<br>평균 ${num(m.price)}원` : ''}`;
    const half = tip.offsetWidth / 2;
    tip.style.left = `${Math.max(half, Math.min(box.width - half, c.x(i) / k))}px`;
}
function uncross() {
    if ($('cross')) $('cross').setAttribute('display', 'none');
    if ($('tip')) $('tip').hidden = true;
}

// ==========================================
// 자주 가는 곳 등록 창
// ==========================================
const add = { kind: 'place', label: '집', radius: '3000', uni: null };

function openAdd() {
    const names = st.home.spots.map(s => s.name);
    Object.assign(add, { kind: 'place', label: ['집', '회사'].find(n => !names.includes(n)) || '', radius: '3000', uni: null });
    for (const id of ['add-name', 'add-q', 'add-target']) $(id).value = '';
    $('add-alert').checked = false;
    $('add-found').innerHTML = '';
    say('add-msg', '');
    if (!$('add').open) $('add').showModal();
    if (!addMap) addMap = new FuelMap($('add-map'), { center: true, onMove: aim });
    // 지금 보고 있는 지도 자리에서 시작
    const l = st.look, from = l && l.center ? { lat: l.center[0], lon: l.center[1] } : l && l.stations.length ? map.at : null;
    if (from) addMap.show(from.lat, from.lon, 3000);
    aim();
    paintAdd();
}
// 고른 둘레의 원을 가운데에 맞춰 보임. 단골 주유소는 찾을 둘레(서버 fuel.find의 5km)
const FIND_M = 5000;
const ring = () => add.kind === 'place' ? +add.radius : FIND_M;
function aim() {
    const p = addMap.at;
    addMap.setCircle([p.lat, p.lon], ring(), undefined);
}
function paintAdd() {
    document.querySelectorAll('#add .opts').forEach(box => press(box, b => b.dataset.v === add[box.dataset.name]));
    const place = add.kind === 'place';
    $('add-place').hidden = $('add-radius').hidden = !place;
    $('add-name').hidden = add.label !== '';
    $('add-find-lab').innerHTML = place ? '주유소 이름으로 위치 찾기 <small>고르면 지도가 옮겨져요</small>' : '주유소 찾기 <small>원 안(5km)에서 찾아요</small>';
    $('add-where').innerHTML = place ? '위치 <small>지도를 끌어 가운데에 맞춰 주세요</small>' : '어디쯤인가요? <small>지도를 그 근처로 옮겨 주세요</small>';
    $('add-q').placeholder = place ? '예: 가나주유소' : '이름 (비우면 모두)';
    $('add-target-row').hidden = !$('add-alert').checked;
    $('add-prod').textContent = `${oil()}가`;
    press($('add-found'), b => b.dataset.id === add.uni);
}

async function findStation() {
    const q = $('add-q').value.trim();
    say('add-msg', '');
    $('add-find').disabled = true;
    try {
        const { stations } = await api('find', { q, prod: st.prod, ...addMap.at });
        add.uni = null;
        $('add-found').innerHTML = stations.map(s => `<button type="button" data-id="${esc(s.id)}" data-lat="${s.lat ?? ''}" data-lon="${s.lon ?? ''}"><div class="t">${esc(s.name)}</div><div class="s">${[s.dist == null ? '' : distText(s.dist), esc(s.brand || ''), esc(shortAddr(s.addr || ''))].filter(Boolean).join(' · ')}</div></button>`).join('')
            || '<p class="empty">이 지도 둘레 5km에는 없어요. 지도를 그 근처로 옮겨 다시 찾아 보세요.</p>';
    } catch (e) { say('add-msg', e.message); }
    $('add-find').disabled = false;
}

async function submitAdd(e) {
    e.preventDefault();
    const alert = $('add-alert').checked, body = { kind: add.kind, prod: st.prod, alert, ...(alert ? { target: $('add-target').value } : {}) };
    if (add.kind === 'station') {
        if (!add.uni) { say('add-msg', '주유소를 찾아 하나 골라 주세요.'); return; }
        body.uni_id = add.uni;
    } else {
        const name = add.label || $('add-name').value.trim();
        if (!name) { say('add-msg', '이름을 넣어 주세요.'); $('add-name').focus(); return; }
        Object.assign(body, addMap.at, { name, icon: { 집: '🏠', 회사: '🏢' }[name] || '📍', radius: +add.radius });
    }
    const button = e.submitter || $('add-form').querySelector('[type=submit]');
    button.disabled = true;
    try {
        const data = await api('add', body);
        st.pick = { spot: data.added };
        back();
        setHome(data);
        look();
        toast('자주 가는 곳에 등록했어요');
    } catch (err) { say('add-msg', err.message); }
    button.disabled = false;
}

const toast = text => window.siteNav && window.siteNav.toast(text);

// ==========================================
// 화면 옮기기 (주소의 # 뒤)
// ==========================================
function go(hash) { st.steps++; location.hash = hash; }
function back() {
    if (st.steps > 0) { st.steps--; history.back(); }
    else location.replace('#');
}
function route() {
    if (!st.home || !$('need-login').hidden) return;
    const h = location.hash, m = /^#h(\d+)$/.exec(h), hist = m && st.home.configured;
    if (h !== '#add' && $('add').open) $('add').close();
    if (h === '#add' && st.home.configured && !$('add').open) { $('hist').hidden = true; $('home').hidden = false; openAdd(); return; }
    if (hist) { showHist(+m[1]); return; }
    $('hist').hidden = true;
    $('home').hidden = !st.home.configured;
}

function bind() {
    $('prods').addEventListener('click', e => {
        const b = e.target.closest('[data-prod]');
        if (!b || b.dataset.prod === st.prod) return;
        st.prod = b.dataset.prod;
        press($('prods'), x => x === b);
        loadHome(st.prod).catch(err => say('look-msg', err.message));
    });
    $('chips').addEventListener('click', async e => {
        const b = e.target.closest('.chip');
        if (!b) return;
        const region = store('fuel_region');
        st.fromMap = false;
        if (b.dataset.spot) st.pick = { spot: +b.dataset.spot };
        else if (b.dataset.region) st.pick = region ? { sigun: region.sigun } : { region: true };
        else {
            say('look-msg', '지금 위치를 찾는 중…', false);
            try { st.pick = { here: true, ...await here() }; } catch (err) { say('look-msg', err.message); return; }
        }
        look();
    });
    $('sido').addEventListener('change', () => loadSigun().catch(err => say('look-msg', err.message)));
    $('sigun').addEventListener('change', () => {
        const box = $('sigun');
        if (!box.value) return;
        store('fuel_region', { sido: $('sido').value, sigun: box.value, name: box.selectedOptions[0].textContent });
        st.pick = { sigun: box.value };
        look();
    });
    $('sort').addEventListener('click', e => {
        const b = e.target.closest('[data-sort]');
        if (b) { st.sort = b.dataset.sort; renderLook(false); }
    });
    $('more').addEventListener('click', () => { st.all = true; renderLook(false); });
    $('stations').addEventListener('click', async e => {
        const row = e.target.closest('.st');
        if (!row || e.target.closest('a')) return;
        const fav = e.target.closest('[data-fav]');
        if (!fav) { choose(row.dataset.id, false); return; }
        fav.disabled = true;
        try {
            setHome(await api('add', { kind: 'station', uni_id: row.dataset.id, prod: st.prod }));
            renderLook(false);
            toast('자주 가는 곳에 등록했어요');
        } catch (err) { fav.disabled = false; toast(err.message); }
    });
    $('spots').addEventListener('click', e => {
        const b = e.target.closest('[data-spot]');
        if (b) go(`h${b.dataset.spot}`);
    });
    $('add-open').addEventListener('click', () => go('add'));

    // 변동 기록
    $('hist-back').addEventListener('click', back);
    $('ranges').addEventListener('click', e => {
        const b = e.target.closest('[data-range]');
        if (!b) return;
        st.range = +b.dataset.range;
        st.logAll = false;
        loadHist(+$('set-form').dataset.id);
    });
    $('log-more').addEventListener('click', () => { st.logAll = true; renderLog(); });
    const chart = $('chart');
    chart.addEventListener('pointerdown', cross);
    chart.addEventListener('pointermove', cross);
    for (const t of ['pointercancel', 'pointerleave']) chart.addEventListener(t, uncross);
    chart.addEventListener('pointerup', e => { if (e.pointerType !== 'mouse') uncross(); });
    $('set-alert').addEventListener('change', () => { $('set-target-row').hidden = !$('set-alert').checked; });
    $('set-form').addEventListener('submit', async e => {
        e.preventDefault();
        const alert = $('set-alert').checked;
        try {
            const data = await api('set', { id: +e.target.dataset.id, name: $('set-name').value, alert, ...(alert ? { prod: e.target.dataset.prod, target: $('set-target').value } : {}) });
            setHome(data);
            if (st.look && st.pick) renderLook(false);
            toast('저장했어요');
        } catch (err) { say('set-msg', err.message); }
    });
    $('set-delete').addEventListener('click', async () => {
        const s = spotOf(+$('set-form').dataset.id);
        if (!s || !confirm(`'${s.name}'을(를) 자주 가는 곳에서 지울까요?${s.kind === 'place' ? '\n쌓인 변동 기록도 함께 지워져요.' : ''}`)) return;
        try {
            const data = await api('delete', { id: s.id });
            if (st.pick && st.pick.spot === s.id) st.pick = data.spots.length ? { spot: data.spots[0].id } : null;
            back();
            st.home = data;
            renderHome();
            look();
        } catch (err) { say('set-msg', err.message); }
    });

    // 등록 창
    $('add').addEventListener('cancel', e => { e.preventDefault(); back(); });
    $('add').addEventListener('click', e => { if (e.target === $('add')) back(); });
    $('add-close').addEventListener('click', back);
    $('add-form').addEventListener('submit', submitAdd);
    $('add-form').addEventListener('click', async e => {
        const opt = e.target.closest('.opts button'), found = e.target.closest('#add-found button');
        if (opt) {
            const was = add.kind;
            add[opt.parentElement.dataset.name] = opt.dataset.v;
            if (add.kind !== was) { const p = addMap.at; addMap.show(p.lat, p.lon, ring()); }
            aim();
            paintAdd();
            if (opt.dataset.v === '') $('add-name').focus();
        }
        if (found) {
            add.uni = found.dataset.id;
            if (add.kind === 'place' && found.dataset.lat) { addMap.show(+found.dataset.lat, +found.dataset.lon, +add.radius); requestAnimationFrame(aim); }
            paintAdd();
        }
    });
    $('add-here').addEventListener('click', async () => {
        say('add-msg', '지금 위치를 찾는 중…', false);
        try { const p = await here(); addMap.show(p.lat, p.lon, ring()); requestAnimationFrame(aim); say('add-msg', ''); } catch (err) { say('add-msg', err.message); }
    });
    $('add-find').addEventListener('click', findStation);
    $('add-q').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); findStation(); } });
    $('add-alert').addEventListener('change', () => {
        const near = st.look && st.look.stations[0];
        if (!$('add-target').value && near) $('add-target').value = suggest(near.price);
        paintAdd();
    });

    window.addEventListener('hashchange', route);
    window.addEventListener('resize', () => { if (!$('hist').hidden && st.hist && st.hist.points.length) drawChart(); });
    // 오래 두었다 다시 보면 새로 받음 (homeRefresh는 YeYe홈 앱이 탭을 다시 볼 때 부름)
    window.homeRefresh = () => { if (st.home && Date.now() - st.at > STALE_MS && !$('add').open) loadHome().catch(() => {}); };
    document.addEventListener('visibilitychange', () => { if (!document.hidden) window.homeRefresh(); });
    // 지도를 끄는 동안·창이 떠 있는 동안에는 앱의 당겨서 새로고침을 막음
    const gesture = window.appGesture;
    if (gesture) window.appGesture = (x, y) => { const el = document.elementFromPoint(x, y); return el && el.closest('.map, dialog') ? '' : gesture(x, y); };
}

if (window.LedgerApp) document.documentElement.classList.add('in-app');    // YeYe홈 앱에서는 위쪽 메뉴 없이 (앱의 탭 줄이 있음)
bind();
loadHome().catch(e => { if ($('need-login').hidden) { $('home').hidden = false; say('look-msg', e.message); } });
