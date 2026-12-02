package kr.home.ledgernotify;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;

/**
 * 노래 공유 (1.42부터): 노래 탭의 '공유'로 받아 둔 곡 파일(캐시의 song_share 폴더)을 공유 창의 다른 앱(카카오톡 등)에 content:// 주소로 넘김.
 * 밖으로 열지 않고(exported=false) 공유할 때 그 파일만 읽기 허락 (grantUriPermissions)
 */
public class SongProvider extends ContentProvider {
    static final String DIR = "song_share";

    static File dir(Context c) {
        File d = new File(c.getCacheDir(), DIR);
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }

    static Uri uriFor(Context c, File f) {
        return new Uri.Builder().scheme("content").authority(c.getPackageName() + ".songs").appendPath(f.getName()).build();
    }

    private File fileOf(Uri u) throws FileNotFoundException {
        String name = u.getLastPathSegment();
        if (name == null || name.contains("/") || name.startsWith(".") || !name.endsWith(".m4a")) throw new FileNotFoundException(String.valueOf(u));
        File f = new File(dir(getContext()), name);
        if (!f.isFile()) throw new FileNotFoundException(String.valueOf(u));
        return f;
    }

    @Override public boolean onCreate() { return true; }

    @Override public String getType(Uri u) { return "audio/mp4"; }

    @Override public ParcelFileDescriptor openFile(Uri u, String mode) throws FileNotFoundException {
        return ParcelFileDescriptor.open(fileOf(u), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override public Cursor query(Uri u, String[] projection, String sel, String[] args, String sort) {
        File f;
        try { f = fileOf(u); } catch (FileNotFoundException e) { return null; }
        MatrixCursor c = new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        c.addRow(new Object[]{f.getName(), f.length()});
        return c;
    }

    @Override public Uri insert(Uri u, ContentValues v) { return null; }
    @Override public int delete(Uri u, String s, String[] a) { return 0; }
    @Override public int update(Uri u, ContentValues v, String s, String[] a) { return 0; }
}
