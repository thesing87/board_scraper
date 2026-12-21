package kr.home.ledgernotify;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.drawable.Icon;
import android.media.AudioManager;
import android.media.MediaRecorder;
import android.os.IBinder;
import android.os.SystemClock;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * 노래방 녹음 (1.42부터, '노래' 탭): 화면이 꺼져도 계속 녹음하는 포그라운드 서비스 (마이크 종류).
 * 한 번 갈 때 처음부터 끝까지 끊지 않고 녹음하고, '다음 곡'은 곡이 바뀐 자리(녹음 시간, 초)만 표시.
 * - 파일은 AAC(ADTS, .aac) 48kHz 모노 128kbps: 녹음 중 앱이 죽어도 그때까지는 들을 수 있는 형식 (1시간에 약 58MB)
 * - 1.65부터 소리를 직접 받아 줄여 씀(KaraokePcm): 같은 파일을 만들면서 지금 부르는 음을 계산해 녹음 중 화면에 줌.
 *   그 방식이 안 열리는 휴대폰은 예전처럼 MediaRecorder로 (음정 표시만 없음)
 * - 마이크는 휴대폰이 소리를 다듬지 않는 UNPROCESSED(되는 휴대폰) → CAMCORDER → MIC 순서 (통화용 MIC는 큰 소리를 자동으로 줄여 음악이 뭉개짐)
 * - 녹음마다 곁 파일(.json: 시작 시각·곡 경계·제목·상태)을 같이 두고, 끝나면 KaraokeUpload가 NAS로 올림
 * - 알림바: 녹음 시간(흐르는 시계)·n번째 곡, 단추 '다음 곡 · 일시정지(계속) · 녹음 끝'. 누르면 노래 탭
 * 페이지는 MainActivity의 Bridge(karaokeState·karaokeNext…)로 이 서비스를 부름 (같은 프로세스라 정적 메서드로)
 */
public class KaraokeRecorder extends Service {
    static final String CHANNEL = "karaoke_rec";
    static final int NOTIFY_ID = 7300;
    static final int BITRATE = 128000, RATE = 48000;
    static final long BYTES_PER_HOUR = BITRATE / 8L * 3600L;
    /** 녹음을 시작하려면 이만큼은 비어 있어야 함 */
    static final long MIN_FREE = 200L * 1024 * 1024;
    private static final String ACTION_START = "start", ACTION_NEXT = "next", ACTION_PAUSE = "pause", ACTION_RESUME = "resume", ACTION_STOP = "stop";

    private static final Object LOCK = new Object();
    private static KaraokeRecorder running;
    /** 녹음을 시작하지 못한 까닭 (페이지가 보여 줌) */
    static volatile String lastError = "";

    private MediaRecorder rec;     // 예전 방식 (새 방식이 안 열릴 때만)
    private KaraokePcm pcm;        // 새 방식: 소리를 직접 받아 AAC로 줄이며 음정 계산
    private File file, meta;
    private String client, startedAt;
    private JSONArray songs = new JSONArray();
    private long activeMs, resumedAt;
    private boolean paused;

    // ==========================================
    // 페이지(Bridge)가 부르는 것
    // ==========================================
    static void start(Context c) {
        lastError = "";
        Intent i = new Intent(c, KaraokeRecorder.class).setAction(ACTION_START);
        c.startForegroundService(i);
    }

    static boolean isRecording() {
        synchronized (LOCK) {
            return running != null;
        }
    }

