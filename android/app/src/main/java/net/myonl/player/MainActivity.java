package net.myonl.player;

import android.app.Activity;
import android.os.Bundle;
import android.view.ViewGroup;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;

import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowInsetsControllerCompat;
import androidx.webkit.WebViewAssetLoader;
import androidx.webkit.WebViewClientCompat;

/**
 * 一个壳：把所有东西塞进 WebView，游戏本体是 assets/index.html（单文件，素材全内嵌）。
 *
 * 关键的一条是**origin**：直接用 file:// 加载 assets 时，localStorage 的行为不保证持久，
 * 而存档全在 localStorage 里 —— 换个壳存档就没了。这里用 WebViewAssetLoader 把 assets
 * 挂到 https://appassets.androidplatform.net，origin 稳定是 https，Storage 才跨启动活着。
 *
 * 不申任何网络权限：素材全内嵌，不需要联网，也就不需要声明 INTERNET。
 */
public class MainActivity extends Activity {

    private static final String START_URL =
            "https://appassets.androidplatform.net/assets/index.html";

    private WebView web;

    // 返回键只等 JS 一次；WebView 主线程忙/JS 异常时 evaluateJavascript 可能永远不回调，
    // 没有兜底就会“按返回没反应，只能强退”。900ms 内没答复就按退出处理。
    private boolean backPending = false;
    private final Runnable backTimeout = new Runnable() {
        @Override public void run() {
            if (backPending) { backPending = false; finish(); }
        }
    };

    // FileProvider authority：必须与 Manifest 里 <provider authorities> 逐字一致。
    private static final String AUTHORITY = "net.myonl.player.fileprovider";

    // ---------- 导出：让文件真的落到手机里 ----------
    // WebView 不处理 <a download> + blob：点了什么都不会发生，而网页那边还会提示「已导出」。
    // 所以开一条桥：JS 把内容转成 base64 递过来，这里走系统「保存到」（SAF），用户选位置，真落地。
    private static final int REQ_SAVE = 1001;
    private static final int REQ_SAVE_STREAM = 1003;
    private String pendingName, pendingMime, pendingB64;
    private String pendingStreamName, pendingStreamMime;
    private java.io.File pendingStreamFile;

    // 流式导出：JS 分片送进来，Java 直接写 cache 临时文件，用户选完目标再拷贝。
    // 不再要求整份 base64 一次性过桥 —— 峰值只跟单分片有关，不跟成品大小有关。
    private java.io.OutputStream streamOut;
    private java.io.File streamFile;
    private String streamName, streamMime;
    private long streamBytes;
    private static final int MAX_STREAM_CHUNK_B64 = 16 * 1024 * 1024;

    // 一次导出能塞多大。
    // base64 字符串本身占一份，decode 出来的 byte[] 又占一份 —— 峰值约两倍。
    // 中低端机 WebView 拿不到几百 MB，不设这条线的时候大作品导出就是闪退，
    // 用户以为是存档坏了，实际是内存被自己吃光了。
    // 24 MB 是兜底上限：再大必须走流式保存（stream_save.js），否则中低端机必炸。
    private static final int MAX_SAVE_B64_CHARS = 24 * 1024 * 1024;

    public class SaveBridge {
        @android.webkit.JavascriptInterface
        public void save(final String filename, final String mime, final String base64) {
            if (base64 == null || base64.isEmpty()) {
                say("没内容可存");
                return;
            }
            if (base64.length() > MAX_SAVE_B64_CHARS) {
                say("成品太大（" + (base64.length() / 1024 / 1024) + " MB），先精简素材再导出");
                return;
            }
            pendingName = filename;
            pendingMime = mime;
            pendingB64 = base64;
            runOnUiThread(() -> {
                try {
                    android.content.Intent i = new android.content.Intent(
                            android.content.Intent.ACTION_CREATE_DOCUMENT);
                    i.addCategory(android.content.Intent.CATEGORY_OPENABLE);
                    i.setType(mime == null || mime.isEmpty() ? "application/octet-stream" : mime);
                    i.putExtra(android.content.Intent.EXTRA_TITLE, filename);
                    startActivityForResult(i, REQ_SAVE);
                } catch (Throwable t) {
                    say("打不开系统的保存窗口");
                }
            });
        }

