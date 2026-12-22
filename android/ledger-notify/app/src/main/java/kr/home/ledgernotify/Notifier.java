package kr.home.ledgernotify;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

import org.json.JSONObject;

import java.text.NumberFormat;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 금액 인식 알림: 결제 알림을 가계부 확인 대기함에 넣으면 금액·가게를 휴대폰 알림으로 (설정에서 끔).
 * 인터넷이 안 돼 아직 못 보낸 결제도 알릴 수 있음 ('못 보낸 것도 알림', 처음엔 꺼짐). 같은 결제는 같은 알림 번호라
 * 나중에 보내지면 '못 보냄' 알림이 '넣음' 알림으로 바뀜. 누르면 앱의 가계부 확인 대기함이 열림
 * 1.54부터: 카드 탭에 실적을 정한 카드의 결제면 서버가 준 실적 한 줄(item.perf.line)을 붙이고, 이 결제로 실적을 채웠으면
 * (perf.reached) '🎉 … 실적 채움' 알림을 따로 띄움 (누르면 카드 탭)
 */
final class Notifier {
    /** 1.15부터 중요도 '높음'(팝업). 채널 중요도는 만든 뒤 앱이 못 바꿔서 새 이름으로 만들고 옛 채널은 지움 */
    static final String CHANNEL = "pay_amount_v2";
    private static final String OLD_CHANNEL = "pay_amount";
    static final String EXTRA_INBOX = "open_inbox";
    private static final String GROUP = "kr.home.ledgernotify.PAY";
    private static final int SUMMARY_ID = 1;
    private static final Pattern AMOUNT = Pattern.compile("(?<![\\d,])(\\d{1,3}(?:,\\d{3})+|\\d+)\\s*원");

    private Notifier() { }

