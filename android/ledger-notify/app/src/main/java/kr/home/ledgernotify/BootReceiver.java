package kr.home.ledgernotify;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** 휴대폰을 켰거나 앱이 새 버전으로 바뀜 (1.38부터): 알림바 고정 메모를 다시 띄우고 내용을 새로 읽음 */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent intent) {
        String a = intent.getAction();
        if (!Intent.ACTION_BOOT_COMPLETED.equals(a) && !Intent.ACTION_MY_PACKAGE_REPLACED.equals(a)) return;
        BarMemos.showAll(c);
        BarMemos.refresh(c);
    }
}