        // ---- 流式保存：给手机端 zip / 大成品用 ----
        // 顺序：begin → append（可多次）→ finish；中途失败调 abort。
        // 数据先落 cache 临时文件，finish 才弹系统保存窗口，用户选完再拷贝。
        @android.webkit.JavascriptInterface
        public synchronized String begin(String filename, String mime) {
            abort();
            try {
                java.io.File dir = new java.io.File(getCacheDir(), "stream-save");
                if (!dir.exists() && !dir.mkdirs()) return "err:建不了临时目录";
                streamFile = new java.io.File(dir, "export-" + System.nanoTime() + ".bin");
                streamOut = new java.io.BufferedOutputStream(
                        new java.io.FileOutputStream(streamFile), 1024 * 1024);
                streamName = filename == null || filename.isEmpty() ? "myonl-export" : filename;
                streamMime = mime == null || mime.isEmpty() ? "application/octet-stream" : mime;
                streamBytes = 0;
                return "ok";
            } catch (Throwable t) {
                abort();
                return "err:" + (t.getMessage() == null ? "开不了临时文件" : t.getMessage());
            }
        }

        @android.webkit.JavascriptInterface
        public synchronized String append(String base64) {
            if (streamOut == null) return "err:没有开始导出";
            if (base64 == null || base64.isEmpty()) return "err:空分片";
            if (base64.length() > MAX_STREAM_CHUNK_B64) return "err:分片太大";
            try {
                byte[] chunk = android.util.Base64.decode(base64, android.util.Base64.DEFAULT);
                streamOut.write(chunk);
                streamBytes += chunk.length;
                return "ok";
            } catch (Throwable t) {
                abort();
                return "err:" + (t.getMessage() == null ? "写临时文件失败" : t.getMessage());
            }
        }

        @android.webkit.JavascriptInterface
        public synchronized String finish() {
            if (streamOut == null || streamFile == null) return "err:没有开始导出";
            try {
                streamOut.flush();
                streamOut.close();
            } catch (Throwable t) {
                abort();
                return "err:收尾失败";
            }
            streamOut = null;
            pendingStreamName = streamName;
            pendingStreamMime = streamMime;
            pendingStreamFile = streamFile;
            streamFile = null;
            runOnUiThread(() -> {
                try {
                    android.content.Intent i = new android.content.Intent(
                            android.content.Intent.ACTION_CREATE_DOCUMENT);
                    i.addCategory(android.content.Intent.CATEGORY_OPENABLE);
                    i.setType(pendingStreamMime);
                    i.putExtra(android.content.Intent.EXTRA_TITLE, pendingStreamName);
                    startActivityForResult(i, REQ_SAVE_STREAM);
                } catch (Throwable t) {
                    deletePendingStream();
                    say("打不开系统的保存窗口");
                }
            });
            return "ok";
        }

        @android.webkit.JavascriptInterface
        public synchronized void abort() {
            if (streamOut != null) {
                try { streamOut.close(); } catch (Throwable ignored) { }
                streamOut = null;
            }
            if (streamFile != null) {
                try { streamFile.delete(); } catch (Throwable ignored) { }
                streamFile = null;
            }
            streamBytes = 0;
        }

        @android.webkit.JavascriptInterface
        public synchronized long bytes() {
            return streamBytes;
        }

        @android.webkit.JavascriptInterface
        public String platform() {
            return "android";
        }

        // P336：标题页「退出」走这条；网页侧 window.close() 在 WebView 里不生效。
        @android.webkit.JavascriptInterface
        public void exit() {
            runOnUiThread(new Runnable() {
                @Override public void run() { finish(); }
            });
        }

