package kr.home.ledgernotify;

import android.Manifest;
import android.content.ContentUris;
import android.content.Context;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.provider.CalendarContract;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.Set;
import java.util.TimeZone;

/**
 * 휴대폰 캘린더 읽기 (1.16부터): 휴대폰에 연결된 구글 계정 등의 캘린더 일정을 근무표 달력에 함께 보여 줌.
 * 구글 로그인 없이 휴대폰이 맞춰 둔 캘린더(CalendarContract)를 읽기만 하고, 서버로 보내지 않음 (이 휴대폰에서만 보임).
 */
final class PhoneCalendar {
    private PhoneCalendar() {}

    static boolean allowed(Context c) {
        return c.checkSelfPermission(Manifest.permission.READ_CALENDAR) == PackageManager.PERMISSION_GRANTED;
    }

    private static String hex(int color) {
        return String.format(Locale.ROOT, "#%06X", color & 0xFFFFFF);
    }

    /** 일정 넣기·고치기·지우기 권한 (1.44부터, 처음 저장할 때 물음) */
    static boolean canWrite(Context c) {
        return c.checkSelfPermission(Manifest.permission.WRITE_CALENDAR) == PackageManager.PERMISSION_GRANTED;
    }

    /** 휴대폰의 캘린더 목록 [{id, name, account, color, shown, writable}] (휴대폰 캘린더 앱에서 숨긴 것은 뺌).
     *  writable: 일정을 넣을 수 있는 캘린더 (공휴일·구독 캘린더처럼 읽기 전용은 false) */
    static JSONArray calendars(Context c, Set<String> hidden) throws JSONException {
        JSONArray out = new JSONArray();
        if (!allowed(c)) return out;
        String[] cols = {CalendarContract.Calendars._ID, CalendarContract.Calendars.CALENDAR_DISPLAY_NAME,
                CalendarContract.Calendars.ACCOUNT_NAME, CalendarContract.Calendars.CALENDAR_COLOR,
                CalendarContract.Calendars.CALENDAR_ACCESS_LEVEL};
        try (Cursor q = c.getContentResolver().query(CalendarContract.Calendars.CONTENT_URI, cols,
                CalendarContract.Calendars.VISIBLE + "=1", null,
                CalendarContract.Calendars.ACCOUNT_NAME + "," + CalendarContract.Calendars.CALENDAR_DISPLAY_NAME)) {
            while (q != null && q.moveToNext()) {
                String id = String.valueOf(q.getLong(0));
                out.put(new JSONObject().put("id", id).put("name", q.getString(1)).put("account", q.getString(2))
                        .put("color", hex(q.getInt(3))).put("shown", !hidden.contains(id))
                        .put("writable", q.getInt(4) >= CalendarContract.Calendars.CAL_ACCESS_CONTRIBUTOR));
            }
        } catch (SecurityException e) {
            // 권한을 막 끔
        }
        return out;
    }

