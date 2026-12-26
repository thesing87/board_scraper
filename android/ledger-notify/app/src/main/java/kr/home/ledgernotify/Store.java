package kr.home.ledgernotify;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/** 앱 설정과 상태 (SharedPreferences 하나). 알림 받기·보내기·화면이 여러 스레드에서 쓰므로 모두 LOCK 안에서 */
final class Store {
    static final Object LOCK = new Object();
    static final int QUEUE_MAX = 200;       // 못 보내고 기다리는 알림 (넘치면 오래된 것부터 버림)
    static final int LOG_MAX = 1000;        // 화면의 '최근 알림' (1.62부터 한 달치, 많아도 이만큼까지)
    static final long LOG_DAYS_MS = 31L * 24 * 60 * 60 * 1000;   // '최근 알림'을 남길 기간
    static final int RECENT_MAX = 60;       // 같은 알림 두 번 보내지 않기 위해 기억하는 수
    static final long DUP_MS = 10 * 60 * 1000L;

    private final SharedPreferences p;
    /** '최근 알림' 기록 파일 (1.62부터: 한 달치라 SharedPreferences가 아니라 파일에, 읽은 것은 logCache에 둠) */
    private final File logFile;
    private static JSONArray logCache;
    private static long logStamp;   // 기록이 바뀔 때마다 늘어남 (화면이 2초마다 다시 그릴지 볼 때)

    Store(Context c) {
        p = c.getApplicationContext().getSharedPreferences("ledger_notify", Context.MODE_PRIVATE);
        site = c.getApplicationContext().getString(R.string.site_url);
        logFile = new File(c.getApplicationContext().getFilesDir(), "notify_log.json");
    }

    // ---------- 설정
    String url() { return p.getString("url", ""); }
    void setUrl(String u) { p.edit().putString("url", u).apply(); }
    boolean enabled() { return p.getBoolean("enabled", true); }

    /** 앱이 여는 가계부 주소: 고정 (res/values/strings.xml의 site_url, 시험용 debug 빌드는 src/debug에서 에뮬레이터용 주소) */
    private final String site;
    String site() { return site; }

    /** 아래쪽 탭: 마지막으로 본 화면 (0 가계부, 1 근무표). 앱을 다시 열면 그 탭부터 */
    int tab() { return p.getInt("tab", 0); }
    void setTab(int t) { p.edit().putInt("tab", t).apply(); }

    /** 주소의 앞부분 (https://집주소:포트) */
    static String origin(String url) {
        if (url == null) return "";
        int scheme = url.indexOf("://");
        if (scheme < 0) return "";
        int path = url.indexOf('/', scheme + 3);
        return (path < 0 ? url : url.substring(0, path)).toLowerCase(java.util.Locale.ROOT);
    }
    void setEnabled(boolean on) { p.edit().putBoolean("enabled", on).apply(); }

