"""
Datos para MiPanel: clima, música, temperaturas, uso de Claude Code y Codex,
Google Calendar y Gmail.
"""
import email
import email.header
import email.utils
import imaplib
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ES_WINDOWS = sys.platform == "win32"
INICIO = Path.home()


# ------------------------------------------------------------------ música en reproducción
async def que_suena():
    if not ES_WINDOWS:
        return None
    try:
        try:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as Gestor)
        except ImportError:
            from winsdk.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as Gestor)
    except ImportError:
        return None
    try:
        gestor = await Gestor.request_async()
        sesion = gestor.get_current_session()
        if sesion is None:
            return None
        props = await sesion.try_get_media_properties_async()
        info = sesion.get_playback_info()
        app = (sesion.source_app_user_model_id or "").split("!")[-1].replace(".exe", "")
        return {"titulo": props.title or "", "artista": props.artist or "", "app": app,
                "sonando": int(info.playback_status) == 4}
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ temperaturas (LibreHardwareMonitor)
def _num(texto):
    try:
        return float(str(texto).split()[0].replace(",", "."))
    except (ValueError, IndexError):
        return None


def leer_lhm(datos):
    cpu, gpu, gpu_carga = [], [], []

    def recorrer(nodo, hardware, grupo):
        img = (nodo.get("ImageURL") or "").lower()
        if any(k in img for k in ("cpu.png", "nvidia.png", "ati.png", "amd.png", "intel.png")):
            hardware = "cpu" if "cpu.png" in img else "gpu"
        texto = nodo.get("Text", "")
        hijos = nodo.get("Children") or []
        if hijos:
            for h in hijos:
                recorrer(h, hardware, texto if texto in ("Temperatures", "Load") else grupo)
            return
        valor = _num(nodo.get("Value"))
        if valor is None:
            return
        if grupo == "Temperatures" and hardware == "cpu":
            cpu.append((texto, valor))
        elif grupo == "Temperatures" and hardware == "gpu":
            gpu.append((texto, valor))
        elif grupo == "Load" and hardware == "gpu" and texto.startswith("GPU Core"):
            gpu_carga.append(valor)

    recorrer(datos, None, None)

    def elegir(lista, preferidos):
        for p in preferidos:
            for n, v in lista:
                if p in n:
                    return v
        return max((v for _, v in lista), default=None)

    return {"cpu_temp": elegir(cpu, ("Package", "Tctl", "Tdie", "Core Average")),
            "gpu_temp": elegir(gpu, ("GPU Core", "GPU Hot Spot")),
            "gpu_carga": gpu_carga[0] if gpu_carga else None}


# ------------------------------------------------------------------ clima (Open-Meteo, sin clave)
CODIGOS_CLIMA = {
    0: ("☀️", "Despejado"), 1: ("🌤️", "Casi despejado"), 2: ("⛅", "Parcial nublado"),
    3: ("☁️", "Nublado"), 45: ("🌫️", "Neblina"), 48: ("🌫️", "Neblina"),
    51: ("🌦️", "Llovizna"), 53: ("🌦️", "Llovizna"), 55: ("🌦️", "Llovizna"),
    56: ("🌧️", "Llovizna helada"), 57: ("🌧️", "Llovizna helada"),
    61: ("🌧️", "Lluvia débil"), 63: ("🌧️", "Lluvia"), 65: ("🌧️", "Lluvia fuerte"),
    66: ("🌧️", "Lluvia helada"), 67: ("🌧️", "Lluvia helada"),
    71: ("🌨️", "Nieve débil"), 73: ("🌨️", "Nieve"), 75: ("❄️", "Nieve fuerte"), 77: ("🌨️", "Nieve"),
    80: ("🌦️", "Chubascos"), 81: ("🌧️", "Chubascos"), 82: ("⛈️", "Chubascos fuertes"),
    85: ("🌨️", "Chubascos de nieve"), 86: ("🌨️", "Chubascos de nieve"),
    95: ("⛈️", "Tormenta"), 96: ("⛈️", "Tormenta con granizo"), 99: ("⛈️", "Tormenta con granizo"),
}


def describir(codigo):
    return CODIGOS_CLIMA.get(int(codigo or 0), ("🌡️", ""))


async def obtener_clima(http, cfg):
    lat, lon = cfg.get("lat"), cfg.get("lon")
    nombre = cfg.get("ciudad") or ""
    if lat is None or lon is None:
        params = {"name": nombre, "count": 1, "language": "es"}
        if cfg.get("pais"):
            params["countryCode"] = cfg["pais"]
        async with http.get("https://geocoding-api.open-meteo.com/v1/search", params=params) as r:
            res = (await r.json()).get("results") or []
        if not res:
            return {"error": f"No encontré la ciudad «{nombre}». Revisa config.json."}
        lat, lon, nombre = res[0]["latitude"], res[0]["longitude"], res[0]["name"]
        cfg["lat"], cfg["lon"] = lat, lon
    params = {
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 4,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min",
    }
    async with http.get("https://api.open-meteo.com/v1/forecast", params=params) as r:
        d = await r.json()
    act, dia = d["current"], d["daily"]
    icono, texto = describir(act["weather_code"])
    return {
        "ciudad": nombre, "temp": round(act["temperature_2m"]), "sensacion": round(act["apparent_temperature"]),
        "humedad": act["relative_humidity_2m"], "viento": round(act["wind_speed_10m"]),
        "icono": icono, "texto": texto,
        "dias": [{"fecha": dia["time"][i], "icono": describir(dia["weather_code"][i])[0],
                  "max": round(dia["temperature_2m_max"][i]), "min": round(dia["temperature_2m_min"][i])}
                 for i in range(len(dia["time"]))],
    }


