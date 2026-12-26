// 메인 대시보드: 키워드 게시판(/board/)과 유지비 계산기(/ev/)로 가는 카드에 요약을 보여 줌.
// 게시판 카드는 서버(/api/state·/api/dashboard)에서 1분마다 새로 받고, 유지비 카드는 계산기가 이 기기에 저장한 입력값으로 계산
'use strict';

// 예전 텔레그램 알림 링크(/#post-ID)는 키워드 게시판의 그 글로
if (/^#post-/.test(window.location.hash)) window.location.replace('/board/' + window.location.hash);

const REFRESH_MS = 60 * 1000;
// 마지막 수집 주기가 이보다 오래전이면 수집이 멈춘 것으로 표시
const STALL_MINUTES = 10;

const $ = id => document.getElementById(id);
function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
}
const num = n => Number(n || 0).toLocaleString('ko-KR');
const parseTime = s => s ? new Date(s.replace(' ', 'T')) : null;
// 서버 시각 기준 'N분 전'
function ago(time, now) {
    const t = parseTime(time);
    if (!t || !now) return '';
    const min = Math.max(0, Math.round((now - t) / 60000));
    if (min < 1) return '방금';
    if (min < 60) return `${min}분 전`;
    const hours = Math.floor(min / 60);
    return hours < 24 ? `${hours}시간 전` : `${Math.floor(hours / 24)}일 전`;
}

function renderClock() {
    const now = new Date();
    const days = '일월화수목금토';
    $('dash-clock').textContent = `${now.getMonth() + 1}월 ${now.getDate()}일 (${days[now.getDay()]}) `
        + `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
}

// ==========================================
// 키워드 게시판 카드
// ==========================================
function renderBoard(state, dash) {
    const groups = state.groups || [];
    const keywords = new Set(groups.flatMap(g => g.members.map(m => m.board + '\u001f' + m.keyword)));
    $('board-sub').textContent = `게시판 ${groups.length}개 · 키워드 ${keywords.size}개`;
    const now = parseTime(dash.now);

    const met = (label, value, cls = '') => `
        <div class="met"><span class="met-label">${label}</span><span class="met-value ${cls}">${num(value)}</span></div>`;
    const busy = groups.filter(g => g.unread_count || g.comment_count);
    const chips = busy.length
        ? `<div class="chips">${busy.map(g => `
            <a class="chip" href="/board/#board-${g.id}">${esc(g.name)}
                ${g.unread_count ? `<span class="chip-unread" aria-label="안 읽은 새 글 ${g.unread_count}개">${num(g.unread_count)}</span>` : ''}
                ${g.comment_count ? `<span class="chip-comments" aria-label="새 댓글 달린 글 ${g.comment_count}개">${g.unread_count ? '· ' : ''}${num(g.comment_count)}</span>` : ''}
            </a>`).join('')}</div>`
        : '<span class="empty">모든 게시판의 새 글을 읽었습니다</span>';
    const posts = (dash.recent || []).length
        ? `<div class="posts">${dash.recent.map(p => `
            <a class="post ${p.is_read ? 'is-read' : ''}" href="/board/#post-${encodeURIComponent(p.id)}">
                ${p.group ? `<span class="post-board">${esc(p.group)}</span>` : ''}
                <span class="post-title">${esc(p.title)}</span>
                <span class="post-meta">추천 ${num(String(p.votes).replace(/[^\d]/g, ''))} ·${ago(p.collected_at, now)}</span>
            </a>`).join('')}</div>`
        : '<span class="empty">수집한 글이 없습니다</span>';

    const cycle = dash.collector;
    const finished = cycle && parseTime(cycle.finished_at);
    const stalled = !finished || (now - finished) / 60000 > STALL_MINUTES;
    const status = stalled
        ? `<span class="foot-bad"><span class="dot is-bad"></span>수집 멈춤 의심</span>`
        : `<span><span class="dot"></span>수집 중 · ${dash.check_interval}초 주기</span>`;
    const errors = cycle ? cycle.errors || 0 : 0;

    $('board-body').innerHTML = `
        <div class="mets">
            ${met('안 읽은 새 글', state.all.unread_count, 'is-unread')}
            ${met('새 댓글 달린 글', state.all.comment_count, 'is-comments')}
            ${met('오늘 수집', dash.today_count)}
        </div>
        <div><p class="sec-title">새 글 있는 게시판</p>${chips}</div>
        <div><p class="sec-title">최근 수집한 글</p>${posts}</div>
        <div class="card-foot">
            ${status}
            ${finished ? `<span>마지막 수집 ${ago(cycle.finished_at, now)}</span>` : ''}
            <span class="${errors ? 'foot-bad' : ''}">오류 ${num(errors)}</span>
        </div>`;
    fitBoardPosts();
}

// 최근 수집한 글: 카드 높이를 정하지 않았으면 3개(모바일 2개), 편집에서 카드를 키웠으면 남는 자리만큼 더 보여 줌
function fitBoardPosts() {
    const card = $('card-board'), body = $('board-body');
    const posts = [...body.querySelectorAll('.posts .post')];
    if (!posts.length) return;
    const base = narrowScreen.matches ? 2 : 3;
    posts.forEach((p, i) => { p.hidden = i >= base; });
    if (!card.style.height) return;
    for (let i = base; i < posts.length; i++) {
        posts[i].hidden = false;
        if (body.scrollHeight > body.clientHeight) { posts[i].hidden = true; break; }
    }
}

function renderBoardError() {
    $('board-sub').textContent = '서버에 연결하지 못했습니다';
    $('board-body').innerHTML = '<span class="empty">잠시 후 자동으로 다시 시도합니다</span>';
}

async function getJSON(url) {
    const res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) throw new Error(res.status);
    return res.json();
}

// 대시보드는 로그인한 사람만 (서버가 쿠키 board_session으로 확인). 카드는 관리자가 그 사람에게 켜 준 기능만 보임 (accounts.py).
// 로그인 전이면 게시판 카드에 로그인 안내만
let boardAccess = null;
function boardViewer() {
    if (!boardAccess) {
        boardAccess = (async () => {
            const post = (url, body) => fetch(url, { method: 'POST', credentials: 'same-origin',
                headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify(body) });
            const me = await (await post('/api/board/session', { action: 'me' })).json();
            const viewer = { role: me.role, features: me.role === 'admin' ? null : me.features || [], games: me.role === 'admin' ? null : me.games || [] };
            if (window.siteNav && me.role) window.siteNav.saveFeatures(me.role === 'admin' ? ['*'] : viewer.features);
            applyFeatureCards(viewer);
            return viewer;
        })().catch(() => { boardAccess = null; return { role: 'error', features: null }; });
    }
    return boardAccess;
}
// 카드마다 필요한 기능 (충전기·주식·NAS 카드는 각자 불러올 때 canSee로 확인)
const FEATURE_CARDS = { 'card-board': 'board', 'card-popular': 'board', 'card-fmlinks': 'board', 'card-stats': 'stats',
                        'card-ev': 'ev', 'card-memes': 'memes', 'card-apt': 'apt', 'card-games': 'games' };
function hasFeature(viewer, feature) {
    return viewer.role === 'admin' || viewer.role === 'error' || (viewer.features || []).includes(feature);
}
function applyFeatureCards(viewer) {
    let changed = false;
    // 대시보드에 보일 기능이 없는 회원: 게시판 카드 자리에 안내만 (YeYe홈 기능만 있으면 위 메뉴로 안내)
    const features = viewer.features || [];
    const none = viewer.role === 'member' && !Object.values(FEATURE_CARDS).some(f => features.includes(f));
    for (const [id, feature] of Object.entries(FEATURE_CARDS)) {
        const card = $(id);
        const on = id === 'card-board' ? (!viewer.role || none || hasFeature(viewer, feature)) : !!viewer.role && hasFeature(viewer, feature);
        if (card && card.hidden === on) { card.hidden = !on; changed = true; }
    }
    if (none) {
        $('board-title').textContent = '반가워요';
        const head = $('card-board').querySelector('.card-head');
        head.removeAttribute('href');
        head.querySelector('.card-open').style.display = 'none';
        $('board-sub').textContent = features.length ? '대시보드에 보일 기능이 없어요' : '아직 쓸 수 있는 기능이 없어요';
        $('board-body').innerHTML = features.length
            ? '<span class="empty">위 메뉴에서 쓸 수 있는 화면을 열어 주세요. 다른 기능은 관리자가 허락하면 보여요.</span>'
            : '<span class="empty">관리자가 허락하면 보여요. 허락받은 기능은 여기와 위 메뉴에 나타나요.</span>';
    }
    if (changed) applyLayout();
}
// 충전기·주식·NAS 카드: 그 기능을 받은 회원(관리자는 늘). 서버에 닿지 않으면 관리자 기기에서만 (연결 오류를 보이게)
async function canSee(feature) {
    const viewer = await boardViewer();
    return viewer.role === 'error' ? !!adminToken() : !!viewer.role && hasFeature(viewer, feature);
}
// feature: 이 카드에 필요한 기능. 로그인 전이면 게시판 카드에 로그인 안내
async function boardAllowed(feature = 'board') {
    const viewer = await boardViewer();
    if (viewer.role === 'error') return true;   // 서버에 닿지 않으면 각 카드가 연결 오류를 보임
    if (!viewer.role) {
        $('board-sub').textContent = '로그인해야 볼 수 있어요';
        $('board-body').innerHTML = '<a class="empty" href="/board/">관리자가 허락한 사람만 볼 수 있어요 · 로그인하러 가기</a>';
        return false;
    }
    return hasFeature(viewer, feature);
}

// ==========================================
// 에펨코리아 바로가기 카드: 게시판마다 등록한 에펨코리아 검색 링크 (누르면 새 창. 서버는 에펨코리아에 요청하지 않음)
// ==========================================
function fmSearchUrl(board, keyword) {
    const q = encodeURIComponent(keyword);
    return board
        ? `https://www.fmkorea.com/search.php?mid=${encodeURIComponent(board)}&search_target=title_content&search_keyword=${q}`
        : `https://www.fmkorea.com/search.php?act=IS&is_keyword=${q}`;
}
function renderFmLinks(state) {
    // 키워드 게시판의 FM키워드 카드 순서대로 (정한 순서 먼저, 나머지는 사이드바 순서)
    const order = g => g.fm_position || Infinity;
    const groups = (state.groups || []).filter(g => (g.fm_links || []).length)
        .map((g, i) => [g, i]).sort((a, b) => order(a[0]) - order(b[0]) || a[1] - b[1]).map(([g]) => g);
    const total = groups.reduce((n, g) => n + g.fm_links.length, 0);
    $('fmlinks-sub').textContent = total ? `검색 링크 ${total}개 · 새 창` : '검색 링크 · 새 창';
    $('fmlinks-body').innerHTML = groups.length
        ? `<div class="fm-groups">${groups.map(g => `
            <div class="fm-group">
                <a class="fm-group-name" href="/board/#board-${g.id}">${esc(g.name)}</a>
                <div class="fm-chips">${g.fm_links.map(l => `<a class="fm-chip" href="${esc(fmSearchUrl(l.board, l.keyword))}" target="_blank" rel="noopener noreferrer">${esc(l.keyword)}</a>`).join('')}</div>
            </div>`).join('')}</div>`
        : '<span class="empty">키워드 게시판의 게시판 편집에서 에펨코리아 바로가기를 추가하면 여기에 모입니다</span>';
}

