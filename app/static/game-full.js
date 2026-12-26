// 게임 전체화면과 '밀어서 뒤로 가기' 막기 (게임 화면들이 함께 씀)
// - YeYe홈 앱(1.73부터): 앱이 게임을 여는 동안 시계 줄·탭 줄·아래 단추 줄을 숨김 (MainActivity의 applyFull). 여기서는 할 일이 없음
// - 휴대폰·태블릿 브라우저: 게임 화면을 처음 누를 때 저절로 (브라우저는 사람이 눌렀을 때만 켤 수 있음). 사람이 나가면 다시 저절로 켜지 않음
// - PC: 위쪽 바의 '전체화면' 단추. 나가기는 Esc
// 켜져 있는 동안 html에 in-app을 붙여 앱에서와 같은 모양(위쪽 바 없이 '‹ 게임')으로 보이고, 화면에 game-full을 알림
//
// 밀어서 뒤로 가기: 하다가 화면 가장자리에서 시작한 손가락질에 게임이 닫히지 않게 막음. 나가는 것은 게임 첫 화면의 '‹'로
// - YeYe홈 앱(1.75부터): 앱이 막음 (MainActivity의 holdEdges). 여기서는 화면을 다 읽었다고 gameHold로 알리기만
// - 터치패드·터치 화면을 옆으로 밀기 (PC, 안드로이드 크롬): overscroll-behavior-x
// - 휴대폰·태블릿 브라우저: 기록에 같은 화면을 하나 더 얹어 두고, 뒤로 가면 다시 얹음. 브라우저는 민 것인지 뒤로 단추인지 알려 주지 않아 단추도 함께 막힘.
//   크롬은 사람이 누른 화면에서 얹은 것만 쳐 주므로 누를 때마다 확인. 아이폰은 가장자리에서 시작한 손가락질도 받지 않음
'use strict';

(function () {
    const root = document.documentElement;
    const touch = /Android|iPhone|iPad/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);     // 휴대폰·태블릿 (게임들의 TOUCH와 같음)

    /* ───────── 밀어서 뒤로 가기 ───────── */
    root.style.overscrollBehaviorX = document.body.style.overscrollBehaviorX = 'none';
    if (window.LedgerApp) window.addEventListener('load', () => { window.gameHold = true; });
    else if (touch) holdBack();

    function holdBack() {
        const EDGE = 28;
        let used = false;      // 이 화면을 연 뒤로 누른 적이 있는지. 다른 화면에서 뒤로 돌아가며 지나가는 길이면 막지 않음
        const held = () => !!(history.state && history.state.gameHold);
        const hold = () => { if (!held()) history.pushState({ gameHold: true }, ''); };
        for (const name of ['touchend', 'click']) document.addEventListener(name, e => {
            if (e.target.closest && e.target.closest('a')) return;      // 나가는 링크
            used = true;
            hold();
        }, { capture: true, passive: true });
        window.addEventListener('popstate', () => {
            if (held()) return;
            if (!used) { history.back(); return; }
            hold();
            window.siteNav.toast(document.querySelector('a.back-link') ? '나가려면 첫 화면 왼쪽 위 ‹ 를 누르세요' : '나가려면 이 창을 닫아 주세요', 2600);
        });
        window.addEventListener('pageshow', e => { if (e.persisted) used = false; });
        if (!/Android/.test(navigator.userAgent)) document.addEventListener('touchstart', e => {
            const x = e.changedTouches[0].clientX;
            if ((x < EDGE || x > window.innerWidth - EDGE) && e.cancelable && e.target.closest('canvas')) e.preventDefault();      // 단추와 글은 그대로 눌리게 게임판만
        }, { capture: true, passive: false });
    }

    /* ───────── 전체화면 ───────── */
    const tools = document.querySelector('.site-top-tools');
    const open = root.requestFullscreen || root.webkitRequestFullscreen;
    if (window.LedgerApp || !tools || !open || !(document.fullscreenEnabled || document.webkitFullscreenEnabled)) return;
    const isFull = () => !!(document.fullscreenElement || document.webkitFullscreenElement);
    let auto = touch;

    function enter() {
        try {
            const p = open.call(root, { navigationUI: 'hide' });
            if (p && p.catch) p.catch(() => { /* 브라우저가 막음: 그대로 */ });
        } catch (e) { /* 그대로 */ }
    }

    document.addEventListener('click', e => {
        if (auto && !isFull() && !e.target.closest('.site-top, a, dialog')) enter();     // 다른 화면으로 가는 링크나 위에 뜬 창(공유·회원가입)을 누를 때는 켜지 않음
    }, true);

    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'site-full-btn';
    btn.title = '전체화면 (나가기: Esc)';
    btn.setAttribute('aria-label', '전체화면');
    btn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"></path></svg><span>전체화면</span>';
    btn.addEventListener('click', enter);
    tools.prepend(btn);

    function changed() {
        const on = isFull();
        root.classList.toggle('in-app', on);
        if (!on && !document.hidden) auto = false;     // 사람이 나감 (다른 앱으로 가면서 풀린 것은 돌아와 누르면 다시)
        window.dispatchEvent(new CustomEvent('game-full', { detail: on }));
    }
    document.addEventListener('fullscreenchange', changed);
    document.addEventListener('webkitfullscreenchange', changed);
})();