    /**
     * from~to(yyyy-MM-dd, 끝 날 포함) 사이의 일정 [{day, endDay, allDay, start, end, title, color,
     * id, calId, begin, recurring, editable, location, desc}].
     * 반복 일정은 날마다 따로 (Instances). 여러 날 일정은 day~endDay (페이지가 날마다 나눠 그림).
     * id·calId·begin·recurring·editable·location·desc는 1.44부터 (근무표에서 고치기·지우기·캘린더 앱에서 열기)
     */
    static JSONArray events(Context c, String from, String to, Set<String> hidden) throws JSONException {
        JSONArray out = new JSONArray();
        if (!allowed(c)) return out;
        SimpleDateFormat local = new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT);
        SimpleDateFormat utc = new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT);
        utc.setTimeZone(TimeZone.getTimeZone("UTC"));
        SimpleDateFormat hm = new SimpleDateFormat("HH:mm", Locale.ROOT);
        long begin, end;
        try {
            // 종일 일정은 UTC 자정 기준이라 앞뒤로 하루씩 넉넉히 (페이지가 그 달만 골라 씀)
            begin = local.parse(from).getTime() - 86400000L;
            end = local.parse(to).getTime() + 2 * 86400000L;
        } catch (java.text.ParseException | NullPointerException e) {
            return out;
        }
        Uri.Builder b = CalendarContract.Instances.CONTENT_URI.buildUpon();
        ContentUris.appendId(b, begin);
        ContentUris.appendId(b, end);
        String[] cols = {CalendarContract.Instances.TITLE, CalendarContract.Instances.BEGIN, CalendarContract.Instances.END,
                CalendarContract.Instances.ALL_DAY, CalendarContract.Instances.CALENDAR_ID, CalendarContract.Instances.DISPLAY_COLOR,
                CalendarContract.Instances.EVENT_ID, CalendarContract.Instances.RRULE, CalendarContract.Instances.RDATE,
                CalendarContract.Instances.ORIGINAL_ID, CalendarContract.Instances.CALENDAR_ACCESS_LEVEL,
                CalendarContract.Instances.EVENT_LOCATION, CalendarContract.Instances.DESCRIPTION};
        try (Cursor q = c.getContentResolver().query(b.build(), cols,
                // 상태가 빈(NULL) 일정도: 앱에서 막 넣은 일정은 동기화 전까지 STATUS가 비어 있어 '!= 취소'만으로는 빠졌음 (1.45)
                CalendarContract.Instances.VISIBLE + "=1 AND (" + CalendarContract.Instances.STATUS + " IS NULL OR "
                        + CalendarContract.Instances.STATUS + "!=" + CalendarContract.Instances.STATUS_CANCELED + ")",
                null, CalendarContract.Instances.BEGIN)) {
            while (q != null && q.moveToNext()) {
                if (hidden.contains(String.valueOf(q.getLong(4)))) continue;
                long s = q.getLong(1), e = q.getLong(2);
                boolean allDay = q.getInt(3) == 1;
                SimpleDateFormat f = allDay ? utc : local;
                // 끝 시각은 그 순간을 빼고 (종일 일정은 다음 날 0시가 끝, 자정에 끝나는 일정도 그 전날까지)
                long last = e > s ? e - 1 : s;
                String title = q.getString(0);
                JSONObject o = new JSONObject()
                        .put("day", f.format(new Date(s)))
                        .put("endDay", f.format(new Date(last)))
                        .put("allDay", allDay)
                        .put("title", title == null || title.trim().isEmpty() ? "(제목 없음)" : title.trim())
                        .put("color", hex(q.getInt(5)))
                        .put("id", String.valueOf(q.getLong(6)))
                        .put("calId", String.valueOf(q.getLong(4)))
                        .put("begin", s)
                        .put("recurring", !blank(q.getString(7)) || !blank(q.getString(8)) || !blank(q.getString(9)))
                        .put("editable", q.getInt(10) >= CalendarContract.Calendars.CAL_ACCESS_CONTRIBUTOR)
                        .put("location", nz(q.getString(11)))
                        .put("desc", nz(q.getString(12)));
                if (!allDay) o.put("start", hm.format(new Date(s))).put("end", hm.format(new Date(e)));
                out.put(o);
            }
        } catch (SecurityException e) {
            // 권한을 막 끔
        }
        return out;
    }

    private static boolean blank(String s) { return s == null || s.trim().isEmpty(); }
    private static String nz(String s) { return s == null ? "" : s; }

    private static String err(String msg) {
        try {
            return new JSONObject().put("error", msg).toString();
        } catch (JSONException e) {
            return "{\"error\":\"처리하지 못했어요\"}";
        }
    }

    /** 일정을 넣을 수 있는 캘린더인지 */
    private static boolean writableCalendar(Context c, long calId) {
        try (Cursor q = c.getContentResolver().query(ContentUris.withAppendedId(CalendarContract.Calendars.CONTENT_URI, calId),
                new String[]{CalendarContract.Calendars.CALENDAR_ACCESS_LEVEL}, null, null, null)) {
            return q != null && q.moveToFirst() && q.getInt(0) >= CalendarContract.Calendars.CAL_ACCESS_CONTRIBUTOR;
        }
    }

    /** 이미 있는 일정 {calId, recurring, editable}. 없으면 null */
    private static long[] existing(Context c, long id) {
        String[] cols = {CalendarContract.Events.CALENDAR_ID, CalendarContract.Events.RRULE, CalendarContract.Events.RDATE,
                CalendarContract.Events.ORIGINAL_ID, CalendarContract.Events.CALENDAR_ACCESS_LEVEL, CalendarContract.Events.DELETED};
        try (Cursor q = c.getContentResolver().query(ContentUris.withAppendedId(CalendarContract.Events.CONTENT_URI, id), cols, null, null, null)) {
            if (q == null || !q.moveToFirst() || q.getInt(5) == 1) return null;
            boolean rec = !blank(q.getString(1)) || !blank(q.getString(2)) || !blank(q.getString(3));
            return new long[]{q.getLong(0), rec ? 1 : 0, q.getInt(4) >= CalendarContract.Calendars.CAL_ACCESS_CONTRIBUTOR ? 1 : 0};
        }
    }

    /**
     * 일정 넣기·고치기 (1.44부터). o: {id(고칠 때), calId, title, allDay, day, endDay(끝 날 포함), start, end(HH:mm, 종일이 아닐 때), location, desc}.
     * 반환 JSON: {ok:true, id} · {error:"perm"}(쓰기 권한 없음) · {error:"알릴 말"}.
     * 반복 일정은 하나만·전체 고르기가 복잡해 고치지 않음 (페이지는 캘린더 앱에서 열기). 캘린더를 바꾸면 새 캘린더에 넣고 원래 것은 지움
     */
    static String save(Context c, JSONObject o) {
        if (!canWrite(c)) return err("perm");
        try {
            long id = o.optLong("id", 0), calId = o.optLong("calId", 0);
            String title = o.optString("title", "").trim();
            boolean allDay = o.optBoolean("allDay", false);
            String day = o.optString("day", ""), endDay = o.optString("endDay", day);
            if (title.isEmpty()) return err("제목을 넣어 주세요");
            if (title.length() > 200) title = title.substring(0, 200);
            if (calId <= 0 || !writableCalendar(c, calId)) return err("일정을 넣을 수 있는 캘린더를 골라 주세요");
            long s, e;
            String tz;
            try {
                if (allDay) {
                    // 종일 일정: UTC 자정 기준, 끝은 다음 날 0시 (캘린더 규칙)
                    SimpleDateFormat utc = new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT);
                    utc.setTimeZone(TimeZone.getTimeZone("UTC"));
                    utc.setLenient(false);
                    s = utc.parse(day).getTime();
                    e = utc.parse(endDay).getTime() + 86400000L;
                    tz = "UTC";
                } else {
                    SimpleDateFormat local = new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.ROOT);
                    local.setLenient(false);
                    s = local.parse(day + " " + o.optString("start", "")).getTime();
                    e = local.parse(endDay + " " + o.optString("end", "")).getTime();
                    tz = TimeZone.getDefault().getID();
                }
            } catch (java.text.ParseException | NullPointerException ex) {
                return err("날짜·시간을 다시 확인해 주세요");
            }
            if (e <= s) return err("끝이 시작보다 늦어야 해요");

            android.content.ContentValues v = new android.content.ContentValues();
            v.put(CalendarContract.Events.TITLE, title);
            v.put(CalendarContract.Events.DTSTART, s);
            v.put(CalendarContract.Events.DTEND, e);
            v.put(CalendarContract.Events.ALL_DAY, allDay ? 1 : 0);
            v.put(CalendarContract.Events.EVENT_TIMEZONE, tz);
            v.put(CalendarContract.Events.EVENT_LOCATION, o.optString("location", "").trim());
            v.put(CalendarContract.Events.DESCRIPTION, o.optString("desc", "").trim());

            android.content.ContentResolver r = c.getContentResolver();
            if (id > 0) {
                long[] old = existing(c, id);
                if (old == null) return err("이 일정이 없어졌어요. 새로 읽어 볼게요");
                if (old[1] == 1) return err("반복 일정은 캘린더 앱에서 고쳐 주세요");
                if (old[2] == 0) return err("이 캘린더의 일정은 고칠 수 없어요");
                if (old[0] == calId) {
                    r.update(ContentUris.withAppendedId(CalendarContract.Events.CONTENT_URI, id), v, null, null);
                    new Store(c).setLastCalendar(String.valueOf(calId));
                    return new JSONObject().put("ok", true).put("id", String.valueOf(id)).toString();
                }
                // 다른 캘린더로: 새로 넣은 뒤 원래 것을 지움
            }
            v.put(CalendarContract.Events.CALENDAR_ID, calId);
            v.put(CalendarContract.Events.STATUS, CalendarContract.Events.STATUS_CONFIRMED);   // 상태를 비워 두면 동기화 전까지 일정 목록에서 빠졌음 (1.45)
            Uri u = r.insert(CalendarContract.Events.CONTENT_URI, v);
            if (u == null) return err("저장하지 못했어요");
            if (id > 0) r.delete(ContentUris.withAppendedId(CalendarContract.Events.CONTENT_URI, id), null, null);
            new Store(c).setLastCalendar(String.valueOf(calId));
            return new JSONObject().put("ok", true).put("id", String.valueOf(ContentUris.parseId(u))).toString();
        } catch (SecurityException ex) {
            return err("perm");
        } catch (RuntimeException | JSONException ex) {
            return err("저장하지 못했어요");
        }
    }

    /** 일정 지우기 (1.44부터): {ok:true} · {error:"perm"} · {error:"알릴 말"}. 반복 일정은 지우지 않음 (전체가 지워짐) */
    static String delete(Context c, long id) {
        if (!canWrite(c)) return err("perm");
        try {
            long[] old = existing(c, id);
            if (old == null) return "{\"ok\":true}";   // 이미 없음
            if (old[1] == 1) return err("반복 일정은 캘린더 앱에서 지워 주세요");
            if (old[2] == 0) return err("이 캘린더의 일정은 지울 수 없어요");
            c.getContentResolver().delete(ContentUris.withAppendedId(CalendarContract.Events.CONTENT_URI, id), null, null);
            return "{\"ok\":true}";
        } catch (SecurityException ex) {
            return err("perm");
        } catch (RuntimeException ex) {
            return err("지우지 못했어요");
        }
    }
}
