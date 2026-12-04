package kr.home.ledgernotify;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Icon;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

/**
 * 알림바 고정 메모 (1.38부터): 메모 탭에서 '알림바'를 누른 메모를 이 휴대폰 알림바에 늘 떠 있게 (밀어도 안 지워지는 알림, 안드로이드 14부터는 지워질 수 있음).
 * 고정한 메모 id와 마지막 내용은 이 휴대폰에만 (Store.barMemos). 내용은 서버(/api/ledger/memo)에서 다시 읽어 바꿈:
 * 앱을 열 때·메모 화면이 바꿀 때·메모 알림이 올 때. 다 끝냈거나 지웠거나 더는 볼 수 없는 메모는 저절로 내림.
 * 휴대폰을 껐다 켜면(BootReceiver) 마지막 내용으로 다시 띄운 뒤 새로 읽음. 지워진 알림도 앱을 열 때 다시 띄움.
 * 1.39부터 위쪽 줄에 시각: 나에게 다시 알림(⏰) → 알림 시각(🔔, 반복이면 '매주' 등) → 없으면 쓴 시각
 * 1.48부터 모두에게: 고정 여부는 서버의 메모(bar)를 따름. 누가 고정하면 그 메모를 볼 수 있는 사람 모두의 알림바에 뜨고,
 * '모두에게서 내리기'는 서버로 보내 모두의 알림바에서 내림. 서버가 고정이 바뀔 때 소리 없는 데이터 알림(type bar)을 보내면 새로 읽음.
 * 1.47까지 이 휴대폰에만 고정했던 것(Store.barLegacy)은 처음 새로 읽을 때 한 번 서버로 올려 모두의 고정으로
 * 1.49부터 '나에게만' 고정(서버 bar_mine, 내 휴대폰들에만)도: 알림 단추가 '알림바에서 내리기'(내 것만), 모두에게 고정은 '모두에게서 내리기'.
 * 내용의 a: 모두에게 고정인지
 */
final class BarMemos {
    static final String CHANNEL = "memo_bar", TAG = "memo_bar";

    private BarMemos() {
    }

    /** 고정한 메모 id들 */
    static List<Integer> ids(Context c) {
        List<Integer> out = new ArrayList<>();
        Iterator<String> it = new Store(c).barMemos().keys();
        while (it.hasNext()) {
            try {
                out.add(Integer.parseInt(it.next()));
            } catch (NumberFormatException ignored) {
            }
        }
        return out;
    }

    /** 페이지가 서버에 고정·내리기를 보낸 뒤: 바로 자리만 띄우거나 내리고(내용은 페이지가 준 것) 서버에서 새로 읽음 */
    static void pin(Context c, int id, boolean on, String title, String body) {
        Store s = new Store(c);
        JSONObject all = s.barMemos();
        try {
            if (on) all.put(String.valueOf(id), new JSONObject().put("t", title == null ? "메모" : title).put("b", body == null ? "" : body));
            else all.remove(String.valueOf(id));
        } catch (Exception ignored) {
        }
        s.setBarMemos(all);
        if (on) show(c, id, all.optJSONObject(String.valueOf(id)));
        else cancel(c, id);
        refresh(c);
    }

    /** 이 고정 메모가 모두에게 고정인지 (마지막으로 알던 것, 모르면 모두에게로) */
    static boolean forAll(Context c, int id) {
        JSONObject v = new Store(c).barMemos().optJSONObject(String.valueOf(id));
        return v == null || v.optBoolean("a", true);
    }

    /** 알림의 '모두에게서 내리기'·'알림바에서 내리기'(나에게만 고정): 서버에서 고정을 풀고 여기서도 내림. 서버에 못 알리면 false (그대로 둠) */
    static boolean unpin(Context c, int id, boolean forAll) {
        try {
            if (!MemoAction.post(c, new JSONObject().put("action", "bar").put("id", id).put("on", false).put("scope", forAll ? "all" : "me"))) return false;
        } catch (Exception e) {
            return false;
        }
        Store s = new Store(c);
        JSONObject all = s.barMemos();
        all.remove(String.valueOf(id));
        s.setBarMemos(all);
        cancel(c, id);
        return true;
    }

