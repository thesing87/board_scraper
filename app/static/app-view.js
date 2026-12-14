'use strict';

// 키워드 게시판 화면 (app-view.js): 단축키 안내, 정렬·페이지, 글 목록 불러오기, 댓글 칸, 검색, 새 글 확인.
// 한 화면의 스크립트를 순서대로 나눈 파일 중 하나 (app.js, app-feed.js, app-view.js, app-admin.js, app-main.js). 전역 이름을 함께 씀

// ==========================================
// 단축키 안내 (데스크톱 사이드바 아래): 지금 화면에서 쓸 수 있는 키만 진하게
// ==========================================
function updateShortcutGuide() {
    const guide = document.getElementById('shortcut-guide');
    if (!guide) return;
    const viewer = document.getElementById('media-viewer');
    const where = viewer && !viewer.hidden ? 'viewer' : isGalleryView() ? 'gallery' : 'list';
    guide.querySelectorAll('[data-keys]').forEach(row => {
        row.classList.toggle('is-off', !row.dataset.keys.split(' ').includes(where));
    });
}

function toggleShortcutGuide() {
    const guide = document.getElementById('shortcut-guide');
    const closed = !guide.classList.contains('is-closed');
    guide.classList.toggle('is-closed', closed);
    guide.querySelector('.keys-toggle').setAttribute('aria-expanded', String(!closed));
    storageSet(localStorage, KEYS_STORAGE_KEY, closed ? '1' : '0');
}

function renderPageSelect(page, totalPages, label) {
    // 원하는 페이지로 바로 이동하는 선택 상자 ("3 / 11" 형태)
    const options = Array.from({ length: totalPages }, (_, i) =>
        `<option value="${i + 1}" ${i + 1 === page ? 'selected' : ''}>${i + 1}</option>`).join('');
    return `
        <span class="page-jump">
            <select class="page-select" data-action="go-page" aria-label="${label}">${options}</select>
            <span class="page-total">/ ${totalPages}</span>
        </span>`;
}

function renderSortSelect() {
    const current = currentSort().key;
    return `<select class="page-select sort-select" data-action="set-sort" aria-label="정렬">
        ${SORTS.map(s => `<option value="${s.key}" ${s.key === current ? 'selected' : ''}>${s.label}</option>`).join('')}
    </select>`;
}

function renderPagerMini(page, totalPages, empty) {
    if (empty) return '';
    return `
        <nav class="pager-mini" aria-label="페이지 이동">
            <button class="icon-btn" data-action="page" data-target="prev" aria-label="이전 페이지" ${page <= 1 ? 'disabled' : ''}>${ICONS.prev}</button>
            ${renderPageSelect(page, totalPages, '페이지 선택')}
            <button class="icon-btn" data-action="page" data-target="next" aria-label="다음 페이지" ${page >= totalPages ? 'disabled' : ''}>${ICONS.next}</button>
        </nav>`;
}

// 맨 아래 페이지 선택: 기본 선택 상자는 아래로 펼쳐져 화면 밖으로 잘리므로, 버튼 위쪽으로 열리는 목록으로 직접 그림
function renderPageMenu(page, totalPages) {
    const options = Array.from({ length: totalPages }, (_, i) => `
        <button class="page-menu-option" role="option" data-action="pick-page" data-page="${i + 1}" aria-selected="${i + 1 === page}">${i + 1}</button>`).join('');
    return `
        <span class="page-jump">
            <span class="page-menu">
                <button class="page-select page-menu-btn" data-action="toggle-page-menu" aria-haspopup="listbox" aria-expanded="false" aria-label="페이지 선택 (아래)">
                    ${page}<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 15l6-6 6 6"></path></svg>
                </button>
                <span class="page-menu-list" role="listbox" aria-label="페이지" hidden>${options}</span>
            </span>
            <span class="page-total">/ ${totalPages}</span>
        </span>`;
}

function setPageMenuOpen(menu, open) {
    const list = menu.querySelector('.page-menu-list');
    list.hidden = !open;
    menu.querySelector('.page-menu-btn').setAttribute('aria-expanded', String(open));
    if (open) {
        // 현재 페이지가 목록 가운데쯤 보이도록
        const current = list.querySelector('[aria-selected="true"]');
        if (current) list.scrollTop = current.offsetTop - list.clientHeight / 2 + current.offsetHeight / 2;
    }
}

function closePageMenus(except) {
    document.querySelectorAll('.page-menu').forEach(menu => { if (menu !== except) setPageMenuOpen(menu, false); });
}

// ---------- 글 공유 ----------
// 공유 버튼을 누르면 무엇을 보낼지 고르는 목록: '원문 보내기'(에펨코리아·디시 원래 글 주소) 또는
// '이 글 보내기'(이 게시판 페이지에서 그 글을 여는 주소, /board/#post-글ID). 고르면 휴대폰 공유 창(navigator.share, https에서만)을 띄우고,
// 공유 창이 없는 브라우저에서는 제목과 주소를 복사
function sharePostInfo(postId, kind) {
    const card = document.getElementById('post-' + postId);
    const title = card ? card.querySelector('.post-title').textContent.trim() : '';
    // 게시판 페이지 주소(지금은 /board/) 그대로에 #post-글ID
    if (kind === 'dashboard') return { url: `${location.origin}${location.pathname}#post-${postId}`, title };
    const link = card && card.querySelector('.btn-original.top');
    const url = link && link.getAttribute('href') !== '#' ? link.href : originalUrl(postId);
    return { url, title };
}

function sharePost(button) {
    const wrap = button.closest('.share-wrap');
    const open = wrap.querySelector('.share-menu');
    closeShareMenus();
    if (open) return;  // 열려 있던 목록을 다시 누르면 닫기만
    const id = esc(button.dataset.postId);
    wrap.insertAdjacentHTML('beforeend', `
        <span class="share-menu" role="menu">
            <button class="view-more-option" role="menuitem" data-action="share-link" data-kind="original" data-post-id="${id}">
                <span>원문 보내기</span><span class="share-hint">원래 사이트 글</span></button>
            <button class="view-more-option" role="menuitem" data-action="share-link" data-kind="dashboard" data-post-id="${id}">
                <span>이 글 보내기</span><span class="share-hint">키워드 모니터에서 열기</span></button>
        </span>`);
    button.setAttribute('aria-expanded', 'true');
}

async function shareLink(postId, kind) {
    const { url, title } = sharePostInfo(postId, kind);
    closeShareMenus();
    if (navigator.share) {
        try { await navigator.share({ title, url }); } catch (e) { /* 공유 창을 닫음 */ }
        return;
    }
    showToast(await copyText(title ? `${title}\n${url}` : url) ? '링크를 복사했습니다' : '복사하지 못했습니다');
}

function closeShareMenus(except) {
    document.querySelectorAll('.share-menu').forEach(menu => {
        if (menu.closest('.share-wrap') === except) return;
        menu.closest('.share-wrap').querySelector('.share-btn').setAttribute('aria-expanded', 'false');
        menu.remove();
    });
}

// ---------- 게시판 공유 ----------
// 지금 보는 게시판·묶음·전체를 여는 주소 (/board/#board-게시판ID, #folder-묶음ID, 전체는 /board/).
// 받은 사람이 열면 그 게시판의 기본 보기(안 읽은 글 → 새 댓글 → 모든 글)로 열림 (handlePostAnchor)
function boardShareInfo() {
    const group = findGroup(app.activeKey), folder = findFolder(app.activeKey);
    const base = `${location.origin}${location.pathname}`;
    const name = group ? group.name : folder ? folder.name : '전체 게시판';
    const url = group ? `${base}#board-${group.id}` : folder ? `${base}#folder-${folder.id}` : base;
    return { url, title: `${name} · 키워드 모니터` };
}

async function shareBoard() {
    const { url, title } = boardShareInfo();
    if (navigator.share) {
        try { await navigator.share({ title, url }); } catch (e) { /* 공유 창을 닫음 */ }
        return;
    }
    showToast(await copyText(url) ? '게시판 주소를 복사했습니다' : '복사하지 못했습니다');
}
const BOARD_SHARE_BUTTON = `<button class="btn btn-outline btn-small board-share-btn" data-action="share-board" title="이 게시판 주소 공유" aria-label="이 게시판 주소 공유">${ICONS.share}<span>공유</span></button>`;

// 클립보드 API도 https에서만 되므로, 안 되면 숨긴 입력칸을 골라 복사하는 예전 방식으로
async function copyText(text) {
    try {
        await navigator.clipboard.writeText(text);
        return true;
    } catch (e) {
        const area = document.createElement('textarea');
        area.value = text;
        area.setAttribute('readonly', '');
        area.style.cssText = 'position:fixed;top:0;left:0;opacity:0;';
        document.body.appendChild(area);
        area.select();
        let ok = false;
        try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
        area.remove();
        return ok;
    }
}

// 화면 아래 가운데에 잠깐 뜨는 안내
let toastTimer = null;
function showToast(message) {
    let toast = document.getElementById('toast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'toast';
        toast.className = 'toast';
        toast.setAttribute('role', 'status');
        document.body.appendChild(toast);
    }
    toast.textContent = message;
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, 2000);
}

// 보기 탭 끝 '더보기' 목록 (보관함·삭제됨)
function setViewMoreOpen(box, open) {
    box.querySelector('.view-more-list').hidden = !open;
    box.querySelector('.view-more-btn').setAttribute('aria-expanded', String(open));
}
function closeViewMore(except) {
    document.querySelectorAll('.view-more').forEach(box => { if (box !== except) setViewMoreOpen(box, false); });
}

function renderPager(page, totalPages) {
    return `
        <nav class="pager" aria-label="페이지 이동">
            <button class="btn btn-outline" data-action="page" data-target="prev" ${page <= 1 ? 'disabled' : ''}>이전</button>
            ${renderPageMenu(page, totalPages)}
            <button class="btn btn-primary" data-action="page" data-target="next" ${page >= totalPages ? 'disabled' : ''}>다음 페이지</button>
        </nav>`;
}

function feedSubText(total) {
    if (total === undefined) total = app.renderedPostTotal;
    // 인기순은 뒤에 표시하고, 기간을 정했으면 그 기간에 수집한 글 수도 (예: 최근 일주일 인기순 12개)
    const sortNote = !isPopular() ? '' : currentSort().days
        ? ` · 최근 ${currentSort().label.replace('인기 · ', '')} 인기순 ${total}개` : ' · 인기순';
    if (app.searchQuery) {
        const scope = searchScope();
        const period = SEARCH_PERIODS.find(p => p.days === app.searchDays);
        return `${scope ? `'${esc(scope.name)}'에서` : '모든 게시판에서'} ${total}건`
            + (period && period.days ? ` · 최근 ${period.label}` : '') + (isPopular() ? ` · ${currentSort().label}` : '');
    }
    if (isFmSavedView()) return `에펨코리아에서 보관한 글 ${total}개${fmSavedBoardName() === null ? ' · 게시판별' : ''} · 최근 보관 순`;
    const summary = viewSummary(app.activeKey);
    if (!summary) return '';
    const unread = summary.unread_count;
    const group = findGroup(app.activeKey);
    const folder = findFolder(app.activeKey);
    // 수집하는 키워드만 (예전 에펨코리아 키워드는 빼고. 에펨코리아는 제목 아래 '에펨코리아에서 보기' 줄로).
    // 여러 사이트 키워드가 남아 있으면 키워드마다 사이트를 붙여 구분
    const collected = group ? group.members.filter(m => boardSite(m.board) !== 'fmkorea') : [];
    const mixed = new Set(collected.map(m => boardSite(m.board))).size > 1;
    const memberLabel = m => (mixed ? esc(siteLabel(boardSite(m.board)).short) + ' ' : '')
        + esc(m.keyword) + (m.paused ? ' (일시정지)' : '');
    const label = group ? (collected.length ? `키워드 ${collected.map(memberLabel).join(', ')}` : '수집하는 키워드 없음')
        : folder ? `${esc(folder.name)} 묶음의 모든 게시판` : '모든 게시판';
    if (app.filter === 'unread') return unread ? `${label} · 안 읽은 새 글 <strong>${unread}개</strong>` : '안 읽은 글을 모두 읽었습니다';
    if (app.filter === 'comments') return summary.comment_count
        ? `${label} · 읽은 뒤 새 댓글이 달린 글 <strong>${summary.comment_count}개</strong> · 최근 댓글 순` : '새 댓글을 모두 확인했습니다';
    if (app.filter === 'video' || app.filter === 'image') {
        // 모아보기: 미디어 개수와 지금 페이지의 범위 (예: 이미지 147개 중 13–24)
        const range = app.galleryRange && total ? ` 중 ${app.galleryRange[0]}–${app.galleryRange[1]}` : '';
        const period = isPopular() ? ` · ${currentSort().days ? `최근 ${currentSort().label.replace('인기 · ', '')} ` : ''}인기순` : '';
        return `${label} · ${app.filter === 'image' ? '이미지' : '동영상'} ${total}개${range}${period}`;
    }
    if (app.filter === 'deleted') return `${label} · 원문이 삭제된 글 ${summary.deleted_count}개${sortNote || ' · 최근 삭제 순'}`;
    if (app.filter === 'saved') return `${label} · 보관한 글 ${summary.saved_count}개${sortNote || ' · 최근 보관 순'}`;
    return `${label} · ${summary.total}개 글${unread ? ` · <strong>새 글 ${unread}</strong>` : ''}${sortNote}`;
}

