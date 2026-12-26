package kr.home.ledgernotify;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;

/**
 * 첫 화면 (YeYe홈): 아래쪽 탭으로 홈(/yeye/, 근무표·가계부 요약)·가계부(/ledger/)·근무표(/duty/) 웹 페이지를 오감.
 * 탭마다 웹 화면을 따로 둬서 오가도 보던 곳이 그대로. 앱을 열면 홈부터 (알림을 누르면 가계부, 근무표 위젯을 누르면 근무표).
 * 위쪽 줄의 '설정'은 보고 있는 탭의 설정: 홈 → 전체 설정(앱 파일·버전·로그아웃), 가계부·근무표 → 그 페이지의 설정 화면.
 * 주소는 고정 (strings.xml의 site_url).
 * 페이지는 window.LedgerApp(Bridge)로 이 앱을 알아보고, 가계부의 '이 휴대폰 앱에 연결'을 누르면 연결 주소를 넘겨줌.
 * 다른 주소의 링크는 브라우저로 엶 (앱 안에는 홈·가계부·근무표·게임만)
 * 1.36부터: 네 번째 탭 '게임'(/games/ 게임 목록, 스도쿠도 이 탭 안에서). 기록은 그 휴대폰에만 (로그인 없음)
 * 1.37부터: 근무표와 게임 사이에 '메모' 탭(/memo/). 안 읽은 메모 수를 탭에 빨간 수로 (페이지가 setMemoBadge),
 * 메모 알림을 누르면 메모 탭에서 그 메모 (window.appOpenMemo)
 * 1.57부터: 다른 앱의 '공유하기' → 메모 탭의 새 메모 작성 창을 채워 엶 (ShareActivity → window.appShareMemo, 사진은 /__yeye_share/)
 * 1.38부터: 메모를 이 휴대폰 알림바에 고정 (BarMemos, 페이지가 setBarPin·barPinned·refreshBar). 앱을 열 때 다시 띄우고 새로 읽음
 * 1.48부터: 알림바 고정이 모두에게 (서버의 메모 bar, 페이지가 barShared로 알아봄)
 * 1.40부터: 홈과 가계부 사이에 '주식' 탭(/stocks/). 가계부 관리자로 로그인했을 때만 보임 (홈 페이지가 setStocksTab으로 알려 줌,
 * 이 휴대폰에 기억). 위쪽 탭은 보이는 탭끼리 폭을 똑같이 나눔
 * 1.42부터: 메모와 게임 사이에 '노래' 탭(/karaoke/, 주식처럼 관리자만). 노래방 녹음은 KaraokeRecorder(화면이 꺼져도 녹음),
 * 올리기는 KaraokeUpload, 페이지는 karaokeState·karaokeStart… 로 부름
 * 1.43부터: 노래 재생 컨트롤러(KaraokePlayer, 알림바·잠금 화면·이어폰 단추). 페이지가 karaokeMedia로 재생 상태를 알리고,
 * 누른 단추는 window.karaokeMediaCmd로 넘김. 재생 중에는 앱을 떠나도 노래 탭 화면을 멈추지 않음
 * 1.54부터: 가계부와 근무표 사이에 '카드' 탭(/cards/, 카드마다 이번 달 실적). 가계부 계정이면 누구나, 홈 › 설정에서
 * 이 휴대폰만 숨길 수 있음 (페이지가 cardTab·setCardTab)
 * 1.55부터: 메모와 노래 사이에 '인테리어' 탭(/interior/, 방·가구 3D 배치 도면). 가계부 계정이면 누구나.
 * 탭이 아홉 칸이라 좁은 휴대폰에서는 탭 이름 글자가 칸에 맞게 작아짐
 * 1.56부터: 인테리어 '사진으로 저장'(평면도·3D 화면)을 LedgerApp.download로 받아 휴대폰 '다운로드' 폴더에 (/api/ledger/interior-dl/…)
 * 1.58부터: 위쪽 탭 줄은 홈 + 고른 탭(TOP_MAX개까지, Store.topTabs) + '더보기'. 나머지 탭은 더보기 판에서.
 * 탭을 길게 누르거나 더보기 판의 '탭 편집'·홈 › 설정(LedgerApp.editTabs)에서 고르고 순서를 바꿈 (TabEditor). 1.54~1.57의 '카드 탭 보이기'는 없앰
 * 1.30부터: 페이지 맨 위에서 아래로 끌어 놓으면 그 탭을 새로 읽음. 손가락을 댈 때 페이지의 window.appGesture(x, y)에 물어 봄
 * (창이 열렸거나 안쪽 스크롤 칸이 내려가 있으면 하지 않음). 1.30~1.49의 좌우로 밀어 탭 넘기기는 1.50에서 뺌
 * 1.61부터: 로그인해야 여는 화면(게임 등)이 사이트 로그인 창(/board/?next=탭 페이지)으로 보내면 막지 않고 그 탭 안에서 엶 (loginFor).
 * 로그인하면 로그인 창이 원래 화면으로 돌려보냄
 * 1.73부터: 게임 탭에서 게임을 여는 동안 전체화면 (applyFull). 게임 목록·다른 탭으로 가면 원래대로
 * 1.75부터: 게임을 여는 동안에는 화면 옆을 밀어 뒤로 가지 않음 (holdEdges). 아래 단추 줄의 뒤로 단추는 그대로
 * 1.71부터: 앱 아이콘을 길게 누르면 '노래 녹음 시작' (SongShortcut) → 노래 탭을 열고 바로 녹음
 * 1.77부터: '주유비' 탭(/fuel/, 처음에는 더보기에). 페이지가 지금 위치를 물으면 앱의 위치 권한을 물음 (onGeolocationPermissionsShowPrompt)
 */
public class MainActivity extends Activity implements Updater.Host {
    private static final int PICK_FILE = 1, PICK_PHOTO = 2;
    static final int TAB_LEDGER = 0, TAB_DUTY = 1, TAB_HOME = 2, TAB_GAME = 3, TAB_MEMO = 4, TAB_STOCK = 5, TAB_SONG = 6, TAB_CARD = 7, TAB_ROOM = 8, TAB_FUEL = 9;
    private static final String[] PATHS = {"/ledger/", "/duty/", "/yeye/", "/games/", "/memo/", "/stocks/", "/karaoke/", "/cards/", "/interior/", "/fuel/"};
    /** 탭 이름·아이콘 (TAB_* 순서) */
    static final String[] TAB_NAMES = {"가계부", "근무표", "홈", "게임", "메모", "주식", "노래", "카드", "인테리어", "주유비"};
    static final int[] TAB_ICONS = {R.drawable.ic_tab_ledger, R.drawable.ic_tab_duty, R.drawable.ic_tab_home, R.drawable.ic_tab_game,
            R.drawable.ic_tab_memo, R.drawable.ic_tab_stock, R.drawable.ic_tab_song, R.drawable.ic_tab_card, R.drawable.ic_tab_room, R.drawable.ic_tab_fuel};
    /** 고른 탭의 안쪽을 희게 채운 아이콘 (밝은 화면, 1.72부터). 선만 있는 주식은 없음(0) */
    private static final int[] TAB_ICONS_ON = {R.drawable.ic_tab_ledger_on, R.drawable.ic_tab_duty_on, R.drawable.ic_tab_home_on, R.drawable.ic_tab_game_on,
            R.drawable.ic_tab_memo_on, 0, R.drawable.ic_tab_song_on, R.drawable.ic_tab_card_on, R.drawable.ic_tab_room_on, R.drawable.ic_tab_fuel_on};
    /** 홈 말고 고를 수 있는 탭, 더보기 판·편집 화면에 놓는 순서 (1.58부터) */
    static final int[] TAB_ORDER = {TAB_STOCK, TAB_LEDGER, TAB_CARD, TAB_DUTY, TAB_MEMO, TAB_ROOM, TAB_FUEL, TAB_SONG, TAB_GAME};
    /** 위쪽 줄에 홈 말고 둘 수 있는 탭 수 (홈 + 이만큼 + 더보기) */
    static final int TOP_MAX = 4;
    /** 이 탭으로 열기 (근무표 위젯을 누름) */
    static final String EXTRA_TAB = "tab";
    /** 근무표에서 이 날짜(yyyy-MM-dd)를 열기, 그 사람 근무표로 (한 달 위젯에서 날짜를 누름, 1.25부터) */
    static final String EXTRA_DAY = "day", EXTRA_PERSON = "person";
    /** 앱 설정에서 로그아웃함: 돌아오면 세 페이지를 모두 다시 읽음 */
    static volatile boolean reloadPages;

    private Store store;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private WebView web;                     // 지금 보이는 탭의 웹 화면
    private final WebView[] webs = new WebView[PATHS.length];
    private final String[] loaded = {"", "", "", "", "", "", "", "", "", ""};   // 탭마다 띄운 주소 (가계부 외에는 그 탭을 처음 볼 때 엶)
    // 앱이 탭에 새 페이지를 엶(홈 카드 → 가계부 그 기록 등): 다 읽으면 그 탭의 이전 기록을 지워, 뒤로가기가
    // 예전 가계부 페이지 전체로 돌아가지 않고 페이지 안의 열린 것을 닫은 뒤 홈 탭으로 감
    private final boolean[] freshLoad = new boolean[PATHS.length];
    private int tab = -1;
    private final TextView[] tabLabels = new TextView[PATHS.length];
    private final ImageView[] tabIcons = new ImageView[PATHS.length];
    private final View[] tabLines = new View[PATHS.length];
    private TextView banner;
    private TextView memoBadge;              // 메모 탭의 안 읽은 수
    private FrameLayout pages;
    /** 끌어내려 새로고침 표시 (흰 동그라미 + 새로고침 아이콘) */
    private FrameLayout pullDot;
    private ImageView pullIcon;
    private android.animation.ObjectAnimator pullSpin;
    private LinearLayout bar;                // 위쪽 탭 줄 (홈 + 고른 탭 + 더보기, rebuildBar)
    private final View[] tabViews = new View[PATHS.length];
    private View moreTab, moreLine, moreDot;  // '더보기' 칸 (더보기에 있는 탭을 보고 있으면 그 탭의 아이콘·이름), 메모 안 읽음 점
    private ImageView moreIcon;
    private TextView moreLabel;
    private FrameLayout moreWrap;            // 더보기 판 (어두운 바탕 + 위에서 내려오는 흰 판)
    private LinearLayout morePanel;
    private int memoUnread;
    private static final int PULL_GO = 72;   // 표시가 이만큼(dp) 내려온 뒤 놓으면 새로고침
    private float downX, downY;
    private volatile String gestureOk;       // 페이지의 답: 'v' 새로고침 가능 (아직 답이 없으면 null)
    private boolean tracking, pulling, refreshing;
    private ProgressBar progress;
    private String loadedSite = "";
    private volatile String pageOrigin = "";
    private ValueCallback<Uri[]> fileCallback;
    private WebView fileView;   // 파일 고르기를 연 페이지 (사진을 넘긴 뒤 다시 그리게)
    private boolean askedSite;
    private boolean loadFailed;
    private volatile String updateText = "";
    private boolean updateNeedsPermission;

    private Context look;       // 지금 화면 모드의 색 (Look)
    private boolean dark, sysDark;

    /** 지금 화면 모드의 색 */
    private int col(int id) {
        return look.getColor(id);
    }