    /** 마지막으로 알던 내용으로 모두 다시 띄움 (지워진 알림도) */
    static void showAll(Context c) {
        JSONObject all = new Store(c).barMemos();
        Iterator<String> it = all.keys();
        while (it.hasNext()) {
            String k = it.next();
            try {
                show(c, Integer.parseInt(k), all.optJSONObject(k));
            } catch (NumberFormatException ignored) {
            }
        }
    }

    /** 서버에서 새로 읽어 모두에게 고정된(bar) 지금 메모를 띄우고 내용을 바꾸며, 고정이 풀렸거나 끝낸 것은 내림 (따로 스레드에서) */
    static void refresh(Context c) {
        Context app = c.getApplicationContext();
        new Store(app).barLegacy();     // 1.47까지 이 휴대폰에만 고정했던 것을 먼저 기억 (아래에서 barMemos를 덮기 전에)
        new Thread(() -> {
            Store s = new Store(app);
            JSONArray legacy = s.barLegacy();
            if (legacy.length() > 0) {
                try {
                    if (MemoAction.post(app, new JSONObject().put("action", "bar-many").put("ids", legacy))) s.clearBarLegacy();
                } catch (Exception ignored) {
                }
            }
            JSONArray memos = fetch(app);
            if (memos == null) return;
            JSONObject all = s.barMemos(), next = new JSONObject();
            for (int i = 0; i < memos.length(); i++) {
                JSONObject m = memos.optJSONObject(i);
                if (m == null || !m.optBoolean("bar")) continue;
                try {
                    next.put(String.valueOf(m.optInt("id")), content(m));
                } catch (Exception ignored) {
                }
            }
            Iterator<String> it = all.keys();
            while (it.hasNext()) {
                String k = it.next();
                if (!next.has(k)) {
                    try {
                        cancel(app, Integer.parseInt(k));
                    } catch (NumberFormatException ignored) {
                    }
                }
            }
            s.setBarMemos(next);
            showAll(app);
        }, "bar-memos").start();
    }

    /** 메모 → 알림 내용 {t: 제목(체크리스트는 · 체크/전체), b: 남은 항목 또는 나머지 줄} */
    private static JSONObject content(JSONObject m) throws Exception {
        String title = m.optString("title", "").trim(), body = m.optString("body", "");
        if ("check".equals(m.optString("kind"))) {
            JSONArray items = m.optJSONArray("items");
            int n = items == null ? 0 : items.length(), done = 0;
            StringBuilder left = new StringBuilder();
            for (int i = 0; i < n; i++) {
                JSONObject it = items.getJSONObject(i);
                if (!it.isNull("checked_by")) {
                    done++;
                    continue;
                }
                if (left.length() > 0) left.append(" · ");
                left.append("☐ ").append(it.optString("text"));
            }
            return new JSONObject().put("t", (title.isEmpty() ? "체크리스트" : title) + " · " + done + "/" + n).put("b", left.toString()).put("s", when(m))
                    .put("a", m.optBoolean("bar_all", true));
        }
        if (title.isEmpty()) {
            String[] lines = body.trim().split("\n", 2);
            title = lines[0];
            body = lines.length > 1 ? lines[1].trim() : "";
        }
        return new JSONObject().put("t", title.isEmpty() ? "메모" : title).put("b", body).put("s", when(m)).put("a", m.optBoolean("bar_all", true));
    }

    /** 위쪽 줄의 시각: 나에게 다시 알림 → 알림 시각(+반복) → 쓴 시각 */
    private static String when(JSONObject m) {
        String snooze = m.isNull("snooze") ? "" : m.optString("snooze"), remind = m.isNull("remind_at") ? "" : m.optString("remind_at");
        if (!snooze.isEmpty()) return "⏰ " + label(snooze) + " 다시";
        if (!remind.isEmpty()) {
            String rep = m.optString("repeat", "");
            String r = "day".equals(rep) ? " · 매일" : "week".equals(rep) ? " · 매주" : "month".equals(rep) ? " · 매달" : "";
            return "🔔 " + label(remind) + r;
        }
        String made = m.optString("created_at", "");
        if (made.length() >= 16) return Integer.parseInt(made.substring(5, 7)) + "/" + Integer.parseInt(made.substring(8, 10)) + " " + made.substring(11, 16) + " 작성";
        return "";
    }