function renderFeedSub() {
    // 읽음 처리로 안 읽은 수가 바뀌면 제목 아래 요약과 '모두 읽음' 버튼만 갱신 (FM키워드는 글 목록이 아니라 그대로)
    if (isFmView()) return;
    const sub = document.querySelector('.feed-sub');
    if (sub && !app.searchQuery) sub.innerHTML = feedSubText();
    const btn = document.querySelector('[data-action="mark-all-read"]');
    const summary = viewSummary(app.activeKey);
    if (btn && summary) btn.hidden = app.searchQuery || pendingCount(summary) === 0;
}

// 검색 중이면 검색 결과, 아니면 '게시판|보기' (응답이 늦게 와서 다른 화면을 덮어쓰지 않게 비교용)
function currentViewKey() {
    const search = `search:${app.searchQuery}|${searchScope() ? app.activeKey : ''}|${app.searchDays}`;
    return (app.searchQuery ? search : app.activeKey + '|' + app.filter + (isFmSavedView() ? '|' + fmSavedBoardKey() : '')) + '|' + currentSort().key;
}

// 지금 화면에 쓰는 정렬: 안 읽은 글(읽는 중 순서가 밀리지 않게)·새 댓글(최근 댓글 순) 보기는 항상 그 보기의 순서
function sortable() { return !!app.searchQuery || (!isFmSavedView() && !['unread', 'comments', 'popular'].includes(app.filter)); }
function currentSort() {
    return (sortable() && SORTS.find(s => s.key === app.sort)) || SORTS[0];
}
function isPopular() { return currentSort().key !== 'latest'; }

function setSort(key) {
    if (!SORTS.some(s => s.key === key)) return;
    app.sort = key;
    storageSet(localStorage, SORT_STORAGE_KEY, key);
    app.page = 1;
    loadPosts();
}

async function loadPosts() {
    const feed = document.getElementById('feed');
    // 커뮤니티 베스트만 넓은 화면 (다른 보기로 가면 원래 폭)
    if (!(app.filter === 'popular' && !app.searchQuery && popularMode() !== 'boards')) document.body.classList.remove('community-mode');
    hideNewBanner();
    const searching = !!app.searchQuery;
    if (isFmView()) return renderFmKeywords();
    if (!searching && app.filter === 'popular') return loadPopularBoards();
    const group = findGroup(app.activeKey);
    const viewKey = currentViewKey();
    const params = new URLSearchParams({ page: app.page, video_only: !searching && app.filter === 'video' ? '1' : '0' });
    if (isGalleryView()) {
        params.set('media', app.filter);
        params.set('per', GALLERY_PER_PAGE[app.filter]);
    }
    if (!searching && app.filter === 'deleted') params.set('deleted_only', '1');
    if (!searching && app.filter === 'image') params.set('image_only', '1');
    if (!searching && app.filter === 'saved') params.set('saved_only', '1');
    if (isPopular()) {
        params.set('sort', 'popular');
        if (currentSort().days) params.set('days', currentSort().days);
    }
    if (searching) {
        params.set('q', app.searchQuery);
        // 범위를 지금 게시판·묶음으로 좁혔으면 그 안에서만, 기간을 골랐으면 최근 그 기간에 수집한 글만
        if (searchScope() && group) params.set('group', group.id);
        else if (searchScope()) params.set('folder', findFolder(app.activeKey).id);
        if (app.searchDays) params.set('sdays', app.searchDays);
    } else {
        if (group) params.set('group', group.id);
        if (findFolder(app.activeKey)) params.set('folder', findFolder(app.activeKey).id);
        if (isFmSavedView()) {
            params.set('fm_saved', '1');
            // 고른 게시판 (모두면 보내지 않음, 게시판을 모르는 '기타'는 '-')
            if (fmSavedBoardKey() !== null) params.set('fm_board', fmSavedBoardKey() || '-');
        }
        if (app.filter === 'unread') params.set('unread_since', app.unreadSince || 'now');
    }

    let data;
    try {
        // 방금 읽은 글이 아직 서버에 가지 않았으면 먼저 보냄 (안 그러면 안 읽은 글로 다시 옴)
        await flushReads();
        data = !searching && app.filter === 'comments'
            ? await loadCommentPosts()
            : await withProgress(getJSON('/api/posts?' + params.toString()));
    } catch (e) {
        feed.innerHTML = '<div class="empty-card">게시글을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.</div>';
        return;
    }
    if (viewKey !== currentViewKey()) return false;  // 응답 도착 전에 다른 보기로 이동한 경우
    if (data.unread_since) app.unreadSince = data.unread_since;  // 다음 페이지도 같은 기준으로
    return renderFeed(data);
}

// ==========================================
// 인기글 보기: 게시판마다 최근 하루·일주일·한 달 동안 추천+댓글이 많은 글 몇 개씩 (사이드바 순서, 글 없는 게시판은 뺌).
// 전체·묶음은 게시판마다 5개, 게시판 하나를 고르면 10개. 제목을 누르면 그 글로 가고 '인기글 모아보기로'로 돌아옴
// ==========================================
const POPULAR_PERIODS = [{ days: 1, label: '오늘' }, { days: 7, label: '일주일' }, { days: 30, label: '한 달' }];
const POPULAR_DAYS_KEY = 'popular_days';
function popularDays() {
    const days = Number(storageGet(localStorage, POPULAR_DAYS_KEY, '1'));
    return POPULAR_PERIODS.some(p => p.days === days) ? days : 1;
}
function setPopularDays(days) {
    if (!POPULAR_PERIODS.some(p => p.days === days)) return;
    storageSet(localStorage, POPULAR_DAYS_KEY, String(days));
    loadPosts();
}

// 인기글 화면의 [내 게시판 | 커뮤니티 베스트 | 유튜브] 전환 (커뮤니티 베스트: 오늘의 밈이 모으는 사이트별 인기글을 날마다,
// 유튜브: 그중 유튜브 인기 동영상·쇼츠만 따로. 둘 다 같은 자료·날짜를 씀)
const POPULAR_MODE_KEY = 'popular_mode';
const POPULAR_MODES = ['boards', 'community', 'youtube'];
const YOUTUBE_CARDS = ['youtube', 'youtube_shorts'];
function popularMode() {
    const mode = storageGet(localStorage, POPULAR_MODE_KEY, 'boards');
    return POPULAR_MODES.includes(mode) ? mode : 'boards';
}
function setPopularMode(mode) {
    storageSet(localStorage, POPULAR_MODE_KEY, POPULAR_MODES.includes(mode) ? mode : 'boards');
    loadPosts();
}
function popularModeSwitch() {
    const mode = popularMode();
    return `<div class="popular-periods" role="group" aria-label="인기글 종류">
        <button class="popular-period" data-action="popular-mode" data-mode="boards" aria-pressed="${mode === 'boards'}">내 게시판</button>
        <button class="popular-period" data-action="popular-mode" data-mode="community" aria-pressed="${mode === 'community'}">커뮤니티 베스트</button>
        <button class="popular-period" data-action="popular-mode" data-mode="youtube" aria-pressed="${mode === 'youtube'}">유튜브</button>
    </div>`;
}

