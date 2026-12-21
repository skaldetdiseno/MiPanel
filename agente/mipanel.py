"""
MiPanel - agente para Windows.

Panel para el celular: reloj, clima, calendario, correo, estado del PC,
uso de Claude Code y Codex, trackpad, teclado, ventanas, volumen y atajos.
Se abre por Wi-Fi con la app Android MiPanel o con el navegador.

Uso:  py mipanel.py          (o MiPanel.bat)
      py mipanel.py --apps   (lista los programas que puede abrir el tipo "app")
"""
import asyncio
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import psutil
from aiohttp import ClientSession, ClientTimeout, WSMsgType, web

import mp_datos as datos
import mp_windows as win

ES_WINDOWS = sys.platform == "win32"
VERSION = "2.2"
AQUI = Path(__file__).resolve().parent
CARPETA = Path(os.environ.get("APPDATA") or Path.home()) / "MiPanel"
CONFIG_PATH = CARPETA / "config.json"
PUERTO_DESCUBRIR = 8781

CONFIG_INICIAL = {
    "puerto": 8780,
    "pin": None,
    "ciudad": "Santiago",
    "pais": "CL",
    "lat": None,
    "lon": None,
    "libre_hardware_monitor": "http://127.0.0.1:8085/data.json",
    "claude_code": True,
    "codex": True,
    "tema": "aura",
    "nombre": "",
    "google": {"correo": "", "clave_app": "", "calendario_ical": ""},
    "atajos": [
        {"nombre": "Navegador", "icono": "🌐", "tipo": "abrir", "valor": "https://www.google.com", "grupo": "Abrir"},
        {"nombre": "Explorador", "icono": "📁", "tipo": "abrir", "valor": "explorer.exe", "grupo": "Abrir"},
        {"nombre": "Calculadora", "icono": "🧮", "tipo": "app", "valor": "Calculadora", "grupo": "Abrir"},
        {"nombre": "Copiar", "icono": "📋", "tipo": "teclas", "valor": "ctrl+c", "grupo": "Edición"},
        {"nombre": "Pegar", "icono": "📄", "tipo": "teclas", "valor": "ctrl+v", "grupo": "Edición"},
        {"nombre": "Recorte", "icono": "✂️", "tipo": "teclas", "valor": "win+shift+s", "grupo": "Edición"},
        {"nombre": "Escritorio", "icono": "🖥️", "tipo": "teclas", "valor": "win+d", "grupo": "Sistema"},
        {"nombre": "Tareas", "icono": "📊", "tipo": "teclas", "valor": "ctrl+shift+esc", "grupo": "Sistema"},
        {"nombre": "Bloquear", "icono": "🔒", "tipo": "comando",
         "valor": "rundll32.exe user32.dll,LockWorkStation", "grupo": "Sistema"},
    ],
}


# ----------------------------------------------------------------- configuración
def cargar_config(anterior=None):
    CARPETA.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(json.dumps(CONFIG_INICIAL))
    nuevo = not CONFIG_PATH.exists()
    if not nuevo:
        try:
            leido = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
            google = dict(cfg["google"], **(leido.get("google") or {}))
            cfg.update(leido)
            cfg["google"] = google
        except Exception as e:  # noqa: BLE001
            print(f"[!] config.json tiene un error y no se pudo leer: {e}")
            if anterior is not None:
                print("    Sigo usando los ajustes anteriores (el PIN no cambia) hasta que lo corrijas.")
                return anterior
            cfg["pin"] = _pin_del_archivo() or f"{secrets.randbelow(10**6):06d}"
            print(f"    Uso los ajustes por defecto hasta que lo corrijas. PIN: {cfg['pin']}")
            return cfg
    if not cfg.get("pin"):
        cfg["pin"] = f"{secrets.randbelow(10**6):06d}"
        nuevo = True
    if nuevo:
        guardar_config(cfg)
    return cfg


def _pin_del_archivo():
    try:
        m = re.search(r'"pin"\s*:\s*"(\d{6})"', CONFIG_PATH.read_text(encoding="utf-8-sig"))
        return m.group(1) if m else None
    except OSError:
        return None


