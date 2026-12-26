package kr.home.ledgernotify;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Icon;

import com.google.firebase.FirebaseApp;
import com.google.firebase.messaging.FirebaseMessaging;
import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;

import org.json.JSONObject;

import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * 근무표·가계부 변경 알림 (FCM): 누가 근무표나 가계부 기록을 고치면 서버(duty_push.py·ledger_push.py)가 고친 사람을 뺀 모두에게 보냄.
 * 이 휴대폰의 FCM 토큰을 가계부 로그인과 함께, 어떤 알림을 받을지(duty·ledger)와 함께 서버에 등록해 둠 (로그아웃하면 서버에서 함께 지워짐).
 * 앱이 뒤에 있을 때는 시스템이 알림을 띄우고(채널 duty_change·ledger_change), 앱이 앞에 있을 때는 여기서 띄움.
 * 누르면 근무표 탭·가계부 탭.
 * 1.37부터 메모 알림(memo.py): 데이터만 오는 알림(제목·내용도 data에)을 여기서 띄우고, 정한 시각 알림에는 '확인 · 1시간 뒤 다시 · 내일 아침' 단추(MemoAction).
 * 종류(type: alarm·new·done)마다 이 휴대폰에서 켜고 끔. 누르면 메모 탭에서 그 메모
 */
public class DutyPush extends FirebaseMessagingService {
    static final String CHANNEL = "duty_change", LEDGER_CHANNEL = "ledger_change", MEMO_CHANNEL = "memo";
    static final String KIND_DUTY = "duty", KIND_LEDGER = "ledger", KIND_MEMO = "memo";
    /** 1.53부터: 확인 대기함에서 확정·버린 결제 (data ids '12,13') → 그 결제에 띄운 금액 인식 알림을 지움 (ledger_push.inbox_done) */
    static final String KIND_INBOX = "inbox";
    /** 1.61부터: 회원 한 사람에게 오는 주식·충전기 알림 (서버 user_push.py, 원래 관리자 말고 텔레그램이 없는 회원). 누르면 주식 탭·홈 */
    static final String USER_CHANNEL = "user_alert", KIND_STOCKS = "stocks", KIND_CHARGER = "charger", KIND_FUEL = "fuel";   // fuel(주유비)은 1.77부터
    /** 1.78부터: 회원가입 요청 (서버 signup_push.py, 원래 관리자에게만). '허락' 단추를 붙여 띄움 (SignupAction) */
    static final String KIND_SIGNUP = "signup";
    /** 메모 알림의 메모 id (알림을 누르면 MainActivity에 extras로 옴) */
    static final String EXTRA_MEMO = "memo_id";
    /** 알림 데이터 (시스템이 띄운 알림을 누르면 MainActivity에 그대로 extras로 옴) */
    static final String EXTRA_KIND = "kind";
    private static final long RESYNC_MS = 24L * 3600 * 1000;

    @Override
    public void onNewToken(String token) {
        Store s = new Store(this);
        s.setPushSent("");
        if (s.anyPushOn()) new Thread(() -> post(this, "push-token", token)).start();
    }

    @Override
    public void onMessageReceived(RemoteMessage m) {
        if (KIND_INBOX.equals(m.getData().get(EXTRA_KIND))) {
            Notifier.clearInbox(this, m.getData().get("ids"));
            return;
        }
        if (KIND_MEMO.equals(m.getData().get(EXTRA_KIND))) {
            // type bar (1.48부터): 누가 알림바 고정을 바꿨거나 고정 메모가 바뀜 → 알림 없이 알림바만 새로
            if (!"bar".equals(m.getData().get("type"))) showMemo(this, m);
            BarMemos.refresh(this);     // 알림바 고정 메모 내용도 새로 (1.38부터)
            return;
        }
        String kind = m.getData().get(EXTRA_KIND);
        if (KIND_SIGNUP.equals(kind)) {
            RemoteMessage.Notification n = m.getNotification();     // 앱을 막 올려 서버가 아직 예전 앱으로 알 때
            SignupAction.show(this, m.getData().get(SignupAction.EXTRA_USER), n != null ? n.getTitle() : m.getData().get("title"),
                    n != null ? n.getBody() : m.getData().get("body"));
            return;
        }
        if (KIND_STOCKS.equals(kind) || KIND_CHARGER.equals(kind) || KIND_FUEL.equals(kind)) {
            showUserAlert(this, m, kind);
            return;
        }
        boolean ledger = KIND_LEDGER.equals(kind);
        Store s = new Store(this);
        if (ledger ? !s.ledgerPushOn() : !s.dutyPushOn()) return;
        RemoteMessage.Notification n = m.getNotification();
        if (n == null || !Notifier.allowed(this)) return;
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm == null) return;
        ensureChannel(this);
        Intent open = new Intent(this, MainActivity.class).putExtra(MainActivity.EXTRA_TAB, ledger ? MainActivity.TAB_LEDGER : MainActivity.TAB_DUTY)
                .putExtra(EXTRA_KIND, ledger ? KIND_LEDGER : KIND_DUTY)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        int id = (int) (System.currentTimeMillis() & 0x7fffffff);
        PendingIntent pi = PendingIntent.getActivity(this, id, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        String body = n.getBody() == null ? "" : n.getBody();
        nm.notify(ledger ? KIND_LEDGER : KIND_DUTY, id, new Notification.Builder(this, ledger ? LEDGER_CHANNEL : CHANNEL)
                .setSmallIcon(R.drawable.ic_notify)
                .setContentTitle(n.getTitle())
                .setContentText(body.replace('\n', ' '))
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setContentIntent(pi)
                .setAutoCancel(true)
                .setShowWhen(true)
                .build());
        if (!ledger) DutyWidgets.refreshAll(this);
    }

