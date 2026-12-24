'use strict';

// 키워드 게시판 화면 (app-community.js): 인기글의 '커뮤니티 베스트'(여러 사이트 글을 한 줄기로)·'유튜브', 끝까지 읽는 화면, 안 볼 것 빼기, 모으는 곳 관리.
// 한 화면의 스크립트를 순서대로 나눈 파일 중 하나 (app.js, app-feed.js, app-view.js, app-community.js, app-admin.js, app-main.js). 전역 이름을 함께 씀

const COMMUNITY_SORT_KEY = 'community_sort';
const COMMUNITY_SORTS = [{ key: 'pop', label: '인기순' }, { key: 'rise', label: '지금 뜨는' }, { key: 'latest', label: '최신순' }];
const COMMUNITY_SHOW = 30;        // 처음 보이는 개수이자 '더 보기' 한 번에 더하는 개수
const COMMUNITY_SAVED = '*saved'; // 사이트 칩 자리의 '보관'
// open: 유튜브 카드별로 지금 보이는 개수, cat: 유튜브 카드의 분류, lists: 지금 거른 영상 (플레이어 창의 앞뒤 넘기기)
// site: 고른 사이트 칩, shown: 보이는 글 수, hide: 안 볼 것(회원마다 서버에 둠), saved: 보관한 글, articles: 읽은 글(주소 → 내용)
const community = { day: null, data: null, open: new Map(), cat: {}, lists: {}, site: '', shown: COMMUNITY_SHOW,
    hide: { boards: [], words: [] }, hideLoaded: false, saved: null, articles: new Map(), reader: null, sources: null, check: null, dirty: false };

// 유튜브·쇼츠 타일은 줄이 꽉 차게
function communityStep(key) {
    return key === 'youtube_shorts' ? 21 : 20;
}

function setCommunityDay(day) {
    community.day = day;
    community.open.clear();
    community.shown = COMMUNITY_SHOW;
    if (community.site === COMMUNITY_SAVED) community.site = '';
    loadPosts();
}
function openCommunityCard(key) {
    community.open.set(key, (community.open.get(key) || communityStep(key)) + communityStep(key));
    renderCommunityBest(true);
}

async function loadCommunityBest() {
    const feed = document.getElementById('feed');
    const day = community.day;
    let data;
    try {
        [data] = await Promise.all([withProgress(getJSON('/api/community-best' + (day ? `?day=${encodeURIComponent(day)}` : ''))), loadCommunityHide()]);
    } catch (e) {
        feed.innerHTML = '<div class="empty-card">커뮤니티 베스트를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.</div>';
        return false;
    }
    if (app.filter !== 'popular' || popularMode() === 'boards' || day !== community.day) return false;
    community.data = data;
    community.dirty = false;
    if (community.site === COMMUNITY_SAVED) await loadCommunitySaved();
    else if (community.site && !data.sources.some(s => s.key === community.site)) community.site = '';
    renderCommunityBest();
    return false;
}

// 두 화면(커뮤니티 베스트·유튜브)이 함께 쓰는 머리: 제목과 날짜, [내 게시판 | 커뮤니티 베스트 | 유튜브], 아래 줄(칩)
function communityHead(title, sub, below = '') {
    const d = community.data;
    const atOldest = !d.oldest || d.day <= d.oldest, atToday = d.day >= d.today;
    return `
        <div class="cm-head">
            <div class="cm-title-row"><h1 class="feed-title">${title}</h1>
                <div class="community-days" role="group" aria-label="날짜">
                    <button class="icon-btn" data-action="community-day" data-day="${shiftDay(d.day, -1)}" aria-label="전날" ${atOldest ? 'disabled' : ''}>${ICONS.prev}</button>
                    <b>${d.day === d.today ? '오늘' : dayLabel(d.day)}</b>
                    <button class="icon-btn" data-action="community-day" data-day="${atToday ? '' : shiftDay(d.day, 1)}" aria-label="다음날" ${atToday ? 'disabled' : ''}>${ICONS.next}</button>
                </div>
            </div>
            <span class="feed-sub">${sub}</span>
            ${popularModeSwitch()}
            ${below}
        </div>`;
}

function renderCommunityBest(keepScroll) {
    const feed = document.getElementById('feed');
    const ytMode = popularMode() === 'youtube';
    document.body.classList.add('community-mode');
    document.body.classList.toggle('community-list', !ytMode);
    document.body.classList.remove('gallery-mode');
    feed.removeAttribute('aria-busy');
    app.page = 1;
    app.totalPages = 1;
    app.renderedTotal = null;
    app.renderedPostTotal = 0;
    app.renderedUnreadIds = null;
    app.galleryRange = null;
    app.openPostIds = new Set();
    // 다시 그려도 옆으로 밀어 둔 칩 줄은 그 자리에
    const chipsLeft = feed.querySelector('.cm-chips')?.scrollLeft || 0;
    feed.innerHTML = ytMode ? youtubeCardsHtml() : communityListHtml();
    const chips = feed.querySelector('.cm-chips');
    if (chips) chips.scrollLeft = chipsLeft;
    if (!keepScroll) window.scrollTo({ top: 0 });
    document.querySelector('.fab-next').hidden = true;
    updateShortcutGuide();
}