    /** 'yyyy-MM-dd HH:mm' → 오늘·내일 18:00, 이번 주는 요일, 그 밖은 12/20 (지난 날짜도 날짜로) */
    static String label(String s) {
        try {
            java.time.LocalDateTime t = java.time.LocalDateTime.parse(s.substring(0, 16).replace(' ', 'T'));
            long days = java.time.temporal.ChronoUnit.DAYS.between(java.time.LocalDate.now(), t.toLocalDate());
            String day = days == 0 ? "오늘" : days == 1 ? "내일" : days > 1 && days < 7 ? "일월화수목금토".charAt(t.getDayOfWeek().getValue() % 7) + ""
                    : t.getMonthValue() + "/" + t.getDayOfMonth();
            return day + " " + s.substring(11, 16);
        } catch (Exception e) {
            return s;
        }
    }

    private static void show(Context c, int id, JSONObject v) {
        if (v == null || !Notifier.allowed(c)) return;
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null) return;
        ensureChannel(nm);
        Intent open = new Intent(c, MainActivity.class).putExtra(MainActivity.EXTRA_TAB, MainActivity.TAB_MEMO)
                .putExtra(DutyPush.EXTRA_KIND, DutyPush.KIND_MEMO).putExtra(DutyPush.EXTRA_MEMO, String.valueOf(id))
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent pi = PendingIntent.getActivity(c, 900000 + id, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        String body = v.optString("b", "");
        boolean all = v.optBoolean("a", true);
        String kind = all ? "고정 메모" : "내 고정 메모";
        Notification.Builder b = new Notification.Builder(c, CHANNEL)
                .setSmallIcon(R.drawable.ic_notify)
                .setContentTitle(v.optString("t", "메모"))
                .setContentIntent(pi)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setSubText(v.optString("s", "").isEmpty() ? kind : kind + " · " + v.optString("s"))
                .addAction(new Notification.Action.Builder(Icon.createWithResource(c, R.drawable.ic_notify), all ? "모두에게서 내리기" : "알림바에서 내리기",
                        MemoAction.pending(c, id, MemoAction.UNPIN)).build());
        if (!body.isEmpty()) b.setContentText(body.replace('\n', ' ')).setStyle(new Notification.BigTextStyle().bigText(body));
        nm.notify(TAG, id, b.build());
    }

    private static void cancel(Context c, int id) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm != null) nm.cancel(TAG, id);
    }

    /** 소리·진동 없는 채널 (늘 떠 있는 것이라) */
    static void ensureChannel(NotificationManager nm) {
        if (nm.getNotificationChannel(CHANNEL) != null) return;
        NotificationChannel ch = new NotificationChannel(CHANNEL, "알림바 고정 메모", NotificationManager.IMPORTANCE_LOW);
        ch.setDescription("메모 탭에서 누군가 '알림바'를 누른 메모를 알림바에 늘 띄워 둬요");
        ch.setShowBadge(false);
        nm.createNotificationChannel(ch);
    }

    /** 지금 메모 목록 (가계부 로그인 쿠키로). 못 읽으면 null (그때는 아무것도 내리지 않음) */
    private static JSONArray fetch(Context c) {
        String origin = Store.origin(new Store(c).site());
        String cookie = DutyWidgets.cookie(c);
        if (origin.isEmpty() || cookie == null) return null;
        HttpURLConnection con = null;
        try {
            con = (HttpURLConnection) new URL(origin + "/api/ledger/memo").openConnection();
            con.setConnectTimeout(8000);
            con.setReadTimeout(10000);
            con.setRequestProperty("Cookie", cookie);
            con.setRequestProperty("Accept", "application/json");
            if (con.getResponseCode() != 200) return null;
            try (InputStream in = con.getInputStream()) {
                ByteArrayOutputStream buf = new ByteArrayOutputStream();
                byte[] chunk = new byte[8192];
                int n;
                while ((n = in.read(chunk)) > 0) buf.write(chunk, 0, n);
                return new JSONObject(buf.toString(StandardCharsets.UTF_8.name())).getJSONArray("memos");
            }
        } catch (Exception e) {
            return null;
        } finally {
            if (con != null) con.disconnect();
        }
    }
}
