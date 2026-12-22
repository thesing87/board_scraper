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
 * - 1.71부터 새 방식일 때 곡을 저절로 나눔 (SongSplit): 곡이 끝나면 '곡 사이', 새 노래가 들리면 새 곡 표시. '여기서 나누기'와
 *   '아직 안 끝났어요'로 바로잡음. 전에 부른 곡이면 부르는 동안 제목도 (SongNames). 올린 뒤 서버가 전체를 보고 다시 나눔 (누른 자리는 지킴)
 * - 한 곡이라도 부른 뒤 10분 동안 조용하면 소리 나는 알림을 띄우고, 1분 안에 '계속 녹음'을 안 누르면 녹음을 끝냄
 * - 녹음마다 곁 파일(.json: 시작 시각·곡 경계·제목·누른 자리·상태)을 같이 두고, 끝나면 KaraokeUpload가 NAS로 올림
 * - 알림바·잠금 화면: 녹음 시간(흐르는 시계)·n번째 곡과 제목·곡 사이, 단추 '여기서 나누기 · 일시정지(계속) · 녹음 끝'. 누르면 노래 탭
 * 페이지는 MainActivity의 Bridge(karaokeState·karaokeNext…)로 이 서비스를 부름 (같은 프로세스라 정적 메서드로)
 */
public class KaraokeRecorder extends Service {
    static final String CHANNEL = "karaoke_rec";
    static final int NOTIFY_ID = 7300;
    static final int BITRATE = 128000, RATE = 48000;
    static final long BYTES_PER_HOUR = BITRATE / 8L * 3600L;
    /** 녹음을 시작하려면 이만큼은 비어 있어야 함 */
    static final long MIN_FREE = 200L * 1024 * 1024;
    private static final String ACTION_START = "start", ACTION_NEXT = "next", ACTION_PAUSE = "pause", ACTION_RESUME = "resume", ACTION_STOP = "stop", ACTION_KEEP = "keep";
    /** 이만큼 조용하면 알리고, 그 뒤 이만큼 더 기다렸다가 녹음을 끝냄 (초, 녹음 시간으로) */
    static final double QUIET_END = 600, QUIET_GRACE = 60;
    /** 저절로 나눈 지 이만큼(초) 안에 '여기서 나누기'를 누르면 같은 자리를 누른 것으로 봄 (웹 karaoke.js도 같은 수) */
    static final double JUST_SPLIT = 45;
    static final String ALERT_CHANNEL = "karaoke_alert";
    static final int ALERT_ID = 7310;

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
    // 저절로 나누기 (새 방식일 때만)
    private JSONArray joins = new JSONArray();   // '아직 안 끝났어요'를 누른 자리 (초)
    private int phase = SongSplit.WAIT;
    private double firstAt;                      // 첫 노래가 들린 때 (첫 곡 표시는 늘 0초부터)
    private double since;                        // 지금 상태(기다림·노래·곡 사이)가 시작한 때 (녹음 안 초)
    private double endAt = -1, keepFrom;         // 조용해서 끝낼 때 · 이때부터 다시 셈 (녹음 안 초)
    private boolean toldWait;                    // 첫 곡을 못 찾았다고 알렸음
    private SongNames names;
    private final android.os.Handler ui = new android.os.Handler(android.os.Looper.getMainLooper());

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

    /** {recording, paused, elapsed, amp, songs: [{at, title, by: hand|auto, named: auto(저절로 넣은 제목), end: 곡 사이가 시작한 때}], started_at, client,
     *  (새 방식이면) note: 지금 음(MIDI, 없으면 null), pitch: 최근 5초 음×10, phase: wait|song|gap, since: 그 상태가 시작한 초,
     *  first: 첫 노래가 들린 초, name: 제목 알아보기 look|new|none (SongNames.status), ending: 조용해서 끝내기까지 남은 초(없으면 -1)} */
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
                    o.put("phase", r.phase == SongSplit.WAIT ? "wait" : r.phase == SongSplit.GAP ? "gap" : "song").put("since", r.since)
                            .put("first", r.firstAt).put("name", r.names == null ? "none" : r.names.status(r.songs.length() - 1))
                            .put("ending", r.endAt < 0 ? -1 : Math.max(0, Math.round(r.endAt - r.elapsedMs() / 1000.0)));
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

    /** 아직 안 끝났어요: 곡 사이로 본 것을 되돌림 */
    static void notYet() {
        synchronized (LOCK) {
            if (running != null) running.undoGap();
        }
    }