async function loadBoard() {
    if (!(await boardAllowed())) return;
    try {
        const [state, dash] = await Promise.all([getJSON('/api/state'), getJSON('/api/dashboard')]);
        renderBoard(state, dash);
        renderFmLinks(state);
        if (window.siteNav) window.siteNav.setBadge('board', state.all.unread_count);
    } catch (e) {
        renderBoardError();
    }
}

// ==========================================
// 아파트 실거래가 카드: 관심 단지마다 최근 거래가·직전 거래 대비·최근 1년 추이 (자세한 내용은 /apt/, 금액은 만원 단위로 옴)
// ==========================================
function aptMoney(manwon) {
    const eok = Math.floor(manwon / 10000), rest = manwon % 10000;
    if (!eok) return num(rest) + '만';
    return rest ? `${eok}억 ${num(rest)}` : `${eok}억`;
}
function aptSpark(points) {
    if (points.length < 2) return '<svg class="apt-spark" viewBox="0 0 72 26" aria-hidden="true"></svg>';
    const values = points.map(p => p.amount);
    const min = Math.min(...values), span = (Math.max(...values) - min) || 1;
    const coords = points.map((p, i) => `${(i / (points.length - 1) * 68 + 2).toFixed(1)},${(22 - (p.amount - min) / span * 18).toFixed(1)}`);
    const first = values[0], last = values[values.length - 1];
    const color = last > first ? '#C81E1E' : last < first ? '#1D4ED8' : '#69717E';
    return `<svg class="apt-spark" viewBox="0 0 72 26" role="img" aria-label="최근 1년 추이: ${last > first ? '상승' : last < first ? '하락' : '보합'}">
        <polyline points="${coords.join(' ')}" fill="none" stroke="${color}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/></svg>`;
}
// 최저~최고 막대: 최근 거래(빨강)와 최근 1년 평균(회색)이 그 사이 어디인지. 최고·최저는 모아 둔 전체 기간(최대 3년)
// 거래가 하나뿐(최고 = 최저)이면 막대 없이 숫자만
function aptRange(w) {
    if (!w.latest || w.peak == null || w.low == null) return '';
    const span = w.peak - w.low;
    const pos = v => (span ? (v - w.low) / span * 100 : 50).toFixed(1);
    const label = `최저 ${aptMoney(w.low)}, 최고 ${aptMoney(w.peak)} 사이에서 최근 거래 ${aptMoney(w.latest.amount)}`
        + (w.avg != null ? `, 최근 1년 평균 ${aptMoney(w.avg)}` : '');
    // 막대에는 표시만 두고, 금액은 아래 네 칸에 고정 (평균·최근 앞의 색 점이 막대 표시 색과 짝)
    return `<span class="range">
        ${span ? `<span class="range-bar" role="img" aria-label="${label}">${w.avg != null ? `<i class="mark is-avg" style="left:${pos(w.avg)}%"></i>` : ''}<i class="mark is-latest" style="left:${pos(w.latest.amount)}%"></i></span>` : ''}
        <span class="range-cells">
            <span class="cell">최저<b>${aptMoney(w.low)}</b></span>
            <span class="cell"><i class="dot is-avg"></i>평균<b>${w.avg != null ? aptMoney(w.avg) : '1년 거래 없음'}</b></span>
            <span class="cell"><i class="dot is-latest"></i>최근<b>${aptMoney(w.latest.amount)}</b></span>
            <span class="cell is-end">최고<b>${aptMoney(w.peak)}</b></span>
        </span>
    </span>`;
}
async function loadApt() {
    if (!(await boardAllowed('apt'))) return;
    try {
        const data = await getJSON('/api/apt');
        const watches = data.watches || [];
        $('apt-sub').textContent = !data.configured ? '인증키가 설정되지 않았습니다'
            : data.status && !data.status.ok ? '마지막 수집 실패'
            : `관심 단지 ${watches.length}곳${data.status ? ` · ${data.status.at.slice(5, 16)} 확인` : ''}`;
        if (!watches.length) {
            $('apt-body').innerHTML = '<span class="empty">열어서 관심 단지를 등록해 주세요</span>';
            return;
        }
        $('apt-body').innerHTML = `<div class="apt-rows">${watches.map(w => {
            const t = w.latest;
            const delta = !t ? '' : w.diff == null ? '<span class="apt-delta">직전 거래 없음</span>'
                : !w.diff ? '<span class="apt-delta">변동 없음</span>'
                : `<span class="apt-delta ${w.diff > 0 ? 'is-up' : 'is-down'}">${w.diff > 0 ? '▲' : '▼'} ${aptMoney(Math.abs(w.diff))}</span>`;
            return `<a class="apt-row" href="/apt/#w-${w.id}">
                <span class="apt-top">
                    <span>
                        <span class="apt-name">${esc(w.name)}${w.record ? '<span class="apt-new is-record">신고가</span>' : t && t.is_new ? '<span class="apt-new">새 거래</span>' : ''}</span>
                        <span class="apt-meta">${t ? `${w.area || Math.round(t.area)}㎡ · ${Number(t.date.slice(5, 7))}/${Number(t.date.slice(8, 10))} 계약 · ${t.floor}층`
                            : w.synced ? '거래 없음' : '지난 거래를 받아 오는 중'}</span>
                    </span>
                    ${aptSpark(w.spark)}
                    <span class="apt-price">${t ? `<b>${aptMoney(t.amount)}</b>${delta}` : '<span class="apt-delta">–</span>'}</span>
                </span>
                ${aptRange(w)}
            </a>`;
        }).join('')}</div>`;
    } catch (e) {
        $('apt-sub').textContent = '불러오지 못했습니다';
        $('apt-body').innerHTML = '<span class="empty">잠시 후 자동으로 다시 시도합니다</span>';
    }
}

