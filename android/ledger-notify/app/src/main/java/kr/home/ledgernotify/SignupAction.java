package kr.home.ledgernotify;

import android.app.KeyguardManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Icon;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * 회원가입 알림 (1.78부터, 서버 signup_push.py): 누가 가입을 요청하면 원래 관리자의 휴대폰에만 옴.
 * '허락' 단추는 앱을 열지 않고 그 자리에서 허락함 (잠긴 휴대폰에서는 잠금을 풀어야). 알림을 누르면 앱이 열리고 같은 내용의 창(MainActivity.openSignup).
 * 허락할 때까지 알림을 남겨 두고, 이미 다른 곳에서 허락했거나 지운 요청이면 알려 주고 지움
 */
public class SignupAction extends BroadcastReceiver {
    static final String CHANNEL = "signup", TAG = "signup";
    /** 기다리는 사람의 번호 (알림 데이터의 이름 그대로: 시스템이 띄운 알림을 누르면 MainActivity에 extras로 옴) */
    static final String EXTRA_USER = "user_id";
    static final String SHOW = "signup", APPROVE = "signup-approve";

    /** 서버의 답: code 200이면 됨, 400이면 이미 끝난 요청, 0이면 연결하지 못함 */
    static final class Reply {
        int code;
        JSONObject data = new JSONObject();

        boolean over() {
            return code == 200 || code == 400;
        }

        String message() {
            String m = data.optString("message");
            return !m.isEmpty() ? m : "서버에 알리지 못했어요. 잠시 뒤에 다시 눌러 주세요";
        }
    }

    static int userOf(Intent i) {
        String id = i.getStringExtra(EXTRA_USER);
        return id != null && id.matches("[1-9]\\d{0,8}") ? Integer.parseInt(id) : 0;
    }

    static void show(Context c, String user, String title, String body) {
        int id = user != null && user.matches("[1-9]\\d{0,8}") ? Integer.parseInt(user) : 0;
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (id == 0 || title == null || nm == null || !Notifier.allowed(c)) return;
        if (body == null) body = "";
        // 채널은 처음 올 때 만듦: 관리자가 아닌 가족의 휴대폰 설정에는 보이지 않게
        NotificationChannel ch = new NotificationChannel(CHANNEL, "회원가입 요청", NotificationManager.IMPORTANCE_HIGH);
        ch.setDescription("누가 회원가입을 하면 알려 줘요. 알림에서 바로 허락할 수 있어요");
        nm.createNotificationChannel(ch);
        Intent open = new Intent(c, MainActivity.class).putExtra(MainActivity.EXTRA_TAB, MainActivity.TAB_HOME)
                .putExtra(DutyPush.EXTRA_KIND, DutyPush.KIND_SIGNUP).putExtra(EXTRA_USER, String.valueOf(id))
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP).setAction("kr.home.ledgernotify.SIGNUP_" + id);
        PendingIntent openIt = PendingIntent.getActivity(c, id, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Intent yes = new Intent(c, SignupAction.class).setAction("kr.home.ledgernotify.SIGNUP_" + id).putExtra(EXTRA_USER, String.valueOf(id));
        Notification.Action.Builder approve = new Notification.Action.Builder(Icon.createWithResource(c, R.drawable.ic_notify), "허락",
                PendingIntent.getBroadcast(c, id, yes, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        if (Build.VERSION.SDK_INT >= 31) approve.setAuthenticationRequired(true);
        nm.notify(TAG, id, new Notification.Builder(c, CHANNEL)
                .setSmallIcon(R.drawable.ic_notify)
                .setContentTitle(title)
                .setContentText(body.replace('\n', ' '))
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setContentIntent(openIt)
                .addAction(approve.build())
                .setShowWhen(true)
                .build());
    }

    static void clear(Context c, int user) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm != null) nm.cancel(TAG, user);
    }

    @Override
    public void onReceive(Context c, Intent intent) {
        int user = userOf(intent);
        if (user == 0) return;
        Context app = c.getApplicationContext();
        KeyguardManager lock = app.getSystemService(KeyguardManager.class);
        if (lock != null && lock.isDeviceLocked()) {      // 안드로이드 11까지는 잠긴 화면에서도 단추가 눌림
            Toast.makeText(app, "잠금을 풀고 눌러 주세요", Toast.LENGTH_SHORT).show();
            return;
        }
        PendingResult done = goAsync();
        new Thread(() -> {
            Reply r = ask(app, APPROVE, user);
            if (r.over()) clear(app, user);
            new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(app, r.message(), Toast.LENGTH_LONG).show());
            done.finish();
        }, "signup-approve").start();
    }

    /** /api/ledger/admin {action, user_id} (가계부 로그인 쿠키로, 관리자인지는 서버가 봄) */
    static Reply ask(Context c, String action, int user) {
        Reply r = new Reply();
        String origin = Store.origin(new Store(c).site());
        String cookie = DutyWidgets.cookie(c);
        if (origin.isEmpty() || cookie == null) return r;
        HttpURLConnection con = null;
        try {
            con = (HttpURLConnection) new URL(origin + "/api/ledger/admin").openConnection();
            con.setRequestMethod("POST");
            con.setDoOutput(true);
            con.setConnectTimeout(4000);      // 알림의 단추는 10초 안에 끝내야 함
            con.setReadTimeout(5000);
            con.setRequestProperty("Content-Type", "application/json");
            con.setRequestProperty("Cookie", cookie);
            byte[] body = new JSONObject().put("action", action).put("user_id", user).toString().getBytes(StandardCharsets.UTF_8);
            con.setFixedLengthStreamingMode(body.length);
            con.getOutputStream().write(body);
            int code = con.getResponseCode();
            try (InputStream in = code < 400 ? con.getInputStream() : con.getErrorStream()) {
                ByteArrayOutputStream text = new ByteArrayOutputStream();
                byte[] buf = new byte[4096];
                for (int n; in != null && (n = in.read(buf)) > 0 && text.size() < 65536; ) text.write(buf, 0, n);
                r.data = new JSONObject(text.toString("UTF-8"));
            }
            r.code = code;
        } catch (Exception e) {
            r.data = new JSONObject();
        } finally {
            if (con != null) con.disconnect();
        }
        return r;
    }
}
