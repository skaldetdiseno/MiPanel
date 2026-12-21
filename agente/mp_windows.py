"""
Control de Windows para MiPanel: teclado, mouse, ventanas, volumen,
programas del menú Inicio, procesos y GPU.

En otros sistemas (para pruebas) las funciones se simulan.
"""
import json
import os
import subprocess
import sys
import time

import psutil

ES_WINDOWS = sys.platform == "win32"
SIN_VENTANA = 0x08000000 if ES_WINDOWS else 0  # CREATE_NO_WINDOW: sin consolas que parpadeen

if ES_WINDOWS:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    dwmapi = ctypes.WinDLL("dwmapi")
    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _UNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]

    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.IsWindow.argtypes = [wintypes.HWND]
    dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.POINTER(ctypes.c_int), wintypes.DWORD]


# ------------------------------------------------------------------ teclado
VK = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B,
    "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "espacio": 0x20, "space": 0x20,
    "backspace": 0x08, "retroceso": 0x08, "supr": 0x2E, "delete": 0x2E, "inicio": 0x24, "home": 0x24,
    "fin": 0x23, "end": 0x23, "repag": 0x21, "pageup": 0x21, "avpag": 0x22, "pagedown": 0x22,
    "arriba": 0x26, "up": 0x26, "abajo": 0x28, "down": 0x28, "izquierda": 0x25, "left": 0x25,
    "derecha": 0x27, "right": 0x27, "impr": 0x2C, "printscreen": 0x2C,
    "playpause": 0xB3, "siguiente": 0xB0, "anterior": 0xB1, "stop": 0xB2,
    "volumen+": 0xAF, "volumen-": 0xAE, "silencio": 0xAD,
}
VK.update({f"f{i}": 0x6F + i for i in range(1, 25)})
EXTENDIDAS = {0x5B, 0x2E, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x2C,
              0xB3, 0xB0, 0xB1, 0xB2, 0xAF, 0xAE, 0xAD}
KEYUP, EXTENDED, UNICODE = 0x0002, 0x0001, 0x0004


def codigo_tecla(nombre):
    n = nombre.strip().lower()
    if n in VK:
        return VK[n]
    if len(n) == 1 and n.isascii() and n.isalnum():
        return ord(n.upper())
    raise ValueError(f"tecla desconocida: {nombre!r}")


def _enviar(entradas):
    if not entradas:
        return
    arr = (INPUT * len(entradas))(*entradas)
    user32.SendInput(len(entradas), arr, ctypes.sizeof(INPUT))


def _tecla(vk, arriba=False):
    flags = (KEYUP if arriba else 0) | (EXTENDED if vk in EXTENDIDAS else 0)
    return INPUT(type=1, u=_UNION(ki=KEYBDINPUT(vk, 0, flags, 0, 0)))


def pulsar(combinacion):
    """'ctrl+shift+esc', 'playpause', 'win+d'..."""
    codigos = [codigo_tecla(t) for t in combinacion.split("+") if t.strip()]
    if not ES_WINDOWS:
        print(f"    (simulado) teclas {combinacion}")
        return
    _enviar([_tecla(c) for c in codigos] + [_tecla(c, True) for c in reversed(codigos)])


def escribir(texto):
    """Escribe texto tal cual (acentos, ñ, emojis) en la ventana activa."""
    if not ES_WINDOWS:
        print(f"    (simulado) escribir {texto!r}")
        return
    entradas = []
    for ch in texto.replace("\r\n", "\n"):
        if ch == "\n":
            entradas += [_tecla(0x0D), _tecla(0x0D, True)]
            continue
        datos = ch.encode("utf-16-le")
        for i in range(0, len(datos), 2):
            u = int.from_bytes(datos[i:i + 2], "little")
            entradas.append(INPUT(type=1, u=_UNION(ki=KEYBDINPUT(0, u, UNICODE, 0, 0))))
            entradas.append(INPUT(type=1, u=_UNION(ki=KEYBDINPUT(0, u, UNICODE | KEYUP, 0, 0))))
    for i in range(0, len(entradas), 200):
        _enviar(entradas[i:i + 200])


# ------------------------------------------------------------------ mouse
_BOTONES = {"izq": (0x0002, 0x0004), "der": (0x0008, 0x0010), "medio": (0x0020, 0x0040)}


def _mouse(flags, dx=0, dy=0, datos=0):
    return INPUT(type=0, u=_UNION(mi=MOUSEINPUT(dx, dy, datos & 0xFFFFFFFF, flags, 0, 0)))


def mover(dx, dy):
    if ES_WINDOWS:
        _enviar([_mouse(0x0001, int(dx), int(dy))])