def guardar_config(cfg):
    texto = json.dumps(cfg, ensure_ascii=False, indent=2)
    # un atajo por línea: más fácil de editar a mano
    texto = re.sub(r'\{\n\s+("nombre".*?)\n\s+\}',
                   lambda m: "{" + re.sub(r",\n\s+", ", ", m.group(1)) + "}", texto, flags=re.S)
    CONFIG_PATH.write_text(texto + "\n", encoding="utf-8")


# ----------------------------------------------------------------- validación (MiPanel Ajustes)
TIPOS = {"app", "abrir", "teclas", "escribir", "comando"}
TEMAS = {"aura", "bosque", "electrico", "calido"}


def validar_atajo(a):
    if not isinstance(a, dict):
        raise ValueError("atajo inválido")
    nombre = str(a.get("nombre", "")).strip()
    if not nombre:
        raise ValueError("Cada atajo necesita un nombre.")
    tipo = a.get("tipo")
    if tipo not in TIPOS:
        raise ValueError(f"«{nombre}»: elige qué hace el atajo.")
    valor = str(a.get("valor", ""))
    if not valor.strip():
        raise ValueError(f"«{nombre}»: falta completar la acción.")
    if tipo == "teclas":
        try:
            for t in valor.split("+"):
                win.codigo_tecla(t)
        except ValueError:
            raise ValueError(f"«{nombre}»: no reconozco la combinación «{valor}».") from None
    limpio = {"nombre": nombre[:40], "icono": str(a.get("icono") or "⭐")[:8], "tipo": tipo,
              "valor": valor.strip() if tipo != "escribir" else valor,
              "grupo": str(a.get("grupo") or "Atajos").strip()[:30] or "Atajos"}
    color = a.get("color")
    if color:
        if not re.match(r"^#[0-9a-fA-F]{6}$", str(color)):
            raise ValueError(f"«{nombre}»: color inválido.")
        limpio["color"] = color.lower()
    if a.get("confirmar"):
        limpio["confirmar"] = True
    return limpio


def validar_config(nuevo, actual):
    if not isinstance(nuevo, dict):
        raise ValueError("Datos inválidos.")
    cfg = json.loads(json.dumps(actual))
    pin = str(nuevo.get("pin", cfg["pin"]))
    if not re.match(r"^\d{6}$", pin):
        raise ValueError("El PIN debe tener exactamente 6 números.")
    cfg["pin"] = pin
    try:
        puerto = int(nuevo.get("puerto", cfg["puerto"]))
    except (TypeError, ValueError):
        raise ValueError("El puerto debe ser un número.") from None
    if not 1024 <= puerto <= 65535 or puerto == PUERTO_DESCUBRIR:
        raise ValueError(f"Usa un puerto entre 1024 y 65535 (distinto de {PUERTO_DESCUBRIR}).")
    cfg["puerto"] = puerto
    for k in ("ciudad", "pais", "libre_hardware_monitor"):
        if k in nuevo:
            cfg[k] = str(nuevo[k] or "").strip()
    if not cfg.get("ciudad"):
        raise ValueError("Escribe una ciudad para el clima.")
    for k in ("claude_code", "codex"):
        if k in nuevo:
            cfg[k] = bool(nuevo[k])
    if "tema" in nuevo:
        if nuevo["tema"] not in TEMAS:
            raise ValueError("Tema desconocido.")
        cfg["tema"] = nuevo["tema"]
    if "nombre" in nuevo:
        cfg["nombre"] = str(nuevo["nombre"] or "").strip()[:30]
    g = nuevo.get("google") or {}
    cfg["google"] = {"correo": str(g.get("correo", "")).strip(),
                     "clave_app": str(g.get("clave_app", "")).strip(),
                     "calendario_ical": str(g.get("calendario_ical", "")).strip()}
    if cfg["google"]["calendario_ical"] and not cfg["google"]["calendario_ical"].startswith("https://"):
        raise ValueError("La dirección del calendario debe empezar con https://")
    if cfg["google"]["correo"] and "@" not in cfg["google"]["correo"]:
        raise ValueError("El correo de Gmail no parece válido.")
    atajos = nuevo.get("atajos", cfg.get("atajos", []))
    if not isinstance(atajos, list) or len(atajos) > 200:
        raise ValueError("Lista de atajos inválida.")
    cfg["atajos"] = [validar_atajo(a) for a in atajos]
    cfg.pop("lat", None)
    cfg.pop("lon", None)
    return cfg


# ----------------------------------------------------------------- atajos
PROGRAMAS = win.Programas()
MEDIA = {"playpause", "siguiente", "anterior", "volumen+", "volumen-", "silencio"}


def ejecutar_atajo(atajo):
    tipo, valor = atajo.get("tipo"), atajo.get("valor", "")
    print(f"[>] Atajo: {atajo.get('nombre')} ({tipo}: {valor})")
    if tipo == "teclas":
        win.pulsar(valor)
    elif tipo == "app":
        abierto = PROGRAMAS.abrir(valor)
        print(f"    abierto: {abierto}")
    elif tipo == "abrir":
        if ES_WINDOWS:
            os.startfile(os.path.expandvars(valor))  # noqa: S606 - lo define el dueño del PC
        else:
            print(f"    (simulado) abrir {valor}")
    elif tipo == "comando":
        if ES_WINDOWS:
            subprocess.Popen(valor, shell=True, creationflags=win.SIN_VENTANA)  # noqa: S602
        else:
            print(f"    (simulado) comando {valor}")
    elif tipo == "escribir":
        win.escribir(valor)
    else:
        raise ValueError(f"tipo de atajo desconocido: {tipo!r}")


# ----------------------------------------------------------------- estado del PC
class Monitor:
    def __init__(self):
        self.red_prev = psutil.net_io_counters()
        self.t_prev = time.monotonic()
        psutil.cpu_percent(None)
        self.lhm, self.lhm_ok, self.lhm_reintento = {}, False, 0.0
        self.gpu = win.GPU()
        self.gpu_datos = None
        self.musica = None

    def discos(self):
        salida, vistos = [], set()
        for p in psutil.disk_partitions(all=False):
            if "cdrom" in p.opts or not p.fstype:
                continue
            try:
                u = psutil.disk_usage(p.mountpoint)
            except OSError:
                continue
            if (u.total, u.used) in vistos:
                continue
            vistos.add((u.total, u.used))
            salida.append({"nombre": p.mountpoint.rstrip("\\") or p.mountpoint,
                           "usado": u.used, "total": u.total, "pct": u.percent})
        return salida[:4]

    def estado(self):
        ahora = time.monotonic()
        red = psutil.net_io_counters()
        dt = max(ahora - self.t_prev, 0.001)
        bajada = (red.bytes_recv - self.red_prev.bytes_recv) / dt
        subida = (red.bytes_sent - self.red_prev.bytes_sent) / dt
        self.red_prev, self.t_prev = red, ahora
        mem = psutil.virtual_memory()
        frec = psutil.cpu_freq()
        bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        g = self.gpu_datos or {}
        return {
            "tipo": "estado", "equipo": socket.gethostname(),
            "cpu": psutil.cpu_percent(None),
            "cpu_ghz": round(frec.current / 1000, 2) if frec and frec.current else None,
            "cpu_temp": self.lhm.get("cpu_temp"),
            "gpu_nombre": g.get("nombre"),
            "gpu_carga": g.get("carga", self.lhm.get("gpu_carga")),
            "gpu_temp": g.get("temp", self.lhm.get("gpu_temp")),
            "gpu_mem": [g["mem_usada"], g["mem_total"]] if g.get("mem_total") else None,
            "ram_pct": mem.percent, "ram_usada": mem.used, "ram_total": mem.total,
            "bajada": bajada, "subida": subida, "discos": self.discos(),
            "bateria": {"pct": round(bat.percent), "enchufado": bat.power_plugged} if bat else None,
            "encendido": int(time.time() - psutil.boot_time()),
            "musica": self.musica,
        }

    async def actualizar_lhm(self, http, url):
        if not url or (not self.lhm_ok and time.monotonic() < self.lhm_reintento):
            return
        try:
            async with http.get(url, timeout=ClientTimeout(total=1.5)) as r:
                self.lhm = datos.leer_lhm(await r.json(content_type=None))
            if not self.lhm_ok:
                print("[i] LibreHardwareMonitor conectado: se mostrarán las temperaturas.")
            self.lhm_ok = True
        except Exception:  # noqa: BLE001
            self.lhm, self.lhm_ok = {}, False
            self.lhm_reintento = time.monotonic() + 30


