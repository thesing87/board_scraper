package kr.home.ledgernotify;

import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;

/**
 * 위쪽 탭 편집 (1.58부터): 위쪽 줄에 둘 탭을 고르고(홈 빼고 TOP_MAX개까지) 끌어서 순서를 바꿈. 나머지는 '더보기'에.
 * '완료'를 눌러야 저장, 뒤로 버튼·바깥을 누르면 바꾼 것을 버림. 더보기 판의 '탭 편집'·탭을 길게 누름·홈 › 설정에서 엶
 */
final class TabEditor {
    interface Done { void onDone(List<Integer> top); }

    private final Activity a;
    private final Context look;   // 지금 화면 모드의 색 (Look)
    private final Dialog dialog;
    private final List<Integer> top, all;   // all: 고를 수 있는 탭 전부 (홈 빼고, 더보기에 보이는 순서)
    private final String[] names;
    private final int[] icons;
    private final LinearLayout topList, moreList;
    private final TextView moreHead;

    TabEditor(Activity a, Context look, boolean dark, List<Integer> top, List<Integer> all, String[] names, int[] icons, Done done) {
        this.a = a;
        this.look = look;
        this.top = new ArrayList<>(top);
        this.all = all;
        this.names = names;
        this.icons = icons;
        dialog = new Dialog(a, dark ? android.R.style.Theme_Material_Dialog_NoActionBar : android.R.style.Theme_Material_Light_Dialog_NoActionBar);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);

        LinearLayout root = new LinearLayout(a);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(look.getColor(R.color.card));

        LinearLayout head = new LinearLayout(a);
        head.setGravity(Gravity.CENTER_VERTICAL);
        head.setPadding(dp(18), dp(14), dp(10), dp(8));
        TextView title = text("위쪽 탭 편집", 17, look.getColor(R.color.ink));
        title.setTypeface(Typeface.DEFAULT_BOLD);
        head.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        TextView ok = text("완료", 15, look.getColor(R.color.ink));
        ok.setTypeface(Typeface.DEFAULT_BOLD);
        ok.setPadding(dp(12), dp(8), dp(12), dp(8));
        ok.setBackgroundResource(ripple());
        ok.setOnClickListener(v -> {
            done.onDone(new ArrayList<>(this.top));
            dialog.dismiss();
        });
        head.addView(ok);
        root.addView(head);

        LinearLayout body = new LinearLayout(a);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(0, 0, 0, dp(12));
        body.addView(section("위쪽에 보이기 · 끌어서 순서 바꾸기"));
        body.addView(row(MainActivity.TAB_HOME, null, "고정"));
        topList = new LinearLayout(a);
        topList.setOrientation(LinearLayout.VERTICAL);
        body.addView(topList);
        moreHead = section("더보기에");
        body.addView(moreHead);
        moreList = new LinearLayout(a);
        moreList.setOrientation(LinearLayout.VERTICAL);
        body.addView(moreList);
        ScrollView scroll = new ScrollView(a);
        scroll.addView(body);
        root.addView(scroll, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        dialog.setContentView(root);
        render();
        dialog.show();
        Window w = dialog.getWindow();
        if (w != null) {
            int width = Math.min(a.getResources().getDisplayMetrics().widthPixels - dp(32), dp(420));
            w.setLayout(width, ViewGroup.LayoutParams.WRAP_CONTENT);
        }
    }

    private void render() {
        topList.removeAllViews();
        moreList.removeAllViews();
        for (int t : top) topList.addView(row(t, true, null));
        boolean any = false;
        for (int t : all) if (!top.contains(t)) { moreList.addView(row(t, false, null)); any = true; }
        moreHead.setVisibility(any ? View.VISIBLE : View.GONE);
    }

    /** 한 줄: (−/＋) 아이콘 이름 (끌기 손잡이 또는 '고정') */
    private View row(int tab, Boolean inTop, String note) {
        LinearLayout r = new LinearLayout(a);
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(dp(14), 0, dp(10), 0);
        r.setMinimumHeight(dp(50));
        r.setBackgroundColor(look.getColor(R.color.card));
        if (inTop != null) {
            TextView sign = text(inTop ? "−" : "+", 18, 0xFFFFFFFF);
            sign.setGravity(Gravity.CENTER);
            sign.setTypeface(Typeface.DEFAULT_BOLD);
            sign.setIncludeFontPadding(false);
            GradientDrawable dot = new GradientDrawable();
            dot.setShape(GradientDrawable.OVAL);
            dot.setColor(inTop ? 0xFFDC2626 : look.getColor(R.color.green));
            sign.setBackground(dot);
            sign.setContentDescription(names[tab] + (inTop ? " 더보기로" : " 위쪽으로"));
            LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(dp(22), dp(22));
            sp.rightMargin = dp(12);
            r.addView(sign, sp);
            View.OnClickListener move = v -> {
                if (inTop) top.remove(Integer.valueOf(tab));
                else if (top.size() >= MainActivity.TOP_MAX) {
                    Toast.makeText(a, "위쪽에는 홈 말고 " + MainActivity.TOP_MAX + "개까지 둘 수 있어요", Toast.LENGTH_SHORT).show();
                    return;
                } else top.add(tab);
                render();
            };
            sign.setOnClickListener(move);
            if (!inTop) r.setOnClickListener(move);
        } else {
            View gap = new View(a);
            r.addView(gap, new LinearLayout.LayoutParams(dp(34), 1));
        }
        ImageView i = new ImageView(a);
        i.setImageResource(icons[tab]);
        i.setColorFilter(look.getColor(R.color.ink));
        LinearLayout.LayoutParams ip = new LinearLayout.LayoutParams(dp(22), dp(22));
        ip.rightMargin = dp(12);
        r.addView(i, ip);
        r.addView(text(names[tab], 15, look.getColor(R.color.text)), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        if (note != null) {
            TextView n = text(note, 12, look.getColor(R.color.muted));
            n.setPadding(0, 0, dp(8), 0);
            r.addView(n);
        } else if (Boolean.TRUE.equals(inTop)) {
            ImageView grip = new ImageView(a);
            grip.setImageResource(R.drawable.ic_drag);
            grip.setPadding(dp(10), dp(13), dp(6), dp(13));
            grip.setContentDescription(names[tab] + " 끌어서 순서 바꾸기");
            grip.setOnTouchListener(new Drag(r, tab));
            r.addView(grip, new LinearLayout.LayoutParams(dp(40), dp(50)));
        }
        return r;
    }

    /** 손잡이를 끌면 그 줄이 손가락을 따라가고, 이웃 줄의 절반을 넘으면 자리를 바꿈 (끄는 줄은 그대로 두고 이웃 줄을 옮김) */
    private final class Drag implements View.OnTouchListener {
        private final View row;
        private final int tab;
        private float startY;

        Drag(View row, int tab) {
            this.row = row;
            this.tab = tab;
        }

        @Override
        public boolean onTouch(View v, MotionEvent e) {
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    startY = e.getRawY();
                    row.getParent().requestDisallowInterceptTouchEvent(true);
                    row.setElevation(dp(6));
                    row.setBackgroundColor(look.getColor(R.color.brand_soft));
                    return true;
                case MotionEvent.ACTION_MOVE: {
                    float dy = e.getRawY() - startY;
                    int at = top.indexOf(tab), h = Math.max(1, row.getHeight());
                    while (dy > h / 2f && at < top.size() - 1) {
                        View next = topList.getChildAt(at + 1);
                        topList.removeView(next);
                        topList.addView(next, at);
                        top.add(at, top.remove(at + 1));
                        at++;
                        startY += h;
                        dy -= h;
                    }
                    while (dy < -h / 2f && at > 0) {
                        View prev = topList.getChildAt(at - 1);
                        topList.removeView(prev);
                        topList.addView(prev, at);
                        top.add(at, top.remove(at - 1));
                        at--;
                        startY -= h;
                        dy += h;
                    }
                    row.setTranslationY(dy);
                    return true;
                }
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    row.animate().translationY(0).setDuration(120).start();
                    row.setElevation(0);
                    row.setBackgroundColor(look.getColor(R.color.card));
                    return true;
            }
            return false;
        }
    }

    private TextView section(String s) {
        TextView t = text(s, 12, look.getColor(R.color.muted));
        t.setPadding(dp(18), dp(12), dp(18), dp(4));
        return t;
    }

    private TextView text(String s, float sp, int color) {
        TextView t = new TextView(a);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        return t;
    }

    private int ripple() {
        TypedValue tv = new TypedValue();
        a.getTheme().resolveAttribute(android.R.attr.selectableItemBackground, tv, true);
        return tv.resourceId;
    }

    private int dp(float v) {
        return Math.round(v * a.getResources().getDisplayMetrics().density);
    }
}