    /** 조용해서 끝내려던 것을 미룸 */
    static void keep() {
        synchronized (LOCK) {
            if (running != null) running.keepOn();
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
                running.songs.getJSONObject(index).put("title", t.length() > 60 ? t.substring(0, 60) : t).put("named", "hand");
                running.saveMeta("recording");
                running.notifyNow();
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
            } else if (ACTION_KEEP.equals(action)) {
                keepOn();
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
        joins = new JSONArray();
        phase = SongSplit.WAIT;
        since = 0;
        endAt = -1;
        keepFrom = 0;
        toldWait = false;
        firstAt = 0;
        auto = false;
        if (pcm != null) names = new SongNames(this, this::named);
        activeMs = 0;
        resumedAt = SystemClock.elapsedRealtime();
        paused = false;
        running = this;
        saveMeta("recording");
        notifyNow();
        if (pcm != null) ui.postDelayed(this::tick, 5000);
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
            KaraokePcm p = KaraokePcm.open(source, out, heard, why -> new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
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
            if (pcm != null) {
                // 첫 곡을 기다리는 중이면 '지금 시작': 새 곡이 아니라 첫 곡이 시작된 것으로
                boolean waiting = phase == SongSplit.WAIT;
                if (!waiting && at - last.optDouble("at") < ("auto".equals(last.optString("by")) ? JUST_SPLIT : 1.0)) return;
                pcm.split.mark();
                phase = SongSplit.SONG;
                since = at;
                keepOn();
                if (waiting) {
                    firstAt = at;
                    notifyNow();
                    return;
                }
            }
            if (at - last.optDouble("at") < 1.0) return;   // 두 번 눌림
            songs.put(new JSONObject().put("at", at).put("title", "").put("by", "hand"));
            saveMeta("recording");
            notifyNow();
        } catch (Exception ignored) {
        }
    }

    // ==========================================
    // 저절로 나누기 (1.71부터)
    // ==========================================
    /** 녹음 스레드가 찾은 것 → 화면 스레드에서 (녹음을 멈추지 않게). 그 사이 사람이 눌렀으면(gen) 버림 */
    private final SongSplit.Listener heard = new SongSplit.Listener() {
        @Override
        public void song(int gen, double at, boolean first, boolean split) {
            ui.post(() -> {
                synchronized (LOCK) {
                    if (running == KaraokeRecorder.this && pcm != null && pcm.split.gen() == gen) heardSong(at, first, split);
                }
            });
        }

        @Override
        public void gap(int gen, double at) {
            ui.post(() -> {
                synchronized (LOCK) {
                    if (running == KaraokeRecorder.this && pcm != null && pcm.split.gen() == gen) heardGap(at);
                }
            });
        }
    };

    private void heardSong(double at, boolean first, boolean split) {
        try {
            JSONObject last = songs.getJSONObject(songs.length() - 1);
            if (split) songs.put(new JSONObject().put("at", at).put("title", "").put("by", "auto"));
            else last.remove("end");
            phase = SongSplit.SONG;
            if (first) firstAt = at;
            since = split ? at : begun();
            saveMeta("recording");
            notifyNow();
        } catch (Exception ignored) {
        }
    }

    private void heardGap(double at) {
        try {
            songs.getJSONObject(songs.length() - 1).put("end", at);
            phase = SongSplit.GAP;
            since = at;
            saveMeta("recording");
            notifyNow();
        } catch (Exception ignored) {
        }
    }

    /** 지금 곡이 시작한 때 (첫 곡은 노래가 들린 때) */
    private double begun() {
        double at = songs.length() == 0 ? 0 : songs.optJSONObject(songs.length() - 1).optDouble("at");
        return songs.length() == 1 ? firstAt : at;
    }

    private void undoGap() {
        if (pcm == null || phase != SongSplit.GAP) return;
        try {
            pcm.split.resume();
            joins.put(Math.round(elapsedMs() / 100.0) / 10.0);
            songs.getJSONObject(songs.length() - 1).remove("end");
            phase = SongSplit.SONG;
            since = begun();
            keepOn();
            saveMeta("recording");
            notifyNow();
        } catch (Exception ignored) {
        }
    }

    /** 저절로 맞힌 제목 (사람이 쓴 제목은 그대로) */
    private void named(int index, String title) {
        synchronized (LOCK) {
            if (running != this || index >= songs.length()) return;
            try {
                JSONObject s = songs.getJSONObject(index);
                if (!s.optString("title").isEmpty() || "hand".equals(s.optString("named"))) return;
                s.put("title", title).put("named", "auto");
                saveMeta("recording");
                notifyNow();
            } catch (Exception ignored) {
            }
        }
    }

    /** 5초마다: 지금 곡의 제목을 맞혀 보고, 오래 조용하면 알리고 끝냄 */
    private void tick() {
        synchronized (LOCK) {
            if (running != this || pcm == null) return;
            ui.postDelayed(this::tick, 5000);
            if (paused) return;
            double now = pcm.split.seconds(), quiet = Math.min(pcm.split.quietSeconds(), now - keepFrom);
            JSONObject s = songs.optJSONObject(songs.length() - 1);
            if (phase == SongSplit.SONG && s != null && s.optString("title").isEmpty() && !"hand".equals(s.optString("named"))) {
                names.check(songs.length() - 1, pcm.pitchFrom(since));
            }
            if (phase == SongSplit.WAIT) {
                if (now - keepFrom >= QUIET_END && !toldWait) {
                    toldWait = true;
                    alert("아직 노래가 안 들려요", "녹음은 계속하고 있어요. 안 부르면 녹음을 끝내 주세요");
                }
            } else if (quiet < QUIET_END) {
                if (endAt >= 0) keepOn();   // 다시 소리가 남
            } else if (endAt < 0) {
                endAt = elapsedMs() / 1000.0 + QUIET_GRACE;
                alert("10분 동안 노래가 없어요", "1분 뒤 녹음을 끝낼게요. 더 부를 거면 '계속 녹음'을 눌러 주세요");
            } else if (elapsedMs() / 1000.0 >= endAt) {
                finish();
            }
        }
    }

    private void keepOn() {
        endAt = -1;
        keepFrom = pcm == null ? 0 : pcm.split.seconds();
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm != null) nm.cancel(ALERT_ID);
    }

