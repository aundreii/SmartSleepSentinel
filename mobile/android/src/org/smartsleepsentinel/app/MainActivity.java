package org.smartsleepsentinel.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.PopupMenu;
import android.widget.TextView;
import android.widget.Toast;

import java.net.URI;
import java.net.URISyntaxException;

public final class MainActivity extends Activity {
    private static final int DARK = Color.rgb(21, 62, 67);
    private static final int SURFACE = Color.rgb(247, 249, 247);
    private static final int TEXT = Color.rgb(37, 62, 60);
    private static final String SERVER_KEY = "server_origin";

    private SharedPreferences preferences;
    private FrameLayout content;
    private LinearLayout root;
    private WebView webView;
    private URI server;
    private String failedPage;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        preferences = getSharedPreferences("app", MODE_PRIVATE);
        server = httpsOrigin(preferences.getString(SERVER_KEY, ""));

        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(DARK);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                int keyboard = insets.getInsets(WindowInsets.Type.ime()).bottom;
                view.setPadding(bars.left, bars.top, bars.right, Math.max(bars.bottom, keyboard));
            }
            return insets;
        });

        LinearLayout toolbar = new LinearLayout(this);
        toolbar.setGravity(Gravity.CENTER_VERTICAL);
        toolbar.setPadding(dp(16), 0, dp(8), 0);
        TextView title = text("Smart Sleep Sentinel", 18, Color.WHITE);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        title.setSingleLine(true);
        title.setEllipsize(TextUtils.TruncateAt.END);
        toolbar.addView(title, new LinearLayout.LayoutParams(0, dp(54), 1));
        title.setGravity(Gravity.CENTER_VERTICAL);
        TextView menu = text("\u22ee", 28, Color.WHITE);
        menu.setGravity(Gravity.CENTER);
        menu.setContentDescription("App menu");
        menu.setOnClickListener(this::showMenu);
        toolbar.addView(menu, new LinearLayout.LayoutParams(dp(48), dp(54)));
        root.addView(toolbar);

        content = new FrameLayout(this);
        content.setBackgroundColor(SURFACE);
        root.addView(content, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
        root.requestApplyInsets();
        if (server == null) showSetup();
        else startWebView();
    }

    private void showSetup() {
        LinearLayout panel = panel("Connect to your workspace",
                "Enter the HTTPS address of your Smart Sleep Sentinel website.");
        EditText field = addressInput(server == null ? "" : server.toString());
        field.setHint("https://sleep.example.com");
        panel.addView(field, new LinearLayout.LayoutParams(-1, -2));
        Button connect = button("Connect");
        connect.setOnClickListener(view -> {
            URI entered = httpsOrigin(field.getText().toString());
            if (entered == null) {
                field.setError("Enter a website address beginning with https://.");
                return;
            }
            server = entered;
            preferences.edit().putString(SERVER_KEY, entered.toString()).apply();
            startWebView();
        });
        panel.addView(connect);
        showPanel(panel);
    }

    private void startWebView() {
        destroyWebView();
        failedPage = null;
        webView = new WebView(this);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        cookies.setAcceptThirdPartyCookies(webView, false);
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                if (isWorkspaceLink(request.getUrl().toString())) return false;
                if (request.isForMainFrame()) openExternal(request.getUrl());
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame() && view == webView) showConnectionError(request.getUrl().toString());
            }
        });
        webView.setDownloadListener((url, agent, disposition, type, size) -> {
            Uri link = Uri.parse(url);
            if ("https".equalsIgnoreCase(link.getScheme())) openExternal(link);
            else Toast.makeText(this, "Use Open in browser to save this download.", Toast.LENGTH_LONG).show();
        });
        content.removeAllViews();
        content.addView(webView, new FrameLayout.LayoutParams(-1, -1));
        webView.loadUrl(server.toString());
    }

    private void showConnectionError(String address) {
        failedPage = isWorkspaceLink(address) ? address : server.toString();
        LinearLayout panel = panel("Could not reach your workspace",
                "Check your internet connection or confirm that your workspace is online.");
        Button retry = button("Try again");
        retry.setOnClickListener(view -> reloadWorkspace());
        panel.addView(retry);
        showPanel(panel);
    }

    private void reloadWorkspace() {
        if (server == null) {
            showSetup();
        } else if (failedPage != null) {
            String address = failedPage;
            startWebView();
            if (!server.toString().equals(address)) webView.loadUrl(address);
        } else if (webView != null && webView.getParent() == content) {
            webView.reload();
        } else {
            startWebView();
        }
    }

    private void showMenu(View anchor) {
        PopupMenu menu = new PopupMenu(this, anchor);
        if (server != null) {
            menu.getMenu().add("Reload workspace").setOnMenuItemClickListener(item -> {
                reloadWorkspace();
                return true;
            });
            menu.getMenu().add("Open verification or reset link").setOnMenuItemClickListener(item -> {
                showEmailLink();
                return true;
            });
            menu.getMenu().add("Open in browser").setOnMenuItemClickListener(item -> {
                openExternal(Uri.parse(server.toString()));
                return true;
            });
        }
        menu.getMenu().add("Change workspace address").setOnMenuItemClickListener(item -> {
            showSetup();
            return true;
        });
        menu.show();
    }

    private void showEmailLink() {
        EditText input = addressInput("");
        input.setHint("Paste the link from your email");
        LinearLayout form = new LinearLayout(this);
        form.setPadding(dp(20), 0, dp(20), 0);
        form.addView(input, new LinearLayout.LayoutParams(-1, -2));
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("Open an email link").setView(form)
                .setNegativeButton("Cancel", null).setPositiveButton("Open", null).create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            String address = input.getText().toString().trim();
            if (!isWorkspaceLink(address)) {
                input.setError("Use a link from your configured workspace.");
                return;
            }
            if (webView == null || webView.getParent() != content) startWebView();
            webView.loadUrl(address);
            dialog.dismiss();
        }));
        dialog.show();
    }

    private boolean isWorkspaceLink(String address) {
        URI origin = httpsOrigin(address);
        return server != null && server.equals(origin);
    }

    private static URI httpsOrigin(String address) {
        try {
            URI uri = new URI(address.trim());
            int port = uri.getPort();
            if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getHost() == null
                    || uri.getRawUserInfo() != null || port == 0 || port > 65535) return null;
            return new URI("https", null, uri.getHost().toLowerCase(java.util.Locale.ROOT),
                    port == 443 ? -1 : port, "/", null, null);
        } catch (URISyntaxException invalid) {
            return null;
        }
    }

    private void openExternal(Uri address) {
        String scheme = address.getScheme();
        if (!"https".equalsIgnoreCase(scheme) && !"mailto".equalsIgnoreCase(scheme)) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, address));
        } catch (ActivityNotFoundException unavailable) {
            Toast.makeText(this, "No app is available to open this link.", Toast.LENGTH_SHORT).show();
        }
    }

    private void destroyWebView() {
        if (webView == null) return;
        content.removeView(webView);
        webView.stopLoading();
        webView.destroy();
        webView = null;
    }

    private void showPanel(LinearLayout panel) {
        content.removeAllViews();
        FrameLayout.LayoutParams placement = new FrameLayout.LayoutParams(-1, -2, Gravity.TOP);
        placement.setMargins(dp(24), dp(32), dp(24), 0);
        content.addView(panel, placement);
    }

    private LinearLayout panel(String title, String description) {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        TextView heading = text(title, 26, TEXT);
        heading.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        panel.addView(heading);
        TextView subtitle = text(description, 16, TEXT);
        subtitle.setPadding(0, dp(8), 0, dp(14));
        panel.addView(subtitle);
        return panel;
    }

    private EditText addressInput(String value) {
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(value);
        return input;
    }

    private Button button(String label) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setTextColor(Color.WHITE);
        button.setBackgroundTintList(ColorStateList.valueOf(DARK));
        return button;
    }

    private TextView text(String value, float size, int color) {
        TextView textView = new TextView(this);
        textView.setText(value);
        textView.setTextSize(size);
        textView.setTextColor(color);
        return textView;
    }

    private int dp(float value) {
        return Math.round(getResources().getDisplayMetrics().density * value);
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.getParent() == content && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onPause() {
        CookieManager.getInstance().flush();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        destroyWebView();
        super.onDestroy();
    }
}