// ==========================================
// 한 줄기 목록: 인기순·지금 뜨는·최신순, 사이트 칩, 읽은 글 흐리게
// ==========================================
function communitySort() {
    const key = storageGet(localStorage, COMMUNITY_SORT_KEY, 'pop');
    const sort = COMMUNITY_SORTS.some(s => s.key === key) ? key : 'pop';
    const d = community.data;
    // 추천 수를 모으기 전인 날은 최신순만, '지금 뜨는'은 오늘만
    if (d && !d.counted) return 'latest';
    return sort === 'rise' && d && d.day !== d.today ? 'pop' : sort;
}
// 안 볼 것에서 쓰는 이름: '싱갤', '뽐뿌 · 증권포럼'
function communityBoard(p) {
    return p.sub ? `${p.tag} · ${p.sub}` : p.tag;
}
function communityHidden(p) {
    const title = p.title.toLowerCase();
    return community.hide.boards.includes(communityBoard(p)) || community.hide.words.some(w => title.includes(w.toLowerCase()));
}
// 지금 순서에 드는 글 (오늘의 '지금 뜨는'에는 어젯밤 글도)
function communityPool() {
    const rise = communitySort() === 'rise';
    return community.data.posts.filter(p => rise ? p.rise > 0 : !p.prev);
}
function communityList() {
    if (community.site === COMMUNITY_SAVED) return community.saved || [];
    const sort = communitySort();
    const posts = communityPool().filter(p => !communityHidden(p) && (!community.site || p.src.includes(community.site)));
    if (sort === 'latest') return posts.sort((a, b) => (b.at || '').localeCompare(a.at || ''));
    return posts.sort((a, b) => b[sort] - a[sort]);
}
function communityTone(p) {
    const key = (p.src && p.src[0]) || '';
    if (key === 'todayhumor' || key === 'ou_best' || p.tag === '오유') return 'is-orange';
    return ['inven', 'bobae', 'ppomppu', 'arca'].includes(key) || /^https:\/\/(?!gall\.dcinside)/.test(p.link) ? 'is-green' : '';
}
function communityMeta(p) {
    const count = (label, n, cls) => n == null ? '' : `<span class="${cls}">${label} ${Number(n).toLocaleString('ko-KR')}</span>`;
    const time = p.day && p.day !== community.data?.today ? `${Number(p.day.slice(5, 7))}월 ${Number(p.day.slice(8, 10))}일` : `${p.prev ? '어제 ' : ''}${p.time}`;
    return `<span class="cm-tag ${communityTone(p)}">${esc(p.tag)}</span>${p.sub ? `<span class="cm-sub">${esc(p.sub)}</span>` : ''}`
        + `${time ? `<span>${esc(time)}</span>` : ''}${count('추천', p.votes, 'cm-votes')}${count('댓글', p.comments, 'cm-count')}`;
}
function communityRow(p, i) {
    return `
        <a class="cm-row${p.read ? ' is-read' : ''}" data-action="cm-open" data-index="${i}" href="${esc(safeLink(p.link))}" target="_blank" rel="noopener noreferrer">
            <span class="cm-rank">${i + 1}</span>
            <span class="cm-main"><span class="cm-name">${esc(p.title)}</span>
                <span class="cm-meta">${communityMeta(p)}${p.saved ? `<span class="cm-saved" title="보관한 글">${ICONS.star}<span class="sr-only">보관함</span></span>` : ''}</span></span>
        </a>`;
}
function communityListHtml() {
    const d = community.data, saved = community.site === COMMUNITY_SAVED;
    const posts = communityList();
    const shown = posts.slice(0, community.shown), left = posts.length - shown.length;
    const sort = communitySort();
    const seen = communityPool().filter(p => !communityHidden(p));
    const sites = d.sources.filter(s => s.key === community.site || seen.some(p => p.src.includes(s.key)));
    const chip = (key, label) => `<button class="cm-chip" data-action="cm-site" data-key="${esc(key)}" aria-pressed="${community.site === key}">${label}</button>`;
    // 이름이 같은 곳(오유 두 곳)은 긴 이름으로
    const label = s => sites.filter(x => x.tag === s.tag).length > 1 ? s.name : s.tag;
    const hides = community.hide.boards.length + community.hide.words.length;
    const chips = `
        <div class="cm-chips" role="group" aria-label="순서와 사이트">
            <span class="cm-chip is-select"><select data-action="cm-sort" aria-label="순서" ${saved || !d.counted ? 'disabled' : ''}>${COMMUNITY_SORTS
                .filter(s => s.key !== 'rise' || d.day === d.today).map(s => `<option value="${s.key}" ${s.key === sort ? 'selected' : ''}>${s.label}</option>`).join('')}</select>${ICONS.chevronDown}</span>
            ${chip('', '전체')}${sites.map(s => chip(s.key, esc(label(s)))).join('')}
            ${chip(COMMUNITY_SAVED, `${ICONS.star} 보관${d.saved_count ? ` ${d.saved_count}` : ''}`)}
            <button class="cm-chip is-tool" data-action="cm-hide-open">${hides ? `뺀 것 ${hides}` : '안 볼 것 빼기'}</button>
            ${adminPassword() ? '<button class="cm-chip is-tool" data-action="cm-sources-open">모으는 곳</button>' : ''}
        </div>`;
    const checked = d.day === d.today && d.checked_at ? ` · 마지막 확인 ${esc(d.checked_at.slice(11, 16))}` : '';
    const sub = saved ? `보관한 글 ${posts.length.toLocaleString('ko-KR')}개` : `${dayLabel(d.day)} · ${d.sources.length}곳 글 ${posts.length.toLocaleString('ko-KR')}개${checked}`;
    const empty = saved ? '보관한 글이 없어요. 글을 읽는 화면에서 별표를 누르면 여기에 모여요.'
        : !d.posts.some(p => !p.prev) && sort !== 'rise' ? '이날 모은 인기글이 없습니다.' : '보여 줄 글이 없어요. 사이트를 바꾸거나 뺀 것을 확인해 주세요.';
    return `${communityHead('커뮤니티 베스트', sub, chips)}
        ${!d.counted && !saved && posts.length ? '<p class="cm-note">이날은 추천 수를 모으기 전이라 최신순으로 보여요.</p>' : ''}
        ${posts.length ? `<div class="cm-list">${shown.map(communityRow).join('')}
            ${left > 0 ? `<button class="cm-more" data-action="cm-more">${Math.min(left, COMMUNITY_SHOW)}개 더 보기${left > COMMUNITY_SHOW ? ` <span>· ${left.toLocaleString('ko-KR')}개 남음</span>` : ''}</button>` : ''}</div>`
            : `<div class="empty-card">${empty}</div>`}
        <p class="community-foot">인기순은 사이트마다 평소 글과 견준 값이에요 · 30분마다 모으고 최근 60일까지 볼 수 있어요</p>`;
}
async function loadCommunitySaved() {
    try { community.saved = (await getJSON('/api/community-saved')).posts; } catch (e) { community.saved = community.saved || []; }
}
async function setCommunitySite(key) {
    community.site = key;
    community.shown = COMMUNITY_SHOW;
    if (key === COMMUNITY_SAVED) await withProgress(loadCommunitySaved());
    if (community.site === key) renderCommunityBest(true);
}

