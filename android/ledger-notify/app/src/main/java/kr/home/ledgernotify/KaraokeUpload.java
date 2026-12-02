package kr.home.ledgernotify;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.locks.ReentrantLock;

/**
 * 노래 녹음 올리기 (1.42부터): 끝난 녹음(곁 파일 state=done)을 NAS로 조각조각 올림. 다 올라가면 휴대폰의 파일은 지움.
 * - 평소에는 Wi-Fi(데이터 요금이 없는 연결)일 때만, 노래 탭의 '지금 올리기'는 어떤 연결이든
 * - 서버(karaoke.py): begin → 받은 바이트 수부터 2MB씩 /api/ledger/karaoke-upload?client=&offset= → finish(크기·길이·곡 경계)
 *   끊기면 다음에 서버가 받은 곳부터 (자리가 틀리면 서버가 409와 받은 수)
 * - 로그인은 앱 안 화면의 가계부 쿠키 (관리자만 받음)
 * - 녹음 중 앱이 죽어 state=recording으로 남은 녹음은 녹음이 없을 때 done으로 (길이는 파일 크기로 어림)
 */
public class KaraokeUpload extends JobService {
    private static final int JOB_WIFI = 7102, JOB_NOW = 7103;
    private static final int CHUNK = 2 * 1024 * 1024;
    private static final ReentrantLock RUN = new ReentrantLock();
    /** 올리는 중인 녹음의 보낸 바이트 (페이지 진행 표시) */
    private static final Map<String, Long> SENT = new ConcurrentHashMap<>();
    private static volatile String uploading = "";

    static File dir(Context c) {
        File d = new File(c.getFilesDir(), "karaoke");
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }

    // ==========================================
    // 곁 파일 (.json)
    // ==========================================
    static JSONObject readMeta(File f) {
        if (f == null || !f.isFile()) return null;
        try (InputStream in = new FileInputStream(f)) {
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            byte[] b = new byte[4096];
            int n;
            while ((n = in.read(b)) > 0) buf.write(b, 0, n);
            return new JSONObject(buf.toString(StandardCharsets.UTF_8.name()));
        } catch (Exception e) {
            return null;
        }
    }

    static void writeMeta(File f, JSONObject o) {
        File tmp = new File(f.getPath() + ".tmp");
        try (OutputStream out = new FileOutputStream(tmp)) {
            out.write(o.toString().getBytes(StandardCharsets.UTF_8));
        } catch (Exception e) {
            return;
        }
        //noinspection ResultOfMethodCallIgnored
        tmp.renameTo(f);
    }

    /** 아직 안 올라간 녹음들 (지금 녹음 중인 것은 빼고, 최근부터) */
    static List<JSONObject> pending(Context c) {
        List<JSONObject> out = new ArrayList<>();
        File[] files = dir(c).listFiles((d, name) -> name.endsWith(".json"));
        if (files == null) return out;
        boolean recording = KaraokeRecorder.isRecording();
        for (File f : files) {
            JSONObject m = readMeta(f);
            if (m == null) continue;
            File audio = new File(dir(c), m.optString("client") + ".aac");
            if (!audio.isFile()) {
                //noinspection ResultOfMethodCallIgnored
                f.delete();
                continue;
            }
            try {
                if ("recording".equals(m.optString("state"))) {
                    if (recording) continue;
                    // 녹음 중 앱이 죽음: 그때까지 쓴 것으로 끝냄 (128kbps → 길이 어림)
                    m.put("state", "done").put("duration", Math.max(m.optDouble("duration", 0), audio.length() * 8.0 / KaraokeRecorder.BITRATE));
                    writeMeta(f, m);
                }
                m.put("size", audio.length());
                out.add(m);
            } catch (Exception ignored) {
            }
        }
        out.sort((a, b) -> b.optString("started_at").compareTo(a.optString("started_at")));
        return out;
    }

