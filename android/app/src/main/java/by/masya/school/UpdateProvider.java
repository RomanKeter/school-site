package by.masya.school;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;

import java.io.File;
import java.io.FileNotFoundException;

/**
 * Отдаёт системному установщику скачанное обновление (cache/update/update.apk) по content://-адресу.
 * Своя мини-замена FileProvider (без AndroidX): провайдер не экспортирован, доступ — только по
 * временному разрешению FLAG_GRANT_READ_URI_PERMISSION, и только к одному файлу.
 */
public class UpdateProvider extends ContentProvider {
    static final String AUTHORITY = "by.masya.school.update";
    static final String MIME = "application/vnd.android.package-archive";
    static final Uri URI = Uri.parse("content://" + AUTHORITY + "/update.apk");

    static File file(android.content.Context c) { return new File(new File(c.getCacheDir(), "update"), "update.apk"); }

    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri uri) { return MIME; }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        if (!"update.apk".equals(uri.getLastPathSegment())) throw new FileNotFoundException();
        File f = file(getContext());
        if (!f.exists()) throw new FileNotFoundException();
        return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override public Cursor query(Uri u, String[] p, String s, String[] a, String o) { return null; }
    @Override public Uri insert(Uri u, ContentValues v) { return null; }
    @Override public int delete(Uri u, String s, String[] a) { return 0; }
    @Override public int update(Uri u, ContentValues v, String s, String[] a) { return 0; }
}