    @Override
    protected void onCreate(Bundle b) {
        store = new Store(this);
        sysDark = Look.systemDark(this);
        dark = Look.dark(this, store);
        look = Look.of(this, dark);
        setTheme(dark ? R.style.AppThemeDark : R.style.AppThemeLight);
        super.onCreate(b);
        setContentView(build());
        openInbox = getIntent().getBooleanExtra(Notifier.EXTRA_INBOX, false);
        takeDutyDay(getIntent());
        takeMemo(getIntent());
        boolean shared = takeShare(getIntent());
        // 홈부터 (금액 인식 알림·가계부 변경 알림을 눌러 열면 가계부, 근무표 위젯·근무표 변경 알림을 눌러 열면 근무표, 메모 알림이면 메모)
        selectTab(openInbox || isLedgerPush(getIntent()) ? TAB_LEDGER : isDutyPush(getIntent()) ? TAB_DUTY
                : isMemoPush(getIntent()) || shared ? TAB_MEMO : isFuelPush(getIntent()) ? TAB_FUEL : getIntent().getIntExtra(EXTRA_TAB, TAB_HOME));
        openSignup(getIntent());
        recordWanted = SongShortcut.take(this, getIntent()) && store.stocksTab();
        SongShortcut.show(this, store.stocksTab());
        DutyPush.ensureChannel(this);
        Notifier.renameChannel(this);
        KaraokeUpload.moveOffWifi(this);
        // 노래 재생 컨트롤러의 단추 → 노래 탭 페이지
        KaraokePlayer.listener = (cmd, arg) -> ui.post(() -> webs[TAB_SONG].evaluateJavascript(
                "window.karaokeMediaCmd && window.karaokeMediaCmd('" + cmd + "', " + arg + ")", null));
        // 금액 인식 알림을 띄우려면 (안드로이드 13 이상) 알림 권한: 알림 읽기 권한을 켠 뒤 처음 한 번만 물음
        if (android.os.Build.VERSION.SDK_INT >= 33 && store.alertOn() && !Notifier.allowed(this)
                && !store.askedNotifyPermission() && SettingsActivity.hasAccess(this)) {
            store.setAskedNotifyPermission();
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 2);
        } else if (android.os.Build.VERSION.SDK_INT >= 33 && store.anyPushOn() && !Notifier.allowed(this)
                && !store.askedDutyNotify() && !store.site().isEmpty()) {
            // 근무표·가계부 변경 알림: 처음 한 번만 물음
            store.setAskedDutyNotify();
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 3);
        }
    }

    /** 앱이 뒤에 있을 때 시스템이 띄운 근무표 변경 알림을 누름 (FCM 데이터가 extras로 옴) */
    private static boolean isDutyPush(Intent i) {
        return DutyPush.KIND_DUTY.equals(i.getStringExtra(DutyPush.EXTRA_KIND));
    }

    /** 메모 알림을 누름 (1.37부터) */
    private static boolean isMemoPush(Intent i) {
        return DutyPush.KIND_MEMO.equals(i.getStringExtra(DutyPush.EXTRA_KIND));
    }

    /** 주유비 알림을 누름 (1.77부터) */
    private static boolean isFuelPush(Intent i) {
        return DutyPush.KIND_FUEL.equals(i.getStringExtra(DutyPush.EXTRA_KIND));
    }

    /** 회원가입 알림을 누름 (1.78부터): 누가 가입했는지 서버에 물어 보여 주고 허락함. 이미 끝난 요청이면 알려 주기만 */
    private void openSignup(Intent i) {
        int user = DutyPush.KIND_SIGNUP.equals(i.getStringExtra(DutyPush.EXTRA_KIND)) ? SignupAction.userOf(i) : 0;
        i.removeExtra(SignupAction.EXTRA_USER);     // 화면을 돌려 다시 만들어도 또 묻지 않게
        if (user == 0) return;
        askSignup(SignupAction.SHOW, user, r -> new android.app.AlertDialog.Builder(this,
                dark ? android.R.style.Theme_Material_Dialog_Alert : android.R.style.Theme_Material_Light_Dialog_Alert)
                .setTitle(r.data.optString("title"))
                .setMessage(r.data.optString("body"))
                .setPositiveButton("허락", (d, w) -> askSignup(SignupAction.APPROVE, user, done -> toast(done.message())))
                .setNegativeButton("나중에", null)
                .show());
    }

    private void askSignup(String action, int user, java.util.function.Consumer<SignupAction.Reply> then) {
        Context app = getApplicationContext();
        new Thread(() -> {
            SignupAction.Reply r = SignupAction.ask(app, action, user);
            if (r.code == 400 || r.code == 200 && SignupAction.APPROVE.equals(action)) SignupAction.clear(app, user);
            ui.post(() -> {
                if (isFinishing() || isDestroyed()) return;
                if (r.code == 200) then.accept(r); else toast(r.message());
            });
        }, "signup").start();
    }

    /** 알림에서 누른 메모 (메모 페이지가 준비되면 그 메모를 엶) */
    private String memoToOpen;
    private boolean memoLoaded;

    private void takeMemo(Intent i) {
        if (!isMemoPush(i)) return;
        String id = i.getStringExtra(DutyPush.EXTRA_MEMO);
        memoToOpen = id != null && id.matches("\\d{1,12}") && !id.equals("0") ? id : null;
        i.removeExtra(DutyPush.EXTRA_MEMO);
    }

    private void openMemo() {
        if (memoToOpen == null) return;
        String js = "(function t(n){if(window.appOpenMemo){window.appOpenMemo(" + memoToOpen + ");}"
                + "else if(n>0){setTimeout(function(){t(n-1);},300);}})(30)";
        memoToOpen = null;
        webs[TAB_MEMO].evaluateJavascript(js, null);
    }

    /** 다른 앱의 '공유하기'로 받은 글·사진 (1.57부터, ShareActivity가 넘김). 메모 화면이 받을 때까지 둠 (로그인 전이면 로그인 뒤에) */
    private JSONObject shareToOpen;
    /** 메모 화면이 /__yeye_share/<번호>로 받아 가는 사진 파일 (캐시의 share_in) */
    private volatile File[] shareFiles = new File[0];
    private volatile String[] shareTypes = new String[0];
    private int shareTries;

    private boolean takeShare(Intent i) {
        if (!i.getBooleanExtra(ShareActivity.EXTRA_SHARE, false)) return false;
        String text = i.getStringExtra(ShareActivity.EXTRA_TEXT);
        String raw = i.getStringExtra(ShareActivity.EXTRA_FILES);
        int more = i.getIntExtra(ShareActivity.EXTRA_MORE, 0);
        i.removeExtra(ShareActivity.EXTRA_SHARE);
        i.removeExtra(ShareActivity.EXTRA_FILES);
        try {
            File dir = new File(getCacheDir(), ShareActivity.DIR);
            JSONArray in = new JSONArray(raw == null ? "[]" : raw), photos = new JSONArray();
            java.util.List<File> files = new java.util.ArrayList<>();
            java.util.List<String> types = new java.util.ArrayList<>();
            for (int k = 0; k < in.length() && files.size() < 2 * ShareActivity.PHOTO_MAX; k++) {
                JSONObject o = in.getJSONObject(k);
                String f = o.optString("f"), t = o.optString("t");
                // ShareActivity가 만든 이름·형식만 (밖에서 이 화면을 직접 불러 다른 파일을 가리키지 못하게)
                if (!f.matches("\\d{1,15}_\\d(\\.yeyeview\\.jpg|\\.[a-z0-9]{1,5})") || !t.matches("image/[a-z0-9.+-]{1,40}")) continue;
                File file = new File(dir, f);
                if (!file.isFile()) continue;
                photos.put(new JSONObject().put("url", "/__yeye_share/" + files.size() + "/" + Uri.encode(f))
                        .put("name", o.optString("n", f)).put("type", t));
                files.add(file);
                types.add(t);
            }
            shareFiles = files.toArray(new File[0]);
            shareTypes = types.toArray(new String[0]);
            String body = text == null ? "" : text;
            if (body.length() > ShareActivity.TEXT_MAX) body = body.substring(0, ShareActivity.TEXT_MAX);
            if (body.isEmpty() && photos.length() == 0) return false;
            shareToOpen = new JSONObject().put("text", body).put("photos", photos).put("more", Math.max(0, more));
            shareTries = 0;
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    /** 메모 화면에 새 메모 작성 창을 채워 열게 함. 화면이 아직 준비 전(로그인 화면 등)이면 다음에 다 읽었을 때 다시 */
    private void deliverShare() {
        if (shareToOpen == null) return;
        String js = "(function(){if(!window.appShareMemo)return false;window.appShareMemo(" + shareToOpen + ");return true;})()";
        webs[TAB_MEMO].evaluateJavascript(js, r -> {
            if ("true".equals(r)) { shareToOpen = null; return; }
            if (++shareTries < 10) ui.postDelayed(this::deliverShare, 500);
        });
    }

    /** 메모 화면이 받아 가는 공유 사진 (같은 사이트 주소 /__yeye_share/<번호>/<이름>) */
    private android.webkit.WebResourceResponse shareResponse(WebView view, WebResourceRequest req) {
        if (view != webs[TAB_MEMO] || !"GET".equals(req.getMethod())) return null;
        Uri u = req.getUrl();
        String path = u.getPath();
        if (path == null || !path.startsWith("/__yeye_share/") || loadedSite.isEmpty()
                || !Store.origin(u.toString()).equals(Store.origin(loadedSite))) return null;
        java.util.List<String> seg = u.getPathSegments();
        File[] files = shareFiles;
        String[] types = shareTypes;
        int k = seg.size() >= 2 && seg.get(1).matches("\\d{1,2}") ? Integer.parseInt(seg.get(1)) : -1;
        try {
            if (k < 0 || k >= files.length) throw new java.io.FileNotFoundException();
            return new android.webkit.WebResourceResponse(types[k], null, new java.io.FileInputStream(files[k]));
        } catch (Exception e) {
            android.webkit.WebResourceResponse r = new android.webkit.WebResourceResponse("text/plain", "utf-8",
                    new java.io.ByteArrayInputStream(new byte[0]));
            r.setStatusCodeAndReasonPhrase(404, "Not Found");
            return r;
        }
    }

    /** 가계부 변경 알림을 누름 (1.14부터) */
    private static boolean isLedgerPush(Intent i) {
        return DutyPush.KIND_LEDGER.equals(i.getStringExtra(DutyPush.EXTRA_KIND));
    }

    /** 금액 인식 알림을 누름: 가계부를 새로 읽고 확인 대기함으로 */
    private boolean openInbox;

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        openSignup(intent);
        if (intent.getBooleanExtra(Notifier.EXTRA_INBOX, false) && !loadedSite.isEmpty()) {
            openInbox = true;
            selectTab(TAB_LEDGER);
            webs[TAB_LEDGER].reload();
        } else if (isDutyPush(intent)) {
            selectTab(TAB_DUTY);
            webs[TAB_DUTY].reload();
        } else if (takeShare(intent)) {
            selectTab(TAB_MEMO);
            if (memoLoaded) deliverShare();
        } else if (isMemoPush(intent)) {
            takeMemo(intent);
            selectTab(TAB_MEMO);
            if (memoLoaded) openMemo();
        } else if (isLedgerPush(intent) && !loadedSite.isEmpty()) {
            selectTab(TAB_LEDGER);
            webs[TAB_LEDGER].reload();
        } else if (isFuelPush(intent) && !loadedSite.isEmpty()) {
            boolean seen = !loaded[TAB_FUEL].isEmpty();
            selectTab(TAB_FUEL);
            if (seen) webs[TAB_FUEL].reload();
        } else if (intent.hasExtra(EXTRA_TAB)) {
            selectTab(intent.getIntExtra(EXTRA_TAB, TAB_HOME));
            recordWanted = SongShortcut.take(this, intent) && store.stocksTab();
            if (takeDutyDay(intent) && dutyLoaded) openDutyDay();
        }
    }

    /** 위젯에서 누른 날짜 (근무표 페이지가 다 읽히면 그 날짜로) */
    private String dutyDay;
    private int dutyPerson;
    private boolean dutyLoaded;

    private boolean takeDutyDay(Intent i) {
        String day = i.getStringExtra(EXTRA_DAY);
        if (day == null || !day.matches("\\d{4}-\\d{2}-\\d{2}")) return false;
        dutyDay = day;
        dutyPerson = i.getIntExtra(EXTRA_PERSON, 0);
        i.removeExtra(EXTRA_DAY);   // 화면을 돌려 다시 만들어도 또 가지 않게
        return true;
    }

    /** 근무표 페이지에 그 날짜를 열라고 함 (페이지가 아직 준비 중이면 잠깐씩 기다렸다가) */
    private void openDutyDay() {
        if (dutyDay == null) return;
        String js = "(function t(n){if(window.appOpenDay){window.appOpenDay('" + dutyDay + "'," + dutyPerson + ");}"
                + "else if(n>0){setTimeout(function(){t(n-1);},300);}})(30)";
        dutyDay = null;
        webs[TAB_DUTY].evaluateJavascript(js, null);
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        showBanner();
        if (code == ASK_MIC) {
            boolean ok = results.length > 0 && results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            if (ok) startKaraoke();
            else if (!shouldShowRequestPermissionRationale(android.Manifest.permission.RECORD_AUDIO)) {
                // '다시 묻지 않음': 앱 정보 화면에서 켜게 함
                toast("권한 → 마이크에서 허용해 주세요");
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
            }
        }
        if (code == ASK_WEB_MIC) {
            android.webkit.PermissionRequest req = pendingWebMic;
            pendingWebMic = null;
            boolean ok = results.length > 0 && results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            if (req != null) {
                if (ok) req.grant(new String[]{android.webkit.PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                else req.deny();
            }
            if (!ok && !shouldShowRequestPermissionRationale(android.Manifest.permission.RECORD_AUDIO)) {
                toast("권한 → 마이크에서 허용해 주세요");
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
            }
        }
        if (code == ASK_LOCATION) {
            // 정확한 위치 대신 '대략적인 위치'만 허락해도 됨
            answerLocation(hasLocation());
            if (!hasLocation() && System.currentTimeMillis() - askedLocationAt < 500
                    && !shouldShowRequestPermissionRationale(android.Manifest.permission.ACCESS_COARSE_LOCATION)) {
                toast("권한 → 위치에서 허용해 주세요");
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
            }
        }
        if (code == ASK_PRACTICE_MIC) {
            boolean ok = results.length > 0 && results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            if (ok) PracticeMic.start(this);   // 페이지는 practiceRead로 켜진 것을 봄
            else {
                PracticeMic.fail("마이크를 쓰게 허락해 주세요");
                if (!shouldShowRequestPermissionRationale(android.Manifest.permission.RECORD_AUDIO)) {
                    toast("권한 → 마이크에서 허용해 주세요");
                    startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
                }
            }
        }
        if (code == ASK_CALENDAR) {
            boolean ok = results.length > 0 && results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            // '다시 묻지 않음'이라 창이 안 뜸: 앱 정보 화면에서 켜게 함
            if (!ok && System.currentTimeMillis() - askedCalendarAt < 500
                    && !shouldShowRequestPermissionRationale(android.Manifest.permission.READ_CALENDAR)) {
                toast("권한 → 캘린더에서 허용해 주세요");
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
            }
            calendarChanged();
        }
        if (code == ASK_STORAGE) {
            String url = pendingPhotoUrl;
            pendingPhotoUrl = null;
            boolean ok = results.length > 0 && results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            if (ok && url != null) savePhoto(url);
            else if (!ok) toast("저장 권한이 없어 사진을 받지 못했어요");
        }
        if (code == ASK_CALENDAR_WRITE) {
            // 허락하면 페이지가 기다리던 저장을 다시 함 (appCalendarChanged에서 calendarState().write를 봄)
            if (!PhoneCalendar.canWrite(this) && System.currentTimeMillis() - askedCalendarAt < 500
                    && !shouldShowRequestPermissionRationale(android.Manifest.permission.WRITE_CALENDAR)) {
                toast("권한 → 캘린더에서 허용해 주세요");
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
            }
            calendarChanged();
        }
    }

    private static final int ASK_CALENDAR = 4, ASK_MIC = 6, ASK_CALENDAR_WRITE = 7, ASK_STORAGE = 8, ASK_WEB_MIC = 9, ASK_PRACTICE_MIC = 10, ASK_LOCATION = 11;
    // 주유비의 '지금 여기'가 위치를 달라고 했는데 앱 권한을 묻는 중 (1.77부터)
    private android.webkit.GeolocationPermissions.Callback pendingLocation;
    private String pendingLocationOrigin;
    private long askedLocationAt;

    private boolean hasLocation() {
        return checkSelfPermission(android.Manifest.permission.ACCESS_COARSE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED;
    }

    /** 기다리던 페이지에 답함. 기억하지 않게(retain false) 해서 앱 권한을 끄면 다음에는 다시 물음 */
    private void answerLocation(boolean ok) {
        android.webkit.GeolocationPermissions.Callback cb = pendingLocation;
        pendingLocation = null;
        if (cb != null) cb.invoke(pendingLocationOrigin, ok, false);
    }

    private android.webkit.PermissionRequest pendingWebMic;   // 노래 음정 연습이 마이크를 달라고 했는데 앱 권한을 묻는 중
    private String pendingPhotoUrl;   // 8.x·9에서 저장소 권한을 물은 뒤 이어서 받을 사진
    private volatile boolean inFront;   // 앱 화면이 앞에 있음 (음정 연습 마이크는 이때만 켬)
    private boolean songAwake;   // 노래 탭이 화면을 켜 두라고 함 (녹음 음정 그래프를 보는 중, 1.67부터)

    /** 노래 탭이 앞에 있고 페이지가 원할 때만 화면을 켜 둠 (앱이 뒤로 가면 안드로이드가 알아서 풂) */
    private void applyAwake() {
        if (songAwake && tab == TAB_SONG) getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    /** 앱 아이콘의 '노래 녹음 시작'으로 열었음: 화면이 앞에 온 뒤 녹음 (마이크는 앱이 앞에 있을 때만 켤 수 있음) */
    private boolean recordWanted;

    /** 노래 녹음 시작: 마이크 권한(과 알림 권한)이 없으면 먼저 물음 (허락하면 onRequestPermissionsResult에서 다시) */
    private void startKaraoke() {
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            java.util.List<String> ask = new java.util.ArrayList<>();
            ask.add(android.Manifest.permission.RECORD_AUDIO);
            if (android.os.Build.VERSION.SDK_INT >= 33 && !Notifier.allowed(this)) ask.add(android.Manifest.permission.POST_NOTIFICATIONS);
            requestPermissions(ask.toArray(new String[0]), ASK_MIC);
            return;
        }
        if (!KaraokeRecorder.isRecording()) KaraokeRecorder.start(this);
    }

    /** 노래 공유: 열쇠 주소의 곡을 캐시에 받아 공유 창 (따로 스레드에서) */
    private void shareSong(String url, String name) {
        new Thread(() -> {
            java.io.File dir = SongProvider.dir(this);
            java.io.File[] old = dir.listFiles();
            if (old != null) for (java.io.File f : old) //noinspection ResultOfMethodCallIgnored
                f.delete();
            String safe = name.replaceAll("[\\\\/:*?\"<>|]+", "_").trim();
            if (!safe.endsWith(".m4a")) safe += ".m4a";
            if (safe.startsWith(".")) safe = "곡" + safe;
            java.io.File out = new java.io.File(dir, safe);
            java.net.HttpURLConnection con = null;
            try {
                con = (java.net.HttpURLConnection) new java.net.URL(url).openConnection();
                con.setConnectTimeout(10000);
                con.setReadTimeout(60000);
                if (con.getResponseCode() != 200) throw new java.io.IOException("HTTP " + con.getResponseCode());
                try (java.io.InputStream in = con.getInputStream(); java.io.OutputStream o = new java.io.FileOutputStream(out)) {
                    byte[] b = new byte[64 * 1024];
                    int n;
                    while ((n = in.read(b)) > 0) o.write(b, 0, n);
                }
            } catch (Exception e) {
                ui.post(() -> toast("곡을 받지 못했어요"));
                return;
            } finally {
                if (con != null) con.disconnect();
            }
            Uri uri = SongProvider.uriFor(this, out);
            ui.post(() -> {
                Intent send = new Intent(Intent.ACTION_SEND).setType("audio/mp4").putExtra(Intent.EXTRA_STREAM, uri)
                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                send.setClipData(android.content.ClipData.newRawUri("", uri));
                try {
                    startActivity(Intent.createChooser(send, "곡 공유").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
                } catch (ActivityNotFoundException e) {
                    toast("공유할 앱이 없어요");
                }
            });
        }, "song-share").start();
    }
    private long askedCalendarAt;

    /** 가계부·메모 사진 받기인지 (같은 가계부 주소의 /api/ledger/photo/·memo-photo/) */
    private boolean photoUrl(String url) {
        return url != null && !pageOrigin.isEmpty()
                && (url.startsWith(pageOrigin + "/api/ledger/photo/") || url.startsWith(pageOrigin + "/api/ledger/memo-photo/")
                    || url.startsWith(pageOrigin + "/api/ledger/interior-dl/"));   // 인테리어 내보낸 그림 (1.56부터)
    }

    /** 사진 원본을 앱 안 화면의 로그인 그대로 받아 휴대폰 '다운로드' 폴더에 (1.51부터, PhotoSave) */
    private void savePhoto(String url) {
        if (android.os.Build.VERSION.SDK_INT < 29 && checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            pendingPhotoUrl = url;
            requestPermissions(new String[]{android.Manifest.permission.WRITE_EXTERNAL_STORAGE}, ASK_STORAGE);
            return;
        }
        String cookie = CookieManager.getInstance().getCookie(url);
        String ua = web != null ? web.getSettings().getUserAgentString() : null;
        toast("사진을 받는 중이에요…");
        new Thread(() -> {
            try {
                String name = PhotoSave.save(this, url, cookie, ua);
                ui.post(() -> toast("다운로드 폴더에 저장했어요: " + name));
            } catch (Exception e) {
                ui.post(() -> toast("사진을 받지 못했어요"));
            }
        }, "photo-save").start();
    }

    /** 캘린더 읽기 권한 묻기 (바로 답이 오면 '다시 묻지 않음'이라 창이 안 뜬 것) */
    private void askCalendar() {
        askedCalendarAt = System.currentTimeMillis();
        requestPermissions(new String[]{android.Manifest.permission.READ_CALENDAR}, ASK_CALENDAR);
    }

    /** 캘린더 쓰기 권한 묻기 (근무표에서 일정을 처음 저장할 때, 1.44부터) */
    private void askCalendarWrite() {
        askedCalendarAt = System.currentTimeMillis();
        requestPermissions(new String[]{android.Manifest.permission.READ_CALENDAR, android.Manifest.permission.WRITE_CALENDAR}, ASK_CALENDAR_WRITE);
    }

    /** 근무표 페이지에 캘린더 설정·권한이 바뀌었다고 알림 (일정을 새로 읽음) */
    private void calendarChanged() {
        webs[TAB_DUTY].evaluateJavascript("window.appCalendarChanged && window.appCalendarChanged()", null);
    }

    /** 확인 대기함이 그려질 때까지 잠깐 기다렸다가 그리로 (대기함이 비었으면 그냥 첫 화면) */
    private void scrollToInbox() {
        if (!openInbox) return;
        openInbox = false;
        webs[TAB_LEDGER].evaluateJavascript("(function t(n){var e=document.getElementById('inbox-sec');"
                + "if(e&&!e.hidden){e.scrollIntoView({block:'start'});}else if(n>0){setTimeout(function(){t(n-1);},300);}})(20)", null);
    }

    @Override
    protected void onResume() {
        super.onResume();
        inFront = true;
        if (recordWanted) {
            recordWanted = false;
            ui.post(this::startKaraoke);
        }
        Updater.resumed(this);   // 기다리던 업데이트 확인 창 (autoDue보다 먼저)
        for (WebView w : webs) w.onResume();
        // 앱 정보 화면에서 캘린더 권한을 켜고 돌아왔을 수 있음
        if (!loaded[TAB_DUTY].isEmpty() && store.calendarOn()) calendarChanged();
        String site = store.site();
        if (site.isEmpty()) {
            // 처음: 가계부 주소부터 (설정 화면에서 넣으면 돌아와서 엶)
            if (!askedSite) {
                askedSite = true;
                openSettings(SettingsActivity.SECTION_ALL);
            }
        } else if (!site.equals(loadedSite) || reloadPages) {
            reloadPages = false;
            loadedSite = site;
            pageOrigin = Store.origin(site);
            for (int k = 0; k < PATHS.length; k++) loaded[k] = "";
            load(TAB_LEDGER, null);
            if (tab != TAB_LEDGER) load(tab, null);
        }
        if (Updater.autoDue(updateNeedsPermission)) checkUpdate(true);
        DutyPush.sync(this);
        BarMemos.showAll(this);     // 밀어서 지운 고정 메모도 다시 (안드로이드 14부터는 지울 수 있음)
        BarMemos.refresh(this);   // 시각 표시(오늘·내일)도 새로
        showBanner();
    }

    @Override
    protected void onDestroy() {
        // 앱 화면이 없어지면 소리도 없어지므로 재생 컨트롤러도 끝
        KaraokePlayer.listener = null;
        KaraokePlayer.stop(this);
        PracticeMic.stop();
        super.onDestroy();
    }

    @Override
    protected void onPause() {
        super.onPause();
        Updater.paused(this);
        inFront = false;
        PracticeMic.stop();   // 음정 연습 마이크는 화면에 있는 동안만 (돌아오면 페이지가 다시 켬)
        // 노래를 재생 중이면 노래 탭 화면은 멈추지 않음 (화면을 꺼도·다른 앱으로 가도 계속 재생)
        for (int k = 0; k < webs.length; k++) if (!(k == TAB_SONG && KaraokePlayer.isPlaying())) webs[k].onPause();
        CookieManager.getInstance().flush();   // 가계부 로그인 쿠키를 바로 저장
        // 앱에서 로그인했거나 근무표를 봤으면 위젯도 새로 (위젯이 있을 때만)
        if (DutyWidgets.any(this)) DutyWidgets.refreshAll(this);
    }

    /**
     * 뒤로가기: 페이지에 열린 것(설정·고치기·색 고르기·메모 목록 등)이 있으면 그것부터 닫고,
     * 게임 탭에서 스도쿠를 보고 있으면 게임 목록으로, 가계부·근무표·게임 탭이면 홈 탭으로 (앱이 탭에 새 페이지를 열면 그 탭의 이전 기록은 지우므로 예전 페이지로 돌아가지 않음), 홈 탭이면 '한 번 더 누르면 종료' 안내
     * → 2초 안에 한 번 더 누르면 앱을 뒤로 보냄 (다시 열면 보던 화면 그대로).
     * 게임을 여는 동안 화면 옆을 민 것이면 아무것도 하지 않음 (1.75부터). 페이지를 다 읽기 전(gameHold가 아직 없음)에는 갇히지 않게 그대로 뒤로
     */
    private long backAt;

    @Override
    public void onBackPressed() {
        if (moreWrap != null && moreWrap.getVisibility() == View.VISIBLE) {
            closeMore();
            return;
        }
        String held = full && backBySwipe() ? "window.gameHold ? 'held' : " : "";
        web.evaluateJavascript(held + "(window.ledgerBack && window.ledgerBack()) ? 'closed' : ''", r -> {
            if (r != null && r.contains("held")) {
                toast("밀어서 뒤로 가기는 꺼 두었어요. 나가려면 게임 첫 화면의 '‹ 게임'을 눌러 주세요");
                return;
            }
            if (r != null && r.contains("closed")) return;
            if (web.canGoBack()) {
                web.goBack();
                return;
            }
            // 게임 탭: 홈 카드로 바로 연 스도쿠 등은 뒤로 가면 게임 목록부터
            if (tab == TAB_GAME && !onFirstPage(TAB_GAME)) {
                load(TAB_GAME, null);
                return;
            }
            if (tab != TAB_HOME) {
                selectTab(TAB_HOME);
                return;
            }
            long now = System.currentTimeMillis();
            if (now - backAt < 2000) {
                backAt = 0;
                // 종료: 듣던 노래도 멈추고 알림바 재생기도 닫음 (홈 단추로 나가면 계속 재생)
                webs[TAB_SONG].evaluateJavascript("window.karaokeMediaCmd && window.karaokeMediaCmd('pause', 0)",
                        v -> KaraokePlayer.stop(MainActivity.this));
                moveTaskToBack(true);
            } else {
                backAt = now;
                Toast.makeText(this, "뒤로 버튼을 한 번 더 누르면 종료돼요", Toast.LENGTH_SHORT).show();
            }
        });
    }

    @Override
    public void checkUpdate(boolean auto) {
        Updater.check(this, auto, (text, needPermission) -> ui.post(() -> {
            updateText = text;
            updateNeedsPermission = needPermission;
            showBanner();
        }));
    }

    private void openSettings(String section) {
        startActivity(new Intent(this, SettingsActivity.class).putExtra(SettingsActivity.EXTRA_SECTION, section));
    }

    // ==========================================
    // 화면 모드 (자동·밝게·어둡게, 1.70부터)
    // ==========================================
    /** 휴대폰이 어두워지거나 밝아짐: 화면을 새로 만들지 않고 색만 바꿈 (매니페스트의 configChanges uiMode) */
    @Override
    public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c);
        if (Look.systemDark(this) == sysDark) return;
        sysDark = !sysDark;
        applyLook();
    }

    /** 고른 모드가 바뀜 · 휴대폰이 어두워짐: 탭 줄을 새 색으로 다시 만들고 모든 탭의 페이지에 알림 (부르던 노래·쓰던 메모는 그대로) */
    private void applyLook() {
        boolean now = Look.dark(this, store);
        if (now != dark) {
            dark = now;
            look = Look.of(this, dark);
            setTheme(dark ? R.style.AppThemeDark : R.style.AppThemeLight);
            closeMore();
            android.view.Window w = getWindow();
            w.setStatusBarColor(col(R.color.bar));
            w.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(col(R.color.bg)));
            View decor = w.getDecorView();
            android.view.WindowInsetsController wic = android.os.Build.VERSION.SDK_INT >= 30 ? decor.getWindowInsetsController() : null;
            if (wic != null) {
                int on = android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS;
                wic.setSystemBarsAppearance(dark ? 0 : on, on);
            } else {
                int f = decor.getSystemUiVisibility(), light = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
                decor.setSystemUiVisibility(dark ? f & ~light : f | light);
            }
            for (int k = 0; k < PATHS.length; k++) tabViews[k] = tabButton(k, TAB_NAMES[k], TAB_ICONS[k]);
            moreTab = moreButton();
            paintLook();
            rebuildBar();
            showMemoBadge();
        }
        for (WebView w : webs) w.evaluateJavascript("window.appThemeChanged && window.appThemeChanged()", null);
    }

    /** 탭 줄 바탕·선, 할 일 한 줄, 새로고침 동그라미, 더보기 판, 페이지가 뜨기 전 바탕 */
    private void paintLook() {
        root.setBackgroundColor(col(R.color.bg));
        bar.setBackgroundColor(col(R.color.bar));
        barLine.setBackgroundColor(col(R.color.bar_line));
        banner.setTextColor(col(R.color.banner_text));
        banner.setBackgroundColor(col(R.color.banner));
        progress.setProgressTintList(android.content.res.ColorStateList.valueOf(col(R.color.ink)));
        GradientDrawable dot = new GradientDrawable();
        dot.setShape(GradientDrawable.OVAL);
        dot.setColor(col(R.color.pull));
        pullDot.setBackground(dot);
        pullIcon.setColorFilter(col(R.color.ink));
        morePanel.setBackgroundColor(col(R.color.panel));
        for (WebView w : webs) w.setBackgroundColor(col(R.color.bg));
    }

    // ==========================================
    // 화면
    // ==========================================
    private View root, barLine;

    private View build() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        this.root = root;

        // ---- 위쪽 한 줄: 탭(홈 | 주식(관리자만) | 가계부 | 근무표 | 메모 | 게임, 아이콘 위·이름 아래, 고른 탭은 검정 + 검정 밑줄, 나머지는 짙은 밤색)
        // 보이는 탭끼리 폭을 똑같이 나눔 (여섯 칸이면 칸마다 고정 폭으로는 넘침)
        // 노란 바탕(1.72부터, 어두운 화면이면 짙은 회색과 옅은 선, 색은 paintLook). 제목·새로고침 버튼은 없음 (새로고침은 페이지 맨 위에서 끌어내리기)
        // (설정은 각 페이지의 아래 메뉴에, 이 휴대폰의 것도 홈 > 설정. 페이지를 못 열면 위 안내 줄을 눌러 앱 설정)
        bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(8), 0, dp(8), 0);
        for (int k = 0; k < PATHS.length; k++) tabViews[k] = tabButton(k, TAB_NAMES[k], TAB_ICONS[k]);
        moreTab = moreButton();
        rebuildBar();
        root.addView(bar, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(56)));
        barLine = new View(this);
        root.addView(barLine, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(1)));

        // ---- 할 일 한 줄 (누르면 그 화면으로)
        banner = new TextView(this);
        banner.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        banner.setPadding(dp(16), dp(10), dp(16), dp(10));
        banner.setVisibility(View.GONE);
        root.addView(banner, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        progress.setVisibility(View.GONE);
        root.addView(progress, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(3)));

        // ---- 탭마다 웹 화면 하나 (로그인 쿠키는 함께 씀)
        CookieManager.getInstance().setAcceptCookie(true);
        pages = new FrameLayout(this);
        for (int k = 0; k < PATHS.length; k++) {
            webs[k] = newWeb();
            webs[k].setVisibility(View.GONE);
            pages.addView(webs[k], new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        }
        // 끌어내려 새로고침 표시: 페이지 위쪽 가운데, 평소에는 위로 숨어 있음
        pullDot = new FrameLayout(this);
        pullDot.setElevation(dp(4));
        pullIcon = new ImageView(this);
        pullIcon.setImageResource(R.drawable.ic_refresh);
        pullIcon.setPadding(dp(9), dp(9), dp(9), dp(9));
        pullDot.addView(pullIcon, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        pages.addView(pullDot, new FrameLayout.LayoutParams(dp(40), dp(40), Gravity.TOP | Gravity.CENTER_HORIZONTAL));
        pullDot.setTranslationY(-dp(48));
        pullDot.setVisibility(View.INVISIBLE);
        // 더보기 판: 탭 줄 바로 아래, 페이지 위에 (바깥을 누르면 닫힘)
        moreWrap = new FrameLayout(this);
        moreWrap.setBackgroundColor(0x55000000);
        moreWrap.setVisibility(View.GONE);
        moreWrap.setOnClickListener(v -> closeMore());
        morePanel = new LinearLayout(this);
        morePanel.setOrientation(LinearLayout.VERTICAL);
        morePanel.setPadding(dp(8), dp(6), dp(8), dp(4));
        morePanel.setClickable(true);
        moreWrap.addView(morePanel, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP));
        pages.addView(moreWrap, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        web = webs[TAB_HOME];
        root.addView(pages, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        root.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> { if (full) holdEdges(); });   // 전체화면이 되며 커지거나 돌렸을 때
        paintLook();
        return root;
    }

    private WebView newWeb() {
        WebView w = new WebView(this);
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);           // 페이지들이 localStorage를 씀
        s.setUserAgentString(s.getUserAgentString() + " LedgerNotifyApp/" + Updater.ownVersionName(this));
        w.addJavascriptInterface(new Bridge(), "LedgerApp");
        w.setWebViewClient(new Client());
        w.setWebChromeClient(new Chrome());
        w.setOverScrollMode(View.OVER_SCROLL_NEVER);   // 맨 위에서 끌 때는 새로고침 표시만
        w.setOnTouchListener(this::onWebTouch);
        w.setDownloadListener((url, ua, disposition, mime, length) -> {
            if (url.contains("/api/ledger/app.apk")) {
                // 앱 안에서는 받지 않고 바로 새 버전 확인·설치
                toast("새 버전을 확인할게요");
                checkUpdate(false);
            } else if (photoUrl(url)) {
                // 사진 원본은 바깥 브라우저(로그인 안 됨) 대신 앱이 받음
                savePhoto(url);
            } else {
                openOutside(Uri.parse(url));
            }
        });
        return w;
    }

    private LinearLayout.LayoutParams tabParams() {
        return new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1);
    }

    /** 주식·노래 탭 보이기·숨기기 (홈 페이지가 관리자인지 알려 줌). 숨기는데 그 탭을 보고 있었으면 홈으로 */
    private void showStocksTab(boolean on) {
        if (store.stocksTab() == on) return;
        store.setStocksTab(on);
        SongShortcut.show(this, on);
        if (bar == null) return;
        rebuildBar();
        if (!on && adminTab(tab)) selectTab(TAB_HOME);
    }

    // ==========================================
    // 위쪽 탭 줄: 홈 + 고른 탭 + 더보기 (1.58부터)
    // ==========================================
    /** 이 휴대폰에서 볼 수 있는 탭인지 (주식·노래는 관리자만) */
    private boolean tabAllowed(int which) {
        return !adminTab(which) || store.stocksTab();
    }

    /** 위쪽 줄에 보이는 탭 (홈 빼고, 고른 순서) */
    private java.util.List<Integer> topTabs() {
        java.util.List<Integer> out = new java.util.ArrayList<>();
        for (int t : store.topTabs()) if (tabAllowed(t)) out.add(t);
        return out;
    }

    /** 더보기 판에 놓을 탭 */
    private java.util.List<Integer> moreTabs() {
        java.util.List<Integer> top = topTabs(), out = new java.util.ArrayList<>();
        for (int t : TAB_ORDER) if (tabAllowed(t) && !top.contains(t)) out.add(t);
        return out;
    }

    /** 고를 수 있는 탭 전부 (편집 화면) */
    private java.util.List<Integer> allowedTabs() {
        java.util.List<Integer> out = new java.util.ArrayList<>();
        for (int t : TAB_ORDER) if (tabAllowed(t)) out.add(t);
        return out;
    }

    private void rebuildBar() {
        bar.removeAllViews();
        bar.addView(tabViews[TAB_HOME], tabParams());
        for (int t : topTabs()) bar.addView(tabViews[t], tabParams());
        if (!moreTabs().isEmpty()) bar.addView(moreTab, tabParams());
        paintTabs();
    }

    /** 고른 탭은 검정 + 밑줄, 나머지는 회색. 더보기에 있는 탭을 보고 있으면 더보기 칸이 검정 + 밑줄 */
    private void paintTabs() {
        for (int k = 0; k < PATHS.length; k++) {
            int color = col(k == tab ? R.color.ink : R.color.tab_dim);
            // 밝은 화면에서 고른 탭은 안쪽을 희게 채운 아이콘 (1.72부터, 노란 줄 위)
            boolean fill = k == tab && !dark && TAB_ICONS_ON[k] != 0;
            tabIcons[k].setImageResource(fill ? TAB_ICONS_ON[k] : TAB_ICONS[k]);
            if (fill) tabIcons[k].clearColorFilter();
            else tabIcons[k].setColorFilter(color);
            tabLabels[k].setTextColor(color);
            tabLabels[k].setTypeface(k == tab ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
            tabLines[k].setVisibility(k == tab ? View.VISIBLE : View.INVISIBLE);
        }
        if (moreTab == null) return;
        boolean inMore = tab >= 0 && moreTabs().contains(tab), open = moreWrap != null && moreWrap.getVisibility() == View.VISIBLE;
        // 아이콘·이름은 늘 '더보기' (1.59부터, 1.58은 보고 있는 탭의 아이콘·이름으로 바뀌었음)
        moreIcon.setImageResource(R.drawable.ic_tab_more);
        moreLabel.setText("더보기");
        int color = col(inMore || open ? R.color.ink : R.color.tab_dim);
        moreIcon.setColorFilter(color);
        moreLabel.setTextColor(color);
        moreLabel.setTypeface(inMore || open ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        moreLine.setVisibility(inMore && !open ? View.VISIBLE : View.INVISIBLE);
        moreTab.setContentDescription(inMore ? "더보기 (" + TAB_NAMES[tab] + ")" : "더보기");
        moreDot.setVisibility(memoUnread > 0 && moreTabs().contains(TAB_MEMO) && tab != TAB_MEMO ? View.VISIBLE : View.GONE);
    }

    /** 위쪽 줄 맨 끝 '더보기' 칸: 누르면 판을 열고 닫음, 길게 누르면 탭 편집 */
    private View moreButton() {
        FrameLayout f = new FrameLayout(this);
        TypedValue tv = new TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, tv, true);
        f.setBackgroundResource(tv.resourceId);
        LinearLayout b = new LinearLayout(this);
        b.setOrientation(LinearLayout.VERTICAL);
        b.setGravity(Gravity.CENTER);
        moreIcon = new ImageView(this);
        b.addView(moreIcon, new LinearLayout.LayoutParams(dp(22), dp(22)));
        moreLabel = new TextView(this);
        moreLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        moreLabel.setGravity(Gravity.CENTER);
        moreLabel.setPadding(0, dp(2), 0, 0);
        moreLabel.setMaxLines(1);
        moreLabel.setAutoSizeTextTypeUniformWithConfiguration(8, 11, 1, TypedValue.COMPLEX_UNIT_SP);
        b.addView(moreLabel, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(17)));
        f.addView(b, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        moreLine = new View(this);
        moreLine.setBackgroundColor(col(R.color.ink));
        f.addView(moreLine, new FrameLayout.LayoutParams(dp(40), dp(3), Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL));
        moreDot = new View(this);
        GradientDrawable red = new GradientDrawable();
        red.setShape(GradientDrawable.OVAL);
        red.setColor(0xFFDC2626);
        moreDot.setBackground(red);
        moreDot.setVisibility(View.GONE);
        FrameLayout.LayoutParams dotLp = new FrameLayout.LayoutParams(dp(8), dp(8), Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        dotLp.topMargin = dp(8);
        dotLp.leftMargin = dp(16);
        f.addView(moreDot, dotLp);
        f.setOnClickListener(v -> {
            if (moreWrap.getVisibility() == View.VISIBLE) closeMore();
            else openMore();
        });
        f.setOnLongClickListener(v -> {
            editTabs();
            return true;
        });
        return f;
    }

    private void openMore() {
        morePanel.removeAllViews();
        java.util.List<Integer> list = moreTabs();
        LinearLayout row = null;
        for (int k = 0; k < list.size(); k++) {
            if (k % 4 == 0) {
                row = new LinearLayout(this);
                morePanel.addView(row, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(64)));
            }
            row.addView(moreTile(list.get(k)), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1));
        }
        if (row != null) for (int k = list.size() % 4; k > 0 && k < 4; k++) row.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        TextView edit = new TextView(this);
        edit.setText("✎ 탭 편집");
        edit.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        edit.setTextColor(col(R.color.muted));
        edit.setPadding(dp(12), dp(8), dp(12), dp(8));
        TypedValue tv = new TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackground, tv, true);
        edit.setBackgroundResource(tv.resourceId);
        edit.setOnClickListener(v -> {
            closeMore();
            editTabs();
        });
        LinearLayout.LayoutParams ep = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ep.gravity = Gravity.END;
        morePanel.addView(edit, ep);
        moreWrap.setVisibility(View.VISIBLE);
        paintTabs();
    }

    /** 메모 탭의 안 읽은 수 */
    private void showMemoBadge() {
        if (memoBadge == null) return;
        memoBadge.setText(memoUnread > 99 ? "99+" : String.valueOf(memoUnread));
        memoBadge.setVisibility(memoUnread > 0 ? View.VISIBLE : View.GONE);
        paintTabs();   // 메모가 더보기에 있으면 더보기 칸에 빨간 점
    }

    private void closeMore() {
        if (moreWrap == null || moreWrap.getVisibility() != View.VISIBLE) return;
        moreWrap.setVisibility(View.GONE);
        paintTabs();
    }

    /** 더보기 판의 탭 하나: 아이콘 + 이름, 보고 있는 탭은 진하게, 메모는 안 읽은 수 */
    private View moreTile(int which) {
        FrameLayout f = new FrameLayout(this);
        TypedValue tv = new TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, tv, true);
        f.setBackgroundResource(tv.resourceId);
        LinearLayout b = new LinearLayout(this);
        b.setOrientation(LinearLayout.VERTICAL);
        b.setGravity(Gravity.CENTER);
        int color = col(which == tab ? R.color.ink : R.color.text);
        ImageView i = new ImageView(this);
        i.setImageResource(TAB_ICONS[which]);
        i.setColorFilter(color);
        b.addView(i, new LinearLayout.LayoutParams(dp(24), dp(24)));
        TextView t = new TextView(this);
        t.setText(TAB_NAMES[which]);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        t.setTextColor(color);
        t.setTypeface(which == tab ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        t.setGravity(Gravity.CENTER);
        t.setPadding(0, dp(3), 0, 0);
        b.addView(t);
        f.addView(b, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        if (which == TAB_MEMO && memoUnread > 0) {
            TextView n = new TextView(this);
            n.setText(memoUnread > 99 ? "99+" : String.valueOf(memoUnread));
            n.setTextSize(TypedValue.COMPLEX_UNIT_SP, 9.5f);
            n.setTextColor(0xFFFFFFFF);
            n.setTypeface(Typeface.DEFAULT_BOLD);
            n.setGravity(Gravity.CENTER);
            n.setPadding(dp(4), 0, dp(4), 0);
            GradientDrawable red = new GradientDrawable();
            red.setColor(0xFFDC2626);
            red.setCornerRadius(dp(8));
            n.setBackground(red);
            n.setMinWidth(dp(16));
            FrameLayout.LayoutParams bp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(16), Gravity.TOP | Gravity.CENTER_HORIZONTAL);
            bp.topMargin = dp(6);
            bp.leftMargin = dp(24);
            f.addView(n, bp);
        }
        f.setContentDescription(TAB_NAMES[which]);
        f.setOnClickListener(v -> {
            closeMore();
            if (tab == which) web.evaluateJavascript("window.scrollTo({top: 0, behavior: 'smooth'})", null);
            else selectTab(which);
        });
        return f;
    }

    /** 탭 편집 화면: 완료하면 저장하고 탭 줄을 다시 그림 */
    private void editTabs() {
        closeMore();
        new TabEditor(this, look, dark, topTabs(), allowedTabs(), TAB_NAMES, TAB_ICONS, picked -> {
            // 관리자가 아니라 안 보이던 탭(주식·노래)은 고른 자리에 그대로 둠 (다시 관리자로 로그인하면 보이게)
            java.util.List<Integer> keep = new java.util.ArrayList<>(picked);
            for (int t : store.topTabs()) if (!tabAllowed(t) && !keep.contains(t) && keep.size() < TOP_MAX) keep.add(t);
            store.setTopTabs(keep);
            rebuildBar();
        });
    }

    /** 관리자만 보이는 탭 (주식·노래) */
    private static boolean adminTab(int which) {
        return which == TAB_STOCK || which == TAB_SONG;
    }

    /** 위쪽 탭 하나: 아이콘 위·이름 아래 (페이지들의 아래 메뉴와 같은 모양), 고른 탭은 아래에 검정 밑줄 */
    private View tabButton(int which, String label, int icon) {
        FrameLayout f = new FrameLayout(this);
        TypedValue tv = new TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, tv, true);
        f.setBackgroundResource(tv.resourceId);
        LinearLayout b = new LinearLayout(this);
        b.setOrientation(LinearLayout.VERTICAL);
        b.setGravity(Gravity.CENTER);
        ImageView i = new ImageView(this);
        i.setImageResource(icon);
        b.addView(i, new LinearLayout.LayoutParams(dp(22), dp(22)));
        TextView t = new TextView(this);
        t.setText(label);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        t.setGravity(Gravity.CENTER);
        t.setPadding(0, dp(2), 0, 0);
        // 아홉 칸이면 좁은 휴대폰에서 '인테리어'가 넘침: 한 줄로, 칸에 안 들어가면 8sp까지 작게
        t.setMaxLines(1);
        t.setAutoSizeTextTypeUniformWithConfiguration(8, 11, 1, TypedValue.COMPLEX_UNIT_SP);
        b.addView(t, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(17)));
        f.addView(b, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        View line = new View(this);
        line.setBackgroundColor(col(R.color.ink));
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(dp(40), dp(3), Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        f.addView(line, lp);
        tabLines[which] = line;
        f.setContentDescription(label);
        if (which == TAB_MEMO) {
            // 안 읽은 메모 수: 아이콘 오른쪽 위 빨간 동그라미 (없으면 숨김)
            memoBadge = new TextView(this);
            memoBadge.setTextSize(TypedValue.COMPLEX_UNIT_SP, 9.5f);
            memoBadge.setTextColor(0xFFFFFFFF);
            memoBadge.setTypeface(Typeface.DEFAULT_BOLD);
            memoBadge.setGravity(Gravity.CENTER);
            memoBadge.setPadding(dp(4), 0, dp(4), 0);
            GradientDrawable red = new GradientDrawable();
            red.setColor(0xFFDC2626);
            red.setCornerRadius(dp(8));
            memoBadge.setBackground(red);
            memoBadge.setMinWidth(dp(16));
            memoBadge.setVisibility(View.GONE);
            FrameLayout.LayoutParams bp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(16), Gravity.TOP | Gravity.CENTER_HORIZONTAL);
            bp.topMargin = dp(5);
            bp.leftMargin = dp(22);
            f.addView(memoBadge, bp);
        }
        f.setOnClickListener(v -> {
            // 보고 있는 탭을 다시 누르면 그 페이지 맨 위로 (게임 탭에서 스도쿠 등을 보고 있으면 게임 목록으로)
            if (tab == which && which == TAB_GAME && !onFirstPage(TAB_GAME)) load(TAB_GAME, null);
            else if (tab == which) web.evaluateJavascript("window.scrollTo({top: 0, behavior: 'smooth'})", null);
            else selectTab(which);
        });
        f.setOnLongClickListener(v -> {   // 길게 누르면 탭 편집 (1.58부터)
            editTabs();
            return true;
        });
        tabIcons[which] = i;
        tabLabels[which] = t;
        return f;
    }

    /** 위쪽 새로고침 버튼·끌어내려 새로고침: 보고 있는 탭을 다시 읽음 */
    private void refreshTab() {
        loadFailed = false;
        if (loadedSite.isEmpty()) onResume();
        else if (loaded[tab].isEmpty()) load(tab, null);
        else web.reload();
    }

    // ==========================================
    // 끌어내려 새로고침 (1.30부터). 손가락 움직임만 보고 페이지에는 그대로 넘김
    // (좌우로 밀어 탭 넘기기는 1.50에서 뺌)
    // ==========================================
    private float downRawX, downRawY;

    private boolean onWebTouch(View v, MotionEvent e) {
        if (v != web) return false;
        float dx = e.getRawX() - downRawX, dy = e.getRawY() - downRawY;
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN: {
                downX = e.getX();
                downY = e.getY();
                downRawX = e.getRawX();
                downRawY = e.getRawY();
                tracking = true;
                pulling = false;
                gestureOk = null;
                float d = getResources().getDisplayMetrics().density;
                web.evaluateJavascript("window.appGesture ? window.appGesture(" + (downX / d) + ", " + (downY / d) + ") : ''",
                        r -> gestureOk = r == null ? "" : r);
                return false;
            }
            case MotionEvent.ACTION_POINTER_DOWN:   // 두 손가락(확대 등)이면 하지 않음
                tracking = false;
                if (pulling) endPull(false);
                return false;
            case MotionEvent.ACTION_MOVE: {
                if (!tracking) return false;
                if (pulling) {
                    showPull(dy);
                    return false;
                }
                String ok = gestureOk;
                if (ok == null) return false;    // 페이지의 답을 기다리는 중
                if (!refreshing && ok.contains("v") && web.getScrollY() == 0 && dy > dp(16) && dy > Math.abs(dx) * 2) {
                    pulling = true;
                    showPull(dy);
                }
                return false;
            }
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL: {
                tracking = false;
                if (pulling) endPull(e.getActionMasked() == MotionEvent.ACTION_UP && dy * 0.5f >= dp(PULL_GO));
                return false;
            }
        }
        return false;
    }

    /** 끄는 동안: 손가락의 절반만큼 내려오고, 새로고침이 될 만큼 내려오면 진하게 */
    private void showPull(float dy) {
        float p = Math.min(dy * 0.5f, dp(PULL_GO + 40));
        pullDot.animate().cancel();
        pullDot.setVisibility(View.VISIBLE);
        pullDot.setTranslationY(p - dp(48));
        pullIcon.setRotation(p * 2);
        pullDot.setAlpha(p >= dp(PULL_GO) ? 1f : 0.5f + 0.5f * p / dp(PULL_GO));
    }

    /** 놓음: 충분히 끌었으면 표시를 돌리며 새로 읽고(다 읽으면 stopRefresh), 아니면 다시 숨김 */
    private void endPull(boolean go) {
        pulling = false;
        if (!go) {
            hidePull();
            return;
        }
        refreshing = true;
        pullDot.setAlpha(1f);
        pullDot.animate().translationY(dp(16)).setDuration(150).start();
        pullSpin = android.animation.ObjectAnimator.ofFloat(pullIcon, View.ROTATION, pullIcon.getRotation(), pullIcon.getRotation() + 360);
        pullSpin.setDuration(800);
        pullSpin.setRepeatCount(android.animation.ValueAnimator.INFINITE);
        pullSpin.setInterpolator(new android.view.animation.LinearInterpolator());
        pullSpin.start();
        refreshTab();
        ui.postDelayed(this::stopRefresh, 10000);   // 답이 없어도 10초 뒤에는 숨김
    }

    private void stopRefresh() {
        if (!refreshing) return;
        refreshing = false;
        if (pullSpin != null) pullSpin.cancel();
        hidePull();
    }

    private void hidePull() {
        pullDot.animate().translationY(-dp(48)).alpha(0f).setDuration(180)
                .withEndAction(() -> { if (!pulling && !refreshing) pullDot.setVisibility(View.INVISIBLE); }).start();
    }

    /** 그 탭의 웹 화면에 페이지를 엶 (path가 null이면 그 탭의 첫 페이지) */
    private void load(int which, String url) {
        if (loadedSite.isEmpty()) return;
        loaded[which] = url != null ? url : Store.origin(loadedSite) + PATHS[which];
        freshLoad[which] = true;   // 다 읽으면 그 탭의 이전 기록을 지움 (onPageFinished)
        webs[which].loadUrl(loaded[which]);
    }

    /** 탭 바꾸기: 떠나는 페이지에 알리고(근무표 고치기 끝), 그 탭의 웹 화면을 보임 (처음 볼 때 엶) */
    private void selectTab(int which) {
        if (which < 0 || which >= PATHS.length || !tabAllowed(which)) which = TAB_HOME;
        closeMore();
        if (tab == which) return;
        if (tab >= 0) webs[tab].evaluateJavascript("window.appTabHidden && window.appTabHidden()", null);
        stopRefresh();
        tab = which;
        web = webs[tab];
        for (int k = 0; k < PATHS.length; k++) webs[k].setVisibility(k == tab ? View.VISIBLE : View.GONE);
        paintTabs();
        applyAwake();
        if (loaded[tab].isEmpty()) load(tab, null);
        // 다른 탭에서 로그인했는데 이 탭은 아직 로그인 화면이면 다시 읽음 (로그인은 탭들이 함께 씀). 홈은 늘 새 요약으로
        else web.evaluateJavascript("(function(){var a=document.getElementById('auth');if(a&&!a.hidden)location.reload();"
                + "else if(window.homeRefresh)window.homeRefresh();})()", null);
        loadFailed = false;
        progress.setVisibility(View.GONE);
        showBanner();
    }

    /** 할 일 한 줄: 알림 읽기 권한 → 페이지를 못 엶 → 알림 권한(금액 인식 알림) → 새 버전 설치 허용 → 앱 연결 순서로 하나만 */
    private void showBanner() {
        if (banner == null) return;
        applyFull();
        String text = null;
        View.OnClickListener go = null;
        if (store.site().isEmpty()) {
            text = "가계부 주소를 넣어 주세요 — 눌러서 설정";
            go = v -> openSettings(SettingsActivity.SECTION_APP);
        } else if (loadFailed) {
            text = "페이지를 열지 못했어요 — 인터넷·가계부 주소를 확인하고 눌러서 다시";
            go = v -> { loadFailed = false; showBanner(); web.reload(); };
        } else if (!SettingsActivity.hasAccess(this)) {
            text = "알림 읽기 권한이 꺼져 있어 결제 알림을 못 받아요 — 눌러서 켜기";
            go = v -> openSettings(SettingsActivity.SECTION_PHONE);
        } else if (store.alertOn() && store.askedNotifyPermission() && !Notifier.allowed(this)) {
            text = "알림 권한이 꺼져 있어 결제가 들어와도 못 알려 드려요 — 눌러서 켜기";
            go = v -> startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()));
        } else if (updateNeedsPermission && !getPackageManager().canRequestPackageInstalls()) {
            text = "새 버전이 있어요 — 눌러서 '이 앱의 설치 허용' 켜기";
            go = v -> startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())));
        } else if (updateText.contains("설치 중") || updateText.contains("받는 중")) {
            text = updateText;
        } else if (store.url().isEmpty() && tab == TAB_LEDGER) {
            text = "결제가 아직 가계부로 안 가요 — 눌러서 연결하기";
            go = v -> web.evaluateJavascript("!!(window.appOpenHook && window.appOpenHook())", r -> {   // 가계부 설정의 '휴대폰 연결'
                if (!"true".equals(r)) toast("가계부에 로그인한 뒤 다시 눌러 주세요");
            });
        }
        banner.setText(text == null ? "" : text);
        banner.setOnClickListener(go);
        banner.setVisibility(text == null || full ? View.GONE : View.VISIBLE);
    }

    // ==========================================
    // 게임 전체화면 (1.73부터): 게임 탭에서 게임 하나(/games/seogo/ 등)를 여는 동안 상태 표시줄·탭 줄·안내 줄·아래 단추 줄을 숨김.
    // 화면 가장자리를 밀면 상태 표시줄과 단추가 잠깐 나왔다 숨음. 카메라 구멍 옆까지 쓰고, 구멍은 페이지가 비킴 (env(safe-area-inset-…))
    // ==========================================
    private boolean gamePage;   // 게임 탭이 게임 하나를 보고 있음 (게임 목록·로그인 창이 아님)
    private boolean full;       // 지금 전체화면

    private boolean isGame(String url) {
        Uri u = Uri.parse(url == null ? "" : url);
        String path = u.getPath() == null ? "" : u.getPath(), list = PATHS[TAB_GAME];
        return sameSite(u) && path.startsWith(list) && path.length() > list.length();
    }

    private void applyFull() {
        // 화면을 나눠 쓰는 중에는 안드로이드가 상태 표시줄을 숨겨 주지 않으므로 그대로 둠
        boolean on = tab == TAB_GAME && gamePage && !loadFailed && !isInMultiWindowMode();
        if (on == full) return;
        full = on;
        if (on) {
            closeMore();
            progress.setVisibility(View.GONE);
            banner.setVisibility(View.GONE);
        }
        bar.setVisibility(on ? View.GONE : View.VISIBLE);
        barLine.setVisibility(on ? View.GONE : View.VISIBLE);
        android.view.Window w = getWindow();
        if (android.os.Build.VERSION.SDK_INT >= 28) {
            android.view.WindowManager.LayoutParams p = w.getAttributes();
            p.layoutInDisplayCutoutMode = on ? android.view.WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
                    : android.view.WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_DEFAULT;
            w.setAttributes(p);
        }
        hideSystemBars();
        holdEdges();
    }

    /**
     * 게임을 여는 동안 화면 양옆을 밀어도 뒤로 가지 않고 아래 단추 줄도 나오지 않게 함 (1.75부터, 안드로이드 10 이상).
     * 보통은 한쪽에 200dp까지만 받아 주지만, 단추 줄을 숨긴 전체화면에서는 화면 높이 전체를 받아 줌.
     * 위·아래를 밀어 단추 줄이 잠깐 나온 동안은 안드로이드가 이것을 보지 않으므로 onBackPressed에서도 막음
     */
    private void holdEdges() {
        if (android.os.Build.VERSION.SDK_INT < 29) return;
        root.setSystemGestureExclusionRects(full
                ? java.util.Collections.singletonList(new android.graphics.Rect(0, 0, root.getWidth(), root.getHeight()))
                : java.util.Collections.emptyList());
    }

    /** 화면 옆을 밀어 뒤로 가는 휴대폰인지 (아래 단추로 뒤로 가는 휴대폰은 양옆에 미는 자리가 없음) */
    private boolean backBySwipe() {
        if (android.os.Build.VERSION.SDK_INT < 29) return false;
        android.view.WindowInsets in = getWindow().getDecorView().getRootWindowInsets();
        if (in == null) return false;
        android.graphics.Insets side = android.os.Build.VERSION.SDK_INT >= 30
                ? in.getInsetsIgnoringVisibility(android.view.WindowInsets.Type.systemGestures()) : in.getSystemGestureInsets();
        return side.left > 0 && side.right > 0;
    }

    /** 상태 표시줄과 아래 단추 줄을 full에 맞게 숨기거나 보임 */
    private void hideSystemBars() {
        View decor = getWindow().getDecorView();
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(!full);   // 숨기는 동안에는 구멍 옆까지 페이지가 그림
            android.view.WindowInsetsController wic = decor.getWindowInsetsController();
            if (wic == null) return;
            if (full) {
                wic.setSystemBarsBehavior(android.view.WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                wic.hide(android.view.WindowInsets.Type.systemBars());
            } else {
                wic.show(android.view.WindowInsets.Type.systemBars());
            }
        } else {
            int hide = View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION;
            int f = decor.getSystemUiVisibility();
            decor.setSystemUiVisibility(full ? f | hide : f & ~hide);
        }
    }

    /** 다른 창(업데이트 확인·알림 등)을 닫고 돌아오면 다시 숨김 */
    @Override
    public void onWindowFocusChanged(boolean has) {
        super.onWindowFocusChanged(has);
        if (has && full) hideSystemBars();
    }

    @Override
    public void onMultiWindowModeChanged(boolean on, android.content.res.Configuration c) {
        super.onMultiWindowModeChanged(on, c);
        showBanner();   // applyFull도 함께
    }

    // ==========================================
    // 웹 화면
    // ==========================================
    private boolean sameSite(Uri u) {
        return Store.origin(u.toString()).equals(Store.origin(loadedSite));
    }

    /** 그 탭이 첫 페이지(게임 탭이면 게임 목록)를 보고 있는지 */
    private boolean onFirstPage(int which) {
        String url = webs[which].getUrl();
        if (url == null) return true;
        String path = Uri.parse(url).getPath();
        return path == null || path.equals(PATHS[which]) || path.equals(PATHS[which].substring(0, PATHS[which].length() - 1));
    }

    /** 주소가 어느 탭의 페이지인지 (-1: 앱의 페이지가 아님) */
    private static int tabOf(Uri u) {
        String path = u.getPath() == null ? "" : u.getPath();
        for (int k = 0; k < PATHS.length; k++) {
            String p = PATHS[k];
            if (path.equals(p.substring(0, p.length() - 1)) || path.startsWith(p)) return k;
        }
        return -1;
    }

    /** 사이트 로그인 창(/board/)인데 로그인하면 돌아갈 곳(next)이 이 앱의 탭 페이지인지 (1.61부터) */
    private static boolean loginFor(Uri u) {
        String path = u.getPath() == null ? "" : u.getPath();
        if (!path.equals("/board/") && !path.equals("/board")) return false;
        String next;
        try {
            next = u.getQueryParameter("next");
        } catch (UnsupportedOperationException e) {
            return false;
        }
        if (next == null || !next.startsWith("/") || next.startsWith("//")) return false;
        return tabOf(Uri.parse(next)) >= 0;
    }

    private void openOutside(Uri u) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, u));
        } catch (ActivityNotFoundException e) {
            toast("열 수 있는 앱이 없어요");
        }
    }

    private class Client extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
            Uri u = req.getUrl();
            if (!sameSite(u)) {
                openOutside(u);
                return true;
            }
            int target = tabOf(u);
            if (target < 0) {
                if ((u.getPath() == null ? "" : u.getPath()).startsWith("/api/ledger/")) return false;
                // 로그인해야 여는 화면(게임 등)이 보낸 로그인 창 (/board/?next=그 화면): 그 탭 안에서 열고, 로그인하면 원래 화면으로
                if (loginFor(u)) return false;
                // 앱에서는 홈·가계부·카드·근무표·메모·인테리어·주유비·주식·노래·게임만: 같은 사이트라도 그 밖(대시보드·동영상 등)으로는 가지 않음
                toast("앱에서는 가계부·카드·근무표·메모·인테리어·주유비·주식·노래·게임만 볼 수 있어요");
                return true;
            }
            if (view == webs[target]) return false;
            if (adminTab(target) && !store.stocksTab()) {
                toast((target == TAB_SONG ? "노래" : "주식") + "는 가계부 관리자만 볼 수 있어요");
                return true;
            }
            // 다른 탭의 페이지(홈 카드, 근무표 로그인 화면의 '가계부에서 가입' 등)는 그 탭에서
            boolean inbox = target == TAB_LEDGER && "inbox".equals(u.getFragment());
            if (inbox && !loaded[TAB_LEDGER].isEmpty()) {
                webs[TAB_LEDGER].evaluateJavascript("window.appShowInbox && window.appShowInbox()", null);
            } else if (inbox || loaded[target].isEmpty() || u.getQuery() != null
                    || (target == TAB_GAME && !u.toString().equals(webs[target].getUrl()))) {   // 홈의 스도쿠 카드 → 게임 탭에 스도쿠
                load(target, u.toString());
            }
            selectTab(target);
            return true;
        }

        @Override
        public android.webkit.WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
            return shareResponse(view, req);
        }

        @Override
        public void onPageStarted(WebView view, String url, Bitmap favicon) {
            pageOrigin = Store.origin(url);
            if (view == webs[TAB_GAME]) {
                gamePage = isGame(url);
                applyFull();
            }
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            for (int k = 0; k < PATHS.length; k++) if (webs[k] == view && freshLoad[k]) { freshLoad[k] = false; view.clearHistory(); }
            if (view == web) stopRefresh();
            showBanner();
            DutyPush.sync(MainActivity.this);
            if (view == webs[TAB_LEDGER]) scrollToInbox();
            if (view == webs[TAB_DUTY]) {
                dutyLoaded = true;
                openDutyDay();
            }
            if (view == webs[TAB_MEMO]) {
                memoLoaded = true;
                openMemo();
                shareTries = 0;
                deliverShare();
            }
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
            if (!req.isForMainFrame()) return;
            // 못 연 탭은 다음에 그 탭을 볼 때 다시 엶 (앱을 켤 때 인터넷이 잠깐 끊겼던 경우 등)
            for (int k = 0; k < PATHS.length; k++) if (webs[k] == view) loaded[k] = "";
            if (view == webs[TAB_GAME]) gamePage = false;
            if (view == web) {
                stopRefresh();
                loadFailed = true;
                showBanner();
            }
        }
    }

    private class Chrome extends WebChromeClient {
        @Override
        public void onProgressChanged(WebView view, int p) {
            if (view != web) return;
            progress.setProgress(p);
            progress.setVisibility(p < 100 && !full ? View.VISIBLE : View.GONE);   // 게임에서는 화면 크기가 바뀌지 않게
        }

        /** 노래 '음정 연습'(페이지의 getUserMedia): 우리 사이트가 마이크만 달라고 할 때만 허락.
         *  앱에 마이크 권한이 없으면 먼저 물어보고, 답을 받으면 onRequestPermissionsResult(ASK_WEB_MIC)에서 이어서 */
        @Override
        public void onPermissionRequest(final android.webkit.PermissionRequest req) {
            runOnUiThread(() -> {
                String[] res = req.getResources();
                boolean micOnly = res.length > 0;
                for (String r : res) if (!android.webkit.PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) micOnly = false;
                if (!micOnly || !sameSite(req.getOrigin())) { req.deny(); return; }
                if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    req.grant(new String[]{android.webkit.PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                    return;
                }
                if (pendingWebMic != null) pendingWebMic.deny();
                pendingWebMic = req;
                requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO}, ASK_WEB_MIC);
            });
        }

        @Override
        public void onPermissionRequestCanceled(android.webkit.PermissionRequest req) {
            if (pendingWebMic == req) pendingWebMic = null;
        }

        /** 주유비의 '지금 여기'(페이지의 navigator.geolocation, 1.77부터): 우리 사이트가 물을 때만.
         *  앱에 위치 권한이 없으면 먼저 물어보고, 답을 받으면 onRequestPermissionsResult(ASK_LOCATION)에서 이어서 */
        @Override
        public void onGeolocationPermissionsShowPrompt(String origin, android.webkit.GeolocationPermissions.Callback cb) {
            if (!sameSite(Uri.parse(origin))) { cb.invoke(origin, false, false); return; }
            if (hasLocation()) { cb.invoke(origin, true, false); return; }
            answerLocation(false);
            pendingLocation = cb;
            pendingLocationOrigin = origin;
            askedLocationAt = System.currentTimeMillis();
            requestPermissions(new String[]{android.Manifest.permission.ACCESS_COARSE_LOCATION, android.Manifest.permission.ACCESS_FINE_LOCATION}, ASK_LOCATION);
        }

        @Override
        public void onGeolocationPermissionsHidePrompt() {
            pendingLocation = null;
        }

        /** 관리자 칸의 앱 파일 올리기, 가계부 사진 붙이기(사진은 PhotoPick이 JPEG로 바꿔 넘김) 등 <input type=file> */
        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> cb, FileChooserParams params) {
            if (fileCallback != null) fileCallback.onReceiveValue(null);
            fileCallback = cb;
            fileView = view;
            boolean image = PhotoPick.isImage(params.getAcceptTypes());
            try {
                startActivityForResult(image ? PhotoPick.intent(params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) : params.createIntent(),
                        image ? PICK_PHOTO : PICK_FILE);
                return true;
            } catch (ActivityNotFoundException e) {
                fileCallback = null;
                return false;
            }
        }
    }

    @Override
    protected void onActivityResult(int req, int result, Intent data) {
        if (req == PICK_FILE && fileCallback != null) {
            fileCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
            fileCallback = null;
            return;
        }
        if (req == PICK_PHOTO && fileCallback != null) {
            ValueCallback<Uri[]> cb = fileCallback;
            fileCallback = null;
            java.util.List<Uri> picked = result == RESULT_OK ? PhotoPick.uris(data) : new java.util.ArrayList<>();
            if (picked.isEmpty()) { cb.onReceiveValue(null); return; }
            // 바꾸는 동안 맨 위 진행 막대 + 안내 (1.29부터), 넘긴 뒤 페이지를 다시 그림 (앱 안 화면이 사진을 받고도 그대로이던 것)
            WebView page = fileView;
            progress.setIndeterminate(true);
            progress.setVisibility(View.VISIBLE);
            toast("사진 준비 중…");
            new Thread(() -> {
                Uri[] out = PhotoPick.withPreviews(this, picked);
                ui.post(() -> {
                    progress.setIndeterminate(false);
                    progress.setVisibility(View.GONE);
                    cb.onReceiveValue(out);
                    if (page == null) return;
                    for (long ms : new long[]{0, 300, 1000, 2500}) ui.postDelayed(() -> {
                        page.invalidate();
                        page.evaluateJavascript("window.appPhotosArrived && window.appPhotosArrived()", null);
                    }, ms);
                });
            }, "photo-pick").start();
            return;
        }
        super.onActivityResult(req, result, data);
    }

    /** 페이지들이 부르는 것 (window.LedgerApp). 가계부 주소의 페이지에서만 받음 */
    private class Bridge {
        private boolean fromLedger() {
            return !loadedSite.isEmpty() && pageOrigin.equals(Store.origin(loadedSite));
        }

        @JavascriptInterface
        public String version() {
            return Updater.ownVersionName(MainActivity.this);
        }

        /** 이 앱이 지금 이 가계부로 결제 알림을 보내고 있는지 */
        @JavascriptInterface
        public boolean connected() {
            String u = store.url();
            return fromLedger() && !u.isEmpty() && Store.origin(u).equals(pageOrigin);
        }

        /** 가계부에서 만든 연결 주소를 받음 (같은 가계부 주소의 /api/ledger/hook/…만) */
        @JavascriptInterface
        public boolean connect(String url) {
            if (!fromLedger() || url == null) return false;
            String prefix = pageOrigin + "/api/ledger/hook/";
            if (!url.toLowerCase(java.util.Locale.ROOT).startsWith(prefix) || url.length() < prefix.length() + 10) return false;
            store.setUrl(url);
            ui.post(() -> {
                showBanner();
                toast("이 앱에 연결했어요 — 이제 결제 알림이 확인 대기함으로 가요");
            });
            return true;
        }

        /** 로그인됨: 로그인 전이라 새 버전을 확인하지 못했으면 바로 다시 */
        @JavascriptInterface
        public void loggedIn() {
            if (!fromLedger()) return;
            ui.post(() -> {
                CookieManager.getInstance().flush();
                DutyPush.sync(MainActivity.this);
                if (Updater.NEED_LOGIN.equals(updateText)) {
                    updateText = "";
                    MainActivity.this.checkUpdate(true);
                }
            });
        }

        /** 근무표 페이지에서 근무·사람·근무 종류를 고쳐 저장함: 홈 화면 위젯을 새로 */
        @JavascriptInterface
        public void dutyChanged() {
            if (!fromLedger()) return;
            CookieManager.getInstance().flush();
            DutyWidgets.refreshAll(MainActivity.this);
        }

        /** 근무표 설정 > 이 휴대폰 > 처음 보일 사람: 새로 놓는 위젯에서 먼저 보임 */
        @JavascriptInterface
        public void setDutyPerson(int personId) {
            if (!fromLedger()) return;
            DutyWidgets.setDefaultPerson(MainActivity.this, personId);
        }

        /** 가계부 설정의 '휴대폰 알림 설정 열기': 알림 읽기 권한·연결 주소·무시할 알림·최근 알림 */
        @JavascriptInterface
        public void openPhoneSettings() {
            ui.post(() -> MainActivity.this.openSettings(SettingsActivity.SECTION_PHONE));
        }

        /** 홈 > 설정의 결제 알림 줄 하나 (1.13부터): access·link·ignore·apps·logs 중 그 칸만 보이는 화면 */
        @JavascriptInterface
        public void openPhoneSection(String section) {
            if (!fromLedger()) return;
            String s = SettingsActivity.ONE_SECTIONS.contains(section) ? section : SettingsActivity.SECTION_PHONE;
            ui.post(() -> MainActivity.this.openSettings(s));
        }

        /** 전체 설정의 '새 버전 확인' (결과는 updateText로 물어봄) */
        @JavascriptInterface
        public void checkUpdate() {
            if (!fromLedger()) return;
            ui.post(() -> MainActivity.this.checkUpdate(false));
        }

        @JavascriptInterface
        public String updateText() {
            return updateText;
        }

        /** 전체 설정에서 로그아웃함: 가계부·근무표 탭도 다시 읽음 */
        @JavascriptInterface
        public void loggedOut() {
            if (!fromLedger()) return;
            ui.post(() -> {
                CookieManager.getInstance().flush();
                for (int k = 0; k < PATHS.length; k++) if (k != tab && !loaded[k].isEmpty()) webs[k].reload();
            });
        }

        /** 가계부 설정 > 버린 알림의 '이런 알림 안 받기': 그 알림 글로 낱말 고르기 창 (무시할 알림 설정 화면 위에) */
        @JavascriptInterface
        public void pickIgnore(String text) {
            if (!fromLedger() || text == null || text.trim().isEmpty()) return;
            String t = text.length() > 300 ? text.substring(0, 300) : text;
            ui.post(() -> startActivity(new Intent(MainActivity.this, SettingsActivity.class)
                    .putExtra(SettingsActivity.EXTRA_SECTION, SettingsActivity.SECTION_IGNORE)
                    .putExtra(SettingsActivity.EXTRA_IGNORE_TEXT, t)));
        }

        /** 홈 > 설정의 '결제 알림 (이 휴대폰)': 알림 읽기 권한·배터리·금액 인식 알림·무시할 알림 수·연결 */
        @JavascriptInterface
        public String phoneState() {
            if (!fromLedger()) return "{}";
            try {
                android.os.PowerManager pm = getSystemService(android.os.PowerManager.class);
                return new org.json.JSONObject()
                        .put("access", SettingsActivity.hasAccess(MainActivity.this))
                        .put("battery", pm != null && pm.isIgnoringBatteryOptimizations(getPackageName()))
                        .put("alertOn", store.alertOn())
                        .put("ignores", store.ignores().size())
                        .put("connected", !store.url().isEmpty())
                        .put("dutyPush", DutyPush.available(MainActivity.this) ? store.dutyPushOn() : null)
                        .put("ledgerPush", DutyPush.available(MainActivity.this) ? store.ledgerPushOn() : null)
                        .put("memoPush", DutyPush.available(MainActivity.this) ? store.memoPushOn() : null)
                        .put("memoAlarm", store.memoOn("alarm"))
                        .put("memoNew", store.memoOn("new"))
                        .put("memoDone", store.memoOn("done"))
                        .put("notifyAllowed", Notifier.allowed(MainActivity.this))
                        .toString();
            } catch (org.json.JSONException e) {
                return "{}";
            }
        }

        /** 홈 > 설정의 '금액 인식 알림' 켜고 끄기 (켤 때 알림 권한이 없으면 앱의 결제 알림 화면으로) */
        @JavascriptInterface
        public void setAlertOn(boolean on) {
            if (!fromLedger()) return;
            store.setAlertOn(on);
            if (on && !Notifier.allowed(MainActivity.this)) ui.post(() -> MainActivity.this.openSettings(SettingsActivity.SECTION_PHONE));        }

        /** 홈 > 설정의 '근무표 변경 알림' 켜고 끄기 (끄면 서버에서 이 휴대폰 토큰을 지움, 켤 때 알림 권한이 없으면 물음) */
        @JavascriptInterface
        public void setDutyPushOn(boolean on) {
            if (!fromLedger() || on == store.dutyPushOn()) return;
            store.setDutyPushOn(on);
            pushChanged(on);
        }

        /** 홈 > 설정의 '가계부 변경 알림' 켜고 끄기 (1.14부터) */
        @JavascriptInterface
        public void setLedgerPushOn(boolean on) {
            if (!fromLedger() || on == store.ledgerPushOn()) return;
            store.setLedgerPushOn(on);
            pushChanged(on);
        }

        /** 메모 설정의 알림 켜고 끄기 (1.37부터): type alarm·new·done */
        @JavascriptInterface
        public void setMemoPushOn(String type, boolean on) {
            if (!fromLedger() || type == null || !type.matches("alarm|new|done") || on == store.memoOn(type)) return;
            store.setMemoOn(type, on);
            pushChanged(on);
        }

        /** 알림바에 고정한 메모 id들 (1.38부터): JSON 배열 */
        @JavascriptInterface
        public String barPinned() {
            if (!fromLedger()) return "[]";
            return new org.json.JSONArray(BarMemos.ids(MainActivity.this)).toString();
        }

        /** 1.48부터 알림바 고정이 모두에게 (서버의 bar를 따름): 페이지가 이것으로 알아봄 */
        @JavascriptInterface
        public boolean barShared() {
            return true;
        }

        /** 페이지가 서버에 알림바 고정·내리기를 보낸 뒤: 바로 띄우거나 내리고 서버에서 새로 읽음. 고정할 때 알림 권한이 없으면 물음 */
        @JavascriptInterface
        public void setBarPin(int id, boolean on, String title, String body) {
            if (!fromLedger() || id <= 0) return;
            BarMemos.pin(MainActivity.this, id, on, title, body);
            if (on) {
                if (!Notifier.allowed(MainActivity.this)) ui.post(() -> {
                    if (android.os.Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 3);
                    else startActivity(new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, getPackageName()));
                });
            }
        }

        /** 메모 화면이 메모를 바꿈(체크·고치기·끝냄·지우기): 고정 메모 내용을 서버에서 새로 */
        @JavascriptInterface
        public void refreshBar() {
            if (!fromLedger()) return;
            BarMemos.refresh(MainActivity.this);
        }

        /** 안 읽은 메모 수 (메모·홈 페이지가 알려 줌): 메모 탭의 빨간 수 */
        /** 홈 페이지: 가계부 관리자로 로그인했으면 위쪽 '주식' 탭을 보임 (1.40부터) */
        @JavascriptInterface
        public void setStocksTab(boolean on) {
            if (!fromLedger()) return;
            ui.post(() -> showStocksTab(on));
        }

        /** 위쪽 탭 편집 화면을 엶 (1.58부터, 홈 › 설정). 1.54~1.57의 cardTab·setCardTab(카드 탭 보이기)은 없앰 */
        @JavascriptInterface
        public void editTabs() {
            if (!fromLedger()) return;
            ui.post(MainActivity.this::editTabs);
        }

        // ---- 노래 녹음 (1.42부터, 노래 탭)
        /** {recording, paused, elapsed, amp, songs, error, uploads, free, bytesPerHour} */
        @JavascriptInterface
        public String karaokeState() {
            if (!fromLedger()) return "{}";
            try {
                return KaraokeRecorder.state().put("uploads", KaraokeUpload.uploads(MainActivity.this))
                        .put("free", KaraokeUpload.dir(MainActivity.this).getUsableSpace())
                        .put("bytesPerHour", KaraokeRecorder.BYTES_PER_HOUR).toString();
            } catch (org.json.JSONException e) {
                return "{}";
            }
        }

        /** 녹음 시작: "ok" 시작함 · "perm" 권한을 묻는 중 (허락하면 시작) */
        @JavascriptInterface
        public String karaokeStart() {
            if (!fromLedger() || !store.stocksTab()) return "관리자만 녹음할 수 있어요";
            boolean perm = checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == android.content.pm.PackageManager.PERMISSION_GRANTED;
            ui.post(MainActivity.this::startKaraoke);
            return perm ? "ok" : "perm";
        }

        // ---- 노래 음정 연습 마이크 (1.66부터, PracticeMic: 웹뷰 마이크는 블루투스 이어폰을 통화 연결로 바꿔 소리가 먹먹했음)
        /** 마이크를 켬: "ok" 켜짐 · "perm" 권한을 묻는 중 (practiceRead로 결과를 봄) · "later" 앱이 뒤에 있음 · 그 밖은 못 켠 까닭 */
        @JavascriptInterface
        public String practiceStart() {
            if (!fromLedger()) return "마이크를 켜지 못했어요";
            if (!inFront) return "later";   // 앱이 뒤에 있음: 돌아오면 페이지가 다시
            if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                PracticeMic.fail("");
                ui.post(() -> requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO}, ASK_PRACTICE_MIC));
                return "perm";
            }
            return PracticeMic.start(MainActivity.this) ? "ok" : PracticeMic.error();
        }

        /** {on, error, notes: 지난번 뒤로 0.05초마다 계산한 음(MIDI, 음 없음은 null)} */
        @JavascriptInterface
        public String practiceRead() {
            return fromLedger() ? PracticeMic.read() : "{}";
        }

        /** 녹음 음정 그래프를 보는 동안 화면을 켜 둠 (1.67부터) */
        @JavascriptInterface
        public void keepScreenOn(boolean on) {
            if (!fromLedger()) return;
            ui.post(() -> {
                songAwake = on;
                applyAwake();
            });
        }

        @JavascriptInterface
        public void practiceStop() {
            PracticeMic.stop();
        }

        @JavascriptInterface
        public void karaokeNext() {
            if (fromLedger()) KaraokeRecorder.next();
        }

        /** 아직 안 끝났어요 (1.71부터): 곡 사이로 본 것을 되돌림 */
        @JavascriptInterface
        public void karaokeNotYet() {
            if (fromLedger()) KaraokeRecorder.notYet();
        }

        /** 오래 조용해서 녹음을 끝내려던 것을 미룸 (1.71부터) */
        @JavascriptInterface
        public void karaokeKeep() {
            if (fromLedger()) KaraokeRecorder.keep();
        }

        @JavascriptInterface
        public void karaokePause(boolean on) {
            if (fromLedger()) KaraokeRecorder.pause(on);
        }

        @JavascriptInterface
        public void karaokeTitle(int index, String title) {
            if (fromLedger()) KaraokeRecorder.setTitle(index, title);
        }

        @JavascriptInterface
        public void karaokeStop() {
            if (fromLedger()) KaraokeRecorder.stop(MainActivity.this);
        }

        /** 노래 재생 상태 (1.43부터): {playing, title, artist, position, duration} → 알림바·잠금 화면 컨트롤러. null이면 끝 */
        @JavascriptInterface
        public void karaokeMedia(String json) {
            if (!fromLedger()) return;
            if (json == null || json.isEmpty() || "null".equals(json)) {
                KaraokePlayer.stop(MainActivity.this);
                return;
            }
            try {
                KaraokePlayer.update(MainActivity.this, new org.json.JSONObject(json));
            } catch (org.json.JSONException ignored) {
            }
        }

        /** 지금 올리기 (못 올린 녹음 다시) */
        @JavascriptInterface
        public void karaokeUploadNow() {
            if (!fromLedger()) return;
            CookieManager.getInstance().flush();
            KaraokeUpload.schedule(MainActivity.this);
        }

        /** 사진 원본 받기 (1.51부터, 크게 보기의 ⬇): 같은 가계부 주소의 사진만 */
        @JavascriptInterface
        public void download(String url) {
            if (!fromLedger() || !photoUrl(url)) return;
            ui.post(() -> savePhoto(url));
        }

        /** 곡 공유: 같은 가계부 주소의 열쇠 주소(/api/ledger/karaoke-dl/…)만 */
        @JavascriptInterface
        public void karaokeShare(String url, String name) {
            if (!fromLedger() || url == null || !url.startsWith(pageOrigin + "/api/ledger/karaoke-dl/")) return;
            ui.post(() -> {
                toast("곡을 받는 중이에요…");
                shareSong(url, name == null || name.trim().isEmpty() ? "곡.m4a" : name.trim());
            });
        }

        /** 글과 주소를 다른 앱으로 보내기: 게임을 외부인에게 공유 (1.74부터, 페이지는 game-share.js) */
        @JavascriptInterface
        public void share(String title, String text) {
            if (!fromLedger() || text == null || text.trim().isEmpty() || text.length() > 1000) return;
            ui.post(() -> {
                Intent send = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text);
                if (title != null && !title.isEmpty()) send.putExtra(Intent.EXTRA_SUBJECT, title);
                try {
                    startActivity(Intent.createChooser(send, "공유하기"));
                } catch (ActivityNotFoundException e) {
                    toast("공유할 앱이 없어요");
                }
            });
        }

        @JavascriptInterface
        public void setMemoBadge(int n) {
            if (!fromLedger()) return;
            ui.post(() -> {
                memoUnread = n;
                showMemoBadge();
            });
        }

        /** 화면 모드 (1.70부터): auto·light·dark. 페이지가 처음 그려지기 전에 물어보므로 주소를 따지지 않음 (감출 것이 아님) */
        @JavascriptInterface
        public String theme() {
            return store.theme();
        }

        /** 휴대폰이 어두운 모드인지 (웹뷰의 prefers-color-scheme는 앱이 켜질 때의 테마를 따라가 틀릴 수 있음) */
        @JavascriptInterface
        public boolean systemDark() {
            return Look.systemDark(MainActivity.this);
        }

        /** 홈 설정의 '화면': 고르면 위쪽 탭 줄과 모든 탭의 페이지가 바로 바뀜 */
        @JavascriptInterface
        public void setTheme(String t) {
            if (!fromLedger() || t == null || !t.matches("auto|light|dark")) return;
            store.setTheme(t);
            ui.post(MainActivity.this::applyLook);
        }

        /** 켜거나 끈 것을 서버에 알리고, 켰는데 알림 권한이 없으면 물음 */
        private void pushChanged(boolean on) {
            DutyPush.changed(MainActivity.this);
            if (on && !Notifier.allowed(MainActivity.this)) ui.post(() -> {
                if (android.os.Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 3);
                else startActivity(new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, getPackageName()));
            });
        }

        /** 근무표 설정 > 구글 캘린더 (1.16부터): {on, allowed, calendars:[{id, name, account, color, shown}]} */
        @JavascriptInterface
        public String calendarState() {
            if (!fromLedger()) return "{}";
            try {
                return new org.json.JSONObject().put("on", store.calendarOn())
                        .put("allowed", PhoneCalendar.allowed(MainActivity.this))
                        .put("write", PhoneCalendar.canWrite(MainActivity.this))
                        .put("last", store.lastCalendar())
                        .put("calendars", PhoneCalendar.calendars(MainActivity.this, store.calendarHidden())).toString();
            } catch (org.json.JSONException e) {
                return "{}";
            }
        }

        /** 캘린더 일정 보이기 켜고 끄기 (켤 때 권한이 없으면 물음) */
        @JavascriptInterface
        public void setCalendarOn(boolean on) {
            if (!fromLedger()) return;
            store.setCalendarOn(on);
            ui.post(() -> {
                if (on && !PhoneCalendar.allowed(MainActivity.this)) MainActivity.this.askCalendar();
                else calendarChanged();
            });
        }

        /** 권한이 꺼져 있을 때 '허용하기' */
        @JavascriptInterface
        public void askCalendar() {
            if (!fromLedger()) return;
            ui.post(MainActivity.this::askCalendar);
        }

        /** 캘린더 하나 보이기·숨기기 */
        @JavascriptInterface
        public void setCalendarShown(String id, boolean shown) {
            if (!fromLedger() || id == null) return;
            store.setCalendarShown(id, shown);
        }

        /** from~to(yyyy-MM-dd) 일정 (PhoneCalendar.events). 꺼져 있거나 권한이 없으면 "null" */
        @JavascriptInterface
        public String calendarEvents(String from, String to) {
            if (!fromLedger() || !store.calendarOn() || !PhoneCalendar.allowed(MainActivity.this)) return "null";
            try {
                return PhoneCalendar.events(MainActivity.this, from, to, store.calendarHidden()).toString();
            } catch (org.json.JSONException e) {
                return "null";
            }
        }

        // ---- 근무표에서 일정 넣기·고치기·지우기 (1.44부터, PhoneCalendar.save·delete)
        /** json: {id?, calId, title, allDay, day, endDay, start, end, location, desc} → {ok, id} · {error:"perm"} · {error} */
        @JavascriptInterface
        public String calendarSave(String json) {
            if (!fromLedger()) return "{\"error\":\"처리하지 못했어요\"}";
            try {
                return PhoneCalendar.save(MainActivity.this, new org.json.JSONObject(json));
            } catch (org.json.JSONException e) {
                return "{\"error\":\"처리하지 못했어요\"}";
            }
        }

        @JavascriptInterface
        public String calendarDelete(String id) {
            if (!fromLedger()) return "{\"error\":\"처리하지 못했어요\"}";
            try {
                return PhoneCalendar.delete(MainActivity.this, Long.parseLong(id));
            } catch (NumberFormatException e) {
                return "{\"error\":\"처리하지 못했어요\"}";
            }
        }

        /** 쓰기 권한 묻기 (허락·거절 뒤 appCalendarChanged) */
        @JavascriptInterface
        public void askCalendarWrite() {
            if (!fromLedger()) return;
            ui.post(MainActivity.this::askCalendarWrite);
        }

        /** 캘린더 앱에서 그 일정 열기 (반복 일정·읽기 전용 일정). begin: 그날 반복의 시작 시각(ms) */
        @JavascriptInterface
        public void calendarOpen(String id, String begin) {
            if (!fromLedger()) return;
            ui.post(() -> {
                try {
                    Intent i = new Intent(Intent.ACTION_VIEW, android.content.ContentUris.withAppendedId(
                            android.provider.CalendarContract.Events.CONTENT_URI, Long.parseLong(id)));
                    try {
                        long b = Long.parseLong(begin);
                        if (b > 0) i.putExtra(android.provider.CalendarContract.EXTRA_EVENT_BEGIN_TIME, b);
                    } catch (NumberFormatException ignored) {
                    }
                    startActivity(i);
                } catch (ActivityNotFoundException | NumberFormatException e) {
                    toast("일정을 열 캘린더 앱이 없어요");
                }
            });
        }

        @JavascriptInterface
        public void openSettings() {
            ui.post(() -> MainActivity.this.openSettings(SettingsActivity.SECTION_PHONE));
        }
    }

    // ==========================================
    // 도우미
    // ==========================================
    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_LONG).show();
    }
}
