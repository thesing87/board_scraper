package kr.home.ledgernotify;

import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.Looper;
import android.widget.Toast;

import org.json.JSONObject;

import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * 메모 알림의 단추 (1.37부터): '확인'(읽음), '1시간 뒤 다시', '내일 아침'(다음 아침 8시).
 * 알림바 고정 메모의 '모두에게서 내리기'(1.38부터, 1.48부터는 서버로 보내 모두의 알림바에서 내림),
 * 1.49부터 나에게만 고정한 메모는 '알림바에서 내리기'(서버에서 내 것만 내림).
 * 다시 알림은 누른 사람에게만 (서버 memo.py의 snooze). 앱을 열지 않고 가계부 로그인 쿠키로 서버에 알림
 */
public class MemoAction extends BroadcastReceiver {
    static final String READ = "read", HOUR = "hour", MORNING = "morning", UNPIN = "unpin";
    private static final String EXTRA_MEMO = "memo", EXTRA_WHAT = "what";
    static final String TAG = "memo";

    /** 알림 단추에 붙일 것 (메모·단추마다 따로) */
    static PendingIntent pending(Context c, int memoId, String what) {
        Intent i = new Intent(c, MemoAction.class).setAction("kr.home.ledgernotify.MEMO_" + what)
                .putExtra(EXTRA_MEMO, memoId).putExtra(EXTRA_WHAT, what);
        int code = memoId * 4 + (READ.equals(what) ? 1 : HOUR.equals(what) ? 2 : MORNING.equals(what) ? 3 : 0);
        return PendingIntent.getBroadcast(c, code, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    @Override
    public void onReceive(Context c, Intent intent) {
        int memoId = intent.getIntExtra(EXTRA_MEMO, 0);
        String what = intent.getStringExtra(EXTRA_WHAT);
        if (memoId <= 0 || what == null) return;
        if (UNPIN.equals(what)) {
            Context app = c.getApplicationContext();
            PendingResult done = goAsync();
            new Thread(() -> {
                boolean all = BarMemos.forAll(app, memoId);
                boolean ok = BarMemos.unpin(app, memoId, all);
                new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(app,
                        ok ? (all ? "모두의 알림바에서 내렸어요" : "알림바에서 내렸어요") : "서버에 알리지 못했어요 — 앱의 메모에서 내려 주세요", Toast.LENGTH_SHORT).show());
                done.finish();
            }, "memo-unpin").start();
            return;
        }
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm != null) nm.cancel(TAG, memoId);
        Context app = c.getApplicationContext();
        PendingResult done = goAsync();
        new Thread(() -> {
            boolean ok;
            try {
                JSONObject body = new JSONObject().put("id", memoId);
                if (READ.equals(what)) body.put("action", "read");
                else if (HOUR.equals(what)) body.put("action", "snooze").put("minutes", 60);
                else body.put("action", "snooze").put("at", "morning");
                ok = post(app, body);
            } catch (Exception e) {
                ok = false;
            }
            String text = READ.equals(what) ? (ok ? null : "확인을 서버에 알리지 못했어요")
                    : ok ? (HOUR.equals(what) ? "1시간 뒤에 다시 알려 줄게요" : "내일 아침 8시에 다시 알려 줄게요")
                    : "다시 알림을 정하지 못했어요 — 앱의 메모에서 해 주세요";
            if (text != null) new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(app, text, Toast.LENGTH_SHORT).show());
            done.finish();
        }, "memo-action").start();
    }

    /** /api/ledger/memo (가계부 로그인 쿠키로). 서버가 받았으면 true */
    static boolean post(Context c, JSONObject json) {
        String origin = Store.origin(new Store(c).site());
        String cookie = DutyWidgets.cookie(c);
        if (origin.isEmpty() || cookie == null) return false;
        HttpURLConnection con = null;
        try {
            con = (HttpURLConnection) new URL(origin + "/api/ledger/memo").openConnection();
            con.setRequestMethod("POST");
            con.setDoOutput(true);
            con.setConnectTimeout(8000);
            con.setReadTimeout(10000);
            con.setRequestProperty("Content-Type", "application/json");
            con.setRequestProperty("Cookie", cookie);
            byte[] body = json.toString().getBytes(StandardCharsets.UTF_8);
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