# ------------------------------------------------------------------ Claude Code
def _carpeta_claude():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or INICIO / ".claude")


def _iso_a_epoch(texto):
    if not texto:
        return None
    try:
        return datetime.fromisoformat(str(texto).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


async def uso_claude(http):
    """Límites de Claude Code (5 horas y semanal), los mismos que muestra /usage."""
    cred = _carpeta_claude() / ".credentials.json"
    if not cred.exists():
        return {"ok": False, "motivo": "No encontré una sesión de Claude Code en este PC."}
    try:
        oauth = json.loads(cred.read_text(encoding="utf-8")).get("claudeAiOauth") or {}
    except (OSError, ValueError):
        return {"ok": False, "motivo": "No pude leer la sesión de Claude Code."}
    token = oauth.get("accessToken")
    if not token:
        return {"ok": False, "motivo": "Inicia sesión en Claude Code con tu cuenta de Claude."}
    if oauth.get("expiresAt") and oauth["expiresAt"] / 1000 < time.time():
        return {"ok": False, "motivo": "La sesión de Claude Code venció. Abre Claude Code para renovarla."}
    cab = {"Authorization": f"Bearer {token}", "anthropic-beta": "oauth-2025-04-20",
           "User-Agent": "MiPanel/2.0", "Accept": "application/json"}
    async with http.get("https://api.anthropic.com/api/oauth/usage", headers=cab) as r:
        if r.status == 401:
            return {"ok": False, "motivo": "La sesión de Claude Code venció. Abre Claude Code para renovarla."}
        if r.status != 200:
            return {"ok": False, "motivo": f"Claude respondió con error {r.status}. Reintento en unos minutos."}
        d = await r.json()

    def ventana(v):
        if not v:
            return None
        return {"pct": float(v.get("utilization") or 0), "reinicia": _iso_a_epoch(v.get("resets_at"))}

    return {"ok": True, "sesion": ventana(d.get("five_hour")), "semanal": ventana(d.get("seven_day")),
            "actualizado": time.time()}


def sesiones_claude(limite=8):
    """Sesiones de Claude Code de las últimas 24 horas, con su estado."""
    base = _carpeta_claude() / "projects"
    if not base.exists():
        return {"ok": False, "lista": []}
    ahora = time.time()
    archivos = []
    for carpeta in base.iterdir():
        if not carpeta.is_dir():
            continue
        for f in carpeta.glob("*.jsonl"):
            try:
                m = f.stat().st_mtime
            except OSError:
                continue
            if ahora - m < 86400:
                archivos.append((m, f))
    archivos.sort(reverse=True)
    lista = []
    for m, f in archivos[:limite * 2]:
        cwd, ultimo, herramienta, error = None, None, False, False
        for linea in _ultimas_lineas(f, 65536):
            try:
                e = json.loads(linea)
            except ValueError:
                continue
            cwd = e.get("cwd") or cwd
            if e.get("type") in ("user", "assistant"):
                ultimo = e.get("type")
                contenido = (e.get("message") or {}).get("content")
                herramienta = isinstance(contenido, list) and any(
                    isinstance(c, dict) and c.get("type") in ("tool_use", "tool_result") for c in contenido)
                error = bool(e.get("isApiErrorMessage"))
        edad = ahora - m
        if error:
            estado = "fallo"
        elif edad < 25 or (ultimo == "user" and edad < 120) or (herramienta and ultimo == "assistant" and edad < 120):
            estado = "trabajando"
        elif ultimo == "assistant" and edad < 6 * 3600:
            estado = "esperando"
        else:
            estado = "inactiva"
        nombre = re.split(r"[\\/]", cwd.rstrip("\\/"))[-1] if cwd else f.parent.name.split("-")[-1]
        lista.append({"proyecto": nombre or "?", "estado": estado, "hace": int(edad)})
    orden = {"trabajando": 0, "esperando": 1, "fallo": 2, "inactiva": 3}
    lista.sort(key=lambda s: (orden[s["estado"]], s["hace"]))
    return {"ok": True, "lista": lista[:limite]}


def _ultimas_lineas(ruta, nbytes):
    try:
        with open(ruta, "rb") as fh:
            fh.seek(0, 2)
            tam = fh.tell()
            fh.seek(max(0, tam - nbytes))
            datos = fh.read().decode("utf-8", "replace")
    except OSError:
        return []
    lineas = datos.splitlines()
    return lineas[1:] if tam > nbytes else lineas


# ------------------------------------------------------------------ Codex
def uso_codex():
    """Límites de Codex leídos del último registro de sesión (~/.codex/sessions)."""
    base = Path(os.environ.get("CODEX_HOME") or INICIO / ".codex") / "sessions"
    if not base.exists():
        return {"ok": False, "motivo": "No encontré Codex en este PC."}
    archivos = []
    for f in base.rglob("*.jsonl"):
        try:
            archivos.append((f.stat().st_mtime, f))
        except OSError:
            pass
    archivos.sort(reverse=True)
    for m, f in archivos[:15]:
        for linea in reversed(_ultimas_lineas(f, 262144)):
            if '"rate_limits"' not in linea:
                continue
            try:
                e = json.loads(linea)
            except ValueError:
                continue
            rl = _buscar_clave(e, "rate_limits")
            if not isinstance(rl, dict):
                continue
            momento = _iso_a_epoch(e.get("timestamp")) or m

            def ventana(v):
                if not isinstance(v, dict) or v.get("used_percent") is None:
                    return None
                reinicia = v.get("resets_at")
                if reinicia is None and v.get("resets_in_seconds") is not None:
                    reinicia = momento + float(v["resets_in_seconds"])
                pct = float(v["used_percent"])
                if reinicia and reinicia < time.time():
                    pct = 0.0  # la ventana ya se reinició desde el último uso
                return {"pct": pct, "reinicia": reinicia, "minutos": v.get("window_minutes")}

            return {"ok": True, "sesion": ventana(rl.get("primary")), "semanal": ventana(rl.get("secondary")),
                    "actualizado": momento}
    return {"ok": False, "motivo": "Usa Codex una vez para ver tus límites."}


def _buscar_clave(obj, clave):
    if isinstance(obj, dict):
        if clave in obj:
            return obj[clave]
        for v in obj.values():
            r = _buscar_clave(v, clave)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _buscar_clave(v, clave)
            if r is not None:
                return r
    return None


# ------------------------------------------------------------------ Google Calendar (dirección iCal secreta)
async def calendario(http, url, dias=7):
    import icalendar
    import recurring_ical_events
    async with http.get(url) as r:
        if r.status != 200:
            raise ValueError(f"Google Calendar respondió {r.status}. Revisa la dirección iCal.")
        texto = await r.read()
    cal = icalendar.Calendar.from_ical(texto)
    ahora = datetime.now().astimezone()
    hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    eventos = []
    for ev in recurring_ical_events.of(cal).between(hoy, hoy + timedelta(days=dias)):
        ini, fin = ev.get("DTSTART").dt, (ev.get("DTEND").dt if ev.get("DTEND") else None)
        todo_dia = not isinstance(ini, datetime)
        if todo_dia:
            ini_dt = datetime(ini.year, ini.month, ini.day).astimezone()
            fin_dt = datetime(fin.year, fin.month, fin.day).astimezone() if isinstance(fin, date) else ini_dt + timedelta(days=1)
        else:
            # una hora sin zona horaria ("flotante") se interpreta como hora local
            ini_dt = ini.astimezone()
            fin_dt = fin.astimezone() if isinstance(fin, datetime) else ini_dt
        if fin_dt < ahora:
            continue
        eventos.append({"titulo": str(ev.get("SUMMARY") or "(Sin título)"), "inicio": ini_dt.timestamp(),
                        "fin": fin_dt.timestamp(), "todo_dia": todo_dia,
                        "lugar": str(ev.get("LOCATION") or "")})
    eventos.sort(key=lambda e: (e["inicio"], not e["todo_dia"]))
    return {"ok": True, "eventos": eventos[:20]}


# ------------------------------------------------------------------ Gmail (IMAP con contraseña de aplicación)
def _decodificar(valor):
    try:
        return str(email.header.make_header(email.header.decode_header(valor or "")))
    except Exception:  # noqa: BLE001
        return valor or ""


def correo(usuario, clave, cuantos=6):
    m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=20)
    try:
        m.login(usuario, clave.replace(" ", ""))
        m.select("INBOX", readonly=True)
        _, datos = m.search(None, "UNSEEN")
        ids = datos[0].split()
        mensajes = []
        for i in reversed(ids[-cuantos:]):
            _, partes = m.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)])")
            cab = email.message_from_bytes(partes[0][1])
            nombre, direccion = email.utils.parseaddr(_decodificar(cab.get("From")))
            try:
                cuando = email.utils.parsedate_to_datetime(cab.get("Date")).timestamp()
            except (TypeError, ValueError):
                cuando = None
            mid = (cab.get("Message-ID") or "").strip()
            mensajes.append({"de": nombre or direccion, "asunto": _decodificar(cab.get("Subject")) or "(Sin asunto)",
                             "cuando": cuando, "id": mid})
        return {"ok": True, "sin_leer": len(ids), "mensajes": mensajes}
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass
