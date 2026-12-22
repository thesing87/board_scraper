package kr.home.ledgernotify;

/**
 * 노래 녹음 중 곡이 끝나고 새 곡이 시작하는 자리를 소리로 찾음 (1.71부터, KaraokePcm이 16kHz 표본을 하나씩 넣음).
 * 곡이 끝나면 700Hz 위 소리만 10~24dB 떨어짐 (저음은 옆방 소리로 거의 안 떨어짐) → 0.5초마다 700~7500Hz 세기(dB)만 봄 (서버 karaoke_split.levels와 같은 값).
 * - 최근 10초 가운데값이 이번 녹음에서 노래할 때 크기(기준)보다 14dB 넘게 낮아지면 '곡 사이', 8dB 안으로 돌아오면 다시 노래.
 *   사이가 12초보다 짧으면 노래 중 조용한 간주로 보고 이어 감. 곡은 적어도 1분
 * - 기준은 노래하는 동안의 가운데값 (처음 30초쯤은 여러 녹음의 보통값 28dB). 처음은 '첫 곡 기다림'부터
 * - 소리가 작게 녹음되는 휴대폰 등: 조용하지도 노래만큼 크지도 않은 소리가 1분 이어지면 그 크기를 새 기준으로 노래로 봄
 * - 사람이 누른 것이 먼저: 여기서 나누기(mark)·아직 안 끝났어요(resume). 누를 때마다 gen이 늘어 그 전에 찾은 것은 버릴 수 있음
 * 앞의 소리만 보므로 가끔 틀림. 올린 뒤 서버가 전체를 보고 다시 나눔 (karaoke_auto). 안드로이드를 안 쓰는 순수 자바 (tests/test_karaoke_split.py)
 */
final class SongSplit {
    static final int RATE = 16000, N = 1024, HOP = 500, PER = 16;
    static final double CELL = PER * HOP / (double) RATE;   // 0.5초
    static final int WAIT = 0, SONG = 1, GAP = 2;
    private static final int LOW = 700, HIGH = 7500;
    private static final int W = 20, MIN_GAP = 24, MIN_SONG = 120, SETTLE = 120;   // 칸 (0.5초)
    private static final double DROP = 14, BACK = 8, PRIOR = 28;
    private static final int PRIOR_N = 60, BINS = 120, BIN0 = 40;

    /** 찾은 것 (녹음 스레드에서 부름: 오래 걸리는 일 금지). at은 녹음 안 초 */
    interface Listener {
        /** 노래가 시작함. first: 첫 곡, split: 새 곡 (아니면 잠깐 조용했다가 같은 곡이 이어짐) */
        void song(int gen, double at, boolean first, boolean split);

        void gap(int gen, double at);
    }

    private final Listener listener;
    // 소리 세기: 최근 1024표본 둥근 버퍼 → 500표본마다 FFT
    private final float[] ring = new float[N];
    private final double[] win = new double[N], re = new double[N], im = new double[N], cos = new double[N / 2], sin = new double[N / 2];
    private final int[] rev = new int[N];
    private final int binA, binB;
    private int pos, filled, since;
    private double power;
    private int frames;
    // 곡 찾기
    private final double[] last = new double[W], sorted = new double[W], settle = new double[SETTLE];
    private final int[] hist = new int[BINS];
    private int count, cell, phase = WAIT, start, gapAt, lastLow, sung, middling, gen;
    private double ref = PRIOR;
    private boolean hold;
    private volatile int quiet;

    SongSplit(Listener listener) {
        this.listener = listener;
        for (int i = 0; i < N; i++) {
            win[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (N - 1));
            rev[i] = Integer.reverse(i) >>> (32 - 10);
        }
        for (int i = 0; i < N / 2; i++) {
            cos[i] = Math.cos(2 * Math.PI * i / N);
            sin[i] = -Math.sin(2 * Math.PI * i / N);
        }
        binA = (int) Math.ceil(LOW * (double) N / RATE);
        binB = (int) Math.ceil(HIGH * (double) N / RATE);
        seed(PRIOR);
    }

    private void seed(double level) {
        java.util.Arrays.fill(hist, 0);
        hist[bin(level)] = PRIOR_N;
        count = PRIOR_N;
        ref = level;
    }