    /** 페이지에 보일 올리기 목록 [{client, started_at, title, size, sent, duration, songs, state: wait|up|error, error, unmetered}] */
    static JSONArray uploads(Context c) {
        JSONArray a = new JSONArray();
        boolean unmetered = unmetered(c);
        for (JSONObject m : pending(c)) {
            try {
                String client = m.optString("client");
                JSONArray songs = m.optJSONArray("songs");
                Long sent = SENT.get(client);
                a.put(new JSONObject().put("client", client).put("started_at", m.optString("started_at")).put("title", m.optString("title"))
                        .put("size", m.optLong("size")).put("sent", sent != null ? sent : m.optLong("sent", 0))
                        .put("duration", m.optDouble("duration", 0)).put("songs", songs == null ? 0 : songs.length())
                        .put("state", client.equals(uploading) ? "up" : m.optString("error").isEmpty() ? "wait" : "error")
                        .put("error", m.optString("error")).put("unmetered", unmetered));
            } catch (Exception ignored) {
            }
        }
        return a;
    }

    private static boolean unmetered(Context c) {
        ConnectivityManager cm = c.getSystemService(ConnectivityManager.class);
        if (cm == null) return false;
        NetworkCapabilities nc = cm.getNetworkCapabilities(cm.getActiveNetwork());
        return nc != null && nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED);
    }

    // ==========================================
    // 일정
    // ==========================================
    /** now=false: Wi-Fi일 때, now=true: 어떤 연결이든 바로 */
    static void schedule(Context c, boolean now) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        if (js == null) return;
        js.schedule(new JobInfo.Builder(now ? JOB_NOW : JOB_WIFI, new ComponentName(c, KaraokeUpload.class))
                .setRequiredNetworkType(now ? JobInfo.NETWORK_TYPE_ANY : JobInfo.NETWORK_TYPE_UNMETERED)
                .setBackoffCriteria(60_000, JobInfo.BACKOFF_POLICY_EXPONENTIAL)
                .setPersisted(true)
                .build());
    }

    @Override
    public boolean onStartJob(JobParameters params) {
        new Thread(() -> jobFinished(params, !run(this)), "karaoke-upload").start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return true;   // 연결이 끊김 등: 다음에 받은 곳부터
    }

    /** 남은 녹음을 모두 올림. 다 올렸거나 올릴 것이 없으면 true */
    static boolean run(Context c) {
        if (!RUN.tryLock()) return true;   // 다른 작업이 올리는 중
        try {
            for (JSONObject m : pending(c)) {
                if (!upload(c, m)) return false;
            }
            return true;
        } finally {
            uploading = "";
            RUN.unlock();
        }
    }

    private static boolean upload(Context c, JSONObject m) {
        String client = m.optString("client");
        File audio = new File(dir(c), client + ".aac"), meta = new File(dir(c), client + ".json");
        String origin = Store.origin(new Store(c).site());
        String cookie = DutyWidgets.cookie(c);
        if (origin.isEmpty() || cookie == null) return fail(meta, "로그인이 필요해요 · 노래 탭을 한 번 열어 주세요");
        uploading = client;
        try {
            long size = audio.length();
            JSONObject r = post(origin + "/api/ledger/karaoke", cookie, new JSONObject().put("action", "begin").put("client", client)
                    .put("started_at", m.optString("started_at")).put("title", m.optString("title")));
            long received = r.optLong("received", 0);
            SENT.put(client, received);
            try (FileInputStream in = new FileInputStream(audio)) {
                byte[] buf = new byte[CHUNK];
                long pos = 0;
                while (received < size) {
                    if (pos != received) {
                        in.getChannel().position(received);
                        pos = received;
                    }
                    int n = 0, want = (int) Math.min(CHUNK, size - received);
                    while (n < want) {
                        int k = in.read(buf, n, want - n);
                        if (k < 0) break;
                        n += k;
                    }
                    if (n <= 0) break;
                    pos += n;
                    received = chunk(origin, cookie, client, received, buf, n);
                    SENT.put(client, received);
                }
            }
            JSONArray songs = m.optJSONArray("songs");
            post(origin + "/api/ledger/karaoke", cookie, new JSONObject().put("action", "finish").put("client", client).put("size", size)
                    .put("duration", m.optDouble("duration", 0)).put("songs", songs == null ? new JSONArray() : songs).put("title", m.optString("title")));
            //noinspection ResultOfMethodCallIgnored
            audio.delete();
            //noinspection ResultOfMethodCallIgnored
            meta.delete();
            SENT.remove(client);
            return true;
        } catch (Exception e) {
            String msg = e.getMessage() == null ? "" : e.getMessage();
            try {
                m.put("sent", SENT.containsKey(client) ? SENT.get(client) : 0);
            } catch (Exception ignored) {
            }
            return fail(meta, msg.startsWith("!") ? msg.substring(1) : "연결이 끊겨 다음에 이어서 올려요");
        }
    }

    private static boolean fail(File meta, String why) {
        JSONObject o = readMeta(meta);
        if (o != null) {
            try {
                writeMeta(meta, o.put("error", why));
            } catch (Exception ignored) {
            }
        }
        return false;
    }

    /** 조각 하나: 서버가 받은 바이트 수 (자리가 틀렸으면 409로 서버가 받은 수) */
    private static long chunk(String origin, String cookie, String client, long offset, byte[] data, int n) throws Exception {
        HttpURLConnection con = (HttpURLConnection) new URL(origin + "/api/ledger/karaoke-upload?client=" + URLEncoder.encode(client, "UTF-8")
                + "&offset=" + offset).openConnection();
        try {
            con.setConnectTimeout(10000);
            con.setReadTimeout(60000);
            con.setDoOutput(true);
            con.setRequestMethod("POST");
            con.setFixedLengthStreamingMode(n);
            con.setRequestProperty("Content-Type", "application/octet-stream");
            con.setRequestProperty("Cookie", cookie);
            try (OutputStream out = con.getOutputStream()) {
                out.write(data, 0, n);
            }
            int code = con.getResponseCode();
            JSONObject r = body(con, code);
            if (code == 200 || code == 409) return r.getLong("received");
            throw new Exception(code == 401 ? "!로그인이 필요해요 · 노래 탭을 한 번 열어 주세요" : code == 403 ? "!관리자만 올릴 수 있어요"
                    : "!" + r.optString("message", "올리지 못했어요 (" + code + ")").replaceFirst("^❌\\s*", ""));
        } finally {
            con.disconnect();
        }
    }

    private static JSONObject post(String url, String cookie, JSONObject body) throws Exception {
        HttpURLConnection con = (HttpURLConnection) new URL(url).openConnection();
        try {
            byte[] data = body.toString().getBytes(StandardCharsets.UTF_8);
            con.setConnectTimeout(10000);
            con.setReadTimeout(30000);
            con.setDoOutput(true);
            con.setRequestMethod("POST");
            con.setFixedLengthStreamingMode(data.length);
            con.setRequestProperty("Content-Type", "application/json");
            con.setRequestProperty("Cookie", cookie);
            try (OutputStream out = con.getOutputStream()) {
                out.write(data);
            }
            int code = con.getResponseCode();
            JSONObject r = body(con, code);
            if (code == 200) return r;
            throw new Exception(code == 401 ? "!로그인이 필요해요 · 노래 탭을 한 번 열어 주세요" : code == 403 ? "!관리자만 올릴 수 있어요"
                    : "!" + r.optString("message", "올리지 못했어요 (" + code + ")").replaceFirst("^❌\\s*", ""));
        } finally {
            con.disconnect();
        }
    }

    private static JSONObject body(HttpURLConnection con, int code) {
        try (InputStream in = code >= 400 ? con.getErrorStream() : con.getInputStream()) {
            if (in == null) return new JSONObject();
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            byte[] b = new byte[4096];
            int n;
            while ((n = in.read(b)) > 0) buf.write(b, 0, n);
            return new JSONObject(buf.toString(StandardCharsets.UTF_8.name()));
        } catch (Exception e) {
            return new JSONObject();
        }
    }
}
