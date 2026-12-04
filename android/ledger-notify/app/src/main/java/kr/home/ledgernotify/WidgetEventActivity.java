package kr.home.ledgernotify;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DatePickerDialog;
import android.app.TimePickerDialog;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.ArrayAdapter;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * 한 달 위젯의 날짜를 누르면 홈 화면 위에 뜨는 작은 창 (1.46부터).
 * - 처음: 그날 근무(위젯이 받아 둔 답)·공휴일·휴대폰 캘린더 일정. '앱에서 열기'를 누르면 앱 근무표의 그날
 * - '＋ 일정 넣기': 같은 창에서 제목·종일/시간·시작·끝·캘린더·장소·메모 → PhoneCalendar.save (근무표 페이지와 같은 길),
 *   쓰기 권한이 없으면 여기서 묻고 허락하면 이어서 저장, 저장하면 위젯을 바로 다시 그리고 닫음
 * - 일정을 누르면 같은 창에서 고치기 (1.47부터): 내용이 채워진 칸 + 지우기(한 번 물음)·저장, 끝나면 그날 목록으로 (위젯도 다시 그림).
 *   '‹'·뒤로가기는 목록으로. 반복 일정·고칠 수 없는 캘린더의 일정은 예전처럼 앱의 그날로
 * - 근무표 설정에서 캘린더를 꺼 두었거나 읽기 권한이 없으면 창 없이 곧바로 앱의 그날 (1.45까지와 같음)
 */
public class WidgetEventActivity extends Activity {
    private static final int ASK_WRITE = 1;
    private static final String WD = "일월화수목금토";
    private static final int TEXT = 0xFF111827, MUTED = 0xFF5F6673, FAINT = 0xFF8B919C, BAD = 0xFFC0392B,
            LINE = 0xFFD9DCE1, SOFT = 0xFFF3F4F6, INK = 0xFF111111, POP = 0xFFFFD43B, HOL = 0xFFD85A30;

    private Store store;
    private String day;
    private int person, widgetId;
    private LinearLayout box;

    // 일정 넣기 칸
    private EditText title, place, memo;
    private TextView d1v, d2v, t1v, t2v, kindAll, kindTime, msg;
    private Spinner calSpin;
    private final List<JSONObject> cals = new ArrayList<>();
    private boolean allDay;
    private String d1, d2, t1, t2;
    private long askedAt;
    private JSONObject editing;          // 고치는 일정 (새 일정이면 null)
    private boolean inForm, askDelete;   // 넣기·고치기 화면인지, 권한을 물은 뒤 이어서 할 일이 지우기인지

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        store = new Store(this);
        Intent i = getIntent();
        day = i.getStringExtra(MainActivity.EXTRA_DAY);
        person = i.getIntExtra(MainActivity.EXTRA_PERSON, 0);
        widgetId = i.getIntExtra(DutyWidgets.EXTRA_ID, 0);
        if (day == null || !day.matches("\\d{4}-\\d{2}-\\d{2}")) {
            finish();
            return;
        }
        // 캘린더를 안 쓰면 예전처럼 앱의 그날로
        if (!store.calendarOn() || !PhoneCalendar.allowed(this)) {
            openApp();
            return;
        }
        getWindow().setBackgroundDrawable(round(Color.WHITE, 0, 18));
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(18), dp(16), dp(18), dp(14));
        ScrollView sv = new ScrollView(this);
        sv.addView(box);
        setContentView(sv, new ViewGroup.LayoutParams(dp(330), ViewGroup.LayoutParams.WRAP_CONTENT));
        showDay();
    }

    // ==========================================
    // 그날 근무·일정
    // ==========================================
    private void showDay() {
        inForm = false;
        editing = null;
        hideKeyboard();
        box.removeAllViews();
        LinearLayout head = row();
        head.addView(text(label(day), 18, TEXT, true));
        JSONObject data = DutyWidgets.cached(this, widgetId);
        JSONObject type = dutyType(data);
        if (type != null) {
            int c = parseColor(type.optString("color"), 0xFF888780);
            TextView badge = text(type.optString("code"), 13, mix(c, false, 0.5f), true);
            badge.setBackground(round(mix(c, true, 0.8f), 0, 5));
            badge.setPadding(dp(6), dp(1), dp(6), dp(1));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            lp.leftMargin = dp(8);
            head.addView(badge, lp);
            String s = type.optString("start_time");
            TextView tn = text(type.optString("name") + (s.isEmpty() ? "" : " " + s + "–" + type.optString("end_time")), 13, MUTED, false);
            tn.setPadding(dp(6), 0, 0, 0);
            tn.setSingleLine(true);
            tn.setEllipsize(TextUtils.TruncateAt.END);
            head.addView(tn, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        } else {
            head.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        }
        head.addView(closeButton());
        box.addView(head);
        JSONObject hol = data == null || data.optJSONObject("holidays") == null ? null : data.optJSONObject("holidays").optJSONObject(day);
        if (hol != null) {
            TextView h = text(hol.optString("name"), 13, HOL, true);
            h.setPadding(0, dp(2), 0, 0);
            box.addView(h);
        }

        List<JSONObject> list = events();
        LinearLayout evs = new LinearLayout(this);
        evs.setOrientation(LinearLayout.VERTICAL);
        evs.setPadding(0, dp(8), 0, 0);
        for (JSONObject e : list) {
            LinearLayout r = row();
            r.setPadding(0, dp(9), 0, dp(9));
            r.setBackground(topLine());
            View dot = new View(this);
            dot.setBackground(round(parseColor(e.optString("color"), 0xFF378ADD), 0, 4));
            LinearLayout.LayoutParams dl = new LinearLayout.LayoutParams(dp(8), dp(8));
            dl.rightMargin = dp(8);
            r.addView(dot, dl);
            r.addView(text(evTime(e), 12, MUTED, false), new LinearLayout.LayoutParams(dp(84), ViewGroup.LayoutParams.WRAP_CONTENT));
            TextView tt = text(e.optString("title") + (e.optBoolean("recurring") ? " · 반복" : ""), 14, TEXT, false);
            r.addView(tt, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
            // 고칠 수 있는 일정은 이 창에서 고치기, 반복·읽기 전용은 앱의 그날로
            boolean canEdit = !e.optString("id").isEmpty() && !e.optBoolean("recurring") && e.optBoolean("editable", true);
            if (canEdit) {
                TextView go = text("›", 18, FAINT, false);
                go.setPadding(dp(6), 0, 0, 0);
                r.addView(go);
            }
            r.setOnClickListener(v -> { if (canEdit) showForm(e); else openApp(); });
            evs.addView(r);
        }
        if (list.isEmpty()) {
            TextView none = text("일정이 없어요", 13, FAINT, false);
            none.setPadding(0, dp(4), 0, dp(6));
            evs.addView(none);
        }
        box.addView(evs);

        LinearLayout btns = row();
        btns.setPadding(0, dp(12), 0, 0);
        TextView app = button("앱에서 열기", Color.WHITE, TEXT, true);
        app.setOnClickListener(v -> openApp());
        btns.addView(app);
        btns.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        TextView add = button("＋ 일정 넣기", POP, INK, false);
        add.setOnClickListener(v -> showForm(null));
        btns.addView(add);
        box.addView(btns);
    }

    /** 위젯이 받아 둔 답에서 그날 근무 종류 (없으면 null) */
    private JSONObject dutyType(JSONObject data) {
        if (data == null) return null;
        int tid = -1;
        for (String key : new String[]{"days", "near"}) {
            JSONObject m = data.optJSONObject(key);
            if (m != null && m.has(day)) tid = m.optInt(day, -1);
        }
        JSONArray ts = data.optJSONArray("types");
        for (int i = 0; ts != null && i < ts.length(); i++) if (ts.optJSONObject(i).optInt("id") == tid) return ts.optJSONObject(i);
        return null;
    }

    /** 그날에 걸친 일정 (종일 먼저, 시작 시각 순) */
    private List<JSONObject> events() {
        List<JSONObject> out = new ArrayList<>();
        try {
            JSONArray a = PhoneCalendar.events(this, day, day, store.calendarHidden());
            for (int i = 0; i < a.length(); i++) {
                JSONObject e = a.optJSONObject(i);
                if (e.optString("day").compareTo(day) <= 0 && e.optString("endDay").compareTo(day) >= 0) out.add(e);
            }
        } catch (Exception ignored) {
            // 못 읽으면 빈 목록
        }
        out.sort((x, y) -> x.optBoolean("allDay") != y.optBoolean("allDay") ? (x.optBoolean("allDay") ? -1 : 1)
                : x.optString("start").compareTo(y.optString("start")));
        return out;
    }

    private String evTime(JSONObject e) {
        if (e.optBoolean("allDay")) return "종일";
        boolean first = day.equals(e.optString("day")), last = day.equals(e.optString("endDay"));
        if (first && last) return e.optString("start") + "–" + e.optString("end");
        if (first) return e.optString("start") + "부터";
        if (last) return e.optString("end") + "까지";
        return "종일";
    }

    // ==========================================
    // 일정 넣기·고치기 (e: 고칠 일정, null이면 새 일정)
    // ==========================================
    private void showForm(JSONObject e) {
        inForm = true;
        editing = e;
        box.removeAllViews();
        LinearLayout head = row();
        if (e != null) {
            TextView back = text("‹", 22, MUTED, false);
            back.setGravity(Gravity.CENTER);
            back.setContentDescription("그날 일정으로");
            back.setOnClickListener(v -> showDay());
            head.addView(back, new LinearLayout.LayoutParams(dp(30), dp(36)));
        }
        head.addView(text(e != null ? "일정 고치기" : label(day) + " 일정 넣기", 17, TEXT, true), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        head.addView(closeButton());
        box.addView(head);

        title = field("제목 (예: 치과)");
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setImeOptions(EditorInfo.IME_ACTION_DONE);
        box.addView(title, gap(10));

        // 종일 · 시간 정하기
        LinearLayout kind = row();
        kind.setBackground(round(SOFT, 0, 10));
        kind.setPadding(dp(3), dp(3), dp(3), dp(3));
        kindAll = kindChip("종일");
        kindTime = kindChip("시간 정하기");
        kindAll.setOnClickListener(v -> setAllDay(true));
        kindTime.setOnClickListener(v -> setAllDay(false));
        kind.addView(kindAll, new LinearLayout.LayoutParams(0, dp(34), 1));
        kind.addView(kindTime, new LinearLayout.LayoutParams(0, dp(34), 1));
        box.addView(kind, gap(10));

        d1v = pick();
        t1v = pick();
        d2v = pick();
        t2v = pick();
        box.addView(whenRow("시작", d1v, t1v), gap(10));
        box.addView(whenRow("끝", d2v, t2v), gap(6));
        d1v.setOnClickListener(v -> pickDate(true));
        d2v.setOnClickListener(v -> pickDate(false));
        t1v.setOnClickListener(v -> pickTime(true));
        t2v.setOnClickListener(v -> pickTime(false));

        // 캘린더: 쓸 수 있고 달력에 보이는 것 (보이는 게 없으면 쓸 수 있는 모두). 처음엔 마지막에 넣은 것, 없으면 계정 이름 캘린더
        cals.clear();
        List<JSONObject> writable = new ArrayList<>();
        try {
            JSONArray a = PhoneCalendar.calendars(this, store.calendarHidden());
            for (int i = 0; i < a.length(); i++) if (a.optJSONObject(i).optBoolean("writable", true)) writable.add(a.optJSONObject(i));
        } catch (Exception ignored) { /* 없음 */ }
        for (JSONObject c : writable) if (c.optBoolean("shown", true)) cals.add(c);
        if (cals.isEmpty()) cals.addAll(writable);
        // 고치는 일정의 캘린더가 목록에 없으면 (달력에서 숨긴 캘린더) 그것도 넣음
        String evCal = e == null ? "" : e.optString("calId");
        if (!evCal.isEmpty()) {
            boolean has = false;
            for (JSONObject c : cals) has |= c.optString("id").equals(evCal);
            for (JSONObject c : writable) if (!has && c.optString("id").equals(evCal)) { cals.add(c); has = true; }
        }
        List<String> names = new ArrayList<>();
        int sel = -1, primary = -1;
        String last = evCal.isEmpty() ? store.lastCalendar() : evCal;
        for (int i = 0; i < cals.size(); i++) {
            JSONObject c = cals.get(i);
            String n = c.optString("name"), acc = c.optString("account");
            names.add("● " + n + (acc.isEmpty() || acc.equals(n) ? "" : " · " + acc));
            if (c.optString("id").equals(last)) sel = i;
            if (primary < 0 && n.equals(acc)) primary = i;
        }
        if (names.isEmpty()) names.add("(일정을 넣을 수 있는 캘린더가 없어요)");
        TextView cl = text("캘린더", 12, MUTED, false);
        box.addView(cl, gap(12));
        calSpin = new Spinner(this, Spinner.MODE_DROPDOWN);
        ArrayAdapter<String> ad = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, names);
        ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        calSpin.setAdapter(ad);
        calSpin.setSelection(sel >= 0 ? sel : Math.max(primary, 0));
        calSpin.setBackground(round(Color.WHITE, LINE, 8));
        box.addView(calSpin, gap(4));

        place = field("장소 (안 써도 돼요)");
        box.addView(place, gap(10));
        memo = field("메모 (안 써도 돼요)");
        memo.setSingleLine(false);
        memo.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        memo.setMinLines(2);
        memo.setMaxLines(5);
        memo.setGravity(Gravity.TOP | Gravity.START);
        box.addView(memo, gap(8));

        msg = text("", 13, BAD, false);
        msg.setVisibility(View.GONE);
        box.addView(msg, gap(8));

        LinearLayout btns = row();
        if (e != null) {
            TextView del = button("지우기", Color.WHITE, BAD, true);
            del.setOnClickListener(v -> confirmDelete());
            btns.addView(del);
        }
        btns.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        TextView save = button("저장", INK, Color.WHITE, false);
        save.setMinWidth(dp(110));
        save.setOnClickListener(v -> save());
        btns.addView(save);
        box.addView(btns, gap(14));

        if (e != null) {
            // 고치기: 그 일정의 값 그대로 (키보드는 띄우지 않음)
            title.setText(e.optString("title"));
            place.setText(e.optString("location"));
            memo.setText(e.optString("desc"));
            d1 = e.optString("day", day);
            d2 = e.optString("endDay", d1);
            t1 = e.optString("start", "09:00");
            t2 = e.optString("end", "10:00");
            setAllDay(e.optBoolean("allDay"));
            return;
        }
        // 처음 값: 오늘이면 다음 정시, 다른 날은 9시부터 한 시간
        Calendar now = Calendar.getInstance();
        boolean today = day.equals(new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).format(now.getTime()));
        int s = today ? Math.min(now.get(Calendar.HOUR_OF_DAY) + 1, 23) * 60 : 9 * 60;
        d1 = d2 = day;
        t1 = hm(s);
        t2 = hm(Math.min(s + 60, 23 * 60 + 59));
        setAllDay(false);
        title.requestFocus();
        title.postDelayed(() -> {
            InputMethodManager im = (InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
            if (im != null) im.showSoftInput(title, InputMethodManager.SHOW_IMPLICIT);
        }, 150);
    }

    private void setAllDay(boolean on) {
        allDay = on;
        for (TextView k : new TextView[]{kindAll, kindTime}) {
            boolean sel = (k == kindAll) == on;
            k.setBackground(sel ? round(Color.WHITE, 0, 8) : null);
            k.setTextColor(sel ? TEXT : MUTED);
            k.setTypeface(sel ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        }
        renderWhen();
    }

    private void renderWhen() {
        d1v.setText(label(d1));
        d2v.setText(label(d2));
        t1v.setText(t1);
        t2v.setText(t2);
        t1v.setVisibility(allDay ? View.GONE : View.VISIBLE);
        t2v.setVisibility(allDay ? View.GONE : View.VISIBLE);
        if (msg != null) msg.setVisibility(View.GONE);
    }

    private void pickDate(boolean start) {
        String cur = start ? d1 : d2;
        int y = Integer.parseInt(cur.substring(0, 4)), m = Integer.parseInt(cur.substring(5, 7)) - 1, d = Integer.parseInt(cur.substring(8));
        new DatePickerDialog(this, (v, yy, mm, dd) -> {
            String nd = String.format(Locale.ROOT, "%04d-%02d-%02d", yy, mm + 1, dd);
            if (start) moveStart(nd, t1); else d2 = nd;
            renderWhen();
        }, y, m, d).show();
    }

    private void pickTime(boolean start) {
        String cur = start ? t1 : t2;
        new TimePickerDialog(this, (v, h, mi) -> {
            String nt = String.format(Locale.ROOT, "%02d:%02d", h, mi);
            if (start) moveStart(d1, nt); else t2 = nt;
            renderWhen();
        }, Integer.parseInt(cur.substring(0, 2)), Integer.parseInt(cur.substring(3)), true).show();
    }

    /** 시작을 옮기면 끝도 같은 만큼 (길이 그대로) */
    private void moveStart(String nd, String nt) {
        long old = ms(d1, allDay ? "00:00" : t1), now = ms(nd, allDay ? "00:00" : nt);
        long end = ms(d2, allDay ? "00:00" : t2) + (now - old);
        d1 = nd;
        t1 = nt;
        Date e = new Date(end);
        d2 = new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).format(e);
        if (!allDay) t2 = new SimpleDateFormat("HH:mm", Locale.ROOT).format(e);
    }

    private void save() {
        String name = title.getText().toString().trim();
        if (name.isEmpty()) { fail("제목을 넣어 주세요."); title.requestFocus(); return; }
        if (allDay ? d2.compareTo(d1) < 0 : ms(d2, t2) <= ms(d1, t1)) { fail("끝이 시작보다 늦어야 해요."); return; }
        if (cals.isEmpty()) { fail("일정을 넣을 수 있는 캘린더가 없어요. 휴대폰 설정 > 계정에서 구글 캘린더 동기화를 켜 주세요."); return; }
        try {
            JSONObject o = new JSONObject().put("calId", cals.get(Math.max(0, calSpin.getSelectedItemPosition())).optString("id"))
                    .put("title", name).put("allDay", allDay).put("day", d1).put("endDay", d2)
                    .put("location", place.getText().toString().trim()).put("desc", memo.getText().toString().trim());
            if (!allDay) o.put("start", t1).put("end", t2);
            if (editing != null) o.put("id", editing.optString("id"));
            JSONObject r = new JSONObject(PhoneCalendar.save(this, o));
            if (r.optBoolean("ok")) {
                redrawWidgets();
                if (editing != null) {   // 고치기: 그날 목록으로 (바뀐 내용)
                    Toast.makeText(this, "일정을 고쳤어요", Toast.LENGTH_SHORT).show();
                    showDay();
                    return;
                }
                Toast.makeText(this, "일정을 넣었어요", Toast.LENGTH_SHORT).show();
                finish();
                return;
            }
            if ("perm".equals(r.optString("error"))) {
                fail("캘린더에 저장하려면 권한을 허용해 주세요.");
                askWrite(false);
                return;
            }
            fail(r.optString("error", "저장하지 못했어요."));
        } catch (Exception e) {
            fail("저장하지 못했어요.");
        }
    }

    private void confirmDelete() {
        if (editing == null) return;
        new AlertDialog.Builder(this)
                .setMessage("'" + editing.optString("title") + "' 일정을 지울까요?")
                .setNegativeButton("취소", null)
                .setPositiveButton("지우기", (dlg, w) -> delete())
                .show();
    }

    private void delete() {
        if (editing == null) return;
        try {
            JSONObject r = new JSONObject(PhoneCalendar.delete(this, Long.parseLong(editing.optString("id"))));
            if (r.optBoolean("ok")) {
                redrawWidgets();
                Toast.makeText(this, "일정을 지웠어요", Toast.LENGTH_SHORT).show();
                showDay();
                return;
            }
            if ("perm".equals(r.optString("error"))) {
                fail("캘린더에서 지우려면 권한을 허용해 주세요.");
                askWrite(true);
                return;
            }
            fail(r.optString("error", "지우지 못했어요."));
        } catch (Exception e) {
            fail("지우지 못했어요.");
        }
    }

    /** 캘린더 쓰기 권한을 물음. 허락하면 이어서 저장(또는 지우기) */
    private void askWrite(boolean forDelete) {
        askDelete = forDelete;
        askedAt = System.currentTimeMillis();
        requestPermissions(new String[]{Manifest.permission.READ_CALENDAR, Manifest.permission.WRITE_CALENDAR}, ASK_WRITE);
    }

    private void redrawWidgets() {
        android.content.Context app = getApplicationContext();
        new Thread(() -> DutyWidgets.redrawAll(app)).start();
    }

    private void hideKeyboard() {
        View f = getCurrentFocus();
        InputMethodManager im = (InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
        if (f != null && im != null) im.hideSoftInputFromWindow(f.getWindowToken(), 0);
    }

    /** 뒤로가기: 넣기·고치기 화면이면 그날 목록으로, 목록이면 닫음 */
    @Override
    public void onBackPressed() {
        if (inForm) { showDay(); return; }
        super.onBackPressed();
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        if (code != ASK_WRITE || !inForm) return;
        if (PhoneCalendar.canWrite(this)) { if (askDelete) delete(); else save(); return; }
        // '다시 묻지 않음'이라 창이 안 뜸: 앱 정보 화면에서 켜게 함
        if (System.currentTimeMillis() - askedAt < 500 && !shouldShowRequestPermissionRationale(Manifest.permission.WRITE_CALENDAR)) {
            Toast.makeText(this, "권한 → 캘린더에서 허용해 주세요", Toast.LENGTH_LONG).show();
            startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
        }
    }

    private void fail(String s) {
        msg.setText(s);
        msg.setVisibility(View.VISIBLE);
    }

    /** 앱의 근무표에서 그날 (그 사람·그 달로 가서 그날을 고름) */
    private void openApp() {
        startActivity(new Intent(this, MainActivity.class).putExtra(MainActivity.EXTRA_TAB, MainActivity.TAB_DUTY)
                .putExtra(MainActivity.EXTRA_DAY, day).putExtra(MainActivity.EXTRA_PERSON, person)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP));
        finish();
    }

    // ==========================================
    // 도우미
    // ==========================================
    private static String label(String d) {
        try {
            Date t = new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).parse(d);
            Calendar c = Calendar.getInstance();
            c.setTime(t);
            return (c.get(Calendar.MONTH) + 1) + "/" + c.get(Calendar.DAY_OF_MONTH) + " (" + WD.charAt(c.get(Calendar.DAY_OF_WEEK) - 1) + ")";
        } catch (Exception e) {
            return d;
        }
    }

    private static String hm(int min) {
        return String.format(Locale.ROOT, "%02d:%02d", min / 60, min % 60);
    }

    private static long ms(String d, String t) {
        try {
            return new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.ROOT).parse(d + " " + t).getTime();
        } catch (Exception e) {
            return 0;
        }
    }

    private static int parseColor(String s, int def) {
        try {
            return Color.parseColor(s);
        } catch (Exception e) {
            return def;
        }
    }

    /** 근무 배지 색 (근무표 페이지 badgeStyle과 같음): 흰색·검정 쪽으로 f만큼 */
    private static int mix(int c, boolean toWhite, float f) {
        int t = toWhite ? 255 : 0;
        int r = Math.round(Color.red(c) + (t - Color.red(c)) * f), g = Math.round(Color.green(c) + (t - Color.green(c)) * f),
                b = Math.round(Color.blue(c) + (t - Color.blue(c)) * f);
        return Color.rgb(r, g, b);
    }

    private GradientDrawable round(int fill, int stroke, int radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(fill);
        g.setCornerRadius(dp(radiusDp));
        if (stroke != 0) g.setStroke(dp(1), stroke);
        return g;
    }

    private android.graphics.drawable.Drawable topLine() {
        GradientDrawable line = new GradientDrawable();
        line.setColor(0xFFEEF0F2);
        android.graphics.drawable.LayerDrawable l = new android.graphics.drawable.LayerDrawable(new android.graphics.drawable.Drawable[]{line});
        l.setLayerHeight(0, dp(1));
        l.setLayerGravity(0, Gravity.TOP | Gravity.FILL_HORIZONTAL);
        return l;
    }

    private LinearLayout row() {
        LinearLayout r = new LinearLayout(this);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.setGravity(Gravity.CENTER_VERTICAL);
        return r;
    }

    private TextView text(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    private TextView button(String s, int fill, int color, boolean outline) {
        TextView b = text(s, 14, color, true);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(dp(40));
        b.setPadding(dp(14), 0, dp(14), 0);
        b.setBackground(round(fill, outline ? LINE : 0, 10));
        b.setClickable(true);
        return b;
    }

    private TextView closeButton() {
        TextView x = text("✕", 17, MUTED, false);
        x.setGravity(Gravity.CENTER);
        x.setContentDescription("닫기");
        x.setOnClickListener(v -> finish());
        x.setLayoutParams(new LinearLayout.LayoutParams(dp(36), dp(36)));
        return x;
    }

    private TextView kindChip(String s) {
        TextView k = text(s, 13, MUTED, false);
        k.setGravity(Gravity.CENTER);
        return k;
    }

    private TextView pick() {
        TextView p = text("", 15, TEXT, false);
        p.setGravity(Gravity.CENTER_VERTICAL);
        p.setMinHeight(dp(40));
        p.setPadding(dp(10), 0, dp(10), 0);
        p.setBackground(round(Color.WHITE, LINE, 8));
        p.setClickable(true);
        return p;
    }

    private LinearLayout whenRow(String label, TextView date, TextView time) {
        LinearLayout r = row();
        r.addView(text(label, 13, MUTED, false), new LinearLayout.LayoutParams(dp(34), ViewGroup.LayoutParams.WRAP_CONTENT));
        r.addView(date, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        LinearLayout.LayoutParams tl = new LinearLayout.LayoutParams(dp(84), ViewGroup.LayoutParams.WRAP_CONTENT);
        tl.leftMargin = dp(6);
        r.addView(time, tl);
        return r;
    }

    private EditText field(String hint) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setSingleLine(true);
        e.setInputType(InputType.TYPE_CLASS_TEXT);
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        e.setTextColor(TEXT);
        e.setHintTextColor(FAINT);
        e.setPadding(dp(10), dp(9), dp(10), dp(9));
        e.setBackground(round(Color.WHITE, LINE, 8));
        return e;
    }

    private LinearLayout.LayoutParams gap(int topDp) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(topDp);
        return lp;
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