// ==========================================
// 위에 덮는 화면(읽기·안 볼 것): 휴대폰의 뒤로 가기로도 닫힘
// ==========================================
function openCommunityLayer(name) {
    const s = history.state || {};
    if (s.cmLayer) history.replaceState({ ...s, cmLayer: name }, '', location.href);
    else history.pushState({ ...s, navDepth: (s.navDepth || 0) + 1, cmLayer: name }, '', location.href);
    document.body.classList.add('viewer-open');   // 뒤 화면의 밀기·당겨서 새로고침을 막음
    document.documentElement.classList.add('cm-lock');   // 휴대폰은 html이 스크롤하므로 html에서 막음
}
function closeCommunityLayer() {
    if ((history.state || {}).cmLayer) history.back();   // popstate가 닫음
    else hideCommunityLayers();
}
function hideCommunityLayers() {
    const reader = document.getElementById('cm-reader'), sheet = document.getElementById('cm-sheet');
    const open = [reader, sheet].filter(el => el && !el.hidden);
    if (!open.length) return;
    open.forEach(el => { el.hidden = true; el.innerHTML = ''; });
    document.body.classList.remove('viewer-open');
    document.documentElement.classList.remove('cm-lock');
    const last = community.reader;
    community.reader = null;
    if (last) document.querySelector(`.cm-row[data-index="${last.index}"]`)?.focus({ preventScroll: true });
}
function communityLayer(id, className) {
    let el = document.getElementById(id);
    if (!el) {
        el = document.createElement('div');
        el.id = id;
        el.className = className;
        el.setAttribute('role', 'dialog');
        el.setAttribute('aria-modal', 'true');
        document.body.appendChild(el);
    }
    el.hidden = false;
    return el;
}
window.addEventListener('popstate', () => { if (!(history.state || {}).cmLayer) hideCommunityLayers(); });
if ((history.state || {}).cmLayer) history.replaceState({ ...history.state, cmLayer: null }, '', location.href);   // 읽다가 새로고침함
{
    const busy = window.appBusy;   // 앱의 당겨서 새로고침을 읽는 동안 막음
    window.appBusy = () => communityLayerOpen() || !!(busy && busy());
}
function communityLayerOpen() {
    return ['cm-reader', 'cm-sheet'].some(id => { const el = document.getElementById(id); return el && !el.hidden; });
}

