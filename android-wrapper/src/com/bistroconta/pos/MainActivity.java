package com.bistroconta.pos;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.print.PrintAttributes;
import android.print.PrintDocumentAdapter;
import android.print.PrintManager;
import android.util.Base64;
import android.util.Log;
import android.view.KeyEvent;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.DownloadListener;
import android.webkit.JavascriptInterface;
import android.webkit.JsPromptResult;
import android.webkit.JsResult;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.Toast;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.HashMap;
import java.util.Map;

public class MainActivity extends Activity {
    private static final String TAG = "BistroConta";
    private static final String LOCAL_ORIGIN = "https://localhost";
    private static final int REQUEST_FILE_CHOOSER = 1001;
    private static final int REQUEST_CREATE_DOCUMENT = 1002;
    private static final int REQUEST_CAMERA_PERMISSION = 1003;

    private WebView webView;
    private ValueCallback<Uri[]> filePathCallback;
    private PermissionRequest pendingPermissionRequest;

    private byte[] pendingSaveBytes;
    private String pendingSaveFilename;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().setFlags(
            WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED,
            WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED
        );

        webView = new WebView(this);
        webView.setClickable(true);
        webView.setFocusable(true);
        webView.setFocusableInTouchMode(true);
        setContentView(webView);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(true);
        settings.setAllowFileAccessFromFileURLs(true);
        settings.setAllowUniversalAccessFromFileURLs(true);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        settings.setSupportZoom(false);
        settings.setDisplayZoomControls(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(true);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);
        if (Build.VERSION.SDK_INT >= 17) {
            settings.setMediaPlaybackRequiresUserGesture(false);
        }
        if (Build.VERSION.SDK_INT >= 21) {
            settings.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        }

        // Expose native Android bridge to JS as window.BistroNative
        webView.addJavascriptInterface(new BistroNativeBridge(), "BistroNative");

