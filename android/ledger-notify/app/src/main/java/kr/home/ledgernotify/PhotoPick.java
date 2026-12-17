package kr.home.ledgernotify;

import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.ImageDecoder;
import android.graphics.Matrix;
import android.media.ExifInterface;
import android.net.Uri;
import android.os.Build;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;

/**
 * 가계부·메모 사진 붙이기 (1.28부터): 페이지의 <input type=file accept=image/*>로 사진을 고르면
 * 1.51부터는 고른 원본을 그대로 넘기고(페이지가 원본 그대로 올림), 사진마다 바로 뒤에 앱이 직접 연
 * 미리보기(긴 쪽 MAX_SIDE px JPEG, 이름 '….yeyeview.jpg')를 붙임. 페이지는 미리보기로 썸네일·보기용을 만듦 (photo-kit.js).
 * 앱 안 화면(WebView)은 HEIC(삼성 '고효율 사진')나 아주 큰 사진을 열지 못하지만 안드로이드는 열 수 있음.
 * 미리보기를 못 만든 사진은 원본만 넘겨 페이지가 직접 열어 봄 (못 열면 '열 수 없어요'와 형식)
 */
final class PhotoPick {
    private static final int MAX_SIDE = 2000;   // 페이지가 다시 1600px(보기용)·240px(썸네일)로 줄임
    static final String DIR = "photo_pick";
    static final String PREVIEW_SUFFIX = ".yeyeview.jpg";   // 페이지(photo-kit.js)가 바로 앞 사진의 미리보기로 알아봄

    private PhotoPick() { }

    /** accept에 image가 있는 파일 고르기면 true */
    static boolean isImage(String[] accept) {
        if (accept == null) return false;
        for (String a : accept) if (a != null && a.startsWith("image/")) return true;
        return false;
    }

    static Intent intent(boolean multiple) {
        Intent i = new Intent(Intent.ACTION_GET_CONTENT);
        i.setType("image/*");
        i.addCategory(Intent.CATEGORY_OPENABLE);
        if (multiple) i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        return i;
    }

    /** 고르기 결과의 사진 주소들 (한 장은 getData, 여러 장은 ClipData에 오는 앱이 있음) */
    static List<Uri> uris(Intent data) {
        List<Uri> out = new ArrayList<>();
        if (data == null) return out;
        ClipData clip = data.getClipData();
        if (clip != null) for (int k = 0; k < clip.getItemCount(); k++) {
            Uri u = clip.getItemAt(k).getUri();
            if (u != null && !out.contains(u)) out.add(u);
        }
        if (data.getData() != null && !out.contains(data.getData())) out.add(data.getData());
        return out;
    }

    /** 사진마다 원본 주소, 그 뒤에 미리보기 JPEG 주소 (못 만들면 원본만). 오래 걸릴 수 있어 일하는 스레드에서 부름 */
    static Uri[] withPreviews(Context c, List<Uri> in) {
        File dir = new File(c.getCacheDir(), DIR);
        if (!dir.isDirectory()) dir.mkdirs();
        File[] old = dir.listFiles();
        long now = System.currentTimeMillis();
        if (old != null) for (File f : old) if (now - f.lastModified() > 3600_000L) f.delete();   // 한 시간 지난 것은 지움
        List<Uri> out = new ArrayList<>();
        for (int k = 0; k < in.size(); k++) {
            Uri u = in.get(k);
            out.add(u);
            File f = new File(dir, now + "_" + k + PREVIEW_SUFFIX);
            if (writePreview(c, u, f)) out.add(PhotoProvider.uriFor(c, f));
        }
        return out.toArray(new Uri[0]);
    }

    /** 사진 u의 미리보기 JPEG(긴 쪽 MAX_SIDE px)를 f에. 못 열면 false (원본만 넘김). 일하는 스레드에서 부름 */
    static boolean writePreview(Context c, Uri u, File f) {
        try {
            Bitmap b = decode(c, u);
            if (b == null) return false;
            boolean ok;
            try (OutputStream os = new FileOutputStream(f)) {
                ok = b.compress(Bitmap.CompressFormat.JPEG, 88, os);
            }
            b.recycle();
            if (!ok) f.delete();
            return ok;
        } catch (Exception | OutOfMemoryError e) {
            f.delete();
            return false;
        }
    }

    private static Bitmap decode(Context c, Uri u) throws Exception {
        if (Build.VERSION.SDK_INT >= 28) {
            // ImageDecoder: HEIC도 열고, 사진의 회전(EXIF)도 맞춰 줌
            return ImageDecoder.decodeBitmap(ImageDecoder.createSource(c.getContentResolver(), u), (dec, info, src) -> {
                int w = info.getSize().getWidth(), h = info.getSize().getHeight(), m = Math.max(w, h);
                if (m > MAX_SIDE) dec.setTargetSize(Math.max(1, w * MAX_SIDE / m), Math.max(1, h * MAX_SIDE / m));
                dec.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
            });
        }
        // 8.x: 크기를 먼저 읽고 줄여서 열기, 회전은 EXIF로
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inJustDecodeBounds = true;
        try (InputStream is = c.getContentResolver().openInputStream(u)) { BitmapFactory.decodeStream(is, null, o); }
        int m = Math.max(o.outWidth, o.outHeight), sample = 1;
        while (m / (sample * 2) >= MAX_SIDE) sample *= 2;
        BitmapFactory.Options o2 = new BitmapFactory.Options();
        o2.inSampleSize = sample;
        Bitmap b;
        try (InputStream is = c.getContentResolver().openInputStream(u)) { b = BitmapFactory.decodeStream(is, null, o2); }
        if (b == null) return null;
        int deg = 0;
        try (InputStream is = c.getContentResolver().openInputStream(u)) {
            int ori = new ExifInterface(is).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL);
            deg = ori == ExifInterface.ORIENTATION_ROTATE_90 ? 90 : ori == ExifInterface.ORIENTATION_ROTATE_180 ? 180
                    : ori == ExifInterface.ORIENTATION_ROTATE_270 ? 270 : 0;
        } catch (Exception ignored) { }
        if (deg != 0) {
            Matrix mx = new Matrix();
            mx.postRotate(deg);
            Bitmap r = Bitmap.createBitmap(b, 0, 0, b.getWidth(), b.getHeight(), mx, true);
            if (r != b) b.recycle();
            b = r;
        }
        return b;
    }
}