    // ---------- 금액 인식 알림: 확인 대기함에 넣으면 알림 (처음엔 켜짐), 못 보낸 것도 알림 (처음엔 꺼짐), 알림 권한을 물어봤는지
    /** 위쪽 '주식' 탭을 보일지 (가계부 관리자로 로그인했을 때, 홈 페이지가 알려 줌 — 1.40부터) */
    boolean stocksTab() { return p.getBoolean("stocks_tab", false); }
    void setStocksTab(boolean on) { p.edit().putBoolean("stocks_tab", on).apply(); }
    /** 위쪽 탭 줄에 둘 탭 (1.58부터, 홈·더보기 빼고 순서대로 MainActivity.TAB_*). 처음엔 가계부·근무표·메모, 나머지는 더보기 */
    List<Integer> topTabs() {
        List<Integer> out = new ArrayList<>();
        String raw = p.getString("top_tabs", null);
        if (raw == null) raw = MainActivity.TAB_LEDGER + "," + MainActivity.TAB_DUTY + "," + MainActivity.TAB_MEMO;
        for (String s : raw.split(",")) {
            try {
                int t = Integer.parseInt(s.trim());
                if (t >= 0 && t != MainActivity.TAB_HOME && !out.contains(t) && out.size() < MainActivity.TOP_MAX) out.add(t);
            } catch (NumberFormatException ignored) { }
        }
        return out;
    }
    void setTopTabs(List<Integer> tabs) {
        StringBuilder b = new StringBuilder();
        for (int t : tabs) b.append(b.length() == 0 ? "" : ",").append(t);
        p.edit().putString("top_tabs", b.toString()).remove("card_tab").apply();
    }
    /** 화면 모드 (1.70부터): auto·light·dark (Look) */
    String theme() { return p.getString("theme", Look.AUTO); }
    void setTheme(String t) { p.edit().putString("theme", t).apply(); }
    boolean alertOn() { return p.getBoolean("alert", true); }
    void setAlertOn(boolean on) { p.edit().putBoolean("alert", on).apply(); }
    boolean alertPendingOn() { return p.getBoolean("alert_pending", false); }
    void setAlertPendingOn(boolean on) { p.edit().putBoolean("alert_pending", on).apply(); }
    /** 근무표 변경 알림 (FCM, DutyPush) */
    boolean dutyPushOn() { return p.getBoolean("duty_push", true); }
    void setDutyPushOn(boolean on) { p.edit().putBoolean("duty_push", on).apply(); }
    /** 가계부 변경 알림 (1.14부터, FCM, DutyPush) */
    boolean ledgerPushOn() { return p.getBoolean("ledger_push", true); }
    void setLedgerPushOn(boolean on) { p.edit().putBoolean("ledger_push", on).apply(); }
    /** 근무표 달력에 휴대폰 캘린더 일정 보이기 (1.16부터, 처음엔 꺼짐), 보이지 않을 캘린더 id들 */
    boolean calendarOn() { return p.getBoolean("calendar_on", false); }
    void setCalendarOn(boolean on) { p.edit().putBoolean("calendar_on", on).apply(); }
    java.util.Set<String> calendarHidden() { return new java.util.HashSet<>(p.getStringSet("calendar_hidden", new java.util.HashSet<>())); }
    void setCalendarShown(String id, boolean shown) {
        java.util.Set<String> s = calendarHidden();
        if (shown) s.remove(id); else s.add(id);
        p.edit().putStringSet("calendar_hidden", s).apply();
    }
    /** 마지막으로 일정을 넣은 캘린더 id (1.46부터, 근무표·위젯 일정 창이 함께 씀) */
    String lastCalendar() { return p.getString("ev_cal_last", ""); }
    void setLastCalendar(String id) { p.edit().putString("ev_cal_last", id).apply(); }
    /** 메모 알림 (1.37부터, FCM, DutyPush): type alarm(정한 시각·다시 알림)·new(나에게 온 새 메모)·done(내 체크리스트를 다 끝냄), 처음엔 모두 켜짐 */
    boolean memoOn(String type) { return p.getBoolean("memo_push_" + type, true); }
    void setMemoOn(String type, boolean on) { p.edit().putBoolean("memo_push_" + type, on).apply(); }
    boolean memoPushOn() { return memoOn("alarm") || memoOn("new") || memoOn("done"); }
    /** 알림바 고정 메모 (1.38부터, BarMemos): {메모 id: {t: 제목, b: 내용, s: 시각}} 마지막으로 알던 내용.
     *  1.47까지는 이 휴대폰에서 고정한 것, 1.48부터는 서버에서 모두에게 고정된 것 (bar) */
    org.json.JSONObject barMemos() {
        try {
            return new org.json.JSONObject(p.getString("bar_memos", "{}"));
        } catch (org.json.JSONException e) {
            return new org.json.JSONObject();
        }
    }
    void setBarMemos(org.json.JSONObject v) { p.edit().putString("bar_memos", v.toString()).commit(); }
    /** 1.47까지 이 휴대폰에만 고정했던 메모 id들 (1.48이 처음 한 번 서버로 올려 모두의 고정으로). 처음 부르면 그때의 barMemos로 정함 */
    org.json.JSONArray barLegacy() {
        if (!p.contains("bar_legacy")) {
            org.json.JSONArray ids = new org.json.JSONArray();
            java.util.Iterator<String> it = barMemos().keys();
            while (it.hasNext()) {
                try {
                    ids.put(Integer.parseInt(it.next()));
                } catch (NumberFormatException ignored) {
                }
            }
            p.edit().putString("bar_legacy", ids.toString()).commit();
        }
        try {
            return new org.json.JSONArray(p.getString("bar_legacy", "[]"));
        } catch (org.json.JSONException e) {
            return new org.json.JSONArray();
        }
    }
    void clearBarLegacy() { p.edit().putString("bar_legacy", "[]").commit(); }
    /** 근무표·가계부 변경 알림·메모 알림 중 하나라도 켜져 있으면 서버에 토큰을 등록해 둠 */
    boolean anyPushOn() { return dutyPushOn() || ledgerPushOn() || memoPushOn(); }
    /** 서버에 마지막으로 등록한 토큰·로그인 (같으면 다시 안 보냄) */
    String pushSent() { return p.getString("push_sent", ""); }
    long pushSentAt() { return p.getLong("push_sent_at", 0); }
    void setPushSent(String key) { p.edit().putString("push_sent", key).putLong("push_sent_at", System.currentTimeMillis()).apply(); }
    boolean askedDutyNotify() { return p.getBoolean("asked_duty_notify", false); }
    void setAskedDutyNotify() { p.edit().putBoolean("asked_duty_notify", true).apply(); }
    boolean askedNotifyPermission() { return p.getBoolean("asked_notify", false); }
    void setAskedNotifyPermission() { p.edit().putBoolean("asked_notify", true).apply(); }