# ----------------------------------------------------------------- servidor
class Agente:
    def __init__(self):
        self.cfg = cargar_config()
        self.cfg_mtime = CONFIG_PATH.stat().st_mtime
        self.monitor = Monitor()
        self.procesos = win.Procesos()
        self.volumen = win.Volumen()
        self.clientes = set()
        self.fallos = {}
        self.cache = {}  # último mensaje de cada tipo, para quien se conecta
        self.proximo = {}  # cuándo toca actualizar cada dato lento

    def revisar_config(self):
        try:
            m = CONFIG_PATH.stat().st_mtime
        except FileNotFoundError:
            return False
        if m == self.cfg_mtime:
            return False
        self.cfg_mtime = m
        nuevo = cargar_config(self.cfg)
        if nuevo is self.cfg:
            return False
        self.cfg = nuevo
        print("[i] config.json cambió: ajustes recargados.")
        return True

    def mensaje_config(self):
        g = self.cfg.get("google") or {}
        nombre = (self.cfg.get("nombre") or os.environ.get("USERNAME") or os.environ.get("USER") or "").strip()
        return {"tipo": "config", "version": VERSION, "equipo": socket.gethostname(),
                "tema": self.cfg.get("tema") if self.cfg.get("tema") in TEMAS else "aura",
                "nombre": nombre[:1].upper() + nombre[1:],
                "google_correo": bool(g.get("correo") and g.get("clave_app")),
                "google_calendario": bool(g.get("calendario_ical")),
                "atajos": [{"nombre": a.get("nombre", "?"), "icono": a.get("icono", "⭐"),
                            "grupo": a.get("grupo") or "Atajos", "color": a.get("color"),
                            "confirmar": bool(a.get("confirmar"))}
                           for a in self.cfg.get("atajos", [])]}

    async def difundir(self, msg, guardar=True):
        if guardar:
            self.cache[msg["tipo"]] = msg
        texto = json.dumps(msg, ensure_ascii=False)
        for ws in list(self.clientes):
            try:
                await ws.send_str(texto)
            except Exception:  # noqa: BLE001
                self.clientes.discard(ws)

    def pin_valido(self, ip, pin):
        intentos, hasta = self.fallos.get(ip, (0, 0))
        if time.time() < hasta:
            return None
        if secrets.compare_digest(str(pin or ""), str(self.cfg["pin"])):
            self.fallos.pop(ip, None)
            return True
        intentos += 1
        self.fallos[ip] = (intentos, 0)
        if intentos >= 5:
            self.fallos[ip] = (0, time.time() + 60)
            print(f"[!] Demasiados PIN incorrectos desde {ip}: bloqueado 1 minuto.")
        return False

    # ------------------------------------------------------------- MiPanel Ajustes (solo desde este PC)
    def _local(self, request, escribir=False):
        """Solo el propio PC puede ver o cambiar los ajustes.

        Además del origen de la conexión se revisan Host y Origin, y se exige una
        cabecera propia: así ninguna página web abierta en el PC puede usar esta API.
        """
        if request.remote not in ("127.0.0.1", "::1"):
            raise web.HTTPForbidden(text="Los ajustes solo se pueden abrir desde el mismo PC.")
        host = (request.host or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost", "[::1]"):
            raise web.HTTPForbidden(text="Host no permitido.")
        origen = request.headers.get("Origin")
        if origen and not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?$", origen):
            raise web.HTTPForbidden(text="Origen no permitido.")
        if escribir and request.headers.get("X-MiPanel") != "1":
            raise web.HTTPForbidden(text="Falta la cabecera de MiPanel.")

    async def ajustes(self, request):
        self._local(request)
        archivo = AQUI / "panel" / "ajustes.html"
        if not archivo.exists():
            return web.Response(status=500, content_type="text/html", text=(
                "<body style='background:#1b1c20;color:#eceae5;font-family:sans-serif;padding:40px'>"
                "<h2>Falta el archivo de los ajustes</h2><p>No encuentro <b>panel\\ajustes.html</b> en "
                f"{AQUI}. Copia de nuevo la carpeta <b>agente</b> completa desde el zip.</p></body>"))
        return web.FileResponse(archivo, headers={"Cache-Control": "no-cache"})

    async def api_leer(self, request):
        self._local(request, escribir=True)
        cfg = json.loads(json.dumps(self.cfg))
        cfg.pop("lat", None)
        cfg.pop("lon", None)
        return web.json_response({"config": cfg, "version": VERSION, "equipo": socket.gethostname(),
                                  "ruta": str(CONFIG_PATH), "ips": ips_locales(),
                                  "conectados": len(self.clientes)})

    async def api_guardar(self, request):
        self._local(request, escribir=True)
        try:
            nuevo = await request.json()
            limpio = validar_config(nuevo, self.cfg)
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        reiniciar = limpio["puerto"] != self.cfg["puerto"]
        guardar_config(limpio)
        self.cfg_mtime = CONFIG_PATH.stat().st_mtime
        cambio_ciudad = (limpio.get("ciudad"), limpio.get("pais")) != (self.cfg.get("ciudad"), self.cfg.get("pais"))
        self.cfg = cargar_config(self.cfg)
        if cambio_ciudad:
            self.proximo.pop("clima", None)
        self.proximo.pop("calendario", None)
        self.proximo.pop("correo", None)
        await self.difundir(self.mensaje_config(), guardar=False)
        print("[i] Ajustes guardados desde MiPanel Ajustes.")
        return web.json_response({"ok": True, "reiniciar": reiniciar})

    async def api_programas(self, request):
        self._local(request, escribir=True)
        try:
            nombres = await asyncio.to_thread(PROGRAMAS.nombres)
        except Exception as e:  # noqa: BLE001
            return web.json_response({"ok": False, "error": f"No pude leer el menú Inicio: {e}"})
        return web.json_response({"ok": True, "programas": nombres})

    async def api_probar(self, request):
        self._local(request, escribir=True)
        try:
            atajo = validar_atajo(await request.json())
            await asyncio.to_thread(ejecutar_atajo, atajo)
        except Exception as e:  # noqa: BLE001
            return web.json_response({"ok": False, "error": str(e)})
        return web.json_response({"ok": True})

    async def index(self, request):
        return web.FileResponse(AQUI / "panel" / "index.html", headers={"Cache-Control": "no-cache"})

    async def ws(self, request):
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1 << 20)
        await ws.prepare(request)
        ok = self.pin_valido(request.remote, request.query.get("pin"))
        if ok is not True:
            await ws.send_json({"tipo": "error", "motivo": "bloqueado" if ok is None else "pin"})
            await ws.close()
            return ws
        print(f"[+] Celular conectado: {request.remote}")
        self.clientes.add(ws)
        await ws.send_str(json.dumps(self.mensaje_config(), ensure_ascii=False))
        await ws.send_str(json.dumps(self.monitor.estado(), ensure_ascii=False))
        for msg in list(self.cache.values()):
            await ws.send_str(json.dumps(msg, ensure_ascii=False))
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    d = json.loads(msg.data)
                except ValueError:
                    continue
                try:
                    await self.accion(d, ws)
                    if d.get("id") is not None:
                        await ws.send_json({"tipo": "hecho", "id": d["id"], "ok": True})
                except Exception as e:  # noqa: BLE001
                    print(f"[!] Error en «{d.get('accion')}»: {e}")
                    await ws.send_json({"tipo": "hecho", "id": d.get("id"), "ok": False, "texto": str(e)})
        finally:
            self.clientes.discard(ws)
            print(f"[-] Celular desconectado: {request.remote}")
        return ws

    async def accion(self, m, ws):
        a = m.get("accion")
        # --- movimiento del mouse: directo, sin hilos, para que no haya retraso
        if a == "mover":
            win.mover(m.get("dx", 0), m.get("dy", 0))
        elif a == "rueda":
            win.rueda(m.get("dy", 0), m.get("dx", 0))
        elif a == "clic":
            win.clic(m.get("boton", "izq"), m.get("tipo", "clic"))
        elif a == "escribir":
            await asyncio.to_thread(win.escribir, str(m.get("texto", ""))[:5000])
        elif a == "tecla":
            await asyncio.to_thread(win.pulsar, str(m.get("valor", "")))
        elif a == "media" and m.get("valor") in MEDIA:
            await asyncio.to_thread(win.pulsar, m["valor"])
            await asyncio.sleep(0.4)
            self.monitor.musica = await datos.que_suena()
        elif a == "atajo":
            atajos = self.cfg.get("atajos", [])
            i = int(m.get("indice", -1))
            if not 0 <= i < len(atajos):
                raise ValueError("ese atajo ya no existe")
            await asyncio.to_thread(ejecutar_atajo, atajos[i])
        elif a == "ventana":
            await asyncio.to_thread(win.ventana, m.get("hwnd"), m.get("op"))
            await asyncio.sleep(0.25)
            await self.difundir({"tipo": "ventanas", "lista": await asyncio.to_thread(win.ventanas)})
        elif a == "volumen":
            await self.volumen.poner(valor=m.get("valor"), silencio=m.get("silencio"), pid=m.get("pid"))
            await self.difundir(dict(await self.volumen.leer(), tipo="volumen"))
        elif a == "abrir_url":
            url = str(m.get("url", ""))
            if not url.startswith("https://"):
                raise ValueError("solo se abren direcciones https")
            if ES_WINDOWS:
                os.startfile(url)  # noqa: S606
            else:
                print(f"    (simulado) abrir {url}")
        elif a == "actualizar":
            self.proximo = {}
        else:
            raise ValueError(f"acción desconocida: {a}")

    # ------------------------------------------------------------- tareas de fondo
    async def bucle_rapido(self, http):
        n = 0
        while True:
            if n % 5 == 0 and self.revisar_config():
                await self.difundir(self.mensaje_config(), guardar=False)
            if self.clientes:
                if n % 2 == 0:
                    self.monitor.gpu_datos = await asyncio.to_thread(self.monitor.gpu.leer)
                    await self.monitor.actualizar_lhm(http, self.cfg.get("libre_hardware_monitor"))
                self.monitor.musica = await datos.que_suena()
                await self.difundir(self.monitor.estado(), guardar=False)
                if n % 2 == 1:
                    top = await asyncio.to_thread(self.procesos.top)
                    await self.difundir({"tipo": "procesos", "lista": top})
                    await self.difundir(dict(await self.volumen.leer(), tipo="volumen"))
                    await self.difundir({"tipo": "ventanas", "lista": await asyncio.to_thread(win.ventanas)})
            n += 1
            await asyncio.sleep(1)

    async def bucle_lento(self, http):
        """Clima, IA, calendario y correo: cada uno con su propio ritmo."""
        ciudad_prev = None
        while True:
            ahora = time.monotonic()

            async def toca(clave, cada, tarea):
                if self.proximo.get(clave, 0) > ahora:
                    return
                try:
                    await tarea()
                    self.proximo[clave] = ahora + cada
                except Exception as e:  # noqa: BLE001
                    print(f"[!] {clave}: {e}")
                    self.proximo[clave] = ahora + min(cada, 120)
                    return e

            ciudad = (self.cfg.get("ciudad"), self.cfg.get("pais"))
            if ciudad != ciudad_prev:
                if ciudad_prev is not None:
                    self.cfg["lat"] = self.cfg["lon"] = None
                self.proximo.pop("clima", None)
                ciudad_prev = ciudad

            async def clima():
                await self.difundir(dict(await datos.obtener_clima(http, self.cfg), tipo="clima"))
            await toca("clima", 900, clima)

            if self.clientes:
                async def ia():
                    msg = {"tipo": "ia"}
                    if self.cfg.get("claude_code", True):
                        try:
                            msg["claude"] = await datos.uso_claude(http)
                        except Exception as e:  # noqa: BLE001
                            msg["claude"] = {"ok": False, "motivo": f"Sin conexión con Claude: {e}"}
                    if self.cfg.get("codex", True):
                        msg["codex"] = await asyncio.to_thread(datos.uso_codex)
                    await self.difundir(msg)
                await toca("ia", 120, ia)

                async def sesiones():
                    s = await asyncio.to_thread(datos.sesiones_claude)
                    await self.difundir(dict(s, tipo="sesiones"))
                await toca("sesiones", 5, sesiones)

                g = self.cfg.get("google") or {}
                if g.get("calendario_ical"):
                    async def cal():
                        try:
                            r = await datos.calendario(http, g["calendario_ical"])
                        except ImportError:
                            r = {"ok": False, "motivo": "Faltan módulos: ejecuta instalar.bat de nuevo."}
                        except Exception as e:  # noqa: BLE001
                            r = {"ok": False, "motivo": f"No pude leer el calendario: {e}"}
                        await self.difundir(dict(r, tipo="calendario"))
                    await toca("calendario", 600, cal)
                if g.get("correo") and g.get("clave_app"):
                    async def mail():
                        try:
                            r = await asyncio.to_thread(datos.correo, g["correo"], g["clave_app"])
                        except Exception as e:  # noqa: BLE001
                            texto = str(e)
                            if "AUTHENTICATIONFAILED" in texto or "Invalid credentials" in texto:
                                texto = "Gmail rechazó la contraseña de aplicación. Revisa config.json."
                            r = {"ok": False, "motivo": texto}
                        await self.difundir(dict(r, tipo="correo"))
                    await toca("correo", 120, mail)
            await asyncio.sleep(2)


