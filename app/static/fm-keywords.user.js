// ==UserScript==
// @name         FM키워드 줄 (키워드 모니터)
// @namespace    keyword-monitor
// @version      1.13.0
// @description  에펨코리아 화면에 키워드 모니터의 FM키워드 줄을 붙임. 키워드를 누르면 같은 탭에서 그 검색으로 (PC는 위, 휴대폰은 아래)
// @match        https://fmkorea.com/*
// @match        https://*.fmkorea.com/*
// @updateURL    __SITE__/fm-keywords.user.js
// @downloadURL  __SITE__/fm-keywords.user.js
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @connect      __SITE_HOST__
// @run-at       document-start
// @noframes
// ==/UserScript==
// 키워드 모니터 서버가 설치 주소(/fm-keywords.user.js)로 내려줄 때 __SITE__ 자리에 사이트 주소를 넣음.
// 키워드 목록은 키워드 모니터에서 가져오고(누구나 볼 수 있는 FM키워드 목록), 누른 시각을 기록함.
// 에펨코리아 화면은 보고 있는 탭 그대로이며, 키워드 모니터 서버는 에펨코리아에 요청하지 않음
(function () {
    'use strict';
    const SITE = '__SITE__';
    // 헤더의 @version을 그대로 읽음 (따로 적으면 어긋나므로). 읽지 못할 때만 아래 값을 씀
    const VERSION = (typeof GM_info !== 'undefined' && GM_info.script && GM_info.script.version) || '1.10.2';
    // 오류로 멈추면 키워드 모니터 서버 기록에 한 줄 남김 (화면마다 한 번, 원인을 찾으려고. 에펨코리아 화면 내용은 보내지 않음)
    let reported = false;
    function reportError(where, err) {
        try { console.error('[FM키워드 줄]', where, err); } catch (e) { /* 콘솔 없음 */ }
        if (reported) return;
        reported = true;
        try {
            GM_xmlhttpRequest({ method: 'POST', url: SITE + '/api/fm-link', headers: { 'Content-Type': 'application/json' }, timeout: 10000,
                data: JSON.stringify({ action: 'client_error', where, version: VERSION,
                                       message: String((err && (err.stack || err.message)) || err).slice(0, 300) }) });
        } catch (e) { /* 보내지 못함 */ }
    }
    try {
    const STALE_DAYS = 7;
    // 휴대폰: 좁은 화면이거나 브라우저가 휴대폰이라고 알려 줄 때 (휴대폰에서 PC용 화면을 열어 폭이 넓게 잡혀도 휴대폰으로).
    // 터치 화면 노트북·PC용 삼성 인터넷은 PC로
    const MOBILE = window.matchMedia('(max-width: 899px)').matches
        || !!(navigator.userAgentData && navigator.userAgentData.mobile) || /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
    // 기기마다 기억: 줄 전체 접힘, PC에서 펼친 묶음 ID들, 휴대폰에서 고른 묶음 ID (0이면 아랫줄 접힘)
    const KEY_FOLDED = 'fm_bar_folded', KEY_OPEN = 'fm_bar_open', KEY_MOBILE = 'fm_bar_mobile_group';
    // 마지막으로 받은 키워드 목록: 새 화면이 열리면 서버를 기다리지 않고 이것으로 바로 그린 뒤, 새 목록이 다르면 다시 그림
    const KEY_CACHE = 'fm_bar_cache';
    // 키워드 모니터 관리자 페이지에서 만든 스크립트 키 (처음 한 번 넣으면 Tampermonkey 저장소에만 둠. 에펨코리아 페이지는 읽을 수 없음).
    // 관리자 암호는 없어졌어요 (1.13.0): 예전에 기억한 비밀번호(fm_admin_password)는 쓰지 않음
    const KEY_PWD = 'fm_script_key';
    // 아직 서버에 못 보낸 '누른 시각' [{group_id, board, keyword, at}]: 누르면 기다리지 않고 바로 넘어가므로, 넘어가는 사이 끊긴 기록은 다음 화면에서 다시 보냄
    const KEY_PENDING = 'fm_bar_pending_opens';
    // 아직 서버에 못 보낸 읽은 글 번호: 글을 누르면 바로 넘어가므로, 넘어가는 사이 끊긴 기록은 다음 화면에서 다시 보내고 받은 목록에도 반영
    const KEY_PENDING_READS = 'fm_bar_pending_reads';
    // 마지막으로 본 검색 결과 목록 {board, keyword, url, page, at, posts: [{no, href, title}]} (글 화면에서 이전·다음 글로 넘어가려고)
    const KEY_TRAIL = 'fm_bar_trail';
    // 이보다 오래된 검색 결과 목록은 쓰지 않음 (하루)
    const TRAIL_MAX_AGE = 86400000;
    // 새 글이 한 쪽을 넘친 키워드 {'board|keyword': true}: 검색 결과 한 쪽이 모두 새 글이라 다음 쪽에도 새 글이 더 있을 수 있음
    // (칩에 '새 N+'. 마지막으로 읽은 곳이 보이는 쪽을 보거나 '모두 읽음'을 누르면 지움. 이 기기에만)
    const KEY_MORE = 'fm_bar_more';

    // 키워드 게시판은 관리자만 볼 수 있어, 기억한 스크립트 키를 머리글로 함께 보냄 (1.12.0, 1.13.0부터 스크립트 키)
    function authHeaders(body) {
        const headers = body ? { 'Content-Type': 'application/json' } : {};
        const pwd = GM_getValue(KEY_PWD, '');
        if (pwd) headers['X-Admin-Token'] = pwd;
        return headers;
    }
    // 응답 코드와 내용을 그대로 (실패 이유를 보여 줄 때)
    function requestRaw(method, path, body) {
        return new Promise(resolve => {
            GM_xmlhttpRequest({
                method, url: SITE + path, data: body ? JSON.stringify(body) : undefined,
                headers: authHeaders(body), timeout: 15000,
                onload: res => { let data = {}; try { data = JSON.parse(res.responseText); } catch (e) { /* 내용 없음 */ } resolve({ status: res.status, data }); },
                onerror: () => resolve({ status: 0, data: {} }), ontimeout: () => resolve({ status: 0, data: {} }),
            });
        });
    }
    function request(method, path, body) {
        return new Promise((resolve, reject) => {
            GM_xmlhttpRequest({
                method, url: SITE + path, data: body ? JSON.stringify(body) : undefined,
                headers: authHeaders(body), timeout: 15000,
                onload: res => {
                    if (res.status !== 200) { reject(new Error(res.status)); return; }
                    try { resolve(JSON.parse(res.responseText)); } catch (e) { reject(e); }
                },
                onerror: reject, ontimeout: reject,
            });
        });
    }
    const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    function searchUrl(board, keyword) {
        const q = encodeURIComponent(keyword);
        return board
            ? `https://www.fmkorea.com/search.php?mid=${encodeURIComponent(board)}&search_target=title_content&search_keyword=${q}`
            : `https://www.fmkorea.com/search.php?act=IS&is_keyword=${q}`;
    }
    function agoText(at) {
        if (!at) return '아직 안 봄';
        const minutes = Math.max(0, Math.floor((Date.now() - new Date(at.replace(' ', 'T'))) / 60000));
        if (minutes < 1) return '방금 전';
        if (minutes < 60) return `${minutes}분 전`;
        if (minutes < 1440) return `${Math.floor(minutes / 60)}시간 전`;
        const days = Math.floor(minutes / 1440);
        return days === 1 ? '어제' : `${days}일 전`;
    }
    const isStale = at => !!at && Date.now() - new Date(at.replace(' ', 'T')) >= STALE_DAYS * 86400000;
    // 지금 보는 검색 (주소의 게시판·검색어)
    const params = new URLSearchParams(location.search);
    const currentBoard = params.get('act') === 'IS' ? '' : (params.get('mid') || '');
    const currentKeyword = (params.get('search_keyword') || params.get('is_keyword') || '').trim();
    const isCurrent = l => !!currentKeyword && l.keyword === currentKeyword && l.board === currentBoard;
    // 지금 보는 글 번호 (글 화면이 아니면 0). 검색 결과에서 연 글은 주소에 검색어가 붙어 있어도
    // 1.11.1: 포텐 터짐 등 인기글은 '/best/글번호' 모양
    const postNumberOf = href => {
        const m = /document_srl=(\d+)/.exec(href || '') || /^\/(?:[a-z0-9_]+\/)?(\d{5,})(?:[?#]|$)/.exec((href || '').replace(/^https?:\/\/[^/]+/, ''));
        return m ? Number(m[1]) : 0;
    };
    const pagePostNo = postNumberOf(location.pathname + location.search) || Number(params.get('document_srl')) || 0;

    // 페이지가 막 열릴 때(본문이 생기기 전) 실행되므로 문서 맨 바깥에 붙임: 에펨코리아 화면이 나타날 때부터 줄·여백이 함께 있어 화면이 밀리지 않음
    const host = document.createElement('div');
    host.id = 'keyword-monitor-fm-bar';
    const root = host.attachShadow({ mode: 'open' });
    // 아주 이르면 문서 뼈대(html)도 아직 없을 수 있어, 생기는 즉시 붙이고 다시 그림
    function mount() {
        if (!document.documentElement) return false;
        if (!host.isConnected) document.documentElement.appendChild(host);
        return true;
    }
    if (!mount()) {
        new MutationObserver((_, observer) => {
            if (mount()) { observer.disconnect(); if (groups.length) render(); }
        }).observe(document, { childList: true });
    }
    let groups = [];
    let cachedJson = GM_getValue(KEY_CACHE, '');
    try { groups = cachedJson ? JSON.parse(cachedJson) : []; } catch (e) { groups = []; cachedJson = ''; }

    const CSS = `
        :host { all: initial; }
        .bar { position: fixed; left: 0; right: 0; z-index: 2147483000; background: #FAECE7; color: #4A1B0C;
            font: 13px/1.4 -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif;
            box-sizing: border-box; transition: transform .2s ease; }
        .bar * { box-sizing: border-box; font-family: inherit; }
        .top { top: 0; border-bottom: 1px solid #F0997B; padding: 6px 12px; display: flex; align-items: center; gap: 8px; }
        .bottom { bottom: 0; border-top: 1px solid #F0997B; padding: 6px 10px calc(8px + env(safe-area-inset-bottom, 0px)); }
        .bottom.gone { transform: translateY(100%); }
        .head { display: flex; align-items: center; gap: 6px; flex: 0 0 auto; }
        .bottom .head { margin-bottom: 6px; }
        .title { font-weight: 700; color: #712B13; white-space: nowrap; }
        button { font: inherit; }
        .boxes { display: flex; flex-wrap: wrap; gap: 6px; flex: 1 1 auto; min-width: 0; align-items: flex-start; }
        .box { display: inline-flex; align-items: center; flex-wrap: wrap; gap: 5px; border: 1px solid #F0997B; border-radius: 10px; padding: 3px 6px; background: #fff; max-width: 100%; }
        .box.open { border-color: #993C1D; background: #FFF6F2; }
        .gh { border: 0; background: none; padding: 1px 2px; cursor: pointer; color: #712B13; font-size: 12px; font-weight: 700; white-space: nowrap; display: inline-flex; align-items: center; gap: 4px; }
        .cnt { font-size: 11px; color: #993C1D; font-weight: 400; }
        .cnt b { color: #854F0B; font-weight: 700; }
        .groups { display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; margin-bottom: 6px; }
        .groups::-webkit-scrollbar { display: none; }
        .gp { flex: 0 0 auto; border: 1px solid #F0997B; background: #fff; color: #712B13; border-radius: 999px; padding: 4px 11px; font-size: 12px; font-weight: 700; cursor: pointer; white-space: nowrap; }
        .gp.on { background: #712B13; border-color: #712B13; color: #fff; }
        .gp .cnt { margin-left: 3px; }
        .gp.on .cnt { color: #F5C4B3; }
        .chips { display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; flex: 1 1 auto; min-width: 0; }
        .chips::-webkit-scrollbar { display: none; }
        .top .chips { flex-wrap: wrap; overflow: visible; }
        .top.two { align-items: flex-start; }
        .two .head { flex-direction: column; align-items: flex-start; gap: 1px; padding-top: 3px; }
        .two .kmlink { font-size: 11px; color: #993C1D; text-decoration: none; white-space: nowrap; }
        .two .kmlink:hover { text-decoration: underline; }
        .rows { display: flex; flex-direction: column; gap: 5px; flex: 1 1 auto; min-width: 0; }
        .rows .crow { padding-top: 5px; border-top: 1px dashed #F0997B; }
        .two .side { padding-top: 2px; }
        .top.two .bignext { align-self: flex-start; margin: -2px 2px -2px -6px; }   /* 1.10.13: 맨 왼쪽 */
        /* 1.10.14: 늘 같은 크기 150×56. 이름은 가운데 두 줄까지(넘으면 …), 오른쪽 좁은 칸에 › 위·순번 아래 */
        .top.two .bignext { width: 150px; height: 56px; max-width: none; box-sizing: border-box; padding: 0 8px 0 10px;
            display: grid; grid-template-columns: minmax(0, 1fr) auto; grid-template-rows: 1fr 1fr; column-gap: 6px; row-gap: 0; }
        .top.two .bignext .bn { grid-column: 1; grid-row: 1 / 3; align-self: center; text-align: center; font-size: 13px; line-height: 1.25;
            white-space: normal; word-break: keep-all; overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
        .top.two .bignext .arw, .top.two .bignext .bp { grid-column: 2; padding-left: 6px; border-left: 1px solid rgba(255, 255, 255, .25); text-align: center; }
        .top.two .bignext .arw { grid-row: 1; align-self: end; font-size: 20px; padding-top: 6px; }
        .top.two .bignext .bp { grid-row: 2; align-self: start; padding-bottom: 6px; }
        .side .fold { font-size: 12px; line-height: 1; padding: 5px 7px; border-radius: 6px; }
        .side .fold:hover { background: #fff; }
        .two .box.open { background: #712B13; border-color: #712B13; }
        .two .box.open .gh, .two .box.open .cnt, .two .box.open .newg { color: #fff; }
        a.chip { flex: 0 0 auto; display: inline-flex; flex-direction: column; justify-content: center; padding: 3px 10px; border-radius: 12px;
            border: 1px solid #F0997B; background: #fff; color: #4A1B0C; text-decoration: none; line-height: 1.25; white-space: nowrap; }
        .bottom a.chip { border-radius: 999px; padding: 5px 12px; }
        a.chip small { font-size: 10px; color: #993C1D; }
        a.chip.stale { border-color: #EF9F27; }
        a.chip.on { background: #993C1D; border-color: #993C1D; color: #fff; }
        a.chip.on small { color: #F5C4B3; }
        a.chip { position: relative; }
        a.chip.done { opacity: .55; }
        a.chip.on.done { opacity: 1; }
        /* 새 글 뱃지: 키워드 글자 바로 옆 (칩 밖으로 튀어나오면 휴대폰의 옆으로 밀리는 칩 줄에서 잘리고, PC에서는 글자를 가림) */
        .kw { display: inline-flex; align-items: center; gap: 4px; }
        .newb { display: inline-block; background: #185FA5; color: #fff; font-size: 10px; font-weight: 700; border-radius: 999px; padding: 0 5px; line-height: 15px; }
        a.chip.on .newb { background: #fff; color: #185FA5; }
        .newg { color: #185FA5; font-weight: 700; }
        .gp .newg { margin-left: 4px; }
        .gp.on .newg { color: #B5D4F4; }
        .dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #185FA5; margin-left: 4px; vertical-align: 1px; }
        .side { margin-left: auto; display: flex; align-items: center; gap: 10px; flex: 0 0 auto; white-space: nowrap; }
        .side a, .side button { font: inherit; font-size: 12px; color: #993C1D; background: none; border: 0; padding: 0; cursor: pointer; text-decoration: none; }
        .mini { display: flex; justify-content: center; padding: 4px 0 calc(4px + env(safe-area-inset-bottom, 0px)); cursor: pointer; color: #993C1D; font-size: 12px; font-weight: 700; }
        .top.mini { justify-content: flex-start; padding: 3px 12px; }
        .msg { font-size: 12px; color: #993C1D; }
        .top.compact { padding: 3px 12px; align-items: center; }
        .names { display: flex; gap: 4px; flex: 1 1 auto; min-width: 0; overflow-x: auto; scrollbar-width: none; white-space: nowrap; }
        .names::-webkit-scrollbar { display: none; }
        .compact .gh { padding: 2px 6px; border-radius: 6px; }
        .compact .gh:hover, .compact .gh.cur { background: #fff; }
        .side .add { border: 1px solid #185FA5; border-radius: 8px; background: #fff; color: #185FA5; font-weight: 700; padding: 3px 9px; max-width: 200px; overflow: hidden; text-overflow: ellipsis; }
        .picker { position: absolute; right: 12px; width: 280px; max-width: calc(100vw - 24px); background: #fff; color: #4A1B0C; border: 1px solid #F0997B; border-radius: 10px;
            padding: 10px; box-shadow: 0 6px 20px rgba(74, 27, 12, .18); display: flex; flex-direction: column; gap: 6px; }
        .top .picker { top: calc(100% + 4px); }
        .bottom .picker { bottom: calc(100% + 4px); right: 10px; }
        .picker .ph { font-size: 12px; color: #993C1D; }
        .picker .ph b { color: #4A1B0C; }
        .picker input { font: inherit; font-size: 13px; border: 1px solid #F0997B; border-radius: 6px; padding: 5px 8px; outline-color: #993C1D; }
        .picker .to { text-align: left; border: 1px solid #F5C4B3; background: #fff; color: #4A1B0C; border-radius: 7px; padding: 6px 9px; cursor: pointer; font-size: 13px; }
        .picker .to.best { border-color: #185FA5; color: #0C447C; background: #E6F1FB; }
        .picker .to small { font-size: 11px; color: #993C1D; margin-left: 4px; }
        .picker .to:disabled { opacity: .5; cursor: default; }
        .picker .err { font-size: 12px; color: #A32D2D; }
        /* 큰 다음 키워드 단추: 휴대폰은 아랫줄 오른쪽에 두 줄 높이로(엄지가 닿는 자리), PC는 윗줄 오른쪽 끝 */
        .bottom.has-big { display: grid; grid-template-columns: minmax(0, 1fr) 64px; gap: 8px; align-items: stretch; }
        .bottom .main { min-width: 0; }
        .bignext { border: 0; border-radius: 12px; background: #993C1D; color: #fff; cursor: pointer; font: inherit; font-weight: 700;
            display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; padding: 4px 6px; min-width: 0;
            -webkit-tap-highlight-color: transparent; touch-action: manipulation; }
        .bignext:active { background: #712B13; }
        .bignext .arw { font-size: 24px; line-height: 1; }
        .bignext .bn { font-size: 11px; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .bignext .bp { font-size: 10px; font-weight: 400; color: #F5C4B3; font-variant-numeric: tabular-nums; }
        .top .bignext { flex: 0 0 auto; align-self: stretch; flex-direction: row; gap: 7px; padding: 4px 14px; margin: -2px -6px -2px 2px; max-width: 220px; }
        .top .bignext .arw { font-size: 22px; order: 3; }
        .top .bignext .bn { font-size: 13px; }
        .top .bignext .bp { font-size: 11px; }
        /* 묶음 이름: 누르면 그 게시판 새 글 모아보기 (PC는 ▸·▾ 화살표만 펼치기·접기) */
        .gname { cursor: pointer; border-radius: 4px; }
        /* 묶음 상자는 키워드 칩처럼 캡슐 하나 (안쪽 글자는 따로 눌리지 않음) */
        button.box { font: inherit; cursor: pointer; color: #712B13; font-size: 12px; font-weight: 700; white-space: nowrap; flex-wrap: nowrap; padding: 3px 10px; }
        button.box:hover { background: #FFF6F2; }
        .two button.box.open:hover { background: #993C1D; }
        .two button.box.open { color: #fff; }
        .pnav { display: inline-flex; align-items: center; gap: 4px; padding-right: 10px; margin-right: 2px; border-right: 1px solid #F0997B; }
        .bottom .pnav { border-right: 0; padding-right: 0; }
        .side .pnav button, .side .pnav a { border: 1px solid #F0997B; border-radius: 7px; background: #fff; color: #712B13; font-weight: 700; padding: 3px 8px; line-height: 1.2; }
        .side .pnav button:disabled { opacity: .4; cursor: default; }
        .side .pnav .pnew { border-color: #185FA5; color: #185FA5; }
        .pnav .ppos { font-size: 12px; color: #712B13; max-width: 160px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .pnav .ppos b { font-variant-numeric: tabular-nums; }
        /* 글 보관: 이전·다음 글 단추 옆 */
        .side .arc, .side .arc2 { border: 1px solid #185FA5; border-radius: 7px; background: #fff; color: #185FA5; font-weight: 700; padding: 3px 9px; line-height: 1.2; }
        .side .arc2 { border-color: #F0997B; color: #712B13; font-weight: 400; }
        .side .arc:disabled { opacity: .6; cursor: default; }
        .arcok { font-size: 12px; color: #27500A; background: #EAF3DE; border-radius: 6px; padding: 3px 8px; }
        .arcerr { font-size: 12px; color: #A32D2D; max-width: 220px; overflow: hidden; text-overflow: ellipsis; }
        .picker .x { position: absolute; top: 6px; right: 8px; border: 0; background: none; color: #993C1D; cursor: pointer; font-size: 14px; }
        /* 게시판 모아보기: PC는 줄 아래로 펼치는 창, 휴대폰은 줄 위로 올라오는 창 */
        .collect { position: absolute; background: #fff; color: #4A1B0C; border: 1px solid #F0997B; border-radius: 10px; box-shadow: 0 6px 20px rgba(74, 27, 12, .18);
            display: flex; flex-direction: column; overflow: hidden; text-align: left; }
        /* PC: 왼쪽 옆 창 — 줄 바로 아래부터 화면 끝까지, 본문(가운데)을 가리지 않게 (--fmbar-h는 줄 높이, --fmside-w는 본문 왼쪽 여백에 맞춘 폭) */
        .top .collect { top: 100%; left: 0; width: var(--fmside-w, 340px); max-width: calc(100vw - 24px); height: calc(100vh - var(--fmbar-h, 44px));
            border-radius: 0; border-left: 0; border-bottom: 0; box-shadow: 4px 0 16px rgba(74, 27, 12, .12); }
        .bottom .collect { bottom: 100%; left: 0; right: 0; border-radius: 14px 14px 0 0; border-bottom: 0; max-height: 65vh; box-shadow: 0 -6px 20px rgba(74, 27, 12, .18); }
        .cdim { position: fixed; inset: 0; background: rgba(74, 27, 12, .25); z-index: 2147482999; }
        .chd { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 10px; background: #FFF6F2; border-bottom: 1px solid #F5C4B3; flex: 0 0 auto; }
        .chd b { font-size: 14px; color: #712B13; }
        .chd .csub { font-size: 12px; color: #993C1D; }
        .cseg { display: inline-flex; border: 1px solid #F0997B; border-radius: 7px; overflow: hidden; margin-left: auto; }
        .cseg button { border: 0; background: #fff; color: #993C1D; padding: 3px 9px; font-size: 12px; cursor: pointer; }
        .cseg button.on { background: #993C1D; color: #fff; }
        .clink { border: 0; background: none; color: #993C1D; font-size: 12px; padding: 2px; cursor: pointer; }
        .clist { overflow-y: auto; overscroll-behavior: contain; flex: 1 1 auto; min-height: 0; }
        a.cpost { display: flex; gap: 8px; align-items: flex-start; padding: 7px 10px; border-bottom: 1px solid #FAECE7; color: #4A1B0C; text-decoration: none; }
        a.cpost:hover { background: #FFF6F2; }
        .cpost .cd { width: 7px; height: 7px; border-radius: 50%; background: #185FA5; margin-top: 6px; flex: 0 0 auto; }
        a.cpost.read { opacity: .45; }
        .cpost.read .cd { background: transparent; }
        .cpost .ct { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; }
        .cpost .ctt { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .bottom .cpost .ctt { white-space: normal; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
        .cpost .cm { font-size: 11px; color: #993C1D; margin-top: 1px; }
        .ckw { display: inline-block; background: #FAECE7; color: #712B13; border-radius: 999px; padding: 0 6px; font-size: 11px; margin-right: 4px; }
        .csec { font-size: 11px; font-weight: 700; color: #993C1D; padding: 6px 10px 2px; background: #FFFAF8; }
        .cempty { padding: 16px 10px; color: #993C1D; text-align: center; }
        .cerr { padding: 4px 10px; font-size: 12px; color: #A32D2D; }
        .cfoot { padding: 8px 10px; font-size: 12px; color: #993C1D; background: #FFFAF8; border-top: 1px solid #FAECE7; display: flex; gap: 6px; flex-wrap: wrap; align-items: center; flex: 0 0 auto; }
        .cfoot a.chip { padding: 1px 8px; border-radius: 999px; border-color: #EF9F27; font-size: 11px; }
        .cfoot .cfirst { margin-left: auto; }
        .bottom .collect.cmini { left: 8px; right: 8px; flex-direction: row; align-items: center; gap: 8px; padding: 7px 12px; background: #FFF6F2;
            border-radius: 12px 12px 0 0; box-shadow: none; max-height: none; cursor: pointer; -webkit-tap-highlight-color: transparent; }
        /* PC 좁은 화면(본문 왼쪽 여백 280px 미만): 줄 바로 아래 왼쪽에 접힌 한 줄 */
        .top .collect.cmini { top: 100%; left: 0; width: auto; max-width: min(460px, calc(100vw - 24px)); height: auto; flex-direction: row; align-items: center; gap: 8px;
            padding: 6px 12px; background: #FFF6F2; border-top: 0; border-left: 0; border-radius: 0 0 10px 0; box-shadow: 2px 3px 10px rgba(74, 27, 12, .12); cursor: pointer; }
        .top .cmini .cup { order: 0; }
        .cmini b { color: #712B13; white-space: nowrap; }
        .cmini .cnx { flex: 1 1 auto; min-width: 0; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .cmini .cup { color: #993C1D; }
    `;

    const currentGroup = () => groups.find(g => g.links.some(isCurrent));
    const staleCount = g => g.links.filter(l => isStale(l.last_opened)).length;
    // PC: 펼친 묶음 = 기억한 묶음 + 지금 보는 검색이 들어 있는 묶음 (이 화면에서 직접 접고 폈으면 기억한 그대로만)
    let openTouched = false;
    // PC: 아래로 스크롤하면 얇은 한 줄(묶음 이름만)로, 위로 올리거나 맨 위로 가면 원래대로 (줄 상태는 기억하지 않음)
    let compact = false;
    let lastY = window.scrollY;
    // 펼친 묶음은 하나만: 지금 보는 검색이 들어 있는 묶음 → 마지막으로 펼친 묶음 (이 화면에서 직접 고쳤으면 그대로)
    function openIds() {
        const saved = GM_getValue(KEY_OPEN, []).filter(id => groups.some(g => g.id === id)).slice(0, 1);
        if (currentGroup() && !openTouched) return new Set([currentGroup().id]);
        return new Set(saved);
    }
    // 휴대폰: 아랫줄에 보일 묶음 = 지금 보는 검색의 묶음 → 기억한 묶음 → 첫 묶음 (1.10.17부터 아랫줄 접기는 없음, 예전에 접어 둔 0은 첫 묶음으로)
    let mobileTouched = false;
    function mobileGroupId() {
        const saved = GM_getValue(KEY_MOBILE, null);
        if (!mobileTouched && currentGroup()) return currentGroup().id;
        return groups.some(g => g.id === saved) ? saved : groups[0].id;
    }
    // 오늘 연 키워드 (날짜가 바뀌면 처음부터)
    const pad2 = n => String(n).padStart(2, '0');
    const nowText = () => { const d = new Date(); return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} ${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`; };
    const openedToday = l => !!l.last_opened && l.last_opened.slice(0, 10) === nowText().slice(0, 10);
    const allLinks = () => groups.flatMap(g => g.links.map(l => ({ g, l })));
    // 안 읽은 새 글 수: 검색 결과에서 확인한 새 글 중 아직 열지 않은 글 (열어 본 키워드만 알 수 있음)
    function unreadOf(l) {
        if (l.seen_max == null) return 0;
        const read = new Set(l.read_ids || []);
        return (l.found_ids || []).filter(no => no > l.seen_max && !read.has(no)).length;
    }
    const groupUnread = g => g.links.reduce((n, l) => n + unreadOf(l), 0);
    const moreKey = l => l.board + '|' + l.keyword;
    const moreOf = l => !!GM_getValue(KEY_MORE, {})[moreKey(l)];
    function setMore(l, on) {
        const all = GM_getValue(KEY_MORE, {});
        if (!!all[moreKey(l)] === on) return;
        if (on) all[moreKey(l)] = true; else delete all[moreKey(l)];
        GM_setValue(KEY_MORE, all);
    }
    // 다음 쪽까지 이어서 확인했는지 (이 기기에만): 마지막으로 읽은 곳이 보인 쪽부터 위로 빈틈없이 본 글 번호 범위(span)와
    // 모두 새 글이던 쪽의 번호 범위(pages)를 기억. 그 범위가 지금 쪽까지 닿으면 이 쪽 아래는 이미 본 것이라 넘친 것이 아님
    // (한 쪽이 모두 새 글이면 1쪽에 돌아올 때마다 '다음 쪽 보기'가 다시 뜨던 것)
    const KEY_COVER = 'fm_bar_cover';
    const searchPage = () => Number(new URLSearchParams(location.search).get('page')) || 1;
    function coveredHere(l, nos, boundary) {
        const all = GM_getValue(KEY_COVER, {});
        const c = all[moreKey(l)] || { span: null, pages: {} };
        const now = Date.now(), p = searchPage();
        const cur = { lo: Math.min(...nos), hi: Math.max(...nos), t: now };
        const touches = (a, b) => !!(a && b && a.lo <= b.hi && a.hi >= b.lo);
        const union = (a, b) => ({ lo: Math.min(a.lo, b.lo), hi: Math.max(a.hi, b.hi) });
        let span = c.span;
        if (boundary) span = touches(span, cur) ? union(span, cur) : { lo: cur.lo, hi: cur.hi };
        else if (touches(span, cur)) span = union(span, cur);
        else span = span || null;
        const covered = !!(span && span.lo <= cur.lo && span.hi >= cur.hi);
        if (covered) {
            // 먼저 본 바로 위 쪽들도 이어 붙임: 위 쪽을 본 뒤 새 글이 올라왔으면 쪽이 밀려 겹치고, 안 올라왔으면 바로 위에 붙어 있음
            // (위 쪽이 아래 쪽보다 나중에 보았거나 한 시간 넘게 지났으면 사이에 빈틈이 있을 수 있어 잇지 않음)
            let below = cur;
            for (let q = p - 1; q >= 1; q--) {
                const up = c.pages[q];
                if (!up || up.t > below.t || below.t - up.t > 3600e3 || !(touches(up, below) || up.lo > below.hi)) break;
                span = union(span, up);
                below = up;
            }
        }
        // 모두 새 글인 쪽만 기억 (20쪽, 하루 안)
        if (!boundary) c.pages[p] = cur; else delete c.pages[p];
        Object.keys(c.pages).forEach(q => { if (Number(q) > 20 || now - c.pages[q].t > 86400e3) delete c.pages[q]; });
        c.span = span;
        all[moreKey(l)] = c;
        GM_setValue(KEY_COVER, all);
        return covered;
    }
    // 칩·묶음의 '새 N' 글자 (넘쳤으면 'N+')
    const newText = (n, more) => `${n || ''}${more ? '+' : ''}`;
    // 다음 키워드: 안 읽은 새 글이 남은 키워드 먼저(많은 순), 그다음 오늘 아직 안 본 것 중 가장 오래 안 본 것 (같으면 등록 순). 지금 보는 것은 빼고
    function nextLink() {
        const key = x => (x.l.last_opened ? new Date(x.l.last_opened.replace(' ', 'T')).getTime() : -1);
        const list = allLinks().map((x, i) => ({ ...x, i })).filter(x => !isCurrent(x.l));
        const withNew = list.filter(x => unreadOf(x.l) || moreOf(x.l)).sort((a, b) => unreadOf(b.l) - unreadOf(a.l) || a.i - b.i);
        if (withNew.length) return withNew[0];
        return list.filter(x => !openedToday(x.l)).sort((a, b) => key(a) - key(b) || a.i - b.i)[0] || null;
    }
    const chipHtml = (g, l) => {
        const unread = unreadOf(l), more = moreOf(l);
        return `
        <a class="chip${isCurrent(l) ? ' on' : ''}${isStale(l.last_opened) ? ' stale' : ''}${openedToday(l) && !unread && !more ? ' done' : ''}" href="${esc(searchUrl(l.board, l.keyword))}"
           data-board="${esc(l.board)}" data-keyword="${esc(l.keyword)}" data-group="${g.id}">
            <span class="kw">${esc(l.keyword)}${unread || more ? `<span class="newb"${more ? ' title="다음 쪽에도 새 글이 더 있을 수 있음"' : ''}>${MOBILE ? '' : '새 '}${newText(unread, more)}</span>` : ''}</span>${MOBILE ? '' : `<small>${esc(isCurrent(l) ? '지금 보는 중' : agoText(l.last_opened))}</small>`}</a>`;
    };
    // 전체 키워드를 차례대로 (카드 순서 → 카드 안 순서, 끝에서는 처음으로). 지금 보는 검색이 목록에 없으면 다음은 첫 키워드, 이전은 마지막
    // 1.10.16: 검색이 아닌 화면(모아보기에서 연 글 등)에서는 마지막으로 본 키워드 다음부터 (예전에는 1번으로 돌아감)
    const KEY_SEQ_LAST = 'fm_bar_seq_last';
    function seqKey(g, l) { return `${g.id}|${l.board}|${l.keyword}`; }
    function seqTarget(delta) {
        const all = allLinks();
        if (!all.length) return null;
        let i = all.findIndex(x => isCurrent(x.l));
        if (i >= 0) GM_setValue(KEY_SEQ_LAST, seqKey(all[i].g, all[i].l));
        else if (!currentKeyword) { const last = GM_getValue(KEY_SEQ_LAST, ''); i = all.findIndex(x => seqKey(x.g, x.l) === last); }
        if (i < 0) return delta > 0 ? all[0] : all[all.length - 1];
        return all[(i + delta + all.length) % all.length];
    }
    // PC (1.10.15): 그 키워드 묶음의 모아보기를 열고 키워드 줄도 그 묶음으로 펼친 채 검색으로 (이미 그 묶음 모아보기면 그대로)
    // 휴대폰 (1.10.17): 그 묶음의 모아보기를 접힌 한 줄로 열고 아랫줄도 그 묶음으로 (이미 그 묶음 모아보기면 그대로)
    function goSeq(delta) {
        const t = seqTarget(delta);
        if (!t) return;
        if (!MOBILE) {
            openTouched = true; GM_setValue(KEY_OPEN, [t.g.id]);
            if (!collect || collect.groupId !== t.g.id) openCollect(t.g.id);
            else if (collect.mini) setCollectMini(false);
        } else {
            mobileTouched = true; GM_setValue(KEY_MOBILE, t.g.id);
            if (!collect || collect.groupId !== t.g.id) openCollect(t.g.id, true);
        }
        openLink(t.g, t.l);
    }
    // 큰 다음 키워드 단추: 전체 키워드를 차례대로 (휴대폰 아랫줄, PC 윗줄. PC 얇은 줄에서는 없음, 단축키 . , 는 그대로)
    const showBig = () => allLinks().length >= 2 && (MOBILE || !compact);
    function bigNextHtml() {
        if (!showBig()) return '';
        const all = allLinks(), next = seqTarget(1);
        const n = all.findIndex(x => x.l === next.l && x.g.id === next.g.id) + 1;
        return `<button class="bignext" data-seq="1" title="다음 키워드: ${esc(next.g.name)} · ${esc(next.l.keyword)}${MOBILE ? '' : ' (단축키 .)'}" aria-label="다음 키워드 ${esc(next.l.keyword)}">
            <span class="arw">›</span><span class="bn">${esc(next.l.keyword)}</span><span class="bp">${n}/${all.length}</span></button>`;
    }
    // ---------- 키워드 줄에서 바로 추가 ----------
    // 목록에 없는 검색을 직접 보고 있으면 '+ 추가' 단추. 누르면 넣을 카드를 고름 (이 게시판을 가장 많이 쓰는 카드가 맨 위)
    let addOpen = false, addBusy = false, addError = '', typedPwd = '';
    const canAdd = () => !!currentKeyword && groups.length > 0 && !allLinks().some(x => isCurrent(x.l))
        && (currentBoard === '' || /^[a-z][a-z0-9_]{0,39}$/i.test(currentBoard));
    function addCandidates() {
        const uses = g => g.links.filter(l => l.board === currentBoard).length;
        return groups.map((g, i) => ({ g, i, n: uses(g) })).sort((a, b) => b.n - a.n || a.i - b.i);
    }
    function pickerHtml() {
        if (!addOpen) return '';
        const list = addCandidates();
        const where = currentBoard ? '이 게시판' : '전체 검색';
        const full = g => g.links.length >= 30;
        return `<div class="picker" role="dialog" aria-label="FM키워드에 추가">
            <button class="x" data-addclose aria-label="닫기">✕</button>
            <div class="ph">${esc(where)} · <b>'${esc(currentKeyword)}'</b>를 넣을 카드</div>
            ${GM_getValue(KEY_PWD, '') ? '' : `<input type="password" data-addpwd placeholder="스크립트 키 (처음 한 번만)" autocomplete="off" value="${esc(typedPwd)}">`}
            ${list.map((x, k) => `<button class="to${k === 0 && x.n ? ' best' : ''}" data-addto="${x.g.id}" ${addBusy || full(x.g) ? 'disabled' : ''}>${esc(x.g.name)}${
                full(x.g) ? '<small>30개가 다 찼음</small>' : k === 0 && x.n ? `<small>${currentBoard ? "이 게시판을" : "전체 검색을"} 가장 많이 씀</small>` : ''}</button>`).join('')}
            ${addError ? `<div class="err">${esc(addError)}</div>` : ''}
        </div>`;
    }
    async function addTo(groupId) {
        const group = groups.find(g => g.id === groupId);
        const password = GM_getValue(KEY_PWD, '') || typedPwd.trim();
        if (!group || addBusy) return;
        if (!password) { addError = '스크립트 키를 넣어 주세요 (키워드 모니터 관리자 페이지에서 만들어요)'; render(); return; }
        addBusy = true; addError = ''; render();
        const { status, data } = await requestRaw('POST', '/api/fm-link', { action: 'add', group_id: groupId, board: currentBoard, keyword: currentKeyword, password });
        addBusy = false;
        if (status !== 200 || !data.success) {
            if (status === 401) { GM_setValue(KEY_PWD, ''); addError = '스크립트 키가 맞지 않습니다'; }
            else addError = (data.message || (status ? `추가하지 못했습니다 (${status})` : '키워드 모니터에 연결하지 못했습니다')).replace(/^❌\s*/, '');
            render();
            return;
        }
        GM_setValue(KEY_PWD, password);
        typedPwd = '';
        // 받은 목록으로 바꾸되 새 글 기록은 이어 감. 지금 보는 검색이므로 '방금 전'으로
        const old = new Map(group.links.map(l => [l.board + '\u001f' + l.keyword, l]));
        group.links = data.links.map(l => ({ seen_max: null, read_ids: [], found_ids: [], ...(old.get(l.board + '\u001f' + l.keyword) || {}), ...l }));
        const link = group.links.find(isCurrent);
        if (link) {
            link.last_opened = nowText();
            request('POST', '/api/fm-link', { action: 'open', group_id: group.id, board: link.board, keyword: link.keyword }).catch(() => {});
        }
        addOpen = false; openTouched = false; mobileTouched = false;
        saveCache();
        markNewPosts();
    }
    // ---------- 글 보관 ----------
    // 글 화면에서 '보관': 보고 있는 화면의 제목·본문·댓글(지금 보이는 댓글 쪽)을 키워드 모니터에 보내 그 FM키워드 카드의 보관함에 담음.
    // 원글이 지워져도 남음. 이미지·동영상은 주소만 (서버는 에펨코리아에 요청하지 않음)
    let archive = { state: 'idle', comments: 0, error: '' };   // idle(확인 전)·none·busy·saved
    let archiveOpen = false, archivePwd = '';
    // 1.11.0: 어느 글이든 보관 (FM키워드와 상관없이, 에펨 보관함). 1.11.2: 키워드에는 연결하지 않고 원래 게시판으로 묶음
    // 보관 단추 자리: 글 본문 제목 줄(제목 h1의 오른쪽). 찾지 못하는 화면이면 키워드 줄에
    const titleSpot = () => pagePostNo ? document.querySelector('.rd_hd .top_area h1, .top_area h1') : null;
    let arcHost = null, arcRoot = null;
    // 보관 단추·상태 (키워드 줄과 제목 줄이 같은 모양)
    function archiveButtonsHtml() {
        if (archive.state === 'busy') return '<button class="arc" disabled>보관 중…</button>';
        if (archive.state === 'saved') {
            return `<span class="arcok" title="키워드 모니터 에펨 보관함에 있음 · 저장한 댓글 ${archive.comments}개">${MOBILE ? `✓ ${archive.comments}` : `✓ 보관됨 · 댓글 ${archive.comments}`}</span>`
                + `<button class="arc2" data-archive title="본문을 새로 고치고 지금 화면에 보이는 댓글을 더함 (앞에 저장한 댓글은 그대로)">${MOBILE ? '＋댓글' : '댓글 더하기'}</button>`;
        }
        return '<button class="arc" data-archive title="이 글의 본문과 보이는 댓글을 키워드 모니터 에펨 보관함에 담기 (원글이 지워져도 남음)">보관</button>';
    }
    function archiveHtml() {
        if (!pagePostNo || archive.state === 'idle' || titleSpot()) return '';
        const err = archive.error && !archiveOpen ? `<span class="arcerr">${esc(archive.error)}</span>` : '';
        return err + archiveButtonsHtml();
    }
    function archivePickerHtml() {
        if (!archiveOpen) return '';
        return `<div class="picker" role="dialog" aria-label="글 보관">
            <button class="x" data-arcclose aria-label="닫기">✕</button>
            <div class="ph">이 글을 <b>에펨 보관함</b>에 담으려면 스크립트 키가 필요합니다 (키워드 모니터 관리자 페이지에서 만들어요)</div>
            <input type="password" data-arcpwd placeholder="스크립트 키 (처음 한 번만)" autocomplete="off" value="${esc(archivePwd)}">
            <button class="to best" data-arcgo>보관</button>
            ${archive.error ? `<div class="err">${esc(archive.error)}</div>` : ''}
        </div>`;
    }
    const ARC_CSS = `
        :host { all: initial; float: right; position: relative; margin: 0 0 0 10px; font: 12px/1.3 "Malgun Gothic", "Apple SD Gothic Neo", sans-serif; }
        .wrap { display: inline-flex; gap: 4px; align-items: center; }
        button { font: inherit; cursor: pointer; }
        .arc, .arc2 { border: 1px solid #185FA5; border-radius: 7px; background: #fff; color: #185FA5; font-weight: 700; padding: 3px 10px; line-height: 1.3; white-space: nowrap; }
        .arc2 { border-color: #F0997B; color: #712B13; font-weight: 400; }
        .arc:disabled { opacity: .6; cursor: default; }
        .arcok { border: 1px solid #C0DD97; border-radius: 7px; background: #EAF3DE; color: #27500A; padding: 3px 9px; line-height: 1.3; white-space: nowrap; }
        .arcerr { color: #A32D2D; max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .picker { position: absolute; right: 0; top: calc(100% + 6px); z-index: 2147483001; width: 280px; max-width: calc(100vw - 24px); box-sizing: border-box;
            background: #fff; color: #4A1B0C; border: 1px solid #F0997B; border-radius: 10px; box-shadow: 0 6px 20px rgba(74, 27, 12, .18);
            padding: 10px 12px; display: flex; flex-direction: column; gap: 7px; text-align: left; font-weight: 400; }
        .picker .ph { color: #993C1D; } .picker .ph b { color: #4A1B0C; }
        .picker input { font: inherit; font-size: 13px; border: 1px solid #F0997B; border-radius: 6px; padding: 5px 8px; outline-color: #993C1D; }
        .picker .to { border: 1px solid #185FA5; border-radius: 7px; padding: 6px 9px; color: #0C447C; background: #E6F1FB; font-size: 13px; }
        .picker .err { color: #A32D2D; }
        .picker .x { position: absolute; top: 6px; right: 8px; border: 0; background: none; color: #993C1D; font-size: 14px; }`;
    // 제목 줄의 보관 단추 그리기 (에펨코리아 화면 글꼴·스타일이 섞이지 않게 따로 감싼 칸)
    function renderArchive() {
        const spot = archive.state === 'idle' ? null : titleSpot();
        if (!spot) { if (arcHost) arcHost.remove(); return; }
        if (!arcHost) {
            arcHost = document.createElement('span');
            arcHost.id = 'keyword-monitor-fm-archive';
            arcRoot = arcHost.attachShadow({ mode: 'open' });
            arcRoot.addEventListener('click', e => {
                e.preventDefault(); e.stopPropagation();
                if (e.target.closest('[data-archive]') || e.target.closest('[data-arcgo]')) { doArchive(); return; }
                if (e.target.closest('[data-arcclose]')) { archiveOpen = false; archive.error = ''; paintArchive(); }
            });
            arcRoot.addEventListener('input', e => { if (e.target.matches('[data-arcpwd]')) archivePwd = e.target.value; });
            arcRoot.addEventListener('keydown', e => { e.stopPropagation(); if (e.key === 'Enter' && e.target.matches('[data-arcpwd]')) doArchive(); });
        }
        if (arcHost.parentNode !== spot) spot.insertBefore(arcHost, spot.firstChild);
        const err = archive.error && !archiveOpen ? `<span class="arcerr" title="${esc(archive.error)}">${esc(archive.error)}</span>` : '';
        arcRoot.innerHTML = `<style>${ARC_CSS}</style><span class="wrap">${err}${archiveButtonsHtml()}</span>${archivePickerHtml()}`;
    }
    // 보관 상태가 바뀌면: 제목 줄에 단추가 있으면 그것만, 없으면 키워드 줄을 다시 그림
    function paintArchive() {
        try { renderArchive(); } catch (err) { reportError('archive', err); }
        if (!titleSpot()) render();
    }
    // 글이 있던 원래 에펨코리아 게시판 {mid, board_name}: 글 머리의 게시판 링크(a.mid, 예: '유머/움짤/이슈' → /humor).
    // 포텐 터짐 같은 인기글에서 연 글도 원래 게시판으로 (1.11.2). 링크가 없는 화면이면 주소·창 제목에서 (인기글 모음은 빼고)
    const POPULAR_MIDS = /^best\d*$/;
    function pageBoard() {
        const okMid = m => /^(?![0-9]+$)[a-z0-9_]{1,40}$/.test(m) && !POPULAR_MIDS.test(m);
        const link = document.querySelector('.rd_hd a.mid, .top_area a.mid');
        if (link) {
            const href = link.getAttribute('href') || '';
            const m = (/[?&]mid=([a-z0-9_]+)/i.exec(href) || /^(?:https?:\/\/[^/]+)?\/([a-z0-9_]+)\/?(?:[?#]|$)/i.exec(href) || [])[1];
            const mid = (m || '').toLowerCase();
            const name = (link.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 60);
            if (okMid(mid) || name) return { mid: okMid(mid) ? mid : '', board_name: name };
        }
        const input = document.querySelector('input[name="mid"]');
        const mid = (params.get('mid') || (input && input.value) || '').toLowerCase();
        if (!okMid(mid)) return { mid: '', board_name: '' };
        const parts = (document.title || '').split(' - ');
        const name = parts.length >= 3 && /에펨코리아/.test(parts[parts.length - 1]) ? parts[parts.length - 2].trim() : '';
        return { mid, board_name: name.slice(0, 60) };
    }
    // 지금 화면에서 글 본문·머리(제목·작성자·조회 수 등)·댓글 목록의 HTML
    function collectPost() {
        const content = document.querySelector('.rd_body .xe_content')
            || [...document.querySelectorAll('.xe_content')].find(el => !el.closest('.fdb_lst_ul, #comment, .fdb_lst, li'));
        if (!content) return null;
        const top = document.querySelector('.top_area');
        const head = document.querySelector('.rd_hd') || (top && top.parentElement);
        const comments = document.querySelector('.fdb_lst_ul') || document.querySelector('ul#comment') || document.querySelector('.fdb_lst');
        // 보관 단추 칸은 빼고 보냄
        const headHtml = head ? head.outerHTML.replace(/<span id="keyword-monitor-fm-archive"[^>]*><\/span>/, '') : '';
        return { no: pagePostNo, head_html: headHtml, content_html: content.outerHTML,
                 comments_html: comments ? comments.outerHTML : '', page_title: document.title, ...pageBoard() };
    }
    async function doArchive() {
        const password = GM_getValue(KEY_PWD, '') || archivePwd.trim();
        if (!pagePostNo || archive.state === 'busy') return;
        const focusPwd = () => { const r = titleSpot() ? arcRoot : root; const i = r && r.querySelector('[data-arcpwd]'); if (i) i.focus(); };
        if (!password) { archiveOpen = true; archive.error = ''; paintArchive(); focusPwd(); return; }
        const post = collectPost();
        if (!post) { archive.error = '글 본문을 찾지 못했습니다'; paintArchive(); return; }
        const before = archive.state;
        archive = { ...archive, state: 'busy', error: '' };
        paintArchive();
        // 키워드에는 연결하지 않음 (에펨 보관함에서 원래 게시판으로 묶음)
        const { status, data } = await requestRaw('POST', '/api/fm-archive', { ...post, password });
        if (status === 200 && data.success) {
            GM_setValue(KEY_PWD, password);
            archivePwd = ''; archiveOpen = false;
            archive = { state: 'saved', comments: data.comments || 0, error: '' };
        } else {
            if (status === 401) { GM_setValue(KEY_PWD, ''); archiveOpen = true; }
            archive = { ...archive, state: before === 'saved' ? 'saved' : 'none',
                        error: status === 401 ? '스크립트 키가 맞지 않습니다'
                            : (data.message || (status ? `보관하지 못했습니다 (${status})` : '키워드 모니터에 연결하지 못했습니다')).replace(/^❌\s*/, '') };
        }
        paintArchive();
        if (archiveOpen) focusPwd();
    }
    // 글 화면이면 이미 보관했는지 물어봄 (글 번호만 보냄). 화면이 다 그려진 뒤 (제목 줄을 찾으려고)
    let archiveAsked = false;
    function askArchive() {
        if (archiveAsked || !pagePostNo || document.readyState === 'loading') return;
        archiveAsked = true;
        request('GET', `/api/fm-archive?no=${pagePostNo}`).then(data => {
            archive = { state: data.saved ? 'saved' : 'none', comments: data.comments || 0, error: '' };
            paintArchive();
        }, () => { archive = { state: 'none', comments: 0, error: '' }; paintArchive(); });
    }
    document.addEventListener('DOMContentLoaded', askArchive, { once: true });
    askArchive();

    // ---------- 검색 결과 이전·다음 글 ----------
    // 검색 결과 화면에서 본 목록(이미 화면에 떠 있는 것)을 순서대로 기억해 두고, 그 목록의 글을 열면 줄에 ◀ 이전 · n/전체 · 다음 ▶ ·
    // 다음 새 글 · 목록. 마지막 글에서는 다음 쪽 검색 결과로. 에펨코리아에는 내가 누른 화면만 열림 (미리 받아 오지 않음)
    function loadTrail() {
        try {
            const t = GM_getValue(KEY_TRAIL, null);
            return t && Array.isArray(t.posts) && Date.now() - (t.at || 0) < TRAIL_MAX_AGE ? t : null;
        } catch (err) { reportError('trail-load', err); return null; }
    }
    const trail = loadTrail();
    const trailIndex = () => (trail && pagePostNo ? trail.posts.findIndex(p => p.no === pagePostNo) : -1);
    // 그 목록의 키워드 (모아보기 목록이면 지금 글이 걸린 키워드)
    function trailLink() {
        if (!trail) return null;
        const p = trail.collect ? trail.posts[trailIndex()] : trail;
        return p ? allLinks().map(x => x.l).find(l => l.board === p.board && l.keyword === p.keyword) : null;
    }
    // 아직 안 읽은 새 글인지 (어느 키워드에서든)
    const unreadNo = no => allLinks().some(({ l }) => l.seen_max != null && no > l.seen_max
        && (l.found_ids || []).includes(no) && !(l.read_ids || []).includes(no));
    // 이 글 뒤로(없으면 앞에서부터) 아직 안 읽은 새 글
    function nextNewPost() {
        const i = trailIndex(), l = trailLink();
        if (i >= 0 && trail.collect) {
            const fresh = p => p.no !== pagePostNo && unreadNo(p.no);
            return trail.posts.slice(i + 1).find(fresh) || trail.posts.slice(0, i).find(fresh) || null;
        }
        if (i < 0 || !l || l.seen_max == null) return null;
        const read = new Set(l.read_ids || []);
        const isNew = p => p.no > l.seen_max && !read.has(p.no) && p.no !== pagePostNo;
        return trail.posts.slice(i + 1).find(isNew) || trail.posts.slice(0, i).find(isNew) || null;
    }
    const pageUrl = delta => shiftPage(trail.url, delta);
    // 검색 결과 주소의 쪽 번호를 delta만큼 (1쪽이면 page를 뺌)
    function shiftPage(url, delta) {
        try {
            const u = new URL(url);
            const page = Math.max(1, (Number(u.searchParams.get('page')) || 1) + delta);
            if (page === 1) u.searchParams.delete('page'); else u.searchParams.set('page', String(page));
            return u.href;
        } catch (e) { return ''; }
    }
    function postNavHtml() {
        try { return postNavInner(); } catch (err) { reportError('trail-nav', err); return ''; }
    }
    function postNavInner() {
        const i = trailIndex();
        if (i < 0) return '';
        const n = trail.posts.length, prev = trail.posts[i - 1], next = trail.posts[i + 1], fresh = nextNewPost();
        const tip = (p, key) => p ? ` title="${esc(p.title)}${MOBILE ? '' : ` (단축키 ${key})`}"` : '';
        // 모아보기 목록은 다음 쪽이 없음
        const nextBtn = next
            ? `<button data-pnav="next"${tip(next, 'j')}>다음 ▶</button>`
            : trail.collect ? '<button data-pnav="next" disabled>다음 ▶</button>'
            : `<button data-pnav="nextpage" title="다음 쪽 검색 결과${MOBILE ? '' : ' (단축키 j)'}">다음 쪽 ▶</button>`;
        const where = trail.collect ? `${trail.keyword}` : `'${trail.keyword}' 검색 결과`;
        return `<span class="pnav">
            <button data-pnav="prev"${tip(prev, 'k')} ${prev ? '' : 'disabled'}>◀${MOBILE ? '' : ' 이전'}</button>
            <span class="ppos" title="${esc(where)}"><b>${i + 1}/${n}</b>${MOBILE ? '' : ` · ${esc(trail.keyword)}`}</span>
            ${nextBtn}
            ${fresh ? `<button class="pnew" data-pnav="new"${tip(fresh, 'n')}>새 글 ▶▶</button>` : ''}
            <button data-pnav="list" title="${trail.collect ? '모아보기로' : '검색 결과로'}${MOBILE ? '' : ' (단축키 u)'}">목록</button></span>`;
    }
    function goTrail(action) {
        const i = trailIndex();
        if (i < 0) return false;
        let url = '';
        if (action === 'prev' && trail.posts[i - 1]) url = trail.posts[i - 1].href;
        else if (action === 'next') url = trail.posts[i + 1] ? trail.posts[i + 1].href : trail.collect ? '' : pageUrl(1);
        else if (action === 'nextpage' && !trail.collect) url = pageUrl(1);
        else if (action === 'new') { const p = nextNewPost(); url = p ? p.href : ''; }
        else if (action === 'list') url = trail.url;
        if (!url) return false;
        location.href = url;
        return true;
    }
    // 검색 결과 화면이면 목록을 기억 (글 화면에 붙은 목록은 기억하지 않음: 그 글을 연 검색 결과가 기준)
    function saveTrail() {
        if (!currentKeyword || pagePostNo) return;
        const rows = resultRows();
        if (!rows.length) return;
        const posts = rows.map(x => ({ no: x.no, href: new URL(x.title.getAttribute('href'), location.href).href,
                                       title: x.title.textContent.replace(/\s+/g, ' ').trim().slice(0, 120) }));
        GM_setValue(KEY_TRAIL, { board: currentBoard, keyword: currentKeyword, url: location.href, at: Date.now(), posts });
    }

    const countHtml = g => `<span class="cnt">${g.links.length}${groupUnread(g) ? ` · <span class="newg">새 ${groupUnread(g)}</span>` : ''}${staleCount(g) ? ` · 오래 안 봄 <b>${staleCount(g)}</b>` : ''}</span>`;

    // ---------- 게시판 모아보기 ----------
    // 게시판(묶음) 이름을 누르면(휴대폰은 키워드 칩 맨 앞 '모아보기') 그 게시판 모든 키워드의 안 읽은 새 글을 한 목록으로.
    // 키워드마다 검색 결과 화면에서 확인해 둔 새 글(found_ids)과 그때 보낸 제목(서버 fm_found)만 씀: 에펨코리아에 따로 요청하지 않음.
    // 연 때의 목록을 그대로 두고 읽은 글은 흐리게. 글을 열면 글 화면의 이전·다음이 이 목록 순서로
    const KEY_COLLECT_MODE = 'fm_bar_collect_mode';      // 'new' 최신순 · 'kw' 키워드별 (이 기기에만)
    // 열어 둔 모아보기의 게시판 ID (0이면 닫힘): 직접 닫기 전까지 다른 화면으로 넘어가도 계속 열어 둠 (이 기기에만)
    const KEY_COLLECT_OPEN = 'fm_bar_collect_open';
    // 모아보기 제목을 이 기기에 기억 ({groupId, info}): 글을 열 때마다 '제목 받는 중…'을 기다리지 않게 바로 보여 주고 뒤에서 새로 받음
    const KEY_COLLECT_INFO = 'fm_bar_collect_info';
    // 휴대폰·좁은 PC: 묶음 이름으로 모아보기를 열고 다른 화면으로 넘어가면 새 화면에서도 펼친 채로 (한 번만)
    const KEY_COLLECT_EXPAND = 'fm_bar_collect_expand';
    // wantMini: 이 화면에서 접어 둘 모아보기 (PC는 좁을 때만 실제로 접힘. 넓어지면 펼치고 다시 좁아지면 접음)
    function setCollectMini(v) { collect.mini = collect.wantMini = v; render(); }
    function cachedInfo(groupId) {
        try { const c = JSON.parse(GM_getValue(KEY_COLLECT_INFO, '') || 'null'); return c && c.groupId === groupId ? c.info : null; } catch (e) { return null; }
    }
    function saveInfo(groupId, info) {
        // 지금 목록에 있는 글만 남김 (기억이 끝없이 커지지 않게)
        const keep = {};
        if (collect) collect.posts.forEach(p => { if (info[p.no]) keep[p.no] = info[p.no]; });
        try { GM_setValue(KEY_COLLECT_INFO, JSON.stringify({ groupId, info: keep })); } catch (e) { /* 기억 못 해도 그대로 */ }
    }
    let collect = null;   // {groupId, posts: [{no, links: [키]}] 최신순, info: {글 번호: {title, found_at}} | null(받는 중), error}
    const linkKey = l => l.board + '\u001f' + l.keyword;
    const postUrl = no => `${location.origin}/${no}`;
    // 그 게시판의 안 읽은 새 글 {글 번호: [그 글이 새 글인 키워드들]} (한 글이 여러 키워드에 걸리면 한 번만)
    function groupNewPosts(g) {
        const m = new Map();
        g.links.forEach(l => {
            if (l.seen_max == null) return;
            const read = new Set(l.read_ids || []);
            (l.found_ids || []).forEach(no => {
                if (no <= l.seen_max || read.has(no)) return;
                if (!m.has(no)) m.set(no, []);
                m.get(no).push(l);
            });
        });
        return m;
    }
    // 그 글을 이제 읽었는지 (걸린 키워드 모두에서 기준 이하이거나 읽은 글)
    function collectRead(g, p) {
        return p.links.every(k => {
            const l = g.links.find(x => linkKey(x) === k);
            return !l || l.seen_max == null || p.no <= l.seen_max || (l.read_ids || []).includes(p.no);
        });
    }
    // mini: 접힌 채로 엶 (화면이 바뀌어 다시 열 때) — 휴대폰은 키워드 줄 위 한 줄, PC는 좁은 화면일 때만 줄 아래 한 줄
    // (1.10.18: 좁은 PC도 휴대폰처럼 늘 접힌 채. 예전에는 펼친 창이 다음 화면에서도 펼친 채라 본문을 가렸음)
    function openCollect(groupId, mini = false) {
        const g = groups.find(x => x.id === groupId);
        if (!g) return;
        const posts = [...groupNewPosts(g)].map(([no, links]) => ({ no, links: links.map(linkKey) })).sort((a, b) => b.no - a.no);
        collect = { groupId, posts, info: cachedInfo(groupId), error: '', wantMini: mini, mini: mini && (MOBILE || pcNarrow()) };
        GM_setValue(KEY_COLLECT_OPEN, groupId);
        render();
        request('GET', `/api/fm-found?group=${groupId}`).then(data => {
            if (!collect || collect.groupId !== groupId) return;
            const info = {};
            (data.posts || []).forEach(p => { if (!info[p.no]) info[p.no] = p; });
            collect.info = Object.assign({}, collect.info || {}, Object.fromEntries(Object.entries(info).filter(([, p]) => p.title || !(collect.info || {})[p.no])));
            collect.error = '';
            collect.fetched = true;
            saveInfo(groupId, collect.info);
            render();
        }, () => {
            if (!collect || collect.groupId !== groupId) return;
            // 기억해 둔 제목이 있으면 그대로 보여 줌
            collect.fetched = true;
            if (!collect.info) { collect.info = {}; collect.error = '제목을 받지 못했습니다'; }
            render();
        });
    }
    // 새 목록을 받으면 열린 모아보기에 새로 찾은 글을 더함 (이미 있던 줄은 그대로, 읽은 글은 흐리게 남음). 게시판이 없어졌으면 닫음
    function mergeCollect() {
        if (!collect) return;
        const g = groups.find(x => x.id === collect.groupId);
        if (!g) { closeCollect(); return; }
        const have = new Map(collect.posts.map(p => [p.no, p]));
        let added = false;
        groupNewPosts(g).forEach((links, no) => {
            const keys = links.map(linkKey), p = have.get(no);
            if (p) p.links = [...new Set([...p.links, ...keys])];
            else { collect.posts.push({ no, links: keys }); added = true; }
        });
        if (!added) return;
        collect.posts.sort((a, b) => b.no - a.no);
        // 새로 더한 글의 제목 (받기 전에는 '글 번호' 대신 '제목 받는 중…')
        const id = collect.groupId;
        collect.fetched = false;
        request('GET', `/api/fm-found?group=${id}`).then(data => {
            if (!collect || collect.groupId !== id || !collect.info) return;
            (data.posts || []).forEach(p => { if (!collect.info[p.no] || !collect.info[p.no].title) collect.info[p.no] = p; });
            collect.fetched = true;
            saveInfo(id, collect.info);
            render();
        }, () => { if (collect && collect.groupId === id) { collect.fetched = true; render(); } });
    }
    // PC 왼쪽 옆 창 폭: 화면 가운데 본문의 왼쪽 여백만큼 (가장 바깥의 화면보다 좁은 칸의 왼쪽 끝 - 8px), 280~520px.
    // 여백이 280px보다 좁으면(pcNarrow) 다른 화면에서는 접힌 한 줄로, 펼치면 어차피 본문을 덮으니 가장 넓게(520px, 1.10.19. 예전에는 280px)
    const barBottom = () => { const b = root.querySelector('.bar'); return b ? b.getBoundingClientRect().bottom : 44; };
    const pcNarrow = () => !MOBILE && sideRoom(barBottom()) < 280;
    function sideWidth(bottom) {
        const room = sideRoom(bottom);
        return room < 280 ? 520 : Math.round(Math.min(520, room || 280));
    }
    function sideRoom(barBottom) {
        let el = document.elementFromPoint(innerWidth / 2, Math.min(innerHeight - 1, barBottom + 80));
        let left = 0;
        while (el && el !== document.body && el !== document.documentElement) {
            if (el !== host) {
                const r = el.getBoundingClientRect();
                if (r.width < innerWidth * 0.96 && r.width > 200) left = r.left;
            }
            el = el.parentElement;
        }
        // 본문을 아직 못 찾음(문서를 다 읽기 전): 좁다고 보지 않음 (읽은 뒤 다시 잼)
        return left ? left - 8 : NaN;
    }
    // 창 크기를 바꾸면 여백도 바뀌므로 다시 잼
    const fitSide = () => {
        const bar = root.querySelector('.bar');
        if (MOBILE || !bar || !collect) return;
        // 넓혀서 여백이 생기면 접힌 줄을 늘 펼친 옆 창으로, 다시 좁아지면(또는 문서를 다 읽고 나서야 좁은 걸 알면) 접힌 줄로
        if (collect.mini && !pcNarrow()) { collect.mini = false; render(); return; }
        if (!collect.mini && collect.wantMini && pcNarrow()) { collect.mini = true; render(); return; }
        if (root.querySelector('.collect')) bar.style.setProperty('--fmside-w', sideWidth(bar.getBoundingClientRect().bottom) + 'px');
    };
    window.addEventListener('resize', fitSide);
    // 좁은 PC: 펼친 모아보기 밖(에펨코리아 화면)을 누르면 접힌 한 줄로 (1.10.20). 키워드 줄은 제 할 일이 있어 빼고, 누른 것은 그대로 동작
    document.addEventListener('click', e => {
        if (MOBILE || !collect || collect.mini || e.composedPath().includes(host) || !pcNarrow()) return;
        setCollectMini(true);
    }, true);
    // 문서를 다 읽은 뒤 본문 자리가 정해지면 다시 잼
    window.addEventListener('load', () => {
        fitSide();
    });
    function closeCollect() { GM_setValue(KEY_COLLECT_OPEN, 0); if (collect) { collect = null; render(); } }
    // 기억해 둔 모아보기를 다시 엶 (그 게시판이 없어졌으면 잊음). 다른 화면에서 닫았으면 이 화면도 닫음
    function restoreCollect() {
        const id = GM_getValue(KEY_COLLECT_OPEN, 0);
        if (!id) { if (collect) { collect = null; render(); } return; }
        const expand = GM_getValue(KEY_COLLECT_EXPAND, 0) === id;
        if (expand) GM_setValue(KEY_COLLECT_EXPAND, 0);
        if (groups.some(g => g.id === id)) openCollect(id, !expand); else GM_setValue(KEY_COLLECT_OPEN, 0);
    }
    // 지금 보이는 순서 (키워드별이면 키워드 순서대로 처음 나온 자리)
    function collectSections(g) {
        if (GM_getValue(KEY_COLLECT_MODE, 'new') !== 'kw') return [{ link: null, posts: collect.posts }];
        return g.links.map(l => ({ link: l, posts: collect.posts.filter(p => p.links.includes(linkKey(l))) })).filter(s => s.posts.length);
    }
    function collectOrder(g) {
        const seen = new Set();
        return collectSections(g).flatMap(s => s.posts).filter(p => !seen.has(p.no) && seen.add(p.no));
    }
    function collectHtml() {
        if (!collect) return '';
        const g = groups.find(x => x.id === collect.groupId);
        if (!g) return '';
        const mode = GM_getValue(KEY_COLLECT_MODE, 'new');
        const left = collect.posts.filter(p => !collectRead(g, p)).length;
        const used = g.links.filter(l => collect.posts.some(p => p.links.includes(linkKey(l)))).length;
        const linkOf = k => g.links.find(l => linkKey(l) === k);
        const row = p => {
            const info = collect.info && collect.info[p.no];
            const first = linkOf(p.links[0]);
            const title = info && info.title ? info.title : collect.fetched ? `(제목 없음) 글 ${p.no}` : '제목 받는 중…';
            const tags = p.links.map(k => linkOf(k)).filter(Boolean).map(l => `<span class="ckw">${esc(l.keyword)}</span>`).join('');
            const meta = [first ? first.board_name : '', info && info.found_at ? `${agoText(info.found_at)} 확인` : ''].filter(Boolean).join(' · ');
            return `<a class="cpost${collectRead(g, p) ? ' read' : ''}" href="${esc(postUrl(p.no))}" data-cpost="${p.no}"><span class="cd"></span>`
                + `<span class="ct"><span class="ctt">${esc(title)}</span><span class="cm">${tags}${esc(meta)}</span></span></a>`;
        };
        const sections = collectSections(g);
        const list = !collect.posts.length ? '<div class="cempty">안 읽은 새 글이 없습니다</div>'
            : sections.map(s => (s.link ? `<div class="csec">${esc(s.link.keyword)} · 새 ${s.posts.filter(p => !collectRead(g, p)).length}</div>` : '')
                + s.posts.map(row).join('')).join('');
        // 새 글을 다 알 수 없는 키워드: 한 번도 안 열었거나(기준이 없음) 한 쪽이 모두 새 글이라 다음 쪽에 더 있을 수 있음
        const unsure = g.links.filter(l => l.seen_max == null || moreOf(l));
        const foot = (unsure.length ? `<span>열어 봐야 새 글을 아는 키워드:</span>${unsure.map(l =>
            `<a class="chip" href="${esc(searchUrl(l.board, l.keyword))}" data-board="${esc(l.board)}" data-keyword="${esc(l.keyword)}" data-group="${g.id}"`
            + ` title="${l.seen_max == null ? '아직 안 열어 봄' : '다음 쪽에도 새 글이 더 있을 수 있음'}">${esc(l.keyword)}${l.seen_max == null ? '' : '+'}</a>`).join('')}` : '')
            + `<button class="clink cfirst" data-gfirst="${g.id}">첫 키워드부터 차례로 ▸</button>`;
        if (collect.mini) {
            // 접힌 줄(휴대폰, PC 좁은 화면): 게시판 이름·남은 새 글·다음에 읽을 글 (누르면 펼침, ✕는 닫기)
            const next = collectOrder(g).find(p => !collectRead(g, p));
            const info = next && collect.info && collect.info[next.no];
            const nextText = !next ? '새 글 없음' : `다음: ${info && info.title ? info.title : collect.fetched ? `(제목 없음) 글 ${next.no}` : '제목 받는 중…'}`;
            return `<div class="collect cmini" data-cexpand role="button" aria-label="${esc(g.name)} 새 글 모아보기 펼치기">
                <b>${esc(g.name)}</b>${left ? `<span class="newb">${left}</span>` : ''}<span class="cnx">${esc(nextText)}</span>
                <span class="cup">${MOBILE ? '▴' : '▾'}</span><button class="clink" data-cclose aria-label="닫기">✕</button></div>`;
        }
        return `<div class="collect" role="dialog" aria-label="${esc(g.name)} 새 글 모아보기">
            <div class="chd"><b>${esc(g.name)} 새 글 ${left}</b>${MOBILE ? '' : `<span class="csub">키워드 ${g.links.length}개 중 ${used}개에서</span>`}
                <span class="cseg"><button class="${mode === 'kw' ? '' : 'on'}" data-cmode="new">최신순</button><button class="${mode === 'kw' ? 'on' : ''}" data-cmode="kw">키워드별</button></span>
                ${left ? '<button class="clink" data-creadall>모두 읽음</button>' : ''}${MOBILE ? '<button class="clink" data-cfold aria-label="접기">▾</button>' : pcNarrow() ? '<button class="clink" data-cfold aria-label="접기">▴</button>' : ''}<button class="clink" data-cclose aria-label="닫기">✕</button></div>
            ${collect.error ? `<div class="cerr">${esc(collect.error)}</div>` : ''}
            <div class="clist">${list}</div>
            <div class="cfoot">${foot}</div></div>`;
    }
    // 모두 읽음: 그 게시판 키워드마다 기준을 찾아 둔 가장 큰 새 글 번호로 (다음 쪽 안내는 그대로)
    function collectReadAll() {
        const g = collect && groups.find(x => x.id === collect.groupId);
        if (!g) return;
        g.links.forEach(l => {
            if (l.seen_max == null || !unreadOf(l)) return;
            const top = Math.max(...l.found_ids);
            l.seen_max = top;
            l.read_ids = (l.read_ids || []).filter(no => no > top);
            l.found_ids = (l.found_ids || []).filter(no => no > top);
            request('POST', '/api/fm-link', { action: 'read_all', board: l.board, keyword: l.keyword, max: top }).catch(() => {});
        });
        saveCache();
        markNewPosts();
    }
    // 모아보기에서 연 글: 글 화면의 이전·다음이 이 목록 순서로 가게 기억
    function saveCollectTrail() {
        const g = groups.find(x => x.id === collect.groupId);
        if (!g) return;
        const posts = collectOrder(g).map(p => {
            const l = g.links.find(x => linkKey(x) === p.links[0]) || {};
            const info = collect.info && collect.info[p.no];
            return { no: p.no, href: postUrl(p.no), title: (info && info.title) || `글 ${p.no}`, board: l.board, keyword: l.keyword };
        });
        GM_setValue(KEY_TRAIL, { board: '', keyword: `${g.name} 모아보기`, collect: g.id, url: location.href, at: Date.now(), posts });
    }

    const LOGIN_NEEDED = '__login__';
    function render(message) {
        try { renderBar(message); } catch (err) { reportError('render', err); }
    }
    function renderBar(message) {
        const folded = GM_getValue(KEY_FOLDED, false);
        const place = MOBILE ? 'bottom' : 'top';
        let html;
        if (message === LOGIN_NEEDED) {
            // 키워드 모니터가 스크립트 키를 물음: 넣으면 기억하고 다시 받음
            html = `<div class="bar ${place}"><span class="title">FM키워드</span> <span class="msg">키워드 모니터 관리자 페이지에서 만든 스크립트 키가 필요해요</span>
                <input type="password" data-loginpwd placeholder="스크립트 키" autocomplete="off"> <button class="add" data-login>확인</button></div>`;
        } else if (message) {
            html = `<div class="bar ${place}"><span class="title">FM키워드</span> <span class="msg">${esc(message)}</span></div>`;
        } else if (folded) {
            html = `<div class="bar ${place} mini" data-unfold>FM키워드 ${MOBILE ? '▴' : '▾'}</div>`;
        } else {
            const addBtn = canAdd() && !(compact && !MOBILE)
                ? `<button class="add" data-add title="지금 보는 검색을 FM키워드에 추가">+ ${MOBILE ? '추가' : `'${esc(currentKeyword)}' 추가`}</button>` : '';
            const side = `<span class="side">${postNavHtml()}${archiveHtml()}${addBtn}<button class="fold" data-fold title="키워드 줄 ${MOBILE ? '숨기기' : '접기'}" aria-label="키워드 줄 ${MOBILE ? '숨기기' : '접기'}">${MOBILE ? '▼' : '▲'}</button></span>`;
            if (MOBILE) {
                // 윗줄: 묶음 이름 (1.10.17: PC 게시판 상자처럼 누르면 모아보기·아랫줄 그 묶음·첫 키워드로), 아랫줄: 고른 묶음의 키워드
                const picked = groups.find(g => g.id === mobileGroupId());
                const names = groups.map(g => `<button class="gp${picked === g ? ' on' : ''}" data-gcollect="${g.id}" title="${esc(g.name)} 새 글 모아보기">${esc(g.name)}${groupUnread(g) ? `<span class="newg">새 ${groupUnread(g)}</span>` : `<span class="cnt">${g.links.length}</span>`}</button>`).join('');
                const big = bigNextHtml();
                html = `<div class="bar bottom${big ? ' has-big' : ''}"><div class="main"><div class="head"><span class="title">FM키워드</span>${side}</div>
                    <div class="groups">${names}</div>${picked ? `<div class="chips">${picked.links.map(l => chipHtml(picked, l)).join('')}</div>` : ''}</div>${big}</div>`;
            } else if (compact) {
                // 얇은 줄: 묶음 이름만 (누르면 그 묶음을 펼친 원래 줄로)
                const cur = currentGroup();
                const names = groups.map(g => `<button class="gh${cur === g ? ' cur' : ''}" data-cgroup="${g.id}">▸ <span class="gname" data-gcollect="${g.id}" title="${esc(g.name)} 새 글 모아보기">${esc(g.name)}</span>${groupUnread(g) ? '<span class="dot" title="안 읽은 새 글"></span>' : ''}</button>`).join('');
                html = `<div class="bar top compact"><span class="title">FM키워드</span><div class="names">${names}</div>${side}</div>`;
            } else {
                // 두 줄: 윗줄은 묶음 이름이 늘 같은 자리 (펼친 묶음만 진하게), 아랫줄은 펼친 묶음의 키워드 칩.
                // 예전에는 펼친 묶음이 이름 줄 가운데에 큰 상자로 끼어 앞뒤 묶음이 위아래로 갈라졌음
                const open = openIds();
                // 상자는 캡슐 하나: 누르면 모아보기·키워드 줄 펼침·첫 키워드로 (1.10.12, 화살표는 펼친 표시만)
                const boxes = groups.map(g => `<button class="box${open.has(g.id) ? ' open' : ''}" data-gcollect="${g.id}" aria-expanded="${open.has(g.id)}" title="${esc(g.name)} 새 글 모아보기">${open.has(g.id) ? '▾' : '▸'} <span class="gname">${esc(g.name)}</span> ${countHtml(g)}</button>`).join('');
                const og = groups.find(g => open.has(g.id));
                const crow = og ? `<div class="chips crow">${og.links.map(l => chipHtml(og, l)).join('')}</div>` : '';
                // 1.10.13: 'FM키워드' 제목·키워드 모니터 링크를 빼고 그 자리(맨 왼쪽)에 큰 다음 키워드 단추
                html = `<div class="bar top two">${bigNextHtml()}
                    <div class="rows"><div class="boxes">${boxes}</div>${crow}</div>${side}</div>`;
            }
        }
        if (!message && !folded && !(compact && !MOBILE) && canAdd()) html = html.replace(/<\/div>$/, pickerHtml() + '</div>');
        if (!message && !folded && !(compact && !MOBILE) && archiveOpen && !titleSpot()) html = html.replace(/<\/div>$/, archivePickerHtml() + '</div>');
        // 모아보기: PC는 줄 아래 왼쪽 옆 창(뒤 어둡게 없음), 휴대폰은 줄 위로 올라오는 창 (뒤를 어둡게, 누르면 닫힘)
        const showCollect = !message && !folded && !(compact && !MOBILE) && !!collect;
        if (showCollect) html = (MOBILE && !collect.mini ? '<div class="cdim" data-cclose></div>' : '') + html.replace(/<\/div>$/, collectHtml() + '</div>');
        // 다시 그려도 모아보기 목록의 스크롤 자리는 그대로
        const oldList = root.querySelector('.clist'), listTop = oldList ? oldList.scrollTop : 0;
        root.innerHTML = `<style>${CSS}</style>${html}`;
        const newList = root.querySelector('.clist');
        if (newList && listTop) newList.scrollTop = listTop;
        if (!host.isConnected) return;
        // 에펨코리아 화면의 맨 위·맨 아래가 줄에 가리지 않게 그만큼 여백.
        // 얇은 줄일 때는 여백을 그대로 둠: 스크롤 중에 여백이 바뀌면 보고 있던 글이 위아래로 덜컹거림 (맨 위는 원래 줄이 덮음)
        if (compact && !MOBILE && !message) return;
        const bar = root.querySelector('.bar');
        if (!MOBILE) {
            bar.style.setProperty('--fmbar-h', bar.getBoundingClientRect().height + 'px');
            if (root.querySelector('.collect')) bar.style.setProperty('--fmside-w', sideWidth(bar.getBoundingClientRect().bottom) + 'px');
        }
        const mini = root.querySelector('.cmini');
        const height = bar.getBoundingClientRect().height + (mini ? mini.getBoundingClientRect().height : 0);
        document.documentElement.style.setProperty(MOBILE ? 'padding-bottom' : 'padding-top', height + 'px', 'important');
        const active = root.querySelector('a.chip.on');
        if (active && MOBILE) active.scrollIntoView({ block: 'nearest', inline: 'center' });
    }

    // 누른 시각을 서버에 보냄. 보내기 전에 '보낼 기록'에 적어 두고, 보내지면 지움 (같은 기록이 두 번 가도 시각만 다시 적힘)
    const pendingKey = x => `${x.group_id}|${x.board}|${x.keyword}`;
    function sendOpen(item) {
        return request('POST', '/api/fm-link', { action: 'open', group_id: item.group_id, board: item.board, keyword: item.keyword }).then(() => {
            GM_setValue(KEY_PENDING, GM_getValue(KEY_PENDING, []).filter(x => !(pendingKey(x) === pendingKey(item) && x.at <= item.at)));
        }, err => {
            // 없는 바로가기(그사이 지워짐)면 버림, 연결이 안 되면 다음 화면에서 다시
            if (String(err && err.message) === '404') GM_setValue(KEY_PENDING, GM_getValue(KEY_PENDING, []).filter(x => pendingKey(x) !== pendingKey(item)));
        });
    }
    // 같은 탭에서 그 검색으로 바로 넘어감 (서버 답을 기다리지 않음). 새 화면에서 바로 '방금 전'으로 보이게 기억해 둔 목록에도 반영
    function openLink(group, link) {
        GM_setValue(KEY_SEQ_LAST, seqKey(group, link));
        link.last_opened = nowText();
        GM_setValue(KEY_CACHE, JSON.stringify(groups));
        const item = { group_id: group.id, board: link.board, keyword: link.keyword, at: link.last_opened };
        GM_setValue(KEY_PENDING, [...GM_getValue(KEY_PENDING, []).filter(x => pendingKey(x) !== pendingKey(item)), item].slice(-50));
        sendOpen(item);
        location.href = searchUrl(link.board, link.keyword);
    }
    // 묶음의 첫 키워드로 (키워드가 없으면 false)
    function openFirst(groupId) {
        const g = groups.find(x => x.id === groupId);
        if (!g || !g.links.length) return false;
        openLink(g, g.links[0]);
        return true;
    }
    function goNext() { const next = nextLink(); if (next) openLink(next.g, next.l); }

    // 단축키 (PC): ] 다음 키워드(새 글·오래 안 본 순), . , 전체 키워드 차례대로 다음·이전, [ 방금 보던 화면으로, \ 줄 펼치기·접기. 글을 쓰는 중이거나 Ctrl·Alt 등과 함께 누르면 무시
    if (!MOBILE) {
        document.addEventListener('keydown', e => {
            if (e.ctrlKey || e.metaKey || e.altKey || !groups.length) return;
            const t = (e.composedPath && e.composedPath()[0]) || e.target;
            if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
            if (e.key === 'Escape' && collect) { e.preventDefault(); closeCollect(); return; }
            if (e.key === ']') { e.preventDefault(); goNext(); }
            else if (e.key === '.' || e.key === ',') { e.preventDefault(); goSeq(e.key === '.' ? 1 : -1); }
            else if ('jknu'.includes(e.key) && e.key.length === 1 && trailIndex() >= 0) {
                if (goTrail({ j: 'next', k: 'prev', n: 'new', u: 'list' }[e.key])) e.preventDefault();
            }
            else if (e.key === '[') { e.preventDefault(); history.back(); }
            else if (e.key === '\\') { e.preventDefault(); GM_setValue(KEY_FOLDED, !GM_getValue(KEY_FOLDED, false)); render(); }
        }, true);
    }

    root.addEventListener('click', e => {
        const chip = e.target.closest('a.chip');
        if (chip) {
            // 누른 시각을 남기고 같은 탭에서 그 검색으로
            if (e.ctrlKey || e.metaKey || e.shiftKey || e.button === 1) return;
            e.preventDefault();
            const group = groups.find(g => g.id === Number(chip.dataset.group));
            const link = group && group.links.find(l => l.board === chip.dataset.board && l.keyword === chip.dataset.keyword);
            if (link) openLink(group, link);
            return;
        }
        if (e.target.closest('[data-login]')) { saveLoginPwd(); return; }
        if (e.target.closest('[data-next]')) { goNext(); return; }
        const seq = e.target.closest('[data-seq]');
        if (seq) { goSeq(Number(seq.dataset.seq)); return; }
        const pnav = e.target.closest('[data-pnav]');
        if (pnav) { goTrail(pnav.dataset.pnav); return; }
        if (e.target.closest('[data-add]')) { addOpen = !addOpen; addError = ''; render(); const pwd = root.querySelector('[data-addpwd]'); if (pwd) pwd.focus(); return; }
        if (e.target.closest('[data-addclose]')) { addOpen = false; render(); return; }
        if (e.target.closest('[data-archive]') || e.target.closest('[data-arcgo]')) { doArchive(); return; }
        if (e.target.closest('[data-arcclose]')) { archiveOpen = false; archive.error = ''; paintArchive(); return; }
        const addto = e.target.closest('[data-addto]');
        if (addto) { addTo(Number(addto.dataset.addto)); return; }
        // 묶음 이름(PC)·모아보기 칩(휴대폰): 그 게시판 새 글 모아보기 (열려 있으면 닫기). PC 화살표·숫자 쪽을 누르면 아래처럼 펼치기·접기
        const gcol = e.target.closest('[data-gcollect]');
        if (gcol && !e.target.closest('[data-toggle]')) {
            const id = Number(gcol.dataset.gcollect);
            if (collect && collect.groupId === id) { if (collect.mini) setCollectMini(false); else closeCollect(); return; }
            compact = false;
            lastY = window.scrollY;
            // 모아보기를 열면 그 묶음의 키워드 줄도 펼침 (PC 1.10.8, 휴대폰 1.10.17은 아랫줄을 그 묶음으로)
            if (!MOBILE) { openTouched = true; GM_setValue(KEY_OPEN, [id]); }
            else { mobileTouched = true; GM_setValue(KEY_MOBILE, id); }
            openCollect(id);
            // 그 묶음의 첫 키워드 검색으로 (이미 그 묶음 검색을 보고 있으면 그대로). 모아보기는 새 화면에서도 열려 있음 (1.10.11, 휴대폰·좁은 PC는 펼친 채)
            const og = groups.find(g => g.id === id);
            if (og && !og.links.some(isCurrent)) { GM_setValue(KEY_COLLECT_EXPAND, id); openFirst(id); }
            return;
        }
        const cpost = e.target.closest('[data-cpost]');
        if (cpost) {
            // 모아보기의 글: 이전·다음 목록을 기억하고 읽음으로 (새 탭으로 열면 이 화면은 그대로)
            const no = Number(cpost.dataset.cpost);
            saveCollectTrail();
            if (e.ctrlKey || e.metaKey || e.shiftKey) { setTimeout(() => markRead(no), 0); return; }
            e.preventDefault();
            const url = cpost.href;
            markRead(no);
            location.href = url;
            return;
        }
        const cmode = e.target.closest('[data-cmode]');
        if (cmode) { GM_setValue(KEY_COLLECT_MODE, cmode.dataset.cmode); render(); const l = root.querySelector('.clist'); if (l) l.scrollTop = 0; return; }
        if (e.target.closest('[data-creadall]')) { collectReadAll(); return; }
        if (e.target.closest('[data-cclose]')) { closeCollect(); return; }
        // 휴대폰: ▾로 접고, 접힌 줄을 누르면 펼침 (닫힌 것은 아님)
        if (e.target.closest('[data-cfold]')) { setCollectMini(true); return; }
        if (e.target.closest('[data-cexpand]')) { setCollectMini(false); return; }
        // 첫 키워드부터 차례로 (모아보기 아래)
        const gfirst = e.target.closest('[data-gfirst]');
        if (gfirst && openFirst(Number(gfirst.dataset.gfirst))) return;
        const toggle = e.target.closest('[data-toggle]');
        if (toggle) {
            // 다른 묶음을 펼치면 펼쳐져 있던 묶음은 접힘, 펼친 묶음을 다시 누르면 모두 접힘
            const id = Number(toggle.dataset.toggle);
            const open = openIds().has(id) ? [] : [id];
            openTouched = true;
            GM_setValue(KEY_OPEN, open);
            render();
            return;
        }
        const cgroup = e.target.closest('[data-cgroup]');
        if (cgroup) {
            openTouched = true;
            GM_setValue(KEY_OPEN, [Number(cgroup.dataset.cgroup)]);
            compact = false;
            lastY = window.scrollY;
            render();
            return;
        }
        if (e.target.closest('[data-fold]')) { GM_setValue(KEY_FOLDED, true); render(); return; }
        if (e.target.closest('[data-unfold]')) { GM_setValue(KEY_FOLDED, false); render(); }
    });

    // 모아보기 글을 가운데 버튼으로 새 탭에 열어도 읽음
    root.addEventListener('auxclick', e => {
        const cpost = e.button === 1 && e.target.closest('[data-cpost]');
        if (cpost) { saveCollectTrail(); const no = Number(cpost.dataset.cpost); setTimeout(() => markRead(no), 0); }
    });
    root.addEventListener('input', e => {
        if (e.target.matches('[data-addpwd]')) typedPwd = e.target.value;
        if (e.target.matches('[data-arcpwd]')) archivePwd = e.target.value;
    });
    root.addEventListener('keydown', e => {
        if (e.key === 'Enter' && e.target.matches('[data-arcpwd]')) doArchive();
        if (e.key === 'Enter' && e.target.matches('[data-loginpwd]')) saveLoginPwd();
    });
    function saveLoginPwd() {
        const input = root.querySelector('[data-loginpwd]');
        const pwd = input ? input.value.trim() : '';
        if (!pwd) { if (input) input.focus(); return; }
        GM_setValue(KEY_PWD, pwd);
        cachedJson = '';
        refresh();
    }

    // 휴대폰: 아래로 스크롤하면 줄이 내려가 숨고, 위로 올리거나 맨 위·맨 아래에 닿으면 다시 보임 (10px 안의 떨림은 무시)
    if (!MOBILE) {
        window.addEventListener('scroll', () => {
            if (!groups.length || GM_getValue(KEY_FOLDED, false)) return;
            if (collect) { lastY = window.scrollY; return; }
            const y = window.scrollY;
            let next = compact;
            if (y <= 0) next = false;
            else if (y - lastY > 10) next = true;
            else if (lastY - y > 10) next = false;
            else return;
            lastY = y;
            if (next !== compact) { compact = next; render(); }
        }, { passive: true });
    }
    if (MOBILE) {
        window.addEventListener('scroll', () => {
            const bar = root.querySelector('.bar');
            if (!bar) return;
            if (collect) { lastY = window.scrollY; return; }
            const y = window.scrollY;
            const atEdge = y <= 0 || window.innerHeight + y >= document.documentElement.scrollHeight - 2;
            if (atEdge) bar.classList.remove('gone');
            else if (y - lastY > 10) bar.classList.add('gone');
            else if (lastY - y > 10) bar.classList.remove('gone');
            else return;
            lastY = y;
        }, { passive: true });
    }

    // ---------- 새 글 표시 (기기끼리 공유) ----------
    // 지금 보는 검색 결과(이미 브라우저에 떠 있는 화면)에서 글 번호만 읽음. 키워드마다 기준 글 번호(seen_max)보다 큰 글이 새 글이고,
    // 그 글을 직접 열기 전까지 계속 새 글(NEW). '모두 읽음'을 누르면 기준이 그 화면의 가장 큰 번호로.
    // 기준과 읽은 글 번호는 키워드 모니터 서버에 두어 PC·휴대폰이 같게 봄 (서버는 에펨코리아에 요청하지 않음)
    const postNumber = href => {
        const m = /document_srl=(\d+)/.exec(href || '') || /^\/(\d{5,})(?:[?#]|$)/.exec((href || '').replace(/^https?:\/\/[^/]+/, ''));
        return m ? Number(m[1]) : 0;
    };
    function resultRows() {
        let rows = [...document.querySelectorAll('table.bd_lst tbody tr:not(.notice)')];
        let titleOf = row => row.querySelector('td.title a.hx') || row.querySelector('td.title a');
        if (!rows.length) {   // 휴대폰 화면 등 표가 아닌 목록: 글로 가는 링크를 담은 줄
            const seen = new Set();
            rows = [];
            document.querySelectorAll('a[href]').forEach(a => {
                if (!postNumber(a.getAttribute('href')) || a.closest('#keyword-monitor-fm-bar, header, nav, .notice')) return;
                const row = a.closest('li, tr');
                if (row && !seen.has(row)) { seen.add(row); rows.push(row); }
            });
            titleOf = row => [...row.querySelectorAll('a[href]')].find(a => postNumber(a.getAttribute('href')));
        }
        return rows.map(row => ({ row, title: titleOf(row) })).filter(x => x.title)
            .map(x => ({ ...x, no: postNumber(x.title.getAttribute('href')) })).filter(x => x.no);
    }
    function saveCache() {
        cachedJson = JSON.stringify(groups);
        GM_setValue(KEY_CACHE, cachedJson);
    }
    let styled = false;
    function addStyle() {
        if (styled) return;
        styled = true;
        const style = document.createElement('style');
        style.textContent = `.kmfm-new { background: #E6F1FB !important; box-shadow: inset 3px 0 0 #185FA5; }
            .kmfm-tag { display: inline-block; margin-right: 6px; padding: 0 5px; border-radius: 4px; background: #185FA5; color: #fff; font-size: 11px; font-weight: 700; line-height: 17px; vertical-align: 1px; }
            .kmfm-line td, li.kmfm-line { padding: 4px !important; text-align: center; color: #185FA5; font-size: 12px; border-bottom: 1px dashed #85B7EB; list-style: none; }
            .kmfm-note { display: flex; align-items: center; gap: 10px; margin: 6px 0; padding: 6px 10px; border-radius: 8px; background: #E6F1FB; color: #0C447C; font-size: 13px; }
            .kmfm-note { flex-wrap: wrap; }
            .kmfm-acts { margin-left: auto; display: flex; gap: 6px; }
            .kmfm-note button, .kmfm-note a.kmfm-btn { border: 1px solid #185FA5; background: #fff; color: #185FA5; border-radius: 6px; padding: 3px 10px; font: inherit; font-size: 12px; font-weight: 700; cursor: pointer; text-decoration: none; white-space: nowrap; }`;
        (document.head || document.documentElement).appendChild(style);
    }
    function clearMarks() {
        document.querySelectorAll('.kmfm-new').forEach(row => row.classList.remove('kmfm-new'));
        document.querySelectorAll('.kmfm-tag, .kmfm-line, .kmfm-note').forEach(el => el.remove());
    }
    function markNewPosts() {
        askArchive();
        clearMarks();
        const cur = allLinks().find(x => isCurrent(x.l));
        const rows = cur ? resultRows() : [];
        if (!rows.length) { render(); return; }
        const link = cur.l;
        if (link.seen_max == null) {
            // 처음 여는 키워드: 지금 화면의 가장 최근 글을 기준으로 (예전 버전이 이 브라우저에 기억한 기준이 있으면 그것을 이어 씀)
            const old = GM_getValue(`fm_seen:${link.board}|${link.keyword}`, null);
            link.seen_max = old && old.max ? old.max : Math.max(...rows.map(x => x.no));
            link.read_ids = [];
            saveCache();
            request('POST', '/api/fm-link', { action: 'seen_init', board: link.board, keyword: link.keyword, max: link.seen_max }).then(data => {
                // 다른 기기가 먼저 정한 기준이 있으면 그것을 따름
                if (data.seen_max !== link.seen_max) { link.seen_max = data.seen_max; link.read_ids = data.read_ids; saveCache(); markNewPosts(); }
            }, () => {});
        }
        // 찾아 둔 새 글이 지금 검색 결과의 번호 범위 안에 있는데 목록에서 빠졌으면(지워졌거나 제목·내용이 바뀌어 검색에서 빠짐)
        // 열어 볼 수가 없어 '새 1'로 계속 남으므로 읽은 것으로 침 (글 화면 아래 붙은 목록은 검색 결과가 아니라서 검색 결과 화면에서만)
        if (!pagePostNo && rows.length >= 2) {
            const onPage = new Set(rows.map(x => x.no));
            const lo = Math.min(...onPage), hi = Math.max(...onPage);
            const already = new Set(link.read_ids || []);
            (link.found_ids || []).filter(no => no > link.seen_max && no > lo && no < hi && !onPage.has(no) && !already.has(no))
                .forEach(no => markRead(no));
        }
        const read = new Set(link.read_ids || []);
        const since = rows.filter(x => x.no > link.seen_max);
        const unread = since.filter(x => !read.has(x.no));
        // 이 화면에서 확인한 새 글 번호를 기억 (키워드 줄에 '새 N'을 계속 보이게, 서버에도 두어 기기끼리 같게)
        const found = new Set(link.found_ids || []);
        const added = since.map(x => x.no).filter(no => !found.has(no));
        if (added.length) {
            link.found_ids = [...found, ...added].sort((a, b) => a - b);
            saveCache();
            // 제목도 함께 (키워드 모니터의 하루 요약에 씀)
            const ids = added.slice(0, 100), titles = {};
            since.forEach(x => { if (ids.includes(x.no)) titles[x.no] = x.title.textContent.replace(/\s+/g, ' ').trim().slice(0, 120); });
            request('POST', '/api/fm-link', { action: 'found', board: link.board, keyword: link.keyword, max: link.seen_max, ids, titles }).catch(() => {});
        }
        // 한 쪽이 모두 새 글이면 다음 쪽에도 새 글이 더 있을 수 있음 (마지막으로 읽은 곳이 이 쪽에 보이면 넘치지 않은 것)
        const listPage = !pagePostNo && rows.length >= 2;
        const covered = listPage && coveredHere(link, rows.map(x => x.no), since.length < rows.length);
        const overflow = listPage && since.length === rows.length && !covered;
        if (!pagePostNo) setMore(link, overflow);
        const nextPage = overflow ? shiftPage(location.href, 1) : '';
        // 안 읽은 새 글이 남았거나 다음 쪽에 더 있을 수 있을 때만 안내 줄·구분선 (다 읽었으면 '모두 읽음'을 누르지 않아도 없음)
        if (unread.length || overflow) {
            addStyle();
            unread.forEach(x => {
                x.row.classList.add('kmfm-new');
                const tag = document.createElement('span');
                tag.className = 'kmfm-tag';
                tag.textContent = 'NEW';
                x.title.prepend(tag);
            });
            const last = since[since.length - 1].row;
            if (since.length < rows.length) {
                const line = document.createElement(last.tagName === 'TR' ? 'tr' : 'li');
                line.className = 'kmfm-line';
                const text = '여기까지 마지막으로 모두 읽은 뒤 올라온 글';
                line.innerHTML = last.tagName === 'TR' ? `<td colspan="20">${text}</td>` : text;
                last.after(line);
            }
            const note = document.createElement('div');
            note.className = 'kmfm-note';
            const what = unread.length ? `안 읽은 새 글 ${unread.length}개` : '이 쪽 새 글은 다 읽음';
            note.innerHTML = `<span>${what}${overflow ? ' · 이 쪽이 모두 새 글이라 다음 쪽에도 더 있을 수 있음' : ''}</span><span class="kmfm-acts">${
                nextPage ? `<a class="kmfm-btn" data-kmfm-next href="${esc(nextPage)}">다음 쪽 보기 ▶</a>` : ''}${
                unread.length ? '<button type="button" data-kmfm-readall>모두 읽음</button>' : ''}</span>`;
            const list = rows[0].row.closest('table, ul, ol') || rows[0].row;
            list.parentNode.insertBefore(note, list);
            const readAllBtn = note.querySelector('[data-kmfm-readall]');
            if (readAllBtn) readAllBtn.addEventListener('click', () => readAll(link, Math.max(...rows.map(x => x.no))));
        }
        render();
    }
    // '모두 읽음': 기준을 이 화면의 가장 큰 글 번호로
    function readAll(link, top) {
        setMore(link, false);
        link.seen_max = Math.max(link.seen_max || 0, top);
        link.read_ids = (link.read_ids || []).filter(no => no > link.seen_max);
        link.found_ids = (link.found_ids || []).filter(no => no > link.seen_max);
        saveCache();
        request('POST', '/api/fm-link', { action: 'read_all', board: link.board, keyword: link.keyword, max: top }).catch(() => {});
        markNewPosts();
    }
    // 글 하나를 읽음으로 표시 (목록 안에서만): 그 글이 새 글인 모든 키워드에서. 바뀌었으면 true
    function applyRead(list, no) {
        let changed = false;
        list.forEach(g => g.links.forEach(l => {
            if (l.seen_max == null || no <= l.seen_max || (l.read_ids || []).includes(no)) return;
            l.read_ids = [...(l.read_ids || []), no];
            changed = true;
        }));
        return changed;
    }
    // 읽음을 서버에 보냄. 보내기 전에 '보낼 기록'에 적어 두고, 보내지면 지움 (같은 글을 두 번 보내도 그대로)
    function sendRead(no) {
        return request('POST', '/api/fm-link', { action: 'read', post: no }).then(() => {
            GM_setValue(KEY_PENDING_READS, GM_getValue(KEY_PENDING_READS, []).filter(x => x !== no));
        }, () => {});
    }
    // 글 하나를 읽음으로: 그 글이 새 글인 모든 키워드에서 (같은 글이 여러 키워드에 걸려도 함께)
    function markRead(no) {
        GM_setValue(KEY_PENDING_READS, [...GM_getValue(KEY_PENDING_READS, []).filter(x => x !== no), no].slice(-200));
        if (applyRead(groups, no)) { saveCache(); render(); }
        sendRead(no);
    }
    // 검색 결과에서 글을 누르면(가운데 버튼·새 탭 포함) 읽음
    ['click', 'auxclick'].forEach(type => document.addEventListener(type, e => {
        const a = e.target.closest && e.target.closest('a[href]');
        if (!a || a.closest('#keyword-monitor-fm-bar')) return;
        const no = postNumber(a.getAttribute('href'));
        if (!no || !a.closest('.kmfm-new')) return;
        markRead(no);
        const row = a.closest('.kmfm-new');
        if (row) { row.classList.remove('kmfm-new'); const tag = row.querySelector('.kmfm-tag'); if (tag) tag.remove(); }
    }, true));
    // 다른 경로로 글을 열어도 읽음 (글 화면 주소의 번호. 검색 결과에서 연 글은 주소에 검색어가 붙어 있어도)
    const pagePost = pagePostNo;
    if (pagePost) markRead(pagePost);

    // 화면이 다 그려지고 키워드 목록이 있을 때 (처음 설치해 목록이 없으면 서버에서 받은 뒤). 새 목록을 받으면 다시 (다른 기기에서 읽은 글 반영)
    let marked = false;
    // 검색 결과 목록은 키워드 목록과 상관없이 화면이 다 그려지면 기억 (FM키워드에 없는 검색도 이전·다음 글로)
    function trySaveTrail() {
        if (document.readyState === 'loading') return;
        try { saveTrail(); } catch (err) { reportError('trail-save', err); }
    }
    document.addEventListener('DOMContentLoaded', trySaveTrail, { once: true });
    trySaveTrail();
    function tryMark() {
        if (marked || !groups.length || document.readyState === 'loading') return;
        marked = true;
        markNewPosts();
        restoreCollect();
    }
    document.addEventListener('DOMContentLoaded', tryMark, { once: true });
    tryMark();

    applyPending(groups);
    // 기억해 둔 목록이 있으면 바로 그리고, 서버의 새 목록이 다를 때만 다시 그림 (처음 설치했을 때만 받을 때까지 기다림)
    if (groups.length) render();
    // 아직 서버에 닿지 않은 누른 시각·읽음은 목록에도 반영 ('방금 전'이 예전 시각으로, 읽은 글이 다시 새 글로 돌아가지 않게)
    function applyPending(list) {
        GM_getValue(KEY_PENDING, []).forEach(x => {
            const g = list.find(f => f.id === x.group_id);
            const l = g && g.links.find(y => y.board === x.board && y.keyword === x.keyword);
            if (l && (!l.last_opened || l.last_opened < x.at)) l.last_opened = x.at;
        });
        GM_getValue(KEY_PENDING_READS, []).forEach(no => applyRead(list, no));
    }
    // 앞 화면에서 못 보낸 기록을 다시 보냄
    function flushPending() {
        GM_getValue(KEY_PENDING, []).forEach(sendOpen);
        GM_getValue(KEY_PENDING_READS, []).forEach(sendRead);
    }
    function refresh() {
        request('GET', '/api/fm-links').then(data => {
            const fresh = (data.groups || []).filter(g => g.links.length);
            applyPending(fresh);
            const json = JSON.stringify(fresh);
            if (json === cachedJson && groups.length) return;
            cachedJson = json;
            GM_setValue(KEY_CACHE, json);
            groups = fresh;
            mergeCollect();
            if (!groups.length) render('등록한 키워드가 없습니다');
            else { render(); if (marked) markNewPosts(); else tryMark(); }
        }, err => {
            if (err && err.message === '401') { groups = []; render(LOGIN_NEEDED); return; }
            if (!groups.length) render('키워드 모니터에 연결하지 못했습니다');
        });
    }
    flushPending();
    refresh();
    // 뒤로 가기 등으로 브라우저가 앞 화면을 그대로 되살리면 스크립트가 다시 돌지 않으므로, 다른 화면에서 바뀐 목록(읽은 글 등)으로 다시 그림
    window.addEventListener('pageshow', e => {
        if (!e.persisted) return;
        try {
            const json = GM_getValue(KEY_CACHE, '');
            if (json) { groups = JSON.parse(json); cachedJson = json; }
        } catch (err) { /* 기억한 목록이 깨졌으면 서버에서 받은 것으로 */ }
        applyPending(groups);
        compact = false;
        lastY = window.scrollY;
        if (groups.length) { render(); if (marked) { markNewPosts(); restoreCollect(); } else tryMark(); }
        flushPending();
        refresh();
    });
    } catch (err) {
        reportError('start', err);
    }
})();
