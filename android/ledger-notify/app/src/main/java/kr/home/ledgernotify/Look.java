package kr.home.ledgernotify;

import android.content.Context;
import android.content.res.Configuration;

/**
 * 화면 모드 (1.70부터): 자동(휴대폰이 어두운 모드면 어둡게, 처음 값) · 밝게 · 어둡게. 홈 설정의 '화면'에서 고름 (LedgerApp.setTheme).
 * 위쪽 탭 줄·앱 설정은 이 모드의 색(values, values-night)으로, 페이지는 nav.js가 LedgerApp.theme()·systemDark()로 물어 맞춤.
 * 근무표 위젯과 위젯의 일정 넣기 창은 늘 밝음.
 */
final class Look {
    static final String AUTO = "auto", LIGHT = "light", DARK = "dark";

    /** 휴대폰이 어두운 모드인지 */
    static boolean systemDark(Context c) {
        return (c.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
    }

    /** 지금 어둡게 보여야 하는지 */
    static boolean dark(Context c, Store store) {
        String t = store.theme();
        return DARK.equals(t) || AUTO.equals(t) && systemDark(c);
    }

    /** 그 모드의 색을 내는 Context (values 또는 values-night) */
    static Context of(Context base, boolean dark) {
        Configuration o = new Configuration();
        o.fontScale = 0;   // 휴대폰의 글자 크기는 그대로 (안드로이드 8에서는 1로 덮음)
        int ui = base.getResources().getConfiguration().uiMode & ~Configuration.UI_MODE_NIGHT_MASK;
        o.uiMode = ui | (dark ? Configuration.UI_MODE_NIGHT_YES : Configuration.UI_MODE_NIGHT_NO);
        return base.createConfigurationContext(o);
    }
}
