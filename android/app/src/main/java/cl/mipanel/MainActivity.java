package cl.mipanel;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.DhcpInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * MiPanel para Android: se conecta por Wi-Fi al agente MiPanel del PC
 * y muestra el panel a pantalla completa con la pantalla siempre encendida.
 */
public class MainActivity extends Activity {

    private static final int PUERTO_BUSQUEDA = 8781;
    private static final int PUERTO_DEFECTO = 8780;

    private static final int FONDO = 0xFF0D0F14;
    private static final int TARJETA = 0xFF161A22;
    private static final int BORDE = 0xFF252B37;
    private static final int TEXTO = 0xFFEEF1F6;
    private static final int SUAVE = 0xFF8B93A4;
    private static final int ACENTO = 0xFFFFB547;

    private SharedPreferences prefs;
    private FrameLayout raiz;
    private WebView web;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private Runnable reintento;
    private boolean buscando = false;

    // campos de la pantalla de configuración
    private EditText campoIp, campoPuerto, campoPin;
    private LinearLayout listaPcs;
    private TextView estadoBusqueda;

    @Override
    protected void onCreate(Bundle estado) {
        super.onCreate(estado);
        prefs = getSharedPreferences("mipanel", Context.MODE_PRIVATE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().getDecorView().setBackgroundColor(FONDO);
        raiz = new FrameLayout(this);
        raiz.setBackgroundColor(FONDO);
        setContentView(raiz);
        if (prefs.getString("host", null) != null) {
            mostrarPanel();
        } else {
            mostrarConfiguracion();
        }
    }

    @Override
    public void onWindowFocusChanged(boolean foco) {
        super.onWindowFocusChanged(foco);
        if (foco && web != null) ocultarBarras();
    }

    @SuppressWarnings("deprecation")
    private void ocultarBarras() {
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                        | View.SYSTEM_UI_FLAG_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                        | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN);
    }