// ==========================================
// 오늘의 밈 카드: 급상승 밈 3개와 뜻 한 줄, 밈이 아니라고 갈린 말(화제)은 이름만. 밈 계산은 무거워 5분마다만 받음
// ==========================================
const MEMES_EVERY_MS = 5 * 60 * 1000;
let memesAt = 0;
async function loadMemes() {
    if (Date.now() - memesAt < MEMES_EVERY_MS) return;
    if (!(await boardAllowed('memes'))) return;
    try {
        const d = await getJSON('/api/memes');
        memesAt = Date.now();
        const status = d.status || {};
        const checked = (d.sources || []).map(s => (status[s.key] || {}).at || '').sort().pop();
        const hot = (d.hot || []).slice(0, 3), issues = (d.issues || []).slice(0, 3);
        $('memes-sub').textContent = (hot.length ? `급상승 ${d.hot.length}개` : '새로 뜬 밈 없음') + (checked ? ` · ${checked.slice(11, 16)} 확인` : '');
        const link = `/memes/#${d.day}`;
        const mean = n => !n || !n.meaning ? '' : `<span class="meme-mean">💬 ${esc(n.meaning)}${n.sure ? '' : ' <span class="low">· 추정</span>'}</span>`;
        const rows = hot.length
            ? hot.map((m, i) => `<a class="meme-row" href="${link}"><span class="meme-rank">${i + 1}</span>`
                + `<span class="meme-term">${esc(m.term)}${m.new ? '<span class="tag-new">새로</span>' : ''}</span>`
                + `<span class="meme-num"><b>×${m.ratio}</b>${m.count}회</span>${mean(m.note)}</a>`)
            : (d.continuing || []).slice(0, 2).map(c => `<a class="meme-row" href="${link}"><span class="meme-rank">📈</span>`
                + `<span class="meme-term">${esc(c.term)}</span><span class="meme-num">${c.days}일째 · ${c.count}회</span>`
                + (mean(c.note) || '<span class="meme-mean">계속 뜨는 중</span>') + '</a>');
        $('memes-body').innerHTML = (hot.length ? '' : `<span class="empty meme-empty">${d.baseline_days ? '아직 새로 뜬 밈이 없어요' : '아직 비교할 기록을 모으는 중이에요'}</span>`)
            + (rows.length ? `<div class="meme-rows">${rows.join('')}</div>` : '')
            + (issues.length ? `<div class="meme-issues"><b>📰 화제</b>${issues.map(x => `<span>${esc(x.term)}</span>`).join('')}</div>` : '');
    } catch (e) {
        $('memes-sub').textContent = '불러오지 못했습니다';
        $('memes-body').innerHTML = '<span class="empty">잠시 후 자동으로 다시 시도합니다</span>';
    }
}

// ==========================================
// 게시판별 인기글 카드: 최근 24시간 동안 게시판마다 추천+댓글이 많은 글 3개 (전체 보기는 키워드 게시판의 '인기글')
// ==========================================
const countText = v => num(String(v || 0).replace(/[^\d]/g, '') || 0);
async function loadPopular() {
    if (!(await boardAllowed())) return;
    try {
        const data = await getJSON('/api/popular?days=1&limit=3');
        $('popular-body').innerHTML = data.groups.length
            ? `<div class="popular-boards">${data.groups.map(g => `
                <div class="popular-board">
                    <a class="popular-board-name" href="/board/#board-${g.id}">${esc(g.name)}</a>
                    ${g.posts.map((p, i) => `
                    <a class="popular-post${p.is_read ? ' is-read' : ''}" href="/board/#post-${encodeURIComponent(p.id)}">
                        <span class="popular-rank">${i + 1}</span>
                        <span class="post-title">${esc(p.title)}</span>
                        <span class="post-meta" title="추천 · 댓글">추천 ${countText(p.votes)} · 댓글 ${countText(p.comment_count)}</span>
                    </a>`).join('')}
                </div>`).join('')}</div>`
            : '<span class="empty">최근 24시간 동안 모은 글이 없습니다</span>';
    } catch (e) {
        $('popular-body').innerHTML = '<span class="empty">인기글을 불러오지 못했습니다</span>';
    }
}

// ==========================================
// 수집 통계 카드: 최근 7일 동안 수집한 글 수 (자세한 통계는 /stats/)
// ==========================================
const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];
async function loadStats() {
    if (!(await boardAllowed('stats'))) return;
    try {
        const stats = await getJSON('/api/stats?days=7');
        const max = Math.max(1, ...stats.daily.map(d => d.count));
        const last = stats.daily.length - 1;
        const diff = stats.total - stats.previous;
        $('stats-sub').textContent = `최근 7일 ${stats.total.toLocaleString('ko-KR')}개`
            + (stats.previous ? ` · 지난주보다 ${Math.abs(diff).toLocaleString('ko-KR')}개 ${diff >= 0 ? '많음' : '적음'}` : '');
        $('stats-body').innerHTML = `<div>
            <div class="week-bars" role="img" aria-label="최근 7일 날짜별 수집 글 수: ${stats.daily.map(d => `${d.date.slice(5)} ${d.count}개`).join(', ')}">
                ${stats.daily.map((d, i) => `<span class="week-bar${i === last ? ' is-today' : ''}"><b>${d.count}</b><i style="height:${Math.round(d.count / max * 72)}px"></i></span>`).join('')}
            </div>
            <div class="week-days" aria-hidden="true">
                ${stats.daily.map((d, i) => `<span class="${i === last ? 'is-today' : ''}">${i === last ? '오늘' : WEEKDAYS[new Date(d.date + 'T00:00:00').getDay()]}</span>`).join('')}
            </div>
        </div>`;
    } catch (e) {
        $('stats-body').innerHTML = '<span class="empty">통계를 불러오지 못했습니다</span>';
    }
}

// ==========================================
// 전기차 vs 내연기관 카드 (계산식은 ev.js와 같음)
// ==========================================
const EV_DEFAULTS = { dist: 1500, evEffIn: 5.0, evPrice: 347, evLoss: 10, iceEff: 12, icePrice: 1700 };
function shortWon(v) {
    v = Math.round(v);
    if (Math.abs(v) >= 10000) {
        const m = v / 10000;
        return (Math.abs(m) >= 100 ? Math.round(m) : +m.toFixed(1)).toLocaleString('ko-KR') + '만원';
    }
    return v.toLocaleString('ko-KR') + '원';
}

function renderEv(fromAccount) {
    let saved = fromAccount || null;
    if (!saved) {
        try { saved = JSON.parse(localStorage.getItem('evice') || 'null'); } catch (e) { saved = null; }
    }
    const v = { ...EV_DEFAULTS, ...(saved || {}) };
    const loss = Math.min(v.evLoss, 95) / 100;
    const effEff = v.evEffIn * (1 - loss);
    const evKm = effEff > 0 ? v.evPrice / effEff : 0;
    const iceKm = v.iceEff > 0 ? v.icePrice / v.iceEff : 0;
    const evM = evKm * v.dist, iceM = iceKm * v.dist, diff = iceM - evM;
    const max = Math.max(evM, iceM, 1);
    const breakEven = iceKm * effEff;   // 이 충전 단가를 넘으면 전기차가 더 비쌈

    const big = Math.abs(diff) < 1 ? '두 차량 비용이 같아요'
        : diff > 0 ? `전기차가 월 ${shortWon(diff)} 절약` : `내연기관이 월 ${shortWon(-diff)} 저렴`;
    $('ev-body').innerHTML = `
        <div>
            <div class="ev-head">월 ${num(v.dist)}km 기준 · ${saved ? '마지막 입력값' : '기본값'}</div>
            <div class="ev-big ${diff < 0 ? 'is-ice' : ''}">${big}</div>
            ${Math.abs(diff) >= 1 ? `<div class="ev-sub">1년 ${shortWon(Math.abs(diff) * 12)} · 5년 ${shortWon(Math.abs(diff) * 60)}</div>` : ''}
        </div>
        <div class="bars">
            <div class="bar-row"><span>전기차</span><div class="bar"><i style="width:${evM / max * 100}%;background:var(--ev)"></i></div><b>${shortWon(evM)}</b></div>
            <div class="bar-row"><span>내연기관</span><div class="bar"><i style="width:${iceM / max * 100}%;background:var(--ice)"></i></div><b>${shortWon(iceM)}</b></div>
        </div>
        <div class="mets two">
            <div class="met"><span class="met-label">전기차 km당</span><span class="met-value is-small">${evKm.toFixed(1)}<small>원</small></span></div>
            <div class="met"><span class="met-label">내연기관 km당</span><span class="met-value is-small">${iceKm.toFixed(1)}<small>원</small></span></div>
        </div>
        <div class="card-foot ev-foot">
            <span>충전 단가 ${num(v.evPrice)}원/kWh · 유가 ${num(v.icePrice)}원/L</span>
            <span>충전 단가가 <b>${num(Math.round(breakEven))}원/kWh</b>를 넘으면 내연기관이 더 저렴</span>
        </div>`;
}

// ==========================================
// 관리자 로그인 키 (이 기기에 기억)
// ==========================================
const ADMIN_TOKEN_KEY = 'admin_token';

// ==========================================
// 로그아웃: 로그인은 아이디로 (게시판 로그인 창). 관리자로 로그인했으면 로그인 키(localStorage admin_token)가 있어
// 버튼이 '관리자'로 보이고 관리 버튼이 보임. 누르면 로그아웃하고 로그인 창으로
// ==========================================
function adminToken() {
    try { return localStorage.getItem(ADMIN_TOKEN_KEY) || ''; } catch (e) { return ''; }
}

function renderAdminButton() {
    const on = !!adminToken();
    const btn = $('admin-btn');
    btn.classList.toggle('is-admin', on);
    $('admin-label').textContent = on ? '관리자' : '로그아웃';
    btn.setAttribute('aria-label', '로그아웃');
    btn.title = on ? '관리자로 로그인됨 · 누르면 로그아웃' : '로그아웃';
    $('manage-btn').hidden = !on;
}

$('admin-btn').addEventListener('click', async () => {
    if (!window.confirm('이 기기에서 로그아웃할까요?')) return;
    try { localStorage.removeItem(ADMIN_TOKEN_KEY); } catch (e) { /* 지우지 못함 */ }
    if (window.siteNav) window.siteNav.saveFeatures(null);
    try {
        await fetch('/api/board/session', { method: 'POST', credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'logout' }) });
    } catch (e) { /* 서버에 닿지 않음 */ }
    window.location.href = '/board/?next=/';
});
renderAdminButton();

// ==========================================
// NAS 상태 ('NAS 상태' 기능, 관리자는 늘): CPU·메모리·스왑·디스크, 컨테이너가 살아 있는지, 동영상 변환 (/api/system, system_status.py)
// ==========================================
const fmtBytes = b => b >= 1e12 ? `${(b / 1e12).toFixed(2)}TB` : b >= 1e9 ? `${(b / 1e9).toFixed(b >= 1e11 ? 0 : 1)}GB` : `${Math.round(b / 1e6)}MB`;
const fmtAge = s => s == null ? '기록 없음' : s < 90 ? '방금' : s < 3600 ? `${Math.round(s / 60)}분 전` : s < 86400 ? `${Math.round(s / 3600)}시간 전` : `${Math.round(s / 86400)}일 전`;

function sysMeter(label, value, ratio, sub, warn = 0.75, bad = 0.9) {
    const level = ratio >= bad ? 'is-bad' : ratio >= warn ? 'is-warn' : '';
    return `<div class="sys-meter"><div class="sys-meter-top"><span>${esc(label)}</span><b>${esc(value)}</b></div>
        <div class="sys-bar ${level}"><i style="width:${Math.min(100, Math.max(0, ratio * 100)).toFixed(1)}%"></i></div>
        ${sub ? `<div class="sys-meter-sub">${esc(sub)}</div>` : ''}</div>`;
}

function setSystemVisible(on) {
    const card = $('card-system');
    if (card.hidden === !on) return;
    card.hidden = !on;
    applyLayout();
}

async function loadSystem() {
    const on = await canSee('nas');
    setSystemVisible(on);
    if (!on) return;
    let data;
    try {
        // 로그인 쿠키로 (관리자 기기는 로그인 키도 보냄)
        const res = await fetch('/api/system', {
            method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
            body: JSON.stringify({ password: adminToken() })
        });
        if (res.status === 401 || res.status === 403) { setSystemVisible(false); return; }
        if (!res.ok) throw new Error(res.status);
        data = await res.json();
    } catch (e) {
        $('system-sub').textContent = '잠시 후 다시 확인합니다';
        return;
    }
    // 읽지 못한 값(null)은 '–'
    const m = data.memory || { total: 0, used: 0, swap_total: 0, swap_used: 0 };
    const bad = data.services.filter(s => s.ok === false);
    $('system-sub').textContent = bad.length ? `확인 필요: ${bad.map(s => s.name).join(', ')}` : `정상${data.uptime ? ` · 켜진 지 ${data.uptime}` : ''}`;
    $('system-sub').classList.toggle('is-bad', !!bad.length);
    const conv = data.conversion;
    const running = conv.running.map(r => `<div>변환 중: ${esc(r.name)} · ${Math.floor((r.progress || 0) * 100)}%${r.speed ? ` (실시간 ${r.speed.toFixed(1)}배)` : ''}
        <div class="sys-bar"><i style="width:${((r.progress || 0) * 100).toFixed(1)}%"></i></div></div>`).join('');
    $('system-body').innerHTML = `<div>
        <div class="sys-meters">
            ${sysMeter('CPU', data.cpu == null ? '–' : `${Math.round(data.cpu)}%`, (data.cpu || 0) / 100,
                data.load ? `부하 ${data.load.map(v => v.toFixed(2)).join(' · ')} (코어 ${data.cpus})` : '')}
            ${sysMeter('메모리', data.memory ? fmtBytes(m.used) : '–', m.total ? m.used / m.total : 0, data.memory ? `전체 ${fmtBytes(m.total)}` : '', 0.8, 0.92)}
            ${sysMeter('스왑', data.memory ? fmtBytes(m.swap_used) : '–', m.swap_total ? m.swap_used / m.swap_total : 0, data.memory ? `전체 ${fmtBytes(m.swap_total)}` : '', 0.4, 0.7)}
        </div>
        <div class="sys-section">디스크</div>
        <div class="sys-disks">${data.disks.map(d => sysMeter(d.label, `${fmtBytes(d.free)} 남음`, d.total ? d.used / d.total : 0,
            `${fmtBytes(d.used)} / ${fmtBytes(d.total)} 사용`, 0.85, 0.95)).join('')}</div>
        <div class="sys-section">컨테이너</div>
        <div class="sys-services">${data.services.map(s => `<div class="sys-service" title="${esc(s.detail)}">
            <i class="sys-dot ${s.ok === false ? 'is-bad' : s.ok == null ? 'is-off' : ''}"></i>
            <span>${esc(s.name)} <small>${esc(s.key === 'web' ? s.detail : `${fmtAge(s.age)} · ${s.detail}`)}</small></span></div>`).join('')}</div>
        <div class="sys-section">동영상 변환</div>
        <div class="sys-conv">완료 ${conv.done}개 · 대기 ${conv.queued}개${conv.failed ? ` · 실패 ${conv.failed}개` : ''} · 변환본 ${fmtBytes(conv.size)}${running}</div>
    </div>`;
}

// ==========================================
// 로컬 AI (관리자만): 집 PC와 AI의 상태, 켜고 끄기 (/api/ai, 상태 글과 단추는 ai-power.js). 켜지거나 꺼지는 동안은 3초마다 다시 확인
// ==========================================
let aiStatus = null, aiTimer = null, drawAway = null;
function renderAi(error) {
    $('ai-sub').textContent = aiStatus ? window.aiPower.summary(aiStatus) : '잠시 후 다시 확인합니다';
    if (!aiStatus) return;
    if (!aiStatus.paired) {
        $('ai-body').innerHTML = '<span class="empty">PC에 관리 프로그램을 설치하면 여기서 켜고 끌 수 있어요</span>';
        drawAway = null;
    } else {
        // 외출 모드 줄은 틀을 그대로 두고 그림: 다시 확인할 때 열어 둔 시간 목록이 닫히지 않게
        if (!drawAway) {
            $('ai-body').innerHTML = '<div><div id="ai-power"></div><div class="ai-away" id="ai-away"></div><div class="ai-err" id="ai-err" role="alert"></div></div>';
            drawAway = window.aiPower.awayBox($('ai-away'), next => { aiStatus = next; renderAi(); }, e => renderAi(e.message));
        }
        $('ai-power').innerHTML = `${window.aiPower.pills(aiStatus)}<div class="ai-acts">${window.aiPower.buttons(aiStatus)}</div>`;
        drawAway(aiStatus);
        $('ai-err').textContent = error || '';
    }
    applyLayout();
}
async function loadAi() {
    clearTimeout(aiTimer);
    const viewer = await boardViewer();
    const on = viewer.role === 'admin';
    if ($('card-ai').hidden === on) { $('card-ai').hidden = !on; applyLayout(); }
    if (!on) return;
    try {
        aiStatus = (await window.aiPower.request({ action: 'status' })).status;
    } catch (e) {
        aiStatus = null;
    }
    renderAi();
    if (aiStatus && window.aiPower.changing(aiStatus) && !document.hidden) aiTimer = setTimeout(loadAi, 3000);
}
$('ai-body').addEventListener('click', async e => {
    const button = e.target.closest('[data-ai-act]');
    if (!button || !aiStatus) return;
    button.disabled = true;
    try {
        const next = await window.aiPower.act(button.dataset.aiAct, aiStatus);
        if (next) aiStatus = next;
        renderAi();
        if (next) { clearTimeout(aiTimer); aiTimer = setTimeout(loadAi, 2000); }
    } catch (err) { renderAi(err.message); }
});

// ==========================================
// 주식 ('주식' 기능을 받은 회원마다 자기 것): 총 평가금액·오늘·총 수익, 오늘 많이 움직인 종목 3개 (/api/ledger/stocks, stocks.py).
// 주식 API는 가계부 로그인(쿠키)이라, 없고 관리자 기기면 관리자 로그인 키로 한 번 로그인하고 다시 받음
// ==========================================
const STOCK_MOVERS = 3;
const won = n => `${num(Math.round(Math.abs(n)))}원`;
const stockSign = n => Math.round(n) > 0 ? '+' : Math.round(n) < 0 ? '−' : '';
const stockPct = r => `${Math.round(r * 1000) > 0 ? '+' : Math.round(r * 1000) < 0 ? '−' : ''}${Math.abs(r * 100).toFixed(1)}%`;
const stockCls = n => n > 0 ? 'is-up' : n < 0 ? 'is-down' : '';
const stockPrice = (n, cur) => cur === 'USD' ? `$${Math.abs(n).toLocaleString('ko-KR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : won(n);

function setStocksVisible(on) {
    const card = $('card-stocks');
    if (card.hidden === !on) return;
    card.hidden = !on;
    applyLayout();
}

async function stocksFetch() {
    const get = () => fetch('/api/ledger/stocks', { credentials: 'same-origin', headers: { Accept: 'application/json' } });
    let res = await get();
    if (res.status === 401 && adminToken()) {
        const login = await fetch('/api/ledger/session', {
            method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'login', password: adminToken() })
        });
        if (!login.ok) return { status: 401 };
        res = await get();
    }
    return { status: res.status, data: res.ok ? await res.json() : null };
}

async function loadStocks() {
    const on = await canSee('stocks');
    setStocksVisible(on);
    if (!on) return;
    let r;
    try { r = await stocksFetch(); } catch (e) { r = { status: 0 }; }
    if (r.status === 401 || r.status === 403) { setStocksVisible(false); return; }
    if (r.status !== 200) {
        $('stocks-sub').textContent = '잠시 후 다시 확인합니다';
        return;
    }
    const d = r.data, items = d.items || [];
    if (!d.configured && !items.length) {
        $('stocks-sub').textContent = '토스증권 키가 없어요';
        $('stocks-body').innerHTML = '<span class="empty">토스증권 API 키를 넣으면 보여요</span>';
        return;
    }
    // 머리 줄: 가진 계좌 · 기준 시각 · 장 중/장 마감
    const brokers = [...new Set(items.map(i => i.broker))].sort((a, b) => (b === '토스증권') - (a === '토스증권'))
        .map(b => b.replace(/증권$/, '') || b);
    const open = d.market_open || {};
    const live = items.some(i => open[i.country]);
    $('stocks-sub').textContent = [brokers.join(' · '), `${d.updated_at.slice(11, 16)} 기준`, live ? '장 중' : '장 마감'].filter(Boolean).join(' · ');
    if (!items.length) {
        $('stocks-body').innerHTML = '<span class="empty">열어서 종목을 넣어 주세요</span>';
        return;
    }
    const t = d.totals;
    // 오늘 많이 움직인 종목: 같은 종목은 증권사가 달라도 한 번만 (평가금액이 큰 쪽으로 이동)
    const bySymbol = new Map();
    items.filter(i => i.price != null && i.day_rate != null).forEach(i => {
        const k = `${i.country}:${i.symbol}`, prev = bySymbol.get(k);
        if (!prev || i.value_krw > prev.value_krw) bySymbol.set(k, i);
    });
    // 모두 그려 두고 fitStockMovers가 카드 크기에 맞춰 보일 줄 수를 정함
    const movers = [...bySymbol.values()].sort((a, b) => Math.abs(b.day_rate) - Math.abs(a.day_rate));
    $('stocks-body').innerHTML = `<div class="stk">
        <span class="stk-label">총 평가금액</span>
        <span class="stk-big">${won(t.value)}</span>
        <span class="stk-line">오늘 <b class="${stockCls(Math.round(t.day))}">${stockSign(t.day)}${won(t.day)} (${stockPct(t.day_rate)})</b></span>
        <span class="stk-line">총 수익 <b class="${stockCls(Math.round(t.pl))}">${stockSign(t.pl)}${won(t.pl)} (${stockPct(t.pl_rate)})</b></span>
        ${d.errors && d.errors.length ? `<span class="stk-err">${esc(d.errors[0])}</span>` : ''}
        ${movers.length ? `<span class="stk-label stk-movers-title">오늘 많이 움직인 종목</span>
        <span class="stk-movers">${movers.map(i => `<a class="stk-mover" href="/stocks/#${encodeURIComponent(i.key)}">
            <span class="stk-name">${esc(i.name)}</span>
            <span class="stk-price">${stockPrice(i.price, i.currency)}<span class="stk-chip ${stockCls(i.day_rate) || 'is-flat'}">${stockPct(i.day_rate)}</span></span></a>`).join('')}
        <span class="stk-more" id="stk-more"></span></span>` : ''}
    </div>`;
    fitStockMovers();
}

// 오늘 많이 움직인 종목: 카드 높이를 정하지 않았으면 3개, 편집에서 카드를 키웠으면 남는 자리만큼 더 (키워드 게시판 카드와 같은 방식).
// 다 보이지 않으면 맨 아래 '외 n종목 · 늘리면 더 보여요'
function fitStockMovers() {
    const card = $('card-stocks'), body = $('stocks-body');
    const rows = [...body.querySelectorAll('.stk-mover')], more = $('stk-more');
    if (!rows.length || !more) return;
    const shown = n => {
        rows.forEach((r, i) => { r.hidden = i >= n; });
        const rest = rows.length - Math.min(n, rows.length);
        more.hidden = !rest;
        more.textContent = rest ? `외 ${rest}종목 · 늘리면 더 보여요` : '';
    };
    let n = Math.min(STOCK_MOVERS, rows.length);
    shown(n);
    if (!card.style.height) return;
    while (n < rows.length) {
        shown(n + 1);
        if (body.scrollHeight > body.clientHeight) { shown(n); break; }
        n += 1;
    }
}

// ==========================================
// 충전기 빈자리 ('충전기' 기능을 받은 회원마다 자기 것): 등록한 충전기마다 지금 상태와 알림 켬 여부 (/api/ev-charger, ev_charger.py)
// ==========================================
let chargerDenied = false;   // 거절됐으면 다시 부르지 않음 (서버가 틀린 로그인 키를 세어 잠그므로)
function setChargerVisible(on) {
    const card = $('card-charger');
    if (card.hidden === !on) return;
    card.hidden = !on;
    applyLayout();
}

const CHARGER_BADGE = { '2': ['is-free', '비어 있음'], '3': ['is-busy', '사용 중'] };
async function loadCharger() {
    const on = !chargerDenied && await canSee('charger');
    setChargerVisible(on);
    if (!on) return;
    let res, d = null;
    try {
        res = await fetch('/api/ev-charger', {
            method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify({ action: 'list', password: adminToken() })
        });
        d = res.ok ? await res.json() : null;
    } catch (e) { res = { status: 0 }; }
    if (res.status === 401 || res.status === 403) { chargerDenied = true; setChargerVisible(false); return; }
    if (!d || !d.success) { $('charger-sub').textContent = '잠시 후 다시 확인합니다'; return; }
    if (!d.configured) {
        $('charger-sub').textContent = '인증키가 없어요';
        $('charger-body').innerHTML = '<span class="empty">공공데이터포털 인증키를 넣으면 보여요</span>';
        return;
    }
    const list = d.watches || [];
    const armed = list.filter(w => w.on).length;
    $('charger-sub').textContent = list.length ? `${list.length}개 등록 · 알림 ${armed ? `${armed}개 켬` : '꺼짐'}` : '등록한 충전기 없음';
    if (!list.length) {
        $('charger-body').innerHTML = '<span class="empty">열어서 충전기를 등록하세요</span>';
        return;
    }
    $('charger-body').innerHTML = `<div class="chg-rows">${list.map(w => {
        let [cls, text] = CHARGER_BADGE[w.stat] || (w.error && !w.stat ? ['is-error', '확인 실패'] : ['is-unknown', w.stat_name]);
        // 충전소 전체: 빈 대수/전체 대수
        const station = w.kind === 'station';
        if (station && w.total) text = `빈 ${w.free}/${w.total}대`;
        return `<a class="chg-row" href="/charger/">
            <span class="chg-name">${esc(w.name)} · ${station ? '전체' : `${esc(w.chger_id)}번`}${w.on ? ' <span class="chg-bell" title="빈자리 알림 켬">🔔</span>' : ''}</span>
            <span class="chg-badge ${cls}">${esc(text)}</span>
            <span class="chg-sub">${esc([w.busi, w.type, w.checked_at && `${w.checked_at.slice(11, 16)} 확인`].filter(Boolean).join(' · '))}</span>
        </a>`;
    }).join('')}</div>`;
}

// ==========================================
// 카드 배치 편집 (이동·크기·숨기기). 계정에 저장 (/api/prefs 'dashboard_layout', 어느 기기에서 로그인해도 같게)하고
// 이 기기에도 둠 (서버 답이 오기 전 첫 화면). 처음 한 번은 이 기기에 있던 배치를 계정으로 올림 (syncPrefs)
// ==========================================
const LAYOUT_KEY = 'dashboard_layout_v1';
const COLUMNS = 12;
const MIN_COLUMNS = 3;
const DEFAULT_LAYOUT = [{ id: 'card-board', w: 7, h: null }, { id: 'card-ev', w: 5, h: null },
                        { id: 'card-charger', w: 5, h: null }, { id: 'card-stocks', w: 7, h: null }, { id: 'card-memes', w: 5, h: null }, { id: 'card-system', w: 7, h: null },
                        { id: 'card-ai', w: 5, h: null },
                        { id: 'card-stats', w: 7, h: null }, { id: 'card-apt', w: 5, h: null }, { id: 'card-popular', w: 12, h: null },
                        { id: 'card-games', w: 5, h: null }, { id: 'card-fmlinks', w: 7, h: null }];
const NEW_CARDS = ['card-stocks', 'card-memes', 'card-charger', 'card-ai'];
const MIN_HEIGHT = 120, MAX_HEIGHT = 1200, HEIGHT_STEP = 10;
const narrowScreen = window.matchMedia('(max-width: 820px)');
const grid = $('dash-grid');
const cardOf = id => document.getElementById(id);
const clamp = (v, low, high) => Math.min(Math.max(v, low), high);

function defaultLayout() { return DEFAULT_LAYOUT.map(c => ({ ...c })); }

function loadLayout(saved) {
    if (saved === undefined) {
        try { saved = JSON.parse(localStorage.getItem(LAYOUT_KEY) || '[]'); } catch (e) { saved = []; }
    }
    if (!Array.isArray(saved)) saved = [];
    // 저장 뒤에 카드가 늘거나 줄어도 동작하도록 아는 카드만 쓰고, 빠진 카드는 뒤에 붙임
    const used = new Set();
    const list = [];
    saved.forEach(c => {
        const base = c && DEFAULT_LAYOUT.find(d => d.id === c.id);
        if (!base || used.has(c.id)) return;
        used.add(c.id);
        list.push({ id: c.id, w: Number.isInteger(c.w) ? clamp(c.w, MIN_COLUMNS, COLUMNS) : base.w,
                    h: Number.isFinite(c.h) ? clamp(c.h, MIN_HEIGHT, MAX_HEIGHT) : null, hide: c.hide === true });
    });
    // 나중에 생긴 카드(NEW_CARDS)는 저장한 배치가 있어도 기본 배치에서 바로 앞 카드 뒤에, 나머지 빠진 카드는 맨 뒤에
    defaultLayout().filter(c => !used.has(c.id)).forEach(c => {
        const at = DEFAULT_LAYOUT.findIndex(d => d.id === c.id);
        const prev = NEW_CARDS.includes(c.id) && DEFAULT_LAYOUT.slice(0, at).reverse().find(d => list.some(x => x.id === d.id));
        if (prev) list.splice(list.findIndex(x => x.id === prev.id) + 1, 0, c);
        else list.push(c);
    });
    return list;
}

let layout = loadLayout();

const prefsPost = (body, leaving) => fetch('/api/prefs', { method: 'POST', credentials: 'same-origin', keepalive: !!leaving,
    headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify(body) });
// 떠나며 보낸 저장이 다음 화면의 읽기보다 늦게 닿기도 해서, 떠난 지 5초 안에 연 화면은 계정 값 대신 이 기기 값을 씀 (유지비 계산기 ev.js도 같은 표시를 남김)
const markLeft = key => { try { sessionStorage.setItem(`left_${key}`, Date.now()); } catch (e) { /* 표시 없이 보내기만 */ } };
const justLeft = key => { try { return Date.now() - Number(sessionStorage.getItem(`left_${key}`)) < 5000; } catch (e) { return false; } };
let layoutTimer = null, prefsLoaded = false, layoutTouched = justLeft('dashboard_layout');
function saveLayout() {
    layoutTouched = true;
    try { localStorage.setItem(LAYOUT_KEY, JSON.stringify(layout)); } catch (e) { /* 저장 불가: 이번 화면에서만 적용 */ }
    // 계정에도 (끌어서 옮기는 동안 여러 번 불려 멈춘 뒤 한 번만). 계정 값을 받기 전에는 보내지 않음 (덮어쓰지 않게)
    if (!prefsLoaded) return;
    clearTimeout(layoutTimer);
    layoutTimer = setTimeout(sendLayout, 800);
}
function sendLayout(leaving) {
    clearTimeout(layoutTimer);
    layoutTimer = null;
    prefsPost({ action: 'set', key: 'dashboard_layout', value: layout }, leaving === true).catch(() => {});
}
// 바꾸자마자 새로 고치거나 다른 화면으로 가면 기다리던 것을 바로 보냄 (안 그러면 다음에 열 때 계정의 옛 배치가 덮음)
window.addEventListener('pagehide', () => { if (layoutTimer) { markLeft('dashboard_layout'); sendLayout(true); } });

// 계정에 둔 배치·유지비 입력값을 받아 씀. 계정에 없고 이 기기에 있으면 계정으로 올림
async function syncPrefs() {
    let prefs = null;
    try {
        const res = await prefsPost({ action: 'get', keys: ['dashboard_layout', 'evice', 'games_order'] });
        if (res.ok) prefs = (await res.json()).prefs || {};
    } catch (e) { prefs = null; }
    if (!prefs) return;   // 로그인 전·연결 끊김: 이 기기 값 그대로
    prefsLoaded = true;
    // 답을 기다리는 사이에 이 화면에서 배치를 바꿨으면 그것을 계정에 (늦게 온 답으로 덮지 않음)
    if (layoutTouched) {
        saveLayout();
    } else if (Array.isArray(prefs.dashboard_layout)) {
        layout = loadLayout(prefs.dashboard_layout);
        try { localStorage.setItem(LAYOUT_KEY, JSON.stringify(layout)); } catch (e) { /* 이번 화면에서만 */ }
        applyLayout();
    } else {
        let local = null;
        try { local = localStorage.getItem(LAYOUT_KEY); } catch (e) { local = null; }
        if (local) saveLayout();
    }
    if (window.gamesOrderTake) { window.gamesOrderTake(prefs.games_order); renderGames(); }
    if (prefs.evice && typeof prefs.evice === 'object' && !justLeft('evice')) {
        try { localStorage.setItem('evice', JSON.stringify(prefs.evice)); } catch (e) { /* 이번 화면에서만 */ }
        renderEv(prefs.evice);
    } else {
        let local = null;
        try { local = JSON.parse(localStorage.getItem('evice') || 'null'); } catch (e) { local = null; }
        if (local && typeof local === 'object') prefsPost({ action: 'set', key: 'evice', value: local }).catch(() => {});
    }
}

function rowGap() { return narrowScreen.matches ? 12 : 14; }

function syncRowSpans() {
    layout.forEach(c => {
        const span = `span ${Math.ceil(cardOf(c.id).getBoundingClientRect().height) + rowGap()}`;
        if (cardOf(c.id).style.gridRowEnd !== span) cardOf(c.id).style.gridRowEnd = span;
    });
}

// 카드의 최소 높이: 높이를 정하지 않았을 때(내용에 맞춤)의 높이. 이보다 작으면 내용이 카드 안에서 스크롤되므로 더 줄이지 않음
// (키워드 게시판은 최근 수집한 글 기본 개수일 때의 높이)
function contentHeight(card) {
    const fixed = card.style.height;
    card.style.height = '';
    if (card.id === 'card-board') fitBoardPosts();
    if (card.id === 'card-stocks') fitStockMovers();
    const height = Math.ceil(card.getBoundingClientRect().height);
    card.style.height = fixed;
    if (card.id === 'card-board') fitBoardPosts();
    if (card.id === 'card-stocks') fitStockMovers();
    return height;
}

function applyLayout() {
    layout.forEach((c, i) => {
        const card = cardOf(c.id);
        card.classList.toggle('is-user-hidden', !!c.hide);
        card.style.order = i;
        card.style.gridColumn = `span ${narrowScreen.matches ? COLUMNS : c.w}`;
        card.style.height = '';
    });
    // 너비가 정해진 뒤에 내용 높이를 재고, 정한 높이가 그보다 작으면 내용 높이로
    layout.forEach(c => {
        if (!c.h || c.hide) return;
        const card = cardOf(c.id);
        card.style.height = `${Math.max(c.h, contentHeight(card))}px`;
    });
    fitBoardPosts();
    fitStockMovers();
    syncRowSpans();
    renderHiddenTray();
    grid.classList.add('is-ready');
}

// 숨긴 위젯 줄 (편집 중에만 보임): 숨긴 위젯 이름을 누르면 숨기기 전 자리·크기 그대로 다시 보임.
// 관리자 기기에서만 있는 위젯(주식·NAS 상태)은 이 기기에서 보일 수 있을 때만 줄에 나옴
const EYE_OFF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M3 3l18 18"></path><path d="M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4M6.6 6.6C3.7 8.4 2 12 2 12s3.5 7 10 7c1.9 0 3.5-.5 4.9-1.3"></path></svg>';
const cardName = id => cardOf(id).querySelector('.card-title').textContent;

function renderHiddenTray() {
    const box = $('hidden-tray-items');
    const hidden = layout.filter(c => c.hide && !cardOf(c.id).hidden);
    box.replaceChildren();
    if (!hidden.length) {
        const empty = document.createElement('span');
        empty.className = 'hidden-tray-empty';
        empty.textContent = "없음 · 위젯의 '숨기기'를 누르면 여기로 옵니다";
        box.appendChild(empty);
        return;
    }
    hidden.forEach(c => {
        const chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'hidden-chip';
        chip.dataset.card = c.id;
        chip.setAttribute('aria-label', `${cardName(c.id)} 다시 보이기`);
        chip.appendChild(cardOf(c.id).querySelector('.card-icon').cloneNode(true));
        chip.append(cardName(c.id));
        const plus = document.createElement('em');
        plus.textContent = '+ 보이기';
        chip.appendChild(plus);
        chip.addEventListener('click', () => setCardHidden(c, false));
        box.appendChild(chip);
    });
}

function setCardHidden(item, on) {
    item.hide = on;
    applyLayout();
    saveLayout();
    // 키보드로 쓰는 중이면 다음 누를 곳으로: 숨기면 그 위젯의 이름 칸, 다시 보이면 그 위젯의 숨기기 버튼
    const next = on ? document.querySelector(`.hidden-chip[data-card="${item.id}"]`) : cardOf(item.id).querySelector('.card-hide');
    if (next) next.focus();
}

function moveCard(item, toIndex) {
    const from = layout.indexOf(item);
    const to = clamp(toIndex, 0, layout.length - 1);
    if (from === to) return;
    layout.splice(from, 1);
    layout.splice(to, 0, item);
    applyLayout();
}

function placeUnderPointer(card, e, grabX, grabY) {
    card.style.transform = '';
    const rect = card.getBoundingClientRect();
    card.style.transform = `translate(${e.clientX - grabX - rect.left}px, ${e.clientY - grabY - rect.top}px)`;
}

function startDrag(item, e) {
    const card = cardOf(item.id), grip = e.currentTarget;
    const rect = card.getBoundingClientRect();
    const grabX = e.clientX - rect.left, grabY = e.clientY - rect.top;
    let lastTarget = null;
    grip.setPointerCapture(e.pointerId);
    card.classList.add('is-dragging');
    const onMove = ev => {
        // 다른 카드 위에 올라가면 그 자리로. 크기가 달라 자리를 바꾼 뒤에도 그 카드 위일 수 있어, 벗어나기 전에는 다시 바꾸지 않음
        const target = layout.find(c => {
            if (c === item) return false;
            const r = cardOf(c.id).getBoundingClientRect();
            return ev.clientX >= r.left && ev.clientX <= r.right && ev.clientY >= r.top && ev.clientY <= r.bottom;
        }) || null;
        if (target !== lastTarget) {
            lastTarget = target;
            if (target) moveCard(item, layout.indexOf(target));
        }
        placeUnderPointer(card, ev, grabX, grabY);
    };
    const onEnd = () => {
        grip.removeEventListener('pointermove', onMove);
        grip.removeEventListener('pointerup', onEnd);
        grip.removeEventListener('pointercancel', onEnd);
        card.style.transform = '';
        card.classList.remove('is-dragging');
        saveLayout();
    };
    grip.addEventListener('pointermove', onMove);
    grip.addEventListener('pointerup', onEnd);
    grip.addEventListener('pointercancel', onEnd);
}

function columnWidth() {
    const gap = narrowScreen.matches ? 12 : 14;
    return { size: (grid.clientWidth - gap * (COLUMNS - 1)) / COLUMNS, gap };
}

// 크기 조절 중 아래 끝이 옆 카드(같은 줄에 나란히 있는 카드)의 아래 끝에 이만큼 가까워지면 그 높이에 붙임
const SNAP_PX = 24;
function snapToNeighbors(item, top, height) {
    const card = cardOf(item.id);
    const rect = card.getBoundingClientRect();
    let best = null;
    layout.forEach(c => {
        if (c === item) return;
        const r = cardOf(c.id).getBoundingClientRect();
        const sideBySide = r.right <= rect.left + 1 || r.left >= rect.right - 1;
        const sameRow = r.top < top + height + SNAP_PX && r.bottom > top;
        if (!sideBySide || !sameRow) return;
        const target = Math.round(r.bottom - top);
        if (Math.abs(target - height) <= SNAP_PX && (!best || Math.abs(target - height) < Math.abs(best.height - height))) {
            best = { height: target, id: c.id };
        }
    });
    return best;
}

function startResize(item, e) {
    const card = cardOf(item.id), handle = e.currentTarget;
    const rect = card.getBoundingClientRect();
    const startY = e.clientY;
    const offsetRight = rect.right - e.clientX, offsetBottom = rect.bottom - e.clientY;
    let heightChanged = false;
    handle.setPointerCapture(e.pointerId);
    const onMove = ev => {
        if (!narrowScreen.matches) {
            const { size, gap } = columnWidth();
            item.w = clamp(Math.round((ev.clientX + offsetRight - rect.left + gap) / (size + gap)), MIN_COLUMNS, COLUMNS);
        }
        // 가로로만 끌었을 때 높이가 '내용에 맞춤'에서 고정으로 바뀌지 않도록, 세로로 움직였을 때만 높이를 정함
        if (Math.abs(ev.clientY - startY) > HEIGHT_STEP) heightChanged = true;
        let snapped = null;
        if (heightChanged) {
            const top = card.getBoundingClientRect().top;
            const wanted = ev.clientY + offsetBottom - top;
            snapped = snapToNeighbors(item, top, wanted);
            item.h = snapped ? clamp(snapped.height, MIN_HEIGHT, MAX_HEIGHT)
                : clamp(Math.round(wanted / HEIGHT_STEP) * HEIGHT_STEP, MIN_HEIGHT, MAX_HEIGHT);
        }
        applyLayout();
        // 내용보다 작게는 줄지 않으므로(applyLayout), 저장하는 높이도 실제 높이로
        if (item.h) item.h = Math.round(card.getBoundingClientRect().height);
        layout.forEach(c => cardOf(c.id).classList.toggle('is-snap-target', !!snapped && c.id === snapped.id));
        card.classList.toggle('is-snapped', !!snapped);
    };
    const onEnd = () => {
        handle.removeEventListener('pointermove', onMove);
        handle.removeEventListener('pointerup', onEnd);
        handle.removeEventListener('pointercancel', onEnd);
        layout.forEach(c => cardOf(c.id).classList.remove('is-snap-target', 'is-snapped'));
        saveLayout();
    };
    handle.addEventListener('pointermove', onMove);
    handle.addEventListener('pointerup', onEnd);
    handle.addEventListener('pointercancel', onEnd);
}

function onGripKey(item, e) {
    const delta = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[e.key];
    if (!delta) return;
    e.preventDefault();
    moveCard(item, layout.indexOf(item) + delta);
    saveLayout();
}

function onResizeKey(item, e) {
    const card = cardOf(item.id);
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') item.w = clamp(item.w + (e.key === 'ArrowRight' ? 1 : -1), MIN_COLUMNS, COLUMNS);
    else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
        const now = item.h || Math.round(card.getBoundingClientRect().height);
        item.h = clamp(now + (e.key === 'ArrowDown' ? HEIGHT_STEP : -HEIGHT_STEP), MIN_HEIGHT, MAX_HEIGHT);
    } else return;
    e.preventDefault();
    applyLayout();
    if (item.h) item.h = Math.round(card.getBoundingClientRect().height);
    saveLayout();
}

function setEditing(on) {
    document.body.classList.toggle('is-editing', on);
    $('layout-edit').textContent = on ? '완료' : '편집';
    $('layout-edit').setAttribute('aria-pressed', String(on));
    $('layout-reset').hidden = !on;
}

DEFAULT_LAYOUT.forEach(({ id }) => {
    const card = cardOf(id);
    const name = card.querySelector('.card-title').textContent;
    const button = (cls, text, label) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = cls;
        b.textContent = text;
        b.setAttribute('aria-label', label);
        card.appendChild(b);
        return b;
    };
    const itemOf = () => layout.find(c => c.id === id);
    const grip = button('card-grip', '이동', `${name} 옮기기 (방향키)`);
    const hide = button('card-hide', '숨기기', `${name} 숨기기`);
    hide.insertAdjacentHTML('afterbegin', EYE_OFF);
    hide.addEventListener('click', () => setCardHidden(itemOf(), true));
    const resize = button('card-resize', '', `${name} 크기 조절 (방향키)`);
    grip.addEventListener('pointerdown', e => { e.preventDefault(); startDrag(itemOf(), e); });
    resize.addEventListener('pointerdown', e => { e.preventDefault(); startResize(itemOf(), e); });
    grip.addEventListener('keydown', e => onGripKey(itemOf(), e));
    resize.addEventListener('keydown', e => onResizeKey(itemOf(), e));
});

$('layout-edit').addEventListener('click', () => setEditing(!document.body.classList.contains('is-editing')));
$('layout-reset').addEventListener('click', () => {
    layout = defaultLayout();
    applyLayout();
    saveLayout();
});
// 편집 중에는 카드 안의 링크로 이동하지 않음
grid.addEventListener('click', e => {
    if (document.body.classList.contains('is-editing') && e.target.closest('a')) e.preventDefault();
}, true);
// 내용이 새로 그려지거나 글자 줄이 바뀌어 카드 높이가 달라지면 쌓인 위치를 다시 맞춤
new ResizeObserver(syncRowSpans).observe(grid);
DEFAULT_LAYOUT.forEach(({ id }) => new ResizeObserver(syncRowSpans).observe(cardOf(id)));
// 키워드 게시판 카드 크기가 바뀌면(편집에서 늘리고 줄임, 화면 너비) 최근 수집한 글 수를 다시 맞춤
new ResizeObserver(() => fitBoardPosts()).observe(cardOf('card-board'));
// 주식 카드도 크기가 바뀌면 오늘 많이 움직인 종목 줄 수를 다시 맞춤
new ResizeObserver(() => fitStockMovers()).observe(cardOf('card-stocks'));
narrowScreen.addEventListener('change', applyLayout);

// ==========================================
// 게임 카드: 게임마다 한 줄 (요약은 games.js). 스도쿠는 이 기기에, 나머지는 계정에 저장한 값
// ==========================================
let seogo = null, kkachi = null, bagknight = null, submarine = null, minicar = null, skyisle = null, hole = null, blackbell = null;     // 계정에 저장한 게임의 요약 (서버에서 받기 전이나 닿지 않으면 null)
const gameRow = (href, name, art, s) => `
        <a class="game-row" href="${href}">
            ${art}
            <span class="game-text">
                <span class="game-name">${name}</span>
                <span class="game-line">${esc(s.status)}${s.mistakes ? ` · 실수 ${s.mistakes}` : ''}</span>
                ${s.playing ? `<span class="game-bar"><i style="width:${Math.round(s.progress * 100)}%"></i></span>` : ''}
                ${s.records ? `<span class="game-line">${esc(s.records)}</span>` : ''}
            </span>
            <span class="game-go">${s.playing ? '이어서' : '시작'}</span>
        </a>`;
let myGames;      // 할 수 있는 게임 (관리자가 골라 준 회원, null이면 모두). 누구인지 알기 전에는 undefined이고 그리지 않음
const plays = game => !myGames || myGames.includes(game);
function renderGames() {
    if (!window.sudokuSummary || myGames === undefined) return;
    const rows = {
        sudoku: gameRow('/games/sudoku/', '스도쿠', '<span class="game-mini" aria-hidden="true"></span>', window.sudokuSummary()),
        seogo: gameRow('/games/seogo/', '서고의 밤', '<img class="game-pic" src="/seogo/icon.webp?v=1" alt="">', seogo || { status: '새벽까지 10분 버티기' }),
        kkachi: gameRow('/games/kkachi/', '까치네 과일청', '<img class="game-pic" src="/kkachi/icon.webp?v=2" alt="">', kkachi || { status: '같은 과일끼리 합쳐 수박까지' }),
        bagknight: gameRow('/games/bagknight/', '배낭 기사', '<img class="game-pic" src="/bagknight/icon.webp?v=2" alt="">', bagknight || { status: '가방을 꾸려 붉은 용 물리치기' }),
        submarine: gameRow('/games/submarine/', '심해 잠수정', '<img class="game-pic" src="/submarine/icon.webp?v=1" alt="">', submarine || { status: '보물을 건져 더 깊은 바다로' }),
        minicar: gameRow('/games/minicar/', '거실 그랑프리', '<img class="game-pic" src="/minicar/icon.webp?v=1" alt="">', minicar || { status: '장난감 자동차로 우리 집 세 바퀴' }),
        skyisle: gameRow('/games/skyisle/', '구름섬 날씨지기', '<img class="game-pic" src="/skyisle/icon.webp?v=b99d2651" alt="">', skyisle || { status: '날씨 친구들과 무지개 샘 지키기' }),
        hole: gameRow('/games/hole/', '꿀꺽 구멍', '<img class="game-pic" src="/hole/icon.webp?v=1" alt="">', hole || { status: '딸기부터 집까지 통째로 삼키기' }),
        blackbell: gameRow('/games/blackbell/', '검은 종', '<img class="game-pic" src="/blackbell/icon.webp?v=1" alt="">', blackbell || { status: '종소리를 따라 지하로 내려가기' }),
    };
    $('games-body').innerHTML = window.gamesOrder().filter(plays).map(game => rows[game]).join('') || '<span class="empty">아직 할 수 있는 게임이 없어요. 관리자가 켜 주면 보여요.</span>';      // 게임 목록에서 바꾼 순서
}
async function loadGames() {
    myGames = (await boardViewer()).games || null;
    renderGames();
    if (!window.seogoSummary || !(await canSee('games'))) return;
    const [s, k, b, u, m, w, h, l] = await Promise.all(['seogo', 'kkachi', 'bagknight', 'submarine', 'minicar', 'skyisle', 'hole', 'blackbell'].map(game => plays(game) ? window[`${game}Summary`]() : null));
    seogo = s || seogo;
    kkachi = k || kkachi;
    bagknight = b || bagknight;
    submarine = u || submarine;
    minicar = m || minicar;
    skyisle = w || skyisle;
    hole = h || hole;
    blackbell = l || blackbell;
    renderGames();
}

// 카드 내용을 새로 그린 뒤에는 최소 높이(내용 높이)가 달라질 수 있어 높이를 다시 맞춤
function loadAll() {
    return Promise.all([loadGames(), loadBoard(), loadStocks(), loadCharger(), loadSystem(), loadAi(), loadPopular(), loadApt(), loadMemes()]).then(applyLayout);
}

renderClock();
renderEv();
loadStats().then(applyLayout);
loadAll();
applyLayout();
syncPrefs();
setInterval(() => { renderClock(); loadAll(); }, REFRESH_MS);
// 계산기에서 값을 바꾸고 돌아오면(다른 탭 포함) 다시 계산
window.addEventListener('storage', e => { if (e.key === 'evice') renderEv(); });
window.addEventListener('pageshow', e => { renderEv(); if (e.persisted) loadGames(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) { renderClock(); renderEv(); loadAll(); } });