    // ---------- 업데이트: 설치 결과 글, 확인 창을 취소한 때와 그 버전
    String updateMessage() { return p.getString("update_msg", ""); }
    void setUpdateMessage(String m) { p.edit().putString("update_msg", m).commit(); }
    long updateDeclinedAt() { return p.getLong("update_declined", 0); }
    /** 취소한 새 버전 (1.19부터 — 그 전에 남은 취소는 버전이 0이라 막지 않음) */
    long updateDeclinedVersion() { return p.getLong("update_declined_ver", 0); }
    void setUpdateDeclined(long t, long versionCode) {
        p.edit().putLong("update_declined", t).putLong("update_declined_ver", versionCode).commit();
    }
    void clearUpdateDeclined() { p.edit().remove("update_declined").remove("update_declined_ver").commit(); }

    // ---------- 알림을 보낸 앱 (앱마다 끌 수 있음). {pkg: {label, on, last}}
    JSONObject apps() { return obj("apps"); }

    /** 이 앱의 결제 알림을 보낼지. 처음 본 앱은 목록에 넣고 켬 */
    boolean appAllowed(String pkg, String label) {
        synchronized (LOCK) {
            JSONObject apps = apps();
            JSONObject a = apps.optJSONObject(pkg);
            try {
                if (a == null) {
                    a = new JSONObject().put("on", true);
                    apps.put(pkg, a);
                }
                a.put("label", label).put("last", System.currentTimeMillis());
            } catch (JSONException ignored) { }
            put("apps", apps);
            return a.optBoolean("on", true);
        }
    }

    void setAppOn(String pkg, boolean on) {
        synchronized (LOCK) {
            JSONObject apps = apps();
            JSONObject a = apps.optJSONObject(pkg);
            if (a == null) return;
            try { a.put("on", on); } catch (JSONException ignored) { }
            put("apps", apps);
        }
    }

    // ---------- 무시할 알림: 알림 글에 이 표현이 있으면 가계부로 보내지 않음 (이 휴대폰에만, 띄어쓰기·대소문자 무시)
    static final int IGNORE_MAX = 50;
    static final int IGNORE_LEN = 30;

    static String norm(String s) {
        return s == null ? "" : s.replaceAll("\\s+", "").toLowerCase(java.util.Locale.ROOT);
    }

    /** 무시할 표현 하나. app: 이 이름의 앱이 보낸 알림에서만 (1.76부터), 비었으면 모든 앱 */
    static final class Ignore {
        final String word, app;
        Ignore(String word, String app) { this.word = word; this.app = app == null ? "" : app.trim(); }
        boolean same(Ignore o) { return norm(word).equals(norm(o.word)) && norm(app).equals(norm(o.app)); }
        @Override public String toString() { return word + "\n" + app; }
    }

