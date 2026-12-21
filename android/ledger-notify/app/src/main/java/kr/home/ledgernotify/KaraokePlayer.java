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
import android.media.MediaMetadata;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;

import org.json.JSONObject;

/**
 * 노래 재생 컨트롤러 (1.43부터): 노래 탭에서 녹음을 재생하면 휴대폰 기본 미디어 카드(알림바·잠금 화면)와
 * 이어폰·블루투스 단추로 조작. 소리는 노래 탭의 웹 화면(&lt;audio&gt;)이 내고, 이 서비스는
 * - 페이지가 알려 주는 재생 상태(karaokeMedia: 재생 중·곡 이름·녹음 이름·곡 안 위치·곡 길이)를 MediaSession과 알림에 보이고
 * - 누른 단추(재생·일시정지·이전/다음 곡·10초 앞뒤·위치 옮기기)를 MainActivity가 페이지에 넘김 (window.karaokeMediaCmd)
 * 재생 중(과 멈춘 뒤 10분)에는 포그라운드 서비스(미디어 재생)라 화면을 끄거나 다른 앱으로 가도 계속. 그 뒤 알림을 밀어서 닫을 수 있음
 * (닫으면 서비스 끝). 곡 끝에서 멈추기·빼낸 구간 건너뛰기는 페이지가 그대로 함
 */
public class KaraokePlayer extends Service {
    static final String CHANNEL = "karaoke_play";
    static final int NOTIFY_ID = 7400;
    private static final String ACTION_CMD = "cmd", EXTRA_CMD = "c", ACTION_DISMISS = "dismiss";
    static final String PLAY = "play", PAUSE = "pause", NEXT = "next", PREV = "prev", FWD = "fwd", BACK = "back", SEEK = "seek";

    /** 단추를 누르면 부를 것 (MainActivity가 노래 탭 페이지에 넘김) */
    interface Listener {
        void command(String cmd, double arg);
    }

    static volatile Listener listener;
    private static final Object LOCK = new Object();
    private static KaraokePlayer running;
    /** 마지막으로 받은 상태 (서비스가 막 시작했을 때 그림) */
    private static JSONObject last = new JSONObject();
    private static volatile boolean playing;

    private MediaSession session;
    private final Handler ui = new Handler(Looper.getMainLooper());

    static boolean isPlaying() {
        return playing;
    }

    /** 페이지가 알려 준 재생 상태 {playing, title, artist, position(초), duration(초)}. 재생 중인데 서비스가 없으면 시작 */
    static void update(Context c, JSONObject s) {
        synchronized (LOCK) {
            last = s;
            playing = s.optBoolean("playing");
            KaraokePlayer r = running;
            if (r != null) {
                r.ui.post(r::apply);
                return;
            }
        }
        if (!s.optBoolean("playing")) return;   // 멈춘 상태로는 새로 띄우지 않음
        try {
            c.startForegroundService(new Intent(c, KaraokePlayer.class));
        } catch (Exception ignored) {
            // 앱이 뒤에 있어 시작할 수 없음 (안드로이드 12부터): 앱으로 돌아오면 다시 알려 줌
        }
    }

    /** 재생할 것이 없어짐 (녹음을 지움·페이지를 다시 읽음 등) */
    static void stop(Context c) {
        synchronized (LOCK) {
            playing = false;
            if (running != null) running.ui.post(running::quit);
        }
    }