// ==========================================
// 끝까지 읽는 화면
// ==========================================
function openCommunityReader(index) {
    const list = community.reader ? community.reader.list : communityList();
    const p = list[index];
    if (!p) return;
    const fresh = !community.reader;
    const label = community.site === COMMUNITY_SAVED ? '보관한 글' : COMMUNITY_SORTS.find(s => s.key === communitySort()).label;
    community.reader = { list, index, label: fresh ? label : community.reader.label };
    const el = communityLayer('cm-reader', 'cm-reader');
    el.setAttribute('aria-label', p.title);
    el.innerHTML = `
        <div class="cm-panel">
            <header class="cm-top">
                <button class="cm-icon" data-action="cm-close" aria-label="목록으로"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 5l-7 7 7 7"></path></svg></button>
                <span class="cm-pos">${esc(community.reader.label)} ${index + 1} / ${list.length.toLocaleString('ko-KR')}</span>
                <button class="cm-icon cm-star" data-action="cm-save" aria-pressed="${!!p.saved}" aria-label="보관">${ICONS.star}</button>
                <button class="cm-icon" data-action="cm-share" aria-label="공유">${ICONS.share}</button>
            </header>
            <div class="cm-body" tabindex="-1">
                <article class="cm-article">
                    <h2 class="cm-title">${esc(p.title)}</h2>
                    <div class="cm-meta" id="cm-reader-meta">${communityMeta(p)}</div>
                    <div id="cm-content" aria-live="polite"><p class="cm-wait">불러오는 중…</p></div>
                </article>
                <section class="cm-comments" id="cm-comments" hidden></section>
            </div>
            <footer class="cm-foot">
                <button class="cm-btn" data-action="cm-step" data-step="-1" ${index > 0 ? '' : 'disabled'}>‹ 이전</button>
                <a class="cm-btn is-wide" href="${esc(safeLink(p.link))}" target="_blank" rel="noopener noreferrer">원문</a>
                <button class="cm-btn is-main is-wide" data-action="cm-step" data-step="1" ${index < list.length - 1 ? '' : 'disabled'}>다음 글 ›</button>
            </footer>
        </div>`;
    if (fresh) openCommunityLayer('reader');
    el.querySelector('.cm-body').focus({ preventScroll: true });
    markCommunityRead(p);
    loadCommunityArticle(p);
}
function stepCommunityReader(step) {
    if (community.reader) openCommunityReader(community.reader.index + step);
}
function readingCommunity(p) {
    return !!community.reader && community.reader.list[community.reader.index] === p;
}
function markCommunityRead(p) {
    if (!p.read) {
        p.read = true;
        document.querySelector(`.cm-row[data-index="${community.reader.index}"]`)?.classList.add('is-read');
    }
    postJSON('/api/community-mark', { action: 'read', link: p.link }).catch(() => {});
}
async function loadCommunityArticle(p) {
    let a = community.articles.get(p.link);
    if (!a) {
        try { a = await getJSON('/api/community-read?link=' + encodeURIComponent(p.link)); } catch (e) { a = { error: '글을 불러오지 못했어요.' }; }
        if (!a.error) {
            if (community.articles.size >= 40) community.articles.delete(community.articles.keys().next().value);
            community.articles.set(p.link, a);
        }
    }
    if (a.votes != null) p.votes = a.votes;
    if (a.comments != null) p.comments = a.comments;
    if (!readingCommunity(p)) return;
    const say = (text, retry) => `<p class="cm-wait">${esc(text)}</p>${retry ? '<button class="cm-btn" data-action="cm-retry">다시 불러오기</button>' : ''}`;
    const content = document.getElementById('cm-content');
    document.getElementById('cm-reader-meta').innerHTML = communityMeta(p) + (a.author ? `<span class="cm-writer">${esc(a.author)}</span>` : '');
    if (a.outside) { content.innerHTML = say('이 사이트의 글은 원문에서 볼 수 있어요.'); return; }
    if (a.deleted) { content.innerHTML = say('삭제된 글이에요.'); return; }
    if (a.error) { content.innerHTML = say(a.error, true); return; }
    content.innerHTML = a.blocks.length ? a.blocks.map(communityBlock).join('') : say('글자가 없는 글이에요.');
    if (a.cm_outside) return renderCommunityComments(p, { error: '이 사이트의 댓글은 원문에서 볼 수 있어요.', final: true });
    if (!a.cmt && a.cm) a.cmt = { cm: a.cm, total: Math.max(a.comments || 0, a.cm.length) };
    renderCommunityComments(p, a.cmt || null);
    if (!a.cmt) loadCommunityComments(p, a);
}
async function loadCommunityComments(p, a) {
    let c;
    try { c = await getJSON('/api/community-comments?link=' + encodeURIComponent(p.link)); } catch (e) { c = { error: '댓글을 불러오지 못했어요.' }; }
    if (!c.error) a.cmt = c;
    if (readingCommunity(p)) renderCommunityComments(p, c);
}
// 글 안의 주소는 누를 수 있게 (글자는 모두 바꿔 쓴 뒤)
function communityText(text) {
    return esc(text).replace(/https?:\/\/[^\s<]+/g, url => `<a href="${url}" target="_blank" rel="noopener noreferrer">${url}</a>`).replace(/\n/g, '<br>');
}
function communityBlock(b) {
    if (b.p) return `<p>${communityText(b.p)}</p>`;
    if (b.img) return `<img class="cm-img is-waiting" src="${esc(b.img)}" alt="" loading="lazy">`;
    if (b.yt) return `<div class="cm-video"><iframe src="https://www.youtube-nocookie.com/embed/${esc(b.yt)}?playsinline=1&rel=0" title="유튜브 영상" loading="lazy"
        allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div>`;
    if (b.vid) return `<video class="cm-img" src="${esc(b.vid)}" controls playsinline preload="metadata"></video>`;
    return `<p class="cm-outside">${b.ext === 'video' ? '영상은' : '이 사진은'} 원문에서 볼 수 있어요.</p>`;
}
function renderCommunityComments(p, c) {
    const box = document.getElementById('cm-comments');
    box.hidden = false;
    const total = c && c.total != null ? c.total : p.comments;
    const head = `<h3>댓글${total != null ? ` ${Number(total).toLocaleString('ko-KR')}` : ''}</h3>`;
    if (!c) { box.innerHTML = `${head}<p class="cm-wait">불러오는 중…</p>`; return; }
    if (c.error) { box.innerHTML = `${head}<p class="cm-wait">${esc(c.error)}</p>${c.final ? '' : '<button class="cm-btn" data-action="cm-retry">다시 불러오기</button>'}`; return; }
    // 사이트가 센 수에는 지운 댓글도 들어 있어, 많이 모자랄 때만 알림
    const missing = c.total - c.cm.length;
    box.innerHTML = `${head}${missing > 20 ? `<p class="cm-outside">앞쪽 댓글 약 ${missing.toLocaleString('ko-KR')}개는 원문에서 볼 수 있어요.</p>` : ''}
        ${c.cm.length ? c.cm.map(x => `
        <div class="cm-comment"${x.d ? ` style="--depth: ${Number(x.d)}"` : ''}>
            <div class="cm-who">${x.d ? '<span aria-hidden="true">↳</span> ' : ''}<b>${esc(x.a)}</b>${x.w ? '<span class="cm-op">글쓴이</span>' : ''}<span>${esc(x.t)}</span>${x.v ? `<span class="cm-votes">추천 ${Number(x.v).toLocaleString('ko-KR')}</span>` : ''}</div>
            ${x.x ? `<div class="cm-say">${communityText(x.x)}</div>` : ''}${x.img ? `<img class="cm-con" src="${esc(x.img)}" alt="그림 댓글" loading="lazy">` : ''}
        </div>`).join('') : '<p class="cm-wait">아직 댓글이 없어요.</p>'}`;
}
// 사진은 받는 동안 자리를 잡아 두고, 못 받으면 안내로 (load·error는 위로 올라오지 않아 내려갈 때 받음)
document.addEventListener('load', e => { if (e.target.classList?.contains('cm-img')) e.target.classList.remove('is-waiting'); }, true);
document.addEventListener('error', e => {
    if (e.target.tagName === 'IMG' && e.target.matches('.cm-img, .cm-con')) e.target.outerHTML = '<p class="cm-outside">사진을 불러오지 못했어요. 원문에서 볼 수 있어요.</p>';
}, true);
async function toggleCommunitySaved(button) {
    const p = community.reader.list[community.reader.index];
    const on = !p.saved;
    let res;
    try { res = await postJSON('/api/community-mark', { action: on ? 'save' : 'unsave', link: p.link }); } catch (e) { res = {}; }
    if (!res.success) { showToast(res.message || '보관하지 못했어요'); return; }
    // 같은 글이 목록과 보관함에 따로 들어 있으므로 둘 다
    [p, ...community.data.posts, ...(community.saved || [])].forEach(x => { if (x.link === p.link) x.saved = on; });
    community.data.saved_count = res.saved_count;
    if (button.isConnected) button.setAttribute('aria-pressed', String(on));
    showToast(on ? '보관했어요. 목록 위 보관에서 볼 수 있어요' : '보관함에서 뺐어요');
    renderCommunityBest(true);
}
async function shareCommunityPost() {
    const p = community.reader.list[community.reader.index];
    if (navigator.share) {
        try { await navigator.share({ title: p.title, url: p.link }); } catch (e) { /* 공유 창을 닫음 */ }
        return;
    }
    showToast(await copyText(`${p.title}\n${p.link}`) ? '링크를 복사했습니다' : '복사하지 못했습니다');
}