    /** 저장 모양: 모든 앱이면 글 그대로 (1.75까지와 같음), 앱을 골랐으면 {w: 표현, app: 앱 이름} */
    List<Ignore> ignores() {
        synchronized (LOCK) {
            JSONArray a = arr("ignores");
            List<Ignore> out = new ArrayList<>();
            for (int i = 0; i < a.length(); i++) {
                JSONObject o = a.optJSONObject(i);
                Ignore g = o == null ? new Ignore(a.optString(i), "") : new Ignore(o.optString("w"), o.optString("app"));
                if (!norm(g.word).isEmpty()) out.add(g);
            }
            return out;
        }
    }

    private void putIgnores(List<Ignore> list) {
        JSONArray a = new JSONArray();
        for (Ignore g : list) {
            try {
                if (g.app.isEmpty()) a.put(g.word); else a.put(new JSONObject().put("w", g.word).put("app", g.app));
            } catch (JSONException ignored) { }
        }
        put("ignores", a);
    }

    /** 표현 추가 (app이 비었으면 모든 앱). 결과 글 (비었음·김·이미 있음·가득 참이면 그 이유, 넣었으면 null).
     *  모든 앱으로 넣으면 같은 표현의 앱별 줄은 필요 없어 하나로 합침 */
    String addIgnore(String word, String app) {
        String w = word == null ? "" : word.trim().replaceAll("\\s+", " ");
        if (norm(w).isEmpty()) return "표현을 넣어 주세요";
        if (w.length() > IGNORE_LEN) return IGNORE_LEN + "자까지 넣을 수 있어요";
        Ignore add = new Ignore(w, app);
        synchronized (LOCK) {
            List<Ignore> list = ignores();
            for (Ignore old : list) {
                if (old.same(add)) return "이미 있는 표현이에요";
                if (old.app.isEmpty() && norm(old.word).equals(norm(w))) return "이미 모든 앱에서 거르는 표현이에요";
            }
            if (add.app.isEmpty()) list.removeIf(old -> norm(old.word).equals(norm(w)));
            if (list.size() >= IGNORE_MAX) return IGNORE_MAX + "개까지 넣을 수 있어요";
            list.add(add);
            putIgnores(list);
            return null;
        }
    }

    void removeIgnore(Ignore g) {
        synchronized (LOCK) {
            List<Ignore> list = ignores();
            list.removeIf(g::same);
            putIgnores(list);
        }
    }

    /** 이 앱이 보낸 이 글을 거르는 표현 (없으면 null) */
    Ignore ignoredBy(String app, String text) {
        String t = norm(text), from = norm(app);
        for (Ignore g : ignores()) if ((g.app.isEmpty() || norm(g.app).equals(from)) && t.contains(norm(g.word))) return g;
        return null;
    }

    /** 이 글을 보낸 앱 이름을 '최근 알림'에서 찾음 (가계부의 버린 알림처럼 글만 알 때, 없으면 빈 글). 기록·서버 모두 글이 잘려 있을 수 있어 앞부분으로 */
    String appOf(String text) {
        String t = norm(text);
        if (t.isEmpty()) return "";
        for (JSONObject l : logs()) {
            String f = norm(l.optString("full"));
            if (!f.isEmpty() && (f.startsWith(t) || t.startsWith(f))) return l.optString("app");
        }
        return "";
    }

    // ---------- 같은 알림 다시 오면 넘김 (글이 같고 10분 안)
    boolean seenRecently(String text) {
        synchronized (LOCK) {
            long now = System.currentTimeMillis();
            String key = Integer.toHexString(text.hashCode()) + ":" + text.length();
            JSONArray recent = arr("recent"), keep = new JSONArray();
            boolean seen = false;
            for (int i = 0; i < recent.length(); i++) {
                JSONObject r = recent.optJSONObject(i);
                if (r == null || now - r.optLong("t") > DUP_MS) continue;
                if (key.equals(r.optString("k"))) seen = true;
                keep.put(r);
            }
            if (!seen) {
                try { keep.put(new JSONObject().put("k", key).put("t", now)); } catch (JSONException ignored) { }
            }
            put("recent", tail(keep, RECENT_MAX));
            return seen;
        }
    }