// 카드마다 처음 보이는 개수이자 '더 보기' 한 번에 더하는 개수 (유튜브·쇼츠 타일은 줄이 꽉 차게)
const COMMUNITY_SHOW = 15;
function communityStep(key) {
    return key === 'youtube_shorts' ? 21 : key === 'youtube' ? 20 : COMMUNITY_SHOW;
}
// open: 카드별로 지금 보이는 개수 (없으면 처음 개수)
// lists: 유튜브 카드마다 지금 분류로 거른 전체 영상 (플레이어 창의 앞뒤 넘기기)
const community = { day: null, data: null, open: new Map(), previews: new Map(), cat: {}, lists: {} };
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
// 제목만 보고 짐작하는 글 종류 (제목 끝의 .jpg·.gif, (스압) 등)
function titleKind(title) {
    if (/\b(gif|mp4|webm|avi|mov)\b|움짤|영상/i.test(title)) return ['vid', '영상'];
    if (/스압|장문|긴\s?글/.test(title)) return ['long', '긴 글'];
    if (/\b(jpe?g|png|webp|manhwa)\b|짤|사진|만화|웹툰/i.test(title)) return ['pic', '사진'];
    return null;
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
function setCommunityDay(day) {
    community.day = day;
    community.open.clear();
    loadPosts();
}
function openCommunityCard(key) {
    community.open.set(key, (community.open.get(key) || communityStep(key)) + communityStep(key));
    renderCommunityBest(true);
}

// 글을 누르면 그 자리에서 미리보기 펼치기/접기 (처음 열 때만 서버가 그 글 하나를 읽음)
function communityPreviewHtml(link, p) {
    const orig = `<a class="community-orig" href="${esc(link)}" target="_blank" rel="noopener noreferrer">원문 보기 ↗</a>`;
    if (!p) return `<div class="community-pv-note">불러오는 중…</div>`;
    const title = p.title ? `<p class="community-pv-title">${esc(p.title)}</p>` : '';
    if (p.deleted) return `<div class="community-pv-note">삭제된 글이에요.</div><div class="community-pv-foot"><span></span>${orig}</div>`;
    if (p.error) return `<div class="community-pv-note">미리보기를 불러오지 못했어요.</div><div class="community-pv-foot"><span></span>${orig}</div>`;
    const more = p.image_total - p.images.length;
    const imgs = p.images.length ? `<div class="community-pv-imgs">${p.images.map((src, i) => `
        <a href="${esc(link)}" target="_blank" rel="noopener noreferrer" class="community-pv-img">
            <img src="${esc(src)}" alt="" loading="lazy" onerror="this.parentNode.classList.add('is-broken')">
            ${i === p.images.length - 1 && more > 0 ? `<span class="community-pv-moreimg">+${more}장</span>` : ''}
        </a>`).join('')}</div>` : '';
    const stats = [p.votes != null ? `추천 ${p.votes.toLocaleString('ko-KR')}` : '', p.comments != null ? `댓글 ${p.comments.toLocaleString('ko-KR')}` : '',
        p.videos ? `영상 ${p.videos}개` : '', !p.images.length && !p.text ? '글자 없는 글' : ''].filter(Boolean).join(' · ');
    return `${title}${imgs}${p.text ? `<p class="community-pv-text">${esc(p.text)}</p>` : ''}<div class="community-pv-foot"><span>${stats}</span>${orig}</div>`;
}
async function toggleCommunityPreview(row) {
    const link = row.dataset.link;
    const next = row.nextElementSibling;
    if (next && next.classList.contains('community-preview')) {
        next.remove();
        row.setAttribute('aria-expanded', 'false');
        return;
    }
    const box = document.createElement('div');
    box.className = 'community-preview';
    const title = row.querySelector('.community-title')?.textContent || '';
    const withTitle = p => p && { ...p, title };
    box.innerHTML = communityPreviewHtml(link, withTitle(community.previews.get(link)));
    row.after(box);
    row.setAttribute('aria-expanded', 'true');
    if (community.previews.has(link)) return;
    let p;
    try {
        p = await getJSON('/api/community-preview?link=' + encodeURIComponent(link));
    } catch (e) {
        p = { error: true };
    }
    if (!p.error) community.previews.set(link, p);
    if (box.isConnected) box.innerHTML = communityPreviewHtml(link, withTitle(p));
}

async function loadCommunityBest() {
    const feed = document.getElementById('feed');
    const day = community.day;
    let data;
    try {
        data = await withProgress(getJSON('/api/community-best' + (day ? `?day=${encodeURIComponent(day)}` : '')));
    } catch (e) {
        feed.innerHTML = '<div class="empty-card">커뮤니티 베스트를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.</div>';
        return false;
    }
    if (app.filter !== 'popular' || popularMode() === 'boards' || day !== community.day) return false;
    community.data = data;
    renderCommunityBest();
    return false;
}

function renderCommunityBest(keepScroll) {
    const feed = document.getElementById('feed');
    document.body.classList.add('community-mode');
    const d = community.data;
    feed.removeAttribute('aria-busy');
    app.page = 1;
    app.totalPages = 1;
    app.renderedTotal = null;
    app.renderedPostTotal = 0;
    app.renderedUnreadIds = null;
    app.galleryRange = null;
    app.openPostIds = new Set();
    document.body.classList.remove('gallery-mode');
    const ytMode = popularMode() === 'youtube';
    const cards = d.cards.filter(c => c.count && YOUTUBE_CARDS.includes(c.key) === ytMode);
    const total = cards.reduce((n, c) => n + c.count, 0);
    // 유튜브 줄 아래: 시각 · 채널 이름
    const meta = p => `<span class="community-meta"><span>${esc(p.time)}</span>${p.board ? `<span class="community-channel">${esc(p.board)}</span>` : ''}</span>`;
    // 한 줄: 시각 · [갤러리] · 제목… · 사진/영상 표시 · 실베
    const line = p => {
        const kind = titleKind(p.title);
        return `<span class="community-line"><span class="community-time">${esc(p.time)}</span>`
            + `${p.board ? `<span class="community-tag">${esc(p.board)}</span>` : ''}<span class="community-title" title="${esc(p.title)}">${esc(p.title)}</span>`
            + `${kind ? `<span class="community-kind is-${kind[0]}">${kind[1]}</span>` : ''}${p.via ? `<span class="community-via">${esc(p.via)}</span>` : ''}</span>`;
    };
    const row = (p, c, i) => {
        // 쇼츠: 세로 썸네일 타일, 누르면 쇼츠 화면으로
        if (c.key === 'youtube_shorts') {
            const id = youtubeId(p.link);
            return `
        <a class="community-short"${id ? ` data-action="yt-play" data-key="${esc(c.key)}" data-index="${i}"` : ''} href="${id ? `https://www.youtube.com/shorts/${esc(id)}` : esc(p.link)}" target="_blank" rel="noopener noreferrer" title="${esc(p.title)}">
            ${id ? `<img class="community-short-thumb" src="https://i.ytimg.com/vi/${esc(id)}/hqdefault.jpg" alt="" loading="lazy">` : '<span class="community-short-thumb"></span>'}
            <span class="community-short-title">${esc(p.title)}</span>
            <span class="community-short-meta">${esc(p.time)}${p.board ? ` · ${esc(p.board)}` : ''}</span>
        </a>`;
        }
        // 유튜브: 썸네일 + 제목, 누르면 바로 영상으로
        if (c.key === 'youtube') {
            const id = youtubeId(p.link);
            return `
        <a class="community-row is-video"${id ? ` data-action="yt-play" data-key="${esc(c.key)}" data-index="${i}"` : ''} href="${esc(p.link)}" target="_blank" rel="noopener noreferrer">
            ${id ? `<img class="community-thumb" src="https://i.ytimg.com/vi/${esc(id)}/hqdefault.jpg" alt="" loading="lazy">` : '<span class="community-thumb"></span>'}
            <span class="community-main"><span class="community-title">${esc(p.title)}</span>${meta(p)}</span>
        </a>`;
        }
        return `
        <button class="community-row" data-action="community-preview" data-link="${esc(p.link)}" aria-expanded="false">
            ${line(p)}
            <span class="community-chev" aria-hidden="true">${ICONS.chevronDown}</span>
        </button>`;
    };
    // 유튜브 카드: 분류 칩 (많은 순, 그날 있는 분류만)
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
        const isYt = c.key === 'youtube' || c.key === 'youtube_shorts';
        let cat = isYt ? community.cat[c.key] || '' : '';
        if (cat && !c.posts.some(p => p.category === cat)) cat = '';
        const posts = cat ? c.posts.filter(p => p.category === cat) : c.posts;
        if (isYt) community.lists[c.key] = posts;
        const shown = posts.slice(0, limit);
        const left = posts.length - shown.length;
        const add = Math.min(left, communityStep(c.key));
        return `
        <section class="popular-card${isYt ? ' is-wide' : ''}" aria-label="${esc(c.name)}">
            <div class="popular-card-head">
                <h2 class="popular-board">${esc(c.name)} <span class="community-count">${posts.length.toLocaleString('ko-KR')}개</span></h2>
                <a class="link-btn popular-more" href="${esc(c.home)}" target="_blank" rel="noopener noreferrer">사이트에서 보기${ICONS.next}</a>
            </div>
            ${isYt ? catChips(c, cat) : ''}
            ${c.key === 'youtube_shorts' ? `<div class="community-shorts">${shown.map((p, i) => row(p, c, i)).join('')}</div>`
                : c.key === 'youtube' ? `<div class="community-videos">${shown.map((p, i) => row(p, c, i)).join('')}</div>` : shown.map((p, i) => row(p, c, i)).join('')}
            ${left > 0 ? `<button class="community-more" data-action="community-more" data-key="${esc(c.key)}">${add}개 더 보기${left > add ? `<span class="community-more-left"> · ${left.toLocaleString('ko-KR')}개 남음</span>` : ''}</button>` : ''}
        </section>`;
    };
    const atOldest = !d.oldest || d.day <= d.oldest;
    const atToday = d.day >= d.today;
    feed.innerHTML = `
        <div class="feed-head">
            <div class="feed-head-text">
                <div class="feed-title-row"><h1 class="feed-title">${ytMode ? '유튜브' : '커뮤니티 베스트'}</h1></div>
                <span class="feed-sub">${dayLabel(d.day)} · ${ytMode ? `한국 유튜브 인기 목록에 오른 영상, 최신 순 · ${total.toLocaleString('ko-KR')}개`
                    : `각 사이트 인기글 목록에 올라온 글, 최신 순 · ${cards.length}곳 ${total.toLocaleString('ko-KR')}개`}</span>
            </div>
            <div class="feed-tools popular-tools">
                ${popularModeSwitch()}
                <div class="community-days" role="group" aria-label="날짜">
                    <button class="icon-btn" data-action="community-day" data-day="${shiftDay(d.day, -1)}" aria-label="전날" ${atOldest ? 'disabled' : ''}>${ICONS.prev}</button>
                    <b>${d.day === d.today ? '오늘' : dayLabel(d.day)}</b>
                    <button class="icon-btn" data-action="community-day" data-day="${atToday ? '' : shiftDay(d.day, 1)}" aria-label="다음날" ${atToday ? 'disabled' : ''}>${ICONS.next}</button>
                </div>
                ${renderFontSizeControl()}
            </div>
        </div>
        ${cards.length ? `<div class="popular-grid">${cards.map(card).join('')}</div>` : `<div class="empty-card">${ytMode ? '이날 모은 유튜브 영상이 없습니다.' : '이날 모은 인기글이 없습니다.'}</div>`}
        <p class="community-foot">${ytMode ? '영상을 누르면 가운데 창에서 바로 재생해요 (←·→로 앞뒤, Esc로 닫기, Ctrl+클릭은 새 탭) · 세로 영상은 쇼츠로 · 분류는 영상에 붙은 유튜브 분류 · 3시간마다 받음 · 최근 60일까지'
            : '글을 누르면 사진·본문 앞부분을 미리 보여 줘요 · 사진·영상·긴 글 표시는 제목만 보고 짐작한 것 · 최근 60일까지 · 야갤 카드의 \'실베\'는 디시 실베에 올라간 야갤 글 · 유튜브는 위의 유튜브 칸에서'}</p>`;
    if (!keepScroll) window.scrollTo({ top: 0 });
    document.querySelector('.fab-next').hidden = true;
    updateShortcutGuide();
}

async function loadPopularBoards() {
    if (popularMode() !== 'boards') return loadCommunityBest();
    const feed = document.getElementById('feed');
    const group = findGroup(app.activeKey);
    const folder = findFolder(app.activeKey);
    const viewKey = currentViewKey();
    const days = popularDays();
    const params = new URLSearchParams({ days, limit: group ? 10 : 5 });
    if (group) params.set('group', group.id);
    else if (folder) params.set('folder', folder.id);
    let data;
    try {
        await flushReads();
        data = await withProgress(getJSON('/api/popular?' + params.toString()));
    } catch (e) {
        feed.innerHTML = '<div class="empty-card">인기글을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.</div>';
        return;
    }
    if (viewKey !== currentViewKey() || days !== popularDays()) return false;
    renderPopularBoards(data, group, folder);
    return false;
}

function renderPopularBoards(data, group, folder) {
    const feed = document.getElementById('feed');
    feed.removeAttribute('aria-busy');
    // 글 목록 화면의 상태(페이지·새 글 배너·모아보기)는 쓰지 않음
    app.page = 1;
    app.totalPages = 1;
    app.renderedTotal = null;
    app.renderedPostTotal = 0;
    app.renderedUnreadIds = null;
    app.galleryRange = null;
    app.openPostIds = new Set();
    document.body.classList.remove('gallery-mode');
    storageSet(sessionStorage, 'last_active_tab', app.activeKey);
    storageSet(sessionStorage, 'last_active_filter', app.filter);

    const days = popularDays();
    const period = POPULAR_PERIODS.find(p => p.days === days);
    const scope = group ? (multiSite() ? groupTag(group) : '') + esc(group.name) : folder ? esc(folder.name) : '전체';
    const periodButtons = POPULAR_PERIODS.map(p => `
        <button class="popular-period" data-action="popular-days" data-days="${p.days}" aria-pressed="${p.days === days}">${p.label}</button>`).join('');
    const row = (post, i) => `
        <button class="popular-row${post.is_read ? ' is-read' : ''}" data-action="goto-post" data-post-id="${esc(post.id)}">
            <span class="popular-rank">${i + 1}</span>
            <span class="popular-title">${esc(post.title)}</span>
            <span class="popular-stats">
                <span class="popular-stat" title="추천">${ICONS.thumb}<span class="sr-only">추천</span>${statNumber(post.votes).toLocaleString('ko-KR')}</span>
                <span class="popular-stat" title="댓글">${ICONS.comment}<span class="sr-only">댓글</span>${statNumber(post.comment_count).toLocaleString('ko-KR')}</span>
            </span>
        </button>`;
    const card = g => `
        <section class="popular-card" aria-label="${esc(g.name)} 인기글">
            <div class="popular-card-head">
                <h2 class="popular-board">${multiSite() ? groupTag(g) : ''}${esc(g.name)}</h2>
                <button class="link-btn popular-more" data-action="open-board-popular" data-group-id="${g.id}">게시판 인기순${ICONS.next}</button>
            </div>
            ${g.posts.map(row).join('')}
        </section>`;
    const body = data.groups.length
        ? `<div class="popular-grid${group ? ' is-single' : ''}">${data.groups.map(card).join('')}</div>`
        : `<div class="empty-card">최근 ${period.label === '오늘' ? '하루' : period.label} 동안 모은 글이 없습니다.</div>`;
    feed.innerHTML = `
        <div class="feed-head">
            <div class="feed-head-text">
                <div class="feed-title-row"><h1 class="feed-title">${scope} · 인기글</h1>${BOARD_SHARE_BUTTON}</div>
                <span class="feed-sub">최근 ${period.label === '오늘' ? '24시간' : period.label} 동안 모은 글 · 추천+댓글이 많은 순${group ? '' : ` · 게시판 ${data.groups.length}개`}</span>
            </div>
            <div class="feed-tools popular-tools">
                ${popularModeSwitch()}
                <div class="popular-periods" role="group" aria-label="기간">${periodButtons}</div>
                ${renderFontSizeControl()}
            </div>
        </div>
        ${body}`;
    window.scrollTo({ top: 0 });
    document.querySelector('.fab-next').hidden = true;
    updateShortcutGuide();
}

// ---------- FM키워드: 게시판마다 등록한 에펨코리아 검색 링크 모아 보기 ----------
// 누르면 새 창에서 에펨코리아 검색 결과 (서버는 에펨코리아에 요청하지 않음). 누른 시각은 서버에 기록해 기기와 상관없이 '3일 전'처럼 보여 줌.
// 관리자 기기에서는 '편집'으로 이 화면에서 바로 추가·빼기 (관리 → 게시판 편집의 바로가기 칸과 같은 링크)
const FM_STALE_DAYS = 7;
const FM_SORT_KEY = 'fm_keywords_sort';
// PC에서는 링크를 화면 오른쪽에 붙인 작은 브라우저 창 하나로 엶 (다른 링크도 같은 창에서). 기기마다 켜고 끔, 기본 켬.
// 휴대폰·홈 화면 앱은 작은 창을 띄울 수 없어 늘 새 탭 (에펨코리아는 다른 사이트 안에 화면을 넣지 못하게 막아 둠)
const FM_POPUP_KEY = 'fm_keywords_popup';
const FM_POPUP_NAME = 'fmkorea_popup';
const FM_POPUP_WIDTH = 520;
function fmPopupSupported() {
    return !window.matchMedia('(max-width: 899px)').matches && !window.matchMedia('(display-mode: standalone)').matches;
}
function fmPopupOn() { return fmPopupSupported() && storageGet(localStorage, FM_POPUP_KEY, '1') !== '0'; }
function openFmPopup(url) {
    const width = Math.min(FM_POPUP_WIDTH, screen.availWidth);
    const left = (screen.availLeft || 0) + screen.availWidth - width;
    const features = `popup=yes,width=${width},height=${screen.availHeight},left=${left},top=${screen.availTop || 0}`;
    const win = window.open(url, FM_POPUP_NAME, features);
    if (win) { try { win.focus(); } catch (e) { /* 포커스를 못 옮겨도 열림 */ } }
    return !!win;
}

function fmOpenedAt(link) { return link.last_opened ? new Date(link.last_opened.replace(' ', 'T')) : null; }
function fmAgeDays(link) { const at = fmOpenedAt(link); return at ? Math.floor((Date.now() - at) / 86400000) : null; }
function fmAgoText(link) {
    const at = fmOpenedAt(link);
    if (!at) return '아직 안 봄';
    const minutes = Math.max(0, Math.floor((Date.now() - at) / 60000));
    if (minutes < 1) return '방금 전';
    if (minutes < 60) return `${minutes}분 전`;
    if (minutes < 1440) return `${Math.floor(minutes / 60)}시간 전`;
    const days = Math.floor(minutes / 1440);
    return days === 1 ? '어제' : `${days}일 전`;
}
function fmIsStale(link) { const days = fmAgeDays(link); return days !== null && days >= FM_STALE_DAYS; }
function fmSort() { return storageGet(localStorage, FM_SORT_KEY, 'order') === 'stale' ? 'stale' : 'order'; }
// 오래 안 본 순: 아직 안 본 링크 먼저, 그다음 오래전에 본 순 (같으면 내 순서)
function fmSortedLinks(links) {
    if (fmSort() !== 'stale') return links;
    const key = l => (fmOpenedAt(l) ? fmOpenedAt(l).getTime() : -1);
    return links.map((l, i) => [l, i]).sort((a, b) => key(a[0]) - key(b[0]) || a[1] - b[1]).map(([l]) => l);
}
// 바로가기 게시판 고르기: 예전 에펨코리아 카테고리 + 전체 + 직접 입력 (게시판 편집의 바로가기 칸과 같음)
function fmBoardOptions(selected) {
    const fmBoards = (app.state.boards || []).filter(b => boardSite(b.key) === 'fmkorea');
    return fmBoards.map(b => `<option value="${esc(b.key)}" ${b.key === selected ? 'selected' : ''}>${esc(b.name)}</option>`).join('')
        + `<option value="" ${selected === '' ? 'selected' : ''}>전체 게시판</option><option value="${FM_CUSTOM}">직접 입력…</option>`;
}
// 그 게시판에서 가장 많이 쓴 에펨코리아 게시판 (추가 칸의 처음 값)
function fmMainBoard(links) {
    const counts = new Map();
    links.forEach(l => counts.set(l.board, (counts.get(l.board) || 0) + 1));
    return [...counts].sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'car';
}
function fmAddRow(id, selected) {
    return `
        <div class="fmk-add" data-fm-row="${id}">
            ${id === 'other' ? `<select class="input select fmk-group-select" aria-label="바로가기를 넣을 게시판">${(app.state.groups || []).map(g =>
                `<option value="${g.id}">${esc(g.name)}</option>`).join('')}</select>` : ''}
            <select class="input select fmk-board-select" aria-label="에펨코리아 게시판">${fmBoardOptions(selected)}</select>
            <input class="input fmk-mid-input" aria-label="에펨코리아 게시판 이름(주소의 영문)" placeholder="게시판 영문 (예: football_world)" maxlength="40" hidden>
            <input class="input fmk-kw-input" aria-label="바로가기 키워드" placeholder="키워드" maxlength="50">
            <button class="btn btn-outline btn-small" data-action="fm-add" data-row="${id}">추가</button>
        </div>`;
}

const FM_MAX_LINKS = 30;   // 게시판(카드)마다 바로가기 수 (서버와 같게)
// FM키워드 카드 순서: 끌어서 정한 순서(fm_position 1, 2, …) 먼저, 정하지 않은 카드는 그 뒤에 사이드바 순서로
function fmGroups() {
    const key = g => g.fm_position || Infinity;
    return (app.state.groups || []).filter(g => (g.fm_links || []).length)
        .map((g, i) => [g, i]).sort((a, b) => key(a[0]) - key(b[0]) || a[1] - b[1]).map(([g]) => g);
}

function renderFmKeywords() {
    // 끄는 중에는 다시 그리지 않음 (상태를 새로 받아도). 놓은 뒤에 그림
    if (app.fmDrag) { app.fmDrag.pending = true; return; }
    const feed = document.getElementById('feed');
    feed.removeAttribute('aria-busy');
    hideNewBanner();
    app.page = 1;
    app.totalPages = 1;
    app.renderedTotal = null;
    app.renderedPostTotal = 0;
    app.renderedUnreadIds = null;
    app.galleryRange = null;
    app.openPostIds = new Set();
    document.body.classList.remove('gallery-mode');
    storageSet(sessionStorage, 'last_active_tab', app.activeKey);
    const admin = !!adminPassword();
    if (!admin) app.fmEdit = false;
    const editing = !!app.fmEdit;
    // 다시 그려도 입력 중인 추가 칸의 값은 그대로 (상태를 새로 받아 다시 그릴 때)
    const typed = [...feed.querySelectorAll('[data-fm-row]')].map(row => [row.dataset.fmRow, row.querySelector('.fmk-kw-input').value,
        row.querySelector('.fmk-board-select').value, row.querySelector('.fmk-mid-input').value]);
    const focused = document.activeElement && document.activeElement.closest && document.activeElement.closest('[data-fm-row]');
    const focusedRow = focused ? focused.dataset.fmRow : null;

    const groups = fmGroups();
    const all = groups.flatMap(g => g.fm_links);
    const stale = all.filter(fmIsStale).length;
    const chip = (g, l, showBoard) => {
        const label = `${showBoard ? `<small>${esc(fmBoardName(l.board))}</small>` : ''}${esc(l.keyword)}`;
        if (editing) {
            return `<span class="fmk-chip is-editing" data-board="${esc(l.board)}" data-keyword="${esc(l.keyword)}" title="끌어서 순서 바꾸기">${label}
                <button class="fmk-remove" data-action="fm-remove" data-group-id="${g.id}" data-board="${esc(l.board)}" data-keyword="${esc(l.keyword)}"
                        aria-label="${esc(l.keyword)} 바로가기 빼기">${ICONS.close}</button></span>`;
        }
        const ago = fmAgoText(l);
        const cls = (fmIsStale(l) ? ' is-stale' : l.last_opened ? '' : ' is-unseen')
            + (app.fmCurrent === `${g.id}|${l.board}|${l.keyword}` ? ' is-current' : '');
        return `<a class="fmk-chip${cls}" href="${esc(fmSearchUrl(l.board, l.keyword))}" target="_blank" rel="noopener noreferrer"
                   data-fm-open="${g.id}" data-board="${esc(l.board)}" data-keyword="${esc(l.keyword)}"
                   title="에펨코리아 ${esc(fmBoardName(l.board))}에서 '${esc(l.keyword)}' 검색 · 마지막으로 연 때: ${ago}">
                    <span class="fmk-kw">${fmIsStale(l) ? '<i class="fmk-dot" aria-hidden="true"></i>' : ''}${label}${ICONS.external}</span>
                    <span class="fmk-when">${ago}</span></a>`;
    };
    const card = g => {
        const boards = new Set(g.fm_links.map(l => l.board));
        const note = boards.size === 1 ? fmBoardName(g.fm_links[0].board) : `게시판 ${boards.size}곳`;
        return `
        <section class="fmk-card" aria-label="${esc(g.name)}" data-fm-group="${g.id}">
            <div class="fmk-head">
                ${editing ? '<span class="fmk-grip" title="끌어서 카드 순서 바꾸기" aria-hidden="true">⠿</span>' : ''}
                <button class="fmk-name" data-action="open-group" data-group-id="${g.id}">${esc(g.name)}</button>
                <span class="fmk-note">${esc(note)}</span>
            </div>
            <div class="fmk-chips">${(editing ? g.fm_links : fmSortedLinks(g.fm_links)).map(l => chip(g, l, boards.size > 1)).join('')}</div>
            ${editing ? fmAddRow(g.id, fmMainBoard(g.fm_links)) : ''}
        </section>`;
    };
    const sortButtons = editing ? '' : [['order', '내 순서'], ['stale', '오래 안 본 순']].map(([key, label]) =>
        `<button class="btn btn-outline btn-small fmk-pill" data-action="fm-sort" data-sort="${key}" aria-pressed="${fmSort() === key}">${label}</button>`).join('');
    const popupSwitch = editing || !fmPopupSupported() ? '' : `
        <label class="fmk-popup-switch" title="켜면 링크를 화면 오른쪽 작은 창에서 엽니다 (끄면 새 탭)">
            <input type="checkbox" data-fm-popup ${fmPopupOn() ? 'checked' : ''}><span class="fmk-switch" aria-hidden="true"></span>작은 창으로 열기</label>`;
    const editButton = !admin ? '' : editing
        ? `<button class="btn btn-primary btn-small" data-action="fm-edit" aria-pressed="true">편집 끝내기</button>`
        : `<button class="btn btn-outline btn-small" data-action="fm-edit" aria-pressed="false">편집</button>`;
    const sub = editing ? '편집 중 · 키워드는 끌어서 순서를 바꾸거나 다른 카드로 옮기고, 카드는 ⠿를 끌어 옮깁니다 · 바꾸면 바로 저장됩니다'
        : all.length ? `링크 ${all.length}개${stale ? ` · ${FM_STALE_DAYS}일 넘게 안 본 링크 <strong class="fmk-stale-count">${stale}개</strong>` : ''} · 누르면 ${fmPopupOn() ? '오른쪽 작은 창' : '새 창'}에서 에펨코리아 검색`
        : '에펨코리아는 수집하지 않고 검색 링크만 모아 둡니다';
    const empty = `<div class="empty-card">아직 등록한 링크가 없습니다.<br>${admin ? "'편집'을 누르거나 관리 → 게시판 편집의 '에펨코리아 바로가기'에서 추가하면 여기에 모입니다." : '관리자 기기에서 추가하면 여기에 모입니다.'}</div>`;
    feed.innerHTML = `
        <div class="feed-head">
            <div class="feed-head-text">
                <div class="feed-title-row"><h1 class="feed-title">${FM_LABEL}</h1>${sortButtons}${editButton}${popupSwitch}</div>
                <span class="feed-sub">${sub}</span>
            </div>
            <div class="feed-tools">${renderFontSizeControl()}</div>
        </div>
        ${groups.length ? `<div class="fmk-grid">${groups.map(card).join('')}</div>` : editing ? '' : empty}
        ${editing || !groups.length ? '' : `
        <details class="fmk-install">
            <summary>에펨코리아 화면에 키워드 줄 붙이기</summary>
            <div class="fmk-install-body">
                <p>에펨코리아를 볼 때 화면에 이 키워드 줄을 붙여, 키워드를 누르면 같은 탭에서 검색이 바뀌게 합니다 (PC는 위, 휴대폰은 아래).
                   보고 있는 에펨코리아 화면 위에 줄만 덧붙이며, 키워드 모니터는 에펨코리아에 요청하지 않습니다.</p>
                <ol>
                    <li>브라우저에 Tampermonkey 확장을 설치합니다 (크롬·엣지 웹 스토어, 안드로이드는 파이어폭스 부가 기능).</li>
                    <li><a href="/fm-keywords.user.js" target="_blank" rel="noopener">FM키워드 줄 스크립트</a>를 누르고, 뜨는 화면에서 '설치'를 누릅니다.</li>
                    <li>에펨코리아를 열면 키워드 줄이 나옵니다. 여기서 링크를 고치면 줄에도 바로 반영됩니다.</li>
                </ol>
                <p class="fmk-install-note">아이폰과 키워드 모니터 홈 화면 앱 안에서는 확장을 쓸 수 없어 줄이 나오지 않습니다.</p>
            </div>
        </details>`}
        ${editing ? `<div class="fmk-card fmk-other"><span class="fmk-note">다른 게시판에 추가</span>${fmAddRow('other', 'car')}</div>` : ''}`;
    typed.forEach(([id, kw, board, mid]) => {
        const row = feed.querySelector(`[data-fm-row="${id}"]`);
        if (!row) return;
        row.querySelector('.fmk-kw-input').value = kw;
        if ([...row.querySelector('.fmk-board-select').options].some(o => o.value === board)) row.querySelector('.fmk-board-select').value = board;
        row.querySelector('.fmk-mid-input').value = mid;
        row.querySelector('.fmk-mid-input').hidden = row.querySelector('.fmk-board-select').value !== FM_CUSTOM;
    });
    if (focusedRow) {
        const input = feed.querySelector(`[data-fm-row="${focusedRow}"] .fmk-kw-input`);
        if (input) input.focus();
    }
    document.querySelector('.fab-next').hidden = true;
    updateShortcutGuide();
    return Promise.resolve(false);
}

// 링크를 누르면 서버에 누른 시각을 남기고, 화면의 표시도 바로 '방금 전'으로 (새 창이 열리는 것은 막지 않음)
function recordFmOpen(a) {
    const group = (app.state.groups || []).find(g => g.id === Number(a.dataset.fmOpen));
    const link = group && group.fm_links.find(l => l.board === a.dataset.board && l.keyword === a.dataset.keyword);
    if (!link) return;
    app.fmCurrent = `${group.id}|${link.board}|${link.keyword}`;
    const pad = n => String(n).padStart(2, '0');
    const now = new Date();
    link.last_opened = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
    fetch('/api/fm-link', { method: 'POST', headers: { 'Content-Type': 'application/json' }, keepalive: true,
        body: JSON.stringify({ action: 'open', group_id: group.id, board: link.board, keyword: link.keyword }) }).catch(() => {});
    setTimeout(() => { if (isFmView()) renderFmKeywords(); }, 300);
}
['click', 'auxclick'].forEach(type => document.addEventListener(type, e => {
    const a = e.target.closest && e.target.closest('a.fmk-chip[data-fm-open]');
    if (!a || (type === 'auxclick' && e.button !== 1)) return;
    // 그냥 누르면(Ctrl·Shift 등 없이) 작은 창으로. 팝업이 막히면 새 탭으로
    if (type === 'click' && fmPopupOn() && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
        e.preventDefault();
        if (!openFmPopup(a.href)) window.open(a.href, '_blank', 'noopener');
    }
    recordFmOpen(a);
}));
document.addEventListener('change', e => {
    if (!e.target.matches || !e.target.matches('[data-fm-popup]')) return;
    storageSet(localStorage, FM_POPUP_KEY, e.target.checked ? '1' : '0');
    renderFmKeywords();
});
document.addEventListener('change', e => {
    if (!e.target.classList || !e.target.classList.contains('fmk-board-select')) return;
    e.target.closest('[data-fm-row]').querySelector('.fmk-mid-input').hidden = e.target.value !== FM_CUSTOM;
});
document.addEventListener('keydown', e => {
    if (e.key !== 'Enter' || !e.target.classList || !e.target.classList.contains('fmk-kw-input')) return;
    e.preventDefault();
    e.target.closest('[data-fm-row]').querySelector('[data-action="fm-add"]').click();
});

// 편집 중 끌어서 순서 바꾸기: 키워드 칩은 그 카드 안에서나 다른 카드로, 카드는 손잡이(⠿)로. 놓으면 바로 저장 (PC는 마우스, 휴대폰은 손가락).
// 다른 카드에 같은 키워드가 있거나 개수가 차 있으면 그 카드에는 넣지 않음 (빨갛게)
document.addEventListener('pointerdown', e => {
    if (!app.fmEdit || !isFmView() || e.button !== 0 || app.fmDrag) return;
    if (e.target.closest('.fmk-remove, button, input, select')) return;
    const chip = e.target.closest('#feed .fmk-chip.is-editing');
    const grip = !chip && e.target.closest('#feed .fmk-grip');
    if (!chip && !grip) return;
    const item = chip || grip.closest('.fmk-card');
    const selector = chip ? '.fmk-chip' : '.fmk-card';
    const box = item.parentElement;
    const orderOf = (parent = box) => [...parent.children].filter(el => el.matches(selector));
    const before = orderOf();
    const fromId = chip ? Number(chip.closest('[data-fm-group]').dataset.fmGroup) : null;
    // 칩을 받을 수 없는 카드: 같은 키워드가 이미 있거나 개수가 참 (원래 카드는 항상 받음)
    const refuses = card => {
        const id = Number(card.dataset.fmGroup);
        if (id === fromId) return false;
        const links = ((app.state.groups || []).find(g => g.id === id) || {}).fm_links || [];
        return links.length >= FM_MAX_LINKS || links.some(l => l.board === chip.dataset.board && l.keyword === chip.dataset.keyword);
    };
    const clearHover = () => document.querySelectorAll('#feed .fmk-card.is-drop, #feed .fmk-card.is-refuse')
        .forEach(c => c.classList.remove('is-drop', 'is-refuse'));
    const drag = app.fmDrag = { pending: false, moving: false };
    const startX = e.clientX, startY = e.clientY;
    e.preventDefault();
    const move = ev => {
        if (!drag.moving) {
            if (Math.hypot(ev.clientX - startX, ev.clientY - startY) < 6) return;
            drag.moving = true;
            item.classList.add('is-dragging');
            document.body.classList.add('fmk-dragging');
        }
        ev.preventDefault();
        let target = box;
        if (chip) {
            // 손가락·마우스 아래의 카드 (다른 카드면 그 카드로 옮김)
            const under = document.elementFromPoint(ev.clientX, ev.clientY);
            const card = under && under.closest('#feed .fmk-card[data-fm-group]');
            clearHover();
            if (!card) return;
            if (Number(card.dataset.fmGroup) !== fromId) card.classList.add(refuses(card) ? 'is-refuse' : 'is-drop');
            if (refuses(card)) return;
            target = card.querySelector('.fmk-chips');
        }
        // 손가락·마우스 아래에 있는 같은 줄의 다른 칩(카드)과 자리를 바꿈
        const over = orderOf(target).find(el => {
            if (el === item) return false;
            const r = el.getBoundingClientRect();
            return ev.clientX >= r.left && ev.clientX <= r.right && ev.clientY >= r.top && ev.clientY <= r.bottom;
        });
        if (!over) {
            if (item.parentElement !== target) target.appendChild(item);   // 다른 카드의 빈 곳: 맨 뒤로
            return;
        }
        const list = orderOf(target);
        if (item.parentElement !== target || list.indexOf(over) < list.indexOf(item)) over.before(item);
        else over.after(item);
    };
    const end = () => {
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', end);
        window.removeEventListener('pointercancel', end);
        item.classList.remove('is-dragging');
        document.body.classList.remove('fmk-dragging');
        clearHover();
        app.fmDrag = null;
        const toCard = chip && item.closest('[data-fm-group]');
        if (drag.moving && toCard && Number(toCard.dataset.fmGroup) !== fromId) {
            fmMoveLink(fromId, Number(toCard.dataset.fmGroup), chip.dataset, orderOf(item.parentElement));
            return;
        }
        const after = orderOf();
        const changed = drag.moving && (after.length !== before.length || after.some((el, i) => el !== before[i]));
        if (changed && chip) fmSaveLinkOrder(fromId, after);
        else if (changed) fmSaveGroupOrder(after);
        else if (drag.pending) renderFmKeywords();
    };
    window.addEventListener('pointermove', move, { passive: false });
    window.addEventListener('pointerup', end);
    window.addEventListener('pointercancel', end);
});
async function fmOrderRequest(body) {
    const pwd = adminPassword();
    if (!pwd) { needPassword(); return null; }
    try {
        const data = await postJSON('/api/fm-link', { ...body, password: pwd });
        if (!data.success) { if (data.message) alert(data.message); return null; }
        return data;
    } catch (e) {
        alert('요청 중 오류가 발생했습니다.');
        return null;
    }
}
// 바꾼 순서를 화면 상태에 먼저 넣고 저장. 저장이 안 되면 새 상태를 받아 되돌림
async function fmSaveLinkOrder(groupId, chips) {
    const group = (app.state.groups || []).find(g => g.id === groupId);
    if (!group) return;
    const key = l => `${l.board}\u001f${l.keyword}`;
    const byKey = new Map(group.fm_links.map(l => [key(l), l]));
    const links = chips.map(el => byKey.get(key(el.dataset))).filter(Boolean);
    if (links.length !== group.fm_links.length) { renderFmKeywords(); return; }
    group.fm_links = links;
    renderFmKeywords();
    const data = await fmOrderRequest({ action: 'reorder', group_id: groupId, links: links.map(l => ({ board: l.board, keyword: l.keyword })) });
    if (data) group.fm_links = data.links;
    else await loadState();
    renderFmKeywords();
}
// 칩 하나를 다른 카드로: 화면 상태에서 먼저 옮기고 저장 (마지막으로 연 시각은 그대로)
async function fmMoveLink(fromId, toId, link, chips) {
    const groups = app.state.groups || [];
    const from = groups.find(g => g.id === fromId), to = groups.find(g => g.id === toId);
    if (!from || !to) { renderFmKeywords(); return; }
    const key = l => `${l.board}\u001f${l.keyword}`;
    const moved = from.fm_links.find(l => key(l) === key(link));
    if (!moved) { renderFmKeywords(); return; }
    const byKey = new Map([...to.fm_links, moved].map(l => [key(l), l]));
    const links = chips.map(el => byKey.get(key(el.dataset))).filter(Boolean);
    from.fm_links = from.fm_links.filter(l => l !== moved);
    to.fm_links = links;
    renderFmKeywords();
    const data = await fmOrderRequest({ action: 'move', from_group: fromId, group_id: toId, board: moved.board, keyword: moved.keyword,
        links: links.map(l => ({ board: l.board, keyword: l.keyword })) });
    if (data) { from.fm_links = data.from_links; to.fm_links = data.links; }
    else await loadState();
    renderFmKeywords();
    renderNavigation();
}
async function fmSaveGroupOrder(cards) {
    const ids = cards.map(el => Number(el.dataset.fmGroup));
    (app.state.groups || []).forEach(g => { g.fm_position = ids.includes(g.id) ? ids.indexOf(g.id) + 1 : 0; });
    renderFmKeywords();
    const data = await fmOrderRequest({ action: 'reorder_groups', ids });
    if (!data) await loadState();
    renderFmKeywords();
}

async function fmLinkRequest(body, button) {
    const pwd = adminPassword();
    if (!pwd) { needPassword(); return false; }
    button.disabled = true;
    try {
        const data = await postJSON('/api/fm-link', { ...body, password: pwd });
        if (!data.success) { if (data.message) alert(data.message); return false; }
        const group = (app.state.groups || []).find(g => g.id === body.group_id);
        if (group) group.fm_links = data.links;
        renderFmKeywords();
        renderNavigation();
        return true;
    } catch (e) {
        alert('요청 중 오류가 발생했습니다.');
        return false;
    } finally {
        button.disabled = false;
    }
}

async function addFmLinkFromRow(button) {
    const row = button.closest('[data-fm-row]');
    const input = row.querySelector('.fmk-kw-input');
    const keyword = input.value.trim();
    let board = row.querySelector('.fmk-board-select').value;
    if (board === FM_CUSTOM) {
        board = row.querySelector('.fmk-mid-input').value.trim().toLowerCase();
        if (!/^(?![0-9]+$)[a-z0-9_]{1,40}$/.test(board)) {
            alert('게시판 이름은 주소의 영문 부분을 넣어 주세요. (예: fmkorea.com/football_world → football_world)');
            row.querySelector('.fmk-mid-input').focus();
            return;
        }
    }
    if (!keyword) { input.focus(); return; }
    const groupId = row.dataset.fmRow === 'other' ? Number(row.querySelector('.fmk-group-select').value) : Number(row.dataset.fmRow);
    input.value = '';
    if (!await fmLinkRequest({ action: 'add', group_id: groupId, board, keyword }, button)) input.value = keyword;
}

// 인기글 카드의 '게시판 인기순': 그 게시판을 같은 기간의 인기순으로 엶
function openBoardPopular(groupId) {
    const sort = { 1: 'popular-1', 7: 'popular-7', 30: 'popular-30' }[popularDays()];
    app.sort = sort;
    storageSet(localStorage, SORT_STORAGE_KEY, sort);
    app.filter = 'all';
    app.galleryReturn = null;
    openView('group:' + groupId, 1);
}

// 새 댓글 보기: 연 때의 글 목록(최근 댓글 순)을 고정해 두고 한 페이지 분량씩 받아 옴
async function loadCommentPosts() {
    if (!app.commentIds) app.commentIds = viewSummary(app.activeKey).comment_ids.slice();
    const perPage = app.state.posts_per_page;
    const total = app.commentIds.length;
    const totalPages = Math.max(1, Math.ceil(total / perPage));
    const page = Math.min(Math.max(1, app.page), totalPages);
    const ids = app.commentIds.slice((page - 1) * perPage, page * perPage);
    const posts = ids.length ? (await withProgress(getJSON('/api/posts?ids=' + ids.join(',')))).posts : [];
    return { page, total_pages: totalPages, total, posts };
}

// 에펨 보관함에서 고른 게시판 (원래 에펨코리아 게시판으로 묶은 키, '모두'면 null)과 그 이름.
// 고른 게시판의 글이 모두 빠져 목록에서 없어졌으면 '모두'로
function fmSavedBoardKey() {
    const key = app.fmSavedBoard === undefined ? null : app.fmSavedBoard;
    return key !== null && fmSavedSummary().boards.some(b => b.key === key) ? key : null;
}
function fmSavedBoardName() {
    const key = fmSavedBoardKey();
    const board = key === null ? null : fmSavedSummary().boards.find(b => b.key === key);
    return board ? board.name : null;
}
// 에펨 보관함의 게시판 탭: 모두 + 보관한 글이 있는 원래 게시판 (가장 최근에 보관한 게시판부터)
function renderFmSavedTabs() {
    const summary = fmSavedSummary();
    if (!summary.boards.length) return '';
    const current = fmSavedBoardKey();
    const tab = (key, label, count) => `<button class="fm-saved-tab" data-action="fm-saved-board" ${key === null ? 'data-all="1"' : `data-board="${esc(key)}"`}
        aria-pressed="${current === key}">${esc(label)} <span class="fm-saved-count">${count}</span></button>`;
    return `<div class="fm-saved-tabs" role="group" aria-label="에펨코리아 게시판">${tab(null, '모두', summary.total)}${
        summary.boards.map(b => tab(b.key, b.name, b.count)).join('')}</div>`;
}
// '모두'에서 게시판이 바뀌는 곳마다 게시판 이름 (같은 게시판 글은 이어서 옴)
function fmSavedSection(post, prev) {
    if (!isFmSavedView() || fmSavedBoardKey() !== null || !post.fm_board) return '';
    if (prev && prev.fm_board && prev.fm_board.key === post.fm_board.key) return '';
    const board = fmSavedSummary().boards.find(b => b.key === post.fm_board.key);
    return `<h2 class="fm-saved-sec">${esc(post.fm_board.name)}${board ? ` <span class="fm-saved-count">${board.count}</span>` : ''}</h2>`;
}

// 글 목록 응답(또는 지난 화면 캐시)을 피드로 그림
function renderFeed(data) {
    const feed = document.getElementById('feed');
    app.folded = foldedFor(foldKey());  // 이 게시판에서 마지막으로 정한 접기 상태
    feed.removeAttribute('aria-busy');
    const searching = !!app.searchQuery;
    const group = findGroup(app.activeKey);
    const filter = searching ? null : app.filter;  // 검색은 보기와 상관없이 모든 게시판에서
    app.page = data.page;
    app.totalPages = data.total_pages;
    const summary = viewSummary(app.activeKey);
    app.renderedTotal = searching || isPopular() ? null : (summary ? filterCount(summary, filter) : null);
    app.renderedPostTotal = data.total;
    app.bannerDismissedAt = 0;
    app.renderedUnreadIds = filter === 'unread' ? new Set(summary.unread_ids)
        : filter === 'comments' ? new Set(app.commentIds) : null;
    app.galleryRange = isGalleryView() && data.items
        ? [(data.page - 1) * data.per_page + 1, (data.page - 1) * data.per_page + data.items.length] : null;
    document.body.classList.toggle('gallery-mode', isGalleryView());
    app.openPostIds = new Set();  // 접힌 상태에서 하나씩 펼친 글은 화면을 새로 그리면 다시 접음
    app.previewMedia = {};        // 접힌 글 썸네일의 크게 보기용 {글 ID: 사진·동영상 목록}
    if (!searching) {
        storageSet(sessionStorage, 'last_active_tab', app.activeKey);
        storageSet(sessionStorage, 'last_active_filter', app.filter);
    }

    const empty = data.total === 0;
    // 안 읽은 글 보기가 비었는데 화면의 안 읽은 수가 남아 있으면, 가진 상태가 오래된 것이므로 바로 다시 받아 맞춤
    if (empty && filter === 'unread' && summary && summary.unread_count > 0) setTimeout(pollState, 0);
    let body = '';
    if (empty) {
        body = !searching && !(app.state.groups || []).length
            ? '<div class="empty-card">게시판이 없습니다. 관리에서 게시판을 만들고 키워드를 등록해 주세요.</div>'
            : filter === 'unread'
            ? '<div class="empty-card">안 읽은 글이 없습니다. <button class="link-btn" data-action="set-view" data-filter="all">모든 글 보기</button></div>'
            : filter === 'comments'
            ? '<div class="empty-card">읽은 뒤 새 댓글이 달린 글이 없습니다.</div>'
            : searching ? `<div class="empty-card">'${esc(app.searchQuery)}'에 해당하는 글이 없습니다.</div>`
            : filter === 'video' ? '<div class="empty-card">동영상이 포함된 게시글이 없습니다.</div>'
            : filter === 'image' ? '<div class="empty-card">첨부 이미지가 있는 게시글이 없습니다.</div>'
            : filter === 'deleted' ? '<div class="empty-card">원문이 삭제된 글이 없습니다.</div>'
            : isFmSavedView() ? '<div class="empty-card">보관한 에펨코리아 글이 없습니다. 에펨코리아 글 제목 옆 \'보관\' 단추를 누르면 본문과 댓글이 여기에 담깁니다.</div>'
            : filter === 'saved' ? '<div class="empty-card">보관한 글이 없습니다. 글 제목 옆 별표를 누르면 보관함에 담깁니다.</div>'
            : '<div class="empty-card">수집된 게시글이 없습니다. 새 글이 등록되면 이곳에 표시됩니다.</div>';
    } else if (isGalleryView()) {
        body = renderGallery(data.items, filter);
    } else {
        let sawUnread = false;
        let dividerShown = false;
        data.posts.forEach((post, i) => {
            body += fmSavedSection(post, data.posts[i - 1]);
            const isUnread = post.is_new && !post.read_at;
            // 안 읽은 새 글 다음부터는 이미 본 글이라는 구분선을 한 번만 표시
            if (!searching && !isPopular() && !isUnread && sawUnread && !dividerShown) {
                body += '<div class="new-divider" role="separator">여기까지 새 글</div>';
                dividerShown = true;
            }
            if (isUnread) sawUnread = true;
            body += renderPost(post, isUnread);
        });
    }

    // 제목: 게시판 이름, '모든 글'이 아닌 보기는 뒤에 보기 이름
    const title = searching ? `검색: ${esc(app.searchQuery)}`
        : isFmSavedView() ? FM_SAVED_LABEL + (fmSavedBoardName() !== null ? ` · ${esc(fmSavedBoardName())}` : '')
        : (group ? (multiSite() ? groupTag(group) : '') + esc(group.name)
            : findFolder(app.activeKey) ? esc(findFolder(app.activeKey).name) : '전체')
          + (filter !== 'all' ? ` · ${filterLabel(filter)}` : '');
    const headActions = searching
        ? '<button class="btn btn-outline btn-small" data-action="clear-search">검색 닫기</button>'
        : app.galleryReturn
        ? `<button class="btn btn-outline btn-small" data-action="return-gallery">${ICONS.prev} ${filterLabel(app.galleryReturn.filter)} 모아보기로</button>`
        : (empty || isGalleryView() ? '' : `<button class="btn btn-outline btn-small fold-btn" data-action="toggle-fold" aria-pressed="${app.folded}" title="본문·댓글 전부 접기/펼치기 (G)">${foldLabel()}</button>`)
        + `<button class="btn btn-outline btn-small" data-action="mark-all-read" ${summary && pendingCount(summary) ? '' : 'hidden'}>${filter === 'comments' ? '모두 확인' : '모두 읽음'}</button>`
        + BOARD_SHARE_BUTTON;
    // 모바일은 정렬·페이지 이동 줄을 접어 두고, 제목 줄 오른쪽의 작은 버튼(예: '최신순 · 1/10')으로 펼침
    const toolsLabel = [sortable() ? currentSort().label : '', empty ? '' : `${data.page}/${data.total_pages}`].filter(Boolean).join(' · ');
    // (글자 크기도 이 목록에 있어 늘 보임. 정렬·페이지가 없는 화면은 '보기 설정')
    const toolsButton = `<button class="btn btn-outline btn-small feed-tools-btn mobile-only" data-action="toggle-feed-tools" aria-expanded="false" aria-label="정렬·페이지 이동·글자 크기">${esc(toolsLabel || '보기 설정')}${ICONS.chevronDown}</button>`;
    feed.innerHTML = `
        <div class="feed-head">
            <div class="feed-head-text">
                <div class="feed-title-row">
                    <h1 class="feed-title">${title}</h1>
                    ${headActions}
                    ${toolsButton}
                </div>
                <span class="feed-sub">${feedSubText(data.total)}</span>
                ${searching ? renderSearchOptions() : ''}
                ${isFmSavedView() ? renderFmSavedTabs() : ''}
            </div>
            <div class="feed-tools">
                ${sortable() ? renderSortSelect() : ''}
                ${renderPagerMini(data.page, data.total_pages, empty)}
                ${renderFontSizeControl()}
            </div>
        </div>
        ${body}
        ${empty ? '' : renderPager(data.page, data.total_pages)}`;
    // 새 목록은 맨 위에서 시작. 맨 아래에서 '다음 페이지'를 누른 위치 그대로 읽음 확인을 하면
    // 새 글들의 끝 표식이 모두 화면 위쪽에 있는 것으로 판정되어 한꺼번에 읽음 처리되므로, 확인 전에 즉시 이동
    window.scrollTo({ top: 0 });
    // 글이 없는 화면에서는 다음 글 버튼을 숨김
    document.querySelector('.fab-next').hidden = empty || isGalleryView();
    updateNextButton();
    // 텔레그램 알림 링크(#post-ID)로 연 글이 있으면 그 글로 이동 (읽음 확인보다 먼저)
    const target = app.highlightPostId && document.getElementById('post-' + app.highlightPostId);
    app.highlightPostId = null;
    if (target) jumpToPost(target);
    anchorCommentBoxes();
    applyFold();
    scheduleNewCommentJump();
    updateShortcutGuide();
    observeReadSentinels();
    return !!target;
}

// 넓은 화면의 오른쪽 댓글 칸(따로 스크롤)의 시작 위치: 새 댓글이 마지막 댓글이 아니면 첫 새 댓글을 칸 맨 위에,
// 아니면(새 댓글이 마지막이거나 없으면) 최신 댓글이 보이도록 맨 아래.
// 댓글 이미지가 늦게 떠서 높이가 늘어도, 사용자가 그 칸을 직접 스크롤하기 전까지는 같은 위치를 유지 (아래 load 이벤트)
function anchorCommentBox(box) {
    if (box.dataset.userScrolled) return;
    const comments = box.querySelectorAll('.comment');
    const firstNew = box.querySelector('.comment.is-new-comment');
    if (firstNew && firstNew !== comments[comments.length - 1]) {
        box.scrollTop += firstNew.getBoundingClientRect().top - box.getBoundingClientRect().top - 8;
    } else {
        box.scrollTop = box.scrollHeight;
    }
}
function anchorCommentBoxes(root = document) {
    root.querySelectorAll('.post-card.has-comments > .comments').forEach(box => {
        fitOpeningCommentBox(box);
        anchorCommentBox(box);
        updateCommentsBottom(box);
    });
}

// 넓은 화면 댓글 칸 높이는 CSS로 '창 높이 − 위 메뉴'(칸이 위 메뉴 아래에 붙었을 때 기준)라, 게시판을 막 열어 게시판 제목 줄
// 아래에서 시작하는 첫 글은 칸 끝이 창 밖으로 나가 마지막 댓글이 안 보였음. 글 목록을 그릴 때 한 번만, 그렇게 아래에서
// 시작하는 칸은 창 아래 끝까지만 오도록 높이를 정해 둠 (스크롤 중에는 바꾸지 않아 스크롤이 걸리지 않음)
const COMMENT_BOX_BOTTOM_GAP = 24;
const COMMENT_BOX_MIN = 240;
function fitOpeningCommentBox(box) {
    box.style.maxHeight = '';
    if (!WIDE_QUERY.matches) return;
    const top = box.getBoundingClientRect().top;
    const stickyTop = parseFloat(getComputedStyle(box).top) || 0;
    if (top <= stickyTop + 4 || top >= window.innerHeight) return;   // 위 메뉴 아래에 붙어 있거나 화면 밖이면 CSS 높이 그대로
    box.style.maxHeight = Math.max(COMMENT_BOX_MIN, Math.round(window.innerHeight - top - COMMENT_BOX_BOTTOM_GAP)) + 'px';
}
// 위에서 줄여 둔 칸은 글을 올리면 위쪽이 올라온 만큼 다시 늘림 (위 메뉴 아래에 붙으면 CSS 높이로 되돌림).
// 늘리기만 하므로 칸 안의 스크롤 위치는 흔들리지 않음
let growCommentsQueued = false;
function growShrunkCommentBoxes() {
    growCommentsQueued = false;
    if (!WIDE_QUERY.matches) return;
    document.querySelectorAll('.post-card.has-comments > .comments[style*="max-height"]').forEach(box => {
        const top = box.getBoundingClientRect().top;
        if (top >= window.innerHeight || box.getBoundingClientRect().bottom <= 0) return;
        const stickyTop = parseFloat(getComputedStyle(box).top) || 0;
        if (top <= stickyTop + 4) { box.style.maxHeight = ''; updateCommentsBottom(box); return; }
        const want = Math.round(window.innerHeight - top - COMMENT_BOX_BOTTOM_GAP);
        if (want > parseFloat(box.style.maxHeight)) { box.style.maxHeight = want + 'px'; updateCommentsBottom(box); }
    });
}
function scheduleGrowCommentBoxes() {
    if (growCommentsQueued) return;
    growCommentsQueued = true;
    requestAnimationFrame(growShrunkCommentBoxes);
}

// 넓은 화면 댓글 칸의 떠 있는 버튼: 칸 위쪽보다 아래에 새 댓글이 남아 있으면 '다음 새 댓글'(남은 새 댓글 수),
// 없으면 '맨 아래'(아래에 남은 댓글 수). 누르면 다음 새 댓글을 칸 맨 위로, 없으면 맨 아래로.
// 맨 아래이고 남은 새 댓글도 없으면 숨김
const WIDE_QUERY = window.matchMedia('(min-width: 1360px)');
const COMMENT_TOP_GAP = 8;   // 새 댓글로 옮길 때 칸 위쪽과 띄울 간격
function newCommentsBelow(box) {
    const rect = box.getBoundingClientRect();
    const top = rect.top + COMMENT_TOP_GAP + 4;
    // 칸이 맨 아래까지 내려가 더 올릴 수 없으면, 이미 칸 안에 다 보이는 새 댓글은 남은 것으로 치지 않음
    const atBottom = box.scrollHeight - box.clientHeight - box.scrollTop < 2;
    return [...box.querySelectorAll('.comment.is-new-comment')].filter(c => {
        const r = c.getBoundingClientRect();
        return r.top > top && !(atBottom && r.bottom <= rect.bottom + 1);
    });
}
function updateCommentsBottom(box) {
    const btn = box.querySelector('.comments-bottom');
    if (!btn) return;
    const left = box.scrollHeight - box.clientHeight - box.scrollTop;
    const newBelow = WIDE_QUERY.matches ? newCommentsBelow(box) : [];
    // 보이고 숨길 때 칸 높이가 바뀌어 흔들리지 않도록 자리는 그대로 두고 보이기만 바꿈
    if (!WIDE_QUERY.matches || (left < 40 && !newBelow.length)) { btn.classList.remove('is-shown'); return; }
    if (newBelow.length) {
        btn.querySelector('.cb-label').textContent = '다음 새 댓글';
        btn.querySelector('.cb-count').textContent = ` · ${newBelow.length}`;
        btn.classList.add('is-new');
    } else {
        const edge = box.getBoundingClientRect().bottom - 8;
        const below = [...box.querySelectorAll('.comment')].filter(c => c.getBoundingClientRect().top > edge).length;
        btn.querySelector('.cb-label').textContent = '맨 아래';
        btn.querySelector('.cb-count').textContent = below ? ` · ${below}` : '';
        btn.classList.remove('is-new');
    }
    btn.classList.add('is-shown');
}
function scrollCommentsToBottom(btn) {
    const box = btn.closest('.comments');
    box.dataset.userScrolled = '1';   // 늦게 뜬 사진 때문에 시작 위치로 되돌리지 않게
    const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
    const next = newCommentsBelow(box)[0];
    const top = next ? box.scrollTop + next.getBoundingClientRect().top - box.getBoundingClientRect().top - COMMENT_TOP_GAP : box.scrollHeight;
    box.scrollTo({ top, behavior });
}
['wheel', 'touchstart', 'keydown', 'mousedown'].forEach(type => document.addEventListener(type, e => {
    const box = e.target.closest && e.target.closest('.post-card.has-comments > .comments');
    if (box) box.dataset.userScrolled = '1';
}, { passive: true, capture: true }));
document.addEventListener('load', e => {
    const box = e.target.closest && e.target.closest('.post-card.has-comments > .comments');
    if (box) { anchorCommentBox(box); updateCommentsBottom(box); }
    // 사진이 늦게 떠 글 위치가 바뀌면 모바일 '새 댓글' 버튼도 다시 확인
    scheduleNewCommentJump();
    // 본문 사진이 늦게 떠서 길어진 글은 긴 본문 접기를 다시 판단
    const card = e.target.closest && e.target.closest('#feed .post-card');
    if (card && e.target.closest('.post-content')) clampLongBodies(card);
}, true);
// 창을 넓혀 댓글 칸이 따로 스크롤되기 시작할 때도 같은 시작 위치로
WIDE_QUERY.addEventListener('change', () => anchorCommentBoxes());

// 맨 위를 거쳐 미끄러지듯 내려가지 않도록 애니메이션 없이 바로 이동.
// 위쪽 글의 이미지·동영상·SNS 게시물이 늦게 떠서 높이가 바뀌면 글이 밀리므로, 사용자가 직접 스크롤하기 전까지
// (최대 몇 초) 위치를 다시 맞춤. 위쪽 글은 지나쳤을 뿐 읽은 게 아니므로 실제로 보일 때만 읽음 처리되게 표시
const JUMP_SETTLE_MS = 4000;
const USER_SCROLL_EVENTS = ['wheel', 'touchstart', 'keydown', 'mousedown'];
function jumpToPost(target) {
    const offset = stickyHeight() + 12;
    const scrollToTarget = () => window.scrollTo({ top: target.getBoundingClientRect().top + window.pageYOffset - offset });
    const above = [...document.querySelectorAll('#feed .post-card')]
        .filter(card => card.compareDocumentPosition(target) & Node.DOCUMENT_POSITION_FOLLOWING);
    above.forEach(card => {
        const sentinel = card.querySelector('.read-sentinel');
        if (sentinel) sentinel.dataset.skipped = '1';
    });
    scrollToTarget();
    target.classList.add('highlight');
    setTimeout(() => target.classList.remove('highlight'), 2500);

    if (!above.length || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(scrollToTarget);
    const stop = () => {
        observer.disconnect();
        USER_SCROLL_EVENTS.forEach(type => window.removeEventListener(type, stop));
    };
    above.forEach(card => observer.observe(card));
    USER_SCROLL_EVENTS.forEach(type => window.addEventListener(type, stop, { passive: true }));
    setTimeout(stop, JUMP_SETTLE_MS);
}

// 다음 글 버튼(F 키): 화면 맨 위에 걸친 글(위 메뉴 바로 아래에서 아직 끝나지 않은 첫 글)을 읽음 처리하고
// 다음 글의 제목이 위 메뉴 바로 아래에 오도록 이동. 페이지의 마지막 글이면 다음 페이지로
// 화면 위에 고정된 메뉴(상단 바)의 높이. 보기 탭은 데스크톱·모바일 모두 상단 바 안에 있음
function stickyHeight() {
    return document.querySelector('.topbar').offsetHeight;
}

function isMobile() { return window.matchMedia('(max-width: 899px)').matches; }
// 아래로 내려 이동한 뒤 화면 위쪽을 가리는 높이: 모바일은 아래로 내리면 위 메뉴가 통째로 숨으므로 0
function scrolledTopInset() { return isMobile() ? 0 : stickyHeight(); }
// 화면 아래쪽에서 보기 탭바·게시판 칩 줄(보일 때)이 가리는 높이를 뺀, 글이 실제로 보이는 아래 끝 (모바일)
function viewBottom() {
    if (!isMobile()) return window.innerHeight;
    const tabsTop = document.getElementById('view-tabs').getBoundingClientRect().top;
    const chipsTop = document.getElementById('chip-row').getBoundingClientRect().top;
    return Math.min(tabsTop, chipsTop);
}

function currentPostCard() {
    const headerBottom = document.querySelector('.topbar').getBoundingClientRect().bottom;
    return [...document.querySelectorAll('#feed .post-card')]
        .find(card => card.getBoundingClientRect().bottom > headerBottom + 8) || null;
}

// 모바일 '새 댓글' 보기: 다음 글 버튼이 글 단위가 아니라 마지막 댓글 단위로 이동
function lastCommentMode() {
    return !app.searchQuery && app.filter === 'comments' && isMobile();
}

// 떠 있는 버튼(맨 위로·다음 글)과 아래 보기 탭바에 가리지 않도록 화면 아래쪽에 남기는 여백
function fabRoom() {
    return window.innerHeight - document.querySelector('.floating').getBoundingClientRect().top + 8;
}
function scrollToLastComment(card) {
    const comments = shownComments(card, '.comments .comment');
    const target = comments[comments.length - 1] || card;
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    // 마지막 댓글의 아래 끝을 버튼 바로 위에 맞춤 (그 위로 앞의 새 댓글들이 보이게)
    window.scrollTo({ top: target.getBoundingClientRect().bottom + window.pageYOffset - window.innerHeight + fabRoom(),
                      behavior: reduceMotion ? 'auto' : 'smooth' });
}

// 첫 새 댓글을 맨 위 메뉴 바로 아래에 맞춤 (그 아래로 이어지는 댓글이 보이게).
// 모바일은 아래로 내리면 맨 위 제목 줄이 숨으므로, 숨은 뒤의 위 메뉴 높이 기준
function newCommentTop() {
    return scrolledTopInset() + 12;
}
function scrollToComment(comment) {
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo({ top: comment.getBoundingClientRect().top + window.pageYOffset - newCommentTop(),
                      behavior: reduceMotion ? 'auto' : 'smooth' });
}

// 글마다 멈출 곳: 첫 새 댓글(마지막 댓글이 아닐 때) → 마지막 댓글. 글 순서대로 이어서,
// 아직 화면에서 다 보지 못한 첫 멈출 곳으로 이동 (페이지 끝이면 다음 페이지).
// 첫 새 댓글은 위에 맞춰 둔 뒤면 지나간 것으로 봄 (화면보다 긴 댓글에서 같은 곳에 멈추지 않게)
function goNextLastComment() {
    const limit = window.innerHeight - fabRoom() + 8;
    const stops = [...document.querySelectorAll('#feed .post-card')].flatMap(card => {
        const comments = shownComments(card, '.comments .comment');
        const last = comments[comments.length - 1];
        if (!last) return [{ card, el: card }];
        const firstNew = shownComments(card, '.comments .comment.is-new-comment')[0];
        return (firstNew && firstNew !== last ? [{ card, el: firstNew, top: true }] : []).concat([{ card, el: last }]);
    });
    const next = stops.find(stop => {
        const rect = stop.el.getBoundingClientRect();
        return rect.bottom > limit && !(stop.top && rect.top <= newCommentTop() + 8);
    });
    if (!next) {
        if (app.page < app.totalPages) changePage('next');
    } else if (next.top) {
        scrollToComment(next.el);
    } else {
        scrollToLastComment(next.card);
    }
}

// 다음 글 버튼의 이름: 모바일 '새 댓글' 보기에서는 마지막 댓글로 이동
function updateNextButton() {
    const label = lastCommentMode() ? '마지막 댓글로' : '다음 글';
    const btn = document.querySelector('.fab-next');
    btn.setAttribute('aria-label', label);
    btn.title = lastCommentMode() ? label : label + ' (F)';
}

function goNextPost() {
    if (lastCommentMode()) { goNextLastComment(); return; }
    const cards = [...document.querySelectorAll('#feed .post-card')];
    const current = currentPostCard();
    if (!cards.length || !current) return;
    const sentinel = current.querySelector('.read-sentinel');
    if (sentinel && !sentinel.dataset.read) {
        sentinel.dataset.read = '1';
        markRead([sentinel.dataset.postId]);
    }
    const next = cards[cards.indexOf(current) + 1];
    if (!next) {
        if (app.page < app.totalPages) changePage('next');
        return;
    }
    // 모바일은 아래로 내리면 위 메뉴가 숨으므로, 숨은 뒤 기준으로 맞춤
    const offset = scrolledTopInset() + 12;
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo({ top: next.getBoundingClientRect().top + window.pageYOffset - offset, behavior: reduceMotion ? 'auto' : 'smooth' });
}

function changePage(target) {
    if (target === 'prev') app.page = Math.max(1, app.page - 1);
    else if (target === 'next') app.page = Math.min(app.totalPages, app.page + 1);
    else app.page = Math.min(Math.max(1, Number(target) || 1), app.totalPages);
    loadPosts();
}

// '모두 읽음'·'모두 확인': 화면이 받은 ID는 최신 500개까지라, 서버가 그 게시판·묶음·전체를 개수 제한 없이 한 번에 처리.
// 화면이 받은 상태의 시각까지 알던 글·댓글만 (그 뒤에 들어온 것은 그대로 새 글·새 댓글로)
async function markAllRead() {
    const summary = viewSummary(app.activeKey);
    if (!summary || pendingCount(summary) === 0) return;
    const kind = app.filter === 'comments' ? 'comments' : 'unread';
    const body = { kind, until: app.state.generated_at };
    const group = findGroup(app.activeKey);
    const folder = findFolder(app.activeKey);
    if (group) body.group = group.id;
    else if (folder) body.folder = folder.id;
    const button = document.querySelector('[data-action="mark-all-read"]');
    if (button) button.disabled = true;
    // 화면의 수·NEW 표시는 바로 정리 (받은 ID만큼은 바로 줄이고, 나머지는 서버 처리 뒤 상태를 다시 받아 맞춤)
    forgetUnread(pendingIds(summary).slice());
    renderNavigation();
    renderFeedSub();
    document.querySelectorAll('.badge-new').forEach(el => el.remove());
    document.querySelectorAll('.new-divider').forEach(el => el.remove());
    try {
        await flushReads();
        const data = await postJSON('/api/read-all', body);
        if (!data.success) throw new Error(data.message);
    } catch (e) {
        showToast('모두 읽음 처리를 하지 못했습니다. 잠시 후 다시 시도해 주세요.');
    } finally {
        if (button) button.disabled = false;
        await pollState();
    }
}

// ==========================================
// 검색
// ==========================================
// 검색 조건: 범위(모든 게시판·지금 게시판), 기간, 작성자. 작성자는 검색어 안에 '작성자:닉네임'으로 적는 것과 같음
const SEARCH_PERIODS = [
    { days: 0, label: '전체 기간' }, { days: 1, label: '하루' }, { days: 7, label: '일주일' },
    { days: 30, label: '한 달' }, { days: 90, label: '석 달' }
];
const SEARCH_AUTHOR_RE = /^(?:작성자|author):(.*)$/i;

// 검색어에서 작성자 조건을 뺀 낱말들 (제목 강조용)
function searchWords() {
    return app.searchQuery.split(/\s+/).filter(t => t && !SEARCH_AUTHOR_RE.test(t));
}
function searchAuthor() {
    const found = app.searchQuery.split(/\s+/).map(t => SEARCH_AUTHOR_RE.exec(t)).find(m => m && m[1]);
    return found ? found[1] : '';
}
// 범위를 좁혀 찾는 중인 게시판·묶음 (모든 게시판에서 찾는 중이면 null)
function searchScope() {
    if (!app.searchQuery || !app.searchHere) return null;
    return findGroup(app.activeKey) || findFolder(app.activeKey) || null;
}

function renderSearchOptions() {
    const here = findGroup(app.activeKey) || findFolder(app.activeKey);
    const scopeBtn = (on, label, value) =>
        `<button class="search-opt-btn" data-action="search-scope" data-here="${value}" aria-pressed="${on}">${esc(label)}</button>`;
    return `<div class="search-opts">
        ${here ? `<div class="search-opt-group" role="group" aria-label="검색 범위">
            ${scopeBtn(!app.searchHere, '모든 게시판', 0)}${scopeBtn(app.searchHere, here.name, 1)}
        </div>` : ''}
        <select class="page-select search-days" data-action="search-days" aria-label="검색 기간">
            ${SEARCH_PERIODS.map(p => `<option value="${p.days}" ${p.days === app.searchDays ? 'selected' : ''}>${p.label}</option>`).join('')}
        </select>
        <input class="search-author" type="text" data-action="search-author" maxlength="30" autocomplete="off"
            placeholder="작성자" aria-label="작성자로 좁히기" value="${esc(searchAuthor())}">
    </div>`;
}

function setSearchScope(here) {
    app.searchHere = here;
    app.page = 1;
    loadPosts();
}

function setSearchDays(days) {
    if (!SEARCH_PERIODS.some(p => p.days === days)) return;
    app.searchDays = days;
    app.page = 1;
    loadPosts();
}

// 작성자 칸: 검색어 안의 '작성자:닉네임'을 바꿔 다시 찾음 (비우면 조건을 뺌)
function setSearchAuthor(name) {
    const author = (name || '').trim().split(/\s+/)[0] || '';
    if (author === searchAuthor()) return;
    const words = app.searchQuery.split(/\s+/).filter(t => t && !SEARCH_AUTHOR_RE.test(t));
    if (author) words.push('작성자:' + author);
    const query = words.join(' ').slice(0, 50);
    document.getElementById('search-input').value = query;
    runSearch(query);
}

function runSearch(query) {
    const q = (query || '').trim();
    if (!q) { clearSearch(); return; }
    app.searchQuery = q;
    app.page = 1;
    renderNavigation();
    loadPosts().then(() => window.scrollTo({ top: 0 }));
}

function clearSearch() {
    app.searchQuery = '';
    app.searchHere = false;
    app.searchDays = 0;
    document.getElementById('search-input').value = '';
    document.querySelector('.topbar').classList.remove('search-open');
    app.page = 1;
    renderNavigation();
    loadPosts().then(() => window.scrollTo({ top: 0 }));
}

// ==========================================
// 새 글 실시간 확인 (1분마다 조용히 확인하고 배너로 알림)
// ==========================================
function hideNewBanner() {
    document.getElementById('new-banner').hidden = true;
}
// × 로 닫은 배너: 닫을 때의 새 글 수를 기억해 두고 그보다 더 늘어날 때만 다시 표시 (화면을 새로 그리면 초기화)
function dismissNewBanner() {
    app.bannerDismissedAt = app.bannerShownCount || 0;
    hideNewBanner();
}

async function pollState() {
    if (document.hidden || !app.state) return;
    await flushReads();
    let fresh;
    try {
        fresh = await getJSON('/api/state');
    } catch (e) {
        renderStatus(false);
        return;
    }
    setState(fresh);
    renderStatus(true);
    renderNavigation();
    renderFeedSub();
    // 관리 패널을 열어 둔 채 기다리면 추가한 카테고리의 확인 결과가 바로 보이게
    if (!document.getElementById('settings').hidden) {
        renderBoardChecks();
        renderCategorySettings();
    }
    if (app.searchQuery || app.renderedTotal === null) return;
    const summary = viewSummary(app.activeKey);
    if (!summary) return;
    const added = app.renderedUnreadIds
        ? pendingIds(summary).filter(id => !app.renderedUnreadIds.has(id)).length
        : filterCount(summary, app.filter) - app.renderedTotal;
    if (added > (app.bannerDismissedAt || 0)) {
        const banner = document.getElementById('new-banner');
        app.bannerShownCount = added;
        const what = app.filter === 'comments' ? '새 댓글이 달린 글' : app.filter === 'deleted' ? '새로 삭제된 글'
            : app.filter === 'saved' ? '새로 보관한 글' : '새 글';
        banner.querySelector('.new-banner-open').innerHTML = `${ICONS.up}<span>${what} ${added}개 · 눌러서 보기</span>`;
        banner.querySelector('.new-banner-close').innerHTML = ICONS.close;
        banner.hidden = false;
    }
}

// 보관함에 담기·빼기: 별표를 먼저 바꿔 보여 주고, 실패하면 되돌림. 보기별 글 수는 서버 상태로 다시 받음
async function toggleSaved(button) {
    const saved = button.getAttribute('aria-pressed') !== 'true';
    const setPressed = on => {
        button.setAttribute('aria-pressed', String(on));
        button.setAttribute('aria-label', on ? '보관함에서 빼기' : '보관함에 담기');
        button.title = on ? '보관함에서 빼기' : '보관함에 담기 (오래된 글 정리에서 빠짐)';
    };
    setPressed(saved);
    button.disabled = true;
    try {
        const data = await postJSON('/api/saved', { id: button.dataset.postId, saved: saved });
        if (!data.success) throw new Error(data.message);
        // 보관함 보기에서는 뺀 글을 그대로 두어 다시 담을 수 있게 하고, 글 수만 갱신 (새 글 배너가 뜨지 않게 기준도 맞춤)
        if (app.filter === 'saved' && app.renderedTotal !== null) app.renderedTotal += saved ? 1 : -1;
        await pollState();
    } catch (e) {
        setPressed(!saved);
        alert('보관함에 반영하지 못했습니다. 잠시 후 다시 시도해 주세요.');
    } finally {
        button.disabled = false;
    }
}

async function showNewPosts() {
    hideNewBanner();
    app.page = 1;
    resetViewSnapshot();
    await loadPosts();
}
