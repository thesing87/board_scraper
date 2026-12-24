// 동영상 재생 화면의 부품 (videos.js가 씀): 자막 그리기, 손동작, 받는 중·끊김, 장면 그림
'use strict';

window.VideoKit = (function () {
    const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
    const read = (key, fallback) => { try { const v = JSON.parse(localStorage.getItem(key)); return v ?? fallback; } catch (e) { return fallback; } };
    const write = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* 저장 불가 */ } };

    // 영상이 실제로 그려지는 자리 (위아래·양옆 검은 띠를 뺀 크기, 재생 칸 기준)
    function pictureRect(video) {
        const w = video.clientWidth, h = video.clientHeight;
        const vw = video.videoWidth || 16, vh = video.videoHeight || 9;
        const scale = Math.min(w / vw, h / vh) || 0;
        const pw = vw * scale, ph = vh * scale;
        return { top: (h - ph) / 2, bottom: (h - ph) / 2, width: pw, height: ph };
    }

    // ==========================================
    // 자막: 브라우저가 자막 파일을 읽게만 하고(track.mode = 'hidden') 글자는 직접 그림.
    // 크기·자리·배경은 이 기기에 저장, 시간 맞추기는 영상마다 저장
    // ==========================================
    const SUBS_KEY = 'videos_subs', SYNC_KEY = 'videos_subs_sync';
    const SYNC_STEP = 0.5, SYNC_MAX = 60, SYNC_KEEP = 200;
    const SIZES = { s: 0.8, m: 1, l: 1.28, xl: 1.6 };

    function createSubs(video, box) {
        const opts = Object.assign({ on: true, size: 'm', pos: 'low', bg: 'half' }, read(SUBS_KEY, {}));
        if (!SIZES[opts.size]) opts.size = 'm';
        let track = null, path = '', shift = 0, original = null;

        const save = () => write(SUBS_KEY, opts);
        const cueList = () => (track && track.track && track.track.cues) ? Array.from(track.track.cues) : [];

        function applyShift() {
            const cues = cueList();
            if (!cues.length) return;
            if (!original) original = cues.map(c => [c, c.startTime, c.endTime]);
            original.forEach(([c, a, b]) => { c.startTime = Math.max(0, a + shift); c.endTime = Math.max(0.01, b + shift); });
        }
        function draw() {
            box.replaceChildren();
            if (!track || !opts.on) return;
            const active = track.track.activeCues ? Array.from(track.track.activeCues) : [];
            active.forEach((cue, i) => {
                if (i) box.append('\n');
                const span = document.createElement('span');
                span.append(cue.getCueAsHTML ? cue.getCueAsHTML() : cue.text);
                box.append(span);
            });
        }
        // 영상 그림 안에, 조작 줄이 떠 있으면 그 위로. bars: {top, bottom} 조작 줄이 가리는 높이
        function place(bars) {
            const pic = pictureRect(video);
            const base = clamp(pic.height * 0.052, 14.5, 44);
            box.style.fontSize = `${(base * SIZES[opts.size]).toFixed(1)}px`;
            box.dataset.bg = opts.bg;
            if (opts.pos === 'top') {
                box.style.bottom = 'auto';
                box.style.top = `${Math.round(Math.max(pic.top + pic.height * 0.04, bars.top))}px`;
            } else {
                box.style.top = 'auto';
                box.style.bottom = `${Math.round(Math.max(pic.bottom + pic.height * (opts.pos === 'mid' ? 0.16 : 0.04), bars.bottom))}px`;
            }
        }
        return {
            opts, draw, place,
            get has() { return !!track; },
            get shift() { return shift; },
            // 영상을 열 때: 자막이 있으면 url, 없으면 null
            load(url, videoPath) {
                video.querySelectorAll('track').forEach(t => t.remove());
                track = null; original = null; path = videoPath;
                shift = Number(read(SYNC_KEY, {})[path]) || 0;
                box.replaceChildren();
                if (!url) return;
                track = document.createElement('track');
                track.kind = 'subtitles';
                track.label = '한국어';
                track.srclang = 'ko';
                track.src = url;
                video.append(track);
                const mine = track;
                track.track.mode = 'hidden';
                track.addEventListener('load', () => { if (track === mine) { applyShift(); draw(); } });
                track.track.addEventListener('cuechange', () => { if (track === mine) draw(); });
            },
            set(key, value) { opts[key] = value; save(); draw(); },
            nudge(dir) {
                shift = dir ? clamp(Math.round((shift + dir * SYNC_STEP) * 10) / 10, -SYNC_MAX, SYNC_MAX) : 0;
                const all = read(SYNC_KEY, {});
                delete all[path];
                if (shift) all[path] = shift;
                const keys = Object.keys(all);
                keys.slice(0, Math.max(0, keys.length - SYNC_KEEP)).forEach(k => delete all[k]);
                write(SYNC_KEY, all);
                applyShift();
                draw();
            },
            // 아이폰 전체화면은 자기 재생기로 열려 직접 그린 자막이 안 보임 → 그동안만 기본 자막으로
            native(on) { if (track) track.track.mode = on && opts.on ? 'showing' : 'hidden'; },
        };
    }

    // ==========================================
    // 손동작 (마우스는 videos.js가 따로): 한 번 = 조작 줄 보이기·숨기기, 왼쪽·오른쪽 두 번 = 건너뛰기(계속 두드리면 쌓임),
    // 가운데 두 번 = 전체화면, 꾹 = 누르는 동안 빠르게
    // ==========================================
    const DOUBLE_MS = 280, BURST_MS = 750, HOLD_MS = 450, MOVE_PX = 14;

    function createGestures(stage, on) {
        let touch = null, holdTimer = null, singleTimer = null, last = null, burst = null;
        const zoneOf = x => { const r = stage.getBoundingClientRect(); const k = (x - r.left) / (r.width || 1); return k < 0.36 ? -1 : k > 0.64 ? 1 : 0; };

        function endHold() {
            clearTimeout(holdTimer);
            if (touch && touch.holding) on.hold(false);
        }
        function tap(zone) {
            const now = performance.now();
            if (burst && burst.zone === zone && now - burst.at < BURST_MS) {
                burst.at = now; burst.count++;
                on.skip(zone, burst.count);
                return;
            }
            burst = null;
            if (last && last.zone === zone && now - last.at < DOUBLE_MS) {
                clearTimeout(singleTimer);
                last = null;
                if (zone) { burst = { zone, at: now, count: 1 }; on.skip(zone, 1); } else on.center();
                return;
            }
            last = { zone, at: now };
            clearTimeout(singleTimer);
            singleTimer = setTimeout(on.single, DOUBLE_MS);
        }
        stage.addEventListener('pointerdown', e => {
            if (e.pointerType === 'mouse' || !on.accepts(e.target)) return;
            if (touch) { endHold(); touch.spoiled = true; return; }     // 두 손가락
            touch = { id: e.pointerId, x: e.clientX, y: e.clientY, holding: false, spoiled: false };
            holdTimer = setTimeout(() => { if (touch && !touch.spoiled && on.hold(true)) touch.holding = true; }, HOLD_MS);
        });
        window.addEventListener('pointermove', e => {
            if (!touch || e.pointerId !== touch.id || touch.holding) return;
            if (Math.hypot(e.clientX - touch.x, e.clientY - touch.y) > MOVE_PX) { touch.spoiled = true; clearTimeout(holdTimer); }
        });
        window.addEventListener('pointerup', e => {
            if (!touch || e.pointerId !== touch.id) return;
            endHold();
            const done = touch;
            touch = null;
            if (!done.holding && !done.spoiled) tap(zoneOf(done.x));
        });
        window.addEventListener('pointercancel', e => { if (touch && e.pointerId === touch.id) { endHold(); touch = null; } });
        // 꾹 누르면 뜨는 브라우저 메뉴를 막음 (마우스 오른쪽 단추는 그대로)
        stage.addEventListener('contextmenu', e => { if (touch || e.pointerType === 'touch') e.preventDefault(); });
        return { reset() { clearTimeout(singleTimer); endHold(); touch = last = burst = null; } };
    }

    // ==========================================
    // 받는 중·끊김: 멈춰서 기다리면 도는 표시, 오래 걸리면 까닭, 연결이 끊겼으면 다시 이어질 때까지 물어보다가 보던 곳부터
    // on.active() 재생하려는 중인지, on.probe() 서버에 닿는지(true·false), on.reload() 보던 곳부터 다시 받기, on.giveUp() 자꾸 실패함
    // ==========================================
    const SHOW_AFTER = 350, SLOW_AFTER = 6000, STUCK_AFTER = 9000, PROBE_EVERY = 4000, TICK = 250, GIVE_UP = 8, SETTLED = 5000;

    function createWaiting(video, box, text, on) {
        let timer = null, since = 0, lastData = 0, lastProbe = 0, probing = false, lost = false, run = 0, fails = 0, calmAt = 0;

        function show(message) {
            box.hidden = false;
            if (text.textContent !== message) text.textContent = message;
        }
        function clear() { since = 0; lost = false; box.hidden = true; }

        async function probe() {
            if (probing) return;
            probing = true;
            lastProbe = performance.now();
            const mine = run;
            const ok = await on.probe();
            probing = false;
            if (mine !== run) return;
            if (ok) { lost = false; lastData = performance.now(); on.reload(); } else lost = true;
        }
        function tick() {
            const now = performance.now();
            const busy = on.active() && (lost || !!video.error || (video.readyState < 3 && (!video.paused || video.seeking)));
            if (!busy) {
                if (since) { clear(); calmAt = now; }
                if (fails && now - calmAt > SETTLED) fails = 0;
                return;
            }
            if (!since) { since = now; lastData = Math.max(lastData, now); }
            if (now - since < SHOW_AFTER) return;
            const offline = lost || !navigator.onLine;
            show(offline ? '인터넷이 끊겼어요. 이어지면 보던 곳부터 저절로 재생해요' : now - since > SLOW_AFTER ? '인터넷이 느려요. 받는 중이에요' : '');
            if ((offline || video.error || now - lastData > STUCK_AFTER) && now - lastProbe > PROBE_EVERY) probe();
        }
        video.addEventListener('progress', () => { lastData = performance.now(); });
        window.addEventListener('online', () => { if (since) lastProbe = 0; });
        return {
            start() { run++; clear(); lastData = performance.now(); lastProbe = 0; probing = false; clearInterval(timer); timer = setInterval(tick, TICK); },
            stop() { run++; clearInterval(timer); clear(); },
            // 재생기가 오류를 냄 (연결 문제로 보일 때 videos.js가 부름)
            // 서버에는 닿는데 자꾸 다시 끊기면 조금씩 더 기다렸다가, 그래도 안 되면 그만둠
            lost() {
                if (++fails > GIVE_UP) { fails = 0; on.giveUp(); return; }
                const now = performance.now();
                lost = true;
                if (!since) since = now - SHOW_AFTER;
                lastProbe = now - PROBE_EVERY + Math.min(PROBE_EVERY, (fails - 1) * 800);
                tick();
            },
        };
    }

    // ==========================================
    // 장면 그림 (서버가 만들어 둔 장면판 한 장을 칸마다 잘라 보여 줌: video_scenes.py)
    // ==========================================
    const POLL_FAST = 3000, POLL_SLOW = 15000, FAST_POLLS = 60;

    function createScenes(api, onChange) {
        let path = '', data = null, timer = null, polls = 0;
        const enc = encodeURIComponent;

        async function check(ask) {
            clearTimeout(timer);
            const mine = path;
            let got = null;
            try { got = await api(`/api/videos/scenes?p=${enc(mine)}${ask ? '&want=1' : ''}`); } catch (e) { /* 잠깐 끊김: 다시 */ }
            if (mine !== path) return;
            if (got) { data = got; onChange(); }
            if (got && got.state === 'ready') { new Image().src = sheet(); return; }
            if (got && !['waiting', 'making'].includes(got.state)) return;
            polls++;
            timer = setTimeout(() => check(false), polls < FAST_POLLS ? POLL_FAST : POLL_SLOW);
        }
        const sheet = () => `/api/videos/scene-sheet?p=${enc(path)}&k=${data.tag}`;
        return {
            get data() { return data; },
            get ready() { return !!data && data.state === 'ready'; },
            open(p) { clearTimeout(timer); path = p; data = null; polls = 0; check(false); },
            close() { clearTimeout(timer); path = ''; data = null; },
            // 아직 없으면 만들어 달라고 함
            ask() { if (path && data && data.state === 'none') check(true); },
            at(sec) { return clamp(Math.round(sec / data.step), 0, data.count - 1); },
            time(i) { return i * data.step; },
            // el을 i번째 장면으로 칠함 (크기는 el의 너비를 따라감)
            paint(el, i) {
                const rows = Math.ceil(data.count / data.cols), col = i % data.cols, row = Math.floor(i / data.cols);
                el.style.aspectRatio = `${data.w} / ${data.h}`;
                el.style.backgroundImage = `url("${sheet()}")`;
                el.style.backgroundSize = `${data.cols * 100}% ${rows * 100}%`;
                el.style.backgroundPosition = `${data.cols > 1 ? col / (data.cols - 1) * 100 : 0}% ${rows > 1 ? row / (rows - 1) * 100 : 0}%`;
            },
        };
    }

    return { createSubs, createGestures, createWaiting, createScenes, pictureRect, clamp };
})();
