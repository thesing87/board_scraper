package kr.home.ledgernotify;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.os.Bundle;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Date;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 홈 화면 근무표 위젯 두 가지 (한 달 DutyMonthWidget, 작게 DutyTodayWidget)의 공통 부분.
 * - 데이터: 앱 안 가계부 로그인(쿠키)으로 /api/ledger/duty?month=이번 달&person=위젯마다 고른 사람 → 위젯마다 마지막 답을 저장해 두고
 *   인터넷이 안 될 때는 그것으로 그림
 * - 그리기: 근무 색을 그대로 쓰려고 위젯 크기만 한 그림(Bitmap)을 그려 ImageView에 넣음
 * - 새로: 3시간마다(위젯 설정), 자정 조금 뒤(알람), 앱에서 근무표를 고쳤을 때(DutyWidgets.refreshAll)
 * - 휴대폰 캘린더 일정 (1.18부터): 근무표 설정 > 구글 캘린더를 켰으면 앱 달력처럼 일정 이름도 (PhoneCalendar, 숨긴 캘린더는 빼고).
 *   캘린더가 바뀌면 CalendarWatch가 곧 다시 그림
 * - 공휴일 (1.41부터): 서버 응답의 holidays(공공데이터포털 특일 정보, 서버 holidays.py) — 한 달 위젯은 빨간 날짜 + 옅은 분홍 칸 +
 *   근무 배지 아래 첫 줄에 이름, 작은 위젯은 오늘이면 날짜 뒤에 이름·다음 사흘은 요일을 빨갛게
 * - 누르면 앱의 근무표 탭
 */
final class DutyWidgets {
    static final String ACTION_REFRESH = "kr.home.ledgernotify.DUTY_WIDGET_REFRESH";
    private static final String PREFS = "duty_widgets";
    private static final String WD = "일월화수목금토";
    private static final int GREEN = 0xFF0F6E56, TEXT = 0xFF111827, MUTED = 0xFF5F6673, FAINT = 0xFF8B919C;
    private static final int SUN = 0xFFD85A30, SAT = 0xFF378ADD;
    private static final int HOL_BG = 0xFFFFF1EC;   // 공휴일 칸 바탕 (근무표 페이지와 같은 옅은 분홍)

    private DutyWidgets() {}

    // ==========================================
    // 위젯마다 고른 사람·마지막 답
    // ==========================================
    private static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static void setPerson(Context c, int id, int personId) {
        prefs(c).edit().putInt("p_" + id, personId).remove("c_" + id).apply();
    }

    static int person(Context c, int id) {
        return prefs(c).getInt("p_" + id, 0);
    }

    /** 배경 투명도 % (0 = 흰 배경 그대로, 100 = 배경 없음). 위젯마다, 놓을 때·길게 눌러 다시 설정할 때 고름 (1.25부터) */
    static void setTransparency(Context c, int id, int percent) {
        prefs(c).edit().putInt("a_" + id, Math.max(0, Math.min(100, percent))).apply();
    }

    static int transparency(Context c, int id) {
        return prefs(c).getInt("a_" + id, 0);
    }

    /** 근무표 설정 > 이 휴대폰 > 처음 보일 사람 (위젯을 놓을 때 맨 위에 보임) */
    static void setDefaultPerson(Context c, int personId) {
        prefs(c).edit().putInt("default_person", personId).apply();
    }

    static int defaultPerson(Context c) {
        return prefs(c).getInt("default_person", 0);
    }

    /** 위젯이 마지막으로 받은 근무표 답 (없으면 null). 위젯 일정 창이 그날 근무·공휴일을 보임 (1.46부터) */
    static JSONObject cached(Context c, int id) {
        String s = prefs(c).getString("c_" + id, null);
        try {
            return s == null ? null : new JSONObject(s);
        } catch (Exception e) {
            return null;
        }
    }

    static void forget(Context c, int[] ids) {
        SharedPreferences.Editor e = prefs(c).edit();
        for (int id : ids) e.remove("p_" + id).remove("c_" + id).remove("e_" + id).remove("v_" + id).remove("a_" + id);
        e.apply();
    }

    // ==========================================
    // 한 달 위젯 달 넘기기 (1.24부터): 위젯마다 보는 달 'v_id' (없으면 이번 달), 자정이 지나면 이번 달로
    // ==========================================
    static final String ACTION_NAV = "kr.home.ledgernotify.DUTY_WIDGET_NAV";
    static final String EXTRA_ID = "id", EXTRA_STEP = "step";

    static String thisMonth() {
        return new SimpleDateFormat("yyyy-MM", Locale.ROOT).format(new Date());
    }

    /** 위젯이 보여 줄 달 (작은 위젯은 늘 이번 달) */
    static String viewMonth(Context c, int id) {
        String v = prefs(c).getString("v_" + id, null);
        return v == null ? thisMonth() : v;
    }

    /** ‹ (-1) · › (+1) · 이번 달로 (0) */
    static void nav(Context c, int id, int step) {
        String target = thisMonth();
        if (step != 0) {
            try {
                SimpleDateFormat f = new SimpleDateFormat("yyyy-MM", Locale.ROOT);
                Calendar cal = Calendar.getInstance();
                cal.setTime(f.parse(viewMonth(c, id)));
                cal.add(Calendar.MONTH, step);
                target = f.format(cal.getTime());
            } catch (Exception ignored) { /* 이번 달로 */ }
        }
        SharedPreferences.Editor e = prefs(c).edit();
        if (target.equals(thisMonth())) e.remove("v_" + id); else e.putString("v_" + id, target);
        e.remove("e_" + id).commit();   // 앞 달을 받다 난 오류는 지움 (새 달을 받는 동안 '불러오는 중')
    }

    /** 자정: 다른 달을 보던 위젯도 이번 달로 */
    static void resetViews(Context c) {
        SharedPreferences.Editor e = prefs(c).edit();
        for (String k : prefs(c).getAll().keySet()) if (k.startsWith("v_")) e.remove(k);
        e.commit();
    }

    // ==========================================
    // 서버
    // ==========================================
    /** 로그인 쿠키 (없으면 null) */
    static String cookie(Context c) {
        String origin = Store.origin(new Store(c).site());
        if (origin.isEmpty()) return null;
        try {
            String k = android.webkit.CookieManager.getInstance().getCookie(origin + "/api/ledger/");
            return k != null && k.contains("ledger_session=") ? k : null;
        } catch (Exception e) {
            return null;     // 웹 화면 구성 요소가 없는 휴대폰 등
        }
    }

    /** /api/ledger/duty 답. 로그인이 안 됐으면 예외 메시지 'login' */
    static JSONObject fetch(Context c, int personId, String month) throws Exception {
        String origin = Store.origin(new Store(c).site());
        String cookie = cookie(c);
        if (origin.isEmpty() || cookie == null) throw new Exception("login");
        String url = origin + "/api/ledger/duty?month=" + month + (personId > 0 ? "&person=" + personId : "");
        HttpURLConnection con = (HttpURLConnection) new URL(url).openConnection();
        con.setRequestProperty("Cookie", cookie);
        con.setRequestProperty("Accept", "application/json");
        try {
            con.setConnectTimeout(8000);
            con.setReadTimeout(10000);
            int code = con.getResponseCode();
            if (code == 401) throw new Exception("login");
            if (code != 200) throw new java.io.IOException("HTTP " + code);
            try (InputStream in = con.getInputStream()) {
                ByteArrayOutputStream b = new ByteArrayOutputStream();
                byte[] buf = new byte[4096];
                int n;
                while ((n = in.read(buf)) > 0 && b.size() < 262144) b.write(buf, 0, n);
                return new JSONObject(b.toString("UTF-8"));
            }
        } finally {
            con.disconnect();
        }
    }