// ==========================================
// 안 볼 것 빼기 (회원마다 서버에 둠, user_prefs의 community_hide)
// ==========================================
async function loadCommunityHide() {
    if (community.hideLoaded) return;
    try {
        const res = await postJSON('/api/prefs', { action: 'get', keys: ['community_hide'] });
        const saved = (res.prefs || {}).community_hide || {};
        const words = list => (Array.isArray(list) ? list : []).filter(x => typeof x === 'string' && x);
        community.hide = { boards: words(saved.boards), words: words(saved.words) };
        community.hideLoaded = !!res.success;
    } catch (e) { /* 다음에 다시 */ }
}
let communityHideTimer = null;
function saveCommunityHide() {
    clearTimeout(communityHideTimer);
    communityHideTimer = setTimeout(async () => {
        let res = {};
        try { res = await postJSON('/api/prefs', { action: 'set', key: 'community_hide', value: community.hide }); } catch (e) { /* 아래 안내 */ }
        if (!res.success) showToast('안 볼 것을 저장하지 못했어요');
    }, 400);
}
function changeCommunityHide(kind, value, on) {
    const list = community.hide[kind].filter(x => x !== value);
    if (on) list.push(value);
    community.hide[kind] = list;
    community.shown = COMMUNITY_SHOW;
    saveCommunityHide();
    renderCommunityBest(true);
}
function communityHiddenCount() {
    return communityPool().filter(communityHidden).length;
}
function openCommunityHide() {
    const el = communityLayer('cm-sheet', 'cm-sheet-wrap');
    el.setAttribute('aria-label', '안 볼 것 빼기');
    // 열어 둔 동안 순서가 바뀌지 않게 처음에 한 번만 셈
    const counts = {};
    community.data.posts.filter(p => !p.prev).forEach(p => { const b = communityBoard(p); counts[b] = (counts[b] || 0) + 1; });
    const boards = [...new Set([...Object.keys(counts).sort((a, b) => counts[b] - counts[a]), ...community.hide.boards])];
    el.innerHTML = `
        <div class="cm-sheet">
            <div class="cm-sheet-head"><h2>안 볼 것 빼기</h2><button class="cm-icon" data-action="cm-close" aria-label="닫기">${ICONS.close}</button></div>
            <p class="cm-sheet-sub">나한테만 적용돼요. 밈 계산은 그대로예요.</p>
            <h3>게시판 (글 많은 순)</h3>
            <div class="cm-sheet-list">${boards.map(b => `
                <label class="cm-line"><span><b>${esc(b)}</b><small>글 ${(counts[b] || 0).toLocaleString('ko-KR')}개</small></span>
                    <span class="switch"><input type="checkbox" data-action="cm-hide-board" data-board="${esc(b)}" aria-label="${esc(b)} 보기" ${community.hide.boards.includes(b) ? '' : 'checked'}><span class="slider"></span></span></label>`).join('')
                || '<p class="cm-wait">이날 모은 글이 없어요.</p>'}</div>
            <h3>제목에 이 낱말이 있으면 빼기</h3>
            <div class="cm-words" id="cm-words"></div>
            <form class="cm-word-form" id="cm-word-form"><input class="input" id="cm-word-input" maxlength="20" autocomplete="off" placeholder="뺄 낱말" aria-label="뺄 낱말"><button class="btn btn-outline" type="submit">더하기</button></form>
            <button class="btn btn-primary cm-sheet-done" data-action="cm-close" id="cm-hide-done"></button>
        </div>`;
    updateCommunityHide();
    openCommunityLayer('sheet');
}
function updateCommunityHide() {
    const done = document.getElementById('cm-hide-done');
    if (!done) return;
    const n = communityHiddenCount();
    done.textContent = n ? `글 ${n.toLocaleString('ko-KR')}개를 빼고 보기` : '모두 보기';
    document.getElementById('cm-words').innerHTML = community.hide.words.map(w =>
        `<button class="cm-chip is-tool" data-action="cm-word-remove" data-word="${esc(w)}" aria-label="${esc(w)} 빼지 않기">${esc(w)} ${ICONS.close}</button>`).join('');
}
function addCommunityWord() {
    const input = document.getElementById('cm-word-input');
    const word = input.value.trim().replace(/\s+/g, ' ');
    input.focus();
    if (!word) return;
    if (community.hide.words.length >= 100) { showToast('낱말은 100개까지 뺄 수 있어요'); return; }
    input.value = '';
    if (!community.hide.words.some(w => w.toLowerCase() === word.toLowerCase())) changeCommunityHide('words', word, true);
    updateCommunityHide();
}

