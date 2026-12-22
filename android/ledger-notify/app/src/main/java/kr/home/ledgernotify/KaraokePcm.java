package kr.home.ledgernotify;

import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;

import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/**
 * 노래 녹음의 새 방식 (1.65부터, KaraokeRecorder가 씀): 마이크 소리(AudioRecord 48kHz 모노)를 직접 받아
 * MediaCodec으로 AAC-LC 128kbps로 줄이고 ADTS 머리를 붙여 .aac에 이어 씀 — 예전 MediaRecorder(AAC_ADTS)와 같은 파일이라
 * 올리기·NAS 처리·듣기는 그대로, 녹음 중 앱이 죽어도 그때까지는 들을 수 있음 (1초마다 파일에 내려 씀).
 * 소리를 직접 보므로 녹음하면서 지금 부르는 음(LivePitch, 16kHz로 줄여 0.05초마다)과 소리 크기를 계산해 화면에 줌.
 * 1.71부터 같은 소리로 곡이 끝나고 시작하는 자리(SongSplit)를 찾고, 제목을 맞힐 때 쓸 음정 줄을 처음부터 모아 둠.
 * 여는 데 실패하면 open이 null → KaraokeRecorder가 예전 MediaRecorder로 녹음 (음정 표시·저절로 나누기만 없음)
 */
final class KaraokePcm implements Runnable {
    static final int RATE = KaraokeRecorder.RATE, BITRATE = KaraokeRecorder.BITRATE;
    private static final int CHUNK = RATE / 20;          // 0.05초씩 읽음
    static final int HIST = 100;                         // 화면에 주는 최근 음정 (5초)
    interface OnError { void failed(String why); }

    private final AudioRecord ar;
    private final MediaCodec codec;
    private final OutputStream out;
    private final OnError onError;
    private final Thread thread;
    private volatile boolean stop, paused;
    private volatile int amp;
    private long samples;                                 // 인코더에 넘긴 표본 수 (시각 계산)

    // 음정: 16kHz로 줄인 최근 표본(둥근 버퍼)과 계산 결과
    private final LivePitch pitch = new LivePitch();
    private final float[] ring = new float[LivePitch.N];
    private int ringPos, sinceHop;
    private final short[] hist = new short[HIST];         // 음 × 10 (0 = 음 없음), 오래된 것부터
    private volatile double note = Double.NaN;
    final SongSplit split;
    private short[] log = new short[20 * 60 * 30];        // 녹음 처음부터의 음 × 10 (0.05초마다, 모자라면 늘림)
    private int logN;

