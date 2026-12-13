package by.masya.school;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.provider.Settings;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.speech.tts.TextToSpeech;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * «Учимся с Масей» v1.2 — автономное приложение.
 *
 * Оболочка, оформление и ВСЕ уроки лежат внутри APK (assets/www) и открываются с локального адреса
 * https://appassets.androidplatform.net/ — без сети и без ожидания сервера. Ответы проверяются и
 * хранятся в телефоне (IndexedDB). Сеть идёт только через api() и только когда ребёнок включил
 * «Интернет» кнопкой внизу главной: тогда ответы и аватар уходят на сервер (POST /api/app/sync/),
 * а свежие уроки подтягиваются. Любой другой сетевой запрос страницы блокируется.
 */
public class MainActivity extends Activity {
    static final String HOST = "appassets.androidplatform.net";
    static final String LOCAL = "https://" + HOST + "/";
    static final int PICK_IMAGE = 41;
    static final int BIG_RESPONSE = 256 * 1024;

    WebView web;
    String base;
    TextToSpeech tts;
    volatile boolean ttsReady;
    final ExecutorService net = Executors.newFixedThreadPool(2);
    ValueCallback<Uri[]> fileCb;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        base = getString(R.string.base_url).replaceAll("/+$", "");
        web = new WebView(this);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setTextZoom(100);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);   // фото из галереи (content://) для аватара
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);  // всё и так локальное
        s.setUserAgentString(s.getUserAgentString() + " MasyaApp/" + BuildInfo.VERSION);
        web.addJavascriptInterface(new Bridge(this), "MasyaApp");
        web.setWebChromeClient(new Chrome(this));
        web.setWebViewClient(new Client(this));
        tts = new TextToSpeech(this, new TtsInit(this));

        if (!prefs().contains("net_on")) prefs().edit().putBoolean("net_on", true).apply();
        migrateFromV11();
        if (state != null && web.restoreState(state) != null) return;
        web.loadUrl(LOCAL + "index.html");
    }

    SharedPreferences prefs() { return getSharedPreferences("masya", MODE_PRIVATE); }
    boolean netOn() { return prefs().getBoolean("net_on", true); }
    String token() { return prefs().getString("token", ""); }

    /** v1.1 помнил ребёнка cookie masya_device: забираем её как токен, чтобы PIN не спрашивать заново. */
    void migrateFromV11() {
        if (!token().isEmpty()) return;
        try {
            String c = CookieManager.getInstance().getCookie(base);
            if (c == null) return;
            for (String part : c.split(";")) {
                String p = part.trim();
                if (p.startsWith("masya_device=")) {
                    String raw = p.substring("masya_device=".length()).replace("\"", "");
                    if (!raw.isEmpty()) prefs().edit().putString("token", raw).apply();
                }
            }
        } catch (Exception ignored) { }
        if (!token().isEmpty() && prefs().getString("profile", "").isEmpty() && netOn()) {
            // профиль подтянем при первом api(): JS увидит пустой профиль и спросит /api/app/me/
            net.execute(new FetchMe(this));
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    protected void onDestroy() {
        if (tts != null) tts.shutdown();
        net.shutdownNow();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != PICK_IMAGE || fileCb == null) return;
        Uri[] out = null;
        if (res == RESULT_OK && data != null) {
            if (data.getData() != null) out = new Uri[]{data.getData()};
            else if (data.getClipData() != null && data.getClipData().getItemCount() > 0) out = new Uri[]{data.getClipData().getItemAt(0).getUri()};
        }
        fileCb.onReceiveValue(out);
        fileCb = null;
    }

    // ---------- Локальные файлы ----------
    static String mime(String path) {
        String p = path.toLowerCase(Locale.ROOT);
        if (p.endsWith(".html")) return "text/html";
        if (p.endsWith(".css")) return "text/css";
        if (p.endsWith(".js")) return "application/javascript";
        if (p.endsWith(".json")) return "application/json";
        if (p.endsWith(".svg")) return "image/svg+xml";
        if (p.endsWith(".png")) return "image/png";
        if (p.endsWith(".jpg") || p.endsWith(".jpeg")) return "image/jpeg";
        if (p.endsWith(".webp")) return "image/webp";
        if (p.endsWith(".woff2")) return "font/woff2";
        if (p.endsWith(".mp3")) return "audio/mpeg";
        return "application/octet-stream";
    }

    WebResourceResponse local(String path) {
        if (path == null || path.isEmpty() || path.equals("/")) path = "/index.html";
        if (path.contains("..")) return status(403);
        Map<String, String> h = new HashMap<>();
        h.put("Cache-Control", "no-cache");
        try {
            InputStream in;
            if (path.startsWith("/dl/")) {
                in = new FileInputStream(new File(new File(getCacheDir(), "dl"), path.substring(4)));
            } else {
                in = getAssets().open("www" + path);
            }
            String m = mime(path);
            String enc = m.startsWith("text/") || m.endsWith("javascript") || m.endsWith("json") || m.endsWith("svg+xml") ? "utf-8" : null;
            return new WebResourceResponse(m, enc, 200, "OK", h, in);
        } catch (IOException e) {
            return status(404);
        }
    }

    static WebResourceResponse status(int code) {
        Map<String, String> h = new HashMap<>();
        return new WebResourceResponse("text/plain", "utf-8", code, code == 404 ? "Not Found" : "Blocked", h, new ByteArrayInputStream(new byte[0]));
    }

    // ---------- Сеть (только по запросу страницы и только при включённом «Интернете») ----------
    void callback(final String id, final int code, final String body) {
        final String js = "window.__masyaApiCb&&window.__masyaApiCb(" + JSONObject.quote(id) + "," + code + "," + JSONObject.quote(body == null ? "" : body) + ")";
        runOnUiThread(new EvalJs(web, js));
    }

    /** Возвращает [код, тело]. Код 0 — сети нет или «Интернет» выключен. */
    Object[] http(String method, String path, String body) {
        if (!netOn()) return new Object[]{0, ""};
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(base + path).openConnection();
            c.setRequestMethod(method);
            c.setConnectTimeout(7000);
            c.setReadTimeout(30000);
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            c.setRequestProperty("Accept", "application/json");
            c.setRequestProperty("X-Masya-App", "1");
            c.setRequestProperty("User-Agent", "MasyaApp/" + BuildInfo.VERSION + " Android");
            String t = token();
            if (!t.isEmpty()) c.setRequestProperty("Authorization", "Device " + t);
            if (body != null && !body.isEmpty() && !"GET".equals(method)) {
                byte[] b = body.getBytes("UTF-8");
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                c.setFixedLengthStreamingMode(b.length);
                OutputStream os = c.getOutputStream();
                os.write(b);
                os.close();
            }
            int code = c.getResponseCode();
            InputStream in = code >= 400 ? c.getErrorStream() : c.getInputStream();
            String text = "";
            if (in != null) {
                ByteArrayOutputStream buf = new ByteArrayOutputStream();
                byte[] b = new byte[16384];
                int n;
                while ((n = in.read(b)) > 0) buf.write(b, 0, n);
                in.close();
                text = buf.toString("UTF-8");
            }
            return new Object[]{code, text};
        } catch (Exception e) {
            return new Object[]{0, ""};
        } finally {
            if (c != null) c.disconnect();
        }
    }

    void api(String method, String path, String body, String id) {
        Object[] r = http(method, path, body);
        int code = (Integer) r[0];
        String text = (String) r[1];
        if (code == 200 && ("/api/app/login/".equals(path) || "/api/app/signup/".equals(path))) {
            try {  // токен оставляем в закрытом хранилище приложения, странице он не нужен
                JSONObject o = new JSONObject(text);
                String tok = o.optString("token", "");
                if (!tok.isEmpty()) {
                    prefs().edit().putString("token", tok).putString("profile", o.optJSONObject("child") == null ? "" : o.getJSONObject("child").toString()).apply();
                    o.remove("token");
                    text = o.toString();
                }
            } catch (Exception ignored) { }
        }
        if (code == 401 && text.contains("relogin")) prefs().edit().putBoolean("relogin", true).apply();
        if (text.length() > BIG_RESPONSE) {
            try {  // большие ответы (обновление уроков) — в файл, страница прочитает его локально
                File dir = new File(getCacheDir(), "dl");
                if (!dir.exists()) dir.mkdirs();
                String name = "r" + id.replaceAll("[^0-9a-zA-Z]", "") + ".json";
                FileOutputStream fo = new FileOutputStream(new File(dir, name));
                fo.write(text.getBytes("UTF-8"));
                fo.close();
                text = "{\"__file\":\"dl/" + name + "\"}";
            } catch (IOException e) {
                code = 0;
                text = "";
            }
        }
        callback(id, code, text);
    }

    // ---------- Обновление приложения по сети ----------
    int versionCode() {
        try { return getPackageManager().getPackageInfo(getPackageName(), 0).versionCode; } catch (Exception e) { return 0; }
    }

    void updCb(String state, String info) {
        runOnUiThread(new EvalJs(web, "window.__masyaUpdCb&&window.__masyaUpdCb(" + JSONObject.quote(state) + "," + JSONObject.quote(info == null ? "" : info) + ")"));
    }

    /** Скачивает APK только с нашего сервера, сверяет sha256, имя пакета и номер версии. */
    void downloadUpdate(String url, String sha) {
        HttpURLConnection c = null;
        File dir = new File(getCacheDir(), "update");
        File part = new File(dir, "update.part");
        File out = UpdateProvider.file(this);
        try {
            if (!netOn()) { updCb("error", "offline"); return; }
            if (!dir.exists()) dir.mkdirs();
            c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(10000);
            c.setReadTimeout(60000);
            c.setInstanceFollowRedirects(false);
            c.setRequestProperty("User-Agent", "MasyaApp/" + BuildInfo.VERSION + " Android");
            if (c.getResponseCode() != 200) { updCb("error", "http " + c.getResponseCode()); return; }
            long total = c.getContentLength();
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            InputStream in = c.getInputStream();
            FileOutputStream fo = new FileOutputStream(part);
            byte[] b = new byte[65536];
            long done = 0, lastPct = -1;
            int n;
            while ((n = in.read(b)) > 0) {
                fo.write(b, 0, n);
                md.update(b, 0, n);
                done += n;
                long pct = total > 0 ? done * 100 / total : -1;
                if (pct != lastPct && pct % 5 == 0) { lastPct = pct; updCb("progress", String.valueOf(pct)); }
            }
            fo.close();
            in.close();
            StringBuilder hex = new StringBuilder();
            for (byte x : md.digest()) hex.append(String.format("%02x", x));
            if (sha == null || !hex.toString().equalsIgnoreCase(sha.trim())) { part.delete(); updCb("error", "sha256"); return; }
            PackageInfo pi = getPackageManager().getPackageArchiveInfo(part.getAbsolutePath(), 0);
            if (pi == null || !getPackageName().equals(pi.packageName) || pi.versionCode <= versionCode()) { part.delete(); updCb("error", "package"); return; }
            if (out.exists()) out.delete();
            if (!part.renameTo(out)) { updCb("error", "io"); return; }
            updCb("ready", pi.versionName);
        } catch (Exception e) {
            part.delete();
            updCb("error", "net");
        } finally {
            if (c != null) c.disconnect();
        }
    }

    /** "need_permission" — открыли настройки «Разрешить из этого источника»; "started" — открыли установщик. */
    String installUpdate() {
        if (!UpdateProvider.file(this).exists()) return "missing";
        if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            try {
                startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())));
            } catch (Exception e) {
                startActivity(new Intent(Settings.ACTION_SECURITY_SETTINGS));
            }
            return "need_permission";
        }
        try {
            Intent i = new Intent(Intent.ACTION_VIEW);
            i.setDataAndType(UpdateProvider.URI, UpdateProvider.MIME);
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
            return "started";
        } catch (Exception e) {
            return "error";
        }
    }

    void openGallery() {
        Intent i;
        if (Build.VERSION.SDK_INT >= 33) {
            i = new Intent(MediaStore.ACTION_PICK_IMAGES);  // системный выбор фото, разрешения не нужны
        } else {
            i = new Intent(Intent.ACTION_GET_CONTENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("image/*");
        }
        try {
            startActivityForResult(i, PICK_IMAGE);
        } catch (Exception e) {
            try {
                Intent g = new Intent(Intent.ACTION_GET_CONTENT);
                g.addCategory(Intent.CATEGORY_OPENABLE);
                g.setType("image/*");
                startActivityForResult(Intent.createChooser(g, "Выбери фото"), PICK_IMAGE);
            } catch (Exception e2) {
                if (fileCb != null) { fileCb.onReceiveValue(null); fileCb = null; }
            }
        }
    }

    // Статические вложенные классы: d8 из build-tools 34 падает на MethodParameters внутренних классов JDK 21.
    static final class EvalJs implements Runnable {
        final WebView w; final String js;
        EvalJs(WebView w, String js) { this.w = w; this.js = js; }
        public void run() { w.evaluateJavascript(js, null); }
    }

    static final class UpdTask implements Runnable {
        final MainActivity a; final String url, sha;
        UpdTask(MainActivity a, String url, String sha) { this.a = a; this.url = url; this.sha = sha; }
        public void run() { a.downloadUpdate(url, sha); }
    }

    static final class TtsInit implements TextToSpeech.OnInitListener {
        final MainActivity a;
        TtsInit(MainActivity a) { this.a = a; }
        public void onInit(int status) { a.ttsReady = status == TextToSpeech.SUCCESS; }
    }

    static final class ApiTask implements Runnable {
        final MainActivity a; final String m, p, b, id;
        ApiTask(MainActivity a, String m, String p, String b, String id) { this.a = a; this.m = m; this.p = p; this.b = b; this.id = id; }
        public void run() { a.api(m, p, b, id); }
    }

    static final class FetchMe implements Runnable {
        final MainActivity a;
        FetchMe(MainActivity a) { this.a = a; }
        public void run() {
            Object[] r = a.http("GET", "/api/app/me/", null);
            if ((Integer) r[0] != 200) return;
            try {
                JSONObject o = new JSONObject((String) r[1]);
                a.prefs().edit().putString("profile", o.getJSONObject("child").toString()).apply();
                a.runOnUiThread(new EvalJs(a.web, "location.reload()"));
            } catch (Exception ignored) { }
        }
    }

    static final class Chrome extends WebChromeClient {
        final MainActivity a;
        Chrome(MainActivity a) { this.a = a; }

        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> cb, FileChooserParams params) {
            if (a.fileCb != null) a.fileCb.onReceiveValue(null);
            a.fileCb = cb;
            a.openGallery();
            return true;
        }
    }

    static final class Client extends WebViewClient {
        final MainActivity a;
        Client(MainActivity a) { this.a = a; }

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
            Uri u = req.getUrl();
            if (HOST.equals(u.getHost())) return a.local(u.getPath());
            String sch = u.getScheme();
            if ("data".equals(sch) || "blob".equals(sch)) return null;
            return status(403);  // страница сама в сеть не ходит — только через api()
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
            Uri u = req.getUrl();
            if (HOST.equals(u.getHost())) return false;
            if (a.netOn() && ("http".equals(u.getScheme()) || "https".equals(u.getScheme()))) {
                try { a.startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignored) { }
            }
            return true;
        }

        @Override
        public void onPageStarted(WebView view, String url, Bitmap favicon) { a.injectTts(view); }

        @Override
        public void onPageFinished(WebView view, String url) { a.injectTts(view); }
    }

    /** В WebView нет speechSynthesis: подменяем его озвучкой Android (TextToSpeech), чтобы работали диктанты и аудио. */
    static final String TTS_JS = "(function(){if(!window.MasyaApp||window.__masyaTts)return;window.__masyaTts=1;"
            + "window.SpeechSynthesisUtterance=function(t){this.text=t||'';this.lang='ru-RU';this.rate=1;this.pitch=1;this.voice=null;this.volume=1;};"
            + "var ss={speaking:false,pending:false,paused:false,onvoiceschanged:null,getVoices:function(){return []},"
            + "cancel:function(){MasyaApp.stopSpeak();},pause:function(){},resume:function(){},"
            + "addEventListener:function(){},removeEventListener:function(){},"
            + "speak:function(u){var t=String(u.text||'');MasyaApp.speak(t,String(u.lang||'ru-RU'),Number(u.rate||1));"
            + "if(typeof u.onstart==='function')setTimeout(function(){u.onstart({})},0);"
            + "if(typeof u.onend==='function')setTimeout(function(){u.onend({})},Math.min(15000,500+70*t.length));}};"
            + "try{Object.defineProperty(window,'speechSynthesis',{value:ss,configurable:true});}catch(e){window.speechSynthesis=ss;}})();";

    void injectTts(WebView view) { view.evaluateJavascript(TTS_JS, null); }

    static final class Bridge {
        final MainActivity a;
        Bridge(MainActivity a) { this.a = a; }

        @JavascriptInterface public boolean isApp() { return true; }
        @JavascriptInterface public String version() { return BuildInfo.VERSION; }
        @JavascriptInterface public boolean netOn() { return a.netOn(); }
        @JavascriptInterface public void setNet(boolean on) { a.prefs().edit().putBoolean("net_on", on).apply(); }

        @JavascriptInterface
        public String profile() {
            if (a.token().isEmpty()) return "";
            return a.prefs().getString("profile", "");
        }

        @JavascriptInterface
        public void saveProfile(String json) {
            if (!a.token().isEmpty() && json != null && json.length() < 8000) a.prefs().edit().putString("profile", json).apply();
        }

        @JavascriptInterface
        public void api(String method, String path, String body, String id) {
            if (path == null || !path.startsWith("/api/app/")) { a.callback(id, 0, ""); return; }
            String m = "POST".equals(method) ? "POST" : "GET";
            if (!a.netOn()) { a.callback(id, 0, ""); return; }
            a.net.execute(new ApiTask(a, m, path, body, id));
        }

        @JavascriptInterface
        public void logout() {
            a.prefs().edit().remove("token").remove("profile").remove("relogin").apply();
            CookieManager.getInstance().removeAllCookies(null);
        }

        @JavascriptInterface
        public void speak(String text, String lang, double rate) {
            if (!a.ttsReady || text == null) return;
            try {
                a.tts.setLanguage(Locale.forLanguageTag(lang == null || lang.isEmpty() ? "ru-RU" : lang));
                a.tts.setSpeechRate((float) Math.max(0.3, Math.min(2.0, rate)));
                a.tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "masya");
            } catch (Exception ignored) { }
        }

        @JavascriptInterface public int versionCode() { return a.versionCode(); }

        @JavascriptInterface
        public boolean downloadUpdate(String path, String sha) {
            // только наш сервер и только раздел /app/ — чужие ссылки не качаем
            if (path == null || !path.startsWith("/app/") || !path.endsWith(".apk") || path.contains("..") || !a.netOn()) return false;
            a.net.execute(new UpdTask(a, a.base + path, sha));
            return true;
        }

        @JavascriptInterface public String installUpdate() { return a.installUpdate(); }

        @JavascriptInterface
        public boolean canInstall() {
            return Build.VERSION.SDK_INT < 26 || a.getPackageManager().canRequestPackageInstalls();
        }

        @JavascriptInterface public void stopSpeak() { if (a.ttsReady) a.tts.stop(); }
    }
}