    /** 주식·충전기·주유비 알림 (앱이 앞에 있을 때. 뒤에 있으면 시스템이 user_alert 채널로 띄움): 누르면 주식 탭·홈·주유비 탭 */
    private static void showUserAlert(Context c, RemoteMessage m, String kind) {
        RemoteMessage.Notification n = m.getNotification();
        if (n == null || !Notifier.allowed(c)) return;
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null) return;
        ensureChannel(c);
        Intent open = new Intent(c, MainActivity.class).putExtra(MainActivity.EXTRA_TAB,
                KIND_STOCKS.equals(kind) ? MainActivity.TAB_STOCK : KIND_FUEL.equals(kind) ? MainActivity.TAB_FUEL : MainActivity.TAB_HOME)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        int id = (int) (System.currentTimeMillis() & 0x7fffffff);
        PendingIntent pi = PendingIntent.getActivity(c, id, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        String body = n.getBody() == null ? "" : n.getBody();
        nm.notify(kind, id, new Notification.Builder(c, USER_CHANNEL)
                .setSmallIcon(R.drawable.ic_notify)
                .setContentTitle(n.getTitle())
                .setContentText(body.replace('\n', ' '))
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setContentIntent(pi)
                .setAutoCancel(true)
                .setShowWhen(true)
                .build());
    }

    /** 메모 알림: 이 종류를 켰을 때만. 정한 시각 알림이면 단추 셋. 같은 메모의 알림은 하나로 (새것이 바꿈) */
    private static void showMemo(Context c, RemoteMessage m) {
        java.util.Map<String, String> d = m.getData();
        String type = d.get("type") == null ? "alarm" : d.get("type");
        if (!new Store(c).memoOn(type) || !Notifier.allowed(c)) return;
        String title = d.get("title"), body = d.get("body");
        RemoteMessage.Notification n = m.getNotification();
        if (title == null && n != null) {   // 예전 방식(시스템 알림)으로 왔는데 앱이 앞에 있을 때
            title = n.getTitle();
            body = n.getBody();
        }
        if (title == null) return;
        if (body == null) body = "";
        int memoId = 0;
        try {
            memoId = Integer.parseInt(String.valueOf(d.get(EXTRA_MEMO)));
        } catch (NumberFormatException ignored) {
        }
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null) return;
        ensureChannel(c);
        int id = memoId > 0 ? memoId : (int) (System.currentTimeMillis() & 0x7fffffff);
        Intent open = new Intent(c, MainActivity.class).putExtra(MainActivity.EXTRA_TAB, MainActivity.TAB_MEMO)
                .putExtra(EXTRA_KIND, KIND_MEMO).putExtra(EXTRA_MEMO, String.valueOf(memoId))
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent pi = PendingIntent.getActivity(c, id, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification.Builder b = new Notification.Builder(c, MEMO_CHANNEL)
                .setSmallIcon(R.drawable.ic_notify)
                .setContentTitle(title)
                .setContentText(body.replace('\n', ' '))
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setContentIntent(pi)
                .setAutoCancel(true)
                .setShowWhen(true);
        if ("alarm".equals(type) && memoId > 0) {
            Icon icon = Icon.createWithResource(c, R.drawable.ic_notify);
            b.addAction(new Notification.Action.Builder(icon, "확인", MemoAction.pending(c, memoId, MemoAction.READ)).build());
            b.addAction(new Notification.Action.Builder(icon, "1시간 뒤 다시", MemoAction.pending(c, memoId, MemoAction.HOUR)).build());
            b.addAction(new Notification.Action.Builder(icon, "내일 아침", MemoAction.pending(c, memoId, MemoAction.MORNING)).build());
        }
        nm.notify(MemoAction.TAG, id, b.build());
    }

