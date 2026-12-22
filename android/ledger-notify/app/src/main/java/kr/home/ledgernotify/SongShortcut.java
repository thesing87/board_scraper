package kr.home.ledgernotify;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.graphics.drawable.Icon;

import java.util.Collections;
import java.util.UUID;

/**
 * 앱 아이콘을 길게 누르면 나오는 '노래 녹음 시작' (1.71부터): 노래 탭을 열고 바로 녹음. 노래 탭이 보이는 휴대폰에만 둠.
 * 다른 앱이 몰래 녹음을 켜지 못하게, 이 앱만 아는 표(무작위 값)가 맞을 때만 시작
 */
final class SongShortcut {
    private static final String EXTRA_REC = "rec";

    private SongShortcut() {
    }

    private static String token(Context c) {
        SharedPreferences p = c.getApplicationContext().getSharedPreferences("song_shortcut", Context.MODE_PRIVATE);
        String t = p.getString("token", "");
        if (t.isEmpty()) {
            t = UUID.randomUUID().toString();
            p.edit().putString("token", t).apply();
        }
        return t;
    }

    /** 바로가기를 두거나(on) 치움 */
    static void show(Context c, boolean on) {
        ShortcutManager sm = c.getSystemService(ShortcutManager.class);
        if (sm == null) return;
        try {
            if (!on) {
                sm.removeAllDynamicShortcuts();
                return;
            }
            Intent go = new Intent(Intent.ACTION_VIEW, null, c, MainActivity.class)
                    .putExtra(MainActivity.EXTRA_TAB, MainActivity.TAB_SONG).putExtra(EXTRA_REC, token(c))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            sm.setDynamicShortcuts(Collections.singletonList(new ShortcutInfo.Builder(c, "song_rec")
                    .setShortLabel("노래 녹음 시작").setLongLabel("노래 녹음 시작")
                    .setIcon(Icon.createWithResource(c, R.drawable.ic_shortcut_rec)).setIntent(go).build()));
        } catch (RuntimeException ignored) {
            // 바로가기를 못 두는 홈 화면
        }
    }

    /** 바로가기로 열었으면 true (한 번만). 최근 앱 목록에서 다시 열면 처음 인텐트가 그대로 또 오므로 그때는 아님 */
    static boolean take(Context c, Intent i) {
        String t = i.getStringExtra(EXTRA_REC);
        i.removeExtra(EXTRA_REC);
        return t != null && (i.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) == 0 && t.equals(token(c));
    }
}