class Descubrimiento(asyncio.DatagramProtocol):
    def __init__(self, puerto_http):
        self.puerto_http = puerto_http

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if data.strip() == b"MIPANEL?":
            r = json.dumps({"mipanel": VERSION, "nombre": socket.gethostname(), "puerto": self.puerto_http})
            self.transport.sendto(r.encode(), addr)


def ips_locales():
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    for addrs in psutil.net_if_addrs().values():
        for a in addrs:
            if a.family == socket.AF_INET and not a.address.startswith(("127.", "169.254.")) and a.address not in ips:
                ips.append(a.address)
    return ips


def mostrar_bienvenida(cfg):
    puerto, pin = cfg["puerto"], cfg["pin"]
    ips = ips_locales()
    print("=" * 60)
    print(f"  MiPanel {VERSION} funcionando en {socket.gethostname()}")
    print("=" * 60)
    print(f"  PIN para el celular:  {pin}")
    print()
    print("  App Android: toca «Buscar PC» y escribe el PIN.")
    print("  Navegador del celular: abre una de estas direcciones")
    for ip in ips:
        print(f"     http://{ip}:{puerto}")
    print()
    if ips:
        try:
            import qrcode
            q = qrcode.QRCode(border=1)
            q.add_data(f"http://{ips[0]}:{puerto}/?pin={pin}")
            q.make()
            print("  O escanea este QR con la cámara del celular:")
            q.print_ascii(invert=True)
        except Exception:  # noqa: BLE001
            pass
    g = cfg.get("google") or {}
    if not (g.get("correo") and g.get("clave_app")):
        print("  [i] Gmail sin configurar (ver LEEME.md).")
    if not g.get("calendario_ical"):
        print("  [i] Google Calendar sin configurar (ver LEEME.md).")
    print(f"  Ajustes (en este PC): http://127.0.0.1:{puerto}/ajustes  o  «MiPanel Ajustes» en el escritorio")
    print("  Cierra esta ventana para detener MiPanel.")
    print("=" * 60)