def clic(boton="izq", tipo="clic"):
    if boton not in _BOTONES:
        raise ValueError("botón desconocido")
    abajo, arriba = _BOTONES[boton]
    if not ES_WINDOWS:
        print(f"    (simulado) clic {boton} {tipo}")
        return
    if tipo == "abajo":
        _enviar([_mouse(abajo)])
    elif tipo == "arriba":
        _enviar([_mouse(arriba)])
    elif tipo == "doble":
        _enviar([_mouse(abajo), _mouse(arriba), _mouse(abajo), _mouse(arriba)])
    else:
        _enviar([_mouse(abajo), _mouse(arriba)])


def rueda(dy=0, dx=0):
    if not ES_WINDOWS:
        return
    e = []
    if dy:
        e.append(_mouse(0x0800, datos=int(dy)))
    if dx:
        e.append(_mouse(0x1000, datos=int(dx)))
    _enviar(e)


# ------------------------------------------------------------------ ventanas
def ventanas():
    """Ventanas abiertas como las muestra la barra de tareas."""
    if not ES_WINDOWS:
        return [
            {"id": 1, "titulo": "MiPanel – Visual Studio Code", "app": "Visual Studio Code", "min": False, "activa": True},
            {"id": 2, "titulo": "proyecto_final.psd @ 66,7% (RGB/8)", "app": "Photoshop", "min": False, "activa": False},
            {"id": 3, "titulo": "Bandeja de entrada - Gmail - Google Chrome", "app": "Google Chrome", "min": True, "activa": False},
            {"id": 4, "titulo": "escena_interior.max - Autodesk 3ds Max 2025", "app": "3ds Max", "min": False, "activa": False},
        ]
    lista, activa = [], user32.GetForegroundWindow()

    def cada(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # GW_OWNER
            return True
        if user32.GetWindowLongW(hwnd, -20) & 0x80:  # WS_EX_TOOLWINDOW
            return True
        oculta = ctypes.c_int(0)
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(oculta), ctypes.sizeof(oculta))  # DWMWA_CLOAKED
        if oculta.value:
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            nombre = psutil.Process(pid.value).name()
        except (psutil.Error, ValueError):
            nombre = ""
        if buf.value == "Program Manager" or nombre.lower() in ("textinputhost.exe", "shellexperiencehost.exe"):
            return True
        lista.append({"id": int(hwnd), "titulo": buf.value, "app": nombre_bonito(nombre),
                      "min": bool(user32.IsIconic(hwnd)), "activa": hwnd == activa})
        return True

    user32.EnumWindows(EnumWindowsProc(cada), 0)
    return lista


def ventana(hwnd, op):
    if not ES_WINDOWS:
        print(f"    (simulado) ventana {hwnd} {op}")
        return
    hwnd = wintypes.HWND(int(hwnd))
    if not user32.IsWindow(hwnd):
        raise ValueError("esa ventana ya se cerró")
    if op == "activar":
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        # Windows solo deja cambiar de ventana si "hubo teclado": se simula un Alt.
        _enviar([_tecla(0x12), _tecla(0x12, True)])
        user32.SetForegroundWindow(hwnd)
    elif op == "minimizar":
        user32.ShowWindow(hwnd, 6)
    elif op == "maximizar":
        user32.ShowWindow(hwnd, 9 if user32.IsZoomed(hwnd) else 3)
    elif op == "cerrar":
        user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE: la app puede preguntar si guardar
    else:
        raise ValueError("operación desconocida")


# ------------------------------------------------------------------ nombres de programas
NOMBRES = {
    "chrome": "Google Chrome", "msedge": "Microsoft Edge", "firefox": "Firefox", "brave": "Brave",
    "code": "Visual Studio Code", "node": "Node.js", "python": "Python", "pythonw": "Python",
    "claude": "Claude", "codex": "Codex", "photoshop": "Photoshop", "illustrator": "Illustrator",
    "afterfx": "After Effects", "aerender": "After Effects", "3dsmax": "3ds Max", "blender": "Blender",
    "explorer": "Explorador", "discord": "Discord", "spotify": "Spotify", "steam": "Steam",
    "dwm": "Escritorio de Windows", "msmpeng": "Antivirus", "searchhost": "Búsqueda de Windows",
    "docker desktop": "Docker Desktop", "com.docker.backend": "Docker Desktop", "vmmem": "WSL / Docker",
    "vmmemwsl": "WSL / Docker", "obs64": "OBS Studio", "whatsapp": "WhatsApp", "teams": "Teams",
    "ms-teams": "Teams", "notepad": "Bloc de notas", "taskmgr": "Administrador de tareas",
    "creative cloud": "Creative Cloud", "adobe desktop service": "Creative Cloud", "coreSync": "Creative Cloud",
    "vray": "V-Ray", "coronarenderer": "Corona", "premiere pro": "Premiere Pro", "adobe premiere pro": "Premiere Pro",
    "mediaencoder": "Media Encoder", "adobe media encoder": "Media Encoder",
}


def nombre_bonito(proceso):
    base = proceso[:-4] if proceso.lower().endswith(".exe") else proceso
    return NOMBRES.get(base.lower(), base[:1].upper() + base[1:] if base else "?")


# ------------------------------------------------------------------ procesos
class Procesos:
    """Uso de CPU agrupado por programa (como el Administrador de tareas)."""

    IGNORAR = {"system idle process", "idle", "system", "registry", "memory compression"}

    def __init__(self):
        self.procs = {}
        self.ncpu = psutil.cpu_count() or 1

    def top(self, n=6):
        vistos, grupos = set(), {}
        for p in psutil.process_iter(["name"]):
            vistos.add(p.pid)
            if p.pid not in self.procs:
                self.procs[p.pid] = p
                try:
                    p.cpu_percent(None)
                except psutil.Error:
                    pass
                continue
            nombre = (p.info.get("name") or "").strip()
            if not nombre or nombre.lower().replace(".exe", "") in self.IGNORAR:
                continue
            try:
                uso = self.procs[p.pid].cpu_percent(None) / self.ncpu
            except psutil.Error:
                continue
            g = grupos.setdefault(nombre_bonito(nombre), [0.0, 0])
            g[0] += uso
            g[1] += 1
        for pid in list(self.procs):
            if pid not in vistos:
                del self.procs[pid]
        orden = sorted(grupos.items(), key=lambda kv: kv[1][0], reverse=True)[:n]
        return [{"app": k, "cpu": round(v[0], 1), "n": v[1]} for k, v in orden]


# ------------------------------------------------------------------ GPU (NVIDIA)
class GPU:
    def __init__(self):
        self.disponible = ES_WINDOWS or bool(_which("nvidia-smi"))
        self.ultimo = None

    def leer(self):
        if not self.disponible:
            return None
        try:
            r = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=3, creationflags=SIN_VENTANA)
            nombre, carga, temp, usada, total = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
            self.ultimo = {"nombre": nombre.replace("NVIDIA ", "").replace("GeForce ", ""),
                           "carga": float(carga), "temp": float(temp),
                           "mem_usada": float(usada) * 1048576, "mem_total": float(total) * 1048576}
            return self.ultimo
        except (OSError, IndexError, ValueError, subprocess.SubprocessError):
            self.disponible = False  # sin tarjeta NVIDIA: se usa LibreHardwareMonitor si está
            return None


def _which(nombre):
    from shutil import which
    return which(nombre)


