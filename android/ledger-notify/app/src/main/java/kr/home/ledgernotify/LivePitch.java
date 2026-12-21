package kr.home.ledgernotify;

/**
 * 노래 녹음 중 지금 부르는 음 (1.65부터, KaraokePcm이 0.05초마다 부름).
 * 웹의 음정 연습(app/static/karaoke-live.js의 LivePitch)과 같은 계산을 자바로 옮긴 것 — 숫자를 바꾸면 둘 다 바꿀 것:
 * 16kHz 0.128초 창 FFT → 세기 제곱근 · 200Hz 아래(반주 베이스) 줄임 → 솔2~도6 후보(반음당 10칸)마다 1~8배 배음 합(반 배음 자리는 뺌)
 * → 봉우리 6개 중 '세기 − 앞 음에서 뛴 만큼 벌점(반음 2개까지)'이 가장 큰 것, 가장 센 음이 0.15초 넘게 다르면 그쪽으로.
 * 아래 음 확인(1.69부터): 봉우리마다 한 옥타브 아래(f/2)·옥타브+5도 아래(f/3) 음의 새 배음 자리(2.5kHz 아래) 중 60% 이상에서
 * 반 칸 사이 자리보다 2배 넘게 센 소리가 있고 아래 음의 배음 합도 0.6배 넘으면 아래 음으로 (2~3kHz가 센 목소리에서 도3을 도4로 읽던 것).
 * 자리마다 세는 것은 음이 바뀌는 순간 두 음이 겹친 칸(라3+미4는 라2의 배음처럼 보임)을 아래 음으로 읽지 않으려고.
 * 목소리 있음은 배음 합 ÷ 소리 전체 세기(또렷함)로, 두 칸 안 되는 음은 안 보이고 5칸 가운데값으로 튐을 누름.
 * 방 소음 문턱(1.68부터, 음정 연습만 new LivePitch(true)): 목소리로 안 읽은 칸의 소리 크기로 방의 바탕 소리를 재고
 * 그보다 8dB(이어 부를 때 5dB) 넘게 큰 소리만 음으로 읽음 (멀리 있는 TV·말소리 안 읽음). 녹음 중 지금 음(KaraokePcm)은 문턱 없음.
 */
final class LivePitch {
    static final int RATE = 16000, HOP = 800, N = 2048;
    private static final int PAD = 8192, LO = 43, HI = 84, RES = 10, HARM = 8, PEAKS = 6, JUMP_CAP = 2, STUCK = 3, MIN_RUN = 2;
    private static final double DECAY = 0.85, INTER = 0.5, LOWCUT = 200, JUMP = 0.35, CLEAR_ON = 1.6, CLEAR_OFF = 1.25, MIN_RMS = 0.003;
    // 방 소음 문턱 (웹과 같은 숫자): 바탕 소리보다 이만큼(dB) 커야 목소리 (시작·유지) · 문턱 상한 · 처음 재기만 하는 칸 수
    private static final double GATE_ON = 8, GATE_OFF = 5, GATE_MAX = 0.05, FLOOR_DOWN = 0.08, FLOOR_UP = 0.04, FLOOR_VOICED = 0.15, GLIDE = 0.6;
    private static final int FLOOR_START = 6, RAWS = 6;
    // 아래 음 확인 (웹과 같은 숫자): 한 옥타브·옥타브+5도 아래(칸) · 볼 배음 수·높이 · 기준
    private static final int[] SUB_STEPS = {120, 190};
    private static final int SUB_Q = 11;
    private static final double SUB_FMAX = 2500, SUB_TH = 2, SUB_SAL = 0.6;

    private final int G = (HI - LO) * RES + 1, nb = PAD / 2 + 1, top = nb - 2;
    private final double[] grid = new double[G], f0 = new double[G], weight = new double[nb], win = new double[N];
    private final int[][] hb = new int[HARM][G], hi = new int[HARM][G];
    private final double[] re = new double[PAD], im = new double[PAD], mag = new double[nb], sal = new double[G];
    private final double[] cos = new double[PAD / 2], sin = new double[PAD / 2];
    private final int[] rev = new int[PAD];
    private final double wsum;
    private final int[] peaks = new int[PEAKS];
    private final double[] val = new double[PEAKS];
    private final double perBin = (double) RATE / PAD;
    private final double[] recent = new double[5], sorted = new double[5];
    private int nRecent, run, stuck;
    private double prev = Double.NaN;
    private boolean on;
    private final boolean gate;
    private double floorDb = Double.NaN;   // 방의 바탕 소리 (dB, 문턱을 쓸 때만)
    private int nFloor, nRaws;
    private final double[] raws = new double[RAWS];   // 최근 음 (문턱용, 쉬면 비움)

