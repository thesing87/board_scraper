// 동영상: NAS 동영상 폴더 둘러보기와 브라우저에서 바로 재생 (관리자 전용).
// - 주소의 #d=폴더 는 목록, #v=영상 은 재생 화면 (뒤로 가기로 목록에 돌아옴)
// - 로그인은 다른 페이지와 같은 로그인 키(localStorage admin_token). 영상·썸네일 요청에는 키를 담을 수 없어서
//   키를 한 번 보내 동영상 API에만 쓰는 쿠키를 받아 둠 (/api/videos/session)
// - 재생은 브라우저의 기본 재생기(<video>). 서버가 Range 요청을 받아 원하는 위치로 바로 건너뜀
// - 재생 화면: 세운 휴대폰은 영상 아래에 이어지는 영상·장면·책갈피, 눕힌 휴대폰·PC는 영상이 가득하고 목록은 오른쪽에.
//   자막·손동작·끊김·장면 그림은 videos-kit.js
// - 보던 위치는 서버에 저장해 폰·PC에서 이어 봄
'use strict';

(function () {
    const TOKEN_KEY = 'admin_token';
    const SAVE_EVERY_MS = 10000;
    // 이보다 앞이거나 끝에 가까우면 이어 보기 대신 처음부터
    const RESUME_MIN = 10, RESUME_END_MARGIN = 20;
    // 이만큼도 안 보고 닫은 영상은 이어 보기에 올리지 않음 (초)
    const SAVE_MIN = 5;
    // 영상이 이만큼 안 열리면 '준비 중' 안내
    const PREP_NOTICE_MS = 1500;
    // 재생 시작 뒤 이만큼 지나 다음 영상 미리 고치기 (처음 받는 데이터와 디스크를 다투지 않게)
    const NEXT_PREPARE_DELAY_MS = 15000;
    // 위쪽 줄·이전·다음 버튼이 떠 있는 시간 (누르거나 마우스를 움직인 뒤)
    const UI_HIDE_MS = 3000;
    const STATS_KEY = 'videos_stats_open';
    // 소리 크기·음소거: 모든 영상에 같은 값을 쓰고 이 기기에 저장 (다음 영상·다시 열어도 그대로)
    const VOLUME_KEY = 'videos_volume';
    // 건너뛴 프레임이 이 비율을 넘으면 기기 성능 부족으로 봄
    const DROP_BAD_RATIO = 0.05;
    // 변환 진행 상황을 다시 묻는 간격
    const CONVERT_POLL_MS = 2000;
    // 이만큼(초) 재생하면 조회수 1회 (잘못 눌렀다 바로 닫은 것은 세지 않음. 같은 영상 30분 안에 다시 세지 않는 것은 서버가)
    const VIEW_AFTER_SEC = 10;
    // 재생바를 이만큼(초) 끝 가까이로 넘기면 바로 다음 영상
    const END_JUMP_SEC = 0.5;
    // 재생을 시작하고 이만큼 지나 장면 그림을 부탁 (처음 받는 데이터와 디스크를 다투지 않게)
    const SCENES_DELAY_MS = 4000;
    const RATES = [0.5, 0.75, 1, 1.25, 1.5, 2];
    // ffmpeg 화면 형식 이름 → 안내에 쓸 이름
    const CODEC_NAMES = { mpeg4: 'MPEG-4 Part 2(DivX·Xvid)', msmpeg4v3: 'MS MPEG-4(DivX 3)', msmpeg4v2: 'MS MPEG-4', wmv3: 'WMV', wmv2: 'WMV',
                          wmv1: 'WMV', vc1: 'VC-1(WMV)', mpeg1video: 'MPEG-1', mpeg2video: 'MPEG-2', flv1: 'FLV', indeo5: 'Indeo' };

    const $ = id => document.getElementById(id);
    const esc = v => String(v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const enc = encodeURIComponent;
    const storageGet = (key, fallback) => { try { return localStorage.getItem(key) ?? fallback; } catch (e) { return fallback; } };
    const storageSet = (key, value) => { try { value ? localStorage.setItem(key, value) : localStorage.removeItem(key); } catch (e) { /* 저장 불가 */ } };
    const fmtTime = sec => {
        sec = Math.max(0, Math.floor(sec || 0));
        const h = Math.floor(sec / 3600), m = Math.floor(sec / 60) % 60, s = sec % 60;
        return (h ? `${h}:${String(m).padStart(2, '0')}` : `${m}`) + `:${String(s).padStart(2, '0')}`;
    };
    const fmtMinutes = sec => sec >= 3600 ? `${Math.floor(sec / 3600)}시간 ${Math.round(sec / 60) % 60}분` : `${Math.max(1, Math.round(sec / 60))}분`;
    const fmtSize = bytes => bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)}GB` : `${Math.max(1, Math.round(bytes / 1e6))}MB`;

    // ==========================================
    // 서버 통신
    // ==========================================
    class LoginNeeded extends Error {}

    async function getJson(url) {
        const res = await fetch(url, { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
        if (res.status === 401) throw new LoginNeeded();
        if (res.status === 404) return null;
        if (!res.ok) throw new Error(`서버 오류 (${res.status})`);
        return res.json();
    }

    async function postJson(url, body, keepalive) {
        const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
                                       credentials: 'same-origin', keepalive: !!keepalive });
        let data = {};
        try { data = await res.json(); } catch (e) { /* 본문 없음 */ }
        return { status: res.status, data };
    }

    async function renewSession() {
        const token = storageGet(TOKEN_KEY, '');
        if (!token) return false;
        const { status } = await postJson('/api/videos/session', { password: token });
        if (status === 401) storageSet(TOKEN_KEY, '');
        return status === 200;
    }

    async function api(url) {
        try {
            return await getJson(url);
        } catch (e) {
            if (!(e instanceof LoginNeeded)) throw e;
            if (await renewSession()) return getJson(url);
            throw e;
        }
    }

    function showLogin() {
        closePlayerView();
        $('content').hidden = true;
        $('notice').hidden = true;
        $('login').hidden = false;
    }


    // ==========================================
    // 목록
    // ==========================================
    const FOLDER_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path></svg>';
    const thumbUrl = path => `/api/videos/thumb?p=${enc(path)}`;
    const fileUrl = (path, download) => `/api/videos/file?p=${enc(path)}${download ? '&download=1' : ''}`;
    const videoHref = path => `#v=${enc(path)}`;
    const dirHref = path => path ? `#d=${enc(path)}` : '#';
    const scrollMemory = {};
    let currentDir = '';
    let currentList = [];
    // 즐겨찾기 보기(#fav)·모든 영상(#all) 중인지, 즐겨찾기한 영상 경로 (서버가 목록마다 favorite으로 알려 줌)
    let viewFav = false, viewAll = false;
    const favs = new Set();
    const scrollKey = () => viewFav ? '\u0000fav' : viewAll ? '\u0000all' : currentDir;

    // ==========================================
    // 정렬: 이름·최근 추가·많이 본·최근 본·파일 크기 + 방향. 이 기기에 저장, 폴더 안과 모든 영상에 같게.
    // 폴더 안은 받은 목록을 여기서 정렬, 모든 영상은 서버가 정렬(/api/videos/all). 같은 값끼리는 이름순
    // ==========================================
    const SORT_KEY = 'videos_sort';
    const SORTS = [['name', '이름순'], ['added', '최근 추가순'], ['views', '많이 본 순'], ['watched', '최근 본 순'], ['size', '파일 크기순']];
    // 기준마다 처음 방향 (이름은 가나다, 나머지는 큰·새 것부터)
    const defaultDir = key => key === 'name' ? 'asc' : 'desc';
    let sortBy = { key: 'name', dir: 'asc' };
    try {
        const saved = JSON.parse(storageGet(SORT_KEY, 'null'));
        if (saved && SORTS.some(([k]) => k === saved.key) && ['asc', 'desc'].includes(saved.dir)) sortBy = saved;
    } catch (e) { /* 처음 */ }
    const nameCmp = (a, b) => a.name.localeCompare(b.name, 'ko', { numeric: true, sensitivity: 'base' });
    const watchedAt = v => (v.progress && v.progress.updated_at) || '';
    function sortVideos(list) {
        const sign = sortBy.dir === 'desc' ? -1 : 1;
        const val = { added: v => v.added || 0, views: v => v.views || 0, size: v => v.size || 0, watched: watchedAt }[sortBy.key];
        return list.slice().sort((a, b) => {
            if (!val) return sign * nameCmp(a, b);
            const x = val(a), y = val(b);
            return (x < y ? -sign : x > y ? sign : 0) || nameCmp(a, b);
        });
    }
    // 정렬 기준에 맞는 영상 아래 줄 (폴더 안: 크기 기준, 모든 영상: 폴더 기준)
    function sortSub(v, base) {
        if (sortBy.key === 'added' && v.added) return `${base} · ${fmtAgo(v.added)}`;
        if (sortBy.key === 'watched' && watchedAt(v)) return `${base} · ${fmtAgo(Date.parse(watchedAt(v).replace(' ', 'T')) / 1000)} 봄`;
        if (sortBy.key === 'size' && base !== fmtSize(v.size)) return `${base} · ${fmtSize(v.size)}`;
        return base;
    }
    function sortLabel() {
        const name = SORTS.find(([k]) => k === sortBy.key)[1];
        return sortBy.dir === defaultDir(sortBy.key) ? name : `${name} (거꾸로)`;
    }
    function dirLabels(key) {
        return key === 'name' ? [['asc', '가나다순'], ['desc', '역순']]
            : key === 'size' ? [['desc', '큰 것부터'], ['asc', '작은 것부터']]
            : key === 'views' ? [['desc', '많은 것부터'], ['asc', '적은 것부터']]
            : [['desc', '최근 것부터'], ['asc', '오래된 것부터']];
    }
    function renderSortMenus() {
        document.querySelectorAll('.sort-wrap').forEach(wrap => {
            wrap.querySelector('.sort-text').textContent = sortLabel();
            wrap.querySelector('.sort-menu').innerHTML = '<div class="sort-menu-head">정렬 기준</div>'
                + SORTS.map(([k, label]) => `<button type="button" role="menuitemradio" data-sort="${k}" aria-checked="${k === sortBy.key}">${label}</button>`).join('')
                + '<hr><div class="sort-menu-head">방향</div>'
                + dirLabels(sortBy.key).map(([d, label]) => `<button type="button" role="menuitemradio" data-dir="${d}" aria-checked="${d === sortBy.dir}">${label}</button>`).join('');
        });
    }
    function closeSortMenus(except) {
        document.querySelectorAll('.sort-wrap').forEach(wrap => {
            if (wrap === except) return;
            wrap.querySelector('.sort-menu').hidden = true;
            wrap.querySelector('.sort-btn').setAttribute('aria-expanded', 'false');
        });
    }
    document.addEventListener('click', e => {
        const btn = e.target.closest('.sort-btn');
        if (btn) {
            const wrap = btn.closest('.sort-wrap');
            const menu = wrap.querySelector('.sort-menu');
            closeSortMenus(wrap);
            menu.hidden = !menu.hidden;
            btn.setAttribute('aria-expanded', String(!menu.hidden));
            return;
        }
        const opt = e.target.closest('.sort-menu button');
        if (opt) {
            if (opt.dataset.sort) sortBy = { key: opt.dataset.sort, dir: opt.dataset.sort === sortBy.key ? sortBy.dir : defaultDir(opt.dataset.sort) };
            if (opt.dataset.dir) sortBy = { key: sortBy.key, dir: opt.dataset.dir };
            storageSet(SORT_KEY, JSON.stringify(sortBy));
            renderSortMenus();
            // 기준을 고르면 방향을 고를 수 있게 열어 둠, 방향을 고르면 닫음
            if (opt.dataset.dir) closeSortMenus();
            applySort();
            return;
        }
        if (!e.target.closest('.sort-wrap')) closeSortMenus();
    });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') closeSortMenus(); });
    window.addEventListener('storage', e => {
        if (e.key !== SORT_KEY) return;
        try { const v = JSON.parse(e.newValue); if (v && v.key) { sortBy = v; renderSortMenus(); applySort(); } } catch (err) { /* 무시 */ }
    });
    // 정렬을 바꾸면 지금 보는 화면에 바로
    function applySort() {
        if (!$('player').hidden || $('content').hidden) return;
        if (viewAll) loadAll(true);
        else if (!viewFav) renderDirVideos();
    }
    function renderDirVideos() {
        currentList = sortVideos(currentList);
        $('videos').innerHTML = currentList.map(v => videoTile(v, sortSub(v, fmtSize(v.size)))).join('');
    }
    const STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.5l2.9 6.1 6.6.8-4.9 4.6 1.3 6.6L12 17.3l-5.9 3.3 1.3-6.6-4.9-4.6 6.6-.8z"></path></svg>';
    function noteFavs(list) {
        (list || []).forEach(v => { if (v.favorite) favs.add(v.path); else if (v.favorite === false) favs.delete(v.path); });
    }
    function renderFavCount(count) {
        if (typeof count === 'number') $('fav-count').textContent = count ? String(count) : '';
    }

    function progressRatio(p) {
        if (!p || !p.duration) return 0;
        return Math.min(1, p.position / p.duration);
    }

    function videoTile(v, sub, rank) {
        const ratio = progressRatio(v.progress);
        const watched = v.progress && v.progress.duration - v.progress.position <= RESUME_END_MARGIN;
        const conv = convertLabel(v);
        return `<a class="tile${conv ? ' is-unplayable' : ''}" href="${videoHref(v.path)}" data-path="${esc(v.path)}">
            <span class="thumb"><img src="${thumbUrl(v.path)}" alt="" loading="lazy" decoding="async">
                ${favStar(v.path)}
                <span class="tag tag-ext">${esc(v.ext)}</span>
                ${v.subtitle ? '<span class="tag tag-sub">자막</span>' : ''}
                ${conv ? `<span class="tag tag-no">${esc(conv)}</span>` : ''}
                ${v.progress && v.progress.duration ? `<span class="tag tag-time">${watched ? '다 봄' : `${fmtTime(v.progress.position)} / ${fmtTime(v.progress.duration)}`}</span>` : ''}
                ${rank ? `<span class="tag tag-rank">${rank}위</span>` : ''}
                ${ratio ? `<span class="bar"><i style="width:${(ratio * 100).toFixed(1)}%"></i></span>` : ''}</span>
            <span class="tile-name">${esc(v.name)}</span>
            <span class="tile-sub">${esc(sub ?? fmtSize(v.size))}${v.views ? ` · <span class="tile-views">조회 ${v.views.toLocaleString()}회</span>` : ''}</span></a>`;
    }

    function favStar(path) {
        const on = favs.has(path);
        const label = on ? '즐겨찾기에서 빼기' : '즐겨찾기에 넣기';
        return `<span class="fav-star${on ? ' is-on' : ''}" role="button" tabindex="0" aria-pressed="${on}" aria-label="${label}" title="${label}">${STAR}</span>`;
    }

    // 변환이 필요한데 아직 안 된 영상의 칸 위 글자 (필요 없거나 다 됐으면 빈 글자)
    // 자동 변환 시간 (서버가 상태에 함께 보냄: auto_hours [시작, 끝])
    let AUTO_HOURS = [2, 8];
    const autoHours = () => `${AUTO_HOURS[0]}시~${AUTO_HOURS[1]}시`;

    function convertLabel(v) {
        if (v.converted || !v.convert) return '';
        const job = v.job;
        if (job && job.state === 'running') return `변환 중 ${Math.floor((job.progress || 0) * 100)}%`;
        if (job && job.state === 'queued') return job.auto ? '새벽 자동 변환 대기' : '변환 대기';
        if (job && job.state === 'failed') return '변환 실패';
        return '변환 필요';
    }

    function renderConvertBar(list) {
        const waiting = list.filter(v => v.convert && !v.converted && !(v.job && ['queued', 'running'].includes(v.job.state)));
        $('conv-bar').hidden = !waiting.length;
        $('conv-bar-text').textContent = `이 폴더에 브라우저가 못 여는 영상 ${waiting.length}개`;
    }

    $('conv-folder').addEventListener('click', async () => {
        $('conv-folder').disabled = true;
        const { status, data } = await postJson('/api/videos/convert', { action: 'folder', path: currentDir });
        $('conv-folder').disabled = false;
        if (status === 200) {
            if (Array.isArray(data.auto_hours)) AUTO_HOURS = data.auto_hours;
            $('conv-bar-text').textContent = `${data.queued}개를 새벽 자동 변환(${autoHours()})에 넣었습니다.`;
            setTimeout(() => showLibrary(currentDir), 1500);
        } else {
            $('conv-bar-text').textContent = String(data.message || '예약하지 못했습니다.').replace(/^❌\s*/, '');
        }
    });

    // 폴더 칸: 처음에는 폴더 대표 한 장, 안의 영상 목록을 받으면(loadSamples) 여러 장을 작게 모아 보여 줌
    function folderTile(d) {
        return `<a class="tile is-folder" href="${dirHref(d.path)}" data-path="${esc(d.path)}">
            <span class="thumb"><span class="mosaic"><img src="${thumbUrl(d.path)}" alt="" loading="lazy" decoding="async"></span>
                <span class="tag tag-folder">${FOLDER_ICON}<span class="folder-label">폴더</span></span></span>
            <span class="tile-name">${esc(d.name)}</span></a>`;
    }

    async function loadSamples(path) {
        let data;
        try { data = await api(`/api/videos/samples?p=${enc(path)}`); } catch (e) { return; }
        if (!data || currentDir !== path || $('content').hidden) return;
        $('folders').querySelectorAll('.tile.is-folder').forEach(tile => {
            const list = data.samples[tile.dataset.path];
            if (!list) return;
            if (list.length >= 2) {
                const shown = list.slice(0, 4);
                const mosaic = tile.querySelector('.mosaic');
                mosaic.className = `mosaic is-${shown.length}`;
                mosaic.innerHTML = shown.map(p => `<img src="${thumbUrl(p)}" alt="" loading="lazy" decoding="async">`).join('');
            }
            tile.querySelector('.folder-label').textContent = list.length >= 4 ? '폴더' : `영상 ${list.length}개`;
        });
    }

    const fmtAgo = sec => {
        const d = Math.max(0, Date.now() / 1000 - sec);
        if (d < 3600) return `${Math.max(1, Math.round(d / 60))}분 전`;
        if (d < 86400) return `${Math.round(d / 3600)}시간 전`;
        if (d < 86400 * 30) return `${Math.round(d / 86400)}일 전`;
        return new Date(sec * 1000).toLocaleDateString('ko-KR');
    };

    // 최근 추가: 맨 위 폴더에서만, 목록을 먼저 보여 주고 따로 받아 채움 (전체 폴더를 훑는 데 처음에는 몇 초 걸림)
    async function loadLatest() {
        let data;
        try { data = await api('/api/videos/latest'); } catch (e) { return; }
        if (!data || currentDir !== '' || $('content').hidden || viewFav) return;
        noteFavs(data.videos);
        $('latest').hidden = !data.videos.length;
        $('latest-list').innerHTML = data.videos.map(v => videoTile(v, `${v.folder || '전체'} · ${fmtAgo(v.added)}`)).join('');
    }

    // ==========================================
    // 검색 (동영상 폴더 전체, 이름·폴더에 낱말이 모두 들어간 영상)
    // ==========================================
    const SEARCH_DELAY_MS = 250;
    let searchTimer = null, searchSeq = 0;

    function setSearchMode(on) {
        $('search-results').hidden = !on;
        $('library-view').hidden = on || viewFav || viewAll;
        $('fav-view').hidden = on || !viewFav;
        $('all-view').hidden = on || !viewAll;
        $('vsearch-clear').hidden = !$('vsearch-input').value;
    }

    async function runSearch() {
        const q = $('vsearch-input').value.trim();
        const seq = ++searchSeq;
        if (!q) { setSearchMode(false); return; }
        setSearchMode(true);
        $('search-count').textContent = '찾는 중…';
        let data;
        try { data = await api(`/api/videos/search?q=${enc(q)}`); } catch (e) {
            if (seq === searchSeq) $('search-count').textContent = '검색하지 못했습니다.';
            return;
        }
        if (seq !== searchSeq || !data) return;
        noteFavs(data.videos);
        $('search-count').textContent = data.total
            ? `‘${q}’ 영상 ${data.total}개${data.total > data.videos.length ? ` (앞의 ${data.videos.length}개)` : ''}`
            : `‘${q}’에 맞는 영상이 없습니다.`;
        $('search-list').innerHTML = data.videos.map(v => videoTile(v, v.folder || '전체')).join('');
    }

    $('vsearch-input').addEventListener('input', () => {
        clearTimeout(searchTimer);
        $('vsearch-clear').hidden = !$('vsearch-input').value;
        searchTimer = setTimeout(runSearch, SEARCH_DELAY_MS);
    });
    $('vsearch').addEventListener('submit', e => { e.preventDefault(); clearTimeout(searchTimer); runSearch(); $('vsearch-input').blur(); });
    $('vsearch-input').addEventListener('keydown', e => { if (e.key === 'Escape') { $('vsearch-input').value = ''; runSearch(); } });
    $('vsearch-clear').addEventListener('click', () => { $('vsearch-input').value = ''; runSearch(); $('vsearch-input').focus(); });

    function recentTile(r) {
        return videoTile({ ...r, ext: r.path.split('.').pop(), subtitle: false }, r.folder || '전체');
    }

    // 썸네일을 못 뽑으면(영상이 깨졌거나 아직 못 읽음) 재생 표시가 든 빈 칸
    document.addEventListener('error', e => {
        const img = e.target;
        if (!(img instanceof HTMLImageElement)) return;
        if (img.parentElement.classList.contains('mosaic') && img.parentElement.children.length > 1) {
            img.classList.add('is-missing');
            img.removeAttribute('src');
            return;
        }
        const holder = img.closest('.thumb');
        if (!holder) return;
        holder.classList.add('no-thumb');
        img.remove();
    }, true);

    function renderCrumbs(path) {
        const parts = path ? path.split('/') : [];
        const items = [parts.length ? '<a href="#">전체</a>' : '<span class="here">전체</span>'];
        parts.forEach((part, i) => {
            const sub = parts.slice(0, i + 1).join('/');
            items.push('<span class="sep">›</span>');
            items.push(i === parts.length - 1 ? `<span class="here">${esc(part)}</span>` : `<a href="${dirHref(sub)}">${esc(part)}</a>`);
        });
        $('crumbs').innerHTML = items.join('');
    }

    function showNotice(html) {
        $('login').hidden = true;
        $('content').hidden = true;
        $('notice').hidden = false;
        $('notice').innerHTML = html;
    }

    async function showLibrary(path) {
        closePlayerView();
        let data;
        try {
            await player.pendingSave;
            data = await api(`/api/videos/list?p=${enc(path)}`);
        } catch (e) {
            if (e instanceof LoginNeeded) { showLogin(); return; }
            showNotice(`목록을 불러오지 못했습니다. ${esc(e.message || '')}`);
            return;
        }
        if (data && data.configured === false) {
            showNotice('동영상 폴더가 연결되지 않았습니다.<br>NAS의 동영상 폴더를 웹서버 컨테이너의 <code>/videos</code>에 연결해 주세요.');
            return;
        }
        if (!data) {
            if (path) { location.replace('#'); return; }
            showNotice('동영상 폴더를 찾을 수 없습니다.');
            return;
        }
        $('login').hidden = true;
        $('notice').hidden = true;
        $('content').hidden = false;
        document.title = data.name ? `${data.name} · 동영상` : '동영상';
        viewFav = false;
        viewAll = false;
        renderTabs();
        noteFavs(data.videos);
        noteFavs(data.recent);
        renderFavCount(data.favorite_count);
        renderCrumbs(data.path);
        renderRandomButton();
        renderSortMenus();
        currentList = data.videos;
        const recent = data.recent || [];
        $('recent').hidden = !recent.length;
        $('recent-list').innerHTML = recent.map(recentTile).join('');
        $('folders').innerHTML = data.dirs.map(folderTile).join('');
        if (data.dirs.length) loadSamples(data.path);
        renderDirVideos();
        $('latest').hidden = true;
        if (!data.path) loadLatest();
        const popular = data.popular || [];
        noteFavs(popular);
        $('popular').hidden = !popular.length;
        $('popular-list').innerHTML = popular.map((v, i) => videoTile(v, v.folder || '전체', i < 3 ? i + 1 : 0)).join('');
        // 검색어가 남아 있으면(검색 결과에서 영상을 열었다가 돌아옴) 검색 결과를 다시 보여 줌
        if ($('vsearch-input').value.trim()) runSearch(); else setSearchMode(false);
        renderConvertBar(data.videos);
        $('empty').hidden = !!(data.dirs.length || data.videos.length);
        window.scrollTo(0, scrollMemory[scrollKey()] || 0);
    }

    // ==========================================
    // 즐겨찾기: 썸네일 왼쪽 위 별·재생 화면 위쪽 줄 별로 넣고 빼기 (서버에 저장 → 폰·PC 같음),
    // 즐겨찾기 보기(#fav)는 모든 폴더의 즐겨찾기를 최근에 넣은 것부터, 랜덤은 즐겨찾기만
    // ==========================================
    function renderTabs() {
        $('tab-all').setAttribute('aria-selected', String(!viewFav && !viewAll));
        $('tab-every').setAttribute('aria-selected', String(viewAll));
        $('tab-fav').setAttribute('aria-selected', String(viewFav));
        // '전체'를 누르면 보던 폴더로
        $('tab-all').setAttribute('href', dirHref(currentDir));
    }

    async function showFavorites() {
        closePlayerView();
        let data;
        try {
            await player.pendingSave;
            data = await api('/api/videos/favorites');
        } catch (e) {
            if (e instanceof LoginNeeded) { showLogin(); return; }
            showNotice(`즐겨찾기를 불러오지 못했습니다. ${esc(e.message || '')}`);
            return;
        }
        if (data && data.configured === false) {
            showNotice('동영상 폴더가 연결되지 않았습니다.<br>NAS의 동영상 폴더를 웹서버 컨테이너의 <code>/videos</code>에 연결해 주세요.');
            return;
        }
        if (!data || !data.videos) { showNotice('즐겨찾기를 불러오지 못했습니다.'); return; }
        $('login').hidden = true;
        $('notice').hidden = true;
        $('content').hidden = false;
        document.title = '즐겨찾기 · 동영상';
        viewFav = true;
        viewAll = false;
        renderTabs();
        noteFavs(data.videos);
        renderFavCount(data.videos.length);
        currentList = data.videos;
        $('fav-title').textContent = data.videos.length ? `즐겨찾기 ${data.videos.length.toLocaleString()}개` : '즐겨찾기';
        $('fav-list').innerHTML = data.videos.map(v => videoTile(v, v.folder || '전체')).join('');
        $('fav-empty').hidden = !!data.videos.length;
        $('fav-random-btn').hidden = !data.videos.length;
        if ($('vsearch-input').value.trim()) runSearch(); else setSearchMode(false);
        window.scrollTo(0, scrollMemory[scrollKey()] || 0);
    }

    // 모든 영상: 서버가 정렬해 ALL_PAGE개씩. reset이면 처음부터 (정렬을 바꾸거나 처음 열 때)
    const ALL_PAGE = 60;
    const allState = { items: [], total: 0, seq: 0 };
    async function loadAll(reset) {
        const seq = ++allState.seq;
        const offset = reset ? 0 : allState.items.length;
        $('all-more').disabled = true;
        if (!reset) $('all-more').textContent = '불러오는 중…';
        let data;
        try {
            data = await api(`/api/videos/all?sort=${sortBy.key}&dir=${sortBy.dir}&offset=${offset}&limit=${ALL_PAGE}`);
        } catch (e) {
            if (e instanceof LoginNeeded) { showLogin(); return; }
            if (seq === allState.seq) { $('all-more').disabled = false; $('all-more').hidden = false; $('all-more').textContent = '불러오지 못했습니다. 다시 시도'; }
            return;
        }
        if (seq !== allState.seq || !viewAll || !data) return;
        noteFavs(data.videos);
        allState.items = reset ? data.videos : allState.items.concat(data.videos);
        allState.total = data.total;
        const html = data.videos.map(v => videoTile(v, sortSub(v, v.folder || '전체'))).join('');
        if (reset) $('all-list').innerHTML = html; else $('all-list').insertAdjacentHTML('beforeend', html);
        $('all-title').textContent = `모든 영상 ${data.total.toLocaleString()}개`;
        $('all-empty').hidden = !!data.total;
        $('all-random-btn').hidden = !data.total;
        const more = allState.items.length < data.total;
        $('all-more').hidden = !more;
        $('all-more').disabled = false;
        $('all-more').textContent = `더 보기 (${allState.items.length.toLocaleString()} / ${data.total.toLocaleString()})`;
        if (reset && !allState.restoring) window.scrollTo(0, 0);
    }
    $('all-more').addEventListener('click', () => loadAll(false));

    async function showAllVideos() {
        closePlayerView();
        try { await player.pendingSave; } catch (e) { /* 무시 */ }
        $('login').hidden = true;
        $('notice').hidden = true;
        $('content').hidden = false;
        document.title = '모든 영상 · 동영상';
        const was = viewAll;
        viewAll = true;
        viewFav = false;
        renderTabs();
        renderSortMenus();
        if ($('vsearch-input').value.trim()) runSearch(); else setSearchMode(false);
        // 영상을 보고 돌아오면 보던 만큼 다시 받아 그 자리로
        const keep = was || scrollMemory[scrollKey()] ? Math.max(ALL_PAGE, allState.items.length) : ALL_PAGE;
        allState.restoring = true;
        await loadAll(true);
        while (viewAll && allState.items.length < Math.min(keep, allState.total)) {
            const before = allState.items.length;
            await loadAll(false);
            if (allState.items.length === before) break;
        }
        allState.restoring = false;
        if (viewAll) window.scrollTo(0, scrollMemory[scrollKey()] || 0);
    }

    // 탭을 누르면 검색을 끝내고 그 화면으로
    ['tab-all', 'tab-every', 'tab-fav'].forEach(id => $(id).addEventListener('click', () => {
        if (!$('vsearch-input').value) return;
        $('vsearch-input').value = '';
        clearTimeout(searchTimer);
        searchSeq++;
        setSearchMode(false);
    }));

    async function setFavorite(path, on, retried) {
        on ? favs.add(path) : favs.delete(path);
        renderFavMarks(path);
        const { status, data } = await postJson('/api/videos/favorite', { path, on }).catch(() => ({ status: 0, data: {} }));
        if (status === 401 && !retried && await renewSession()) return setFavorite(path, on, true);
        if (status !== 200) {
            // 저장하지 못하면 되돌림
            on ? favs.delete(path) : favs.add(path);
            renderFavMarks(path);
            return false;
        }
        renderFavCount(data.count);
        return true;
    }

    // 화면에 보이는 같은 영상의 별(목록 여러 곳·재생 화면)을 모두 맞춤
    function renderFavMarks(path) {
        const on = favs.has(path);
        const label = on ? '즐겨찾기에서 빼기' : '즐겨찾기에 넣기';
        document.querySelectorAll('a.tile[data-path]').forEach(tile => {
            if (tile.dataset.path !== path) return;
            const star = tile.querySelector('.fav-star');
            if (!star) return;
            star.classList.toggle('is-on', on);
            star.setAttribute('aria-pressed', String(on));
            star.setAttribute('aria-label', label);
            star.title = label;
        });
        if (player.path === path) renderFavButton();
    }

    // 별을 누르면 영상을 열지 않고 넣고 빼기만 (영상 칸을 누르는 처리보다 먼저 받음)
    function onStar(e) {
        const star = e.target.closest && e.target.closest('.fav-star');
        if (!star) return;
        e.preventDefault();
        e.stopPropagation();
        const tile = star.closest('a.tile');
        if (tile) setFavorite(tile.dataset.path, !favs.has(tile.dataset.path));
    }
    document.addEventListener('click', onStar, true);
    document.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') onStar(e); }, true);

    // ==========================================
    // 재생
    // ==========================================
    const video = $('video');
    const kit = window.VideoKit;
    const all = sel => $('player').querySelectorAll(sel);
    const acts = name => all(`[data-act="${name}"]`);
    const icon = name => `<svg class="i" aria-hidden="true"><use href="#v-${name}"></use></svg>`;
    const folderText = path => path.includes('/') ? path.slice(0, path.lastIndexOf('/')).replace(/\//g, ' / ') : '전체';

    function applyVolume() {
        let saved = null;
        try { saved = JSON.parse(storageGet(VOLUME_KEY, 'null')); } catch (e) { saved = null; }
        if (!saved || typeof saved.volume !== 'number') return;
        video.volume = Math.min(1, Math.max(0, saved.volume));
        video.muted = !!saved.muted;
    }
    applyVolume();
    // 브라우저 기본 재생기의 소리 단추·막대로 바꾸면 저장
    video.addEventListener('volumechange', () => {
        storageSet(VOLUME_KEY, JSON.stringify({ volume: Math.round(video.volume * 100) / 100, muted: video.muted }));
    });
    // 다른 창(탭)에서 바꾸면 이 창에도 맞춤
    window.addEventListener('storage', e => { if (e.key === VOLUME_KEY) applyVolume(); });
    const player = { path: null, timer: null, lastSaved: null, pendingSave: null, resumeAt: 0, played: 0, lastTime: 0, viewSent: false, autoFrom: null,
                     // opened: 영상 정보를 한 번이라도 받은 영상, reconnect: 끊겨서 다시 받는 동안 돌아갈 자리, pointer: 마지막으로 쓴 것(mouse·touch)
                     opened: null, reconnect: null, decodeTries: 0, pointer: 'mouse', ignoreTap: false };

    function saveProgress(keepalive) {
        if (!player.path || player.reconnect || !isFinite(video.duration) || !video.duration) return;
        const position = Math.round(video.currentTime * 10) / 10;
        if (position < SAVE_MIN && !player.saved) return;
        player.saved = true;
        const key = `${player.path}:${Math.round(position)}`;
        if (player.lastSaved === key) return;
        player.lastSaved = key;
        player.pendingSave = postJson('/api/videos/progress', { path: player.path, position, duration: Math.round(video.duration * 10) / 10 }, keepalive)
            .catch(() => { player.lastSaved = null; });
    }

    // ==========================================
    // 재생 정보: 미리 받아 둔 시간·받는 속도·멈춰서 기다린 횟수(네트워크), 건너뛴 프레임(기기 성능)
    // 받는 속도는 '미리 받아 둔 끝 지점이 1초에 몇 초분 늘었는지 × 영상 평균 비트레이트'로 어림함
    // ==========================================
    // frames: 1초마다 (건너뛴 프레임 수, 그린 프레임 수). 건너뛰기·이어 보기 직후에는 키프레임부터 목표 위치까지 풀고 버린 프레임이
    // '건너뛴 프레임'으로 잡혀(이 NAS 영상은 키프레임이 10초마다라 수백 장) 기기 성능 문제로 잘못 보이므로, 그동안은 세지 않음
    const stats = { timer: null, waits: 0, lastEnd: null, lastAt: 0, speeds: [], frames: [], dropped: 0, total: 0, quietUntil: 0 };
    const FRAME_WINDOW = 10;     // 최근 몇 초의 프레임으로 판단할지
    const SEEK_QUIET_MS = 3000;  // 건너뛰기·재생 시작 뒤 프레임을 세지 않는 시간

    function bufferedAhead() {
        const t = video.currentTime;
        for (let i = 0; i < video.buffered.length; i++) {
            if (video.buffered.start(i) <= t + 0.5 && video.buffered.end(i) >= t) return { ahead: video.buffered.end(i) - t, end: video.buffered.end(i) };
        }
        return { ahead: 0, end: t };
    }

    const mbps = bits => `${(bits / 1e6).toFixed(bits >= 1e7 ? 0 : 1)}Mbps`;

    function resetStats() {
        stats.waits = 0;
        stats.lastEnd = null;
        stats.speeds = [];
        const q = video.getVideoPlaybackQuality ? video.getVideoPlaybackQuality() : null;
        stats.frames = [];
        stats.dropped = 0;
        stats.total = 0;
        stats.quietUntil = performance.now() + SEEK_QUIET_MS;
        stats.last = q ? [q.droppedVideoFrames, q.totalVideoFrames] : null;
    }

    function renderStats() {
        if ($('stats').hidden || !player.path) return;
        const info = currentList.find(v => v.path === player.path);
        const bitrate = info && info.size && isFinite(video.duration) && video.duration ? info.size * 8 / video.duration : 0;
        const { ahead, end } = bufferedAhead();
        const now = performance.now();
        if (stats.lastEnd != null && end >= stats.lastEnd && now > stats.lastAt) {
            const grew = (end - stats.lastEnd) / ((now - stats.lastAt) / 1000);
            // 다 받아 두면 더 늘지 않으므로 그때는 속도를 세지 않음
            if (end < video.duration - 1) { stats.speeds.push(grew * bitrate); if (stats.speeds.length > 5) stats.speeds.shift(); }
        }
        stats.lastEnd = end;
        stats.lastAt = now;
        const speed = stats.speeds.length ? stats.speeds.reduce((a, b) => a + b, 0) / stats.speeds.length : null;
        const q = video.getVideoPlaybackQuality ? video.getVideoPlaybackQuality() : null;
        // 재생 중이고 건너뛰기 직후가 아닐 때만 1초 동안 늘어난 만큼을 셈
        if (q && stats.last) {
            const d = q.droppedVideoFrames - stats.last[0], t = q.totalVideoFrames - stats.last[1];
            if (!video.paused && !video.seeking && now > stats.quietUntil && t >= 0 && d >= 0) {
                stats.frames.push([d, t]);
                if (stats.frames.length > FRAME_WINDOW) stats.frames.shift();
                stats.dropped += d;
                stats.total += t;
            }
        }
        if (q) stats.last = [q.droppedVideoFrames, q.totalVideoFrames];
        const recent = stats.frames.reduce((acc, [d, t]) => [acc[0] + d, acc[1] + t], [0, 0]);
        const dropped = q ? recent[0] : null;
        const total = q ? recent[1] : null;
        const dropRatio = total ? dropped / total : 0;

        const set = (id, text, cls) => { const el = $(id); el.textContent = text; el.className = cls || ''; };
        const full = end >= video.duration - 1;
        set('st-buffer', full ? '끝까지 받음' : `${ahead.toFixed(1)}초`, ahead < 3 && !full && !video.paused ? 'is-bad' : ahead >= 10 || full ? 'is-ok' : '');
        set('st-speed', speed == null ? (full ? '–' : '재는 중') : mbps(speed), speed != null && bitrate && speed < bitrate ? 'is-bad' : speed != null ? 'is-ok' : '');
        set('st-bitrate', bitrate ? mbps(bitrate) : '–');
        set('st-waits', `${stats.waits}번`, stats.waits ? 'is-bad' : '');
        set('st-dropped', q ? `최근 ${stats.frames.length}초 ${dropped} / ${total} (${(dropRatio * 100).toFixed(1)}%) · 전체 ${stats.dropped}` : '이 브라우저는 알 수 없음',
            dropRatio > DROP_BAD_RATIO ? 'is-bad' : '');
        set('st-size', video.videoWidth ? `${video.videoWidth}×${video.videoHeight}` : '–');

        let verdict = '재생 중 문제 없음', cls = 'is-ok';
        if (stats.waits && (ahead < 1 || (speed != null && bitrate && speed < bitrate))) {
            verdict = '네트워크가 느려 멈춤: 받는 속도가 영상에 필요한 속도보다 느립니다'; cls = 'is-bad';
        } else if (dropRatio > DROP_BAD_RATIO && stats.frames.length >= 5 && total > 60) {
            verdict = '기기가 영상을 푸는 속도가 부족해 화면이 끊김'; cls = 'is-bad';
        } else if (stats.waits) {
            verdict = '잠깐 멈췄던 적이 있음 (건너뛰기 직후라면 정상)'; cls = '';
        }
        $('stats-verdict').textContent = verdict;
        $('stats-verdict').className = `stats-verdict ${cls}`;
    }

    function setStatsOpen(open) {
        $('stats').hidden = !open;
        storageSet(STATS_KEY, open ? '1' : '');
        clearInterval(stats.timer);
        if (open) { renderStats(); stats.timer = setInterval(renderStats, 1000); }
    }
    // 재생 중에 데이터가 모자라 멈춤 (건너뛰기 직후의 기다림은 세지 않음)
    let seekingAt = 0;
    video.addEventListener('seeking', () => { seekingAt = performance.now(); stats.lastEnd = null; stats.quietUntil = seekingAt + SEEK_QUIET_MS; stats.frames = []; });
    video.addEventListener('playing', () => { stats.quietUntil = Math.max(stats.quietUntil, performance.now() + 1000); });
    video.addEventListener('waiting', () => { if (performance.now() - seekingAt > 1500 && video.currentTime > 0.5) stats.waits++; });

    // ==========================================
    // 랜덤 재생: 폴더(하위 폴더 포함, 맨 위면 전체)에서 바로 재생되는 영상을 누를 때마다 새로 섞어 차례로.
    // 다 돌면 다시 섞어 이어 감(같은 영상이 바로 이어지지 않게). 이전은 방금 본 영상. 목록으로 돌아가면 끝
    // ==========================================
    // unseen: 한 번도 재생 안 한 영상만 — 한 바퀴 돌면 끝(다시 섞지 않음)
    let random = null;  // { base: [{path,name,folder,seen}], order: 섞은 순서(다 돌면 이어 붙임), pos: 지금 위치, on: 켜졌는지, fav: 즐겨찾기만인지, unseen }

    function shuffled(list) {
        const a = list.slice();
        for (let i = a.length - 1; i > 0; i--) {
            const j = Math.floor(Math.random() * (i + 1));
            [a[i], a[j]] = [a[j], a[i]];
        }
        return a;
    }

    function randomNext() {
        if (random.pos >= random.order.length - 1) {
            if (random.unseen) return null;
            const more = shuffled(random.base);
            const cur = random.order[random.pos];
            if (more.length > 1 && cur && more[0].path === cur.path) more.push(more.shift());
            random.order = random.order.concat(more);
        }
        return random.order[random.pos + 1];
    }

    // 영상을 열 때: 랜덤 순서의 앞·뒤 영상이면 위치를 옮기고, 랜덤과 상관없는 영상이면 랜덤을 끝냄 (꺼 둔 동안은 그대로 둠)
    function syncRandom(path) {
        if (!random || !random.on) return;
        let at = [random.pos, random.pos + 1, random.pos - 1].find(i => random.order[i] && random.order[i].path === path);
        // 이어지는 영상 목록에서 몇 칸 뒤의 영상을 골랐으면 그 자리로
        if (at === undefined) at = random.order.findIndex((v, i) => i > random.pos && v.path === path);
        if (at < 0) random = null;
        else random.pos = at;
    }

    function renderRandom() {
        const chip = $('random-chip');
        chip.hidden = !random;
        if (!random) return;
        const total = random.base.length;
        const what = random.unseen ? '안 본 것 랜덤' : random.fav ? '즐겨찾기 랜덤' : '랜덤';
        $('random-chip-text').textContent = random.on ? `${random.unseen ? '안 본 것 랜덤' : '랜덤'} ${(random.pos % total) + 1} / ${total.toLocaleString()}` : `${random.unseen ? '안 본 것 랜덤' : '랜덤'} 끔`;
        chip.classList.toggle('is-fav', !!random.fav && !random.unseen);
        chip.classList.toggle('is-unseen', !!random.unseen);
        chip.setAttribute('aria-pressed', String(random.on));
        chip.title = random.on ? `${what} 재생 끄기 (같은 폴더 순서로)` : `${what} 재생 다시 켜기`;
    }

    $('random-chip').addEventListener('click', () => {
        if (!random) return;
        random.on = !random.on;
        player.nextPrepared = false;
        updateNavButtons();
    });

    function renderRandomButton() {
        $('random-text').textContent = currentDir ? '이 폴더 랜덤 재생' : '전체 랜덤 재생';
    }

    // 랜덤에 쓸 영상 목록 (fav: 즐겨찾기만, 아니면 지금 폴더·모든 영상). 로그인이 필요하면 null
    async function fetchRandomList(fav) {
        try {
            const data = await api(fav ? '/api/videos/random?fav=1' : `/api/videos/random?p=${enc(viewAll ? '' : currentDir)}`);
            return (data && data.videos) || [];
        } catch (e) {
            if (e instanceof LoginNeeded) { showLogin(); return null; }
            return [];
        }
    }

    // fav: 즐겨찾기만 (폴더와 상관없이), unseen: 한 번도 재생 안 한 영상만, list: 이미 받아 둔 목록
    async function startRandom(fav, unseen, list) {
        const btn = $(fav ? 'fav-random-btn' : viewAll ? 'all-random-btn' : 'random-btn');
        const text = $(fav ? 'fav-random-text' : viewAll ? 'all-random-text' : 'random-text');
        if (!list) {
            btn.disabled = true;
            list = await fetchRandomList(fav);
            btn.disabled = false;
            if (list === null) return;
        }
        if (unseen) list = list.filter(v => !v.seen);
        if (!list.length) {
            text.textContent = unseen ? '안 본 영상이 없어요' : '재생할 영상이 없습니다';
            setTimeout(() => { if (fav) text.textContent = '즐겨찾기 랜덤 재생'; else if (viewAll) text.textContent = '전체 랜덤 재생'; else renderRandomButton(); }, 2000);
            return;
        }
        const order = shuffled(list);
        random = { base: list, order, pos: 0, on: true, fav, unseen: !!unseen };
        scrollMemory[scrollKey()] = window.scrollY;
        history.pushState({ fromList: true }, '', videoHref(order[0].path));
        route();
    }
    $('random-btn').addEventListener('click', () => startRandom(false));
    $('fav-random-btn').addEventListener('click', () => startRandom(true));
    $('all-random-btn').addEventListener('click', () => startRandom(false));

    // 랜덤 단추 옆 ▾: 누르면 '모두 섞어 재생' / '안 본 영상만' (개수는 열 때 받아 옴)
    const EYE_OFF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3.2 3.9M6.6 6.6C3.8 8.4 2 12 2 12s4 7 10 7a9.6 9.6 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2"></path></svg>';
    const SHUFFLE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5"></path></svg>';
    function closeRandomMenus() {
        document.querySelectorAll('.random-menu').forEach(m => { m.hidden = true; });
        document.querySelectorAll('.random-more').forEach(b => b.setAttribute('aria-expanded', 'false'));
    }
    [['random-btn', false], ['all-random-btn', false], ['fav-random-btn', true]].forEach(([id, fav]) => {
        const btn = $(id);
        const wrap = document.createElement('span');
        wrap.className = 'random-split';
        btn.parentNode.insertBefore(wrap, btn);
        const more = document.createElement('button');
        more.type = 'button';
        more.className = 'random-btn random-more';
        more.id = id.replace('-btn', '-more');
        more.title = '랜덤 재생 고르기';
        more.setAttribute('aria-haspopup', 'true');
        more.setAttribute('aria-expanded', 'false');
        more.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"></path></svg>';
        const menu = document.createElement('div');
        menu.className = 'random-menu';
        menu.setAttribute('role', 'menu');
        menu.hidden = true;
        wrap.append(btn, more, menu);
        // 숨김은 원래 단추를 따라감 (즐겨찾기·모든 영상이 비면 단추를 숨김)
        new MutationObserver(() => { wrap.hidden = btn.hidden; }).observe(btn, { attributes: true, attributeFilter: ['hidden'] });
        wrap.hidden = btn.hidden;
        let list = null;
        more.addEventListener('click', async e => {
            e.stopPropagation();
            if (!menu.hidden) { closeRandomMenus(); return; }
            closeRandomMenus();
            more.setAttribute('aria-expanded', 'true');
            menu.hidden = false;
            menu.innerHTML = '<div class="random-menu-wait">세는 중…</div>';
            list = await fetchRandomList(fav);
            if (list === null) { closeRandomMenus(); return; }
            if (menu.hidden) return;
            const all = list.length, unseen = list.filter(v => !v.seen).length;
            const where = fav ? '즐겨찾기' : viewAll || !currentDir ? '전체' : '이 폴더';
            menu.innerHTML = `<button type="button" role="menuitem" data-unseen="0"${all ? '' : ' disabled'}>${SHUFFLE}<span>모두 섞어 재생<small>${where} 영상 ${all.toLocaleString()}개</small></span></button>`
                + `<button type="button" role="menuitem" data-unseen="1"${unseen ? '' : ' disabled'}>${EYE_OFF}<span><b>안 본 영상만</b><small>${unseen ? `한 번도 재생 안 한 ${unseen.toLocaleString()}개` : '안 본 영상이 없어요'}</small></span></button>`;
        });
        menu.addEventListener('click', e => {
            const item = e.target.closest('button[data-unseen]');
            if (!item || item.disabled) return;
            e.stopPropagation();
            closeRandomMenus();
            startRandom(fav, item.dataset.unseen === '1', list);
        });
    });
    document.addEventListener('click', e => { if (!e.target.closest('.random-split')) closeRandomMenus(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') closeRandomMenus(); });

    function nextVideo() {
        if (random && random.on) return randomNext();
        const i = currentList.findIndex(v => v.path === player.path);
        return i >= 0 ? currentList.slice(i + 1).find(v => v.playable) : null;
    }

    function prevVideo() {
        if (random && random.on) return random.pos > 0 ? random.order[random.pos - 1] : null;
        const i = currentList.findIndex(v => v.path === player.path);
        return i > 0 ? currentList.slice(0, i).reverse().find(v => v.playable) : null;
    }

    // 이전·다음 단추: 같은 폴더(랜덤이면 섞은 순서)에서 재생할 수 있는 앞·뒤 영상 (없으면 흐리게, 마우스를 올리면 이름)
    function updateNavButtons() {
        const nextLabel = random && random.on ? (random.unseen ? '안 본 것 랜덤 다음' : random.fav ? '즐겨찾기 랜덤 다음' : '랜덤 다음') : '다음';
        [['prev', prevVideo(), '이전'], ['next', nextVideo(), nextLabel]].forEach(([act, v, label]) => {
            acts(act).forEach(btn => {
                btn.disabled = !v;
                btn.dataset.path = v ? v.path : '';
                btn.removeAttribute('title');
                btn.setAttribute('aria-label', v ? `${label} 영상: ${v.name}` : `${label} 영상 없음`);
            });
            $(`${act}-name`).textContent = v ? `${label} · ${v.name}` : '';
        });
        renderRandom();
        if (panel.tab === 'list') renderPanel(true);
    }

    // ==========================================
    // 배치: 세운 휴대폰은 영상 위·목록 아래(.is-tall), 눕히거나 전체화면·PC면 영상이 가득
    // ==========================================
    const tallMedia = window.matchMedia('(orientation: portrait) and (max-width: 820px)');
    const isTall = () => $('player').classList.contains('is-tall');

    function layout() {
        const el = $('player');
        if (el.hidden) return;
        const tall = tallMedia.matches && !fullscreenEl();
        const changed = tall !== isTall();
        el.classList.toggle('is-tall', tall);
        // 세로 영상은 화면의 60%까지 크게, 가로 영상은 16:9보다 낮아지지 않게(단추 자리)
        const w = window.innerWidth, natural = video.videoWidth ? w * video.videoHeight / video.videoWidth : 0;
        el.style.setProperty('--stage-h', `${Math.round(Math.max(w * 9 / 16, Math.min(natural, window.innerHeight * 0.6)))}px`);
        placeSubs();
        if (changed) { closeSheet(); renderPanel(true); }
    }
    window.addEventListener('resize', layout);
    new ResizeObserver(() => placeSubs()).observe($('stage'));

    const subs = kit.createSubs(video, $('subs'));
    // 조작 줄이 떠 있으면 자막이 그 위로 비켜남
    function placeSubs() {
        const on = $('player').classList.contains('ui-on');
        const bar = isTall() ? 16 : on ? $('p-bottom').offsetHeight - 30 : 0;
        subs.place({ top: on ? $('player').querySelector('.player-top').offsetHeight - 18 : 0, bottom: bar });
    }

    // 위쪽 줄·가운데 단추·아래 조작 줄은 누르거나 마우스를 움직이면 떴다가 UI_HIDE_MS 뒤 사라짐 (일시정지 중·줄 위에 마우스가 있으면 그대로)
    function showUi() {
        $('player').classList.add('ui-on');
        placeSubs();
        clearTimeout(player.uiTimer);
        player.uiTimer = setTimeout(hideUi, UI_HIDE_MS);
    }
    // force: 휴대폰에서 영상을 눌러 숨길 때 (일시정지 중이어도)
    function hideUi(force) {
        if ($('player').hidden) return;
        if (force !== true) {
            if (video.paused) return;
            const over = player.pointer === 'mouse' && $('player').querySelector('.player-top button:hover, .p-bottom > :hover');
            if (over || sheet.kind || bar.dragging) { player.uiTimer = setTimeout(hideUi, UI_HIDE_MS); return; }
        }
        clearTimeout(player.uiTimer);
        $('player').classList.remove('ui-on');
        placeSubs();
    }
    $('player').addEventListener('pointermove', e => { if (e.pointerType === 'mouse') { player.pointer = 'mouse'; showUi(); } });
    // 창(자막·속도·더 보기) 밖을 누르면 창만 닫고, 그 누르기로는 다른 일을 하지 않음
    document.addEventListener('pointerdown', e => {
        player.pointer = e.pointerType === 'mouse' ? 'mouse' : 'touch';
        player.ignoreTap = false;
        if (!sheet.kind || e.target.closest('.sheet, [data-act="subs"], [data-act="rate"], [data-act="more"]')) return;
        closeSheet();
        player.ignoreTap = e.target === video;
    }, true);
    video.addEventListener('click', e => {
        if (e.pointerType && e.pointerType !== 'mouse') return;     // 손가락은 아래 손동작에서
        if (player.ignoreTap) { player.ignoreTap = false; return; }
        togglePlay();
    });
    video.addEventListener('dblclick', () => { if (player.pointer === 'mouse') toggleFullscreen(); });
    video.addEventListener('play', showUi);
    video.addEventListener('pause', showUi);

    // 손동작 (videos-kit.js): 한 번 = 조작 줄, 양옆 두 번 = 건너뛰기, 가운데 두 번 = 전체화면, 꾹 = 누르는 동안 2배속
    const gestures = kit.createGestures($('stage'), {
        accepts: target => !player.ignoreTap && (target === video || target === $('stage')),
        single() { if ($('player').classList.contains('ui-on')) hideUi(true); else showUi(); },
        center: () => toggleFullscreen(),
        skip(dir, count) {
            if (video.readyState < 1) return;
            video.currentTime = Math.max(0, Math.min(seekEnd(), video.currentTime + dir * seekStep));
            const el = $('tap-side');
            el.classList.toggle('is-left', dir < 0);
            el.classList.add('show');
            $('tap-text').textContent = `${dir > 0 ? '+' : '−'}${seekStep * count}초`;
            clearTimeout(player.tapTimer);
            player.tapTimer = setTimeout(() => el.classList.remove('show'), 650);
        },
        hold(on) {
            if (on && (video.paused || video.readyState < 3)) return false;
            const fast = rate >= 2 ? 3 : 2;
            video.playbackRate = on ? fast : rate;
            $('hold-pill').textContent = `${fast}배속으로 넘기는 중 ▶▶`;
            $('hold-pill').classList.toggle('show', on);
            if (on) hideUi(true);
            return true;
        },
    });

    // 받는 중·끊김 (videos-kit.js): 끊기면 서버에 다시 닿을 때까지 물어보다가 보던 자리부터 다시 받음
    const waiting = kit.createWaiting(video, $('wait'), $('wait-text'), {
        active: () => !!player.path && video.hasAttribute('src') && $('player-msg').hidden,
        async probe() {
            const path = player.path;
            try {
                const st = await Promise.race([api(`/api/videos/status?p=${enc(path)}`), new Promise((_, no) => setTimeout(() => no(new Error('늦음')), 6000))]);
                if (st || player.path !== path) return true;
                waiting.stop();
                showMessage('이 영상을 찾을 수 없습니다.<br><small>지워졌거나 다른 폴더로 옮겨졌어요.</small>');
            } catch (e) {
                if (e instanceof LoginNeeded) showLogin();
            }
            return false;
        },
        reload() {
            if (!player.path) return;
            // 아직 열리기 전이었으면 이어 볼 자리로
            player.reconnect = player.reconnect || { at: video.currentTime || player.lastTime || player.resumeAt };
            const paused = video.paused;
            video.src = fileUrl(player.path);
            video.load();
            applyRate();
            if (!paused) video.play().catch(() => {});
        },
        giveUp() {
            waiting.stop();
            showMessage('영상을 다시 잇지 못했습니다.<div class="conv-actions"><button type="button" data-retry>다시 해 보기</button></div>');
        },
    });
    $('player-msg').addEventListener('click', e => {
        if (!e.target.closest('[data-retry]') || !player.path) return;
        $('player-msg').hidden = true;
        player.resumeAt = player.reconnect ? player.reconnect.at : video.currentTime || player.lastTime;
        player.reconnect = null;
        startPlayback(player.path);
    });

    // 전체화면은 재생 화면 전체를 키움 (영상만 키우면 그 위에 단추·자막을 못 올림)
    // 아이폰은 요소 전체화면이 없어 아이폰 재생기로 엶 (그동안 자막은 기본 자막으로)
    const fullscreenEl = () => document.fullscreenElement || document.webkitFullscreenElement || null;
    function toggleFullscreen() {
        const el = $('player');
        if (fullscreenEl()) {
            const exit = document.exitFullscreen || document.webkitExitFullscreen;
            if (exit) Promise.resolve(exit.call(document)).catch(() => {});
            return;
        }
        const req = el.requestFullscreen || el.webkitRequestFullscreen;
        if (req) {
            Promise.resolve(req.call(el)).then(() => {
                // 휴대폰: 가로 영상이면 화면을 가로로 (못 하는 기기는 그냥 둠)
                if (video.videoWidth > video.videoHeight && screen.orientation && screen.orientation.lock) screen.orientation.lock('landscape').catch(() => {});
            }).catch(() => {});
        } else if (video.webkitEnterFullscreen) {
            video.webkitEnterFullscreen();
        }
    }
    function onFullscreenChange() {
        const on = fullscreenEl() === $('player');
        $('player').classList.toggle('is-fs', on);
        acts('full').forEach(b => {
            b.setAttribute('aria-label', on ? '전체화면 끝내기' : '전체화면');
            if (b.title) b.title = on ? '전체화면 끝내기 (F)' : '전체화면 (F)';
        });
        layout();
    }
    document.addEventListener('fullscreenchange', onFullscreenChange);
    document.addEventListener('webkitfullscreenchange', onFullscreenChange);
    video.addEventListener('webkitbeginfullscreen', () => subs.native(true));
    video.addEventListener('webkitendfullscreen', () => subs.native(false));

    // 작은 창: 다른 창을 보는 동안에도 영상이 떠 있음 (자막은 함께 나오지 않음)
    const applePip = !!video.webkitSupportsPresentationMode && video.webkitSupportsPresentationMode('picture-in-picture');
    $('player').classList.toggle('no-pip', !document.pictureInPictureEnabled && !applePip);
    async function togglePip() {
        if ($('player').classList.contains('no-pip')) return;
        try {
            if (document.pictureInPictureElement) await document.exitPictureInPicture();
            else if (video.requestPictureInPicture) await video.requestPictureInPicture();
            else video.webkitSetPresentationMode(video.webkitPresentationMode === 'picture-in-picture' ? 'inline' : 'picture-in-picture');
        } catch (e) { flashOsd('작은 창을 열지 못했어요'); }
    }

    // ==========================================
    // 단추: 같은 일을 하는 단추가 여러 곳(가운데·조작 줄·아래 판)에 있어 data-act로 한곳에서
    // ==========================================
    const ACTS = {
        play: () => togglePlay(), back: () => seekBy(-1), fwd: () => seekBy(1),
        prev: btn => goTo(btn.dataset.path), next: btn => goToNext(btn.dataset.path),
        fav: () => toggleFavorite(), mark: () => addMark(), loop: () => pressLoop(), pip: () => togglePip(), full: () => toggleFullscreen(),
        panel: () => setPanel(!$('player').classList.contains('panel-open')),
        subs: () => openSheet('subs'), rate: () => openSheet('rate'), more: () => openSheet('more'),
    };
    $('player').addEventListener('click', e => {
        const btn = e.target.closest('[data-act]');
        if (!btn || btn.disabled) return;
        ACTS[btn.dataset.act](btn);
        showUi();
    });
    // 마우스·손가락으로 누른 단추(목록·장면·탭도)에 초점이 남으면 다음 Space가 그 단추를 또 누름 → 뺌 (키보드로 누른 것은 그대로)
    $('player').addEventListener('click', e => {
        const btn = e.detail && e.target.closest('button');
        if (btn) btn.blur();
    });

    function togglePlay() {
        if (!player.path || video.readyState < 1 && !video.src) return;
        if (video.paused || video.ended) video.play().catch(() => {}); else video.pause();
    }
    function renderPlayState() {
        const playing = !video.paused && !video.ended;
        $('player').classList.toggle('is-playing-now', playing);
        acts('play').forEach(b => {
            b.setAttribute('aria-label', playing ? '일시정지' : '재생');
            b.title = playing ? '일시정지 (Space)' : '재생 (Space)';
        });
    }
    ['play', 'pause', 'ended', 'emptied'].forEach(ev => video.addEventListener(ev, renderPlayState));

    // ==========================================
    // 재생바: 막대 8px, 위아래 28px 어디를 눌러도 됨. 끄는 동안은 그림만 옮기고 놓을 때 건너뜀(끌면서 영상을 계속 찾으면 NAS가 바빠짐).
    // 끌거나 마우스를 올리면 그 자리의 장면. 손가락을 막대에서 위아래로 멀리 떼면 천천히 움직임 (긴 영상에서 자리 맞추기)
    // ==========================================
    const bar = { dragging: false, ratio: 0, x: 0, y: 0, fine: false };
    const SLOW_STEPS = [[110, 1 / 12], [50, 1 / 4]];
    const DRAG_HINT_KEY = 'videos_drag_hint';
    const barEnd = () => (isFinite(video.duration) && video.duration > 0) ? video.duration : seekEnd();
    const barTrack = $('seekbar').querySelector('.sb-track');
    const timeTexts = all('.js-time');
    function barRatio(e) {
        const r = barTrack.getBoundingClientRect();
        return r.width ? Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) : 0;
    }
    function drawBar(doneRatio) {
        const end = barEnd();
        const pct = v => `${(Math.min(1, Math.max(0, v)) * 100).toFixed(2)}%`;
        const done = doneRatio ?? (end ? video.currentTime / end : 0);
        $('sb-done').style.width = pct(done);
        $('sb-knob').style.left = pct(done);
        let buffered = 0;
        for (let i = 0; i < video.buffered.length; i++) {
            if (video.buffered.start(i) <= video.currentTime + 0.5) buffered = Math.max(buffered, video.buffered.end(i));
        }
        $('sb-buf').style.width = pct(end ? buffered / end : 0);
        const shown = doneRatio != null ? doneRatio * end : video.currentTime;
        const text = `${fmtTime(shown)} / ${isFinite(video.duration) && video.duration ? fmtTime(video.duration) : '--:--'}`;
        timeTexts.forEach(el => { if (el.textContent !== text) el.textContent = text; });
        $('seekbar').setAttribute('aria-valuemax', String(Math.round(end || 0)));
        $('seekbar').setAttribute('aria-valuenow', String(Math.round(shown || 0)));
    }
    function showTip(ratio) {
        const end = barEnd();
        const tip = $('sb-tip'), pic = $('sb-scene');
        $('sb-time').textContent = end ? fmtTime(ratio * end) : '';
        pic.hidden = !(end && scenes.ready);
        if (!pic.hidden) {
            scenes.paint(pic, scenes.at(ratio * end));
            pic.classList.toggle('is-tall-pic', scenes.data.h > scenes.data.w);
        }
        // 막대 양 끝에서는 그림이 화면 밖으로 나가지 않게
        const seek = $('seekbar').getBoundingClientRect(), stage = $('stage').getBoundingClientRect(), track = barTrack.getBoundingClientRect();
        const edge = tip.offsetWidth / 2 + 6;
        const x = kit.clamp(track.left + ratio * track.width, stage.left + edge, Math.max(stage.left + edge, stage.right - edge));
        tip.style.left = `${x - seek.left}px`;
        $('sb-hover').style.left = `${(ratio * 100).toFixed(2)}%`;
    }
    function commitSeek(ratio) {
        const end = barEnd();
        if (!end) return;
        const target = ratio * end;
        // 끝까지 넘기면 바로 다음 영상
        if (isFinite(video.duration) && target >= video.duration - END_JUMP_SEC && goNextAuto()) return;
        video.currentTime = Math.max(0, Math.min(end, target));
    }
    $('seekbar').addEventListener('pointerdown', e => {
        if (e.button !== 0 || !player.path || !barEnd()) return;
        e.preventDefault();
        Object.assign(bar, { dragging: true, ratio: barRatio(e), x: e.clientX, y: e.clientY, fine: false });
        $('seekbar').setPointerCapture(e.pointerId);
        $('seekbar').classList.add('is-drag');
        // 처음 몇 번만 알려 줌
        const seen = Number(storageGet(DRAG_HINT_KEY, '0'));
        const hint = e.pointerType !== 'mouse' && seen < 3 && barEnd() > 600;
        if (hint) storageSet(DRAG_HINT_KEY, String(seen + 1));
        $('sb-slow').textContent = hint ? `손가락을 ${isTall() ? '아래로 내리면' : '위로 올리면'} 천천히 움직여요` : '';
        drawBar(bar.ratio);
        showTip(bar.ratio);
    });
    $('seekbar').addEventListener('pointermove', e => {
        if (bar.dragging) {
            const slow = e.pointerType === 'mouse' ? null : SLOW_STEPS.find(([px]) => Math.abs(e.clientY - bar.y) >= px);
            if (slow) bar.fine = true;
            // 한 번 천천히 옮겼으면 그 자리에서 이어서 (손가락 자리로 튀지 않게)
            bar.ratio = bar.fine ? kit.clamp(bar.ratio + (e.clientX - bar.x) / (barTrack.offsetWidth || 1) * (slow ? slow[1] : 1), 0, 1) : barRatio(e);
            bar.x = e.clientX;
            if (bar.fine) $('sb-slow').textContent = slow ? `천천히 ×1/${Math.round(1 / slow[1])}` : '';
            drawBar(bar.ratio);
            showTip(bar.ratio);
        } else if (e.pointerType === 'mouse' && barEnd()) {
            $('sb-slow').textContent = '';
            $('seekbar').classList.add('is-hover');
            showTip(barRatio(e));
        }
    });
    $('seekbar').addEventListener('pointerleave', () => $('seekbar').classList.remove('is-hover'));
    function endDrag(e, commit) {
        if (!bar.dragging) return;
        bar.dragging = false;
        $('seekbar').classList.remove('is-drag');
        if (e.pointerType !== 'mouse') $('seekbar').classList.remove('is-hover');
        if (commit) commitSeek(bar.ratio);
        drawBar();
        showUi();
    }
    $('seekbar').addEventListener('pointerup', e => endDrag(e, true));
    $('seekbar').addEventListener('pointercancel', e => endDrag(e, false));
    ['timeupdate', 'durationchange', 'progress', 'loadedmetadata', 'seeking', 'emptied'].forEach(ev =>
        video.addEventListener(ev, () => { if (!bar.dragging && !player.reconnect) drawBar(); }));

    // 소리: 단추는 음소거, 옆에 크기 막대 (휴대폰은 기기 소리 단추로)
    function renderVolume() {
        const muted = video.muted || video.volume === 0;
        $('mute-btn').classList.toggle('is-muted', muted);
        $('mute-btn').setAttribute('aria-label', muted ? '소리 켜기' : '음소거');
        $('mute-btn').title = muted ? '소리 켜기 (M)' : '음소거 (M)';
        $('vol').value = String(video.muted ? 0 : video.volume);
    }
    video.addEventListener('volumechange', renderVolume);
    renderVolume();
    $('mute-btn').addEventListener('click', () => {
        if (video.muted || video.volume === 0) { video.muted = false; if (video.volume === 0) video.volume = 0.5; } else video.muted = true;
    });
    $('vol').addEventListener('input', () => { video.volume = Number($('vol').value); video.muted = video.volume === 0; });

    // 재생 속도 (이번에 보는 동안 다음 영상에도)
    let rate = 1;
    const rateText = r => `${Number.isInteger(r) ? r.toFixed(1) : r}×`;
    function applyRate() { video.defaultPlaybackRate = rate; video.playbackRate = rate; }
    function setRate(r) {
        rate = r;
        applyRate();
        all('.js-rate').forEach(el => { el.textContent = rateText(rate); });
        flashOsd(rate === 1 ? '보통 속도' : `${rate}배 속도`);
    }

    // ==========================================
    // 구간 되풀이: 한 번 누르면 시작, 또 누르면 끝(되풀이 시작), 한 번 더 누르면 그만
    // ==========================================
    const loop = { a: null, b: null, last: 0 };
    const LOOP_MIN_SEC = 1;
    function setLoop(a, b) {
        loop.a = a; loop.b = b;
        const el = $('sb-loop'), end = barEnd();
        el.hidden = a === null || !end;
        el.classList.toggle('is-open', b === null);
        if (!el.hidden) {
            el.style.left = `${a / end * 100}%`;
            el.style.width = `${((b === null ? Math.min(end, a + end * 0.04) : b) - a) / end * 100}%`;
        }
        all('.js-loop').forEach(btn => btn.setAttribute('aria-pressed', String(a !== null)));
    }
    function pressLoop() {
        if (video.readyState < 1) return;
        const t = video.currentTime;
        if (loop.a === null) { setLoop(t, null); flashOsd('여기부터 되풀이해요. 끝낼 곳에서 한 번 더 누르세요', 2600); return; }
        if (loop.b !== null) { setLoop(null, null); flashOsd('되풀이를 껐어요'); return; }
        if (t - loop.a < LOOP_MIN_SEC) { setLoop(null, null); flashOsd('되풀이를 껐어요'); return; }
        setLoop(loop.a, t);
        video.currentTime = loop.a;
        flashOsd(`${fmtTime(loop.a)}부터 ${fmtTime(loop.b)}까지 되풀이해요`, 2200);
    }
    // 구간 끝을 지나는 순간 처음으로 (구간 밖으로 직접 건너뛴 것은 막지 않음)
    video.addEventListener('timeupdate', () => {
        const t = video.currentTime;
        if (loop.b !== null && !video.seeking && t >= loop.b && loop.last < loop.b && t - loop.last < 3) { video.currentTime = loop.a; loop.last = loop.a; return; }
        loop.last = t;
    });

    // ==========================================
    // 아래(오른쪽) 판: 이어지는 영상·장면·책갈피
    // ==========================================
    const PANEL_KEY = 'videos_panel';
    // 목록이 길면 지금 영상 둘레만
    const LIST_BEFORE = 40, LIST_AFTER = 120, RANDOM_AFTER = 30;
    const panel = { tab: 'list' };
    const marks = { list: [] };
    const panelVisible = () => isTall() || $('player').classList.contains('panel-open');

    function setPanel(open, tab) {
        $('player').classList.toggle('panel-open', open);
        acts('panel').forEach(b => { if (b.classList.contains('js-panel')) b.setAttribute('aria-expanded', String(open)); });
        if (window.matchMedia('(hover: hover)').matches) storageSet(PANEL_KEY, open ? '1' : '');
        if (tab) panel.tab = tab;
        $('seekbar').classList.remove('is-hover');
        placeSubs();
        renderPanel(true);
    }
    if (window.matchMedia('(hover: hover)').matches && storageGet(PANEL_KEY, '') === '1') $('player').classList.add('panel-open');

    all('.pp-tabs [data-tab]').forEach(btn => btn.addEventListener('click', () => { panel.tab = btn.dataset.tab; closeSheet(); renderPanel(true); }));

    // goHere: 지금 영상·장면이 보이게 굴림
    function renderPanel(goHere) {
        all('.pp-tabs [data-tab]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.tab === panel.tab)));
        all('.js-panel').forEach(b => b.setAttribute('aria-expanded', String($('player').classList.contains('panel-open'))));
        if (!player.path || !panelVisible()) return;
        const body = $('pp-body');
        const keep = body.scrollTop;
        body.innerHTML = panel.tab === 'list' ? listHtml() : panel.tab === 'scenes' ? scenesHtml() : marksHtml();
        if (panel.tab === 'scenes' && scenes.ready) body.querySelectorAll('.pp-scene').forEach((el, i) => scenes.paint(el, i));
        body.scrollTop = keep;
        if (goHere) {
            const here = body.querySelector('.is-on');
            body.scrollTop = here ? Math.max(0, here.offsetTop - body.clientHeight / 3) : 0;
        }
    }

    function listState(v, next) {
        if (v.path === player.path) return '지금 재생 중';
        if (next && v.path === next.path) return '다음에 저절로 이어져요';
        const conv = 'convert' in v ? convertLabel(v) : '';
        if (conv) return conv;
        const p = v.progress;
        if (p && p.duration) return p.duration - p.position <= RESUME_END_MARGIN ? '다 봤어요' : `${fmtTime(p.position)}까지 봤어요`;
        return v.views || v.seen ? '본 영상이에요' : '안 봤어요';
    }
    function listHtml() {
        const next = nextVideo();
        let list;
        if (random && random.on) list = random.order.slice(Math.max(0, random.pos - 1), random.pos + 1 + RANDOM_AFTER);
        else {
            const at = Math.max(0, currentList.findIndex(v => v.path === player.path));
            list = currentList.slice(Math.max(0, at - LIST_BEFORE), at + LIST_AFTER);
        }
        if (!list.length) return '<p class="pp-empty">이어지는 영상이 없어요.</p>';
        return list.map(v => {
            const on = v.path === player.path, ratio = progressRatio(v.progress);
            return `<button type="button" class="pp-row${on ? ' is-on' : ''}" data-path="${esc(v.path)}"${on ? ' aria-current="true"' : ''}>
                <span class="pp-thumb"><img src="${thumbUrl(v.path)}" alt="" loading="lazy" decoding="async">${v.duration ? `<i>${fmtTime(v.duration)}</i>` : ''}${ratio ? `<u style="width:${(ratio * 100).toFixed(1)}%"></u>` : ''}</span>
                <span class="pp-info"><b>${esc(v.name)}</b><small>${esc(listState(v, next))}${random && random.on ? ` · ${esc(v.folder || '전체')}` : ''}</small></span></button>`;
        }).join('');
    }

    // 장면: 서버가 만들어 둔 그림을 칸마다. 누르면 그 장면부터
    const scenes = kit.createScenes(api, () => { if (panel.tab === 'scenes') renderPanel(scenes.ready); });
    const sceneNow = () => scenes.ready ? kit.clamp(Math.floor(video.currentTime / scenes.data.step + 0.02), 0, scenes.data.count - 1) : -1;
    const every = sec => sec >= 60 ? `${Math.floor(sec / 60)}분${Math.round(sec % 60) ? ` ${Math.round(sec % 60)}초` : ''}마다` : `${Math.max(1, Math.round(sec))}초마다`;
    function scenesHtml() {
        const d = scenes.data;
        if (!d) return '<p class="pp-empty">장면 그림을 찾는 중이에요…</p>';
        if (d.state === 'failed') return '<p class="pp-empty">이 영상은 장면 그림을 만들지 못했어요.</p>';
        if (d.state !== 'ready') {
            scenes.ask();
            return `<p class="pp-empty">장면 그림을 만드는 중이에요${d.total ? ` (${d.done} / ${d.total})` : ''}.<br>다 되면 여기에 저절로 나와요. 보통 1~3분 걸려요.</p>`;
        }
        const flags = new Set(marks.list.map(m => Math.floor(m.position / d.step))), now = sceneNow();
        return `<div class="pp-note"><span>누르면 그 장면부터 봐요</span><b>${every(d.step)}</b></div><div class="pp-scenes">`
            + Array.from({ length: d.count }, (_, i) => `<button type="button" class="pp-scene${i === now ? ' is-on' : ''}" data-sec="${scenes.time(i).toFixed(2)}" aria-label="${fmtTime(scenes.time(i))} 장면"><i>${fmtTime(scenes.time(i))}</i>${flags.has(i) ? icon('mark') : ''}</button>`).join('')
            + '</div>';
    }
    video.addEventListener('timeupdate', () => {
        if (panel.tab !== 'scenes' || !scenes.ready || !panelVisible()) return;
        const cells = $('pp-body').querySelectorAll('.pp-scene'), now = cells[sceneNow()];
        if (!now || now.classList.contains('is-on')) return;
        cells.forEach(c => c.classList.toggle('is-on', c === now));
    });

    // 책갈피 (서버에 저장 → 폰·PC 같음)
    function marksHtml() {
        const add = `<button type="button" class="pp-add" data-act="mark">${icon('plus')}지금 장면에 책갈피 넣기</button>`;
        if (!marks.list.length) return add + '<p class="pp-empty">다시 보고 싶은 장면에서 책갈피를 넣으면 여기에 모여요.</p>';
        return add + marks.list.map(m => {
            const day = /^\d+-(\d+)-(\d+)/.exec(m.created_at);
            return `<div class="pp-mark"><button type="button" class="pp-row" data-sec="${m.position}">
                <span class="pp-thumb"><img src="/api/videos/mark-shot?id=${m.id}" alt="" loading="lazy" decoding="async"></span>
                <span class="pp-info"><b>${fmtTime(m.position)}</b><small>${day ? `${Number(day[1])}월 ${Number(day[2])}일에 넣음` : ''}</small></span></button>
                <button type="button" class="p-btn" data-unmark="${m.id}" aria-label="${fmtTime(m.position)} 책갈피 빼기" title="책갈피 빼기">${icon('trash')}</button></div>`;
        }).join('');
    }
    function setMarks(list) {
        marks.list = list;
        drawMarks();
        if (panel.tab !== 'list') renderPanel(false);
    }
    function drawMarks() {
        const end = barEnd();
        $('mark-count').textContent = marks.list.length || '';
        $('sb-marks').innerHTML = end ? marks.list.map(m => `<i style="left:${(m.position / end * 100).toFixed(2)}%"></i>`).join('') : '';
    }
    async function loadMarks(path) {
        let data = null;
        try { data = await api(`/api/videos/marks?p=${enc(path)}`); } catch (e) { return; }
        if (data && player.path === path) setMarks(data.marks);
    }
    async function postMark(body, retried) {
        const { status, data } = await postJson('/api/videos/mark', body).catch(() => ({ status: 0, data: {} }));
        if (status === 401 && !retried && await renewSession()) return postMark(body, true);
        if (status === 200 && player.path === body.path) setMarks(data.marks);
        return { status, data };
    }
    async function addMark(position) {
        const path = player.path;
        if (!path || video.readyState < 1) return;
        const { status, data } = await postMark({ action: 'add', path, position: Math.round((position ?? video.currentTime) * 10) / 10 });
        if (player.path !== path) return;
        if (status === 200) flashOsd(data.added ? '책갈피를 넣었어요' : '이미 책갈피가 있는 곳이에요');
        else flashOsd(String(data.message || '저장하지 못했어요').replace(/^❌\s*/, ''));
    }
    async function removeMark(id) {
        const path = player.path, mark = marks.list.find(m => m.id === id);
        if (!mark) return;
        const { status } = await postMark({ action: 'remove', path, id });
        if (player.path !== path) return;
        if (status === 200) showToast(`${fmtTime(mark.position)} 책갈피를 뺐어요`, '되돌리기', () => { if (player.path === path) addMark(mark.position); });
        else flashOsd('저장하지 못했어요');
    }

    $('pp-body').addEventListener('click', e => {
        const un = e.target.closest('[data-unmark]');
        if (un) { removeMark(Number(un.dataset.unmark)); return; }
        const sec = e.target.closest('[data-sec]');
        if (sec) {
            if (video.readyState < 1) return;
            video.currentTime = Number(sec.dataset.sec);
            video.play().catch(() => {});
            return;
        }
        const row = e.target.closest('.pp-row[data-path]');
        if (!row || row.dataset.path === player.path) return;
        // 섞은 순서에서 뒤의 영상을 고른 것은 '다음'으로 넘긴 것과 같음
        const list = random && random.on ? random.order.slice(random.pos + 1) : [];
        (list.some(v => v.path === row.dataset.path) ? goToNext : goTo)(row.dataset.path);
    });
    $('pp-body').addEventListener('error', e => { if (e.target instanceof HTMLImageElement) e.target.remove(); }, true);

    // ==========================================
    // 자막·속도·더 보기 창
    // ==========================================
    const sheet = { kind: null };
    const SHEET_TITLES = { subs: '자막', rate: '재생 속도', more: '더 보기', keys: '키보드 단축키' };
    function openSheet(kind) {
        if (sheet.kind === kind) { closeSheet(); return; }
        sheet.kind = kind;
        renderSheet();
        $('sheet').hidden = false;
        $('sheet-body').scrollTop = 0;
    }
    function closeSheet() {
        if (!sheet.kind) return;
        sheet.kind = null;
        $('sheet').hidden = true;
        ['subs', 'rate', 'more'].forEach(k => acts(k).forEach(b => b.setAttribute('aria-expanded', 'false')));
        showUi();
    }
    const seg = (label, attr, value, choices, id, wrap) => `<div class="sh-field">${label ? `<span>${label}</span>` : ''}<div class="seg${wrap ? ' is-wrap' : ''}" role="radiogroup"${id ? ` id="${id}"` : ''}>`
        + choices.map(([v, text]) => `<button type="button" role="radio" ${attr}="${v}" aria-checked="${String(v) === String(value)}">${text}</button>`).join('') + '</div></div>';
    function renderSheet() {
        const kind = sheet.kind;
        $('sheet-title').textContent = SHEET_TITLES[kind];
        $('sheet').setAttribute('aria-label', SHEET_TITLES[kind]);
        $('sheet').dataset.kind = kind;
        ['subs', 'rate', 'more'].forEach(k => acts(k).forEach(b => b.setAttribute('aria-expanded', String(k === kind))));
        const body = $('sheet-body');
        if (kind === 'rate') {
            body.innerHTML = seg('', 'data-rate', rate, RATES.map(r => [r, r === 1 ? '보통' : `${r}배`]), 'rate-options', true);
        } else if (kind === 'subs') {
            const o = subs.opts, s = subs.shift;
            body.innerHTML = subs.has
                ? seg('', 'data-sub-on', o.on, [[true, '자막 켜기'], [false, '끄기']])
                    + seg('글자 크기', 'data-sub-size', o.size, [['s', '작게'], ['m', '보통'], ['l', '크게'], ['xl', '아주 크게']])
                    + seg('자리', 'data-sub-pos', o.pos, [['low', '아래'], ['mid', '조금 위'], ['top', '맨 위']])
                    + seg('뒷배경', 'data-sub-bg', o.bg, [['none', '없음'], ['half', '반투명'], ['solid', '진하게']])
                    + `<div class="sh-field"><span>자막이 말보다 빠르거나 늦을 때 (이 영상만)</span><div class="seg"><button type="button" data-sync="-1">− 빠르게</button>
                       <button type="button" data-sync="0" id="sync-now" title="누르면 처음대로">${s ? `${Math.abs(s)}초 ${s > 0 ? '늦게' : '빠르게'}` : '그대로'}</button><button type="button" data-sync="1">+ 늦게</button></div></div>`
                : '<p class="sh-off">이 영상에는 자막이 없어요. 영상과 이름이 같은 .srt 또는 .smi 파일을 같은 폴더에 넣으면 나와요.</p>';
        } else if (kind === 'more') {
            const item = (attr, name, text, state) => `<button type="button" class="sh-item" ${attr}>${icon(name)}${text}${state ? `<em>${state}</em>` : ''}</button>`;
            body.innerHTML = seg('한 번에 건너뛰는 시간', 'data-sec', seekStep, SEEK_STEPS.map(v => [v, `${v}초`]), 'seek-options')
                + item('data-more="loop"', 'loop', '구간 되풀이', loop.b !== null ? '되풀이 중' : loop.a !== null ? '끝낼 곳을 고르세요' : '')
                + ($('player').classList.contains('no-pip') ? '' : item('data-more="pip"', 'pip', '작은 창으로 보기'))
                + item('data-more="stats" id="stats-btn"', 'info', '재생 정보', $('stats').hidden ? '' : '켜짐')
                + `<a class="sh-item" id="player-download" href="${fileUrl(player.path, true)}" download>${icon('dl')}내려받기</a>`
                + (window.matchMedia('(hover: hover)').matches ? item('data-more="keys"', 'keys', '키보드 단축키') : '');
        } else if (kind === 'keys') {
            body.innerHTML = '<dl class="sh-keys">' + [['Space · K', '재생·일시정지'], ['← →', `${seekStep}초 뒤로·앞으로`], ['Shift + ← →', '이전·다음 영상'], ['↑ ↓', '소리 크기'], ['M', '음소거'],
                ['F', '전체화면'], ['B', '책갈피 넣기'], ['C', '자막 켜기·끄기'], ['L', '구간 되풀이'], ['P', '작은 창'], ['Esc', '목록으로']]
                .map(([k, what]) => `<dt>${k}</dt><dd>${what}</dd>`).join('') + '</dl>';
        }
    }
    function toggleSubs() {
        subs.set('on', !subs.opts.on);
        flashOsd(subs.opts.on ? '자막을 켰어요' : '자막을 껐어요');
        if (sheet.kind === 'subs') renderSheet();
    }
    $('sheet-close').addEventListener('click', closeSheet);
    $('sheet-body').addEventListener('click', e => {
        const b = e.target.closest('button');
        if (!b) return;
        const d = b.dataset;
        if (d.rate) { setRate(Number(d.rate)); closeSheet(); return; }
        if (d.sec) { setSeekStep(Number(d.sec), true); return; }
        if (d.more === 'stats') { setStatsOpen($('stats').hidden); closeSheet(); return; }
        if (d.more === 'keys') { openSheet('keys'); return; }
        if (d.more) { closeSheet(); ACTS[d.more](); return; }
        if (d.sync) subs.nudge(Number(d.sync));
        else if (d.subOn) subs.set('on', d.subOn === 'true');
        else if (d.subSize) subs.set('size', d.subSize);
        else if (d.subPos) subs.set('pos', d.subPos);
        else if (d.subBg) subs.set('bg', d.subBg);
        else return;
        placeSubs();
        renderSheet();
    });

    // 끝까지 넘기거나 영상이 끝나면 바로 다음 영상 (새 영상 위에 '다음 영상 · 이름'). 다음이 없으면 false
    function goNextAuto() {
        const next = nextVideo();
        if (!next) return false;
        player.autoFrom = next.path;
        goToNext(next.path);
        return true;
    }

    function goTo(path) {
        if (path) location.replace(videoHref(path));
    }
    // '안 본 것 랜덤'에서 다음으로 넘기면 지금 영상은 10초를 안 봤어도 본 것으로 (조회 1회 → 다음 '안 본 영상만'에서 빠짐)
    function goToNext(path) {
        if (!path) return;
        if (random && random.on && random.unseen && player.path && !player.viewSent) {
            player.viewSent = true;
            postJson('/api/videos/view', { path: player.path }, true).catch(() => {});
        }
        goTo(path);
    }

    function renderFavButton() {
        const on = !!player.path && favs.has(player.path);
        const label = on ? '즐겨찾기에서 빼기' : '즐겨찾기에 넣기';
        acts('fav').forEach(b => {
            b.setAttribute('aria-pressed', String(on));
            b.setAttribute('aria-label', label);
            b.title = label;
        });
    }

    // 가운데에 잠깐 뜨는 글자 (건너뛰기 '+10초'와 같은 자리)
    function flashOsd(text, ms) {
        const osd = $('seek-osd');
        osd.textContent = text;
        osd.classList.add('show');
        clearTimeout(player.osdTimer);
        player.osdTimer = setTimeout(() => osd.classList.remove('show'), ms || (text.length > 6 ? 1400 : 700));
    }

    // 조회수 (제목 옆)
    function renderViews(n) {
        $('player-views').textContent = n ? `조회 ${n.toLocaleString()}회` : '';
        $('pp-views').textContent = n ? ` · 조회 ${n.toLocaleString()}회` : '';
    }
    // VIEW_AFTER_SEC만큼 실제로 재생하면(건너뛴 시간은 빼고) 1회
    video.addEventListener('timeupdate', () => {
        if (player.reconnect) return;
        const t = video.currentTime, d = t - player.lastTime;
        player.lastTime = t;
        if (!player.path || player.viewSent || video.paused || video.seeking || !(d > 0 && d < 1.5)) return;
        player.played += d;
        if (player.played < VIEW_AFTER_SEC) return;
        player.viewSent = true;
        const path = player.path;
        postJson('/api/videos/view', { path }).then(({ status, data }) => {
            if (status !== 200) { if (player.path === path) player.viewSent = false; return; }
            const item = currentList.find(v => v.path === path);
            if (item) item.views = data.views;
            if (player.path === path) renderViews(data.views);
        }).catch(() => { if (player.path === path) player.viewSent = false; });
    });

    async function toggleFavorite() {
        const path = player.path;
        if (!path) return;
        const on = !favs.has(path);
        const ok = await setFavorite(path, on);
        if (player.path === path) flashOsd(ok ? (on ? '즐겨찾기에 넣었어요' : '즐겨찾기에서 뺐어요') : '저장하지 못했어요');
    }

    function showMessage(html) {
        $('player-msg').innerHTML = html;
        $('player-msg').hidden = false;
    }

    async function openPlayer(path) {
        // 쿠키가 없으면 먼저 받아 둠 (영상 요청은 401을 알 수 없으므로)
        try {
            const probe = await api(`/api/videos/list?p=${enc(path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '')}`);
            if (probe && probe.videos) { currentList = sortVideos(probe.videos); noteFavs(probe.videos); renderFavCount(probe.favorite_count); }
        } catch (e) {
            if (e instanceof LoginNeeded) { showLogin(); return; }
        }
        const info = currentList.find(v => v.path === path);
        if ($('content').hidden === false) scrollMemory[scrollKey()] = window.scrollY;
        syncRandom(path);
        // 목록의 검색창 등에 남은 커서를 뺌 (그대로면 키보드가 가려진 검색창으로 감)
        const focused = document.activeElement;
        if (focused && focused !== document.body && !$('player').contains(focused)) focused.blur();
        player.path = path;
        player.lastSaved = null;
        // 전에 본 영상이면 처음으로 되감은 위치도 저장 (안 본 영상은 SAVE_MIN초 넘게 봐야 저장)
        player.saved = !!(info && info.progress);
        const name = info ? info.name : path.split('/').pop();
        $('player-title').textContent = $('pp-title').textContent = name;
        $('player-folder').textContent = $('pp-folder').textContent = folderText(path);
        renderViews(info ? info.views : 0);
        player.played = 0;
        player.lastTime = 0;
        player.viewSent = false;
        renderFavButton();
        closeSheet();
        waiting.stop();
        gestures.reset();
        player.reconnect = null;
        player.opened = null;
        player.decodeTries = 0;
        setLoop(null, null);
        // 끝나서 저절로 넘어온 영상이면 잠깐 알림
        if (player.autoFrom === path) setTimeout(() => { if (player.path === path) flashOsd(`다음 영상 · ${name}`, 2000); }, 300);
        player.autoFrom = null;
        document.title = `${name} · 동영상`;
        $('player-msg').hidden = true;
        $('resume').hidden = true;
        $('player').hidden = false;
        layout();
        marks.list = [];
        drawMarks();
        updateNavButtons();
        showUi();
        document.body.classList.add('is-playing');
        subs.load(info && info.subtitle ? `/api/videos/subs?p=${enc(path)}` : null, path);
        all('.js-subs').forEach(b => b.classList.toggle('is-none', !subs.has));
        scenes.open(path);
        renderPanel(true);
        loadMarks(path);
        bindMediaKeys(true);
        const saved = info && info.progress;
        player.resumeAt = saved && saved.position > RESUME_MIN && saved.duration - saved.position > RESUME_END_MARGIN ? saved.position : 0;
        clearTimeout(player.convTimer);
        video.removeAttribute('src');
        video.load();
        let st = null;
        try { st = await api(`/api/videos/status?p=${enc(path)}`); } catch (e) { /* 모르면 그냥 재생해 봄 */ }
        if (player.path !== path) return;
        if (st && st.mode !== 'direct' && !st.converted) {
            showConvert(path, st);
            return;
        }
        startPlayback(path);
    }

    // ==========================================
    // 변환 (브라우저가 못 여는 영상: video_convert.py)
    // ==========================================
    function convertButtons(buttons) {
        return `<div class="conv-actions">${buttons.join('')}</div>`;
    }

    function showConvert(path, st) {
        if (Array.isArray(st.auto_hours)) AUTO_HOURS = st.auto_hours;
        const info = st.info || {};
        const job = st.job;
        const codec = CODEC_NAMES[info.video] || info.video || '알 수 없음';
        const length = info.duration ? ` · 길이 ${fmtTime(info.duration)}` : '';
        const dl = `<a href="${fileUrl(path, true)}" download>내려받기</a>`;
        let html;
        if (job && job.state === 'running') {
            const pct = Math.floor((job.progress || 0) * 100);
            const left = job.speed && info.duration ? ` · 남은 시간 약 ${fmtMinutes(info.duration * (1 - (job.progress || 0)) / job.speed)}` : '';
            const what = st.mode === 'remux' ? '브라우저에 맞게 포장을 바꾸는 중' : '브라우저용으로 변환하는 중';
            html = `<b>${what}… ${pct}%</b><div class="conv-bar-track"><i style="width:${pct}%"></i></div>`
                + `<small>${job.speed ? `실시간의 ${job.speed.toFixed(1)}배 속도${left}` : '속도 재는 중'}. 창을 닫아도 계속 변환합니다.</small>`
                + convertButtons(['<button type="button" data-conv="cancel" class="is-sub">변환 취소</button>']);
        } else if (job && job.state === 'queued') {
            html = job.auto
                ? `<b>새벽 자동 변환(${autoHours()})을 기다리는 중입니다</b><small>그 시간에 차례로 변환합니다. 먼저 보려면 지금 변환하세요 (예상 약 ${fmtMinutes(st.estimate || 0)}).</small>`
                    + convertButtons(['<button type="button" data-conv="start">지금 변환</button>', '<button type="button" data-conv="cancel" class="is-sub">자동 변환 안 함</button>'])
                : '<b>변환 대기 중</b><small>앞의 변환이 끝나면 바로 시작합니다.</small>'
                    + convertButtons(['<button type="button" data-conv="cancel" class="is-sub">취소</button>']);
        } else if (job && job.state === 'failed') {
            html = `<b>변환하지 못했습니다</b><small>${esc(job.error || '')}</small>`
                + convertButtons(['<button type="button" data-conv="start">다시 시도</button>', dl]);
        } else if (st.mode === 'remux') {
            // 화면은 그대로 쓰고 포장·소리만 바꾸면 되는 영상: 금방 끝나므로 바로 시작
            html = '<b>브라우저에 맞게 준비하는 중…</b><small>화면은 그대로 두고 포장·소리만 바꿉니다. 보통 1분 안에 끝납니다.</small>';
            postJson('/api/videos/convert', { action: 'start', path }).then(({ status, data }) => {
                if (player.path === path && status === 200) showConvert(path, data);
            });
        } else {
            html = `<b>이 영상은 변환해야 볼 수 있습니다</b>`
                + `<small>화면 형식 ${esc(codec)}${info.height ? ` · ${info.width}×${info.height}` : ''}${length}<br>`
                + `브라우저가 이 형식을 풀지 못해 NAS에서 MP4로 바꿔 둡니다. 예상 약 ${fmtMinutes(st.estimate || 0)} (한 번만, 원본은 그대로).</small>`
                + convertButtons(['<button type="button" data-conv="start">지금 변환</button>', dl]);
        }
        showMessage(html);
        $('player-msg').classList.add('is-convert');
        waiting.stop();
        clearTimeout(player.convTimer);
        // 대기·진행 중이면 계속 물어보다가 다 되면 바로 재생
        if (job && ['queued', 'running'].includes(job.state)) {
            player.convTimer = setTimeout(() => pollConvert(path), CONVERT_POLL_MS);
        }
    }

    async function pollConvert(path) {
        if (player.path !== path) return;
        let st = null;
        try { st = await api(`/api/videos/status?p=${enc(path)}`); } catch (e) { /* 잠깐 끊김: 다시 */ }
        if (player.path !== path) return;
        if (!st) { player.convTimer = setTimeout(() => pollConvert(path), CONVERT_POLL_MS * 2); return; }
        if (st.converted || st.mode === 'direct') {
            $('player-msg').hidden = true;
            startPlayback(path);
            return;
        }
        showConvert(path, st);
    }

    $('player-msg').addEventListener('click', async e => {
        const btn = e.target.closest('[data-conv]');
        if (!btn || !player.path) return;
        const path = player.path;
        btn.disabled = true;
        const { status, data } = await postJson('/api/videos/convert', { action: btn.dataset.conv, path });
        if (player.path !== path) return;
        if (status === 200) showConvert(path, data);
        else { btn.disabled = false; showMessage(esc(String(data.message || '처리하지 못했습니다.').replace(/^❌\s*/, ''))); }
    });

    function startPlayback(path) {
        $('player-msg').classList.remove('is-convert');
        video.src = fileUrl(path);
        video.load();
        applyRate();
        drawBar();
        waiting.start();
        // 처음 여는 영상 중 일부는 서버가 표시 순서를 고쳐 보내느라(video_fix.py) 길면 수십 초 걸림
        clearTimeout(player.prepTimer);
        player.prepTimer = setTimeout(() => {
            if (player.path === path && video.readyState === 0 && $('player-msg').hidden) {
                showMessage('처음 여는 영상이라 재생 준비 중입니다…<br><small>긴 영상은 수십 초 걸릴 수 있습니다. 다음부터는 바로 열립니다.</small>');
                player.prepShown = true;
            }
        }, PREP_NOTICE_MS);
        player.prepShown = false;
        player.nextPrepared = false;
        resetStats();
        setStatsOpen(storageGet(STATS_KEY, '') === '1');
        const playing = video.play();
        if (playing) playing.catch(() => { /* 자동 재생이 막히면 재생 단추를 누르면 됨 */ });
        clearInterval(player.timer);
        player.timer = setInterval(() => { if (!video.paused) saveProgress(); }, SAVE_EVERY_MS);
    }

    video.addEventListener('loadedmetadata', () => {
        clearTimeout(player.prepTimer);
        if (player.prepShown) { $('player-msg').hidden = true; player.prepShown = false; }
        player.opened = player.path;
        layout();
        drawMarks();
        // 끊겼다가 다시 이어짐: 보던 자리로 (이어 보기 안내 없이)
        if (player.reconnect) {
            video.currentTime = player.reconnect.at;
            player.reconnect = null;
            player.resumeAt = 0;
            return;
        }
        if (video.videoWidth === 0 && player.path) {
            showMessage(`이 영상은 화면 형식(MPEG-4 Part 2·HEVC 등)을 브라우저가 풀지 못해 화면이 나오지 않습니다.<br>`
                + `소리만 들리면 이 경우입니다. 내려받아 다른 재생기로 보세요.<br><a href="${fileUrl(player.path, true)}" download>내려받기</a>`);
        }
        if (player.resumeAt && player.resumeAt < video.duration) {
            video.currentTime = player.resumeAt;
            showToast(`${fmtTime(player.resumeAt)}부터 이어서 재생`, '처음부터', () => { video.currentTime = 0; video.play().catch(() => {}); });
        }
        player.resumeAt = 0;
    });
    video.addEventListener('pause', () => saveProgress());
    // 재생이 시작되면 다음 영상을 서버가 미리 고쳐 두게 함 → '다음 영상'이 바로 열림
    video.addEventListener('playing', () => {
        if (player.nextPrepared || !player.path) return;
        player.nextPrepared = true;
        const next = nextVideo();
        if (next) setTimeout(() => { if (player.path) api(`/api/videos/prepare?p=${enc(next.path)}`).catch(() => {}); }, NEXT_PREPARE_DELAY_MS);
        // 장면 그림이 아직 없으면 만들어 달라고 함 (재생이 자리 잡은 뒤에)
        const path = player.path;
        setTimeout(() => { if (player.path === path) scenes.ask(); }, SCENES_DELAY_MS);
    });
    video.addEventListener('ended', () => {
        saveProgress();
        if (loop.b !== null) { video.currentTime = loop.a; video.play().catch(() => {}); return; }
        goNextAuto();
    });
    video.addEventListener('error', async () => {
        if (!player.path || !video.error) return;
        const path = player.path, code = video.error.code;
        // 보던 중에 난 오류는 연결이 끊긴 것 → 다시 이음 (푸는 데서 난 오류(3)는 두 번까지만 다시 해 봄)
        if (player.opened === path && (code !== 3 || player.decodeTries++ < 2)) { waiting.lost(); return; }
        // 처음부터 못 열면 서버에 닿지 않는 것인지, 파일은 오는데 못 푸는 것인지
        if (code !== 3 && !await fileReachable(path)) {
            if (player.path !== path) return;
            if (player.prepShown) { $('player-msg').hidden = true; player.prepShown = false; }
            waiting.lost();
            return;
        }
        if (player.path !== path) return;
        waiting.stop();
        showMessage(`이 브라우저에서 재생할 수 없는 영상입니다.<br>MKV는 크롬·엣지(안드로이드 포함)에서 재생됩니다.<br><a href="${fileUrl(path, true)}" download>내려받기</a>`);
    });
    async function fileReachable(path) {
        try { return (await fetch(fileUrl(path), { headers: { Range: 'bytes=0-0' }, credentials: 'same-origin' })).status < 500; } catch (e) { return false; }
    }

    // 잠깐 떴다 사라지는 안내와 단추 하나 (이어 보기 '처음부터', 책갈피 '되돌리기')
    let toastTimer = null, toastAction = null;
    function showToast(text, label, action) {
        $('resume-text').textContent = text;
        $('resume-start').textContent = label;
        toastAction = action;
        $('resume').hidden = false;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { $('resume').hidden = true; }, 6000);
    }
    $('resume-start').addEventListener('click', () => { $('resume').hidden = true; if (toastAction) toastAction(); });

    function closePlayerView() {
        if ($('player').hidden) return;
        saveProgress();
        clearInterval(player.timer);
        video.pause();
        waiting.stop();
        gestures.reset();
        scenes.close();
        subs.load(null, '');
        bindMediaKeys(false);
        if (document.pictureInPictureElement) document.exitPictureInPicture().catch(() => {});
        video.removeAttribute('src');
        video.load();
        player.path = null;
        player.reconnect = null;
        closeSheet();
        clearTimeout(player.convTimer);
        $('player-msg').classList.remove('is-convert');
        clearInterval(stats.timer);
        $('player').hidden = true;
        clearTimeout(player.uiTimer);
        random = null;
        renderRandom();
        if (fullscreenEl()) toggleFullscreen();
        document.body.classList.remove('is-playing');
    }

    // 이어폰·작은 창·잠금 화면의 단추 (제목은 알리지 않음)
    function bindMediaKeys(on) {
        if (!navigator.mediaSession) return;
        const keys = { play: () => video.play().catch(() => {}), pause: () => video.pause(), seekbackward: () => seekBy(-1), seekforward: () => seekBy(1),
                       previoustrack: () => { const v = prevVideo(); if (v) goTo(v.path); }, nexttrack: () => { const v = nextVideo(); if (v) goToNext(v.path); } };
        Object.keys(keys).forEach(k => { try { navigator.mediaSession.setActionHandler(k, on ? keys[k] : null); } catch (e) { /* 모르는 단추 */ } });
    }

    function closePlayer() {
        const folder = player.path && player.path.includes('/') ? player.path.slice(0, player.path.lastIndexOf('/')) : currentDir;
        if (history.state && history.state.fromList) history.back();
        // 즐겨찾기 보기에서 열었으면(다음 영상으로 넘어가 뒤로 가기 기록이 없어도) 즐겨찾기 보기로
        else location.replace(viewFav ? '#fav' : viewAll ? '#all' : dirHref(folder));
    }
    $('player-close').addEventListener('click', closePlayer);
    // ← / →: 어느 영상이든 정한 초씩 (크롬 기본 재생기는 재생바에 초점이 있으면 영상 길이에 비례해 건너뛰어 영상마다 달랐음).
    // 초는 '더 보기'에서 고르고 이 기기에 저장. 재생기 안쪽보다 먼저 받으려고 capture 단계에서 처리
    const SEEK_STEPS = [5, 10, 15, 30, 60];
    const SEEK_KEY = 'videos_seek_step';
    let seekStep = 10;
    function setSeekStep(sec, save) {
        seekStep = SEEK_STEPS.includes(sec) ? sec : 10;
        if (save) storageSet(SEEK_KEY, String(seekStep));
        all('.js-step').forEach(el => { el.textContent = seekStep; });
        [['.js-back', '뒤로'], ['.js-fwd', '앞으로']].forEach(([sel, word]) => all(sel).forEach(b => {
            b.setAttribute('aria-label', `${seekStep}초 ${word}`);
            if (!b.classList.contains('pp-act')) b.title = `${seekStep}초 ${word}`;
        }));
        all('.js-back-text').forEach(el => { el.textContent = `${seekStep}초 뒤로`; });
        all('.js-fwd-text').forEach(el => { el.textContent = `${seekStep}초 앞으로`; });
        if (sheet.kind === 'more') renderSheet();
    }
    setSeekStep(Number(storageGet(SEEK_KEY, '10')), false);
    window.addEventListener('storage', e => { if (e.key === SEEK_KEY) setSeekStep(Number(e.newValue), false); });
    // 건너뛸 수 있는 끝: 영상 길이. 길이를 모르는 영상(앞에 길이 정보가 없는 MKV·WebM 등은 Infinity)은 지금 건너뛸 수 있는 데까지
    function seekEnd() {
        if (isFinite(video.duration) && video.duration > 0) return video.duration;
        const s = video.seekable;
        return s && s.length ? s.end(s.length - 1) : video.currentTime + seekStep;
    }
    function seekBy(dir) {
        video.currentTime = Math.max(0, Math.min(seekEnd(), video.currentTime + dir * seekStep));
        flashOsd(`${dir > 0 ? '+' : '−'}${seekStep}초`);
    }
    window.addEventListener('keydown', e => {
        if ($('player').hidden || e.shiftKey || e.altKey || e.ctrlKey || e.metaKey) return;
        if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
        const t = e.target;
        // 재생 화면 안의 입력칸만 양보 (재생 화면 뒤에 가려진 검색창에 커서가 남아 있어도 영상을 건너뜀)
        if (t && t !== video && $('player').contains(t) && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
        // 영상 길이를 모를 때도 늘 여기서 처리 (그냥 넘기면 크롬 기본 재생기가 영상마다 다른 간격으로 건너뜀)
        e.preventDefault();
        e.stopPropagation();
        if (video.readyState < 1) return;  // 아직 열리는 중
        seekBy(e.key === 'ArrowRight' ? 1 : -1);
    }, true);
    document.addEventListener('keydown', e => {
        if ($('player').hidden) return;
        if (e.key === 'Escape' && sheet.kind) { closeSheet(); return; }
        const t = e.target;
        const typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) && $('player').contains(t) && t.type !== 'range';
        if (!typing && !e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey) {
            // 한글 입력 상태에서도 되게 글자가 아니라 자판 자리(e.code)로
            const code = e.code || (e.key && e.key.length === 1 ? `Key${e.key.toUpperCase()}` : '');
            // 단추에 초점이 있을 때 Space는 그 단추를 누름 → 재생 단추 말고는 영상 재생·일시정지로
            if ((e.key === ' ' && !(t && t.closest && t.closest('button') && !t.closest('[data-act="play"]'))) || code === 'KeyK') {
                e.preventDefault(); togglePlay(); showUi(); return;
            }
            if (code === 'KeyM') { $('mute-btn').click(); showUi(); return; }
            const key = { KeyF: 'full', KeyB: 'mark', KeyL: 'loop', KeyP: 'pip' }[code];
            if (key && !e.repeat) { ACTS[key](); showUi(); return; }
            if (code === 'KeyC' && !e.repeat && subs.has) { toggleSubs(); return; }
            // ↑ ↓: 소리 크기 (목록·창 안에서는 그 안을 굴림)
            if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && !(t && t.closest && t.closest('.player-panel, .sheet, input'))) {
                e.preventDefault();
                video.volume = kit.clamp(Math.round((video.volume + (e.key === 'ArrowUp' ? 0.05 : -0.05)) * 100) / 100, 0, 1);
                video.muted = video.volume === 0;
                flashOsd(`소리 ${Math.round(video.volume * 100)}%`);
                return;
            }
        }
        if (e.key === 'Escape' && !document.fullscreenElement) closePlayer();
        // Shift+← / Shift+→: 이전·다음 영상 (화살표만 누르면 브라우저가 앞뒤로 건너뜀)
        if (e.shiftKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
            const btn = $(e.key === 'ArrowLeft' ? 'prev-btn' : 'next-nav-btn');
            if (!btn.disabled) { e.preventDefault(); (e.key === 'ArrowRight' ? goToNext : goTo)(btn.dataset.path); }
        }
    });
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') saveProgress(true); });
    window.addEventListener('pagehide', () => saveProgress(true));

    // 목록에서 영상을 누르면 '목록에서 왔음'을 기록 (닫을 때 뒤로 가기로 돌아가 목록 위치가 그대로)
    document.addEventListener('click', e => {
        const link = e.target.closest('a.tile[href^="#v="]');
        if (!link) return;
        e.preventDefault();
        scrollMemory[scrollKey()] = window.scrollY;
        history.pushState({ fromList: true }, '', link.getAttribute('href'));
        route();
    });

    // ==========================================
    // 주소(#) → 화면
    // ==========================================
    function route() {
        const params = new URLSearchParams(location.hash.slice(1));
        if (params.has('v')) {
            openPlayer(params.get('v'));
        } else if (params.has('fav')) {
            showFavorites();
        } else if (params.has('all')) {
            showAllVideos();
        } else {
            currentDir = params.get('d') || '';
            showLibrary(currentDir);
        }
    }
    window.addEventListener('popstate', route);
    route();
})();