    /** source 마이크로 녹음을 시작해 out 파일에 씀. 못 열면 null (파일은 만들지 않음) */
    static KaraokePcm open(int source, File file, SongSplit.Listener songs, OnError onError) {
        AudioRecord ar = null;
        MediaCodec codec = null;
        try {
            int min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            if (min <= 0) return null;
            ar = new AudioRecord(source, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min * 4, RATE));
            if (ar.getState() != AudioRecord.STATE_INITIALIZED) throw new IllegalStateException("mic");
            MediaFormat f = MediaFormat.createAudioFormat(MediaFormat.MIMETYPE_AUDIO_AAC, RATE, 1);
            f.setInteger(MediaFormat.KEY_AAC_PROFILE, MediaCodecInfo.CodecProfileLevel.AACObjectLC);
            f.setInteger(MediaFormat.KEY_BIT_RATE, BITRATE);
            f.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, CHUNK * 2 * 2);
            codec = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_AUDIO_AAC);
            codec.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
            codec.start();
            ar.startRecording();
            if (ar.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) throw new IllegalStateException("mic busy");
            OutputStream out = new BufferedOutputStream(new FileOutputStream(file), 64 * 1024);
            return new KaraokePcm(ar, codec, out, songs, onError);
        } catch (Throwable e) {
            if (ar != null) try { ar.release(); } catch (Throwable ignored) { }
            if (codec != null) try { codec.release(); } catch (Throwable ignored) { }
            return null;
        }
    }

    private KaraokePcm(AudioRecord ar, MediaCodec codec, OutputStream out, SongSplit.Listener songs, OnError onError) {
        this.ar = ar;
        split = new SongSplit(songs);
        this.codec = codec;
        this.out = out;
        this.onError = onError;
        thread = new Thread(this, "karaoke-pcm");
        thread.setPriority(Thread.MAX_PRIORITY);
        thread.start();
    }

    void setPaused(boolean on) {
        paused = on;
        if (on) { amp = 0; note = Double.NaN; }
    }

    int amp() { return amp; }

    double note() { return note; }

    /** 최근 5초 음정 (음 × 10, 0 = 음 없음) */
    short[] history() {
        synchronized (hist) {
            return hist.clone();
        }
    }

    /** 녹음 안 from초부터 지금까지의 음정 (음 × 10, 0.05초마다, 0 = 음 없음) */
    short[] pitchFrom(double from) {
        synchronized (hist) {
            int a = Math.max(0, Math.min(logN, (int) (from * 20)));
            return java.util.Arrays.copyOfRange(log, a, logN);
        }
    }

    /** 녹음 끝: 남은 소리를 마저 줄여 쓰고 닫음 (최대 3초 기다림) */
    void close() {
        stop = true;
        try {
            thread.join(3000);
        } catch (InterruptedException ignored) {
        }
    }

    @Override
    public void run() {
        short[] buf = new short[CHUNK];
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        String failed = null;
        long flushedAt = System.currentTimeMillis();
        try {
            while (!stop) {
                int n = ar.read(buf, 0, buf.length);
                if (n < 0) throw new IllegalStateException("read " + n);
                if (n == 0) continue;
                if (paused) continue;   // 일시정지 중 소리는 버림 (마이크는 그대로 열어 둠: 다시 열다 실패하지 않게)
                int max = 0;
                for (int i = 0; i < n; i++) { int v = Math.abs(buf[i]); if (v > max) max = v; }
                amp = Math.min(32767, max);
                listen(buf, n);
                feed(buf, n, false);
                drain(info, false);
                long now = System.currentTimeMillis();
                if (now - flushedAt >= 1000) { out.flush(); flushedAt = now; }
            }
            feed(buf, 0, true);
            drain(info, true);
        } catch (Throwable e) {
            failed = "녹음이 멈췄어요 (" + e.getClass().getSimpleName() + ")";
        } finally {
            try { out.flush(); out.close(); } catch (Throwable ignored) { }
            try { ar.stop(); } catch (Throwable ignored) { }
            try { ar.release(); } catch (Throwable ignored) { }
            try { codec.stop(); } catch (Throwable ignored) { }
            try { codec.release(); } catch (Throwable ignored) { }
        }
        if (failed != null && !stop && onError != null) onError.failed(failed);
    }

    /** 표본을 인코더에 (입력 칸보다 크면 나눠서). eos면 끝 표시만 */
    private void feed(short[] buf, int n, boolean eos) throws java.io.IOException {
        int done = 0, waits = 0;
        do {
            int idx = codec.dequeueInputBuffer(eos ? 100_000 : 20_000);
            if (idx < 0) {
                if (eos) return;
                // 인코더가 밀림: 나온 것을 먼저 빼고 다시 (2초 넘게 안 받으면 멈춘 것으로)
                if (++waits > 100) throw new IllegalStateException("encoder stuck");
                drain(new MediaCodec.BufferInfo(), false);
                continue;
            }
            ByteBuffer in = codec.getInputBuffer(idx);
            in.clear();
            in.order(ByteOrder.LITTLE_ENDIAN);   // 인코더는 기기 순서(리틀 엔디언) PCM
            int take = eos ? 0 : Math.min(n - done, in.remaining() / 2);
            for (int i = 0; i < take; i++) in.putShort(buf[done + i]);
            long pts = samples * 1_000_000L / RATE;
            samples += take;
            done += take;
            codec.queueInputBuffer(idx, 0, take * 2, pts, eos ? MediaCodec.BUFFER_FLAG_END_OF_STREAM : 0);
        } while (!eos && done < n);
    }

    /** 줄인 소리를 ADTS 머리를 붙여 파일에 */
    private void drain(MediaCodec.BufferInfo info, boolean eos) throws java.io.IOException {
        long until = System.currentTimeMillis() + 2000;
        while (true) {
            int idx = codec.dequeueOutputBuffer(info, eos ? 20_000 : 0);
            if (idx == MediaCodec.INFO_TRY_AGAIN_LATER) {
                if (!eos || System.currentTimeMillis() > until) return;
                continue;
            }
            if (idx < 0) continue;   // 형식 바뀜 등
            ByteBuffer o = codec.getOutputBuffer(idx);
            boolean end = (info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0;
            if ((info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0 && info.size > 0 && o != null) {
                byte[] frame = new byte[info.size];
                o.position(info.offset);
                o.get(frame, 0, info.size);
                out.write(adts(info.size));
                out.write(frame);
            }
            codec.releaseOutputBuffer(idx, false);
            if (end) return;
        }
    }

    /** AAC-LC 48kHz 모노 프레임 하나의 ADTS 머리 (7바이트, CRC 없음) */
    static byte[] adts(int size) {
        int len = size + 7, profile = 2, freq = 3, chan = 1;   // 48000Hz = 3번
        return new byte[]{
                (byte) 0xFF, (byte) 0xF1,
                (byte) (((profile - 1) << 6) | (freq << 2) | (chan >> 2)),
                (byte) (((chan & 3) << 6) | (len >> 11)),
                (byte) ((len & 0x7FF) >> 3),
                (byte) (((len & 7) << 5) | 0x1F),
                (byte) 0xFC};
    }

    /** 48kHz → 16kHz(셋씩 평균)로 줄여 둥근 버퍼에, 0.05초(800개)마다 음정 계산 */
    private void listen(short[] buf, int n) {
        for (int i = 0; i + 2 < n; i += 3) {
            float s = (buf[i] + buf[i + 1] + buf[i + 2]) / (3 * 32768f);
            split.add(s);
            ring[ringPos] = s;
            ringPos = (ringPos + 1) % ring.length;
            if (++sinceHop >= LivePitch.HOP) {
                sinceHop = 0;
                double m = pitch.frame(ring, ringPos);
                note = m;
                synchronized (hist) {
                    System.arraycopy(hist, 1, hist, 0, HIST - 1);
                    hist[HIST - 1] = (short) (m == m ? Math.round(m * 10) : 0);
                    if (logN == log.length) log = java.util.Arrays.copyOf(log, logN * 2);
                    log[logN++] = hist[HIST - 1];
                }
            }
        }
    }
}