    // ---------- 확인 대기함 결제(서버 inbox_id)마다 띄운 금액 인식 알림 번호 (같은 결제로 묶이면 그 알림을 고침, 1.52부터)
    void rememberNotice(long inboxId, int notifyId) {
        if (inboxId <= 0) return;
        synchronized (LOCK) {
            JSONArray old = arr("notice_ids"), keep = new JSONArray();
            for (int i = 0; i < old.length(); i++) {
                JSONObject r = old.optJSONObject(i);
                if (r != null && r.optLong("i") != inboxId) keep.put(r);
            }
            try { keep.put(new JSONObject().put("i", inboxId).put("n", notifyId)); } catch (JSONException ignored) { }
            put("notice_ids", tail(keep, 40));
        }
    }

    /** 확정·버린 결제는 잊음 */
    void forgetNotice(long inboxId) {
        synchronized (LOCK) {
            JSONArray old = arr("notice_ids"), keep = new JSONArray();
            for (int i = 0; i < old.length(); i++) {
                JSONObject r = old.optJSONObject(i);
                if (r != null && r.optLong("i") != inboxId) keep.put(r);
            }
            put("notice_ids", keep);
        }
    }

    /** 그 결제에 띄웠던 알림 번호 (없으면 0) */
    int noticeFor(long inboxId) {
        synchronized (LOCK) {
            JSONArray a = arr("notice_ids");
            for (int i = 0; i < a.length(); i++) {
                JSONObject r = a.optJSONObject(i);
                if (r != null && r.optLong("i") == inboxId) return r.optInt("n");
            }
            return 0;
        }
    }

    // ---------- 보낼 알림 줄
    void enqueue(String app, String text) {
        synchronized (LOCK) {
            JSONArray q = arr("queue");
            try {
                q.put(new JSONObject().put("app", app).put("text", text).put("t", System.currentTimeMillis()));
            } catch (JSONException ignored) { }
            put("queue", tail(q, QUEUE_MAX));
        }
    }

    JSONObject peek() {
        synchronized (LOCK) {
            JSONArray q = arr("queue");
            return q.length() > 0 ? q.optJSONObject(0) : null;
        }
    }

    void dropFirst() {
        synchronized (LOCK) {
            JSONArray q = arr("queue"), rest = new JSONArray();
            for (int i = 1; i < q.length(); i++) rest.put(q.opt(i));
            put("queue", rest);
        }
    }

    /** 줄의 알림 중 '못 보냄'을 아직 알리지 않은 것을 알렸다고 표시하고 돌려줌 (같은 결제를 여러 번 알리지 않게) */
    List<JSONObject> takeUnwarned() {
        synchronized (LOCK) {
            JSONArray q = arr("queue");
            List<JSONObject> out = new ArrayList<>();
            for (int i = 0; i < q.length(); i++) {
                JSONObject item = q.optJSONObject(i);
                if (item == null || item.optBoolean("warned")) continue;
                try { item.put("warned", true); } catch (JSONException ignored) { }
                out.add(item);
            }
            if (!out.isEmpty()) put("queue", q);
            return out;
        }
    }

    int waiting() {
        synchronized (LOCK) { return arr("queue").length(); }
    }

    // ---------- 최근 보낸 알림 기록 (새 것이 앞)
    void log(String app, String text, String status, boolean ok) { log(app, text, status, ok, false); }

    /** filtered: 무시할 표현에 걸려 보내지 않은 알림. full은 '이런 알림 안 받기'에서 낱말을 고를 때 쓰는 글 (휴대폰 안에만) */
    void log(String app, String text, String status, boolean ok, boolean filtered) {
        synchronized (LOCK) {
            JSONArray old = logArr(), log = new JSONArray();
            try {
                String flat = text.replaceAll("\\s+", " ").trim();
                String preview = flat.length() > 70 ? flat.substring(0, 70) + "…" : flat;
                // 거른 알림은 '그래도 보내기'로 그대로 보낼 수 있게 글 전체 (결제 알림으로 치는 2000자까지, 줄바꿈도 그대로)
                String full = filtered ? text : flat.length() > 300 ? flat.substring(0, 300) : flat;
                log.put(new JSONObject().put("t", System.currentTimeMillis()).put("app", app)
                        .put("text", preview).put("full", full)
                        .put("status", status).put("ok", ok).put("filtered", filtered));
            } catch (JSONException ignored) { }
            // 한 달(LOG_DAYS_MS)이 지난 것은 버림, 많아도 LOG_MAX개까지 (새 것이 앞)
            long since = System.currentTimeMillis() - LOG_DAYS_MS;
            for (int i = 0; i < old.length() && log.length() < LOG_MAX; i++) {
                JSONObject l = old.optJSONObject(i);
                if (l != null && l.optLong("t") >= since) log.put(l);
            }
            putLog(log);
        }
    }

