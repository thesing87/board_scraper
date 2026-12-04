'use strict';
// 가계부·메모 사진 공통 (window.PhotoKit)
// - 붙일 사진 준비: 원본 파일은 그대로 두고, 목록용 썸네일(240px)·보기용 JPEG(1600px)만 휴대폰에서 만듦.
//   YeYe홈 1.51부터 앱은 원본을 그대로 넘기고, 사진마다 바로 뒤에 앱이 연 미리보기('….yeyeview.jpg', 긴 쪽 2000px)를 붙여 줌 (HEIC도)
// - 올리기: 본문 = 썸네일 + 보기용 + 원본 (X-Thumb-Size·X-View-Size·X-Orig-Name·X-Orig-Type)
// - 크게 보기 확대: 두 손가락 벌리기·두 번 탭·마우스 휠, 확대하면 끌어서 옮기기, 확대하면 원본으로 바꿔 띄움
// - 받기: 브라우저는 바로, 앱(1.51부터)은 LedgerApp.download가 휴대폰 '다운로드' 폴더에
(() => {
    const ORIG_MAX = 30 * 1024 * 1024;   // 서버 photo_store.ORIG_BYTES
    const VIEW_MARK = /\.yeyeview\.jpg$/i;
    const EXT_TYPES = { jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp', gif: 'image/gif', heic: 'image/heic', heif: 'image/heif', avif: 'image/avif', bmp: 'image/bmp', tif: 'image/tiff', tiff: 'image/tiff', dng: 'image/x-adobe-dng' };

    // 고른 파일들 → [{file, preview}] (앱이 붙인 미리보기는 바로 앞 사진의 것)
    function group(files) {
        const out = [];
        for (const f of files) {
            const prev = out[out.length - 1];
            if (VIEW_MARK.test(f.name || '') && prev && !prev.preview) prev.preview = f;
            else out.push({ file: f, preview: null });
        }
        return out;
    }

    function loadByImg(file) {
        return new Promise((resolve, reject) => {
            const url = URL.createObjectURL(file), img = new Image();
            img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
            img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('decode')); };
            img.src = url;
        });
    }
    // <img>로, 안 되면 createImageBitmap으로 (둘 다 안 되면 HEIC처럼 이 브라우저가 못 여는 형식)
    async function loadImage(file) {
        try { return await loadByImg(file); } catch (err) {
            if (!window.createImageBitmap) throw err;
            return await createImageBitmap(file, { imageOrientation: 'from-image' });
        }
    }
    function shrink(img, max, quality) {
        const w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
        const s = Math.min(1, max / Math.max(w, h));
        const c = document.createElement('canvas');
        c.width = Math.max(1, Math.round(w * s));
        c.height = Math.max(1, Math.round(h * s));
        const g = c.getContext('2d');
        g.fillStyle = '#fff';
        g.fillRect(0, 0, c.width, c.height);
        g.drawImage(img, 0, 0, c.width, c.height);
        return new Promise(resolve => c.toBlob(resolve, 'image/jpeg', quality));
    }
    const typeOf = f => f.type || EXT_TYPES[((f.name || '').split('.').pop() || '').toLowerCase()] || '';

    // 한 장 준비 → {full(보기용), thumb, orig(원본 File 또는 null), origName, origType, big(원본이 너무 커서 뺐는지)}. 못 열면 throw
    async function make(item) {
        // 앱이 붙인 미리보기(긴 쪽 2000px JPEG)가 있으면 그것으로 (HEIC·아주 큰 사진도, 더 빨리), 없으면 원본을 열어
        let img;
        try { img = await loadImage(item.preview || item.file); } catch (err) {
            if (!item.preview) throw err;
            img = await loadImage(item.file);
        }
        const [full, thumb] = await Promise.all([shrink(img, 1600, 0.82), shrink(img, 240, 0.75)]);
        if (!full || !thumb) throw new Error('encode');
        const big = item.file.size > ORIG_MAX;
        return { full, thumb, orig: big ? null : item.file, origName: item.file.name || '', origType: typeOf(item.file), big };
    }

    // 올리기 → fetch 응답
    function upload(url, p) {
        const headers = { 'Content-Type': 'application/octet-stream', 'X-Thumb-Size': String(p.thumb.size), 'X-View-Size': String(p.full.size) };
        if (p.orig) {
            headers['X-Orig-Name'] = encodeURIComponent(p.origName || '');
            headers['X-Orig-Type'] = p.origType || '';
        }
        return fetch(url, { method: 'POST', credentials: 'same-origin', headers, body: new Blob(p.orig ? [p.thumb, p.full, p.orig] : [p.thumb, p.full]) });
    }

    // 받기 → '' 됨, 아니면 안내 문구
    function download(url) {
        const app = window.LedgerApp, abs = new URL(url, location.href).href;
        if (app && typeof app.download === 'function') { app.download(abs); return ''; }
        if (/LedgerNotifyApp\//.test(navigator.userAgent)) return '앱을 새 버전(1.51)으로 업데이트하면 받을 수 있어요';
        const a = document.createElement('a');
        a.href = abs;
        a.download = '';
        document.body.append(a);
        a.click();
        a.remove();
        return '';
    }

    // ---------- 크게 보기 확대
    // box: 검은 배경(#pv), img: #pv-img. opts.onSwipe(d) 좌우로 넘기기(확대 안 했을 때), opts.canSwipe(), opts.onBackdrop() 사진 밖을 탭
    function zoomer(box, img, opts) {
        const MAX = 8;
        let s = 1, tx = 0, ty = 0, orig = null, origFor = 0, serial = 0;
        const pts = new Map();
        let pinch = null, pan = null, lastTap = null, moved = false, multi = false, startX = 0, startY = 0, tapTimer = 0;

        const apply = () => { img.style.transform = s === 1 && !tx && !ty ? '' : `translate(${tx}px, ${ty}px) scale(${s})`; };
        // 사진이 실제로 그려진 크기 (img는 화면을 채우고 object-fit: contain)
        function content() {
            const W = img.clientWidth, H = img.clientHeight;
            const nw = img.naturalWidth || W, nh = img.naturalHeight || H;
            const k = Math.min(W / nw, H / nh) || 1;
            return { W, H, w: nw * k, h: nh * k };
        }
        function clamp() {
            const c = content();
            const mx = Math.max(0, (c.w * s - c.W) / 2), my = Math.max(0, (c.h * s - c.H) / 2);
            tx = Math.min(mx, Math.max(-mx, tx));
            ty = Math.min(my, Math.max(-my, ty));
        }
        // 화면의 한 점(fx, fy)을 그대로 두고 배율을 ns로
        function zoomAt(ns, fx, fy) {
            ns = Math.min(MAX, Math.max(1, ns));
            const r = box.getBoundingClientRect();
            const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
            const qx = (fx - cx - tx) / s, qy = (fy - cy - ty) / s;
            s = ns;
            tx = fx - cx - qx * s;
            ty = fy - cy - qy * s;
            if (s === 1) tx = ty = 0;
            clamp();
            apply();
            if (s > 1.05) loadOriginal();
        }
        // 확대하면 원본으로 (받아서 열 수 있을 때만 바꿈. HEIC처럼 못 여는 원본이면 보기용 그대로)
        function loadOriginal() {
            if (!orig || origFor === serial) return;
            origFor = serial;
            const want = serial, url = orig, pre = new Image();
            pre.onload = () => { if (want === serial && !box.hidden) img.src = url; };
            pre.src = url;
        }
        function onTapOutside(x, y) {
            const c = content(), r = img.getBoundingClientRect();
            const left = r.left + (r.width - c.w * s) / 2, top = r.top + (r.height - c.h * s) / 2;
            if (x < left || x > left + c.w * s || y < top || y > top + c.h * s) opts.onBackdrop && opts.onBackdrop();
        }
        const ignored = e => !!e.target.closest('button, a');

        box.addEventListener('pointerdown', e => {
            if (ignored(e)) return;
            pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
            try { box.setPointerCapture(e.pointerId); } catch (err) { /* 무시 */ }
            if (pts.size === 1) {
                moved = multi = false;
                startX = e.clientX;
                startY = e.clientY;
                pan = { x: e.clientX, y: e.clientY, tx, ty };
            } else if (pts.size === 2) {
                const [a, b] = [...pts.values()];
                pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, s };
                pan = null;
                moved = multi = true;
            }
        });
        box.addEventListener('pointermove', e => {
            if (!pts.has(e.pointerId)) return;
            pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
            if (Math.hypot(e.clientX - startX, e.clientY - startY) > 10) moved = true;
            if (pinch && pts.size >= 2) {
                const [a, b] = [...pts.values()];
                zoomAt(pinch.s * (Math.hypot(a.x - b.x, a.y - b.y) / pinch.d), (a.x + b.x) / 2, (a.y + b.y) / 2);
            } else if (pan && s > 1) {
                tx = pan.tx + e.clientX - pan.x;
                ty = pan.ty + e.clientY - pan.y;
                clamp();
                apply();
            }
        });
        const up = e => {
            if (!pts.has(e.pointerId)) return;
            pts.delete(e.pointerId);
            if (pts.size === 1 && pinch) {
                // 두 손가락 중 하나를 뗌: 남은 손가락으로 이어서 옮기기
                const [a] = [...pts.values()];
                pinch = null;
                pan = { x: a.x, y: a.y, tx, ty };
                return;
            }
            if (pts.size) return;
            pinch = null;
            const wasPan = pan;
            pan = null;
            if (e.type === 'pointercancel' || !wasPan || multi) return;
            const dx = e.clientX - startX, dy = e.clientY - startY;
            if (!moved) {
                // 두 번 탭: 그 자리를 2.5배로, 확대해 있으면 원래대로
                const now = Date.now();
                if (lastTap && now - lastTap.t < 320 && Math.hypot(e.clientX - lastTap.x, e.clientY - lastTap.y) < 40) {
                    lastTap = null;
                    clearTimeout(tapTimer);
                    zoomAt(s > 1.05 ? 1 : 2.5, e.clientX, e.clientY);
                } else {
                    lastTap = { t: now, x: e.clientX, y: e.clientY };
                    const x = e.clientX, y = e.clientY;
                    clearTimeout(tapTimer);
                    tapTimer = setTimeout(() => { lastTap = null; if (s === 1) onTapOutside(x, y); }, 320);
                }
                return;
            }
            if (s === 1 && Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) && opts.canSwipe && opts.canSwipe()) opts.onSwipe(dx < 0 ? 1 : -1);
        };
        box.addEventListener('pointerup', up);
        box.addEventListener('pointercancel', up);
        box.addEventListener('wheel', e => {
            if (box.hidden) return;
            e.preventDefault();
            zoomAt(s * Math.exp(-e.deltaY * 0.0015), e.clientX, e.clientY);
        }, { passive: false });
        // 창 크기가 바뀌면 (휴대폰 돌리기) 원래 크기로
        window.addEventListener('resize', () => { if (!box.hidden) { s = 1; tx = ty = 0; apply(); } });

        return {
            // 새 사진을 띄울 때: 원래 크기로, origUrl은 확대하면 띄울 원본 (없으면 null)
            reset(origUrl) {
                serial++;
                s = 1; tx = ty = 0;
                pts.clear(); pinch = pan = lastTap = null;
                clearTimeout(tapTimer);
                orig = origUrl || null;
                apply();
            },
            zoomed: () => s > 1.05,
        };
    }

    window.PhotoKit = { group, make, upload, download, zoomer, ORIG_MAX };
})();