    /** 소리 나는 알림 (계속 녹음 · 녹음 끝) */
    private void alert(String title, String text) {
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm == null) return;
        NotificationChannel ch = new NotificationChannel(ALERT_CHANNEL, "노래 녹음 확인", NotificationManager.IMPORTANCE_HIGH);
        ch.setDescription("오래 조용할 때 녹음을 끝낼지 소리로 알려요");
        ch.setShowBadge(false);
        nm.createNotificationChannel(ch);
        Icon icon = Icon.createWithResource(this, R.drawable.ic_tab_song);
        nm.notify(ALERT_ID, new Notification.Builder(this, ALERT_CHANNEL)
                .setSmallIcon(R.drawable.ic_tab_song).setColor(0xFFDC2626)
                .setContentTitle(title).setContentText(text).setStyle(new Notification.BigTextStyle().bigText(text))
                .setCategory(Notification.CATEGORY_REMINDER).setVisibility(Notification.VISIBILITY_PUBLIC).setAutoCancel(true)
                .setContentIntent(open())
                .addAction(new Notification.Action.Builder(icon, "계속 녹음", action(ACTION_KEEP, 7305)).build())
                .addAction(new Notification.Action.Builder(icon, "녹음 끝", action(ACTION_STOP, 7304)).build())
                .build());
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
        keepOn();
        ui.removeCallbacksAndMessages(null);
        if (names != null) {
            names.close();
            names = null;
        }
        auto = pcm != null;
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

    private boolean auto;   // 저절로 나눈 녹음 (녹음을 닫은 뒤에도 알게)

    private void saveMeta(String state) {
        if (meta == null) return;
        try {
            JSONObject old = KaraokeUpload.readMeta(meta);
            JSONObject o = new JSONObject().put("client", client).put("started_at", startedAt)
                    .put("title", old == null ? "" : old.optString("title", ""))
                    .put("songs", songs).put("joins", joins).put("auto", auto || pcm != null).put("duration", Math.round(elapsedMs() / 100.0) / 10.0)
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
        ch.setDescription("녹음하는 동안 알림바에 떠 있어요 (여기서 나누기·일시정지·녹음 끝)");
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

    /** 누르면 노래 탭 */
    private PendingIntent open() {
        Intent open = new Intent(this, MainActivity.class).putExtra(MainActivity.EXTRA_TAB, MainActivity.TAB_SONG)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(this, 7301, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private Notification build() {
        long ms = elapsedMs();
        int n = Math.max(1, songs.length());
        boolean split = pcm != null, wait = split && phase == SongSplit.WAIT, gap = split && phase == SongSplit.GAP;
        String name = songs.length() == 0 ? "" : songs.optJSONObject(songs.length() - 1).optString("title");
        String song = n + "번째 곡" + (name.isEmpty() ? "" : " · " + name);
        String title = running == null ? "녹음 준비 중" : paused ? "일시정지 · " + n + "번째 곡" : wait ? "첫 곡 기다리는 중" : gap ? "곡 사이 · 다음 곡을 기다려요"
                : split ? song : "녹음 중 · " + n + "번째 곡";
        String text = paused ? "녹음 " + clock(ms) + " · 계속 녹음을 누르면 이어서" : wait ? "반주가 나오면 1번째 곡으로 시작해요" : gap ? n + "번째 곡이 끝났어요" + (name.isEmpty() ? "" : " · " + name)
                : split ? "부르는 중 · 화면이 꺼져도 계속 녹음돼요" : "화면이 꺼져도 계속 녹음돼요";
        Notification.Builder b = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_tab_song)
                .setColor(0xFFDC2626)
                .setContentTitle(title)
                .setContentText(text)
                .setVisibility(Notification.VISIBILITY_PUBLIC)   // 잠금 화면에서도 곡과 단추가 보이게
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setCategory(Notification.CATEGORY_SERVICE)
                .setContentIntent(open());
        if (running != null && !paused) {
            b.setUsesChronometer(true).setShowWhen(true).setWhen(System.currentTimeMillis() - ms);
        } else {
            b.setShowWhen(false);
        }
        if (android.os.Build.VERSION.SDK_INT >= 31) b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        if (running != null) {
            Icon icon = Icon.createWithResource(this, R.drawable.ic_tab_song);
            b.addAction(new Notification.Action.Builder(icon, wait ? "지금 시작" : split ? "여기서 나누기" : "다음 곡", action(ACTION_NEXT, 7302)).build());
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