    /** {recording, paused, elapsed, amp, songs, started_at, client, (새 방식이면) note: 지금 음(MIDI, 없으면 null), pitch: 최근 5초 음×10} */
    static JSONObject state() {
        JSONObject o = new JSONObject();
        synchronized (LOCK) {
            try {
                KaraokeRecorder r = running;
                o.put("recording", r != null);
                if (r == null) return o.put("error", lastError);
                o.put("paused", r.paused).put("elapsed", r.elapsedMs() / 1000.0).put("songs", new JSONArray(r.songs.toString()))
                        .put("started_at", r.startedAt).put("client", r.client);
                int amp = 0;
                try {
                    if (!r.paused && r.pcm != null) amp = r.pcm.amp();
                    else if (!r.paused && r.rec != null) amp = r.rec.getMaxAmplitude();
                } catch (Exception ignored) {
                }
                o.put("amp", amp);
                if (r.pcm != null) {
                    double m = r.pcm.note();
                    o.put("note", m == m ? Math.round(m * 100) / 100.0 : JSONObject.NULL);
                    JSONArray h = new JSONArray();
                    for (short v : r.pcm.history()) h.put(v);
                    o.put("pitch", h);
                }
            } catch (Exception ignored) {
            }
        }
        return o;
    }

    static void next() {
        synchronized (LOCK) {
            if (running != null) running.addSong();
        }
    }

    static void pause(boolean on) {
        synchronized (LOCK) {
            if (running != null) running.setPaused(on);
        }
    }

    static void setTitle(int index, String title) {
        synchronized (LOCK) {
            if (running == null || index < 0 || index >= running.songs.length()) return;
            try {
                String t = title == null ? "" : title.trim();
                running.songs.getJSONObject(index).put("title", t.length() > 60 ? t.substring(0, 60) : t);
                running.saveMeta("recording");
            } catch (Exception ignored) {
            }
        }
    }

    static void stop(Context c) {
        c.startService(new Intent(c, KaraokeRecorder.class).setAction(ACTION_STOP));
    }