    // ==========================================
    // 새로 그리기
    // ==========================================
    /** 두 가지 위젯 모두 새로 (서버에서 다시 받음). 앱에서 근무표를 고쳤을 때·자정 알람 */
    static void refreshAll(Context c) {
        Context app = c.getApplicationContext();
        AppWidgetManager m = AppWidgetManager.getInstance(app);
        int[] month = m.getAppWidgetIds(new ComponentName(app, DutyMonthWidget.class));
        int[] today = m.getAppWidgetIds(new ComponentName(app, DutyTodayWidget.class));
        if (month.length + today.length == 0) return;
        new Thread(() -> {
            update(app, m, month, true);
            update(app, m, today, true);
        }).start();
    }

    /** 서버에서 다시 받지 않고 저장해 둔 답으로만 다시 그림 (캘린더 일정이 바뀜) */
    static void redrawAll(Context c) {
        Context app = c.getApplicationContext();
        AppWidgetManager m = AppWidgetManager.getInstance(app);
        for (Class<?> k : new Class<?>[]{DutyMonthWidget.class, DutyTodayWidget.class}) {
            for (int id : m.getAppWidgetIds(new ComponentName(app, k))) draw(app, m, id);
        }
        CalendarWatch.schedule(app);
    }

    static boolean any(Context c) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        return m.getAppWidgetIds(new ComponentName(c, DutyMonthWidget.class)).length
                + m.getAppWidgetIds(new ComponentName(c, DutyTodayWidget.class)).length > 0;
    }

    /** 저장해 둔 답으로 바로 그리고, fetch면 서버에서 받아 다시 그림 (부르는 쪽에서 백그라운드로) */
    static void update(Context c, AppWidgetManager m, int[] ids, boolean fetch) {
        for (int id : ids) draw(c, m, id);
        if (fetch) {
            for (int id : ids) {
                String month = small(m, id) ? thisMonth() : viewMonth(c, id);
                String put = null, err = null;
                try {
                    put = fetch(c, person(c, id), month).toString();
                } catch (Exception ex) {
                    err = "login".equals(ex.getMessage()) ? "login" : "net";
                }
                synchronized (DutyWidgets.class) {
                    // 받는 사이 달을 또 넘겼으면 이 답은 버림 (늦게 온 앞 달 답이 덮지 않게)
                    if (!small(m, id) && !month.equals(viewMonth(c, id))) continue;
                    SharedPreferences.Editor e = prefs(c).edit();
                    if (put != null) e.putString("c_" + id, put).remove("e_" + id);
                    else e.putString("e_" + id, err);
                    e.commit();
                }
                draw(c, m, id);
            }
        }
        scheduleMidnight(c);
        CalendarWatch.schedule(c);
    }

    private static boolean small(AppWidgetManager m, int id) {
        return m.getAppWidgetInfo(id) != null
                && DutyTodayWidget.class.getName().equals(m.getAppWidgetInfo(id).provider.getClassName());
    }

    static void draw(Context c, AppWidgetManager m, int id) {
        boolean small = small(m, id);
        Bundle o = m.getAppWidgetOptions(id);
        float d = c.getResources().getDisplayMetrics().density;
        // 세로 화면 기준 크기: 폭은 최소 폭, 높이는 최대 높이
        int wdp = o.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH, small ? 180 : 280);
        int hdp = o.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT, small ? 70 : 280);
        if (wdp < 60) wdp = small ? 180 : 280;
        if (hdp < 40) hdp = small ? 70 : 280;
        float scale = Math.min(d, 2.5f);
        Bitmap bmp = Bitmap.createBitmap(Math.round(wdp * scale), Math.round(hdp * scale), Bitmap.Config.ARGB_8888);
        Canvas cv = new Canvas(bmp);
        cv.scale(scale, scale);
        Painter p = new Painter(cv, wdp, hdp);
        p.background(transparency(c, id));

        String cached = prefs(c).getString("c_" + id, null);
        String err = prefs(c).getString("e_" + id, null);
        JSONObject data = null;
        try { if (cached != null) data = new JSONObject(cached); } catch (Exception ignored) { /* 깨진 저장 */ }
        String want = small ? thisMonth() : viewMonth(c, id);
        boolean current = want.equals(thisMonth());
        String failed = "login".equals(err) ? "YeYe홈 앱에서 가계부에 로그인해 주세요" : err != null ? "근무표를 불러오지 못했어요 · 눌러서 앱 열기" : "불러오는 중…";
        if (data == null || data.optJSONArray("people") == null) {
            p.message(failed);
        } else if (data.optJSONArray("people").length() == 0) {
            p.message("근무표에 사람이 없어요 · 눌러서 앱에서 더하기");
        } else if (!small && !want.equals(data.optString("month"))) {
            // 넘긴 달을 받는 중 (또는 못 받음): 맨 위는 그 달로, 아래에 안내
            p.monthMessage(Integer.parseInt(want.substring(5)), new Roster(data).personName, current, failed);
        } else {
            Roster r = new Roster(data);
            r.loadEvents(c);
            if (small) p.today(r); else p.month(r, current);
            if (err != null) p.stale("login".equals(err) ? "로그인 필요" : "연결 안 됨");
        }

        RemoteViews v = new RemoteViews(c.getPackageName(), small ? R.layout.duty_widget : R.layout.duty_month_widget);
        v.setImageViewBitmap(R.id.duty_widget_image, bmp);
        v.setContentDescription(R.id.duty_widget_image, "근무표");
        Intent open = new Intent(c, MainActivity.class).putExtra(MainActivity.EXTRA_TAB, MainActivity.TAB_DUTY)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent openPi = PendingIntent.getActivity(c, 7000 + id, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        v.setOnClickPendingIntent(R.id.duty_widget_image, openPi);
        if (!small) {
            // 그림 위에 겹친 누를 자리: ‹ · 제목(앱 열기) · › · 이번 달로. 제목 자리는 그린 제목과 같은 글자(투명)로 폭을 맞춤
            boolean nav = p.navTitle != null;
            v.setViewVisibility(R.id.duty_nav, nav ? android.view.View.VISIBLE : android.view.View.GONE);
            v.setViewVisibility(R.id.duty_nav_back, nav && !current ? android.view.View.VISIBLE : android.view.View.GONE);
            if (nav) {
                v.setTextViewText(R.id.duty_nav_title, p.navTitle);
                v.setOnClickPendingIntent(R.id.duty_nav_title, openPi);
                v.setOnClickPendingIntent(R.id.duty_nav_prev, navIntent(c, id, -1));
                v.setOnClickPendingIntent(R.id.duty_nav_next, navIntent(c, id, 1));
                v.setOnClickPendingIntent(R.id.duty_nav_back, navIntent(c, id, 0));
            }
            // 날짜마다 누를 자리 (1.25부터): 그 날짜를 앱 근무표에서 (그 사람·그 달로 가서 그날을 고름). 빈 칸은 그냥 앱 열기.
            // 1.46부터는 홈 화면 위 작은 창(WidgetEventActivity)에서 그날 근무·일정을 보고 바로 일정을 넣음 (캘린더를 꺼 두었으면 창이 곧바로 앱을 엶)
            boolean grid = p.gridMonth != null;
            v.setViewVisibility(R.id.duty_days, grid ? android.view.View.VISIBLE : android.view.View.GONE);
            if (grid) {
                int person = data.optInt("person_id");
                for (int row = 0; row < 6; row++) {
                    v.setViewVisibility(ROW_IDS[row], row < p.gridRows ? android.view.View.VISIBLE : android.view.View.GONE);
                    if (row >= p.gridRows) continue;
                    for (int col = 0; col < 7; col++) {
                        int day = row * 7 + col - p.gridFirst + 1;
                        int cell = DAY_IDS[row * 7 + col];
                        if (day < 1 || day > p.gridLast) {
                            v.setOnClickPendingIntent(cell, openPi);
                            continue;
                        }
                        String key = String.format(Locale.ROOT, "%s-%02d", p.gridMonth, day);
                        Intent at = new Intent(c, WidgetEventActivity.class)
                                .putExtra(MainActivity.EXTRA_DAY, key).putExtra(MainActivity.EXTRA_PERSON, person).putExtra(EXTRA_ID, id)
                                .setData(android.net.Uri.parse("duty-day://" + id + "/" + key))   // 날짜마다 다른 PendingIntent
                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
                        v.setOnClickPendingIntent(cell, PendingIntent.getActivity(c, 0, at, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
                    }
                }
            }
        }
        m.updateAppWidget(id, v);
    }

    private static final int[] ROW_IDS = {R.id.duty_r0, R.id.duty_r1, R.id.duty_r2, R.id.duty_r3, R.id.duty_r4, R.id.duty_r5};
    private static final int[] DAY_IDS = {
            R.id.duty_d0, R.id.duty_d1, R.id.duty_d2, R.id.duty_d3, R.id.duty_d4, R.id.duty_d5, R.id.duty_d6,
            R.id.duty_d7, R.id.duty_d8, R.id.duty_d9, R.id.duty_d10, R.id.duty_d11, R.id.duty_d12, R.id.duty_d13,
            R.id.duty_d14, R.id.duty_d15, R.id.duty_d16, R.id.duty_d17, R.id.duty_d18, R.id.duty_d19, R.id.duty_d20,
            R.id.duty_d21, R.id.duty_d22, R.id.duty_d23, R.id.duty_d24, R.id.duty_d25, R.id.duty_d26, R.id.duty_d27,
            R.id.duty_d28, R.id.duty_d29, R.id.duty_d30, R.id.duty_d31, R.id.duty_d32, R.id.duty_d33, R.id.duty_d34,
            R.id.duty_d35, R.id.duty_d36, R.id.duty_d37, R.id.duty_d38, R.id.duty_d39, R.id.duty_d40, R.id.duty_d41};

    private static PendingIntent navIntent(Context c, int id, int step) {
        Intent i = new Intent(c, DutyMonthWidget.class).setAction(ACTION_NAV)
                .putExtra(EXTRA_ID, id).putExtra(EXTRA_STEP, step)
                .setData(android.net.Uri.parse("duty-nav://" + id + "/" + step));   // 위젯·버튼마다 다른 PendingIntent
        return PendingIntent.getBroadcast(c, 0, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** 자정 조금 뒤 한 번 새로 (날짜가 바뀌면 '오늘'이 바뀜). 정확할 필요는 없어 권한이 필요 없는 알람 */
    private static void scheduleMidnight(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        Calendar at = Calendar.getInstance();
        at.add(Calendar.DAY_OF_MONTH, 1);
        at.set(Calendar.HOUR_OF_DAY, 0);
        at.set(Calendar.MINUTE, 2);
        at.set(Calendar.SECOND, 0);
        Intent i = new Intent(c, DutyMonthWidget.class).setAction(ACTION_REFRESH);
        PendingIntent pi = PendingIntent.getBroadcast(c, 7999, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        am.set(AlarmManager.RTC, at.getTimeInMillis(), pi);
    }

    // ==========================================
    // 받은 근무표 읽기
    // ==========================================
    private static final class Type {
        String code, name, time;
        int color;
    }

    private static final class Roster {
        final String month, today, personName;
        final Map<Integer, Type> types = new HashMap<>();
        final Map<String, Integer> days = new HashMap<>();
        /** 공휴일 {날짜: 이름}·{날짜: 칸에 쓸 짧은 이름} (그 달 + 오늘부터 나흘, 예전 서버면 비어 있음) */
        final Map<String, String> holName = new HashMap<>(), holShort = new HashMap<>();

        Roster(JSONObject d) {
            month = d.optString("month");
            String t = d.optString("today");
            // 받은 뒤 날짜가 바뀌었으면 휴대폰 날짜로
            String now = new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).format(new Date());
            today = now.compareTo(t) > 0 ? now : t;
            JSONArray ts = d.optJSONArray("types");
            for (int i = 0; ts != null && i < ts.length(); i++) {
                JSONObject o = ts.optJSONObject(i);
                Type ty = new Type();
                ty.code = o.optString("code");
                ty.name = o.optString("name");
                String s = o.optString("start_time");
                ty.time = s.isEmpty() ? "" : s + "–" + o.optString("end_time");
                try { ty.color = Color.parseColor(o.optString("color")); } catch (Exception e) { ty.color = 0xFF888780; }
                types.put(o.optInt("id"), ty);
            }
            String name = "";
            JSONArray ps = d.optJSONArray("people");
            for (int i = 0; ps != null && i < ps.length(); i++) {
                if (ps.optJSONObject(i).optInt("id") == d.optInt("person_id")) name = ps.optJSONObject(i).optString("name");
            }
            personName = name;
            JSONObject hs = d.optJSONObject("holidays");
            if (hs != null) {
                for (java.util.Iterator<String> it = hs.keys(); it.hasNext(); ) {
                    String day = it.next();
                    JSONObject o = hs.optJSONObject(day);
                    if (o == null) continue;
                    holName.put(day, o.optString("name"));
                    holShort.put(day, o.optString("short", o.optString("name")));
                }
            }
            for (String key : new String[]{"days", "near"}) {
                JSONObject m = d.optJSONObject(key);
                if (m == null) continue;
                for (java.util.Iterator<String> it = m.keys(); it.hasNext(); ) {
                    String day = it.next();
                    days.put(day, m.optInt(day));
                }
            }
        }

        Type at(String day) {
            Integer t = days.get(day);
            return t == null ? null : types.get(t);
        }

        /** 날짜마다 휴대폰 캘린더 일정 (켜 두고 권한이 있을 때만). 여러 날 일정은 날마다, 종일 일정이 먼저 */
        final Map<String, List<Ev>> events = new HashMap<>();

        void loadEvents(Context c) {
            Store s = new Store(c);
            if (!s.calendarOn() || !PhoneCalendar.allowed(c) || month.length() != 7) return;
            String from = month + "-01";
            String to = addDays(addDays(from, 31).substring(0, 7) + "-01", -1);   // 그 달 마지막 날
            // 받은 뒤 달이 바뀜 (지난달을 넘겨 보는 중이면 그 달까지만)
            if (today.compareTo(to) > 0 && today.compareTo(addDays(to, 3)) <= 0) to = today;
            try {
                JSONArray list = PhoneCalendar.events(c, from, to, s.calendarHidden());
                for (int i = 0; i < list.length(); i++) {
                    JSONObject o = list.optJSONObject(i);
                    Ev e = new Ev();
                    e.title = o.optString("title");
                    e.day = o.optString("day");
                    e.allDay = o.optBoolean("allDay");
                    e.start = o.optString("start");
                    e.endDay = o.optString("endDay");
                    try { e.color = Color.parseColor(o.optString("color")); } catch (Exception x) { e.color = 0xFF378ADD; }
                    String day = e.day.compareTo(from) < 0 ? from : e.day, last = o.optString("endDay");
                    if (last.compareTo(to) > 0) last = to;
                    for (int n = 0; day.compareTo(last) <= 0 && n < 62; n++, day = addDays(day, 1)) {
                        List<Ev> at = events.get(day);
                        if (at == null) events.put(day, at = new ArrayList<>());
                        at.add(e);
                    }
                }
            } catch (Exception ignored) {
                return;     // 캘린더를 못 읽으면 근무만
            }
            for (List<Ev> at : events.values()) {
                at.sort((a, b) -> a.allDay != b.allDay ? (a.allDay ? -1 : 1) : a.start.compareTo(b.start));
            }
        }

        List<Ev> eventsAt(String day) {
            List<Ev> l = events.get(day);
            return l == null ? new ArrayList<>() : l;
        }
    }

    private static final class Ev {
        String title, day, endDay, start;
        boolean allDay;
        int color;

        /** 색을 채운 띠로 그릴 일정: 이틀 이상 이어지는 일정과 종일 일정(하루짜리도, 1.45부터). 한 달 위젯에서는 칸을 가로지르는 띠 */
        boolean multi() {
            return !day.equals(endDay) || allDay;
        }
    }

    /** 여러 날 일정의 한 주 조각: a~b는 그 달의 날짜 숫자, lane은 그 주 안에서의 줄 */
    private static final class Seg {
        Ev e;
        int a, b, lane;
        boolean head, tail;
    }

    /**
     * 여러 날 일정을 주마다 조각 내어 줄을 정함 (삼성 달력처럼, 근무표 페이지 duty.js weekSegments와 같은 규칙):
     * 먼저 시작한 것, 같으면 긴 것부터 위 줄. 같은 일정은 그 주 안에서 늘 같은 줄
     */
    private static List<Seg> segments(Roster r, int first, int last) {
        String from = r.month + "-01", to = String.format(Locale.ROOT, "%s-%02d", r.month, last);
        List<Ev> multi = new ArrayList<>();
        java.util.Set<Ev> seen = java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());
        for (List<Ev> l : r.events.values()) for (Ev e : l) if (e.multi() && seen.add(e)) multi.add(e);
        multi.sort((x, y) -> x.day.compareTo(y.day) != 0 ? x.day.compareTo(y.day) : y.endDay.compareTo(x.endDay));
        Map<Integer, java.util.Set<Integer>> used = new HashMap<>();
        List<Seg> out = new ArrayList<>();
        for (Ev e : multi) {
            int a0 = e.day.compareTo(from) < 0 ? 1 : dayNum(e.day), z = e.endDay.compareTo(to) > 0 ? last : dayNum(e.endDay);
            for (int a = a0; a <= z && a >= 1; ) {
                int b = Math.min(z, a + 6 - (first + a - 1) % 7);   // 이 주 토요일까지
                int lane = 0;
                while (true) {
                    boolean busy = false;
                    for (int d = a; d <= b && !busy; d++) busy = used.containsKey(d) && used.get(d).contains(lane);
                    if (!busy) break;
                    lane++;
                }
                for (int d = a; d <= b; d++) {
                    if (!used.containsKey(d)) used.put(d, new java.util.HashSet<>());
                    used.get(d).add(lane);
                }
                Seg g = new Seg();
                g.e = e;
                g.a = a;
                g.b = b;
                g.lane = lane;
                g.head = a == a0 && e.day.compareTo(from) >= 0;
                g.tail = b == z && e.endDay.compareTo(to) <= 0;
                out.add(g);
                a = b + 1;
            }
        }
        return out;
    }

    private static int dayNum(String day) {
        try {
            return Integer.parseInt(day.substring(8, 10));
        } catch (Exception e) {
            return 0;
        }
    }

    private static String addDays(String day, int n) {
        try {
            SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT);
            Calendar cal = Calendar.getInstance();
            cal.setTime(f.parse(day));
            cal.add(Calendar.DAY_OF_MONTH, n);
            return f.format(cal.getTime());
        } catch (Exception e) {
            return day;
        }
    }

    private static int weekday(String day) {
        try {
            Calendar cal = Calendar.getInstance();
            cal.setTime(new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).parse(day));
            return cal.get(Calendar.DAY_OF_WEEK) - 1;
        } catch (Exception e) {
            return 0;
        }
    }

    // ==========================================
    // 그리기 (단위는 dp)
    // ==========================================
    static int mix(int c, int to, float f) {
        int r = Math.round(Color.red(c) + (Color.red(to) - Color.red(c)) * f);
        int g = Math.round(Color.green(c) + (Color.green(to) - Color.green(c)) * f);
        int b = Math.round(Color.blue(c) + (Color.blue(to) - Color.blue(c)) * f);
        return Color.rgb(r, g, b);
    }

    private static final class Painter {
        final Canvas cv;
        final float w, h;
        final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);

        Painter(Canvas cv, float w, float h) {
            this.cv = cv;
            this.w = w;
            this.h = h;
        }

        /** 흰 배경의 불투명도 (0~255). 위젯마다 고른 투명도(1.25부터)를 뺀 값 */
        int bgAlpha = 255;

        void background(int transparency) {
            bgAlpha = Math.round(255 * (100 - Math.max(0, Math.min(100, transparency))) / 100f);
            fill.setColor(Color.argb(bgAlpha, 255, 255, 255));
            if (bgAlpha > 0) cv.drawRoundRect(new RectF(0, 0, w, h), 16, 16, fill);
        }

        /** 달력이 차지한 자리 (위젯 위에 날짜마다 누를 자리를 겹치려고): 그린 달, 1일의 요일, 마지막 날, 주 수. 안 그렸으면 month null */
        String gridMonth;
        int gridFirst, gridLast, gridRows;

        float textAt(String s, float x, float y, float size, int color, boolean bold, Paint.Align align) {
            text.setTextSize(size);
            text.setColor(color);
            text.setTypeface(bold ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
            text.setTextAlign(align);
            cv.drawText(s, x, y, text);
            return text.measureText(s);
        }

        String fit(String s, float size, float max) {
            text.setTextSize(size);
            if (text.measureText(s) <= max) return s;
            while (s.length() > 1 && text.measureText(s + "…") > max) s = s.substring(0, s.length() - 1);
            return s + "…";
        }

        /** 근무 배지: 가운데 (cx, cy), 높이 bh */
        void badge(Type t, float cx, float cy, float bh, float maxW, float size) {
            String s = fit(t.code, size, maxW - 6);
            text.setTextSize(size);
            text.setTypeface(Typeface.DEFAULT_BOLD);
            float bw = Math.min(maxW, Math.max(bh * 1.2f, text.measureText(s) + 8));
            fill.setColor(mix(t.color, 0xFFFFFFFF, 0.8f));
            cv.drawRoundRect(new RectF(cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2), 4, 4, fill);
            Paint.FontMetrics fm = text.getFontMetrics();
            textAt(s, cx, cy - (fm.ascent + fm.descent) / 2, size, mix(t.color, 0xFF000000, 0.5f), true, Paint.Align.CENTER);
        }

        void message(String s) {
            textAt(fit(s, 15, w - 24), w / 2, h / 2 + 5, 15, MUTED, false, Paint.Align.CENTER);
        }

        void stale(String s) {
            textAt(s, w - 10, h - 6, 12, FAINT, false, Paint.Align.RIGHT);
        }

        /**
         * 글자를 너비에 맞게 줄로 나눔 (글자 단위, 띄어쓰기가 줄 뒤쪽에 있으면 거기서), maxLines 줄까지 —
         * 그래도 남으면 마지막 줄 끝을 '…'로 줄임 (1.22부터 잘리는 일정 이름은 아랫줄에 이어서)
         */
        List<String> wrap(String s, float size, float max, int maxLines) {
            text.setTextSize(size);
            List<String> out = new ArrayList<>();
            String rest = s.trim();
            while (!rest.isEmpty() && out.size() < maxLines) {
                if (out.size() == maxLines - 1 || text.measureText(rest) <= max) {
                    out.add(fit(rest, size, max));
                    break;
                }
                int n = rest.length();
                while (n > 1 && text.measureText(rest, 0, n) > max) n--;
                int sp = rest.lastIndexOf(' ', n);
                if (sp > n / 2) n = sp;
                out.add(rest.substring(0, n).trim());
                rest = rest.substring(n).trim();
            }
            return out;
        }

        /** 일정 한 줄 높이·줄 사이·글자 (dp). 1.24부터 1씩 더 크게 (날짜·근무 15, 일정 11) */
        static final float EV_LINE = 13, EV_GAP = 1, EV_TEXT = 11, EV_BASE = 2.8f;

        /** 하루 일정: 왼쪽 캘린더 색 띠 + 이름 (lines 줄) */
        void eventLine(Ev e, List<String> lines, RectF r) {
            fill.setColor(mix(e.color, 0xFFFFFFFF, 0.85f));
            cv.drawRect(r, fill);
            fill.setColor(e.color);
            cv.drawRect(new RectF(r.left, r.top, r.left + 2, r.bottom), fill);
            text.setTypeface(Typeface.DEFAULT);
            for (int i = 0; i < lines.size(); i++) {
                float base = r.top + (i + 1) * EV_LINE + i * EV_GAP - EV_BASE;
                textAt(lines.get(i), r.left + 3.5f, base, EV_TEXT, TEXT, false, Paint.Align.LEFT);
            }
        }

        /** 여러 날 일정 띠: 칸 사이 틈까지 이어서, 시작·끝 날만 모서리를 둥글게. 이름은 흰 글자, 잘리면 그 줄 높이만큼(두 줄까지) */
        void eventSpan(Ev e, RectF r, boolean head, boolean tail, int lines) {
            fill.setColor(e.color);
            cv.drawRoundRect(r, 2.5f, 2.5f, fill);
            if (!head) cv.drawRect(new RectF(r.left, r.top, r.left + 3, r.bottom), fill);
            if (!tail) cv.drawRect(new RectF(r.right - 3, r.top, r.right, r.bottom), fill);
            float max = r.width() - 6;
            if (max >= 6) {
                text.setTypeface(Typeface.DEFAULT_BOLD);
                List<String> l = wrap(e.title, EV_TEXT, max, lines);
                for (int i = 0; i < l.size(); i++) {
                    float base = r.top + (i + 1) * EV_LINE + i * EV_GAP - EV_BASE;
                    textAt(l.get(i), r.left + 3, base, EV_TEXT, 0xFFFFFFFF, true, Paint.Align.LEFT);
                }
            }
        }

        /** 띠 이름이 한 줄에 다 들어가는지 (굵은 글자 기준) */
        boolean spanFits(Ev e, float width) {
            text.setTypeface(Typeface.DEFAULT_BOLD);
            text.setTextSize(EV_TEXT);
            return text.measureText(e.title) <= width - 6;
        }

        /** 다 못 넣은 일정 수: 칸 마지막 줄 오른쪽 (흰 바탕 위에) */
        void more(int n, RectF line) {
            String s = "+" + n;
            text.setTypeface(Typeface.DEFAULT_BOLD);
            text.setTextSize(10.5f);
            float tw = text.measureText(s) + 3;
            fill.setColor(Color.argb(Math.round(bgAlpha * 0.95f), 255, 255, 255));
            cv.drawRect(new RectF(line.right - tw, line.top, line.right, line.bottom), fill);
            textAt(s, line.right - 1, line.bottom - EV_BASE, 10.5f, MUTED, true, Paint.Align.RIGHT);
        }

        /** 일정 줄을 넣을 자리가 없는 칸: 맨 아래 색 띠 (하루 일정은 그 칸에, 여러 날 일정은 칸을 넘어 이어서) */
        void eventBar(List<Ev> evs, RectF cell, float bottom) {
            int n = Math.min(3, evs.size());
            if (n == 0) return;
            float x0 = cell.left + 4, seg = (cell.width() - 8 - (n - 1)) / n;
            for (int i = 0; i < n; i++) {
                fill.setColor(evs.get(i).color);
                float x = x0 + i * (seg + 1);
                cv.drawRect(new RectF(x, bottom - 2, x + seg, bottom), fill);
            }
        }

        /** 줄임표 없이 자름 (칸이 좁아 '…'이 한 글자 자리를 차지하는 게 아까움) */
        String fitClip(String s, float size, float max) {
            text.setTextSize(size);
            while (s.length() > 1 && text.measureText(s) > max) s = s.substring(0, s.length() - 1);
            return s;
        }

        /** 한 달 위젯 맨 위 자리 (dp): 화살표 동그라미 지름, 제목과 화살표 사이, '이번 달로' 글자 */
        static final float NAV_D = 24, NAV_GAP = 4, BACK_TEXT = 13;
        static final String BACK = "이번 달로";

        /** 그린 제목 (위젯 위에 겹치는 누를 자리가 이 글자 폭에 맞춤). 제목을 안 그렸으면 null */
        String navTitle;

        /**
         * 한 달 위젯 맨 위: ‹ 11월 근무 · 사람 › — 오른쪽은 이번 달이면 오늘·내일 근무, 다른 달이면 '이번 달로'.
         * 누르는 건 그림 위에 겹친 투명한 자리 (layout/duty_month_widget.xml)
         */
        void header(int mo, String person, Roster r, boolean current) {
            float pad = 10, cy = pad + 12;
            float rightW;
            String right = null;
            int rightColor = MUTED;
            if (current && r != null) {
                Type t0 = r.at(r.today), t1 = r.at(addDays(r.today, 1));
                right = "오늘 " + (t0 == null ? "–" : t0.code) + " · 내일 " + (t1 == null ? "–" : t1.code);
                if (t0 != null) rightColor = mix(t0.color, 0xFF000000, 0.4f);
                text.setTypeface(Typeface.DEFAULT_BOLD);
                text.setTextSize(14);
                rightW = text.measureText(right);
            } else if (current) {
                rightW = 0;
            } else {
                text.setTypeface(Typeface.DEFAULT_BOLD);
                text.setTextSize(BACK_TEXT);
                rightW = text.measureText(BACK) + 18;
            }
            float titleMax = Math.max(30, w - pad * 2 - (NAV_D + NAV_GAP) * 2 - rightW - 8);
            text.setTypeface(Typeface.DEFAULT_BOLD);
            navTitle = fit(mo + "월 근무" + (person.isEmpty() ? "" : " · " + person), 16, titleMax);
            arrow(pad + NAV_D / 2, cy, true);
            float tw = textAt(navTitle, pad + NAV_D + NAV_GAP, cy + 5.6f, 16, TEXT, true, Paint.Align.LEFT);
            arrow(pad + NAV_D + NAV_GAP + tw + NAV_GAP + NAV_D / 2, cy, false);
            if (right != null) {
                textAt(right, w - pad, cy + 5, 14, rightColor, true, Paint.Align.RIGHT);
            } else if (!current) {
                fill.setColor(0xFFE6F1FB);
                cv.drawRoundRect(new RectF(w - pad - rightW, cy - 11, w - pad, cy + 11), 11, 11, fill);
                textAt(BACK, w - pad - rightW / 2, cy + 4.6f, BACK_TEXT, 0xFF185FA5, true, Paint.Align.CENTER);
            }
        }

        /** 달 넘기기 화살표: 옅은 회색 동그라미 안에 ‹ 또는 › */
        void arrow(float cx, float cy, boolean left) {
            fill.setColor(0xFFF3F4F6);
            cv.drawCircle(cx, cy, NAV_D / 2, fill);
            Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
            line.setStyle(Paint.Style.STROKE);
            line.setStrokeWidth(1.8f);
            line.setStrokeCap(Paint.Cap.ROUND);
            line.setStrokeJoin(Paint.Join.ROUND);
            line.setColor(MUTED);
            float s = left ? 1 : -1;
            android.graphics.Path p = new android.graphics.Path();
            p.moveTo(cx + 2 * s, cy - 5);
            p.lineTo(cx - 3 * s, cy);
            p.lineTo(cx + 2 * s, cy + 5);
            cv.drawPath(p, line);
        }

        /** 다른 달을 받는 중이거나 못 받았을 때: 맨 위는 그대로, 아래에 안내 */
        void monthMessage(int mo, String person, boolean current, String s) {
            header(mo, person, null, current);
            textAt(fit(s, 15, w - 24), w / 2, (h + 34) / 2 + 5, 15, MUTED, false, Paint.Align.CENTER);
        }

        /** 한 달: 맨 위(‹ 달·사람 › · 오늘·내일) · 요일 · 날짜마다 근무 배지 · 일정 (하루 일정은 줄마다, 여러 날 일정은 이어진 띠) */
        void month(Roster r, boolean current) {
            float pad = 10;
            String[] ym = r.month.split("-");
            int y = Integer.parseInt(ym[0]), mo = Integer.parseInt(ym[1]);
            header(mo, r.personName, r, current);

            Calendar cal = Calendar.getInstance();
            cal.clear();
            cal.set(y, mo - 1, 1);
            int first = cal.get(Calendar.DAY_OF_WEEK) - 1, last = cal.getActualMaximum(Calendar.DAY_OF_MONTH);
            int rows = (first + last + 6) / 7;
            float top = pad + 28, colW = (w - pad * 2) / 7;
            for (int i = 0; i < 7; i++) {
                textAt(String.valueOf(WD.charAt(i)), pad + colW * i + colW / 2, top + 13, 13, i == 0 ? SUN : i == 6 ? SAT : FAINT, false, Paint.Align.CENTER);
            }
            top += 18;
            float cellH = (h - top - pad + 2) / rows, gap = 2;
            boolean roomy = cellH >= 36;
            // 칸 안 자리 (모든 칸이 같아야 띠가 같은 높이): 날짜 15dp · 근무 배지 (일정이 있든 없든 같은 크기) · 일정 줄
            float bh = Math.min(19, cellH - gap - 21);
            float evTop = 17 + bh + 1, evH = cellH - gap - evTop - 1;
            int fit = roomy && evH >= EV_LINE ? (int) ((evH + EV_GAP) / (EV_LINE + EV_GAP)) : 0;
            gridMonth = r.month;
            gridFirst = first;
            gridLast = last;
            gridRows = rows;
            // 구분선 (1.25부터): 주마다 가로선 — 칸 사이 틈 한가운데 (날짜 사이 세로선은 1.26에서 뺌)
            Paint div = new Paint();
            div.setStrokeWidth(1);
            div.setColor(0x24111827);
            for (int row = 0; row < rows; row++) cv.drawLine(pad, top + cellH * row, w - pad, top + cellH * row, div);
            List<Seg> segs = segments(r, first, last);
            RectF[] cells = new RectF[last + 1];
            for (int day = 1; day <= last; day++) {
                int idx = first + day - 1, col = idx % 7, row = idx / 7;
                cells[day] = new RectF(pad + colW * col + gap / 2, top + cellH * row + gap / 2, pad + colW * (col + 1) - gap / 2, top + cellH * (row + 1) - gap / 2);
            }
            // 띠 줄 높이 (주마다): 그 주 그 줄의 띠 이름 중 하나라도 한 줄에 안 들어가면 두 줄
            Map<Integer, Integer> laneH = new HashMap<>();
            for (Seg g : segs) {
                int key = ((first + g.a - 1) / 7) * 100 + g.lane;
                RectF a = cells[g.a], b = cells[g.b];
                int need = spanFits(g.e, (b.right - 2) - (a.left + 2)) ? 1 : 2;
                laneH.put(key, Math.max(need, laneH.containsKey(key) ? laneH.get(key) : 1));
            }
            int[] hidden = new int[last + 1];
            for (int day = 1; day <= last; day++) {
                int col = (first + day - 1) % 7, week = (first + day - 1) / 7;
                String key = String.format(Locale.ROOT, "%s-%02d", r.month, day);
                RectF cell = cells[day];
                Type t = r.at(key);
                boolean today = key.equals(r.today);
                String hol = r.holShort.get(key);
                int numColor = hol != null || col == 0 ? SUN : col == 6 ? SAT : MUTED;
                List<Ev> singles = new ArrayList<>();
                for (Ev e : r.eventsAt(key)) if (!e.multi()) singles.add(e);
                int lanes = 0, overHidden = 0;
                boolean anyMulti = false;
                for (Seg g : segs) {
                    if (g.a > day || day > g.b) continue;
                    anyMulti = true;
                    lanes = Math.max(lanes, g.lane + 1);
                    if (laneSlot(laneH, week, g.lane) + laneHeight(laneH, week, g.lane) > fit) overHidden++;
                }
                if (roomy) {
                    if (hol != null) {
                        // 배경을 투명하게 한 위젯에서도 보이게 너무 옅어지지는 않게
                        fill.setColor((Math.max(bgAlpha, 170) << 24) | (HOL_BG & 0xFFFFFF));
                        cv.drawRoundRect(cell, 5, 5, fill);
                    }
                    textAt(String.valueOf(day), cell.centerX(), cell.top + 15, 15, today ? GREEN : numColor, true, Paint.Align.CENTER);
                    if (t != null) badge(t, cell.centerX(), cell.top + 17 + bh / 2, bh, cell.width() - 2, Math.min(15, bh - 4));
                    if (fit > 0) {
                        // 띠 줄 다음부터 하루 일정: 이름이 잘리면 두 줄까지 (자리가 한 줄뿐이면 한 줄로 줄임)
                        int slot = Math.min(fit, laneSlot(laneH, week, lanes)), shown = 0;
                        float tw = cell.width() - 4 - 4;
                        // 공휴일 이름: 일정보다 먼저 한 줄 (빨간 글자, 가운데)
                        if (hol != null && slot < fit) {
                            float ly = cell.top + evTop + slot * (EV_LINE + EV_GAP);
                            textAt(fit(hol, EV_TEXT, cell.width() - 4), cell.centerX(), ly + EV_LINE - EV_BASE, EV_TEXT, SUN, true, Paint.Align.CENTER);
                            slot++;
                        }
                        for (Ev e : singles) {
                            if (slot >= fit) break;
                            List<String> lines = wrap(e.title, EV_TEXT, tw, Math.min(2, fit - slot));
                            if (lines.isEmpty()) lines.add("");
                            float ly = cell.top + evTop + slot * (EV_LINE + EV_GAP);
                            float lh = lines.size() * EV_LINE + (lines.size() - 1) * EV_GAP;
                            eventLine(e, lines, new RectF(cell.left + 2, ly, cell.right - 2, ly + lh));
                            slot += lines.size();
                            shown++;
                        }
                        hidden[day] = singles.size() - shown + overHidden;
                    } else {
                        eventBar(singles, cell, cell.bottom - (anyMulti ? 5 : 2));
                    }
                } else {
                    // 칸이 낮으면: 근무 색을 칸에 깔고 날짜만 (근무 글자는 생략)
                    if (t != null) {
                        fill.setColor(mix(t.color, 0xFFFFFFFF, 0.75f));
                        cv.drawRoundRect(cell, 4, 4, fill);
                    }
                    text.setTextSize(14);
                    text.setTypeface(Typeface.DEFAULT_BOLD);
                    Paint.FontMetrics fm = text.getFontMetrics();
                    textAt(String.valueOf(day), cell.centerX(), cell.centerY() - (fm.ascent + fm.descent) / 2, 14,
                            hol != null ? SUN : t != null ? mix(t.color, 0xFF000000, 0.5f) : today ? GREEN : numColor, true, Paint.Align.CENTER);
                    eventBar(singles, cell, cell.bottom - (anyMulti ? 5 : 2));
                }
                if (today) {
                    Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
                    line.setStyle(Paint.Style.STROKE);
                    line.setStrokeWidth(1.6f);
                    line.setColor(GREEN);
                    cv.drawRoundRect(cell, 5, 5, line);
                }
            }
            // 여러 날 일정: 칸을 다 그린 뒤 위에 이어서 (줄이 없으면 맨 아래 가는 띠로 이어서)
            for (Seg g : segs) {
                RectF a = cells[g.a], b = cells[g.b];
                if (fit > 0) {
                    int week = (first + g.a - 1) / 7, slot = laneSlot(laneH, week, g.lane), lh = laneHeight(laneH, week, g.lane);
                    if (slot + lh > fit) continue;
                    float ly = a.top + evTop + slot * (EV_LINE + EV_GAP);
                    eventSpan(g.e, new RectF(a.left + 2, ly, b.right - 2, ly + lh * EV_LINE + (lh - 1) * EV_GAP), g.head, g.tail, lh);
                } else if (g.lane == 0) {
                    fill.setColor(g.e.color);
                    cv.drawRect(new RectF(a.left + (g.head ? 4 : 0), a.bottom - 4, b.right - (g.tail ? 4 : 0), a.bottom - 2), fill);
                }
            }
            if (fit > 0) {
                for (int day = 1; day <= last; day++) {
                    if (hidden[day] == 0) continue;
                    RectF c = cells[day];
                    float ly = c.top + evTop + (fit - 1) * (EV_LINE + EV_GAP);
                    more(hidden[day], new RectF(c.left + 2, ly, c.right - 2, ly + EV_LINE));
                }
            }
        }

        /** 그 주 그 띠 줄의 높이 (1 또는 2줄) */
        static int laneHeight(Map<Integer, Integer> laneH, int week, int lane) {
            Integer v = laneH.get(week * 100 + lane);
            return v == null ? 1 : v;
        }

        /** 그 주 그 띠 줄이 시작하는 줄 자리 (위 띠 줄들의 높이를 더함) */
        static int laneSlot(Map<Integer, Integer> laneH, int week, int lane) {
            int n = 0;
            for (int l = 0; l < lane; l++) n += laneHeight(laneH, week, l);
            return n;
        }

        /** 오늘 일정 한 줄: '● 10:00 병원 ● 19:00 운동 외 1' (자리가 모자라면 '외 n') */
        void todayEvents(List<Ev> evs, String day, float x0, float y, float maxW) {
            float x = x0, right = x0 + maxW;
            for (int i = 0; i < evs.size(); i++) {
                Ev e = evs.get(i);
                String s = (!e.allDay && e.day.equals(day) ? e.start + " " : "") + e.title;
                int left = evs.size() - i - 1;
                text.setTypeface(Typeface.DEFAULT);
                text.setTextSize(13);
                float rest = left > 0 ? text.measureText("외 " + left) + 2 : 0;
                float avail = right - x - 9 - rest;
                if (i > 0 && avail < 34) {
                    textAt("외 " + (evs.size() - i), x, y, 13, FAINT, false, Paint.Align.LEFT);
                    return;
                }
                fill.setColor(e.color);
                cv.drawCircle(x + 3.5f, y - 4.6f, 3.5f, fill);
                String shown = fit(s, 13, Math.max(14, avail));
                x += 9 + textAt(shown, x + 9, y, 13, TEXT, false, Paint.Align.LEFT) + 7;
                if (!shown.equals(s)) {
                    if (left > 0) textAt("외 " + left, x - 4, y, 13, FAINT, false, Paint.Align.LEFT);
                    return;
                }
            }
        }

        /** 작게: 오늘 근무(이름·시간) + 오른쪽에 다음 사흘 */
        void today(Roster r) {
            float pad = 10;
            Type t = r.at(r.today);
            int wd = weekday(r.today);
            String[] p = r.today.split("-");
            String date = "오늘 " + Integer.parseInt(p[1]) + "/" + Integer.parseInt(p[2]) + " (" + WD.charAt(wd) + ")";
            String label = date + (r.personName.isEmpty() ? "" : " · " + r.personName);
            boolean side = w >= 160;
            float leftW = side ? w - pad * 2 - 68 : w - pad * 2;
            float mid = h / 2;
            List<Ev> evs = h >= 64 ? r.eventsAt(r.today) : new ArrayList<>();
            // 위젯이 높으면 오늘 일정을 한 줄에 하나씩, 잘리는 이름은 두 줄까지 (라벨 17 + 근무 25 + 일정 줄마다 16). 1.24부터 글자 1씩 크게
            int lines = (int) ((h - 2 * pad - 42) / 16);
            if (!evs.isEmpty() && lines >= 2) {
                List<List<String>> rowsOf = new ArrayList<>();
                int used = 0;
                for (Ev e : evs) {
                    if (used >= lines) break;
                    String s = (!e.allDay && e.day.equals(r.today) ? e.start + " " : "") + e.title;
                    List<String> l = wrap(s, 13, leftW - 9, Math.min(2, lines - used));
                    rowsOf.add(l);
                    used += l.size();
                }
                int rest = evs.size() - rowsOf.size();
                if (rest > 0) {
                    // '외 n' 자리만큼 마지막 줄을 다시 맞춤
                    List<String> lastRows = rowsOf.get(rowsOf.size() - 1);
                    text.setTextSize(13);
                    float moreW = text.measureText("외 " + rest) + 6;
                    lastRows.set(lastRows.size() - 1, fit(lastRows.get(lastRows.size() - 1), 13, leftW - 9 - moreW));
                }
                float top = (h - (42 + used * 16)) / 2;
                todayLabel(r, date, label, pad, top + 13, leftW);
                if (t == null) {
                    textAt("근무 없음", pad, top + 35, 18, FAINT, false, Paint.Align.LEFT);
                } else {
                    float nw = textAt(fit(t.name, 19, leftW), pad, top + 35, 19, mix(t.color, 0xFF000000, 0.4f), true, Paint.Align.LEFT);
                    if (!t.time.isEmpty() && nw + 6 + 60 <= leftW) textAt(t.time, pad + nw + 6, top + 35, 13, MUTED, false, Paint.Align.LEFT);
                }
                int row = 0;
                for (int i = 0; i < rowsOf.size(); i++) {
                    Ev e = evs.get(i);
                    List<String> l = rowsOf.get(i);
                    fill.setColor(e.color);
                    cv.drawCircle(pad + 3.5f, top + 42 + 16 * row + 13 - 4.6f, 3.5f, fill);
                    for (String line : l) {
                        textAt(line, pad + 9, top + 42 + 16 * row + 13, 13, TEXT, false, Paint.Align.LEFT);
                        row++;
                    }
                }
                if (rest > 0) textAt("외 " + rest, pad + leftW, top + 42 + 16 * (row - 1) + 13, 13, FAINT, false, Paint.Align.RIGHT);
                nextDays(r, pad, h / 2, side);
                return;
            }
            boolean withEv = !evs.isEmpty();
            float up = withEv ? 9 : 0;     // 오늘 일정 줄 자리만큼 위로
            todayLabel(r, date, label, pad, mid - 15 - up, leftW);
            if (t == null) {
                textAt("근무 없음", pad, mid + 7 - up, 18, FAINT, false, Paint.Align.LEFT);
            } else if (withEv) {
                // 근무 시간은 이름 옆으로 (아래 줄은 일정)
                float nw = textAt(fit(t.name, 19, leftW), pad, mid + 8 - up, 19, mix(t.color, 0xFF000000, 0.4f), true, Paint.Align.LEFT);
                if (!t.time.isEmpty() && nw + 6 + 60 <= leftW) textAt(t.time, pad + nw + 6, mid + 8 - up, 13, MUTED, false, Paint.Align.LEFT);
            } else {
                textAt(fit(t.name, 19, leftW), pad, mid + 8, 19, mix(t.color, 0xFF000000, 0.4f), true, Paint.Align.LEFT);
                if (!t.time.isEmpty() && h >= 60) textAt(t.time, pad, mid + 25, 13, MUTED, false, Paint.Align.LEFT);
            }
            if (withEv) todayEvents(evs, r.today, pad, mid + 29 - up, leftW);
            nextDays(r, pad, mid, side);
        }

        /** 작은 위젯 맨 위 '오늘 12/25 (금) 성탄절 · 예예' — 공휴일이면 이름을 빨갛게 (자리가 모자라면 사람 이름부터 뺌) */
        void todayLabel(Roster r, String date, String label, float x, float y, float maxW) {
            String hol = r.holName.get(r.today);
            if (hol == null) {
                textAt(fit(label, 13, maxW), x, y, 13, MUTED, false, Paint.Align.LEFT);
                return;
            }
            hol = r.holShort.containsKey(r.today) && !r.holShort.get(r.today).isEmpty() ? r.holShort.get(r.today) : hol;
            String person = r.personName.isEmpty() ? "" : " · " + r.personName;
            text.setTypeface(Typeface.DEFAULT);
            text.setTextSize(13);
            float dw = text.measureText(date + " ");
            text.setTypeface(Typeface.DEFAULT_BOLD);
            float hw = text.measureText(hol);
            text.setTypeface(Typeface.DEFAULT);
            if (dw + hw > maxW) {
                // 이름이 다 안 들어가면(작은 위젯) 이름은 빼고 날짜를 빨갛게 — 잘린 이름이 오른쪽 '내일'과 겹쳤음
                textAt(fit(date, 13, maxW), x, y, 13, SUN, true, Paint.Align.LEFT);
                return;
            }
            if (dw + hw + text.measureText(person) > maxW) person = "";
            float nx = x + textAt(date + " ", x, y, 13, MUTED, false, Paint.Align.LEFT);
            nx += textAt(hol, nx, y, 13, SUN, true, Paint.Align.LEFT);
            if (!person.isEmpty()) textAt(person, nx, y, 13, MUTED, false, Paint.Align.LEFT);
        }

        /** 작은 위젯 오른쪽: 내일부터 사흘(높이가 낮으면 이틀) 근무 */
        void nextDays(Roster r, float pad, float mid, boolean side) {
            if (!side) return;
            int n = h >= 70 ? 3 : 2;
            float rowH = Math.min(20, (h - 12) / n), y0 = mid - rowH * n / 2;
            for (int i = 1; i <= n; i++) {
                String day = addDays(r.today, i);
                Type nt = r.at(day);
                float cy = y0 + rowH * (i - 1) + rowH / 2;
                boolean hol = r.holName.containsKey(day);
                textAt(i == 1 ? "내일" : String.valueOf(WD.charAt(weekday(day))), w - pad - 40, cy + 4.8f, 13, hol ? SUN : FAINT, hol, Paint.Align.RIGHT);
                if (nt != null) badge(nt, w - pad - 18, cy, rowH - 3, 36, 13);
                else textAt("–", w - pad - 18, cy + 4.8f, 13, FAINT, false, Paint.Align.CENTER);
            }
        }
    }
}
