package kr.home.ledgernotify;

import android.content.Context;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.Process;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * 녹음하면서 제목 넣기 (1.71부터, KaraokeRecorder가 씀): 전에 부른 곡들의 음정 줄을 서버(/api/ledger/karaoke/refs)에서 받아
 * 지금 부르는 곡과 견줌(SongMatch). 받은 것은 휴대폰에 두고, 연결이 없으면(지하 노래방) 지난번에 받은 것으로.
 * 계산은 우선순위가 낮은 따로 스레드에서 (녹음을 방해하지 않게). 소리는 어디로도 보내지 않음
 */
final class SongNames {
    interface Found { void title(int song, String title); }

    private final HandlerThread thread = new HandlerThread("song-names", Process.THREAD_PRIORITY_BACKGROUND);
    private final Handler work;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Found found;
    private SongMatch match;        // work 스레드에서만
    private int song = -1, tries;   //   〃
    private volatile boolean busy;
    private volatile int heard = -1;     // 충분히 견줬지만 같은 곡을 못 찾은 곡
    private volatile boolean ready;      // 견줄 곡이 있음

    SongNames(Context c, Found found) {
        this.found = found;
        thread.start();
        work = new Handler(thread.getLooper());
        Context app = c.getApplicationContext();
        String cookie = DutyWidgets.cookie(app), origin = Store.origin(new Store(app).site());
        work.post(() -> {
            try {
                load(app, origin, cookie);
            } catch (Throwable ignored) {
                // 제목은 끝난 뒤 서버가 맞힘 (녹음에는 아무 일 없게)
            }
        });
    }

    void close() {
        thread.quitSafely();
    }

    /** 화면에: "look" 무슨 곡인지 알아보는 중 · "new" 전에 부른 곡이 아님 · "none" 견줄 곡이 없음 (연결 없이 처음 등) */
    String status(int index) {
        return !ready ? "none" : heard == index ? "new" : "look";
    }

    /** song번째 곡의 시작부터 지금까지의 음정 (음 × 10, 0.05초마다). 견줄 때가 됐으면 견줌 */
    void check(int index, short[] pitch) {
        if (busy) return;
        busy = true;
        work.post(() -> {
            try {
                if (index != song) {
                    song = index;
                    tries = 0;
                }
                if (match == null || match.size() == 0) return;
                byte[] q = SongMatch.slim(pitch);
                if (!SongMatch.ready(q, tries)) return;
                // 늦게 부르기 시작했어도(연결이 늦음 등) 지금 들은 만큼에 맞는 차례로
                while (SongMatch.ready(q, tries + 1)) tries++;
                String title = match.find(q, tries++);
                if (title != null) {
                    tries = SongMatch.AT.length;
                    ui.post(() -> found.title(index, title));
                } else if (tries >= 2) {
                    heard = index;
                }
            } catch (Throwable ignored) {
                // 제목은 끝난 뒤 서버가 다시 맞힘
            } finally {
                busy = false;
            }
        });
    }

    // ==========================================
    // 견줄 곡
    // ==========================================
    private static File cache(Context c) {
        return new File(c.getFilesDir(), "karaoke_refs.json");
    }

    private void use(SongMatch m) {
        match = m;
        ready = m != null && m.size() > 0;
    }

    private void load(Context c, String origin, String cookie) {
        File f = cache(c);
        use(parse(KaraokeUpload.readMeta(f)));   // 지난번에 받은 것부터
        if (origin.isEmpty() || cookie == null) return;
        HttpURLConnection con = null;
        try {
            con = (HttpURLConnection) new URL(origin + "/api/ledger/karaoke/refs").openConnection();
            con.setConnectTimeout(10000);
            con.setReadTimeout(60000);
            con.setRequestProperty("Cookie", cookie);
            int code = con.getResponseCode();
            if (code == 401 || code == 403) {   // 다른 사람으로 로그인함 등
                //noinspection ResultOfMethodCallIgnored
                f.delete();
                use(null);
                return;
            }
            if (code != 200) return;
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            try (InputStream in = con.getInputStream()) {
                byte[] b = new byte[16384];
                int n;
                while ((n = in.read(b)) > 0) buf.write(b, 0, n);
            }
            JSONObject o = new JSONObject(buf.toString(StandardCharsets.UTF_8.name()));
            SongMatch m = parse(o);
            if (m == null) return;
            use(m);
            KaraokeUpload.writeMeta(f, o);
        } catch (Exception ignored) {
            // 연결 없음: 지난번 것으로
        } finally {
            if (con != null) con.disconnect();
        }
    }

    /** 서버 답 {step, lo, per, songs: [{t, v: base64}]} (칸 크기가 앱과 다르면 null) */
    private static SongMatch parse(JSONObject o) {
        if (o == null || o.optDouble("step") != 0.25 || o.optDouble("lo") != 36 || o.optInt("per") != 5) return null;
        JSONArray a = o.optJSONArray("songs");
        SongMatch m = new SongMatch();
        for (int i = 0; a != null && i < a.length(); i++) {
            JSONObject s = a.optJSONObject(i);
            String t = s == null ? "" : s.optString("t");
            if (!t.isEmpty()) m.add(t, android.util.Base64.decode(s.optString("v"), android.util.Base64.DEFAULT));
        }
        return m;
    }
}