// ==========================================
// 모으는 곳 (관리 화면의 '커뮤니티' 칸)
// ==========================================
async function communitySourcesRequest(body, button) {
    const password = adminPassword();
    if (!password) { needPassword(); return null; }
    if (button) button.disabled = true;
    try {
        const res = await postJSON('/api/community-sources', { ...body, password });
        if (!res.success) { if (res.message) showCommunitySourceError(res.message); return null; }
        if (res.sources) community.sources = res;
        if (body.action !== 'list' && body.action !== 'check') community.dirty = true;
        return res;
    } catch (e) {
        showCommunitySourceError('요청하지 못했어요. 잠시 후 다시 해 주세요.');
        return null;
    } finally {
        if (button && button.isConnected) button.disabled = false;
    }
}
function showCommunitySourceError(message) {
    const el = document.getElementById('cm-src-error');
    if (el) { el.textContent = message; el.hidden = false; } else showToast(message);
}
async function loadCommunitySources() {
    if (await communitySourcesRequest({ action: 'list' })) renderCommunitySources();
}
function sinceText(at) {
    const minutes = Math.floor((Date.now() - new Date(at.replace(' ', 'T')).getTime()) / 60000);
    if (minutes < 2) return '방금 확인';
    if (minutes < 60) return `${minutes}분 전 확인`;
    return minutes < 1440 ? `${Math.floor(minutes / 60)}시간 전 확인` : `${Math.floor(minutes / 1440)}일 전 확인`;
}
function sourceState(s) {
    if (s.blocked && !s.enabled) return `<span class="cm-bad">${esc(s.blocked)} 그래서 껐어요.</span>`;
    if (!s.enabled) return esc(s.note || '꺼 둠');
    if (s.error) return `<span class="cm-bad">못 읽었어요: ${esc(s.error)}</span>`;
    return `${s.every >= 60 ? `${s.every / 60}시간` : `${s.every}분`}마다 · ${s.at ? sinceText(s.at) : '곧 확인해요'}`;
}
const COMMUNITY_MIN_VOTES = [[0, '개념글 모두'], [30, '추천 30부터'], [50, '추천 50부터']];
function sourceRow(s) {
    const d = community.sources;
    const waited = s.since ? Math.floor((new Date(d.today) - new Date(s.since)) / 86400000) : 0;
    const wait = s.in_memes ? (waited >= d.wait_days ? '밈 계산에 넣고 있어요' : `${d.wait_days - waited}일 뒤부터 밈 계산에 넣어요`) : '';
    return `
        <div class="cm-src">
            <label class="cm-line"><span><b>${esc(s.name)}</b><small>${sourceState(s)}</small></span>
                <span class="switch"><input type="checkbox" data-action="cm-src-toggle" data-key="${esc(s.key)}" aria-label="${esc(s.name)} 모으기" ${s.enabled ? 'checked' : ''}><span class="slider"></span></span></label>
            ${s.group === 'gallery' ? `<div class="cm-src-more">
                <select class="select" data-action="cm-src-min" data-key="${esc(s.key)}" aria-label="${esc(s.name)} 추천 기준">${COMMUNITY_MIN_VOTES.map(([n, t]) => `<option value="${n}" ${n === s.min_votes ? 'selected' : ''}>${t}</option>`).join('')}</select>
                <label class="cm-check"><input type="checkbox" data-action="cm-src-memes" data-key="${esc(s.key)}" ${s.in_memes ? 'checked' : ''}>밈 계산에도</label>
                <button class="btn btn-outline btn-small btn-danger" data-action="cm-src-remove" data-key="${esc(s.key)}">빼기</button>
                ${wait ? `<small>${wait}</small>` : ''}</div>` : ''}
        </div>`;
}
function renderCommunitySources() {
    const box = document.getElementById('cm-sources'), d = community.sources;
    if (!box || !d) return;
    const typed = document.getElementById('cm-gallery-input')?.value || '';
    const group = name => d.sources.filter(s => s.group === name);
    const c = community.check;
    box.innerHTML = `
        ${d.collecting ? '' : '<p class="cm-note">이 서버는 모으기를 꺼 두었어요 (MEMES=0). 켜고 꺼도 새 글은 모이지 않아요.</p>'}
        <p class="login-error" id="cm-src-error" role="alert" hidden></p>
        <section class="settings-card"><span class="settings-label">지금 모으는 곳</span>
            <div class="cm-sheet-list">${[...group('now'), ...group('gallery')].map(sourceRow).join('')}</div></section>
        <section class="settings-card"><span class="settings-label">디시 갤러리 더하기</span>
            <span class="settings-hint">주소를 붙이면 개념글이 얼마나 올라오는지 먼저 보여 줘요. ${d.max_galleries}곳까지 더할 수 있어요.</span>
            <form class="add-row" id="cm-gallery-form"><input id="cm-gallery-input" class="input" maxlength="300" autocomplete="off" aria-label="갤러리 주소" placeholder="gall.dcinside.com/board/lists/?id=…" value="${esc(typed)}">
                <button class="btn btn-outline" type="submit">확인</button></form>
            ${c ? `<div class="cm-check-card">
                <div class="cm-line"><span><b>${esc(c.full_name)}</b><small>모아도 되는 곳 · 개념글 하루 약 ${esc(perDay(c.per_day[c.min]))}</small></span><span class="cat-status cat-ok">확인됨</span></div>
                ${c.posts.map(p => `<div class="cm-line is-post"><span><b>${esc(p.title)}</b><small><span class="cm-votes">추천 ${p.votes ?? 0}</span> <span class="cm-count">댓글 ${p.comments ?? 0}</span></small></span></div>`).join('')}</div>
            <label class="settings-label" for="cm-gallery-name">목록에 보일 이름</label>
            <input class="input" id="cm-gallery-name" maxlength="10" value="${esc(c.name)}">
            <span class="settings-label">얼마나 추천받은 글부터</span>
            <div class="popular-periods cm-seg" role="group" aria-label="추천 기준">${COMMUNITY_MIN_VOTES.map(([n, t]) => `<button class="popular-period" data-action="cm-check-min" data-min="${n}" aria-pressed="${c.min === n}">${t}</button>`).join('')}</div>
            <label class="cm-line"><span><b>밈 계산에도 넣기</b><small>기록이 ${d.wait_days}일 쌓인 뒤부터 세요. 뜬 말의 제목 몇 개는 뜻풀이 AI로 보내요.</small></span>
                <span class="switch"><input type="checkbox" data-action="cm-check-memes" aria-label="밈 계산에도 넣기" ${c.memes ? 'checked' : ''}><span class="slider"></span></span></label>
            <button class="btn btn-primary" data-action="cm-src-add">이 갤러리 모으기</button>` : ''}</section>
        <section class="settings-card"><span class="settings-label">더할 수 있는 곳</span>
            <span class="settings-hint">인기글 목록 한 쪽만 읽어요. 사이트가 거절하면 저절로 꺼져요. 밈 계산에는 넣지 않아요.</span>
            <div class="cm-sheet-list">${group('more').map(sourceRow).join('')}</div></section>`;
}
function perDay(n) {
    return n >= 1 || !n ? `${Math.round(n)}개` : '1개 안 됨';
}
async function checkCommunityGallery() {
    const input = document.getElementById('cm-gallery-input'), button = input.form.querySelector('button');
    if (!input.value.trim()) { input.focus(); return; }
    document.getElementById('cm-src-error').hidden = true;
    community.check = null;
    button.textContent = '확인 중…';
    const res = await communitySourcesRequest({ action: 'check', input: input.value.trim() }, button);
    if (button.isConnected) button.textContent = '확인';
    if (!res) return;
    community.check = { ...res.gallery, min: 0, memes: false };
    renderCommunitySources();
}
async function toggleCommunitySource(input) {
    const s = community.sources.sources.find(x => x.key === input.dataset.key);
    if (!input.checked && s.memes && !confirm(`${s.name}은(는) 밈 계산에도 쓰여요. 끄면 밈도 줄어들어요. 끌까요?`)) { input.checked = true; return; }
    if (await communitySourcesRequest({ action: 'toggle', key: s.key, on: input.checked }, input)) {
        renderCommunitySources();
        if (input.checked) setTimeout(loadCommunitySources, 5000);   // 켜자마자 한 번 모은 결과
    } else input.checked = !input.checked;
}
// 관리 화면을 닫을 때 바뀐 것이 있으면 목록을 다시 받음
function communitySettingsClosed() {
    community.check = null;
    if (community.dirty && document.body.classList.contains('community-mode')) loadPosts();
}