    @SuppressWarnings("deprecation")
    private void mostrarBarras() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_VISIBLE);
    }

    // ------------------------------------------------------------------ panel

    private String urlPanel() {
        return "http://" + prefs.getString("host", "") + ":" + prefs.getInt("puerto", PUERTO_DEFECTO)
                + "/?pin=" + prefs.getString("pin", "");
    }

    private void mostrarPanel() {
        cancelarReintento();
        raiz.removeAllViews();
        if (web != null) {
            web.destroy();
        }
        web = new WebView(this);
        web.setBackgroundColor(FONDO);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.addJavascriptInterface(new Puente(), "Android");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView v, WebResourceRequest req, WebResourceError err) {
                if (Build.VERSION.SDK_INT >= 23 && req.isForMainFrame()) {
                    mostrarSinConexion(String.valueOf(err.getDescription()));
                }
            }

            @Override
            @SuppressWarnings("deprecation")
            public void onReceivedError(WebView v, int codigo, String descripcion, String url) {
                if (Build.VERSION.SDK_INT < 23) mostrarSinConexion(descripcion);
            }

            @Override
            @SuppressWarnings("deprecation")
            public boolean shouldOverrideUrlLoading(WebView v, String url) {
                return false;
            }
        });
        raiz.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        ocultarBarras();
        web.loadUrl(urlPanel());
    }

    private void mostrarSinConexion(String detalle) {
        if (web == null) return;
        String pc = prefs.getString("host", "") + ":" + prefs.getInt("puerto", PUERTO_DEFECTO);
        String html = "<html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
                + "<style>body{background:#0d0f14;color:#eef1f6;font-family:sans-serif;display:flex;"
                + "flex-direction:column;align-items:center;justify-content:center;height:100vh;margin:0;"
                + "text-align:center;padding:24px;box-sizing:border-box}h2{margin:0 0 8px}"
                + "p{color:#8b93a4;max-width:360px;line-height:1.5}button{background:#ffb547;color:#1a1205;"
                + "border:0;border-radius:14px;padding:14px 26px;font-size:16px;font-weight:bold;margin:6px}"
                + ".s{background:#1d222c;color:#eef1f6}</style></head><body>"
                + "<div style='font-size:46px'>📡</div><h2>No encuentro el PC</h2>"
                + "<p>Intentando conectar con " + escapar(pc) + ".<br>Revisa que MiPanel esté abierto en el PC "
                + "y que los dos estén en la misma red Wi-Fi.</p>"
                + "<p style='font-size:12px;opacity:.6'>" + escapar(detalle) + "</p>"
                + "<div><button onclick='Android.reintentar()'>Reintentar</button>"
                + "<button class='s' onclick='Android.cambiarPc()'>Cambiar de PC</button></div>"
                + "<p style='font-size:13px'>Reintentando solo cada 5 segundos…</p></body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
        cancelarReintento();
        reintento = new Runnable() {
            @Override
            public void run() {
                if (web != null) web.loadUrl(urlPanel());
            }
        };
        ui.postDelayed(reintento, 5000);
    }

    private void cancelarReintento() {
        if (reintento != null) {
            ui.removeCallbacks(reintento);
            reintento = null;
        }
    }

    private static String escapar(String s) {
        if (s == null) return "";
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "&#39;");
    }

    /** Funciones que la página del panel puede llamar como Android.xxx(). */
    private class Puente {
        @JavascriptInterface
        public void cambiarPc() {
            ui.post(new Runnable() {
                @Override
                public void run() {
                    mostrarConfiguracion();
                }
            });
        }

        @JavascriptInterface
        public void reintentar() {
            ui.post(new Runnable() {
                @Override
                public void run() {
                    cancelarReintento();
                    if (web != null) web.loadUrl(urlPanel());
                }
            });
        }

        @JavascriptInterface
        public void guardarPin(String pin) {
            if (pin != null && pin.matches("\\d{6}")) {
                prefs.edit().putString("pin", pin).apply();
            }
        }
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web == null) {
            if (prefs.getString("host", null) != null) {
                mostrarPanel();
            } else {
                super.onBackPressed();
            }
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("MiPanel")
                .setItems(new CharSequence[]{"Recargar el panel", "Cambiar de PC", "Salir"},
                        new DialogInterface.OnClickListener() {
                            @Override
                            public void onClick(DialogInterface d, int cual) {
                                if (cual == 0) mostrarPanel();
                                else if (cual == 1) mostrarConfiguracion();
                                else finish();
                            }
                        })
                .show();
    }

    @Override
    protected void onDestroy() {
        cancelarReintento();
        if (web != null) web.destroy();
        super.onDestroy();
    }

    // ------------------------------------------------------------------ configuración

    private void mostrarConfiguracion() {
        cancelarReintento();
        if (web != null) {
            raiz.removeView(web);
            web.destroy();
            web = null;
        }
        raiz.removeAllViews();
        mostrarBarras();

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        int p = dp(24);
        col.setPadding(p, p, p, p);
        scroll.addView(col);

        LinearLayout caja = new LinearLayout(this);
        caja.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams lpCaja = new LinearLayout.LayoutParams(
                Math.min(dp(420), getResources().getDisplayMetrics().widthPixels - 2 * p),
                ViewGroup.LayoutParams.WRAP_CONTENT);
        col.addView(caja, lpCaja);

        TextView titulo = texto("MiPanel", 30, TEXTO);
        titulo.setTypeface(Typeface.DEFAULT_BOLD);
        caja.addView(titulo);
        TextView sub = texto("Abre MiPanel en tu PC y deja el celular en la misma red Wi-Fi.", 15, SUAVE);
        sub.setPadding(0, dp(4), 0, dp(20));
        caja.addView(sub);

        Button buscar = boton("Buscar PC en la red", true);
        buscar.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                buscarPcs();
            }
        });
        caja.addView(buscar, anchoCompleto());

        estadoBusqueda = texto("", 14, SUAVE);
        estadoBusqueda.setPadding(0, dp(10), 0, 0);
        caja.addView(estadoBusqueda);
        listaPcs = new LinearLayout(this);
        listaPcs.setOrientation(LinearLayout.VERTICAL);
        caja.addView(listaPcs);

        TextView manual = texto("Datos de conexión", 13, SUAVE);
        manual.setTypeface(Typeface.DEFAULT_BOLD);
        manual.setPadding(0, dp(22), 0, dp(8));
        caja.addView(manual);

        campoIp = campo("IP del PC (ej. 192.168.1.20)", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        campoIp.setText(prefs.getString("host", ""));
        caja.addView(campoIp);
        campoPuerto = campo("Puerto", InputType.TYPE_CLASS_NUMBER);
        campoPuerto.setText(String.valueOf(prefs.getInt("puerto", PUERTO_DEFECTO)));
        caja.addView(campoPuerto);
        campoPin = campo("PIN de 6 números (aparece en el PC)", InputType.TYPE_CLASS_NUMBER);
        campoPin.setText(prefs.getString("pin", ""));
        caja.addView(campoPin);

        Button conectar = boton("Conectar", true);
        conectar.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                conectar();
            }
        });
        LinearLayout.LayoutParams lpc = anchoCompleto();
        lpc.topMargin = dp(10);
        caja.addView(conectar, lpc);

        final TextView errorTxt = texto("", 14, 0xFFF87171);
        errorTxt.setTag("error");
        errorTxt.setPadding(0, dp(8), 0, 0);
        caja.addView(errorTxt);

        raiz.addView(scroll);
        if (prefs.getString("host", null) == null) buscarPcs();
    }

    private void conectar() {
        String ip = campoIp.getText().toString().trim();
        String pin = campoPin.getText().toString().trim();
        int puerto;
        try {
            puerto = Integer.parseInt(campoPuerto.getText().toString().trim());
        } catch (NumberFormatException e) {
            puerto = PUERTO_DEFECTO;
        }
        TextView error = (TextView) raiz.findViewWithTag("error");
        if (ip.isEmpty()) {
            error.setText("Falta la IP del PC. Toca «Buscar PC en la red» o escríbela.");
            return;
        }
        if (!pin.matches("\\d{6}")) {
            error.setText("El PIN tiene 6 números. Lo ves en la ventana de MiPanel en el PC.");
            return;
        }
        prefs.edit().putString("host", ip).putInt("puerto", puerto).putString("pin", pin).apply();
        mostrarPanel();
    }

    /** Envía un aviso por UDP a toda la red; cada PC con MiPanel responde con su nombre. */
    private void buscarPcs() {
        if (buscando) return;
        buscando = true;
        estadoBusqueda.setText("Buscando PCs con MiPanel…");
        listaPcs.removeAllViews();
        new Thread(new Runnable() {
            @Override
            public void run() {
                final Map<String, String[]> encontrados = new LinkedHashMap<>();
                DatagramSocket sock = null;
                try {
                    sock = new DatagramSocket();
                    sock.setBroadcast(true);
                    sock.setSoTimeout(400);
                    byte[] msg = "MIPANEL?".getBytes("UTF-8");
                    InetAddress[] destinos = destinosBusqueda();
                    long fin = System.currentTimeMillis() + 2500;
                    int envio = 0;
                    byte[] buf = new byte[1024];
                    while (System.currentTimeMillis() < fin) {
                        if (envio < 3) {
                            for (InetAddress d : destinos) {
                                try {
                                    sock.send(new DatagramPacket(msg, msg.length, d, PUERTO_BUSQUEDA));
                                } catch (Exception ignorada) {
                                    // una de las direcciones puede fallar; seguimos con la otra
                                }
                            }
                            envio++;
                        }
                        try {
                            DatagramPacket r = new DatagramPacket(buf, buf.length);
                            sock.receive(r);
                            JSONObject j = new JSONObject(new String(r.getData(), 0, r.getLength(), "UTF-8"));
                            String ip = r.getAddress().getHostAddress();
                            encontrados.put(ip, new String[]{
                                    j.optString("nombre", "PC"), String.valueOf(j.optInt("puerto", PUERTO_DEFECTO))});
                        } catch (java.net.SocketTimeoutException t) {
                            // sin respuesta en este intervalo
                        } catch (Exception ignorada) {
                            // respuesta que no es de MiPanel
                        }
                    }
                } catch (Exception e) {
                    // sin red
                } finally {
                    if (sock != null) sock.close();
                }
                ui.post(new Runnable() {
                    @Override
                    public void run() {
                        buscando = false;
                        mostrarEncontrados(encontrados);
                    }
                });
            }
        }).start();
    }

    @SuppressWarnings("deprecation")
    private InetAddress[] destinosBusqueda() {
        InetAddress general = null, subred = null;
        try {
            general = InetAddress.getByName("255.255.255.255");
        } catch (Exception ignorada) {
            // no debería pasar
        }
        try {
            WifiManager wifi = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            DhcpInfo dhcp = wifi != null ? wifi.getDhcpInfo() : null;
            if (dhcp != null && dhcp.ipAddress != 0 && dhcp.netmask != 0) {
                int bc = (dhcp.ipAddress & dhcp.netmask) | ~dhcp.netmask;
                byte[] b = new byte[4];
                for (int k = 0; k < 4; k++) b[k] = (byte) ((bc >> (k * 8)) & 0xFF);
                subred = InetAddress.getByAddress(b);
            }
        } catch (Exception ignorada) {
            // sin datos de la red Wi-Fi
        }
        if (subred == null) return new InetAddress[]{general};
        return new InetAddress[]{subred, general};
    }

    private void mostrarEncontrados(Map<String, String[]> encontrados) {
        if (listaPcs == null) return;
        listaPcs.removeAllViews();
        if (encontrados.isEmpty()) {
            estadoBusqueda.setText("No encontré ningún PC. Revisa que MiPanel esté abierto y que el "
                    + "Firewall de Windows lo permita, o escribe la IP que muestra MiPanel.");
            return;
        }
        estadoBusqueda.setText(encontrados.size() == 1 ? "Encontré este PC:" : "Encontré estos PCs:");
        for (final Map.Entry<String, String[]> e : encontrados.entrySet()) {
            Button b = boton("💻  " + e.getValue()[0] + "   ·   " + e.getKey(), false);
            b.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    campoIp.setText(e.getKey());
                    campoPuerto.setText(e.getValue()[1]);
                    campoPin.requestFocus();
                    if (campoPin.getText().toString().trim().matches("\\d{6}")) conectar();
                }
            });
            LinearLayout.LayoutParams lp = anchoCompleto();
            lp.topMargin = dp(8);
            listaPcs.addView(b, lp);
        }
        if (encontrados.size() == 1 && campoIp.getText().toString().trim().isEmpty()) {
            Map.Entry<String, String[]> e = encontrados.entrySet().iterator().next();
            campoIp.setText(e.getKey());
            campoPuerto.setText(e.getValue()[1]);
            campoPin.requestFocus();
        }
    }

    // ------------------------------------------------------------------ ayudas de diseño

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    private LinearLayout.LayoutParams anchoCompleto() {
        return new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    }

    private TextView texto(String t, int sp, int color) {
        TextView v = new TextView(this);
        v.setText(t);
        v.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        v.setTextColor(color);
        return v;
    }

    private GradientDrawable fondo(int color, int borde) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(14));
        if (borde != 0) g.setStroke(dp(1), borde);
        return g;
    }

    @SuppressWarnings("deprecation")
    private Button boton(String t, boolean principal) {
        Button b = new Button(this);
        b.setText(t);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setTextColor(principal ? 0xFF1A1205 : TEXTO);
        b.setBackgroundDrawable(fondo(principal ? ACENTO : TARJETA, principal ? 0 : BORDE));
        b.setPadding(dp(16), dp(14), dp(16), dp(14));
        if (!principal) b.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        return b;
    }

    @SuppressWarnings("deprecation")
    private EditText campo(String pista, int tipo) {
        EditText e = new EditText(this);
        e.setHint(pista);
        e.setHintTextColor(SUAVE);
        e.setTextColor(TEXTO);
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        e.setInputType(tipo);
        e.setSingleLine(true);
        e.setBackgroundDrawable(fondo(TARJETA, BORDE));
        e.setPadding(dp(14), dp(12), dp(14), dp(12));
        LinearLayout.LayoutParams lp = anchoCompleto();
        lp.bottomMargin = dp(8);
        e.setLayoutParams(lp);
        return e;
    }
}