    private static int bin(double db) {
        return Math.max(0, Math.min(BINS - 1, (int) Math.rint(db) + BIN0));
    }

    /** 16kHz 표본 하나 (-1~1) */
    synchronized void add(float s) {
        ring[pos] = s;
        pos = (pos + 1) % N;
        if (filled < N) {
            if (++filled < N) return;
            since = HOP;
        } else {
            since++;
        }
        if (since < HOP) return;
        since = 0;
        power += band();
        if (++frames == PER) {
            double db = 10 * Math.log10(power / PER + 1e-9);
            power = 0;
            frames = 0;
            level(db);
        }
    }

    private double band() {
        for (int i = 0; i < N; i++) {
            int r = rev[i];
            re[r] = ring[(pos + i) % N] * win[i];
            im[r] = 0;
        }
        for (int size = 2; size <= N; size <<= 1) {
            int half = size >> 1, step = N / size;
            for (int a = 0; a < N; a += size) {
                for (int k = 0, t = 0; k < half; k++, t += step) {
                    int p = a + k, q = p + half;
                    double xr = re[q] * cos[t] - im[q] * sin[t], xi = re[q] * sin[t] + im[q] * cos[t];
                    re[q] = re[p] - xr;
                    im[q] = im[p] - xi;
                    re[p] += xr;
                    im[p] += xi;
                }
            }
        }
        double sum = 0;
        for (int b = binA; b < binB; b++) sum += re[b] * re[b] + im[b] * im[b];
        return sum;
    }

    /** 0.5초 한 칸의 세기 (dB) */
    synchronized void level(double x) {
        int i = cell++;
        if (i == 0) java.util.Arrays.fill(last, x);
        last[i % W] = x;
        System.arraycopy(last, 0, sorted, 0, W);
        java.util.Arrays.sort(sorted);
        double m = (sorted[W / 2 - 1] + sorted[W / 2]) / 2;
        boolean low = m < ref - DROP, loud = m > ref - BACK;
        quiet = low ? quiet + 1 : 0;
        if (phase == SONG) {
            if (loud) {
                hist[bin(x)]++;
                count++;
                sung++;
                hold = false;
            }
            if (i % 20 == 0) ref = median();
            if (m < ref - DROP && sung >= MIN_SONG && !hold) {
                phase = GAP;
                gapAt = Math.max(start, i - W / 2);
                lastLow = i;
                middling = 0;
                listener.gap(gen, gapAt * CELL);
            }
            return;
        }
        if (low) {
            lastLow = i;
            middling = 0;
        } else {
            settle[middling++ % SETTLE] = x;
        }
        if (!loud && middling < SETTLE) return;
        int at = Math.max(gapAt, lastLow - W / 2);
        if (!loud) {
            double[] s = settle.clone();
            java.util.Arrays.sort(s);
            seed(s[SETTLE / 2]);
            sung = SETTLE;
        }
        boolean first = phase == WAIT, split = !first && at - gapAt >= MIN_GAP;
        if (first || split) {
            start = at;
            if (loud) sung = 0;
        }
        phase = SONG;
        middling = 0;
        listener.song(gen, at * CELL, first, split);
    }

    private double median() {
        int sum = 0;
        for (int b = 0; b < BINS; b++) {
            sum += hist[b];
            if (sum * 2 >= count) return b - BIN0;
        }
        return ref;
    }

    /** 여기서 나누기: 지금부터 새 곡 (첫 곡을 기다리는 중이면 첫 곡 시작) */
    synchronized void mark() {
        gen++;
        phase = SONG;
        start = cell;
        sung = 0;
        hold = false;
    }

    /** 아직 안 끝났어요: 곡 사이로 본 것을 되돌림. 소리가 다시 커질 때까지는 끝난 것으로 보지 않음 */
    synchronized void resume() {
        gen++;
        phase = SONG;
        hold = true;
    }

    synchronized int gen() {
        return gen;
    }

    synchronized int phase() {
        return phase;
    }

    /** 지금까지 들은 시간 (초) */
    synchronized double seconds() {
        return cell * CELL;
    }

    /** 아주 조용한 채로 이어진 시간 (초) */
    double quietSeconds() {
        return quiet * CELL;
    }
}
