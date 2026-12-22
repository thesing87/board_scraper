package kr.home.ledgernotify;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * 지금 부르는 곡이 전에 부른 곡인지 음정으로 맞힘 (1.71부터). 계산은 서버 karaoke_split.slim·fit과 같음 — 숫자를 바꾸면 둘 다 바꿀 것:
 * 음정 줄을 0.25초 가운데값(0.2반음 칸 바이트, 0 = 목소리 없음)으로 줄여 앞뒤 40초까지 밀고 키 차이(반음 정수)를 맞춘 뒤
 * 둘 다 목소리가 있는 자리 중 0.6반음 안에 드는 비율이 가장 높은 곡.
 * 노래가 시작된 뒤 60초부터 몇 번 견줌 (2026-12-23 시험: 80초면 전에 부른 25곡 중 24곡, 틀리게 넣은 것 0). 안드로이드를 안 쓰는 순수 자바
 */
final class SongMatch {
    static final int CELL = 5;                       // 음정 0.05초 × 5 = 0.25초
    private static final int LAGS = 160, OVERLAP = 120, KEYS = 40, PER = 5, LO10 = 360;
    /** 노래한 지 이만큼(초)이면 견줌 · 그때 이만큼 맞으면 같은 곡 */
    static final int[] AT = {60, 80, 100, 120, 150, 180};
    static final double[] SAME = {0.40, 0.38, 0.38, 0.38, 0.38, 0.38};

    private final List<String> titles = new ArrayList<>();
    private final List<byte[]> songs = new ArrayList<>();

    void add(String title, byte[] v) {
        titles.add(title);
        songs.add(v);
    }

    int size() {
        return songs.size();
    }

    /** 음 × 10 줄 (0.05초마다, 0 = 음 없음) → 0.25초마다 바이트 하나 */
    static byte[] slim(short[] v) {
        int n = v.length / CELL;
        byte[] out = new byte[n];
        short[] w = new short[CELL];
        for (int i = 0; i < n; i++) {
            System.arraycopy(v, i * CELL, w, 0, CELL);
            Arrays.sort(w);
            int voiced = 0;
            for (short x : w) if (x > 0) voiced++;
            if (voiced * 2 < CELL) continue;
            int mid = w[CELL - voiced + voiced / 2];
            out[i] = (byte) Math.max(1, Math.min(255, (int) Math.rint((mid - LO10) * PER / 10.0) + 1));
        }
        return out;
    }

    /** 노래가 시작된 칸 (3초 중 2초에 목소리가 있는 첫 자리). 없으면 -1 */
    static int sung(byte[] q) {
        for (int i = 0; i + 12 <= q.length; i++) {
            int n = 0;
            for (int k = 0; k < 12; k++) if (q[i + k] != 0) n++;
            if (n >= 8) return i;
        }
        return -1;
    }

    /** 가장 잘 맞을 때 0.6반음 안에 드는 비율 (0~1) */
    static double fit(byte[] q, byte[] r) {
        double best = 0;
        int[] key = new int[2 * KEYS + 1];
        for (int lag = -LAGS; lag <= LAGS; lag++) {
            int from = Math.max(0, -lag), to = Math.min(q.length, r.length - lag);
            if (to - from < OVERLAP) continue;
            Arrays.fill(key, 0);
            int n = 0;
            for (int i = from; i < to; i++) {
                int a = q[i] & 255, b = r[i + lag] & 255;
                if (a == 0 || b == 0) continue;
                n++;
                key[near(a - b) + KEYS]++;
            }
            if (n < OVERLAP) continue;
            int k = 0;
            for (int i = 1; i < key.length; i++) if (key[i] > key[k]) k = i;
            int shift = (k - KEYS) * PER, hit = 0;
            for (int i = from; i < to; i++) {
                int a = q[i] & 255, b = r[i + lag] & 255;
                if (a != 0 && b != 0 && Math.abs(a - b - shift) <= 3) hit++;   // 0.6반음
            }
            best = Math.max(best, hit / (double) n);
        }
        return best;
    }

    /** 가장 가까운 반음 (0.2반음 칸 차이 → 반음) */
    private static int near(int d) {
        int k = d >= 0 ? (d + 2) / PER : -((-d + 2) / PER);
        return Math.max(-KEYS, Math.min(KEYS, k));
    }

    /** 곡 시작부터의 줄 q로 tries번째 견주기를 할 때가 됐으면 true */
    static boolean ready(byte[] q, int tries) {
        if (tries >= AT.length) return false;
        int s = sung(q);
        return s >= 0 && q.length - s >= AT[tries] * 4;
    }

    /** 같은 곡으로 볼 제목 (없으면 null). tries: 몇 번째 견주기인지 */
    String find(byte[] q, int tries) {
        double best = 0;
        String title = null;
        for (int i = 0; i < songs.size(); i++) {
            double p = fit(q, songs.get(i));
            if (p > best) {
                best = p;
                title = titles.get(i);
            }
        }
        return best >= SAME[Math.min(tries, SAME.length - 1)] ? title : null;
    }
}