// ==========================================
// 누르기·고르기 (app-main.js가 'cm-'으로 시작하는 일을 모두 넘김)
// ==========================================
async function communityAction(action, el, e) {
    if (action === 'cm-open') {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;   // Ctrl·가운데 클릭은 원문을 새 탭으로
        e.preventDefault();
        openCommunityReader(Number(el.dataset.index));
    } else if (action === 'cm-step') stepCommunityReader(Number(el.dataset.step));
    else if (action === 'cm-close') closeCommunityLayer();
    else if (action === 'cm-retry') openCommunityReader(community.reader.index);
    else if (action === 'cm-save') toggleCommunitySaved(el);
    else if (action === 'cm-share') shareCommunityPost();
    else if (action === 'cm-site') setCommunitySite(el.dataset.key);
    else if (action === 'cm-more') { community.shown += COMMUNITY_SHOW; renderCommunityBest(true); }
    else if (action === 'cm-hide-open') openCommunityHide();
    else if (action === 'cm-word-remove') { changeCommunityHide('words', el.dataset.word, false); updateCommunityHide(); }
    else if (action === 'cm-sources-open') { app.settingsTab = 'community'; setSettingsOpen(true); }
    else if (action === 'cm-check-min') { community.check.min = Number(el.dataset.min); keepGalleryName(); renderCommunitySources(); }
    else if (action === 'cm-src-add') {
        keepGalleryName();
        const c = community.check;
        const res = await communitySourcesRequest({ action: 'add', gallery: c.gallery, path: c.path, name: c.name, min_votes: c.min, in_memes: c.memes }, el);
        if (!res) return;
        community.check = null;
        document.getElementById('cm-gallery-input').value = '';
        renderCommunitySources();
        showToast(`${c.name}을(를) 모으기 시작했어요`);
        setTimeout(loadCommunitySources, 5000);
    } else if (action === 'cm-src-remove') {
        const s = community.sources.sources.find(x => x.key === el.dataset.key);
        if (confirm(`${s.name}을(를) 뺄까요? 그곳에서 모은 글 목록도 지워져요. 보관한 글은 남아요.`)
            && await communitySourcesRequest({ action: 'remove', key: s.key }, el)) renderCommunitySources();
    }
}
function keepGalleryName() {
    const input = document.getElementById('cm-gallery-name');
    if (input && community.check) community.check.name = input.value;
}
async function communityChange(el) {
    const action = el.dataset.action;
    if (action === 'cm-sort') {
        storageSet(localStorage, COMMUNITY_SORT_KEY, el.value);
        community.shown = COMMUNITY_SHOW;
        renderCommunityBest(true);
    } else if (action === 'cm-hide-board') {
        changeCommunityHide('boards', el.dataset.board, !el.checked);
        updateCommunityHide();
    } else if (action === 'cm-src-toggle') toggleCommunitySource(el);
    else if (action === 'cm-check-memes') community.check.memes = el.checked;
    else if (action === 'cm-src-min' || action === 'cm-src-memes') {
        const body = action === 'cm-src-min' ? { min_votes: Number(el.value) } : { in_memes: el.checked };
        await communitySourcesRequest({ action: 'update', key: el.dataset.key, ...body }, el);
        renderCommunitySources();
    }
}
function communitySubmit(form) {
    if (form.id === 'cm-word-form') addCommunityWord();
    else if (form.id === 'cm-gallery-form') checkCommunityGallery();
    else return false;
    return true;
}
// 읽는 화면: ←·→(A·D)로 앞뒤 글, Esc로 닫기. 처리했으면 true
function communityKey(e) {
    if (!communityLayerOpen()) return false;
    const inside = selector => e.target instanceof Element && !!e.target.closest(selector);
    const step = community.reader && !inside('input, textarea, select, video') ? mediaStep(e) : 0;
    if (e.key === 'Escape') closeCommunityLayer();
    else if (step) stepCommunityReader(step);
    else return e.key !== 'Enter' && e.key !== 'Tab' && !inside('input, textarea, select');   // 뒤 화면의 단축키는 쓰지 않음
    e.preventDefault();
    return true;
}