    /** 알림 채널 (앱을 켤 때 만들어 둠: 앱이 뒤에 있을 때 시스템이 이 채널로 띄움) */
    static void ensureChannel(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null) return;
        // 두 채널은 1.70에서 이름을 바꿈: 이미 있으면 이름·설명만 바뀜 (사람이 고친 소리·중요도는 그대로)
        NotificationChannel duty = new NotificationChannel(CHANNEL, "다른 사람이 근무표를 고치면", NotificationManager.IMPORTANCE_HIGH);
        duty.setDescription("다른 사람이 근무표를 고치면 알려 줘요");
        nm.createNotificationChannel(duty);
        NotificationChannel book = new NotificationChannel(LEDGER_CHANNEL, "다른 사람이 가계부를 고치면", NotificationManager.IMPORTANCE_HIGH);
        book.setDescription("다른 사람이 가계부에 기록을 넣거나 고치거나 지우면 알려 줘요");
        nm.createNotificationChannel(book);
        if (nm.getNotificationChannel(MEMO_CHANNEL) == null) {
            NotificationChannel ch = new NotificationChannel(MEMO_CHANNEL, "메모 알림", NotificationManager.IMPORTANCE_HIGH);
            ch.setDescription("정한 시각의 메모, 나에게 온 새 메모, 다 끝낸 체크리스트를 알려 줘요");
            nm.createNotificationChannel(ch);
        }
        // 1.77에서 이름에 주유비를 더함
        NotificationChannel mine = new NotificationChannel(USER_CHANNEL, "주식·충전기·주유비 알림", NotificationManager.IMPORTANCE_HIGH);
        mine.setDescription("내 주식 급등락·아침 현황, 등록한 충전기 빈자리, 정한 값보다 싸진 주유비를 알려 줘요");
        nm.createNotificationChannel(mine);
    }

    /** Firebase 설정(google-services.json)을 넣고 빌드했는지 */
    static boolean available(Context c) {
        try {
            return !FirebaseApp.getApps(c).isEmpty() || FirebaseApp.initializeApp(c) != null;
        } catch (Exception e) {
            return false;
        }
    }

    /** 앱을 켤 때·로그인한 뒤: 켜져 있으면 토큰을 서버에 등록 (같은 로그인·토큰이면 하루에 한 번만) */
    static void sync(Context c) {
        Context app = c.getApplicationContext();
        Store s = new Store(app);
        if (!s.anyPushOn() || DutyWidgets.cookie(app) == null || !available(app)) return;
        FirebaseMessaging.getInstance().getToken().addOnSuccessListener(token -> {
            String key = token + "|" + Integer.toHexString(String.valueOf(DutyWidgets.cookie(app)).hashCode())
                    + "|" + s.dutyPushOn() + "|" + s.ledgerPushOn() + "|" + s.memoPushOn() + "|bar|signup";
            if (key.equals(s.pushSent()) && System.currentTimeMillis() - s.pushSentAt() < RESYNC_MS) return;
            new Thread(() -> {
                if (post(app, "push-token", token)) s.setPushSent(key);
            }).start();
        });
    }

    /** 설정에서 근무표·가계부 알림을 켜거나 끔: 하나라도 켜져 있으면 받을 알림을 서버에 다시 알리고,
     *  둘 다 끄면 서버에서 이 휴대폰 토큰을 지움 (끈 동안은 알림이 안 옴) */
    static void changed(Context c) {
        Context app = c.getApplicationContext();
        Store s = new Store(app);
        s.setPushSent("");
        if (s.anyPushOn()) {
            sync(app);
            return;
        }
        if (!available(app)) return;
        FirebaseMessaging.getInstance().getToken().addOnSuccessListener(token ->
                new Thread(() -> post(app, "push-token-delete", token)).start());
    }

    /** /api/ledger/duty {action, token, duty, ledger, memo, bar, signup}. 서버가 받았으면 true */
    private static boolean post(Context c, String action, String token) {
        String origin = Store.origin(new Store(c).site());
        String cookie = DutyWidgets.cookie(c);
        if (origin.isEmpty() || cookie == null || token == null) return false;
        HttpURLConnection con = null;
        try {
            con = (HttpURLConnection) new URL(origin + "/api/ledger/duty").openConnection();
            con.setRequestMethod("POST");
            con.setDoOutput(true);
            con.setConnectTimeout(8000);
            con.setReadTimeout(10000);
            con.setRequestProperty("Content-Type", "application/json");
            con.setRequestProperty("Cookie", cookie);
            Store s = new Store(c);
            byte[] body = new JSONObject().put("action", action).put("token", token)
                    .put("duty", s.dutyPushOn()).put("ledger", s.ledgerPushOn()).put("memo", s.memoPushOn())
                    .put("bar", true)     // 1.48부터 알림바 새로 읽기 알림(type bar)을 받을 수 있음
                    .put("signup", true)  // 1.78부터 회원가입 알림에 '허락' 단추를 붙여 띄울 수 있음
                    .toString().getBytes(StandardCharsets.UTF_8);
            con.setFixedLengthStreamingMode(body.length);
            con.getOutputStream().write(body);
            return con.getResponseCode() == 200;
        } catch (Exception e) {
            return false;
        } finally {
            if (con != null) con.disconnect();
        }
    }
}