    LivePitch() {
        this(false);
    }

    /** gate: 방 소음 문턱 (음정 연습) */
    LivePitch(boolean gate) {
        this.gate = gate;
        for (int i = 0; i < G; i++) {
            grid[i] = LO + (double) i / RES;
            f0[i] = 440 * Math.pow(2, (grid[i] - 69) / 12);
        }
        for (int b = 0; b < nb; b++) {
            double f = b * perBin;
            weight[b] = f < 5000 ? Math.min(1, Math.max(0, (f - LOWCUT / 2) / (LOWCUT / 2))) : 0;
        }
        for (int h = 1; h <= HARM; h++) {
            for (int i = 0; i < G; i++) {
                hb[h - 1][i] = (int) Math.floor(f0[i] * h / perBin);
                hi[h - 1][i] = (int) Math.floor(f0[i] * (h - 0.5) / perBin);
            }
        }
        double w = 0;
        for (int h = 0; h < HARM; h++) w += Math.pow(DECAY, h);
        wsum = w;
        for (int i = 0; i < N; i++) win[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (N - 1));
        int lev = Integer.numberOfTrailingZeros(PAD);
        for (int i = 0; i < PAD; i++) {
            int r = 0;
            for (int b = 0; b < lev; b++) r |= ((i >> b) & 1) << (lev - 1 - b);
            rev[i] = r;
        }
        for (int i = 0; i < PAD / 2; i++) {
            cos[i] = Math.cos(2 * Math.PI * i / PAD);
            sin[i] = -Math.sin(2 * Math.PI * i / PAD);
        }
    }

    private void fft() {
        for (int i = 0; i < PAD; i++) {
            int j = rev[i];
            if (j > i) {
                double t = re[i]; re[i] = re[j]; re[j] = t;
                t = im[i]; im[i] = im[j]; im[j] = t;
            }
        }
        for (int size = 2; size <= PAD; size <<= 1) {
            int half = size >> 1, step = PAD / size;
            for (int i = 0; i < PAD; i += size) {
                for (int j = 0, k = 0; j < half; j++, k += step) {
                    int a = i + j, b = a + half;
                    double tr = re[b] * cos[k] - im[b] * sin[k], ti = re[b] * sin[k] + im[b] * cos[k];
                    re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
                }
            }
        }
    }

    /** 아래 음 확인: 봉우리 i의 한 옥타브 아래·옥타브+5도 아래 음의 새 배음 자리에 뚜렷한 소리가 있으면 그 음 (없으면 i) */
    private int lower(int i) {
        for (int s = 0; s < SUB_STEPS.length; s++) {
            int j = i - SUB_STEPS[s];
            if (j < 0) continue;
            double fl = f0[j];
            int div = s + 2, hit = 0, cnt = 0;
            for (int q = 1; q <= SUB_Q && q * fl < SUB_FMAX; q++) {
                if (q % div == 0) continue;
                int b = (int) Math.floor(q * fl / perBin), bh = (int) Math.floor((q + 0.5) * fl / perBin);
                cnt++;
                if (Math.max(mag[b], mag[b + 1]) > SUB_TH * Math.max(mag[bh], mag[bh + 1])) hit++;
            }
            if (cnt > 0 && hit * 5 >= cnt * 3 && sal[j] > SUB_SAL * sal[i]) return j;   // 60% 이상
        }
        return i;
    }

    private void room(double db, boolean voiced, boolean moved) {
        if (floorDb != floorDb) floorDb = db;
        if (nFloor < FLOOR_START) floorDb += 0.5 * (db - floorDb);
        else if (voiced) { if (moved) floorDb += Math.max(0, Math.min(FLOOR_VOICED, db - floorDb)); }
        else floorDb += (db < floorDb ? FLOOR_DOWN : FLOOR_UP) * (db - floorDb);
        nFloor++;
    }

    /** 쉬는 칸: 문턱이면 바탕 소리로 재고 쉼 */
    private double quiet(double db) {
        if (gate) { room(db, false, false); nRaws = 0; }
        return rest();
    }