# ------------------------------------------------------------------ volumen
class Volumen:
    """Volumen general y por aplicación (Core Audio de Windows, vía pycaw)."""

    def __init__(self):
        from concurrent.futures import ThreadPoolExecutor
        self.ok = False
        self.motivo = ""
        self.sim = {"general": 42, "silencio": False, "apps": [
            {"pid": 11, "app": "Spotify", "vol": 80, "silencio": False},
            {"pid": 12, "app": "Google Chrome", "vol": 100, "silencio": False},
            {"pid": 13, "app": "Discord", "vol": 65, "silencio": True}]}
        if not ES_WINDOWS:
            self.hilo = None
            return
        try:
            import comtypes  # noqa: F401
            import pycaw.pycaw  # noqa: F401
        except ImportError:
            self.motivo = "Falta pycaw: ejecuta instalar.bat"
            self.hilo = None
            return
        import comtypes
        # Core Audio es COM: todo se hace en un solo hilo inicializado para COM.
        self.hilo = ThreadPoolExecutor(max_workers=1, initializer=comtypes.CoInitialize)
        self.ok = True

    def _general(self):
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        dev = AudioUtilities.GetSpeakers()
        if hasattr(dev, "EndpointVolume"):
            return dev.EndpointVolume
        return cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))

    def _leer(self):
        from pycaw.pycaw import AudioUtilities
        g = self._general()
        apps = []
        for s in AudioUtilities.GetAllSessions():
            if not s.Process:
                continue
            try:
                v = s.SimpleAudioVolume
                apps.append({"pid": s.Process.pid, "app": nombre_bonito(s.Process.name()),
                             "vol": round(v.GetMasterVolume() * 100), "silencio": bool(v.GetMute())})
            except Exception:  # noqa: BLE001
                continue
        unicos = {}
        for a in apps:
            unicos.setdefault(a["app"], a)
        return {"general": round(g.GetMasterVolumeLevelScalar() * 100), "silencio": bool(g.GetMute()),
                "apps": sorted(unicos.values(), key=lambda a: a["app"])}

    def _poner(self, valor=None, silencio=None, pid=None):
        from pycaw.pycaw import AudioUtilities
        if pid is None:
            g = self._general()
            if valor is not None:
                g.SetMasterVolumeLevelScalar(max(0, min(100, float(valor))) / 100, None)
                if g.GetMute():
                    g.SetMute(0, None)
            if silencio is not None:
                g.SetMute(1 if silencio else 0, None)
            return
        nombre = None
        sesiones = [s for s in AudioUtilities.GetAllSessions() if s.Process]
        for s in sesiones:
            if s.Process.pid == int(pid):
                nombre = nombre_bonito(s.Process.name())
        if nombre is None:
            raise ValueError("esa app ya no está sonando")
        for s in sesiones:  # todas las sesiones del mismo programa
            if nombre_bonito(s.Process.name()) == nombre:
                v = s.SimpleAudioVolume
                if valor is not None:
                    v.SetMasterVolume(max(0, min(100, float(valor))) / 100, None)
                if silencio is not None:
                    v.SetMute(1 if silencio else 0, None)

    async def leer(self):
        import asyncio
        if not ES_WINDOWS:
            return dict(self.sim, ok=True)
        if not self.ok:
            return {"ok": False, "motivo": self.motivo}
        try:
            datos = await asyncio.get_running_loop().run_in_executor(self.hilo, self._leer)
            return dict(datos, ok=True)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "motivo": f"No pude leer el volumen: {e}"}

    async def poner(self, **kw):
        import asyncio
        if not ES_WINDOWS:
            if kw.get("pid") is None:
                if kw.get("valor") is not None:
                    self.sim["general"] = int(kw["valor"])
                if kw.get("silencio") is not None:
                    self.sim["silencio"] = bool(kw["silencio"])
            else:
                for a in self.sim["apps"]:
                    if a["pid"] == int(kw["pid"]):
                        if kw.get("valor") is not None:
                            a["vol"] = int(kw["valor"])
                        if kw.get("silencio") is not None:
                            a["silencio"] = bool(kw["silencio"])
            return
        if not self.ok:
            raise ValueError(self.motivo)
        await asyncio.get_running_loop().run_in_executor(self.hilo, lambda: self._poner(**kw))


# ------------------------------------------------------------------ programas del menú Inicio
class Programas:
    """Encuentra programas por nombre en el menú Inicio, sin depender de rutas ni versiones."""

    def __init__(self):
        self.lista = []
        self.cuando = 0.0

    def _cargar(self):
        if time.monotonic() - self.cuando < 600 and self.lista:
            return
        if not ES_WINDOWS:  # lista de ejemplo para pruebas fuera de Windows
            self.lista = [{"Name": n, "AppID": n} for n in (
                "Adobe Photoshop 2025", "Adobe Illustrator 2025", "Adobe After Effects 2025",
                "Adobe Premiere Pro 2025", "3ds Max 2025", "Blender 4.3", "Claude", "Google Chrome",
                "Visual Studio Code", "Spotify", "Discord", "Calculadora", "Bloc de notas",
                "Explorador de archivos", "OBS Studio", "WhatsApp")]
            self.cuando = time.monotonic()
            return
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
            capture_output=True, text=True, encoding="utf-8", timeout=20, creationflags=SIN_VENTANA)
        datos = json.loads(r.stdout or "[]")
        self.lista = datos if isinstance(datos, list) else [datos]
        self.cuando = time.monotonic()

    def buscar(self, nombre):
        self._cargar()
        q = nombre.strip().lower()
        candidatos = []
        for a in self.lista:
            n = (a.get("Name") or "").lower()
            if not n or q not in n:
                continue
            # Preferencia: nombre exacto > empieza igual > contiene; luego la versión más nueva.
            puntaje = (n == q, n.startswith(q) or n.startswith("adobe " + q) or n.startswith("autodesk " + q),
                       "uninstall" not in n and "desinstalar" not in n, n)
            candidatos.append((puntaje, a))
        if not candidatos:
            return None
        candidatos.sort(key=lambda c: c[0], reverse=True)
        return candidatos[0][1]

    def abrir(self, nombre):
        if not ES_WINDOWS:
            print(f"    (simulado) abrir programa {nombre}")
            return nombre
        app = self.buscar(nombre)
        if app is None:
            self.cuando = 0  # quizás se instaló recién: la próxima vez se vuelve a buscar
            raise ValueError(f"No encontré «{nombre}» en el menú Inicio")
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app["AppID"]], creationflags=SIN_VENTANA)
        return app["Name"]

    def nombres(self):
        self._cargar()
        return sorted({a.get("Name", "") for a in self.lista if a.get("Name")})