        // P136：导出落地后直接「发给朋友」。WebView 没有系统分享面板，只能由 Java 走
        // ACTION_SEND。文件先写进应用私有 cache/exports/，再用 FileProvider 转 content://
        // —— file:// URI 在 Android 7+ 会被系统拒掉（FileUriExposedException）。
        @android.webkit.JavascriptInterface
        public void share(final String filename, final String mime, final String base64) {
            if (base64 == null || base64.isEmpty()) {
                say("没内容可发");
                return;
            }
            if (base64.length() > MAX_SAVE_B64_CHARS) {
                say("成品太大（" + (base64.length() / 1024 / 1024) + " MB），先精简素材再分享");
                return;
            }
            // 解码放在桥线程，写文件再起后台线程；只有拉起分享面板回主线程。
            final byte[] bytes;
            try {
                bytes = android.util.Base64.decode(base64, android.util.Base64.DEFAULT);
            } catch (Throwable t) {
                say("分享内容坏了");
                return;
            }
            // 解码、写文件都不回 UI 线程：几十 MB 的成品在主线程写 cache，
            // 低端机会直接 ANR，表现就是“点了发给朋友，界面卡死，最后被系统杀掉”。
            new Thread(() -> {
                String safe = (filename == null || filename.isEmpty()) ? "myonl.html" : filename;
                java.io.File file = new java.io.File(new java.io.File(getCacheDir(), "exports"), safe);
                try {
                    java.io.File dir = file.getParentFile();
                    if (dir != null && !dir.exists()) dir.mkdirs();
                    try (java.io.FileOutputStream out = new java.io.FileOutputStream(file)) {
                        out.write(bytes);
                        out.flush();
                    }
                } catch (Throwable t) {
                    runOnUiThread(() -> say("分享文件没写出来：" + t.getMessage()));
                    return;
                }
                runOnUiThread(() -> {
                    try {
                        android.net.Uri uri = androidx.core.content.FileProvider.getUriForFile(
                                MainActivity.this, AUTHORITY, file);
                        android.content.Intent i = new android.content.Intent(
                                android.content.Intent.ACTION_SEND);
                        i.setType(mime == null || mime.isEmpty() ? "text/html" : mime);
                        i.putExtra(android.content.Intent.EXTRA_STREAM, uri);
                        i.addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                        android.content.Intent chooser = android.content.Intent.createChooser(
                                i, "把这份 MYONL 成品发给朋友");
                        chooser.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(chooser);
                    } catch (Throwable t) {
                        say("分享没打开：" + t.getMessage());
                    }
                });
            }, "myonl-share").start();
        }
    }

    private void deletePendingStream() {
        java.io.File f = pendingStreamFile;
        pendingStreamFile = null;
        try {
            if (f != null) f.delete();
        } catch (Throwable ignored) { }
    }