// ==========================================
// 유튜브
// ==========================================
function youtubeCardsHtml() {
    const cards = community.data.cards.filter(c => c.count);
    const total = cards.reduce((n, c) => n + c.count, 0);
    // 썸네일 아래: 시각 · 채널 이름
    const meta = p => `<span class="community-meta"><span>${esc(p.time)}</span>${p.board ? `<span class="community-channel">${esc(p.board)}</span>` : ''}</span>`;
    const row = (p, c, i) => {
        const id = youtubeId(p.link);
        const play = id ? ` data-action="yt-play" data-key="${esc(c.key)}" data-index="${i}"` : '';
        // 쇼츠: 세로 썸네일 타일
        if (c.key === 'youtube_shorts') return `
        <a class="community-short"${play} href="${id ? `https://www.youtube.com/shorts/${esc(id)}` : esc(safeLink(p.link))}" target="_blank" rel="noopener noreferrer" title="${esc(p.title)}">
            ${id ? `<img class="community-short-thumb" src="https://i.ytimg.com/vi/${esc(id)}/hqdefault.jpg" alt="" loading="lazy">` : '<span class="community-short-thumb"></span>'}
            <span class="community-short-title">${esc(p.title)}</span>
            <span class="community-short-meta">${esc(p.time)}${p.board ? ` · ${esc(p.board)}` : ''}</span>
        </a>`;
        return `
        <a class="community-row is-video"${play} href="${esc(safeLink(p.link))}" target="_blank" rel="noopener noreferrer">
            ${id ? `<img class="community-thumb" src="https://i.ytimg.com/vi/${esc(id)}/hqdefault.jpg" alt="" loading="lazy">` : '<span class="community-thumb"></span>'}
            <span class="community-main"><span class="community-title">${esc(p.title)}</span>${meta(p)}</span>
        </a>`;
    };
    // 분류 칩 (많은 순, 그날 있는 분류만)
    const catChips = (c, cat) => {
        const counts = {};
        c.posts.forEach(p => { counts[p.category] = (counts[p.category] || 0) + 1; });
        const names = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
        if (names.length < 2) return '';
        const chip = (name, label, n) => `<button class="community-cat" data-action="community-cat" data-key="${esc(c.key)}" data-cat="${esc(name)}" aria-pressed="${cat === name}">${esc(label)} <span>${n}</span></button>`;
        return `<div class="community-cats" role="group" aria-label="분류">${chip('', '전체', c.posts.length)}${names.map(n => chip(n, n, counts[n])).join('')}</div>`;
    };
    const card = c => {
        const limit = community.open.get(c.key) || communityStep(c.key);
        let cat = community.cat[c.key] || '';
        if (cat && !c.posts.some(p => p.category === cat)) cat = '';
        const posts = cat ? c.posts.filter(p => p.category === cat) : c.posts;
        community.lists[c.key] = posts;
        const shown = posts.slice(0, limit);
        const left = posts.length - shown.length;
        const add = Math.min(left, communityStep(c.key));
        return `
        <section class="popular-card is-wide" aria-label="${esc(c.name)}">
            <div class="popular-card-head">
                <h2 class="popular-board">${esc(c.name)} <span class="community-count">${posts.length.toLocaleString('ko-KR')}개</span></h2>
                <a class="link-btn popular-more" href="${esc(c.home)}" target="_blank" rel="noopener noreferrer">사이트에서 보기${ICONS.next}</a>
            </div>
            ${catChips(c, cat)}
            <div class="${c.key === 'youtube_shorts' ? 'community-shorts' : 'community-videos'}">${shown.map((p, i) => row(p, c, i)).join('')}</div>
            ${left > 0 ? `<button class="community-more" data-action="community-more" data-key="${esc(c.key)}">${add}개 더 보기${left > add ? `<span class="community-more-left"> · ${left.toLocaleString('ko-KR')}개 남음</span>` : ''}</button>` : ''}
        </section>`;
    };
    return `${communityHead('유튜브', `${dayLabel(community.data.day)} · 한국 유튜브 인기 목록에 오른 영상, 최신 순 · ${total.toLocaleString('ko-KR')}개`)}
        ${cards.length ? `<div class="popular-grid">${cards.map(card).join('')}</div>` : '<div class="empty-card">이날 모은 유튜브 영상이 없습니다.</div>'}
        <p class="community-foot">영상을 누르면 가운데 창에서 바로 재생해요 (←·→로 앞뒤, Esc로 닫기, Ctrl+클릭은 새 탭) · 세로 영상은 쇼츠로 · 분류는 영상에 붙은 유튜브 분류 · 3시간마다 받음 · 최근 60일까지</p>`;
}

// 유튜브 플레이어 창: 누른 영상을 가운데 창에서 바로 재생 (쇼츠는 세로, 나머지는 가로). ←·→로 앞뒤, Esc·바깥·✕로 닫음
const ytPlayer = { key: '', index: -1 };
function youtubePlayerOpen() {
    const el = document.getElementById('yt-player');
    return !!el && !el.hidden;
}
function openYoutubePlayer(key, index) {
    const list = community.lists[key] || [];
    if (index < 0 || index >= list.length) return;
    const p = list[index];
    const id = youtubeId(p.link);
    if (!id) return;
    ytPlayer.key = key;
    ytPlayer.index = index;
    let el = document.getElementById('yt-player');
    if (!el) {
        el = document.createElement('div');
        el.id = 'yt-player';
        el.className = 'yt-player';
        el.setAttribute('role', 'dialog');
        el.setAttribute('aria-modal', 'true');
        document.body.appendChild(el);
    }
    const short = key === 'youtube_shorts';
    const page = short ? `https://www.youtube.com/shorts/${id}` : `https://www.youtube.com/watch?v=${id}`;
    el.setAttribute('aria-label', p.title);
    el.innerHTML = `
        <div class="yt-box${short ? ' is-short' : ''}">
            <div class="yt-top"><span class="yt-pos">${index + 1} / ${list.length}</span><button class="yt-close" data-action="yt-close" aria-label="닫기">✕</button></div>
            <div class="yt-frame"><iframe src="https://www.youtube-nocookie.com/embed/${esc(id)}?autoplay=1&playsinline=1&rel=0" title="${esc(p.title)}"
                allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div>
            <div class="yt-info">
                <div class="yt-text"><div class="yt-title">${esc(p.title)}</div><div class="yt-meta">${esc(p.time)}${p.board ? ` · ${esc(p.board)}` : ''}${p.category ? ` · ${esc(p.category)}` : ''}</div></div>
                <div class="yt-actions">
                    <button class="yt-btn" data-action="yt-step" data-step="-1" ${index > 0 ? '' : 'disabled'} aria-label="이전 영상">‹ 이전</button>
                    <button class="yt-btn" data-action="yt-step" data-step="1" ${index < list.length - 1 ? '' : 'disabled'} aria-label="다음 영상">다음 ›</button>
                    <a class="yt-btn" href="${esc(page)}" target="_blank" rel="noopener noreferrer">유튜브에서 보기</a>
                </div>
            </div>
        </div>`;
    el.hidden = false;
    document.body.classList.add('yt-open');
}
function stepYoutubePlayer(step) {
    openYoutubePlayer(ytPlayer.key, ytPlayer.index + step);
}
function closeYoutubePlayer() {
    const el = document.getElementById('yt-player');
    if (!el) return;
    el.hidden = true;
    el.innerHTML = '';   // 창을 비워 재생도 멈춤
    document.body.classList.remove('yt-open');
}
// 유튜브 카드의 분류 필터 (카드마다, 날짜를 넘겨도 유지)
function setCommunityCat(key, cat) {
    community.cat[key] = cat;
    community.open.delete(key);
    renderCommunityBest(true);
}
function youtubeId(link) {
    const m = /[?&]v=([\w-]{6,})/.exec(link || '');
    return m ? m[1] : '';
}
function shiftDay(day, step) {
    const d = new Date(day + 'T12:00:00');
    d.setDate(d.getDate() + step);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function dayLabel(day) {
    const d = new Date(day + 'T12:00:00');
    return `${d.getMonth() + 1}월 ${d.getDate()}일 (${'일월화수목금토'[d.getDay()]})`;
}
