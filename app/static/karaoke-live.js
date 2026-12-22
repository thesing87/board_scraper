// 노래 · 음정 연습 (녹음 없이 마이크로 지금 부르는 음을 실시간으로)
// - 계산(LivePitch)은 karaoke_pitch.py의 배음 합치기를 실시간용으로 옮긴 것: 16kHz 0.128초 창을 0.05초마다
//   FFT → 세기 제곱근 · 200Hz 아래(반주 베이스) 줄임 → 솔2~도6 후보(반음당 10칸)마다 1~8배 배음 합(반 배음 자리는 뺌)
//   → 봉우리 6개 중 '세기 − 바로 앞 음에서 뛴 만큼 벌점'이 가장 큰 것 (녹음 전체 비터비 대신 한 칸씩)
//     뒤를 못 보므로 벌점은 작게(반음 2개까지), 쉬고 나면 앞 음을 잊고, 벌점 없이 가장 센 음이 0.15초 넘게 다르면 그쪽으로
//     (안 그러면 쉼 없이 라3→미4→라3으로 갈 때 라3의 배음 자리인 미4에 붙잡혔음)
//   · 아래 음 확인(1.69부터): 봉우리마다 한 옥타브 아래(f/2)·옥타브+5도 아래(f/3) 음의 '새 배음 자리'(그 봉우리의 배음이 아닌 곳,
//     f/2면 홀수 배, f/3이면 3의 배수가 아닌 배, 2.5kHz 아래) 중 60% 이상에서 바로 옆 반 칸 사이 자리보다 SUB_TH배 넘게 센 소리가 있고
//     아래 음의 배음 합도 SUB_SAL배 넘으면 아래 음으로 바꿈 (세기는 원래 봉우리 것). 자리마다 세는 것은 음이 바뀌는 순간 두 음이 겹친 칸
//     (라3+미4는 라2의 배음처럼 보임)을 아래 음으로 읽지 않으려고 — 센 자리 몇 개만으로는 안 바꿈. 배음을 8개까지만 세니 2~3kHz가 센 목소리(휴대폰 마이크·노래 소리)에서는
//     배음이 더 높이까지 닿는 한 옥타브 위(도3 → 도4)나 옥타브+5도 위가 이겼음. 맨 아래 솔2도 이걸로 잡힘 (끝 칸은 봉우리가 못 됨)
//   · 목소리 있음: 배음 합을 그 칸 소리 전체 세기로 나눈 '또렷함'으로 (소리 크기와 무관하게, 시작은 높게·유지는 낮게)
//   · 이어서 두 칸(0.1초) 안 되는 음은 안 보여 주고, 5칸 가운데값으로 튐을 누름
//   · 방 소음 문턱(음정 연습만, LivePitch({ gate: true })): 목소리로 안 읽은 칸의 소리 크기로 방의 바탕 소리를 계속 재고
//     그보다 8dB(이어 부를 때는 5dB) 넘게 큰 소리만 음으로 읽음 → 멀리서 나는 TV·다른 사람 목소리·악기·기계 소리는 또렷해도 안 읽음
//     바탕 소리는 작아지면 빨리, 커지면 천천히(1초쯤) 따라가고, 목소리로 읽는 칸에서는 음이 미끄러질 때만(말소리처럼) 조금씩 오름
//     (길게 끄는 음은 안 끊기고, 도중에 켠 TV·말소리는 몇 초 뒤엔 바탕 소리가 됨). 처음 0.3초는 재기만 함.
//     문턱은 -26dB를 안 넘음(아주 시끄러워도 가까이서 크게 부르면 읽힘). 녹음 중 지금 음(앱의 KaraokePcm)은 문턱 없음
// - 화면(#practice): 지금 내 음(음 이름·센트·최근 10초 선) / 목표 음 맞추기(건반에서 고른 음과 비교, 낸 시간·맞은 비율·흔들림)
//   · 최고음(두 칸 모두): 이번 연습 최고(화면에 들어올 때마다 새로) · 내 최고 기록(localStorage karaokePrBest, 기기마다 따로, 지우기 단추)
//     0.3초 넘게 반음 하나 안에서 낸 음만 셈 (BestNote: 잠깐 튄 소리·목표 음 들려주는 소리는 안 셈). 그래프에 내 최고 기록 점선
//   · 목표 음 들려주는 소리: 그랜드 피아노 녹음 2초 (piano/, 못 받으면 전자음). 울리는 동안과 그 뒤 0.4초는 내 노래로 안 셈
//   마이크는 이 화면에 있는 동안만 (다른 화면·앱을 내리면 끔). 녹음·저장은 안 함
// - 앱(1.66부터)에서는 웹뷰 마이크 대신 앱의 마이크(LedgerApp.practiceStart/Read/Stop, 같은 계산의 자바 LivePitch):
//   웹뷰가 마이크를 열면 휴대폰이 통화 모드가 되어 블루투스 이어폰 소리가 먹먹해졌음
'use strict';

