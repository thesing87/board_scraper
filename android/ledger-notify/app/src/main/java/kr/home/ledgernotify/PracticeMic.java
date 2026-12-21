package kr.home.ledgernotify;

import android.content.Context;
import android.media.AudioFormat;
import android.media.AudioRecord;

/**
 * 노래 '음정 연습'의 마이크 (1.66부터). 1.64~1.65는 페이지가 웹뷰 getUserMedia로 마이크를 열었는데, 웹뷰(크롬)는 마이크를 여는 동안
 * 휴대폰을 통화 모드로 바꿔 블루투스 이어폰이 통화용 연결(HFP, 16kHz 모노)로 넘어가 노래·소리가 먹먹하게 들렸음.
 * 그래서 앱에서는 AudioRecord(녹음과 같은 마이크 종류, 통화 모드 없음)로 휴대폰 마이크를 직접 열고
 * LivePitch(웹과 같은 계산)로 0.05초마다 음을 계산해 쌓아 둠 → 페이지가 practiceRead로 가져감. 녹음·저장은 안 함
 */
final class PracticeMic implements Runnable {
    private static final int RATE = LivePitch.RATE, HOP = LivePitch.HOP, KEEP = 100;   // 안 가져간 음은 5초까지만
    private static final Object LOCK = new Object();
    private static PracticeMic running;
    /** 못 열었거나 도중에 멈춘 까닭 (페이지가 보여 줌, 다시 시작하면 지움) */
    private static String error = "";

    private final AudioRecord ar;
    private final Thread thread;
    private volatile boolean stop;
    private final LivePitch pitch = new LivePitch(true);   // 방 소음 문턱 (1.68부터)
    private final float[] ring = new float[LivePitch.N];
    private final double[] notes = new double[KEEP];
    private int count;

    /** 연습 마이크를 켬 (이미 켜져 있으면 그대로). 못 열면 false, 까닭은 error */
    static boolean start(Context c) {
        synchronized (LOCK) {
            if (running != null) return true;
            error = "";
            if (KaraokeRecorder.isRecording()) {
                error = "녹음 중에는 함께 쓸 수 없어요 (녹음 화면에서 지금 음을 볼 수 있어요)";
                return false;
            }
            for (int source : KaraokeRecorder.sources(c)) {
                AudioRecord ar = null;
                try {
                    int min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
                    if (min <= 0) continue;
                    ar = new AudioRecord(source, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min * 4, RATE / 2));
                    if (ar.getState() != AudioRecord.STATE_INITIALIZED) throw new IllegalStateException("mic");
                    ar.startRecording();
                    if (ar.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) throw new IllegalStateException("mic busy");
                    running = new PracticeMic(ar);
                    return true;
                } catch (Throwable e) {
                    if (ar != null) try { ar.release(); } catch (Throwable ignored) { }
                }
            }
            error = "마이크를 켜지 못했어요 (다른 앱이 쓰고 있지 않은지 확인해 주세요)";
            return false;
        }
    }

    static void stop() {
        PracticeMic r;
        synchronized (LOCK) {
            r = running;
            running = null;
        }
        if (r != null) r.stop = true;   // 읽던 것을 마치고 스레드가 마이크를 닫음
    }

    static String error() {
        synchronized (LOCK) {
            return error;
        }
    }

    static void fail(String why) {
        synchronized (LOCK) {
            error = why;
        }
    }

    /** {on, error, notes: 지난번 뒤로 계산한 음(MIDI, 음 없음은 null), 오래된 것부터} */
    static String read() {
        StringBuilder b = new StringBuilder("{\"on\":");
        synchronized (LOCK) {
            PracticeMic r = running;
            b.append(r != null).append(",\"error\":").append(org.json.JSONObject.quote(error)).append(",\"notes\":[");
            if (r != null) {
                synchronized (r.notes) {
                    for (int i = 0; i < r.count; i++) {
                        double m = r.notes[i];
                        if (i > 0) b.append(',');
                        b.append(m == m ? String.valueOf(Math.round(m * 100) / 100.0) : "null");
                    }
                    r.count = 0;
                }
            }
        }
        return b.append("]}").toString();
    }

    private PracticeMic(AudioRecord ar) {
        this.ar = ar;
        thread = new Thread(this, "practice-mic");
        thread.start();
    }

    @Override
    public void run() {
        short[] buf = new short[HOP];
        int pos = 0, sinceHop = 0;
        try {
            while (!stop) {
                int n = ar.read(buf, 0, buf.length);
                if (n < 0) throw new IllegalStateException("read " + n);
                for (int i = 0; i < n; i++) {
                    ring[pos] = buf[i] / 32768f;
                    pos = (pos + 1) % ring.length;
                    if (++sinceHop < HOP) continue;
                    sinceHop = 0;   // 0.05초마다 (덜 읽혀도 표본 수로 셈)
                    double m = pitch.frame(ring, pos);
                    synchronized (notes) {
                        if (count == KEEP) { System.arraycopy(notes, 1, notes, 0, KEEP - 1); count--; }
                        notes[count++] = m;
                    }
                }
            }
        } catch (Throwable e) {
            synchronized (LOCK) {
                if (running == this) { running = null; error = "마이크가 멈췄어요"; }
            }
        } finally {
            try { ar.stop(); } catch (Throwable ignored) { }
            try { ar.release(); } catch (Throwable ignored) { }
        }
    }
}
