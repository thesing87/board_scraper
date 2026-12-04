package kr.home.ledgernotify;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLDecoder;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 가계부·메모 사진 원본 받기 (1.51부터): 페이지의 ⬇ 단추(LedgerApp.download)가 넘긴 주소(/api/ledger/photo/{id}_o.jpg?dl=1 등)를
 * 앱 안 화면의 로그인 쿠키로 받아 휴대폰 '다운로드' 폴더에 서버가 알려 준 원래 이름으로 저장.
 * (예전처럼 바깥 브라우저로 넘기면 거기는 로그인이 안 되어 있어 받지 못함)
 */
final class PhotoSave {
    private static final Pattern NAME_STAR = Pattern.compile("filename\\*=UTF-8''([^;]+)", Pattern.CASE_INSENSITIVE);
    private static final Pattern NAME_PLAIN = Pattern.compile("filename=\"?([^\";]+)\"?", Pattern.CASE_INSENSITIVE);

    private PhotoSave() { }

    /** 받아서 저장한 이름. 오래 걸릴 수 있어 일하는 스레드에서 부름 */
    static String save(Context c, String url, String cookie, String userAgent) throws IOException {
        HttpURLConnection con = (HttpURLConnection) new URL(url).openConnection();
        try {
            con.setConnectTimeout(10000);
            con.setReadTimeout(60000);
            if (cookie != null) con.setRequestProperty("Cookie", cookie);
            if (userAgent != null) con.setRequestProperty("User-Agent", userAgent);
            if (con.getResponseCode() != 200) throw new IOException("HTTP " + con.getResponseCode());
            String name = nameOf(con.getHeaderField("Content-Disposition"));
            String mime = con.getContentType() == null ? "application/octet-stream" : con.getContentType().split(";")[0].trim();
            try (InputStream in = con.getInputStream()) {
                return write(c, in, name, mime);
            }
        } finally {
            con.disconnect();
        }
    }

    static String nameOf(String disposition) {
        String name = null;
        if (disposition != null) {
            Matcher m = NAME_STAR.matcher(disposition);
            if (m.find()) {
                try { name = URLDecoder.decode(m.group(1).trim(), "UTF-8"); } catch (Exception ignored) { }
            }
            if (name == null) {
                m = NAME_PLAIN.matcher(disposition);
                if (m.find()) name = m.group(1).trim();
            }
        }
        if (name != null) name = name.replaceAll("[\\\\/:*?\"<>|\\x00-\\x1f]+", "_").trim();
        return name == null || name.isEmpty() || name.startsWith(".") ? "사진" + System.currentTimeMillis() + ".jpg" : name;
    }

    private static String write(Context c, InputStream in, String name, String mime) throws IOException {
        if (Build.VERSION.SDK_INT >= 29) {
            // 저장소 권한 없이 '다운로드'에 (같은 이름이 있으면 시스템이 (1)을 붙임)
            ContentResolver cr = c.getContentResolver();
            ContentValues v = new ContentValues();
            v.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
            v.put(MediaStore.MediaColumns.MIME_TYPE, mime);
            v.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
            v.put(MediaStore.MediaColumns.IS_PENDING, 1);
            Uri uri = cr.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
            if (uri == null) throw new IOException("insert");
            try (OutputStream os = cr.openOutputStream(uri)) {
                if (os == null) throw new IOException("open");
                copy(in, os);
            } catch (IOException e) {
                cr.delete(uri, null, null);
                throw e;
            }
            v.clear();
            v.put(MediaStore.MediaColumns.IS_PENDING, 0);
            cr.update(uri, v, null, null);
            return name;
        }
        // 8.x·9: 다운로드 폴더에 직접 (같은 이름이 있으면 뒤에 숫자)
        File dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
        if (!dir.isDirectory() && !dir.mkdirs()) throw new IOException("dir");
        File out = new File(dir, name);
        int dot = name.lastIndexOf('.');
        String stem = dot > 0 ? name.substring(0, dot) : name, ext = dot > 0 ? name.substring(dot) : "";
        for (int k = 1; out.exists(); k++) out = new File(dir, stem + " (" + k + ")" + ext);
        try (OutputStream os = new FileOutputStream(out)) {
            copy(in, os);
        }
        android.media.MediaScannerConnection.scanFile(c, new String[]{out.getAbsolutePath()}, new String[]{mime}, null);
        return out.getName();
    }

    private static void copy(InputStream in, OutputStream os) throws IOException {
        byte[] b = new byte[64 * 1024];
        int n;
        while ((n = in.read(b)) > 0) os.write(b, 0, n);
    }
}