async def principal():
    agente = Agente()
    cfg = agente.cfg
    app = web.Application()
    app.router.add_get("/", agente.index)
    app.router.add_get("/ws", agente.ws)
    app.router.add_get("/favicon.ico", lambda r: web.Response(status=204))
    app.router.add_static("/fuentes/", AQUI / "panel" / "fuentes", append_version=False)
    app.router.add_get("/ajustes", agente.ajustes)
    app.router.add_get("/api/config", agente.api_leer)
    app.router.add_post("/api/config", agente.api_guardar)
    app.router.add_get("/api/programas", agente.api_programas)
    app.router.add_post("/api/probar", agente.api_probar)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    otra = version_en_marcha(0.5)
    if otra and otra != VERSION:
        print(f"[i] Había un MiPanel {otra} abierto: lo cierro para usar la versión {VERSION}.")
        cerrar_mipanel_antiguo(cfg["puerto"])
        await asyncio.sleep(1)
    try:
        await web.TCPSite(runner, "0.0.0.0", cfg["puerto"]).start()
    except OSError:
        print(f"[!] El puerto {cfg['puerto']} está ocupado. ¿MiPanel ya está abierto?")
        print(f"    Si no, cambia \"puerto\" en {CONFIG_PATH}")
        return
    loop = asyncio.get_running_loop()
    try:
        await loop.create_datagram_endpoint(lambda: Descubrimiento(cfg["puerto"]),
                                            local_addr=("0.0.0.0", PUERTO_DESCUBRIR))
    except OSError as e:
        print(f"[!] Búsqueda automática desactivada (puerto UDP {PUERTO_DESCUBRIR}): {e}")
    mostrar_bienvenida(cfg)
    async with ClientSession(timeout=ClientTimeout(total=20)) as http:
        await asyncio.gather(agente.bucle_rapido(http), agente.bucle_lento(http))