    private void say(String msg) {
        try {
            android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_SHORT).show();
        } catch (Throwable ignored) { }
    }

    /** 页面弹窗的统一外壳：跟播放器的深色底一致，别让一行浅色系统框突然跳出来。 */
    private android.app.AlertDialog.Builder buildDialog() {
        return new android.app.AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert);
    }

    private static final int REQ_PICK = 1002;
    private android.webkit.ValueCallback<android.net.Uri[]> pendingPick;

    /**
     * 网页里的 {@code <input type=file>} 点了要能弹出系统选择器。
     *
     * WebView 默认不实现这个回调：页面 `.click()` 之后既不弹窗也不报错，就是"点了没反应"。
     * 网页那边以前因此对安卓用户直接说"这台手机换不了"，其实缺的就是这里。
     */
    private boolean showPicker(android.webkit.ValueCallback<android.net.Uri[]> cb,
                               android.webkit.WebChromeClient.FileChooserParams params) {
        if (pendingPick != null) { pendingPick.onReceiveValue(null); pendingPick = null; }
        pendingPick = cb;
        android.content.Intent i = null;
        try {
            if (params != null) i = params.createIntent();
        } catch (Throwable ignored) { }
        if (i == null) {
            i = new android.content.Intent(android.content.Intent.ACTION_GET_CONTENT);
            i.addCategory(android.content.Intent.CATEGORY_OPENABLE);
            i.setType("*/*");
        }
        try {
            startActivityForResult(i, REQ_PICK);
            return true;
        } catch (Throwable t) {
            pendingPick = null;
            say("手机上没有能选文件的 App");
            return false;
        }
    }

    @Override
    protected void onActivityResult(int req, int res, android.content.Intent data) {
        super.onActivityResult(req, res, data);
        if (req == REQ_PICK) {
            android.net.Uri[] out = null;
            if (res == RESULT_OK && data != null) {
                android.content.ClipData clip = data.getClipData();
                if (clip != null && clip.getItemCount() > 0) {
                    out = new android.net.Uri[clip.getItemCount()];
                    for (int k = 0; k < clip.getItemCount(); k++) out[k] = clip.getItemAt(k).getUri();
                } else if (data.getData() != null) {
                    out = new android.net.Uri[]{data.getData()};
                }
            }
            android.webkit.ValueCallback<android.net.Uri[]> cb = pendingPick;
            pendingPick = null;
            if (cb != null) cb.onReceiveValue(out);
            if (out == null) say("没有选文件");
            return;
        }
        if (req == REQ_SAVE_STREAM) {
            java.io.File src = pendingStreamFile;
            String name = pendingStreamName;
            pendingStreamName = null;
            pendingStreamMime = null;
            pendingStreamFile = null;
            if (res != RESULT_OK || data == null || data.getData() == null) {
                if (src != null) src.delete();
                say("没有保存");
                return;
            }
            if (src == null || !src.isFile()) {
                say("临时文件没了，重新导出一次");
                return;
            }
            try (java.io.InputStream in = new java.io.FileInputStream(src);
                 java.io.OutputStream out = getContentResolver().openOutputStream(data.getData())) {
                if (out == null) { say("写不进去"); return; }
                byte[] buf = new byte[1024 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                out.flush();
                say("已保存到手机：" + name);
            } catch (Throwable t) {
                say("写入失败：" + t.getMessage());
            } finally {
                try { src.delete(); } catch (Throwable ignored) { }
            }
            return;
        }
        if (req != REQ_SAVE) return;
        if (res != RESULT_OK || data == null || data.getData() == null) {
            say("没有保存");
            pendingB64 = null;     // 用户取消就要立刻松手，别一直占着几十 MB
            return;
        }
        if (pendingB64 == null) {
            say("没有待存的内容");
            return;
        }
        // 解码和写文件都不放 UI 线程：几十 MB 的 base64 在主线程里解，
        // 低端机会直接 ANR，表现就是“点了保存，界面卡住，然后被系统杀掉”。
        final String b64 = pendingB64;
        final String name = pendingName;
        final android.net.Uri target = data.getData();
        pendingB64 = null;
        pendingName = null;
        new Thread(() -> {
            byte[] bytes;
            try {
                bytes = android.util.Base64.decode(b64, android.util.Base64.DEFAULT);
            } catch (Throwable t) {
                runOnUiThread(() -> say("内容坏了，没写进去"));
                return;
            }
            try (java.io.OutputStream out = getContentResolver().openOutputStream(target)) {
                if (out == null) {
                    runOnUiThread(() -> say("写不进去"));
                    return;
                }
                out.write(bytes);
                out.flush();
                runOnUiThread(() -> say("已保存到手机：" + name));
            } catch (Throwable t) {
                runOnUiThread(() -> say("写入失败：" + t.getMessage()));
            }
        }, "myonl-save").start();
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        WindowCompat.setDecorFitsSystemWindows(getWindow(), false);

        web = new WebView(this);
        web.setBackgroundColor(0xFF04060C);

        // 关键：状态栏和导航栏是被 hideBars() 主动藏掉的，所以 systemBars 的 inset 常常是 0；
        // 而底部那根手势条**不会跟着藏**，它一直浮在页面最下面吃掉点击 —— 表现的正是
        // "按钮看得见、按不到"。systemGestures 报的才是这条手势区域，即使栏藏了也有效。
        // 顶部同理：无刘海的机器全靠 systemBars（藏了就是 0，顶到边正好），有刘海的靠 cutout。
        // 横屏时挖孔跑到左边/右边，cutout 报的才是 left/right —— 只处理 top/bottom 会让侧边挖孔压住内容。
        ViewCompat.setOnApplyWindowInsetsListener(web, (v, wi) -> {
            androidx.core.graphics.Insets bars = wi.getInsets(WindowInsetsCompat.Type.systemBars());
            androidx.core.graphics.Insets cut = wi.getInsets(WindowInsetsCompat.Type.displayCutout());
            androidx.core.graphics.Insets ges = wi.getInsets(WindowInsetsCompat.Type.systemGestures());
            int t = Math.max(bars.top, cut.top);
            int b = Math.max(bars.bottom, Math.max(ges.bottom, cut.bottom));
            int l = Math.max(bars.left, cut.left);
            int r = Math.max(bars.right, cut.right);
            v.setPadding(l, t, r, b);
            return wi;
        });

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);   // BGM 要能自己起
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setTextZoom(100);

        // 只给"保存文件"这一个能力：页面本身来自 appassets（自家 asset），不加载外部站点，
        // 所以这里开接口是收得住口的 —— 页面能调到的只有 save/platform 两个方法。
        web.addJavascriptInterface(new SaveBridge(), "__MYONLSave");

        final WebViewAssetLoader loader = new WebViewAssetLoader.Builder()
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();

        web.setWebViewClient(new WebViewClientCompat() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                return loader.shouldInterceptRequest(req.getUrl());
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                // 冷启动时分享进来的文件早就读好了，等页面能跑 JS 了再递过去
                flushShare();
                // WebView 本体已经按挖孔让过位（见 setOnApplyWindowInsetsListener），
                // 告诉页面别再自己加一遍顶部安全带，否则顶出双倍空白。
                view.evaluateJavascript(
                        "document.documentElement.classList.add('native-shell');"
                                + "window.__MYONL_CAN_PICK=true;", null);
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest req,
                                        androidx.webkit.WebResourceErrorCompat err) {
                // 主页没加载出来不能只留一片黑屏：玩家只会以为 App 坏了
                // 注意：第三个参数必须是 WebResourceErrorCompat。
                // WebViewClientCompat 里 (WebView, WebResourceRequest, WebResourceError)
                // 那个重载是 final（它只负责转调本方法），照着写会直接编译失败。
                if (req != null && req.isForMainFrame()) {
                    say("界面没加载出来，重开一次试试");
                }
            }
        });

        // 没有 WebChromeClient，页面里的 alert / confirm / prompt 会被 WebView 直接吞掉 ——
        // 不弹窗、不报错、直接返回 undefined。播放器「导入备份」那一步用的是 confirm，
        // 结果就是点了没反应，玩家以为导入成功了其实什么都没发生。
        web.setWebChromeClient(new android.webkit.WebChromeClient() {
            @Override
            public boolean onJsAlert(WebView view, String url, String message,
                                     android.webkit.JsResult result) {
                buildDialog().setMessage(message)
                        .setPositiveButton("知道了", (d, w) -> result.confirm())
                        .setOnCancelListener(d -> result.confirm())
                        .show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView view, String url, String message,
                                       android.webkit.JsResult result) {
                buildDialog().setMessage(message)
                        .setPositiveButton("确定", (d, w) -> result.confirm())
                        .setNegativeButton("取消", (d, w) -> result.cancel())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }

            @Override
            public boolean onJsPrompt(WebView view, String url, String message,
                                      String defaultValue, android.webkit.JsPromptResult result) {
                android.widget.EditText input = new android.widget.EditText(MainActivity.this);
                input.setText(defaultValue == null ? "" : defaultValue);
                buildDialog().setMessage(message)
                        .setView(input)
                        .setPositiveButton("确定", (d, w) -> result.confirm(input.getText().toString()))
                        .setNegativeButton("取消", (d, w) -> result.cancel())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }

            @Override
            public boolean onShowFileChooser(WebView view,
                                            android.webkit.ValueCallback<android.net.Uri[]> cb,
                                            android.webkit.WebChromeClient.FileChooserParams params) {
                return showPicker(cb, params);
            }
        });

        setContentView(web, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        hideBars();
        ingest(getIntent());
        web.loadUrl(START_URL);
    }

    // ---------- 从别的 App 分享文件进来 ----------
    // 素材库住在网页的 IndexedDB 里，Java 这边只能把文件递过去。
    // 走 base64 直推 JS 是最短的一条路：不用再开 file:// 或自定义 scheme 的第二套入口。
    // 单个 24MB 封顶 —— 再大一个 JS 字符串就能把 WebView 压崩，宁可在门口拒掉并说清楚。
    private static final long MAX_SHARE_BYTES = 24L * 1024 * 1024;
    private final java.util.ArrayDeque<String> shareQueue = new java.util.ArrayDeque<>();

    private void ingest(android.content.Intent it) {
        if (it == null) return;
        String act = it.getAction();
        if (act == null) return;
        // P136：别人用「用 MYONL 打开」发来的作品文件。以前壳只接 SEND 的图片音频，
        // VIEW 进来直接被丢掉，文件打不开。
        if (android.content.Intent.ACTION_VIEW.equals(act)) {
            ingestView(it);
            return;
        }
        if (!android.content.Intent.ACTION_SEND.equals(act)
                && !android.content.Intent.ACTION_SEND_MULTIPLE.equals(act)) return;

        java.util.ArrayList<android.net.Uri> uris = new java.util.ArrayList<>();
        if (android.content.Intent.ACTION_SEND.equals(act)) {
            android.net.Uri u = it.getParcelableExtra(android.content.Intent.EXTRA_STREAM);
            if (u != null) uris.add(u);
        } else {
            java.util.ArrayList<android.net.Uri> many =
                    it.getParcelableArrayListExtra(android.content.Intent.EXTRA_STREAM);
            if (many != null) uris.addAll(many);
        }
        if (uris.isEmpty()) return;

        org.json.JSONArray arr = new org.json.JSONArray();
        for (android.net.Uri u : uris) {
            try {
                String type = getContentResolver().getType(u);
                if (type == null) continue;
                if (!type.startsWith("image/") && !type.startsWith("audio/")) continue;
                byte[] raw = readCapped(u);
                if (raw == null) continue;
                org.json.JSONObject o = new org.json.JSONObject();
                o.put("name", guessName(type));
                o.put("type", type);
                o.put("dataUrl", "data:" + type + ";base64,"
                        + android.util.Base64.encodeToString(raw, android.util.Base64.NO_WRAP));
                arr.put(o);
            } catch (Throwable ignored) {
                // 单个文件坏了不该连累其他几个，跳过继续
            }
        }
        if (arr.length() == 0) return;
        shareQueue.add("window.__MYONLShareReceive && window.__MYONLShareReceive(" + arr + ")");
        flushShare();
    }

    private byte[] readCapped(android.net.Uri u) throws java.io.IOException {
        try (java.io.InputStream in = getContentResolver().openInputStream(u)) {
            if (in == null) return null;
            java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) {
                bo.write(buf, 0, n);
                // 边读边卡：不读完全程才判断，免得一个视频先把内存吃光
                if (bo.size() > MAX_SHARE_BYTES) return null;
            }
            return bo.toByteArray();
        }
    }

    // P136：接住「用本应用打开」的作品文件，接已有导入链路：
    //   .json 作品库备份 -> window.__myonlImportLib（恢复作品 + 素材）
    //   .gal 单剧本      -> 封成作品库 JSON，走同一条 __myonlImportLib
    //   .html 成品       -> 推给素材接收回调并提示（成品直玩链路不在本次范围）
    private void ingestView(android.content.Intent it) {
        android.net.Uri uri = it.getData();
        if (uri == null) return;
        byte[] raw;
        try {
            raw = readCapped(uri);
        } catch (Throwable t) {
            say("这个文件读不出来");
            return;
        }
        if (raw == null) { say("文件太大或读不动，最多收 " + (MAX_SHARE_BYTES / 1024 / 1024) + " MB"); return; }

        String name = guessName(it.getType(), uri);
        String lower = name.toLowerCase(java.util.Locale.ROOT);
        String mime = it.getType();
        if (mime == null) mime = "application/octet-stream";

        if (lower.endsWith(".json") || mime.contains("json")) {
            String text;
            try { text = new String(raw, "UTF-8"); }
            catch (Throwable t) { say("备份文件不是文本，打不开"); return; }
            shareQueue.add("(window.__myonlImportLib ? window.__myonlImportLib("
                    + org.json.JSONObject.quote(text) + ") : Promise.resolve(false))"
                    + ".then(function(ok){});");
            flushShare();
            return;
        }
        if (lower.endsWith(".gal") || "text/plain".equals(mime)) {
            String text;
            try { text = new String(raw, "UTF-8"); }
            catch (Throwable t) { say("剧本不是文本，打不开"); return; }
            String base = name.replaceAll("\\.[^.]+$", "");
            org.json.JSONObject proj = new org.json.JSONObject();
            try {
                proj.put("name", base.isEmpty() ? "从文件打开的作品" : base);
                proj.put("text", text);
                long nowSec = System.currentTimeMillis() / 1000;
                proj.put("ctime", nowSec);
                proj.put("mtime", nowSec);
                org.json.JSONArray arr = new org.json.JSONArray();
                arr.put(proj);
                org.json.JSONObject lib = new org.json.JSONObject();
                lib.put("myonl", "lib");
                lib.put("v", 1);
                lib.put("projects", arr);
                shareQueue.add("(window.__myonlImportLib ? window.__myonlImportLib("
                        + org.json.JSONObject.quote(lib.toString()) + ") : Promise.resolve(false))"
                        + ".then(function(ok){});");
            } catch (Throwable t) {
                say("剧本封装备份失败");
                return;
            }
            flushShare();
            return;
        }
        if (lower.endsWith(".html") || mime.contains("html")) {
            String b64 = android.util.Base64.encodeToString(raw, android.util.Base64.NO_WRAP);
            shareQueue.add("window.__MYONLShareReceive && window.__MYONLShareReceive("
                    + "[{name:" + org.json.JSONObject.quote(name)
                    + ",type:" + org.json.JSONObject.quote(mime)
                    + ",dataUrl:\"data:" + mime + ";base64," + b64 + "\"}]);");
            say("收到一份成品 HTML；在作品库里查看，试玩入口见内置示例");
            flushShare();
            return;
        }
        say("这种文件 MYONL 打不开（" + mime + "）");
    }

    private String guessName(String type, android.net.Uri uri) {
        String fromUri = (uri != null) ? uri.getLastPathSegment() : null;
        if (fromUri != null && !fromUri.isEmpty()) return fromUri;
        return guessName(type);
    }
    private String guessName(String type) {
        String ext = "dat";
        int slash = type.indexOf('/');
        if (slash >= 0 && slash + 1 < type.length()) ext = type.substring(slash + 1);
        if ("mpeg".equals(ext)) ext = "mp3";
        if ("x-wav".equals(ext) || "wave".equals(ext)) ext = "wav";
        if ("x-m4a".equals(ext)) ext = "m4a";
        if ("jpeg".equals(ext)) ext = "jpg";
        return "分享_" + (System.currentTimeMillis() % 100000) + "." + ext;
    }

    private void flushShare() {
        if (web == null) return;
        while (!shareQueue.isEmpty()) {
            web.evaluateJavascript(shareQueue.poll(), null);
        }
    }

    @Override
    protected void onNewIntent(android.content.Intent it) {
        super.onNewIntent(it);
        setIntent(it);
        ingest(it);   // singleTask：App 已经开着时再从相册分享，走这条
    }

    private void hideBars() {
        WindowInsetsControllerCompat c =
                WindowCompat.getInsetsController(getWindow(), getWindow().getDecorView());
        c.hide(WindowInsetsCompat.Type.systemBars());
        c.setSystemBarsBehavior(
                WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
    }

    @Override
    public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        // 下拉通知栏/切出去回来之后，系统会把栏还回来，这里再收一次
        if (focused) hideBars();
    }

    @Override
    protected void onResume() {
        super.onResume();
        hideBars();
        if (web != null) web.onResume();
    }

    @Override
    protected void onPause() {
        if (web != null) web.onPause();
        super.onPause();
    }

    @Override
    public void onBackPressed() {
        // 先让游戏自己处理（关面板 / 开菜单），它说不用才退出 Activity
        if (web == null) {
            finish();
            return;
        }
        // 第二次按返回：不陪 WebView 继续等，直接退，避免“卡在某一页出不去”。
        if (backPending) {
            backPending = false;
            web.removeCallbacks(backTimeout);
            finish();
            return;
        }
        backPending = true;
        try {
            web.postDelayed(backTimeout, 900);
            web.evaluateJavascript(
                    "(window.myonlBack && window.myonlBack()) ? '1' : '0'",
                    value -> {
                        if (web != null) web.removeCallbacks(backTimeout);
                        if (!backPending) return;
                        backPending = false;
                        if (value == null || !value.contains("1")) finish();
                    });
        } catch (Throwable t) {
            // WebView 已经销毁/渲染进程挂了：别在这里再抛一次，直接退。
            backPending = false;
            finish();
        }
    }

    @Override
    protected void onDestroy() {
        // 反复进出 App 时把 WebView 真正拆掉，否则 WebView/JS 堆会一代代攒着，
        // 低端机上表现为越用越卡，最后灰屏或闪退。
        if (web != null) {
            try {
                web.removeCallbacks(backTimeout);
                web.stopLoading();
                web.loadUrl("about:blank");
                web.clearHistory();
                ViewGroup parent = (ViewGroup) web.getParent();
                if (parent != null) parent.removeView(web);
                web.removeAllViews();
                web.destroy();
            } catch (Throwable ignored) { }
            web = null;
        }
        super.onDestroy();
    }
}