    // ==========================================
    // 서비스
    // ==========================================
    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? null : intent.getAction();
        synchronized (LOCK) {
            if (ACTION_START.equals(action)) {
                if (running == null) begin();
                else startForegroundNow();   // startForegroundService를 불렀으면 늘 startForeground를 불러야 함
            } else if (running != this) {
                // 녹음이 없는데 알림 단추 등이 옴: 바로 끝
                stopSelf();
            } else if (ACTION_NEXT.equals(action)) {
                addSong();
            } else if (ACTION_PAUSE.equals(action)) {
                setPaused(true);
            } else if (ACTION_RESUME.equals(action)) {
                setPaused(false);
            } else if (ACTION_STOP.equals(action)) {
                finish();
            }
        }
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        synchronized (LOCK) {
            if (running == this) finish();
        }
        super.onDestroy();
    }

    private void begin() {
        ensureChannel(this);
        startForegroundNow();
        File dir = KaraokeUpload.dir(this);
        if (dir.getUsableSpace() < MIN_FREE) {
            lastError = "휴대폰 저장 공간이 모자라요 (200MB 넘게 비워 주세요)";
            quit();
            return;
        }
        Date now = new Date();
        startedAt = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(now);
        client = "rec-" + new SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(now) + "-" + Integer.toHexString((int) (Math.random() * 0xFFFF));
        file = new File(dir, client + ".aac");
        meta = new File(dir, client + ".json");
        pcm = openPcm(file);
        rec = pcm == null ? open(file) : null;
        if (pcm == null && rec == null) {
            if (lastError.isEmpty()) lastError = "마이크를 열지 못했어요 (다른 앱이 쓰고 있지 않은지 확인해 주세요)";
            //noinspection ResultOfMethodCallIgnored
            file.delete();
            quit();
            return;
        }
        songs = new JSONArray();
        try {
            songs.put(new JSONObject().put("at", 0).put("title", ""));
        } catch (Exception ignored) {
        }
        activeMs = 0;
        resumedAt = SystemClock.elapsedRealtime();
        paused = false;
        running = this;
        saveMeta("recording");
        notifyNow();
    }

    /** 마이크 종류 (차례로 열어 봄, 음정 연습 PracticeMic도 같이 씀) */
    static int[] sources(Context c) {
        AudioManager am = c.getSystemService(AudioManager.class);
        boolean unprocessed = am != null && "true".equals(am.getProperty(AudioManager.PROPERTY_SUPPORT_AUDIO_SOURCE_UNPROCESSED));
        return unprocessed
                ? new int[]{MediaRecorder.AudioSource.UNPROCESSED, MediaRecorder.AudioSource.CAMCORDER, MediaRecorder.AudioSource.MIC}
                : new int[]{MediaRecorder.AudioSource.CAMCORDER, MediaRecorder.AudioSource.MIC};
    }

    /** 새 방식으로 열어 봄. 도중에 멈추면 예전 MediaRecorder의 오류처럼 녹음을 끝냄 (그때까지 쓴 것은 올림) */
    private KaraokePcm openPcm(File out) {
        for (int source : sources(this)) {
            KaraokePcm p = KaraokePcm.open(source, out, why -> new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
                synchronized (LOCK) {
                    lastError = why;
                    if (running == this) finish();
                }
            }));
            if (p != null) return p;
        }
        return null;
    }

    /** 예전 방식: 마이크 종류를 차례로 열어 봄 */
    private MediaRecorder open(File out) {
        for (int source : sources(this)) {
            MediaRecorder r = android.os.Build.VERSION.SDK_INT >= 31 ? new MediaRecorder(this) : new MediaRecorder();
            try {
                r.setAudioSource(source);
                r.setOutputFormat(MediaRecorder.OutputFormat.AAC_ADTS);
                r.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
                r.setAudioSamplingRate(RATE);
                r.setAudioEncodingBitRate(BITRATE);
                r.setAudioChannels(1);
                r.setOutputFile(out.getAbsolutePath());
                r.setOnErrorListener((mr, what, extra) -> {
                    synchronized (LOCK) {
                        lastError = "녹음이 멈췄어요 (" + what + ")";
                        if (running == this) finish();
                    }
                });
                r.prepare();
                r.start();
                return r;
            } catch (Exception e) {
                lastError = e instanceof SecurityException ? "마이크 권한이 없어요" : "";
                try {
                    r.release();
                } catch (Exception ignored) {
                }
            }
        }
        return null;
    }

    private long elapsedMs() {
        return activeMs + (paused ? 0 : SystemClock.elapsedRealtime() - resumedAt);
    }

    private void addSong() {
        try {
            double at = Math.round(elapsedMs() / 100.0) / 10.0;
            JSONObject last = songs.getJSONObject(songs.length() - 1);
            if (at - last.optDouble("at") < 1.0) return;   // 두 번 눌림
            songs.put(new JSONObject().put("at", at).put("title", ""));
            saveMeta("recording");
            notifyNow();
        } catch (Exception ignored) {
        }
    }

    private void setPaused(boolean on) {
        if (on == paused || (rec == null && pcm == null)) return;
        try {
            if (on) {
                if (pcm != null) pcm.setPaused(true);
                else rec.pause();
                activeMs += SystemClock.elapsedRealtime() - resumedAt;
            } else {
                if (pcm != null) pcm.setPaused(false);
                else rec.resume();
                resumedAt = SystemClock.elapsedRealtime();
            }
            paused = on;
        } catch (Exception ignored) {
        }
        saveMeta("recording");
        notifyNow();
    }

    /** 녹음 끝: 파일을 닫고 곁 파일에 길이·크기를 적은 뒤 올리기를 맡김 */
    private void finish() {
        long ms = elapsedMs();
        if (pcm != null) {
            pcm.close();   // 남은 소리를 마저 써서 닫음
            pcm = null;
        }
        if (rec != null) {
            try {
                if (paused) rec.resume();
                rec.stop();
            } catch (Exception ignored) {
                // 너무 짧은 녹음 등: 그때까지 쓴 파일은 그대로 (ADTS라 들을 수 있음)
            }
            try {
                rec.release();
            } catch (Exception ignored) {
            }
            rec = null;
        }
        paused = false;
        activeMs = ms;
        resumedAt = SystemClock.elapsedRealtime();
        if (file != null && file.length() > 0) {
            saveMeta("done");
            KaraokeUpload.schedule(this);
        } else if (file != null) {
            //noinspection ResultOfMethodCallIgnored
            file.delete();
            //noinspection ResultOfMethodCallIgnored
            meta.delete();
        }
        running = null;
        quit();
    }

    private void quit() {
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }

    private void saveMeta(String state) {
        if (meta == null) return;
        try {
            JSONObject old = KaraokeUpload.readMeta(meta);
            JSONObject o = new JSONObject().put("client", client).put("started_at", startedAt)
                    .put("title", old == null ? "" : old.optString("title", ""))
                    .put("songs", songs).put("duration", Math.round(elapsedMs() / 100.0) / 10.0)
                    .put("state", state);
            KaraokeUpload.writeMeta(meta, o);
        } catch (Exception ignored) {
        }
    }

    // ==========================================
    // 알림바
    // ==========================================
    static void ensureChannel(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null || nm.getNotificationChannel(CHANNEL) != null) return;
        NotificationChannel ch = new NotificationChannel(CHANNEL, "노래 녹음", NotificationManager.IMPORTANCE_LOW);
        ch.setDescription("녹음하는 동안 알림바에 떠 있어요 (다음 곡·일시정지·녹음 끝)");
        ch.setShowBadge(false);
        nm.createNotificationChannel(ch);
    }

    private void startForegroundNow() {
        Notification n = build();
        if (android.os.Build.VERSION.SDK_INT >= 29) startForeground(NOTIFY_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
        else startForeground(NOTIFY_ID, n);
    }

    private void notifyNow() {
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm != null && running == this) nm.notify(NOTIFY_ID, build());
    }

    private PendingIntent action(String a, int code) {
        return PendingIntent.getService(this, code, new Intent(this, KaraokeRecorder.class).setAction(a),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private Notification build() {
        long ms = elapsedMs();
        int n = Math.max(1, songs.length());
        Intent open = new Intent(this, MainActivity.class).putExtra(MainActivity.EXTRA_TAB, MainActivity.TAB_SONG)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        Notification.Builder b = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_tab_song)
                .setColor(0xFFDC2626)
                .setContentTitle(running == null ? "녹음 준비 중" : (paused ? "일시정지 · " : "녹음 중 · ") + n + "번째 곡")
                .setContentText(paused ? "녹음 " + clock(ms) + " · 계속 녹음을 누르면 이어서" : "화면이 꺼져도 계속 녹음돼요")
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setCategory(Notification.CATEGORY_SERVICE)
                .setContentIntent(PendingIntent.getActivity(this, 7301, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        if (running != null && !paused) {
            b.setUsesChronometer(true).setShowWhen(true).setWhen(System.currentTimeMillis() - ms);
        } else {
            b.setShowWhen(false);
        }
        if (android.os.Build.VERSION.SDK_INT >= 31) b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        if (running != null) {
            Icon icon = Icon.createWithResource(this, R.drawable.ic_tab_song);
            b.addAction(new Notification.Action.Builder(icon, "다음 곡", action(ACTION_NEXT, 7302)).build());
            b.addAction(new Notification.Action.Builder(icon, paused ? "계속 녹음" : "일시정지", action(paused ? ACTION_RESUME : ACTION_PAUSE, 7303)).build());
            b.addAction(new Notification.Action.Builder(icon, "녹음 끝", action(ACTION_STOP, 7304)).build());
        }
        return b.build();
    }

    static String clock(long ms) {
        long s = ms / 1000;
        return String.format(Locale.US, "%02d:%02d:%02d", s / 3600, s % 3600 / 60, s % 60);
    }
}