def version_en_marcha(timeout=1.0):
    """Versión del MiPanel que ya está corriendo en este PC (None si no hay ninguno)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(timeout)
        s.sendto(b"MIPANEL?", ("127.0.0.1", PUERTO_DESCUBRIR))
        datos, _ = s.recvfrom(1024)
        s.close()
        return json.loads(datos.decode()).get("mipanel")
    except (OSError, ValueError):
        return None


def cerrar_mipanel_antiguo(puerto):
    """Cierra un MiPanel de otra versión que siga ocupando el puerto."""
    cerrados = 0
    pids = set()
    try:
        for c in psutil.net_connections(kind="inet"):
            if c.laddr and c.laddr.port in (puerto, PUERTO_DESCUBRIR) and c.pid and c.pid != os.getpid():
                pids.add(c.pid)
    except (psutil.Error, OSError):
        pass
    if not pids:  # sin permiso para ver las conexiones: se buscan los procesos por nombre
        for p in psutil.process_iter(["pid", "cmdline"]):
            if p.pid != os.getpid() and "mipanel.py" in " ".join(p.info.get("cmdline") or []).lower():
                pids.add(p.pid)
    for pid in pids:
        try:
            proc = psutil.Process(pid)
            if "mipanel" not in " ".join(proc.cmdline()).lower():
                continue  # otro programa usa el puerto: no se toca
            proc.terminate()
            proc.wait(5)
            cerrados += 1
        except (psutil.Error, OSError):
            pass
    return cerrados


def abrir_ajustes():
    """Abre MiPanel Ajustes en una ventana propia (Edge en modo aplicación).

    Si MiPanel no está corriendo, lo inicia en segundo plano primero.
    """
    cfg = cargar_config()
    puerto = cfg["puerto"]
    url = f"http://127.0.0.1:{puerto}/ajustes"

    def vivo():
        try:
            socket.create_connection(("127.0.0.1", puerto), 1).close()
            return True
        except OSError:
            return False

    otra = version_en_marcha()
    if otra and otra != VERSION:
        # quedó abierto un MiPanel anterior (por ejemplo, el que inicia con Windows): se reemplaza
        cerrar_mipanel_antiguo(puerto)
        for _ in range(20):
            if not vivo():
                break
            time.sleep(0.25)
    if not vivo():
        exe = sys.executable
        if ES_WINDOWS and exe.lower().endswith("python.exe"):
            exe = exe[:-10] + "pythonw.exe"
        banderas = 0x00000008 | 0x00000200 if ES_WINDOWS else 0  # sin consola, independiente
        subprocess.Popen([exe, str(AQUI / "mipanel.py")], cwd=str(AQUI), creationflags=banderas)
        for _ in range(60):
            time.sleep(0.25)
            if vivo():
                break
    if ES_WINDOWS:
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            edge = Path(base or "") / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if base and edge.exists():
                subprocess.Popen([str(edge), f"--app={url}", "--window-size=1240,860"])
                return
    import webbrowser
    webbrowser.open(url)


def listar_apps():
    print("Programas que MiPanel puede abrir con \"tipo\": \"app\":\n")
    for n in PROGRAMAS.nombres():
        print("  " + n)
    print("\nEn \"valor\" basta con una parte del nombre, por ejemplo \"Photoshop\".")


if __name__ == "__main__":
    if ES_WINDOWS:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    if "--ajustes" in sys.argv:
        abrir_ajustes()
        sys.exit(0)
    if "--apps" in sys.argv:
        listar_apps()
        if ES_WINDOWS:
            input("\nPresiona Enter para cerrar.")
        sys.exit(0)
    try:
        asyncio.run(principal())
    except KeyboardInterrupt:
        pass