    /** 거른 알림을 '그래도 보내기'로 보냈다고 표시 (버튼을 숨겨 두 번 보내지 않게). 이미 보냈거나 없으면 false */
    boolean markResent(long t, String full) {
        synchronized (LOCK) {
            JSONArray a = logArr();
            for (int i = 0; i < a.length(); i++) {
                JSONObject l = a.optJSONObject(i);
                if (l == null || l.optLong("t") != t || !full.equals(l.optString("full")) || !l.optBoolean("filtered")) continue;
                if (l.optBoolean("resent")) return false;
                try {
                    l.put("resent", true).put("status", l.optString("status").replaceFirst(" — 휴대폰 밖으로 안 나감$", "") + " → 그래도 보냄");
                } catch (JSONException ignored) { }
                putLog(a);
                return true;
            }
            return false;
        }
    }

    /** '최근 알림' 한 달치 (새 것이 앞). 한 달이 지난 것은 빼고 */
    List<JSONObject> logs() {
        synchronized (LOCK) {
            JSONArray a = logArr();
            long since = System.currentTimeMillis() - LOG_DAYS_MS;
            List<JSONObject> out = new ArrayList<>();
            for (int i = 0; i < a.length(); i++) {
                JSONObject l = a.optJSONObject(i);
                if (l != null && l.optLong("t") >= since) out.add(l);
            }
            return out;
        }
    }

    /** 기록이 바뀐 차례 (같으면 화면을 다시 그리지 않아도 됨) */
    long logStamp() {
        synchronized (LOCK) { logArr(); return logStamp; }
    }

    /** 기록 읽기: 한 번 읽은 것은 logCache. 1.61까지 SharedPreferences "log"에 있던 30개는 처음 한 번 파일로 옮김 */
    private JSONArray logArr() {
        if (logCache != null) return logCache;
        JSONArray a = null;
        if (logFile.exists()) {
            try (FileInputStream in = new FileInputStream(logFile)) {
                byte[] buf = new byte[(int) logFile.length()];
                int n = 0;
                while (n < buf.length) {
                    int r = in.read(buf, n, buf.length - n);
                    if (r < 0) break;
                    n += r;
                }
                a = new JSONArray(new String(buf, 0, n, StandardCharsets.UTF_8));
            } catch (Exception e) {
                a = null;
            }
        }
        if (a == null) {
            a = arr("log");
            if (a.length() > 0) writeLog(a);
        }
        if (p.contains("log")) p.edit().remove("log").commit();
        logCache = a;
        logStamp++;
        return a;
    }

    private void putLog(JSONArray a) {
        logCache = a;
        logStamp++;
        writeLog(a);
    }

    /** 파일에 새로 쓰고 바꿔 끼움 (쓰다 멈춰도 예전 기록이 남게) */
    private void writeLog(JSONArray a) {
        File tmp = new File(logFile.getPath() + ".tmp");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(a.toString().getBytes(StandardCharsets.UTF_8));
            out.getFD().sync();
        } catch (Exception e) {
            return;
        }
        if (!tmp.renameTo(logFile)) {
            logFile.delete();
            tmp.renameTo(logFile);
        }
    }

    // ---------- JSON 도우미
    private JSONArray arr(String key) {
        try { return new JSONArray(p.getString(key, "[]")); } catch (JSONException e) { return new JSONArray(); }
    }

    private JSONObject obj(String key) {
        try { return new JSONObject(p.getString(key, "{}")); } catch (JSONException e) { return new JSONObject(); }
    }

    private void put(String key, Object v) {
        p.edit().putString(key, v.toString()).commit();
    }

    private static JSONArray tail(JSONArray a, int max) {
        if (a.length() <= max) return a;
        JSONArray out = new JSONArray();
        for (int i = a.length() - max; i < a.length(); i++) out.put(a.opt(i));
        return out;
    }
}
