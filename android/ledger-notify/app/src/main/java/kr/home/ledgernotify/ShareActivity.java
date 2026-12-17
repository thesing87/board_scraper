package kr.home.ledgernotify;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.Parcelable;
import android.provider.OpenableColumns;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;

/**
 * 휴대폰의 '공유하기' → YeYe홈 메모 (1.57부터). 글·링크·사진(여러 장)을 받아 앱의 메모 탭에서 새 메모 작성 창을 미리 채워 엶.
 * 저장은 작성 창에서 사람이 (받는 사람·알림을 고른 뒤). 이 화면은 보이지 않고 바로 닫힘.
 * 공유한 앱이 준 사진 읽기 권한은 이 화면에만 잠깐 있어서, 사진은 여기서 캐시의 share_in 폴더로 복사하고
 * 미리보기('….yeyeview.jpg', PhotoPick과 같음)도 만들어 둠. 메모 화면은 그 파일을 /__yeye_share/로 받아 감 (MainActivity)
 */
public class ShareActivity extends Activity {
    static final String DIR = "share_in";
    static final String EXTRA_SHARE = "share_memo", EXTRA_TEXT = "share_text", EXTRA_FILES = "share_files", EXTRA_MORE = "share_more";
    static final int PHOTO_MAX = 4;   // 메모 한 개에 붙일 수 있는 사진 (memo.js PHOTO_MAX)
    static final int TEXT_MAX = 2000; // 메모 내용 (memo.html sh-body maxlength)

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Intent in = getIntent();
        String action = in.getAction();
        if (!Intent.ACTION_SEND.equals(action) && !Intent.ACTION_SEND_MULTIPLE.equals(action)) { finish(); return; }
        String text = textOf(in);
        List<Uri> photos = photosOf(in);
        if (text.isEmpty() && photos.isEmpty()) {
            Toast.makeText(this, "메모로 넣을 글이나 사진이 없어요", Toast.LENGTH_SHORT).show();
            finish();
            return;
        }
        if (photos.isEmpty()) { open(text, new JSONArray(), 0); return; }
        Toast.makeText(this, "사진 준비 중…", Toast.LENGTH_SHORT).show();
        int more = Math.max(0, photos.size() - PHOTO_MAX);
        List<Uri> take = photos.subList(0, Math.min(PHOTO_MAX, photos.size()));
        new Thread(() -> {
            JSONArray files = copy(take);
            runOnUiThread(() -> open(text, files, more));
        }, "share-in").start();
    }

    private void open(String text, JSONArray files, int more) {
        if (text.isEmpty() && files.length() == 0) {
            Toast.makeText(this, "사진을 열 수 없어요", Toast.LENGTH_SHORT).show();
        } else {
            startActivity(new Intent(this, MainActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP)
                    .putExtra(EXTRA_SHARE, true).putExtra(EXTRA_TEXT, text)
                    .putExtra(EXTRA_FILES, files.toString()).putExtra(EXTRA_MORE, more));
        }
        finish();
    }

    /** 글: 웹페이지 공유처럼 제목(EXTRA_SUBJECT)이 따로 오면 첫 줄에 */
    private static String textOf(Intent in) {
        CharSequence t = in.getCharSequenceExtra(Intent.EXTRA_TEXT);
        CharSequence s = in.getCharSequenceExtra(Intent.EXTRA_SUBJECT);
        String text = t == null ? "" : t.toString().trim();
        String subject = s == null ? "" : s.toString().trim();
        if (!subject.isEmpty() && !text.contains(subject)) text = text.isEmpty() ? subject : subject + "\n" + text;
        return text.length() > TEXT_MAX ? text.substring(0, TEXT_MAX) : text;
    }

    /** 사진 주소들 (EXTRA_STREAM 한 장·여러 장, 또는 ClipData). 사진이 아닌 파일은 뺌 */
    private List<Uri> photosOf(Intent in) {
        List<Uri> all = new ArrayList<>();
        if (Intent.ACTION_SEND_MULTIPLE.equals(in.getAction())) {
            ArrayList<Parcelable> list = in.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (list != null) for (Parcelable p : list) if (p instanceof Uri && !all.contains(p)) all.add((Uri) p);
        } else {
            Parcelable p = in.getParcelableExtra(Intent.EXTRA_STREAM);
            if (p instanceof Uri) all.add((Uri) p);
        }
        ClipData clip = in.getClipData();
        if (all.isEmpty() && clip != null) for (int k = 0; k < clip.getItemCount(); k++) {
            Uri u = clip.getItemAt(k).getUri();
            if (u != null && !all.contains(u)) all.add(u);
        }
        List<Uri> out = new ArrayList<>();
        for (Uri u : all) {
            if (!"content".equals(u.getScheme())) continue;   // 다른 앱이 file://로 이 앱의 파일을 가리키지 못하게
            String type = typeOf(u, in.getType());
            if (type.startsWith("image/")) out.add(u);
        }
        return out;
    }

    private String typeOf(Uri u, String fallback) {
        String t = null;
        try { t = getContentResolver().getType(u); } catch (Exception ignored) { }
        if (t == null || t.isEmpty() || t.endsWith("/*")) t = fallback != null && fallback.startsWith("image/") && !fallback.endsWith("/*") ? fallback : null;
        if (t == null) t = "image/jpeg";
        return t.toLowerCase(java.util.Locale.ROOT);
    }

    private String nameOf(Uri u) {
        try (Cursor c = getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst() && !c.isNull(0)) {
                String n = c.getString(0).trim();
                if (!n.isEmpty()) return n.length() > 120 ? n.substring(n.length() - 120) : n;
            }
        } catch (Exception ignored) { }
        return "photo.jpg";
    }

    /** 사진마다 원본 복사본, 그 뒤에 미리보기(만들 수 있으면). [{f: 파일 이름, n: 원래 이름, t: 형식}] */
    private JSONArray copy(List<Uri> photos) {
        File dir = new File(getCacheDir(), DIR);
        if (!dir.isDirectory()) dir.mkdirs();
        File[] old = dir.listFiles();
        long now = System.currentTimeMillis();
        if (old != null) for (File f : old) if (now - f.lastModified() > 24 * 3600_000L) f.delete();   // 하루 지난 것은 지움
        JSONArray out = new JSONArray();
        for (int k = 0; k < photos.size(); k++) {
            Uri u = photos.get(k);
            String type = typeOf(u, getIntent().getType()), name = nameOf(u);
            String ext = type.substring(6).replaceAll("[^a-z0-9]", "");
            if (ext.equals("jpeg")) ext = "jpg";
            if (ext.isEmpty() || ext.length() > 5) ext = "img";
            File f = new File(dir, now + "_" + k + "." + ext);
            try (InputStream is = getContentResolver().openInputStream(u); OutputStream os = new FileOutputStream(f)) {
                if (is == null) continue;
                byte[] buf = new byte[64 * 1024];
                for (int n; (n = is.read(buf)) > 0; ) os.write(buf, 0, n);
            } catch (Exception e) {
                f.delete();
                continue;
            }
            try {
                out.put(new JSONObject().put("f", f.getName()).put("n", name).put("t", type));
                File pv = new File(dir, now + "_" + k + PhotoPick.PREVIEW_SUFFIX);
                if (PhotoPick.writePreview(this, Uri.fromFile(f), pv))
                    out.put(new JSONObject().put("f", pv.getName()).put("n", name + PhotoPick.PREVIEW_SUFFIX).put("t", "image/jpeg"));
            } catch (Exception ignored) { }
        }
        return out;
    }
}