(function (root) {
    const RATE = 16000, HOP = 800, N = 2048, PAD = 8192;
    const LO = 43, HI = 84, RES = 10, HARM = 8, DECAY = 0.85, INTER = 0.5, LOWCUT = 200, PEAKS = 6;
    const JUMP = 0.35, JUMP_CAP = 2, STUCK = 3;
    const CLEAR_ON = 1.6, CLEAR_OFF = 1.25;   // 또렷함 시작·유지 기준 (시험: 목소리 12~20, 큰 잡음 섞인 목소리 2.7, 흰 잡음 0.8~1)
    const MIN_RMS = 0.003;                     // 이보다 작은 소리는 조용함 (-50dB)
    const MIN_RUN = 2;
    const SUB_STEPS = [120, 190], SUB_Q = 11, SUB_FMAX = 2500, SUB_TH = 2, SUB_SAL = 0.6;   // 아래 음 확인: 한 옥타브·옥타브+5도 아래(칸), 볼 배음 수·높이, 기준
    const GATE_ON = 8, GATE_OFF = 5, GATE_MAX = 0.05, FLOOR_START = 6;   // 방 소음 문턱: 바탕 소리보다 이만큼(dB) 커야 목소리 (시작·유지)
    const FLOOR_DOWN = 0.08, FLOOR_UP = 0.04, FLOOR_VOICED = 0.15, GLIDE = 0.6;   // 0.05초마다 바탕 소리를 따라가는 몫 (목소리 칸: 음이 최근 0.3초 평균에서 GLIDE 반음 넘게 벗어날 때만 dB로 이만큼까지, 비브라토는 안 벗어남)

    // 크기 PAD의 복소 FFT (제자리, 비트 뒤집기 + 나비)
    function makeFFT(n) {
        const lev = Math.log2(n), rev = new Uint32Array(n), cos = new Float64Array(n / 2), sin = new Float64Array(n / 2);
        for (let i = 0; i < n; i++) { let r = 0; for (let b = 0; b < lev; b++) r |= ((i >> b) & 1) << (lev - 1 - b); rev[i] = r; }
        for (let i = 0; i < n / 2; i++) { cos[i] = Math.cos(2 * Math.PI * i / n); sin[i] = -Math.sin(2 * Math.PI * i / n); }
        return (re, im) => {
            for (let i = 0; i < n; i++) { const j = rev[i]; if (j > i) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
            for (let size = 2; size <= n; size <<= 1) {
                const half = size >> 1, step = n / size;
                for (let i = 0; i < n; i += size) {
                    for (let j = 0, k = 0; j < half; j++, k += step) {
                        const a = i + j, b = a + half;
                        const tr = re[b] * cos[k] - im[b] * sin[k], ti = re[b] * sin[k] + im[b] * cos[k];
                        re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
                    }
                }
            }
        };
    }

    function LivePitch(opt) {
        const gate = !!(opt && opt.gate);
        const G = (HI - LO) * RES + 1;
        const grid = new Float64Array(G), f0 = new Float64Array(G);
        for (let i = 0; i < G; i++) { grid[i] = LO + i / RES; f0[i] = 440 * Math.pow(2, (grid[i] - 69) / 12); }
        const perBin = RATE / PAD, nb = PAD / 2 + 1, top = nb - 2;
        const weight = new Float64Array(nb);
        for (let b = 0; b < nb; b++) { const f = b * perBin; weight[b] = f < 5000 ? Math.min(1, Math.max(0, (f - LOWCUT / 2) / (LOWCUT / 2))) : 0; }
        const harm = [];
        for (let h = 1; h <= HARM; h++) {
            const b = new Int32Array(G), bi = new Int32Array(G);
            for (let i = 0; i < G; i++) { b[i] = Math.floor(f0[i] * h / perBin); bi[i] = Math.floor(f0[i] * (h - 0.5) / perBin); }
            harm.push([b, bi]);
        }
        let wsum = 0; for (let h = 0; h < HARM; h++) wsum += Math.pow(DECAY, h);
        const win = new Float64Array(N);
        for (let i = 0; i < N; i++) win[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (N - 1));
        const fft = makeFFT(PAD), re = new Float64Array(PAD), im = new Float64Array(PAD), mag = new Float64Array(nb), sal = new Float64Array(G);
        let prev = NaN, on = false, run = 0, stuck = 0;
        const recent = [];   // 가운데값용 최근 음
        let floorDb = NaN, nFloor = 0;   // 방의 바탕 소리 (dB, 문턱을 쓸 때만)
        const raws = [];   // 최근 음 (문턱용, 쉬면 비움)
        // 아래 음 확인: 봉우리 i의 한 옥타브 아래·옥타브+5도 아래 음의 새 배음 자리에 뚜렷한 소리가 있으면 그 음 (없으면 i)
        function lower(i) {
            for (let s = 0; s < SUB_STEPS.length; s++) {
                const j = i - SUB_STEPS[s];
                if (j < 0) continue;
                const fl = f0[j], div = s + 2;
                let hit = 0, cnt = 0;
                for (let q = 1; q <= SUB_Q && q * fl < SUB_FMAX; q++) {
                    if (q % div === 0) continue;
                    const b = Math.floor(q * fl / perBin), bh = Math.floor((q + 0.5) * fl / perBin);
                    cnt++;
                    if (Math.max(mag[b], mag[b + 1]) > SUB_TH * Math.max(mag[bh], mag[bh + 1])) hit++;
                }
                if (cnt && hit * 5 >= cnt * 3 && sal[j] > SUB_SAL * sal[i]) return j;   // 60% 이상
            }
            return i;
        }
        function room(db, voiced, moved) {
            if (floorDb !== floorDb) floorDb = db;
            if (nFloor < FLOOR_START) floorDb += 0.5 * (db - floorDb);
            else if (voiced) { if (moved) floorDb += Math.max(0, Math.min(FLOOR_VOICED, db - floorDb)); }
            else floorDb += (db < floorDb ? FLOOR_DOWN : FLOOR_UP) * (db - floorDb);
            nFloor++;
        }

        // x: 최근 N개 표본(16kHz, -1~1) → {m: 음(MIDI, 소수) 또는 NaN, clear, rms}
        function frame(x) {
            let ss = 0;
            for (let i = 0; i < N; i++) ss += x[i] * x[i];
            const rms = Math.sqrt(ss / N), db = 20 * Math.log10(Math.max(rms, 1e-6));
            if (gate) {
                const need = nFloor < FLOOR_START ? Infinity : Math.min(GATE_MAX, Math.pow(10, (floorDb + (on ? GATE_OFF : GATE_ON)) / 20));
                if (!(rms >= need)) { room(db, false); raws.length = 0; return rest(rms, 0); }
            }
            if (!(rms >= MIN_RMS)) return rest(rms, 0);
            re.fill(0); im.fill(0);
            for (let i = 0; i < N; i++) re[i] = x[i] * win[i];
            fft(re, im);
            let band = 0, bandN = 0;
            for (let b = 0; b < nb; b++) {
                mag[b] = Math.sqrt(Math.hypot(re[b], im[b])) * weight[b];
                if (weight[b] > 0) { band += mag[b]; bandN++; }
            }
            band /= bandN;
            sal.fill(0);
            for (let h = 0; h < HARM; h++) {
                const [b, bi] = harm[h], d = Math.pow(DECAY, h);
                for (let i = 0; i < G; i++) {
                    const k = b[i];
                    if (k >= top) continue;
                    const ki = bi[i];
                    sal[i] += d * (Math.max(mag[k], mag[k + 1]) - INTER * Math.max(mag[ki], mag[ki + 1]));
                }
            }
            // 봉우리 PEAKS개 → 앞 음에서 뛴 만큼 벌점
            const peaks = [];
            for (let i = 1; i < G - 1; i++) {
                if (sal[i] >= sal[i - 1] && sal[i] >= sal[i + 1] && sal[i] > 0) {
                    if (peaks.length < PEAKS) peaks.push(i);
                    else { let w = 0; for (let j = 1; j < PEAKS; j++) if (sal[peaks[j]] < sal[peaks[w]]) w = j; if (sal[i] > sal[peaks[w]]) peaks[w] = i; }
                }
            }
            if (!peaks.length) { if (gate) room(db, false); raws.length = 0; return rest(rms, 0); }
            const val = peaks.map(i => sal[i]);   // 세기는 원래 봉우리 것 (아래 음으로 바꿔도)
            for (let p = 0; p < peaks.length; p++) peaks[p] = lower(peaks[p]);
            let bp = 0, bestScore = -Infinity, tp = 0;
            for (let p = 0; p < peaks.length; p++) {
                if (val[p] > val[tp]) tp = p;
                const s = Math.log(Math.max(val[p], 1e-3)) - (prev === prev ? JUMP * Math.min(Math.abs(grid[peaks[p]] - prev), JUMP_CAP) : 0);
                if (s > bestScore) { bestScore = s; bp = p; }
            }
            if (peaks[bp] !== peaks[tp] && Math.abs(grid[peaks[bp]] - grid[peaks[tp]]) > 0.5) { if (++stuck >= STUCK) { bp = tp; stuck = 0; recent.length = 0; } }
            else stuck = 0;
            const best = peaks[bp];
            const clear = band > 0 ? val[bp] / (band * wsum) : 0;
            on = clear >= (on ? CLEAR_OFF : CLEAR_ON);
            if (!on) { if (gate) room(db, false); raws.length = 0; return rest(rms, clear); }
            // 봉우리 꼭대기를 포물선으로 (10센트 칸 사이)
            let m = grid[best];
            if (best > 0 && best < G - 1) {
                const a = sal[best - 1], c = sal[best + 1], d = a - 2 * sal[best] + c;
                if (d < 0) m += Math.max(-0.5, Math.min(0.5, 0.5 * (a - c) / d)) / RES;
            }
            if (gate) {
                const avg = raws.length ? raws.reduce((p, q) => p + q, 0) / raws.length : NaN;
                room(db, true, !(Math.abs(m - avg) <= GLIDE));
                raws.push(m); if (raws.length > 6) raws.shift();
            }
            prev = m; run++;
            recent.push(m); if (recent.length > 5) recent.shift();
            if (run < MIN_RUN) return { m: NaN, clear, rms };
            const sorted = recent.slice().sort((p, q) => p - q);
            return { m: sorted[sorted.length >> 1], raw: m, clear, rms };
        }
        function rest(rms, clear) {
            on = false; run = 0; recent.length = 0; prev = NaN; stuck = 0;
            return { m: NaN, clear, rms };
        }
        return { frame, reset() { rest(0, 0); floorDb = NaN; nFloor = 0; raws.length = 0; } };
    }
    // 최고음으로 셀 음: 최근 HOLD칸(0.3초)이 모두 음이고 반음 하나 안에 있으면 그 가운데값(가장 가까운 음), 아니면 NaN
    const HOLD = 6;
    function BestNote() {
        const run = [];
        return {
            push(m) {
                if (!(m === m)) { run.length = 0; return NaN; }
                run.push(m); if (run.length > HOLD) run.shift();
                if (run.length < HOLD) return NaN;
                const s = run.slice().sort((a, b) => a - b);
                return s[HOLD - 1] - s[0] > 1 ? NaN : Math.round(s[HOLD >> 1]);
            },
            reset() { run.length = 0; }
        };
    }
    // ==========================================
    // 목표 음 들려주기: 그랜드 피아노 녹음 (piano/, 만든 사람·사용 조건은 그 폴더의 README.txt)
    // ==========================================
    // 단3도마다 하나씩 있는 녹음의 원래 조율(그 음에서 벗어난 센트). 사이 음은 가까운 녹음을 빠르거나 느리게 틀어서 냄
    const PIANO_CENTS = { 42: -4.4, 45: -3.3, 48: -4.7, 51: -2.2, 54: -3.1, 57: 0.7, 60: 0.2, 63: 1.9, 66: -2.2, 69: 2.4, 72: 6.1, 75: 3.4, 78: 5.5, 81: 7.7, 84: 9 };
    const TONE_SEC = 2, TONE_FADE = 0.45, TONE_GUARD = 0.4;   // 울리는 길이(끝은 서서히 작게) · 끝난 뒤에도 이만큼은 내 노래로 안 셈 (방 울림·마이크 늦음)
    function pianoNote(m) {
        const key = Math.max(42, Math.min(84, Math.round(m / 3) * 3));
        return { key, rate: Math.pow(2, (m - key) / 12 - PIANO_CENTS[key] / 1200) };
    }
    // 녹음 하나 받아 풀기 (한 번 받은 것은 기억, 실패하면 다음에 다시). long: 노래 듣기의 기준음용 (길게 울리는 것, piano/long/)
    const piano = {};
    function loadPiano(key, long) {
        const url = `/piano/${long ? 'long/' : ''}${key}.mp3`;
        if (!piano[url]) {
            const OAC = window.OfflineAudioContext || window.webkitOfflineAudioContext;
            piano[url] = fetch(url)
                .then(r => { if (!r.ok) throw new Error(r.status); return r.arrayBuffer(); })
                .then(b => new Promise((ok, no) => new OAC(1, 1, 44100).decodeAudioData(b, ok, no)));
            piano[url].catch(() => { delete piano[url]; });
        }
        return piano[url];
    }

    const api = { LivePitch, BestNote, pianoNote, loadPiano, TONE_SEC, TONE_GUARD, RATE, HOP, N, LO, HI };
    if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }
    root.KaraokeLive = api;
    if (typeof document === 'undefined' || !document.getElementById('prac-view')) return;

    // ==========================================
    // 연습 화면 (karaoke.js가 #practice 주소일 때 open, 다른 화면으로 가면 close)
    // ==========================================
    const $ = id => document.getElementById(id);
    const PN = ['도', '도#', '레', '레#', '미', '파', '파#', '솔', '솔#', '라', '라#', '시'];
    const BLACK = [1, 3, 6, 8, 10];
    const noteName = m => PN[((m % 12) + 12) % 12] + (Math.floor(m / 12) - 1);
    const hz = m => 440 * Math.pow(2, (m - 69) / 12);
    const OK = 15;                 // 정확: ±15센트 (듣기 화면의 지금 음과 같게)
    const SPAN = 200;              // 그래프 칸 (10초)
    const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { /* 저장 불가 */ } return null; };
    const pr = {
        open: false, mode: store('karaokePrMode') === 'target' ? 'target' : 'free',
        target: Math.min(HI, Math.max(LO, +store('karaokePrTarget') || 57)),
        ctx: null, toneCtx: null, tone: null, toneSeq: 0, stream: null, an: null, buf: null, native: false, waitPerm: false, lastTry: 0, x16: new Float32Array(N), timer: null, starting: false,
        tracker: LivePitch({ gate: true }), hist: new Float32Array(SPAN).fill(NaN), lo: 55, hi: 72,
        sung: 0, hit: 0, wob: [], toneUntil: 0, ui: '',
        bestT: BestNote(), best: NaN, rec: loadRec(), recOpen: NaN, newRec: false, bestUi: ''
    };
    // 내 최고 기록 {m: 음(MIDI 정수), at: 언제(ms)}
    function loadRec() {
        try { const o = JSON.parse(store('karaokePrBest')); if (o && o.m >= LO - 1 && o.m <= HI + 1) return { m: Math.round(o.m), at: +o.at || 0 }; } catch (e) { /* 없음 */ }
        return null;
    }

    function msg(t) { $('pr-msg').textContent = t || ''; }
    const app = () => window.LedgerApp && window.LedgerApp.practiceStart ? window.LedgerApp : null;
    // 앱의 마이크 켜기: ok 켜짐 · perm 권한 묻는 중 · later 앱이 뒤에 있음 (tick이 다시) · 그 밖은 못 켠 까닭
    function nativeTry() {
        pr.lastTry = performance.now();
        const r = app().practiceStart();
        if (r === 'perm') pr.waitPerm = true;
        else if (r !== 'ok' && r !== 'later') { nativeOff(); msg(r || '마이크를 켜지 못했어요'); showGo(true); }
    }
    function nativeOff() {
        if (!pr.native) return;
        clearInterval(pr.timer); pr.timer = null;
        pr.native = false; pr.waitPerm = false;
        try { app().practiceStop(); } catch (e) { /* 앱 없음 */ }
    }
    async function start() {
        if (pr.stream || pr.starting || pr.native) return;
        if (app()) {
            msg(''); showGo(false);
            pr.native = true; pr.waitPerm = false;
            pr.tracker.reset();
            pr.timer = setInterval(tick, 50);
            nativeTry();
            return;
        }
        const md = navigator.mediaDevices;
        if (!md || !md.getUserMedia) { msg('이 주소에서는 마이크를 쓸 수 없어요 (https 주소로 열어 주세요)'); showGo(true); return; }
        pr.starting = true; msg('');
        try {
            const stream = await md.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 } });
            if (!pr.open) { stream.getTracks().forEach(t => t.stop()); return; }
            pr.stream = stream;
            const ctx = audioCtx();
            if (ctx.state !== 'running') await ctx.resume().catch(() => {});
            const src = ctx.createMediaStreamSource(stream), an = ctx.createAnalyser(), mute = ctx.createGain();
            // 16kHz로 못 연 기기는 표본을 직접 줄임 (그만큼 긴 창을 읽음)
            let size = 32; while (size < N * ctx.sampleRate / RATE) size *= 2;
            an.fftSize = Math.min(32768, size);
            mute.gain.value = 0;
            src.connect(an); an.connect(mute); mute.connect(ctx.destination);   // 끝까지 이어야 계산이 도는 브라우저가 있음 (소리는 0)
            pr.an = an; pr.src = src; pr.mute = mute; pr.buf = new Float32Array(an.fftSize);
            pr.tracker.reset();
            pr.timer = setInterval(tick, 50);
            showGo(ctx.state !== 'running');
        } catch (e) {
            const name = e && e.name;
            const inApp = !!(window.LedgerApp && window.LedgerApp.karaokeState);
            msg(name === 'NotAllowedError' || name === 'SecurityError'
                ? (inApp ? '마이크를 쓰게 허락해 주세요 (안 되면 앱을 새 버전으로 바꿔 주세요)' : '브라우저에서 이 사이트의 마이크를 허락해 주세요')
                : name === 'NotFoundError' ? '마이크를 찾지 못했어요' : name === 'NotReadableError' ? '다른 앱이 마이크를 쓰고 있어요' : '마이크를 켜지 못했어요');
            showGo(true);
        } finally { pr.starting = false; }
    }
    function audioCtx() {
        if (pr.ctx && pr.ctx.state !== 'closed') return pr.ctx;
        const AC = window.AudioContext || window.webkitAudioContext;
        try { pr.ctx = new AC({ sampleRate: RATE }); } catch (e) { pr.ctx = new AC(); }
        return pr.ctx;
    }
    function stop() {
        nativeOff();
        clearInterval(pr.timer); pr.timer = null;
        if (pr.stream) pr.stream.getTracks().forEach(t => t.stop());
        try { if (pr.src) pr.src.disconnect(); if (pr.an) pr.an.disconnect(); if (pr.mute) pr.mute.disconnect(); } catch (e) { /* 이미 끊김 */ }
        pr.stream = pr.an = pr.src = pr.mute = null;
        if (pr.ctx) { pr.ctx.close().catch(() => {}); pr.ctx = null; }
        pr.toneSeq++; pr.tone = null;
        if (pr.toneCtx) { pr.toneCtx.close().catch(() => {}); pr.toneCtx = null; }
    }
    function showGo(on) { $('pr-go-wrap').hidden = !on; }

    // 최근 표본 → 16kHz N개
    function read16() {
        const an = pr.an, b = pr.buf, sr = pr.ctx.sampleRate;
        an.getFloatTimeDomainData(b);
        if (sr === RATE) return b.subarray(b.length - N);
        const r = sr / RATE, x = pr.x16, end = b.length - 1, w = Math.max(1, Math.round(r));
        for (let i = 0; i < N; i++) {
            const p = end - (N - 1 - i) * r, k = Math.floor(p);
            let s = 0, c = 0;
            for (let j = k - w + 1; j <= k; j++) if (j >= 0) { s += b[j]; c++; }   // 줄이기 전에 고르게 (겹침 소리 줄임)
            x[i] = c ? s / c : 0;
        }
        return x;
    }
    function tick() {
        if (pr.native) return tickNative();
        if (!pr.an) return;
        if (pr.ctx.state !== 'running') { showGo(true); return; }
        const m = pr.tracker.frame(read16()).m;
        push(m);
        render(m);
        renderBest();
        draw();
    }
    // 앱의 마이크: 지난번 뒤로 계산한 음들을 가져옴 (0.05초마다 하나)
    function tickNative() {
        let o;
        try { o = JSON.parse(app().practiceRead()); } catch (e) { o = {}; }
        if (!o.on) {
            if (o.error) { nativeOff(); msg(o.error); showGo(true); }
            else if (!pr.waitPerm && performance.now() - pr.lastTry > 1000) nativeTry();   // 앱을 내렸다 돌아옴: 다시 켬
            return;
        }
        pr.waitPerm = false;
        const notes = (o.notes || []).map(v => v == null ? NaN : v);
        if (!notes.length) return;
        for (const m of notes) push(m);
        render(notes[notes.length - 1]);
        renderBest();
        draw();
    }
    function push(m) {
        pr.hist.copyWithin(0, 1); pr.hist[SPAN - 1] = m;
        if (performance.now() > pr.toneUntil) { const b = pr.bestT.push(m); if (b === b) noteBest(b); } else pr.bestT.reset();
        if (pr.mode === 'target' && m === m && performance.now() > pr.toneUntil) {
            const d = (m - pr.target) * 100;
            pr.sung++; if (Math.abs(d) <= OK) pr.hit++;
            // 흔들림은 한 음을 끄는 동안만 (반음 0.6개 넘게 옮기면 새로)
            if (pr.wob.length && Math.abs(d - pr.wob[pr.wob.length - 1]) > 60) pr.wob = [];
            pr.wob.push(d); if (pr.wob.length > 30) pr.wob.shift();
        }
    }

    // 지금 음 · 센트 막대 · 맞춤 기록
    function render(m) {
        let n = '–', h = '', v = '', cls = 'rest', dot = null;
        if (m === m) {
            const near = Math.round(m);
            n = noteName(near); h = `${Math.round(hz(m))}Hz`;
            const d = pr.mode === 'target' ? (m - pr.target) * 100 : (m - near) * 100, c = Math.round(d);
            cls = Math.abs(c) <= OK ? 'ok' : c > 0 ? 'hi' : 'lo';
            dot = Math.max(-50, Math.min(50, d));
            if (pr.mode === 'free') v = cls === 'ok' ? `정확 · ${c > 0 ? '+' : ''}${c}센트` : `${c > 0 ? '조금 높아요 · +' : '조금 낮아요 · '}${c}센트`;
            else if (Math.abs(c) <= OK) v = `정확 · ${c > 0 ? '+' : ''}${c}센트`;
            else if (Math.abs(c) < 50) v = `${c > 0 ? '조금 높아요 · +' : '조금 낮아요 · '}${c}센트`;
            else {
                const st = Math.round(Math.abs(d) / 100);
                v = `${st === 12 ? '한 옥타브' : st === 24 ? '두 옥타브' : `반음 ${st}개`} ${c > 0 ? '높아요' : '낮아요'}`;
            }
        } else v = pr.an || pr.native ? '소리를 내 보세요' : '';
        const score = pr.mode === 'target' ? [(pr.sung * 0.05).toFixed(1), pr.sung ? Math.round(pr.hit * 100 / pr.sung) : -1, wobble()] : [];
        const sig = [n, h, v, cls, dot == null ? '' : Math.round(dot), ...score].join('|');
        if (sig === pr.ui) return;
        pr.ui = sig;
        $('pr-n').textContent = n; $('pr-hz').textContent = h;
        $('pr-n').className = cls;
        $('pr-verdict').textContent = v; $('pr-verdict').className = 'pr-verdict ' + cls;
        $('pr-dot').hidden = dot == null;
        if (dot != null) { $('pr-dot').style.left = `${50 + dot}%`; $('pr-dot').className = 'dot ' + cls; }
        if (score.length) {
            $('pr-s-time').textContent = `${score[0]}초`;
            $('pr-s-in').textContent = score[1] < 0 ? '–' : `${score[1]}%`;
            $('pr-s-wob').textContent = score[2] == null ? '–' : `±${score[2]}`;
        }
    }
    // 최고음: 이번 연습보다 높으면 바꾸고, 내 최고 기록보다 높으면 기록도
    function noteBest(b) {
        if (pr.best === pr.best && b <= pr.best) return;
        pr.best = b;
        if (!pr.rec || b > pr.rec.m) {
            pr.newRec = pr.recOpen === pr.recOpen;   // 화면에 들어올 때 있던 기록을 넘음 (처음 재는 기록은 '새 기록' 아님)
            pr.rec = { m: b, at: Date.now() };
            store('karaokePrBest', JSON.stringify(pr.rec));
        }
    }
    const day = t => { const d = new Date(t); return `${d.getMonth() + 1}월 ${d.getDate()}일`; };
    function renderBest() {
        const r = pr.rec, sig = [pr.best, r ? r.m : '', r ? r.at : '', pr.newRec].join('|');
        if (sig === pr.bestUi) return;
        pr.bestUi = sig;
        $('pr-b-now').textContent = pr.best === pr.best ? noteName(pr.best) : '–';
        $('pr-b-rec').textContent = r ? noteName(r.m) : '–';
        $('pr-b-rec-sub').textContent = !r ? '내 최고 기록' : pr.newRec ? '내 최고 기록 · 새 기록!' : r.at ? `내 최고 기록 · ${day(r.at)}` : '내 최고 기록';
        $('pr-b-rec-box').classList.toggle('new', pr.newRec);
        $('pr-b-reset').hidden = !r;
    }
    function resetBest() { pr.best = NaN; pr.newRec = false; pr.recOpen = pr.rec ? pr.rec.m : NaN; pr.bestT.reset(); pr.bestUi = ''; renderBest(); }

    // 음이 바뀐 직후(0.5초 안 됨)는 마지막 값을 그대로 (숫자가 깜빡이지 않게)
    function wobble() {
        const w = pr.wob;
        if (w.length < 10) return pr.lastWob;
        const mean = w.reduce((a, b) => a + b, 0) / w.length;
        return (pr.lastWob = Math.round(Math.sqrt(w.reduce((a, b) => a + (b - mean) * (b - mean), 0) / w.length)));
    }

    // 그래프 색 (밝은 화면 · 어두운 화면, karaoke.js의 PCOL과 같은 색)
    const PRCOL = {
        light: { black: '#F1F2F5', octave: '#D9DCE1', scale: '#9CA3AF', band: 'rgba(21,128,61,.16)', line: '#1E40AF', best: '#B45309', ok: '#15803D', hi: '#DC2626', lo: '#2563EB' },
        dark: { black: '#1C2028', octave: '#363C47', scale: '#7C8492', band: 'rgba(47,168,102,.22)', line: '#93C5FD', best: '#F5B563', ok: '#2FA866', hi: '#F26060', lo: '#5B97FA' }
    };
    // 최근 10초 음정 선 (건반 줄 위에, 듣기 화면 그래프와 같은 모양)
    function draw() {
        const box = $('pr-box'), cv = $('pr-c');
        if (box.offsetParent === null) return;
        const W = box.clientWidth, H = box.clientHeight, dpr = window.devicePixelRatio || 1;
        if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
        const dark = document.documentElement.classList.contains('theme-dark'), col = PRCOL[dark ? 'dark' : 'light'];
        const c = cv.getContext('2d');
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
        c.clearRect(0, 0, W, H);
        // 보여 줄 음 범위: 목표 음이면 목표 둘레, 아니면 부른 음을 따라감 (밖으로 나갈 때만 옮김)
        let mn = Infinity, mx = -Infinity;
        for (const m of pr.hist) if (m === m) { mn = Math.min(mn, m); mx = Math.max(mx, m); }
        if (pr.mode === 'target') {
            mn = Math.min(mn, pr.target - 6); mx = Math.max(mx, pr.target + 6);
            pr.lo = Math.max(LO - 2, Math.floor(mn) - 1); pr.hi = Math.min(HI + 3, Math.ceil(mx) + 2);   // 위는 안내 글자 자리
        } else if (mn <= mx && (mn < pr.lo + 1 || mx > pr.hi - 1 || pr.hi - pr.lo > Math.max(14, mx - mn + 8))) {
            const span = Math.max(14, Math.ceil(mx - mn) + 6), mid = (mn + mx) / 2;
            pr.lo = Math.round(mid - span / 2); pr.hi = pr.lo + span;
        }
        const lo = pr.lo, hi = pr.hi, row = H / (hi - lo + 1), y = m => H - (m - lo + 0.5) * row;
        c.font = '9.5px sans-serif'; c.textBaseline = 'middle';
        for (let m = lo; m <= hi; m++) {
            if (BLACK.includes(((m % 12) + 12) % 12)) { c.fillStyle = col.black; c.fillRect(0, y(m) - row / 2, W, row); }
        }
        for (let m = lo; m <= hi; m++) {
            if (((m % 12) + 12) % 12) continue;
            c.fillStyle = col.octave; c.fillRect(0, Math.round(y(m) + row / 2), W, 1);
            c.fillStyle = col.scale; c.fillText(noteName(m), 4, y(m));
        }
        if (pr.mode === 'target') {
            const t = pr.target;
            c.fillStyle = col.band; c.fillRect(0, y(t + OK / 100), W, y(t - OK / 100) - y(t + OK / 100));
            c.strokeStyle = col.ok; c.lineWidth = 1; c.setLineDash([4, 4]);
            c.beginPath(); c.moveTo(0, Math.round(y(t)) + 0.5); c.lineTo(W, Math.round(y(t)) + 0.5); c.stroke(); c.setLineDash([]);
            c.fillStyle = col.ok; c.textAlign = 'right'; c.fillText(noteName(t), W - 4, y(t) - row); c.textAlign = 'left';
        }
        // 내 최고 기록 점선 (보이는 범위 안일 때만)
        if (pr.rec && pr.rec.m >= lo && pr.rec.m <= hi) {
            const by = Math.round(y(pr.rec.m)) + 0.5;
            c.strokeStyle = '#D97706'; c.lineWidth = 1.5; c.setLineDash([4, 4]);
            c.beginPath(); c.moveTo(0, by); c.lineTo(W, by); c.stroke(); c.setLineDash([]);
            c.fillStyle = col.best; c.textAlign = 'right'; c.fillText(`내 최고 ${noteName(pr.rec.m)}`, W - 4, by + Math.max(8, row * 0.8)); c.textAlign = 'left';
        }
        const x = i => 30 + i / (SPAN - 1) * (W - 40);
        c.lineWidth = 3; c.lineJoin = 'round'; c.lineCap = 'round'; c.strokeStyle = col.line;
        c.beginPath();
        let pen = false;
        for (let i = 0; i < SPAN; i++) {
            const m = pr.hist[i];
            if (m !== m) { pen = false; continue; }
            if (pen) c.lineTo(x(i), y(m)); else c.moveTo(x(i), y(m));
            pen = true;
        }
        c.stroke();
        const last = pr.hist[SPAN - 1];
        if (last === last) {
            const d = pr.mode === 'target' ? (last - pr.target) * 100 : (last - Math.round(last)) * 100;
            c.beginPath(); c.arc(x(SPAN - 1), y(last), 5, 0, Math.PI * 2);
            c.fillStyle = Math.abs(d) <= OK ? col.ok : d > 0 ? col.hi : col.lo; c.fill();
            c.lineWidth = 1.5; c.strokeStyle = '#fff'; c.stroke();
        }
    }

    // 목표 음: 한 옥타브 건반, 누르면 그 음을 들려줌. 화살표로 옥타브를 넘길 때는 소리 없이 (넘기기만 했는데 다른 옥타브 음이 났음)
    //   낼 수 있는 음(솔2~도6) 밖의 건반은 못 누름 (누르면 끝 음으로 바뀌어 엉뚱한 음이 났음)
    function renderKeys() {
        const base = Math.floor(pr.target / 12) * 12;
        const off = m => m < LO || m > HI ? ' disabled' : '';
        const whites = [0, 2, 4, 5, 7, 9, 11], blacks = [[1, 1], [3, 2], [6, 4], [8, 5], [10, 6]];
        $('pr-kb').innerHTML = whites.map(k => `<button type="button" class="w${base + k === pr.target ? ' sel' : ''}" data-m="${base + k}"${off(base + k)} aria-label="${noteName(base + k)}"><span>${PN[k]}</span></button>`).join('')
            + blacks.map(([k, at]) => `<button type="button" class="b${base + k === pr.target ? ' sel' : ''}" data-m="${base + k}"${off(base + k)} style="left:${at / 7 * 100}%" aria-label="${noteName(base + k)}"></button>`).join('');
        $('pr-tname').textContent = noteName(pr.target);
        $('pr-thz').textContent = `${Math.round(hz(pr.target))}Hz`;
        $('pr-oct-dn').disabled = pr.target - 12 < LO;
        $('pr-oct-up').disabled = pr.target + 12 > HI;
        for (let m = base; m <= base + 12; m += 3) if (PIANO_CENTS[m] !== undefined) loadPiano(m).catch(() => {});   // 이 옥타브 소리를 미리 받아 누르면 바로 나게
    }
    function setTarget(m, play) {
        pr.target = Math.min(HI, Math.max(LO, m));
        store('karaokePrTarget', pr.target);
        resetScore();
        renderKeys();
        if (play) playTone();
        draw();
    }
    function resetScore() { pr.sung = 0; pr.hit = 0; pr.wob = []; pr.lastWob = null; pr.ui = ''; render(NaN); }
    // 소리는 마이크용(16kHz)과 따로 연 기기 원래 음질로 냄. 누른 그 순간에 열어야 소리가 나는 브라우저가 있어 받기 전에 엶
    async function playTone() {
        const seq = ++pr.toneSeq, m = pr.target, note = pianoNote(m);
        if (!pr.toneCtx) pr.toneCtx = new (window.AudioContext || window.webkitAudioContext)();
        const ctx = pr.toneCtx;
        if (ctx.state !== 'running') ctx.resume().catch(() => {});
        let buf = null;
        try { buf = await loadPiano(note.key); } catch (e) { /* 못 받으면 아래 전자음으로 */ }
        if (seq !== pr.toneSeq || !pr.open) return;   // 그사이 다른 음을 눌렀거나 화면을 나감
        const t = ctx.currentTime, g = ctx.createGain();
        if (pr.tone) { pr.tone.gain.cancelScheduledValues(t); pr.tone.gain.setTargetAtTime(0, t, 0.02); }   // 앞 음은 바로 줄임 (겹쳐 울리지 않게)
        let src;
        if (buf) {
            src = ctx.createBufferSource(); src.buffer = buf; src.playbackRate.value = note.rate;
            g.gain.setValueAtTime(1, t);
            g.gain.setValueAtTime(1, t + TONE_SEC - TONE_FADE);
        } else {
            src = ctx.createOscillator(); src.type = 'triangle'; src.frequency.value = hz(m);
            g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.3, t + 0.03);
            g.gain.setValueAtTime(0.3, t + TONE_SEC - TONE_FADE);
        }
        g.gain.linearRampToValueAtTime(0, t + TONE_SEC);
        src.connect(g); g.connect(ctx.destination); src.start(t); src.stop(t + TONE_SEC + 0.05);
        pr.tone = g;
        pr.toneUntil = performance.now() + (TONE_SEC + TONE_GUARD + (ctx.outputLatency || 0)) * 1000;   // 들려주는 소리를 내 노래로 세지 않게 (블루투스는 늦게 들림)
    }
    function setMode(mode) {
        pr.mode = mode; store('karaokePrMode', mode);
        for (const b of $('pr-mode').children) b.classList.toggle('on', b.dataset.m === mode);
        $('pr-keys').hidden = mode !== 'target';
        $('pr-score').hidden = mode !== 'target';
        $('pr-credit').hidden = mode !== 'target';
        $('pr-wt').textContent = mode === 'target' ? `최근 10초 · 초록 띠 = 목표 ±${OK}센트` : '최근 10초';
        if (mode === 'target') renderKeys();
        resetScore();
        draw();
    }

    $('pr-mode').addEventListener('click', e => { const b = e.target.closest('button'); if (b) setMode(b.dataset.m); });
    $('pr-kb').addEventListener('click', e => { const b = e.target.closest('button'); if (b) setTarget(+b.dataset.m, true); });
    $('pr-oct-dn').addEventListener('click', () => setTarget(pr.target - 12, false));
    $('pr-oct-up').addEventListener('click', () => setTarget(pr.target + 12, false));
    $('pr-play').addEventListener('click', playTone);
    $('pr-s-reset').addEventListener('click', resetScore);
    $('pr-b-reset').addEventListener('click', () => {
        if (!window.confirm('내 최고 기록을 지울까요?')) return;
        pr.rec = null;
        try { localStorage.removeItem('karaokePrBest'); } catch (e) { /* 저장 불가 */ }
        resetBest(); draw();
    });
    $('pr-go').addEventListener('click', () => { if (pr.ctx && pr.stream) pr.ctx.resume().then(() => showGo(false)).catch(() => {}); else start(); });
    window.addEventListener('resize', () => { if (pr.open) draw(); });
    window.addEventListener('site-theme-change', () => { if (pr.open) draw(); });
    document.addEventListener('visibilitychange', () => {
        if (!pr.open) return;
        if (document.visibilityState === 'visible') start(); else stop();   // 앱·탭을 내리면 마이크를 끔
    });

    api.open = () => {
        if (pr.open) return;
        pr.open = true; pr.hist.fill(NaN); msg(''); showGo(false);
        pr.rec = loadRec(); resetBest();
        setMode(pr.mode);
        start();
    };
    api.close = () => { if (!pr.open) return; pr.open = false; stop(); };
})(typeof window !== 'undefined' ? window : globalThis);