    // ==========================================
    // 서비스
    // ==========================================
    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        ensureChannel(this);
        session = new MediaSession(this, "karaoke");
        session.setCallback(new MediaSession.Callback() {
            @Override public void onPlay() { send(PLAY, 0); }
            @Override public void onPause() { send(PAUSE, 0); }
            @Override public void onSkipToNext() { send(NEXT, 0); }
            @Override public void onSkipToPrevious() { send(PREV, 0); }
            @Override public void onFastForward() { send(FWD, 0); }
            @Override public void onRewind() { send(BACK, 0); }
            @Override public void onSeekTo(long ms) { send(SEEK, ms / 1000.0); }
            @Override public void onStop() { send(PAUSE, 0); }
        }, ui);
        Intent open = new Intent(this, MainActivity.class).putExtra(MainActivity.EXTRA_TAB, MainActivity.TAB_SONG)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        session.setSessionActivity(PendingIntent.getActivity(this, 7401, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        session.setActive(true);
        synchronized (LOCK) {
            running = this;
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? null : intent.getAction();
        if (ACTION_DISMISS.equals(action)) {
            quit();
            return START_NOT_STICKY;
        }
        if (ACTION_CMD.equals(action)) send(intent.getStringExtra(EXTRA_CMD), 0);
        apply();   // startForegroundService로 시작했으면 바로 startForeground
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        synchronized (LOCK) {
            if (running == this) running = null;
        }
        if (session != null) {
            session.setActive(false);
            session.release();
        }
        super.onDestroy();
    }

    /** 최근 앱에서 밀어서 닫음: 앱을 끈 것이니 노래도 멈추고 재생기도 끝 (서비스가 살아 있으면 웹뷰 소리가 남음) */
    @Override
    public void onTaskRemoved(Intent rootIntent) {
        Listener l = listener;
        if (l != null) l.command(PAUSE, 0);
        quit();
        super.onTaskRemoved(rootIntent);
    }

    private void send(String cmd, double arg) {
        Listener l = listener;
        if (l == null) {
            // 앱 화면이 없어짐 (최근 앱에서 밀어서 닫음 등): 재생할 수 없으니 끝
            quit();
            return;
        }
        l.command(cmd, arg);
    }

    private void quit() {
        playing = false;
        stopForeground(STOP_FOREGROUND_REMOVE);
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm != null) nm.cancel(NOTIFY_ID);
        stopSelf();
    }

    /** 마지막 상태로 MediaSession·알림을 맞춤. 재생 중이면 포그라운드, 멈추면 밀어서 닫을 수 있는 알림 */
    private void apply() {
        JSONObject s;
        synchronized (LOCK) {
            s = last;
        }
        boolean on = s.optBoolean("playing");
        long pos = Math.round(s.optDouble("position", 0) * 1000), len = Math.round(s.optDouble("duration", 0) * 1000);
        session.setMetadata(new MediaMetadata.Builder()
                .putString(MediaMetadata.METADATA_KEY_TITLE, s.optString("title", "노래"))
                .putString(MediaMetadata.METADATA_KEY_ARTIST, s.optString("artist", ""))
                .putString(MediaMetadata.METADATA_KEY_ALBUM, "YeYe홈 노래")
                .putLong(MediaMetadata.METADATA_KEY_DURATION, Math.max(0, len))
                .build());
        session.setPlaybackState(new PlaybackState.Builder()
                .setActions(PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE | PlaybackState.ACTION_PLAY_PAUSE
                        | PlaybackState.ACTION_SKIP_TO_NEXT | PlaybackState.ACTION_SKIP_TO_PREVIOUS
                        | PlaybackState.ACTION_FAST_FORWARD | PlaybackState.ACTION_REWIND | PlaybackState.ACTION_SEEK_TO)
                .setState(on ? PlaybackState.STATE_PLAYING : PlaybackState.STATE_PAUSED, Math.max(0, pos), on ? 1f : 0f, SystemClock.elapsedRealtime())
                .build());
        Notification n = build(s, on);
        ui.removeCallbacks(detach);
        // 재생 중이거나 멈춘 지 10분이 안 됐으면 포그라운드 (멈추자마자 풀면 1분 뒤 시스템이 서비스를 끝내
        // 잠금 화면 카드·이어폰 단추가 사라졌음). 10분이 지나면 알림만 남김 (밀어서 닫으면 ACTION_DISMISS)
        if (android.os.Build.VERSION.SDK_INT >= 29) startForeground(NOTIFY_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        else startForeground(NOTIFY_ID, n);
        if (!on) ui.postDelayed(detach, PAUSE_KEEP_MS);
    }

    static final long PAUSE_KEEP_MS = 10 * 60 * 1000L;
    private final Runnable detach = () -> {
        if (playing) return;
        stopForeground(STOP_FOREGROUND_DETACH);
        NotificationManager nm = getSystemService(NotificationManager.class);
        JSONObject s;
        synchronized (LOCK) {
            s = last;
        }
        if (nm != null) nm.notify(NOTIFY_ID, build(s, false));
    };

    private PendingIntent cmd(String c, int code) {
        return PendingIntent.getService(this, code, new Intent(this, KaraokePlayer.class).setAction(ACTION_CMD).putExtra(EXTRA_CMD, c),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private Notification.Action action(int icon, String title, String c, int code) {
        return new Notification.Action.Builder(Icon.createWithResource(this, icon), title, cmd(c, code)).build();
    }

    private Notification build(JSONObject s, boolean on) {
        Notification.Builder b = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_tab_song)
                .setColor(0xFFDC2626)
                .setContentTitle(s.optString("title", "노래"))
                .setContentText(s.optString("artist", ""))
                .setContentIntent(session.getController().getSessionActivity())
                .setDeleteIntent(PendingIntent.getService(this, 7402, new Intent(this, KaraokePlayer.class).setAction(ACTION_DISMISS),
                        PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT))
                .setOngoing(on)
                .setShowWhen(false)
                .setOnlyAlertOnce(true)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setCategory(Notification.CATEGORY_TRANSPORT)
                .addAction(action(R.drawable.ic_media_prev, "이전 곡", PREV, 7410))
                .addAction(action(R.drawable.ic_media_back10, "10초 뒤로", BACK, 7411))
                .addAction(on ? action(R.drawable.ic_media_pause, "일시정지", PAUSE, 7412) : action(R.drawable.ic_media_play, "재생", PLAY, 7413))
                .addAction(action(R.drawable.ic_media_fwd10, "10초 앞으로", FWD, 7414))
                .addAction(action(R.drawable.ic_media_next, "다음 곡", NEXT, 7415))
                .setStyle(new Notification.MediaStyle().setMediaSession(session.getSessionToken()).setShowActionsInCompactView(0, 2, 4));
        if (android.os.Build.VERSION.SDK_INT >= 31) b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        return b.build();
    }

    static void ensureChannel(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null || nm.getNotificationChannel(CHANNEL) != null) return;
        NotificationChannel ch = new NotificationChannel(CHANNEL, "노래 재생", NotificationManager.IMPORTANCE_LOW);
        ch.setDescription("노래 탭에서 녹음을 재생하는 동안 알림바·잠금 화면의 재생 단추");
        ch.setShowBadge(false);
        nm.createNotificationChannel(ch);
    }
}