    /** 안드로이드 13 이상은 알림 권한이 있어야 띄울 수 있음 (그 밖에는 앱 알림이 꺼져 있지 않으면) */
    static boolean allowed(Context c) {
        if (Build.VERSION.SDK_INT >= 33 && c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return false;
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        return nm != null && nm.areNotificationsEnabled();
    }

    /** 확인 대기함에 넣음: item = 서버가 답한 {inbox_id, amount, merchant, card, cancel, category} */
    static void saved(Context c, int id, JSONObject item) {
        Store s = new Store(c);
        s.rememberNotice(item == null ? 0 : item.optLong("inbox_id"), id);
        if (!s.alertOn() || item == null) return;
        show(c, id, title(item), body(item, perfLine(item, null)), false);
        reached(c, item);
    }

    /** 카드 실적 한 줄 (서버가 보낸 perf.line, 없으면 null). extra가 있으면 그 아래에 */
    private static String perfLine(JSONObject item, String extra) {
        JSONObject perf = item.optJSONObject("perf");
        String line = perf == null ? "" : clean(perf.optString("line", ""));
        if (line.isEmpty()) return extra;
        return "💳 " + line + (extra == null ? "" : "\n" + extra);
    }

    /** 이 결제로 카드 실적을 채움: 따로 알림 (금액 인식 알림과 묶지 않음, 누르면 카드 탭) */
    private static void reached(Context c, JSONObject item) {
        JSONObject perf = item.optJSONObject("perf");
        String text = perf == null ? "" : clean(perf.optString("reached", ""));
        if (text.isEmpty() || !allowed(c)) return;
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null) return;
        ensureChannel(nm);
        int nl = text.indexOf(" · ");
        String title = nl > 0 ? text.substring(0, nl) : text, body = nl > 0 ? text.substring(nl + 3) : "카드 탭에서 자세히 볼 수 있어요";
        Intent open = new Intent(c, MainActivity.class)
                .putExtra(MainActivity.EXTRA_TAB, MainActivity.TAB_CARD)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent pi = PendingIntent.getActivity(c, 7, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        nm.notify(idFor(item.optLong("inbox_id") * 31 + 7), new Notification.Builder(c, CHANNEL)
                .setSmallIcon(R.drawable.ic_notify)
                .setContentTitle(title)
                .setContentText(body)
                .setContentIntent(pi)
                .setAutoCancel(true)
                .setShowWhen(true)
                .build());
    }

    /**
     * 같은 결제의 다른 곳 알림과 묶음 (1.52부터): 새로 띄우지 않고 그 결제의 알림이 아직 떠 있으면 고침
     * (카드사 알림이 뒤에 왔으면 카드사 내용으로 + '🔗 네이버페이 알림과 같은 결제라 하나로'). 이미 지운 알림은 다시 띄우지 않음
     */
    static void merged(Context c, int id, JSONObject item) {
        Store s = new Store(c);
        long inbox = item.optLong("inbox_id");
        int shown = s.noticeFor(inbox);
        if (shown == 0) shown = id;
        s.rememberNotice(inbox, shown);
        if (!s.alertOn() || !isShowing(c, shown)) return;
        org.json.JSONArray m = item.optJSONArray("merged");
        List<String> names = new ArrayList<>();
        for (int i = 0; m != null && i < m.length(); i++) if (!names.contains(m.optString(i))) names.add(m.optString(i));
        show(c, shown, title(item), body(item, perfLine(item, names.isEmpty() ? null : "🔗 " + String.join("·", names) + " 알림과 같은 결제라 하나로")), true);
        reached(c, item);
    }

    /**
     * 확인 대기함에서 확정하거나 버린 결제 (1.53부터, 서버의 데이터 알림 ids '12,13'): 그 결제에 띄운 금액 인식 알림을 지움.
     * 묶음 알림('가계부 결제 N건')은 남은 수로 고치고, 하나도 안 남으면 지움
     */
    static void clearInbox(Context c, String ids) {
        if (ids == null || ids.isEmpty()) return;
        Store s = new Store(c);
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        boolean any = false;
        for (String part : ids.split(",")) {
            long inbox;
            try {
                inbox = Long.parseLong(part.trim());
            } catch (NumberFormatException e) {
                continue;
            }
            int shown = s.noticeFor(inbox);
            if (shown == 0) continue;
            s.forgetNotice(inbox);
            if (nm != null && shown != SUMMARY_ID) {
                nm.cancel(shown);
                any = true;
            }
        }
        if (any) updateSummary(c, nm, true);
    }

    private static boolean isShowing(Context c, int id) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null) return false;
        for (android.service.notification.StatusBarNotification n : nm.getActiveNotifications()) if (n.getId() == id) return true;
        return false;
    }

    private static String title(JSONObject item) {
        boolean cancel = item.optBoolean("cancel");
        String merchant = item.optString("merchant", "").trim();
        if ("null".equals(merchant)) merchant = "";
        return (cancel ? "취소 −" : "") + won(item.optLong("amount")) + (merchant.isEmpty() ? "" : " · " + merchant);
    }

    private static String body(JSONObject item, String extra) {
        List<String> parts = new ArrayList<>();
        String card = clean(item.optString("card", ""));
        if (!card.isEmpty()) parts.add(card);
        parts.add("확인 대기함에 넣음");
        String category = clean(item.optString("category", ""));
        if (!category.isEmpty()) parts.add("분류: " + category);
        return String.join(" · ", parts) + (extra == null ? "" : "\n" + extra);
    }

    /** 금액은 알아봤지만 아직 못 보냄 (인터넷이 안 될 때) */
    static void pending(Context c, int id, String text) {
        Store s = new Store(c);
        if (!s.alertOn() || !s.alertPendingOn()) return;
        Matcher m = AMOUNT.matcher(text == null ? "" : text);
        String amount = m.find() ? m.group(1) + "원" : "결제";
        show(c, id, amount + " 인식 · 아직 못 보냄", "인터넷이 연결되면 확인 대기함으로 보냅니다", false);
    }

    /** 같은 결제의 알림 번호 (줄에 넣은 시각으로). 요약 알림 번호(1)와 겹치지 않게 */
    static int idFor(long t) {
        int id = (int) (t ^ (t >>> 32)) & 0x7fffffff;
        return id <= SUMMARY_ID ? id + 2 : id;
    }

    /** quiet: 이미 떠 있는 알림을 고칠 때 (소리·팝업 없이) */
    private static void show(Context c, int id, String title, String body, boolean quiet) {
        if (!allowed(c)) return;
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null) return;
        ensureChannel(nm);
        nm.notify(id, base(c)
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setGroup(GROUP)
                .setOnlyAlertOnce(quiet)
                .build());
        updateSummary(c, nm, false);
    }

    /** 여러 건이 몰리면 하나로 묶음 ('가계부 결제 3건'). afterClear: 알림을 지운 뒤 — 남은 수로 소리 없이 고치고, 다 지웠으면 묶음도 지움 */
    private static void updateSummary(Context c, NotificationManager nm, boolean afterClear) {
        if (nm == null) return;
        int count = 0;
        boolean summary = false;
        for (android.service.notification.StatusBarNotification n : nm.getActiveNotifications()) {
            if (!GROUP.equals(n.getNotification().getGroup())) continue;
            if (n.getId() == SUMMARY_ID) summary = true;
            else count++;
        }
        if (afterClear && count == 0) {
            if (summary) nm.cancel(SUMMARY_ID);
            return;
        }
        if (count >= 2 || (afterClear && summary)) {
            nm.notify(SUMMARY_ID, base(c)
                    .setContentTitle("가계부 결제 " + count + "건")
                    .setContentText("확인 대기함을 확인해 주세요")
                    .setGroup(GROUP)
                    .setGroupSummary(true)
                    .setOnlyAlertOnce(afterClear)
                    .build());
        }
    }

    private static Notification.Builder base(Context c) {
        Intent open = new Intent(c, MainActivity.class)
                .putExtra(EXTRA_INBOX, true)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent pi = PendingIntent.getActivity(c, 0, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(c, CHANNEL)
                .setSmallIcon(R.drawable.ic_notify)
                .setContentIntent(pi)
                .setAutoCancel(true)
                .setShowWhen(true);
    }

    /** 앱을 켤 때: 예전 이름('금액 인식 알림')으로 만든 채널의 이름을 바꿈 */
    static void renameChannel(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm != null && nm.getNotificationChannel(CHANNEL) != null) ensureChannel(nm);
    }

    private static void ensureChannel(NotificationManager nm) {
        if (nm.getNotificationChannel(OLD_CHANNEL) != null) nm.deleteNotificationChannel(OLD_CHANNEL);
        // 이미 있으면 이름·설명만 바뀜 (사람이 고친 소리·중요도는 그대로)
        NotificationChannel ch = new NotificationChannel(CHANNEL, "결제가 들어오면", NotificationManager.IMPORTANCE_HIGH);
        ch.setDescription("결제를 확인 대기함에 넣으면 금액과 가게를 알려 줘요");
        nm.createNotificationChannel(ch);
    }

    private static String clean(String s) {
        s = s == null ? "" : s.trim();
        return "null".equals(s) ? "" : s;
    }

    static String won(long amount) {
        return NumberFormat.getIntegerInstance(Locale.KOREA).format(amount) + "원";
    }
}