        // Handle direct browser downloads (data: URIs or external HTTP downloads)
        webView.setDownloadListener(new DownloadListener() {
            @Override
            public void onDownloadStart(String url, String userAgent, String contentDisposition, String mimeType, long contentLength) {
                if (url == null) return;
                if (url.startsWith("data:")) {
                    String fname = URLUtil.guessFileName(url, contentDisposition, mimeType);
                    saveBase64Internal(url, fname, mimeType);
                } else if (url.startsWith("http://") || url.startsWith("https://")) {
                    openExternalUrlInternal(url);
                }
            }
        });

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                if (Build.VERSION.SDK_INT >= 21 && request != null && request.getUrl() != null) {
                    WebResourceResponse res = interceptAssetRequest(request.getUrl());
                    if (res != null) return res;
                }
                return super.shouldInterceptRequest(view, request);
            }

            @Override
            @SuppressWarnings("deprecation")
            public WebResourceResponse shouldInterceptRequest(WebView view, String url) {
                if (url != null) {
                    WebResourceResponse res = interceptAssetRequest(Uri.parse(url));
                    if (res != null) return res;
                }
                return super.shouldInterceptRequest(view, url);
            }

            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                if (Build.VERSION.SDK_INT >= 21 && request != null && request.getUrl() != null) {
                    return handleUrlNavigation(request.getUrl().toString());
                }
                return false;
            }

            @Override
            @SuppressWarnings("deprecation")
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return handleUrlNavigation(url);
            }

            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                if (handler != null) {
                    handler.proceed();
                }
            }

            @Override
            @SuppressWarnings("deprecation")
            public void onReceivedError(WebView view, int errorCode, String description, String failingUrl) {
                Log.e(TAG, "WebView error: " + errorCode + " - " + description + " (URI: " + failingUrl + ")");
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage cm) {
                if (cm != null) {
                    Log.d("BistroConta_JS", cm.message() + " [" + cm.sourceId() + " at " + cm.lineNumber() + "]");
                }
                return true;
            }

            @Override
            public boolean onShowFileChooser(WebView webView, ValueCallback<Uri[]> filePathCallbackArg, FileChooserParams fileChooserParams) {
                if (filePathCallback != null) {
                    try {
                        filePathCallback.onReceiveValue(null);
                    } catch (Throwable ignored) {}
                    filePathCallback = null;
                }
                filePathCallback = filePathCallbackArg;

                boolean allowMultiple = false;
                boolean imagesOnly = false;
                if (fileChooserParams != null) {
                    allowMultiple = (fileChooserParams.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                    String[] accepts = fileChooserParams.getAcceptTypes();
                    if (accepts != null && accepts.length > 0) {
                        boolean allImg = true;
                        boolean hasAny = false;
                        for (String a : accepts) {
                            if (a == null) continue;
                            String trimmed = a.trim().toLowerCase();
                            if (trimmed.isEmpty()) continue;
                            hasAny = true;
                            if (!trimmed.startsWith("image/")) {
                                allImg = false;
                                break;
                            }
                        }
                        imagesOnly = hasAny && allImg;
                    }
                }

                try {
                    Intent contentIntent = new Intent(Intent.ACTION_GET_CONTENT);
                    contentIntent.addCategory(Intent.CATEGORY_OPENABLE);
                    contentIntent.setType(imagesOnly ? "image/*" : "*/*");
                    if (allowMultiple) {
                        contentIntent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                    }
                    Intent chooser = Intent.createChooser(contentIntent, "Seleccionar archivo");
                    startActivityForResult(chooser, REQUEST_FILE_CHOOSER);
                    return true;
                } catch (Throwable t) {
                    Log.e(TAG, "Error launching file chooser", t);
                    if (filePathCallback != null) {
                        try {
                            filePathCallback.onReceiveValue(null);
                        } catch (Throwable ignored) {}
                        filePathCallback = null;
                    }
                    showToast("No se pudo abrir el selector de archivos");
                    return false;
                }
            }

            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                if (Build.VERSION.SDK_INT < 21 || request == null) return;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        String[] resources = request.getResources();
                        boolean needsCamera = false;
                        if (resources != null) {
                            for (String r : resources) {
                                if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(r)) {
                                    needsCamera = true;
                                    break;
                                }
                            }
                        }
                        if (needsCamera && Build.VERSION.SDK_INT >= 23) {
                            if (checkSelfPermission("android.permission.CAMERA") != PackageManager.PERMISSION_GRANTED) {
                                pendingPermissionRequest = request;
                                requestPermissions(new String[]{"android.permission.CAMERA"}, REQUEST_CAMERA_PERMISSION);
                                return;
                            }
                        }
                        try {
                            request.grant(resources);
                        } catch (Throwable t) {
                            Log.w(TAG, "Permission grant notice", t);
                        }
                    }
                });
            }

            @Override
            public boolean onJsAlert(WebView view, String url, String message, final JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                    .setTitle("BistroConta")
                    .setMessage(message)
                    .setPositiveButton(android.R.string.ok, new DialogInterface.OnClickListener() {
                        @Override
                        public void onClick(DialogInterface dialog, int which) {
                            result.confirm();
                        }
                    })
                    .setOnCancelListener(new DialogInterface.OnCancelListener() {
                        @Override
                        public void onCancel(DialogInterface dialog) {
                            result.cancel();
                        }
                    })
                    .create()
                    .show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView view, String url, String message, final JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                    .setTitle("BistroConta")
                    .setMessage(message)
                    .setPositiveButton(android.R.string.ok, new DialogInterface.OnClickListener() {
                        @Override
                        public void onClick(DialogInterface dialog, int which) {
                            result.confirm();
                        }
                    })
                    .setNegativeButton(android.R.string.cancel, new DialogInterface.OnClickListener() {
                        @Override
                        public void onClick(DialogInterface dialog, int which) {
                            result.cancel();
                        }
                    })
                    .setOnCancelListener(new DialogInterface.OnCancelListener() {
                        @Override
                        public void onCancel(DialogInterface dialog) {
                            result.cancel();
                        }
                    })
                    .create()
                    .show();
                return true;
            }

            @Override
            public boolean onJsPrompt(WebView view, String url, String message, String defaultValue, final JsPromptResult result) {
                final EditText input = new EditText(MainActivity.this);
                if (defaultValue != null) {
                    input.setText(defaultValue);
                }
                new AlertDialog.Builder(MainActivity.this)
                    .setTitle("BistroConta")
                    .setMessage(message)
                    .setView(input)
                    .setPositiveButton(android.R.string.ok, new DialogInterface.OnClickListener() {
                        @Override
                        public void onClick(DialogInterface dialog, int which) {
                            result.confirm(input.getText().toString());
                        }
                    })
                    .setNegativeButton(android.R.string.cancel, new DialogInterface.OnClickListener() {
                        @Override
                        public void onClick(DialogInterface dialog, int which) {
                            result.cancel();
                        }
                    })
                    .setOnCancelListener(new DialogInterface.OnCancelListener() {
                        @Override
                        public void onCancel(DialogInterface dialog) {
                            result.cancel();
                        }
                    })
                    .create()
                    .show();
                return true;
            }
        });

        webView.loadUrl(LOCAL_ORIGIN + "/index.html");
    }

    private boolean handleUrlNavigation(String url) {
        if (url == null || url.isEmpty()) return false;
        String lower = url.toLowerCase();
        if (lower.startsWith("https://localhost")
            || lower.startsWith("http://localhost")
            || lower.startsWith("http://127.0.0.1")
            || lower.startsWith("https://127.0.0.1")
            || lower.startsWith("https://appassets.androidplatform.net")
            || lower.startsWith("file://")
            || lower.startsWith("about:")
            || lower.startsWith("javascript:")
            || lower.startsWith("blob:")
            || lower.startsWith("data:")) {
            return false;
        }
        if (lower.startsWith("whatsapp:")
            || lower.startsWith("https://api.whatsapp.com")
            || lower.startsWith("https://wa.me")
            || lower.startsWith("mailto:")
            || lower.startsWith("tel:")
            || lower.startsWith("sms:")
            || lower.startsWith("intent:")
            || lower.startsWith("http://")
            || lower.startsWith("https://")) {
            openExternalUrlInternal(url);
            return true;
        }
        return false;
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQUEST_FILE_CHOOSER) {
            if (filePathCallback != null) {
                Uri[] results = null;
                if (resultCode == Activity.RESULT_OK && data != null) {
                    ClipData clipData = data.getClipData();
                    if (clipData != null && clipData.getItemCount() > 0) {
                        int count = clipData.getItemCount();
                        results = new Uri[count];
                        for (int i = 0; i < count; i++) {
                            results[i] = clipData.getItemAt(i).getUri();
                        }
                    } else if (data.getData() != null) {
                        results = new Uri[]{ data.getData() };
                    } else if (data.getDataString() != null) {
                        results = new Uri[]{ Uri.parse(data.getDataString()) };
                    }
                }
                try {
                    filePathCallback.onReceiveValue(results);
                } catch (Throwable t) {
                    Log.e(TAG, "Error delivering file chooser result", t);
                }
                filePathCallback = null;
            }
            return;
        }

        if (requestCode == REQUEST_CREATE_DOCUMENT) {
            byte[] bytesToWrite = pendingSaveBytes;
            String savedName = pendingSaveFilename;
            pendingSaveBytes = null;
            pendingSaveFilename = null;
            if (resultCode == Activity.RESULT_OK && data != null && data.getData() != null && bytesToWrite != null) {
                OutputStream os = null;
                try {
                    os = getContentResolver().openOutputStream(data.getData());
                    if (os != null) {
                        os.write(bytesToWrite);
                        os.flush();
                        showToast("Archivo guardado: " + (savedName != null ? savedName : "descarga"));
                    }
                } catch (Throwable t) {
                    Log.e(TAG, "Error saving document via SAF", t);
                    showToast("Error al guardar archivo");
                } finally {
                    if (os != null) {
                        try { os.close(); } catch (IOException ignored) {}
                    }
                }
            }
            return;
        }

        super.onActivityResult(requestCode, resultCode, data);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        if (requestCode == REQUEST_CAMERA_PERMISSION && pendingPermissionRequest != null) {
            final PermissionRequest req = pendingPermissionRequest;
            pendingPermissionRequest = null;
            boolean granted = grantResults != null && grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED;
            try {
                if (granted && Build.VERSION.SDK_INT >= 21) {
                    req.grant(req.getResources());
                } else if (Build.VERSION.SDK_INT >= 21) {
                    req.deny();
                    showToast("Permiso de cámara denegado");
                }
            } catch (Throwable t) {
                Log.w(TAG, "Error resolving camera permission", t);
            }
            return;
        }
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
    }

    private WebResourceResponse interceptAssetRequest(Uri uri) {
        if (uri == null) return null;
        String scheme = uri.getScheme();
        String host = uri.getHost();
        boolean isLocal = false;
        if ("localhost".equalsIgnoreCase(host)
            || "127.0.0.1".equals(host)
            || "appassets.androidplatform.net".equalsIgnoreCase(host)) {
            isLocal = true;
        } else if ("file".equalsIgnoreCase(scheme)) {
            String fullPath = uri.getPath();
            if (fullPath != null && fullPath.contains("android_asset/")) {
                isLocal = true;
            }
        }
        if (!isLocal) return null;

        String path = uri.getPath();
        if (path == null || path.isEmpty() || "/".equals(path)) {
            path = "index.html";
        } else {
            if (path.contains("android_asset/")) {
                path = path.substring(path.indexOf("android_asset/") + "android_asset/".length());
            }
            while (path.startsWith("/")) {
                path = path.substring(1);
            }
            if (path.startsWith("www/")) {
                path = path.substring(4);
            }
            if (path.isEmpty()) {
                path = "index.html";
            }
        }

        String assetPath = "www/" + path;
        InputStream stream = null;
        try {
            stream = getAssets().open(assetPath);
        } catch (IOException e) {
            if (!path.contains(".")) {
                try {
                    assetPath = "www/index.html";
                    path = "index.html";
                    stream = getAssets().open(assetPath);
                } catch (IOException ex) {
                    Log.e(TAG, "Failed to load fallback index.html", ex);
                    return null;
                }
            } else {
                Log.w(TAG, "Asset not found: " + assetPath);
                return null;
            }
        }

        String mimeType = getMimeType(path);
        String encoding = (mimeType.startsWith("text/") || mimeType.equals("application/javascript") || mimeType.equals("application/json") || mimeType.equals("image/svg+xml"))
            ? "UTF-8"
            : null;

        Map<String, String> headers = new HashMap<String, String>();
        headers.put("Access-Control-Allow-Origin", "*");
        headers.put("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
        headers.put("Access-Control-Allow-Headers", "*");
        headers.put("Cache-Control", "no-cache");

        if (Build.VERSION.SDK_INT >= 21) {
            return new WebResourceResponse(mimeType, encoding, 200, "OK", headers, stream);
        }
        return new WebResourceResponse(mimeType, encoding, stream);
    }

    private String getMimeType(String path) {
        if (path == null) return "application/octet-stream";
        String lower = path.toLowerCase();
        if (lower.endsWith(".html") || lower.endsWith(".htm")) return "text/html";
        if (lower.endsWith(".js") || lower.endsWith(".mjs")) return "application/javascript";
        if (lower.endsWith(".css")) return "text/css";
        if (lower.endsWith(".json") || lower.endsWith(".map")) return "application/json";
        if (lower.endsWith(".png")) return "image/png";
        if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg";
        if (lower.endsWith(".gif")) return "image/gif";
        if (lower.endsWith(".svg")) return "image/svg+xml";
        if (lower.endsWith(".webp")) return "image/webp";
        if (lower.endsWith(".ico")) return "image/x-icon";
        if (lower.endsWith(".woff2")) return "font/woff2";
        if (lower.endsWith(".woff")) return "font/woff";
        if (lower.endsWith(".ttf")) return "font/ttf";
        if (lower.endsWith(".txt")) return "text/plain";
        if (lower.endsWith(".pdf")) return "application/pdf";
        if (lower.endsWith(".csv")) return "text/csv";
        return "application/octet-stream";
    }

    private String sanitizeFilename(String filename, String mimeType) {
        String name = (filename == null) ? "" : filename.trim();
        if (name.isEmpty()) {
            name = "BistroConta_" + System.currentTimeMillis();
            if (mimeType != null) {
                String m = mimeType.toLowerCase();
                if (m.contains("pdf")) name += ".pdf";
                else if (m.contains("png")) name += ".png";
                else if (m.contains("jpeg") || m.contains("jpg")) name += ".jpg";
                else if (m.contains("csv")) name += ".csv";
                else if (m.contains("json")) name += ".json";
                else if (m.contains("text/plain")) name += ".txt";
            }
        }
        name = name.replaceAll("[\\\\/:*?\"<>|]", "_");
        return name;
    }

    private String resolveMimeType(String filename, String mimeType) {
        if (mimeType != null && !mimeType.trim().isEmpty() && !mimeType.equalsIgnoreCase("application/octet-stream")) {
            int semi = mimeType.indexOf(';');
            return (semi > 0 ? mimeType.substring(0, semi) : mimeType).trim();
        }
        String guessed = getMimeType(filename);
        return guessed;
    }

    private String saveBase64Internal(String base64Input, String filename, String mimeType) {
        try {
            if (base64Input == null || base64Input.isEmpty()) {
                return "{\"ok\":false,\"error\":\"empty_data\"}";
            }
            String cleanBase64 = base64Input;
            String detectedMime = mimeType;
            if (cleanBase64.startsWith("data:")) {
                int commaIdx = cleanBase64.indexOf(',');
                if (commaIdx > 5) {
                    String header = cleanBase64.substring(5, commaIdx);
                    int semiIdx = header.indexOf(';');
                    if (detectedMime == null || detectedMime.isEmpty()) {
                        detectedMime = semiIdx > 0 ? header.substring(0, semiIdx) : header;
                    }
                    cleanBase64 = cleanBase64.substring(commaIdx + 1);
                }
            }
            final byte[] bytes = Base64.decode(cleanBase64, Base64.DEFAULT);
            final String safeName = sanitizeFilename(filename, detectedMime);
            final String safeMime = resolveMimeType(safeName, detectedMime);

            // Android 10+ (API 29+): write directly to public Downloads/BistroConta via MediaStore (zero permissions required)
            if (Build.VERSION.SDK_INT >= 29) {
                try {
                    ContentResolver resolver = getContentResolver();
                    ContentValues values = new ContentValues();
                    values.put("_display_name", safeName);
                    values.put("mime_type", safeMime);
                    values.put("relative_path", Environment.DIRECTORY_DOWNLOADS + "/BistroConta");
                    values.put("is_pending", 1);

                    Uri collection = Uri.parse("content://media/external/downloads");
                    Uri itemUri = resolver.insert(collection, values);
                    if (itemUri != null) {
                        OutputStream os = null;
                        try {
                            os = resolver.openOutputStream(itemUri);
                            if (os != null) {
                                os.write(bytes);
                                os.flush();
                            }
                        } finally {
                            if (os != null) {
                                try { os.close(); } catch (IOException ignored) {}
                            }
                        }
                        ContentValues doneValues = new ContentValues();
                        doneValues.put("is_pending", 0);
                        resolver.update(itemUri, doneValues, null, null);
                        showToast("Guardado en Descargas/BistroConta: " + safeName);
                        return "{\"ok\":true,\"method\":\"mediastore\",\"filename\":\"" + safeName.replace("\"", "") + "\"}";
                    }
                } catch (Throwable mediaErr) {
                    Log.w(TAG, "MediaStore download fallback to SAF", mediaErr);
                }
            }

            // Fallback (Android 6-9 or if MediaStore unavailable): Storage Access Framework ACTION_CREATE_DOCUMENT
            pendingSaveBytes = bytes;
            pendingSaveFilename = safeName;
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                        intent.addCategory(Intent.CATEGORY_OPENABLE);
                        intent.setType(safeMime);
                        intent.putExtra(Intent.EXTRA_TITLE, safeName);
                        startActivityForResult(intent, REQUEST_CREATE_DOCUMENT);
                    } catch (Throwable t) {
                        Log.e(TAG, "Error launching SAF create document", t);
                        showToast("No se pudo abrir el diálogo de guardado");
                    }
                }
            });
            return "{\"ok\":true,\"method\":\"saf\",\"filename\":\"" + safeName.replace("\"", "") + "\"}";
        } catch (Throwable t) {
            Log.e(TAG, "saveBase64Internal failed", t);
            showToast("Error al guardar archivo");
            return "{\"ok\":false,\"error\":\"decode_or_io\"}";
        }
    }

    private void openExternalUrlInternal(final String url) {
        if (url == null || url.trim().isEmpty()) return;
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(intent);
                } catch (Throwable t) {
                    Log.e(TAG, "Error opening external URL: " + url, t);
                    showToast("No se encontró una app para abrir este enlace");
                }
            }
        });
    }

    private void showToast(final String message) {
        if (message == null) return;
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    Toast.makeText(MainActivity.this, message, Toast.LENGTH_LONG).show();
                } catch (Throwable ignored) {}
            }
        });
    }

    private class BistroNativeBridge {
        @JavascriptInterface
        public boolean isNative() {
            return true;
        }

        @JavascriptInterface
        public String saveFile(String base64Data, String filename, String mimeType) {
            return saveBase64Internal(base64Data, filename, mimeType);
        }

        @JavascriptInterface
        public void printPage(final String jobName) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (Build.VERSION.SDK_INT >= 21 && webView != null) {
                        try {
                            PrintManager pm = (PrintManager) getSystemService(Context.PRINT_SERVICE);
                            if (pm != null) {
                                String title = (jobName != null && !jobName.trim().isEmpty()) ? jobName.trim() : "BistroConta";
                                PrintDocumentAdapter adapter = webView.createPrintDocumentAdapter(title);
                                pm.print(title, adapter, new PrintAttributes.Builder().build());
                            } else {
                                showToast("Servicio de impresión no disponible");
                            }
                        } catch (Throwable t) {
                            Log.e(TAG, "Error starting native print", t);
                            showToast("Error al abrir impresión Android");
                        }
                    } else {
                        showToast("Impresión requiere Android 5.0+");
                    }
                }
            });
        }

        @JavascriptInterface
        public void openExternalUrl(String url) {
            openExternalUrlInternal(url);
        }

        @JavascriptInterface
        public boolean copyToClipboard(final String text) {
            if (text == null) return false;
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                        if (cm != null) {
                            cm.setPrimaryClip(ClipData.newPlainText("BistroConta", text));
                            showToast("Copiado al portapapeles");
                        }
                    } catch (Throwable t) {
                        Log.e(TAG, "Error copying to clipboard", t);
                    }
                }
            });
            return true;
        }
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK && webView != null && webView.canGoBack()) {
            webView.goBack();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }
}