    /** x: 최근 N개 표본(16kHz, -1~1, off부터 둥글게 N개) → 음(MIDI, 소수) 또는 NaN */
    double frame(float[] x, int off) {
        double ss = 0;
        for (int i = 0; i < N; i++) { double v = x[(off + i) % x.length]; ss += v * v; }
        double rms = Math.sqrt(ss / N), db = 20 * Math.log10(Math.max(rms, 1e-6));
        if (gate) {
            double need = nFloor < FLOOR_START ? Double.POSITIVE_INFINITY : Math.min(GATE_MAX, Math.pow(10, (floorDb + (on ? GATE_OFF : GATE_ON)) / 20));
            if (!(rms >= need)) return quiet(db);
        }
        if (!(rms >= MIN_RMS)) return rest();
        java.util.Arrays.fill(re, 0);
        java.util.Arrays.fill(im, 0);
        for (int i = 0; i < N; i++) re[i] = x[(off + i) % x.length] * win[i];
        fft();
        double band = 0;
        int bandN = 0;
        for (int b = 0; b < nb; b++) {
            mag[b] = Math.sqrt(Math.hypot(re[b], im[b])) * weight[b];
            if (weight[b] > 0) { band += mag[b]; bandN++; }
        }
        band /= bandN;
        java.util.Arrays.fill(sal, 0);
        for (int h = 0; h < HARM; h++) {
            double d = Math.pow(DECAY, h);
            int[] b = hb[h], bi = hi[h];
            for (int i = 0; i < G; i++) {
                int k = b[i];
                if (k >= top) continue;
                int ki = bi[i];
                sal[i] += d * (Math.max(mag[k], mag[k + 1]) - INTER * Math.max(mag[ki], mag[ki + 1]));
            }
        }
        int np = 0;
        for (int i = 1; i < G - 1; i++) {
            if (sal[i] >= sal[i - 1] && sal[i] >= sal[i + 1] && sal[i] > 0) {
                if (np < PEAKS) peaks[np++] = i;
                else {
                    int w = 0;
                    for (int j = 1; j < PEAKS; j++) if (sal[peaks[j]] < sal[peaks[w]]) w = j;
                    if (sal[i] > sal[peaks[w]]) peaks[w] = i;
                }
            }
        }
        if (np == 0) return quiet(db);
        for (int p = 0; p < np; p++) { val[p] = sal[peaks[p]]; peaks[p] = lower(peaks[p]); }   // 세기는 원래 봉우리 것
        int bp = 0, tp = 0;
        double bestScore = Double.NEGATIVE_INFINITY;
        for (int p = 0; p < np; p++) {
            if (val[p] > val[tp]) tp = p;
            double s = Math.log(Math.max(val[p], 1e-3)) - (prev == prev ? JUMP * Math.min(Math.abs(grid[peaks[p]] - prev), JUMP_CAP) : 0);
            if (s > bestScore) { bestScore = s; bp = p; }
        }
        if (peaks[bp] != peaks[tp] && Math.abs(grid[peaks[bp]] - grid[peaks[tp]]) > 0.5) {
            if (++stuck >= STUCK) { bp = tp; stuck = 0; nRecent = 0; }
        } else stuck = 0;
        int best = peaks[bp];
        double clear = band > 0 ? val[bp] / (band * wsum) : 0;
        on = clear >= (on ? CLEAR_OFF : CLEAR_ON);
        if (!on) return quiet(db);
        double m = grid[best];
        if (best > 0 && best < G - 1) {
            double a = sal[best - 1], c = sal[best + 1], d = a - 2 * sal[best] + c;
            if (d < 0) m += Math.max(-0.5, Math.min(0.5, 0.5 * (a - c) / d)) / RES;
        }
        if (gate) {   // 음이 최근 0.3초 평균에서 벗어날 때(말소리처럼 미끄러짐)만 바탕 소리가 조금씩 오름, 비브라토는 안 벗어남
            double avg = Double.NaN;
            if (nRaws > 0) { avg = 0; for (int i = 0; i < nRaws; i++) avg += raws[i]; avg /= nRaws; }
            room(db, true, !(Math.abs(m - avg) <= GLIDE));
            if (nRaws == RAWS) System.arraycopy(raws, 1, raws, 0, --nRaws);
            raws[nRaws++] = m;
        }
        prev = m;
        run++;
        if (nRecent == 5) System.arraycopy(recent, 1, recent, 0, --nRecent);
        recent[nRecent++] = m;
        if (run < MIN_RUN) return Double.NaN;
        System.arraycopy(recent, 0, sorted, 0, nRecent);
        java.util.Arrays.sort(sorted, 0, nRecent);
        return sorted[nRecent >> 1];
    }

    private double rest() {
        on = false; run = 0; nRecent = 0; prev = Double.NaN; stuck = 0;
        return Double.NaN;
    }
}
