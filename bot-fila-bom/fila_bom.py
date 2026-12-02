#!/usr/bin/env python3
"""
Bot de fila para la venta de BOM (Lali & Miranda!) en Quality Arena, Córdoba.

Qué hace
  * Sincroniza la hora con el servidor de la fila de la ticketera.
  * Vigila la lista pública de funciones que tienen fila virtual y, apenas se
    habilita, hace sonar una alarma y abre el link oficial del show en un
    navegador separado por cada persona del grupo (cada una con SU cuenta),
    para que todos entren a la pre-fila antes de que empiece la venta.
  * Va avisando qué hacer: revisar la sesión, tener la tarjeta, no refrescar.

Qué NO hace, a propósito
  * No compra solo, no resuelve captchas, no crea cuentas, no esquiva los
    controles de la ticketera ni genera lugares de fila en masa.

Uso
  python fila_bom.py              menú
  python fila_bom.py preparar     abre un navegador por persona para iniciar sesión
  python fila_bom.py bot          espera la pre-fila, avisa y abre el show
  python fila_bom.py abrir        abre el show ya mismo en todos los perfiles
  python fila_bom.py reloj        diferencia de hora con la ticketera y estado de la fila
  python fila_bom.py probar       prueba conexión y alarma (y, si querés, las ventanas)

Solo usa la biblioteca estándar de Python 3.8 o más nuevo.
"""

import argparse
import datetime as dt
import email.message
import email.utils
import json
import os
import random
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

VERSION = "1.0"
AQUI = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(AQUI, "config.json")
TZ_AR = dt.timezone(dt.timedelta(hours=-3))
MAX_PERSONAS = 6
INTERVALO_MINIMO = 5.0
UA = "Mozilla/5.0 (compatible; fila-bom/" + VERSION + ")"

CONFIG_POR_DEFECTO = {
    "personas": ["Yo"],
    "show": "BOM - Lali & Miranda! (sábado 20/3, Quality Arena)",
    "hora_venta": "2026-12-02T12:00:00-03:00",
    "url_show": (
        "https://tickets.qualitycenter.com/landing/bomm"
        "?idEspectaculoCartel=17812&cHashValidacion=8ce2fa0c8fd30f59437fc565b370c0b5a164aa8e"
    ),
    "url_login": "https://tickets.qualitycenter.com/login",
    "url_lista_fila": "https://tickets.qualitycenter.com/queue/performance-list.json",
    "url_reloj": "https://queue.qualitycenter.com/api/queue",
    "id_funcion": 0,
    "intervalo_segundos": 10,
    "abrir_igual_minutos_antes": 10,
    "navegador": "",
    "carpeta_perfiles": "",
}


# --------------------------------------------------------------------------
# Consola
# --------------------------------------------------------------------------

def preparar_consola():
    if os.name == "nt":
        os.system("")  # activa los colores ANSI en la consola de Windows
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(errors="replace")
        except Exception:
            pass


ES_TTY = sys.stdout.isatty()
USA_COLOR = ES_TTY and os.environ.get("NO_COLOR") is None


def _c(txt, codigo):
    return "\033[%sm%s\033[0m" % (codigo, txt) if USA_COLOR else txt


def verde(t):
    return _c(t, "1;32")


def amarillo(t):
    return _c(t, "1;33")


def rojo(t):
    return _c(t, "1;31")


def gris(t):
    return _c(t, "2")


_linea_viva = False


def _ancho_consola():
    return max(20, shutil.get_terminal_size((100, 24)).columns - 1)


def log(msg=""):
    """Imprime una línea; si había una cuenta regresiva en pantalla, la pisa."""
    global _linea_viva
    if _linea_viva:
        sys.stdout.write("\r" + " " * _ancho_consola() + "\r")
        _linea_viva = False
    print(msg, flush=True)


def linea_viva(msg):
    """Cuenta regresiva que se actualiza en el mismo renglón (sin pasarse del ancho)."""
    global _linea_viva
    ancho = _ancho_consola()
    sys.stdout.write("\r" + msg[:ancho].ljust(ancho))
    sys.stdout.flush()
    _linea_viva = True


def cartel(titulo, pintar=verde):
    ancho = max(50, len(titulo) + 10)
    log("")
    log(pintar("#" * ancho))
    log(pintar("#" + titulo.center(ancho - 2) + "#"))
    log(pintar("#" * ancho))


def preguntar_si(texto):
    try:
        return input(texto).strip().lower() in ("s", "si", "sí", "y", "yes")
    except EOFError:
        return False


# --------------------------------------------------------------------------
# Horas
# --------------------------------------------------------------------------

def hora(ts):
    return dt.datetime.fromtimestamp(ts, TZ_AR).strftime("%H:%M:%S")


def fecha_larga(ts):
    d = dt.datetime.fromtimestamp(ts, TZ_AR)
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    return "%s %d/%d a las %s, hora argentina" % (dias[d.weekday()], d.day, d.month, d.strftime("%H:%M:%S"))


def duracion(seg):
    seg = int(abs(seg))
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return "%02d:%02d:%02d" % (h, m, s)


def parse_hora(texto):
    """Acepta "2026-12-02T12:00:00-03:00", "12:00", "12:00:30" (hoy, hora argentina)
    o "+90s" / "+5m" (dentro de un rato, para pruebas)."""
    texto = texto.strip()
    m = re.fullmatch(r"\+(\d+)([sm])", texto)
    if m:
        n = int(m.group(1)) * (60 if m.group(2) == "m" else 1)
        return time.time() + n
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", texto)
    if m:
        hoy = dt.datetime.now(TZ_AR)
        d = hoy.replace(hour=int(m.group(1)), minute=int(m.group(2)),
                        second=int(m.group(3) or 0), microsecond=0)
        return d.timestamp()
    d = dt.datetime.fromisoformat(texto)
    if d.tzinfo is None:
        d = d.replace(tzinfo=TZ_AR)
    return d.timestamp()


# --------------------------------------------------------------------------
# HTTP (con plan B por curl si Python no tiene certificados, típico en Mac)
# --------------------------------------------------------------------------

_usar_curl = False


def _encabezados(url):
    return {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }


def _pedir_curl(url, timeout):
    exe = shutil.which("curl")
    if not exe:
        raise RuntimeError(
            "Python no pudo verificar el certificado HTTPS y no hay curl. En Mac: abrí la "
            "carpeta Aplicaciones > Python 3.x y ejecutá 'Install Certificates.command'.")
    args = [exe, "-sS", "-i", "--max-time", str(int(max(3, timeout)))]
    for k, v in _encabezados(url).items():
        args += ["-H", "%s: %s" % (k, v)]
    args.append(url)
    t0 = time.time()
    r = subprocess.run(args, capture_output=True, timeout=timeout + 5)
    t1 = time.time()
    if r.returncode != 0:
        raise RuntimeError("curl: " + r.stderr.decode("utf-8", "replace").strip()[:200])
    datos = r.stdout
    estado, cabeceras = 0, email.message.Message()
    # Puede haber varios bloques de encabezados (proxy, redirecciones): me quedo con el último.
    while datos.startswith(b"HTTP/"):
        corte = datos.find(b"\r\n\r\n")
        if corte < 0:
            break
        bloque, datos = datos[:corte].decode("iso-8859-1"), datos[corte + 4:]
        lineas = bloque.split("\r\n")
        try:
            estado = int(lineas[0].split()[1])
        except (IndexError, ValueError):
            estado = 0
        cabeceras = email.message.Message()
        for linea in lineas[1:]:
            if ":" in linea:
                k, v = linea.split(":", 1)
                cabeceras[k.strip()] = v.strip()
    return estado, cabeceras, datos, t0, t1


def pedir(url, timeout=10.0):
    """GET simple. Devuelve (estado, encabezados, cuerpo, t_envio, t_respuesta).
    No levanta excepción por respuestas 4xx/5xx."""
    global _usar_curl
    if _usar_curl:
        return _pedir_curl(url, timeout)
    req = urllib.request.Request(url, headers=_encabezados(url))
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            cuerpo = r.read(500000)
            return r.status, r.headers, cuerpo, t0, time.time()
    except urllib.error.HTTPError as e:
        try:
            cuerpo = e.read(5000)
        except Exception:
            cuerpo = b""
        return e.code, e.headers, cuerpo, t0, time.time()
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLError):
            _usar_curl = True
            return _pedir_curl(url, timeout)
        raise


def es_local(url):
    return (urllib.parse.urlparse(url).hostname or "") in ("127.0.0.1", "localhost", "::1")


# --------------------------------------------------------------------------
# Reloj: diferencia entre la PC y el servidor de la ticketera
# --------------------------------------------------------------------------

class Reloj:
    """Estima la diferencia de hora con el servidor usando el encabezado Date
    (que viene redondeado al segundo) de varias respuestas. Cada respuesta dice
    que la diferencia está en [Date - t_respuesta, Date + 1 - t_envio]; cruzando
    varias, el margen se achica bastante. Solo uso muestras de los últimos 20
    minutos, por si la compu corrige su hora mientras el bot corre."""

    VENTANA = 1200.0

    def __init__(self):
        self.muestras = []  # (mínimo, máximo, momento en que se tomó)

    def agregar(self, cabeceras, t0, t1):
        if cabeceras is None:
            return False
        fecha = cabeceras.get("Date")
        edad = (cabeceras.get("Age") or "0").strip()
        if not fecha or edad not in ("", "0"):
            return False  # sin fecha, o respuesta cacheada con fecha vieja
        try:
            d = email.utils.parsedate_to_datetime(fecha).timestamp()
        except (TypeError, ValueError):
            return False
        self.muestras.append((d - t1, d + 1.0 - t0, time.monotonic()))
        self.muestras = self.muestras[-40:]
        return True

    def estimar(self):
        """(diferencia_en_segundos, margen) o (0, None) si no hay datos.
        hora_servidor = hora_pc + diferencia."""
        if not self.muestras:
            return 0.0, None
        limite = self.muestras[-1][2] - self.VENTANA
        recientes = [(a, b) for a, b, t in self.muestras if t >= limite]
        lo = max(a for a, _ in recientes)
        hi = min(b for _, b in recientes)
        if lo <= hi:
            return (lo + hi) / 2.0, (hi - lo) / 2.0
        medios = sorted((a + b) / 2.0 for a, b in recientes)
        return medios[len(medios) // 2], 1.0

    def ahora(self):
        return time.time() + self.estimar()[0]


def sincronizar(reloj, url, n=6):
    for i in range(n):
        try:
            _, cab, _, t0, t1 = pedir(url, timeout=8)
            reloj.agregar(cab, t0, t1)
        except Exception as e:  # sin conexión, DNS, etc.
            if i == 0:
                log(amarillo("  (no pude consultar la hora del servidor: %s)" % e))
        if i < n - 1:
            time.sleep(0.37)  # desfasar las muestras ayuda a achicar el margen
    return reloj.estimar()


def describir_reloj(reloj):
    dif, margen = reloj.estimar()
    if margen is None:
        log(amarillo("No pude medir la hora de la ticketera: uso la de tu compu."))
        return
    if abs(dif) < 0.5:
        estado = "está bien sincronizado"
    elif dif > 0:
        estado = "está ATRASADO %.1f s" % dif
    else:
        estado = "está ADELANTADO %.1f s" % -dif
    log("Tu reloj %s respecto de la ticketera (margen ±%.1f s). El bot usa la hora de la ticketera."
        % (estado, margen))


# --------------------------------------------------------------------------
# Lista pública de funciones con fila virtual
# --------------------------------------------------------------------------

def leer_lista(cfg):
    """Devuelve el conjunto de idFuncion que hoy tienen fila virtual habilitada.
    Es el mismo archivo público que lee la página de la ticketera, pedido igual
    que lo pide ella. Ojo: el CDN puede servir una copia vieja (vi de más de una hora);
    es la misma que reciben los navegadores, por eso además está el plan B."""
    url = cfg["url_lista_fila"]
    url += ("&" if "?" in url else "?") + str(int(time.time() * 1000))
    estado, _, cuerpo, _, _ = pedir(url)
    if estado != 200:
        raise RuntimeError("la ticketera respondió HTTP %s" % estado)
    try:
        datos = json.loads(cuerpo.decode("utf-8-sig"))
    except ValueError:
        raise RuntimeError("la respuesta no es JSON") from None
    if isinstance(datos, dict):
        datos = datos.get("data") or datos.get("funciones") or []
    if not isinstance(datos, list):
        raise RuntimeError("formato inesperado")
    ids = set()
    for x in datos:
        try:
            n = int(x)
        except (TypeError, ValueError):
            continue
        if n > 0:
            ids.add(n)
    return ids


def texto_lista(ids):
    if not ids:
        return "todavía no hay ninguna función con fila habilitada"
    return "funciones con fila habilitada: " + ", ".join(str(i) for i in sorted(ids))


# --------------------------------------------------------------------------
# Navegadores: un perfil separado por persona (cada uno con su sesión)
# --------------------------------------------------------------------------

def _candidatos_navegador():
    c = []
    if os.name == "nt":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", "")
        for base in (pf, pf86, local):
            if base:
                c.append(("chromium", os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")))
        for base in (pf86, pf):
            c.append(("chromium", os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")))
        for base in (pf, pf86, local):
            if base:
                c.append(("chromium", os.path.join(base, "BraveSoftware", "Brave-Browser", "Application", "brave.exe")))
        for base in (pf, pf86):
            c.append(("firefox", os.path.join(base, "Mozilla Firefox", "firefox.exe")))
    elif sys.platform == "darwin":
        apps = [("Google Chrome", "Google Chrome", "chromium"), ("Microsoft Edge", "Microsoft Edge", "chromium"),
                ("Brave Browser", "Brave Browser", "chromium"), ("Chromium", "Chromium", "chromium"),
                ("Firefox", "firefox", "firefox")]
        for app, exe, tipo in apps:
            for raiz in ("/Applications", os.path.expanduser("~/Applications")):
                c.append((tipo, os.path.join(raiz, app + ".app", "Contents", "MacOS", exe)))
    else:
        for nombre in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                       "microsoft-edge", "microsoft-edge-stable", "brave-browser"):
            p = shutil.which(nombre)
            if p:
                c.append(("chromium", p))
        p = shutil.which("firefox")
        if p:
            c.append(("firefox", p))
    return c


def encontrar_navegador(cfg):
    elegido = (cfg.get("navegador") or "").strip()
    if elegido:
        ruta = shutil.which(elegido) or elegido
        if not os.path.exists(ruta):
            log(rojo("No encuentro el navegador configurado: %s" % elegido))
            return None
        tipo = "firefox" if "firefox" in os.path.basename(ruta).lower() else "chromium"
        return tipo, ruta
    for tipo, ruta in _candidatos_navegador():
        if os.path.exists(ruta):
            return tipo, ruta
    return None


def carpeta_perfiles(cfg):
    if cfg.get("carpeta_perfiles"):
        return os.path.abspath(os.path.expanduser(cfg["carpeta_perfiles"]))
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "FilaBOM", "perfiles")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/FilaBOM/perfiles")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "fila-bom", "perfiles")


def nombre_carpeta(nombre):
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("._-")
    return (s or "persona")[:40]


def tamano_pantalla():
    try:
        if os.name == "nt":
            import ctypes
            u = ctypes.windll.user32
            return int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))
        if sys.platform == "darwin":
            r = subprocess.run(["osascript", "-e", 'tell application "Finder" to get bounds of window of desktop'],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
            nums = [int(x) for x in re.findall(r"-?\d+", r.stdout.decode())]
            if len(nums) == 4 and nums[2] > 0:
                return nums[2], nums[3]
        elif os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
            import tkinter
            raiz = tkinter.Tk()
            raiz.withdraw()
            w, h = raiz.winfo_screenwidth(), raiz.winfo_screenheight()
            raiz.destroy()
            return int(w), int(h)
    except Exception:
        pass
    return 1366, 768


def mosaico(n):
    """Posición y tamaño de cada ventana para que entren todas en pantalla."""
    if n <= 1:
        return [None]
    ancho, alto = tamano_pantalla()
    alto = max(400, alto - 60)  # dejo lugar para la barra de tareas
    cols = 2 if n <= 4 else 3
    filas = (n + cols - 1) // cols
    w, h = ancho // cols, alto // filas
    return [((i % cols) * w, (i // cols) * h, w, h) for i in range(n)]


def comando_navegador(tipo, ruta, carpeta, url, nombre, geom):
    if tipo == "firefox":
        return [ruta, "-profile", carpeta, "-new-window", url]
    args = [ruta, "--user-data-dir=" + carpeta, "--no-first-run", "--no-default-browser-check",
            "--window-name=BOM - " + nombre]
    if geom:
        x, y, w, h = geom
        args += ["--window-position=%d,%d" % (x, y), "--window-size=%d,%d" % (w, h)]
    return args + ["--new-window", url]


def lanzar(args):
    kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0x8) | \
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
    else:
        kw["start_new_session"] = True
    subprocess.Popen(args, **kw)


def abrir_en_perfiles(cfg, url, op):
    """Abre `url` en el perfil de navegador de cada persona. Devuelve cuántas abrió."""
    personas = cfg["personas"]
    if op.sin_ventanas:
        log(gris("  (modo prueba: no abro navegadores; abriría %s para %s)" % (url, ", ".join(personas))))
        return 0
    nav = encontrar_navegador(cfg)
    if not nav:
        log(rojo("No encontré Chrome, Edge, Brave ni Firefox. Abrí a mano este link en cada dispositivo:"))
        log("  " + url)
        return 0
    tipo, ruta = nav
    base = carpeta_perfiles(cfg)
    geoms = mosaico(len(personas)) if tipo == "chromium" else [None] * len(personas)
    abiertas = 0
    for i, nombre in enumerate(personas):
        carpeta = os.path.join(base, nombre_carpeta(nombre))
        try:
            os.makedirs(carpeta, exist_ok=True)
            lanzar(comando_navegador(tipo, ruta, carpeta, url, nombre, geoms[i]))
            abiertas += 1
            log("  Ventana de %s abierta." % nombre)
        except Exception as e:
            log(rojo("  No pude abrir la ventana de %s: %s" % (nombre, e)))
        time.sleep(0.5)
    if abiertas == 0:
        log(rojo("No se abrió ninguna ventana. Abrí a mano: " + url))
    return abiertas


# --------------------------------------------------------------------------
# Alarma
# --------------------------------------------------------------------------

def _sonar():
    try:
        if os.name == "nt":
            import winsound
            for _ in range(3):
                winsound.Beep(1319, 220)
                winsound.Beep(1760, 380)
                time.sleep(0.15)
            return
        if sys.platform == "darwin":
            for _ in range(3):
                subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"], timeout=5)
            return
        sonido = "/usr/share/sounds/freedesktop/stereo/complete.oga"
        if shutil.which("paplay") and os.path.exists(sonido):
            for _ in range(3):
                subprocess.run(["paplay", sonido], timeout=5, stderr=subprocess.DEVNULL)
            return
    except Exception:
        pass
    sys.stdout.write("\a\a\a")
    sys.stdout.flush()


def _notificar(titulo, texto):
    try:
        if os.name == "nt":
            import ctypes
            # MB_ICONEXCLAMATION | MB_SYSTEMMODAL | MB_SETFOREGROUND | MB_TOPMOST
            ctypes.windll.user32.MessageBoxW(0, texto, titulo, 0x30 | 0x1000 | 0x10000 | 0x40000)
        elif sys.platform == "darwin":
            guion = "display notification %s with title %s sound name \"Glass\"" % (
                json.dumps(texto), json.dumps(titulo))
            subprocess.run(["osascript", "-e", guion], timeout=5,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif shutil.which("notify-send"):
            subprocess.run(["notify-send", "-u", "critical", titulo, texto], timeout=5,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def alarma(titulo, texto, op, esperar=False):
    hilos = [threading.Thread(target=_notificar, args=(titulo, texto), daemon=True)]
    if not op.sin_sonido:
        hilos.append(threading.Thread(target=_sonar, daemon=True))
    for h in hilos:
        h.start()
    if esperar:
        for h in hilos[1:]:
            h.join(timeout=10)


# --------------------------------------------------------------------------
# Configuración
# --------------------------------------------------------------------------

class ErrorConfig(Exception):
    pass


def validar_personas(personas):
    if not isinstance(personas, list) or not all(isinstance(p, str) and p.strip() for p in personas):
        raise ErrorConfig('"personas" tiene que ser una lista de nombres, por ejemplo ["Yo", "Sofi"].')
    personas = [p.strip() for p in personas]
    if not personas:
        raise ErrorConfig("Poné al menos una persona.")
    if len(personas) > MAX_PERSONAS:
        raise ErrorConfig(
            "Máximo %d personas. La idea es que cada integrante del grupo entre con SU cuenta; "
            "juntar lugares con cuentas de más va contra las reglas de la ticketera y te pueden "
            "anular la compra." % MAX_PERSONAS)
    carpetas = [nombre_carpeta(p).lower() for p in personas]
    if len(set(carpetas)) != len(carpetas):
        raise ErrorConfig("Hay nombres repetidos (o que quedan iguales sin tildes). Usá nombres distintos.")
    return personas


def cargar_config(ruta):
    crudo = {}
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8-sig") as f:
            try:
                crudo = json.load(f)
            except ValueError as e:
                raise ErrorConfig("El archivo %s tiene un error de formato: %s" % (ruta, e)) from None
        if not isinstance(crudo, dict):
            raise ErrorConfig("El archivo %s tiene que ser un objeto JSON." % ruta)
    cfg = dict(CONFIG_POR_DEFECTO)
    cfg.update({k: v for k, v in crudo.items() if not k.startswith("_")})
    cfg["personas"] = validar_personas(cfg["personas"])
    try:
        cfg["intervalo_segundos"] = float(cfg["intervalo_segundos"])
        cfg["abrir_igual_minutos_antes"] = float(cfg["abrir_igual_minutos_antes"])
        cfg["id_funcion"] = int(cfg.get("id_funcion") or 0)
    except (TypeError, ValueError):
        raise ErrorConfig(
            "intervalo_segundos, abrir_igual_minutos_antes e id_funcion tienen que ser números.") from None
    try:
        parse_hora(str(cfg["hora_venta"]))
    except ValueError:
        raise ErrorConfig('hora_venta tiene que ser como "2026-12-02T12:00:00-03:00".') from None
    return cfg, crudo


def guardar_personas(ruta, crudo, personas):
    crudo = dict(crudo)
    crudo["personas"] = personas
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(crudo, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, ruta)


# --------------------------------------------------------------------------
# Modos
# --------------------------------------------------------------------------

def instrucciones_prefila(cfg):
    log("")
    log(verde("QUÉ HACER AHORA, EN CADA VENTANA (y avisale al grupo por WhatsApp):"))
    log("  1) Tocá \"Comprar entradas\" y elegí la función: " + cfg["show"])
    log("  2) Si te pide iniciar sesión, entrá con la cuenta de ESA persona (una cuenta por ventana).")
    log("  3) Cuando veas \"Ahora estás en nuestra pre-fila\": listo. NO refresques ni cierres esa pestaña.")
    log("  4) Al empezar la venta se sortea el lugar de todos los que están en la pre-fila.")
    log("     El que tenga el número más bajo compra para el grupo; los demás quedan de respaldo.")
    log("")


def modo_preparar(cfg, op):
    cartel("PREPARAR: UNA VENTANA POR PERSONA", amarillo)
    log("Abro un navegador separado para: " + ", ".join(cfg["personas"]))
    log("En CADA ventana:")
    log("  1) Iniciá sesión (o registrate) con la cuenta de ESA persona. No repitas cuentas.")
    log("  2) Revisá que los datos de la cuenta estén completos y el mail confirmado.")
    log("  3) Dejá la sesión iniciada. Podés cerrar la ventana: queda guardada en ese perfil.")
    log("")
    abrir_en_perfiles(cfg, cfg["url_login"], op)
    log("")
    log(gris("Perfiles guardados en: " + carpeta_perfiles(cfg)))
    log("Cuando estén todos logueados, dejá corriendo el bot (opción 2 del menú o 'python fila_bom.py bot').")


def modo_abrir(cfg, op):
    cartel("ABRIENDO EL SHOW EN TODOS LOS PERFILES", amarillo)
    abrir_en_perfiles(cfg, cfg["url_show"], op)
    instrucciones_prefila(cfg)


def modo_reloj(cfg, op):
    reloj = Reloj()
    log("Consultando la hora de la ticketera...")
    sincronizar(reloj, cfg["url_reloj"], n=8)
    describir_reloj(reloj)
    ahora = reloj.ahora()
    falta = op.venta_ts - ahora
    if falta > 0:
        log("Hora de la ticketera: %s · faltan %s para la venta del %s."
            % (hora(ahora), duracion(falta), fecha_larga(op.venta_ts)))
    else:
        log("Hora de la ticketera: %s · la venta empezó hace %s." % (hora(ahora), duracion(falta)))
    try:
        log("Fila virtual: " + texto_lista(leer_lista(cfg)) + ".")
    except Exception as e:
        log(amarillo("No pude leer la lista de la fila: %s" % e))


def modo_probar(cfg, op, interactivo):
    cartel("PRUEBA", amarillo)
    modo_reloj(cfg, op)
    log("")
    log("Ahora suena la alarma de prueba y aparece un aviso en pantalla.")
    alarma("Fila BOM (prueba)", "Así te va a avisar el bot cuando se habilite la pre-fila.", op, esperar=True)
    abrir = op.ventanas or (interactivo and preguntar_si(
        "¿Probás también abrir la ventana de cada persona? (s/n) "))
    if abrir:
        abrir_en_perfiles(cfg, cfg["url_show"], op)
    log(verde("Prueba terminada."))


def _alerta_fila(cfg, op, nuevos, primera, ids_todos):
    if primera:
        cartel("¡SE HABILITÓ LA FILA VIRTUAL!", verde)
    else:
        cartel("SE HABILITÓ LA FILA DE OTRA FUNCIÓN", verde)
        log("Puede que la anterior fuera de otro show. Si en alguna ventana no los dejó entrar a la")
        log("pre-fila, que toquen \"Comprar entradas\" de nuevo.")
    log("Función(es) nueva(s) con fila: %s. En total: %s."
        % (", ".join(str(i) for i in nuevos), texto_lista(ids_todos)))
    if not op.ventanas_abiertas:
        abrir_en_perfiles(cfg, cfg["url_show"], op)
        op.ventanas_abiertas = True
    else:
        log("Las ventanas ya estaban abiertas: usen esas (no abro más para no duplicar).")
    log("Link del show, por si alguien lo necesita en el celu: " + cfg["url_show"])
    alarma("Fila BOM: ¡se habilitó la fila!",
           "Entrá en cada ventana, tocá Comprar y quedate en la pre-fila. No refresques.", op)
    instrucciones_prefila(cfg)


def modo_bot(cfg, op):
    venta = op.venta_ts
    id_funcion = cfg["id_funcion"]
    intervalo = cfg["intervalo_segundos"]
    if not es_local(cfg["url_lista_fila"]):
        intervalo = max(INTERVALO_MINIMO, intervalo)
    cartel("BOT DE FILA · " + cfg["show"], amarillo)
    log("Venta: " + fecha_larga(venta))
    log("Personas: " + ", ".join(cfg["personas"]))
    if id_funcion:
        log("Solo aviso por la función %d." % id_funcion)

    reloj = Reloj()
    log("Sincronizando con la hora de la ticketera...")
    sincronizar(reloj, cfg["url_reloj"])
    describir_reloj(reloj)

    falta = venta - reloj.ahora()
    if falta <= 0:
        cartel("LA VENTA YA EMPEZÓ", rojo)
        log("Si alguien no está en la fila, que entre YA (los que llegan después de la pre-fila van al final).")
        abrir_en_perfiles(cfg, cfg["url_show"], op)
        instrucciones_prefila(cfg)
        return

    log("Vigilo la fila virtual cada ~%d s. Dejá esta ventana abierta; para cortar: Ctrl+C." % round(intervalo))
    log(gris("Tip: no hace falta estar refrescando la página de la ticketera; el bot te avisa."))
    log("")

    vistos = set()
    alertas = 0
    fallos = 0
    ultimo_ok = None
    estado = "sin chequear"
    proximo_chequeo = time.monotonic()
    proxima_sincro = time.monotonic() + 600
    ultimo_log_no_tty = 0.0
    abrir_igual = cfg["abrir_igual_minutos_antes"] * 60
    hitos = [
        (45 * 60, "Faltan 45 min: en cada perfil, fijate que siga la sesión iniciada (puede vencer). "
                  "Si no, volvé a entrar con la cuenta de esa persona."),
        (15 * 60, "Faltan 15 min: tarjeta a mano (con Cordobesa hay 4 cuotas sin interés) y celu cargado."),
        (2 * 60, "Faltan 2 min: si alguien NO está en la pre-fila, que entre YA. Los que están: no refresquen."),
    ]
    hechos = set(i for i, (seg, _) in enumerate(hitos) if falta <= seg)  # no repetir hitos ya pasados
    fallback_hecho = False
    inicio_anunciado = False

    try:
        while True:
            ahora = reloj.ahora()
            falta = venta - ahora
            if falta <= -op.fin_segundos:
                break

            # 1) Chequear la lista de funciones con fila (solo antes de la venta)
            if falta > 0 and time.monotonic() >= proximo_chequeo:
                proximo_chequeo = time.monotonic() + intervalo * random.uniform(0.8, 1.2)
                try:
                    ids = leer_lista(cfg)
                    fallos = 0
                    ultimo_ok = reloj.ahora()
                    relevantes = set(i for i in ids if not id_funcion or i == id_funcion)
                    nuevos = sorted(relevantes - vistos)
                    if nuevos:
                        vistos.update(nuevos)
                        _alerta_fila(cfg, op, nuevos, alertas == 0, ids)
                        alertas += 1
                    estado = "HABILITADA (%s)" % ", ".join(str(i) for i in sorted(vistos)) if vistos \
                        else "todavía cerrada"
                except Exception as e:
                    fallos += 1
                    estado = "sin conexión"
                    if isinstance(e, urllib.error.URLError):
                        e = "sin conexión: %s" % e.reason
                    if fallos in (1, 3) or fallos % 10 == 0:
                        log(amarillo("[%s] No pude leer la fila (%s). Sigo intentando..." % (hora(ahora), e)))

            # 2) Recordatorios
            for i, (seg, msg) in enumerate(hitos):
                if i not in hechos and falta <= seg:
                    hechos.add(i)
                    log(amarillo("[%s] %s" % (hora(ahora), msg)))

            # 3) Plan B: si no detecté la fila, abro igual unos minutos antes
            if not fallback_hecho and alertas == 0 and falta <= abrir_igual:
                fallback_hecho = True
                cartel("TODAVÍA NO SE HABILITÓ LA FILA", amarillo)
                log("Faltan %s y no vi la fila habilitada. Abro el show igual en cada perfil:" % duracion(falta))
                log("prueben \"Comprar entradas\"; si todavía no los deja, esperen y el bot avisa apenas cambie.")
                abrir_en_perfiles(cfg, cfg["url_show"], op)
                op.ventanas_abiertas = True
                log("Link del show: " + cfg["url_show"])
                alarma("Fila BOM: faltan pocos minutos", "Abrí el show en cada perfil. Probá Comprar.", op)

            # 4) Arranque de la venta
            if not inicio_anunciado and falta <= 0:
                inicio_anunciado = True
                cartel("¡EMPEZÓ LA VENTA!", verde)
                log("Los que estaban en la pre-fila ya tienen su lugar sorteado: miren el número en cada ventana.")
                log("El número más bajo compra. Los demás: quédense en la fila hasta que la compra esté confirmada.")
                log("Si alguien todavía no entró, que entre igual (va al final) y no refresque.")
                if alertas == 0:
                    log(amarillo("Ojo: nunca vi la fila habilitada en la lista; puede que hoy la manejen distinto."))
                alarma("Fila BOM: ¡empezó la venta!", "Mirá el número de cada ventana. El más bajo compra.", op)

            # 5) Cuenta regresiva
            if falta > 0:
                chequeo = ("último chequeo %s" % hora(ultimo_ok)) if ultimo_ok else "esperando respuesta"
                texto = "[%s] Faltan %s · fila: %s · %s" % (hora(ahora), duracion(falta), estado, chequeo)
            else:
                texto = "[%s] Venta en curso hace %s · no refresquen la fila" % (hora(ahora), duracion(falta))
            if ES_TTY:
                linea_viva(texto)
            elif time.monotonic() - ultimo_log_no_tty >= 60:
                ultimo_log_no_tty = time.monotonic()
                log(texto)

            # 6) Re-sincronizar la hora cada 10 minutos
            if time.monotonic() >= proxima_sincro and falta > 30:
                proxima_sincro = time.monotonic() + 600
                sincronizar(reloj, cfg["url_reloj"], n=3)

            time.sleep(0.25)
    except KeyboardInterrupt:
        log("")
        log("Bot detenido.")
        return

    log("")
    log(verde("Listo. Dejen abiertas las ventanas que están en la fila: la página los lleva sola cuando les toca."))
    log("Cuando alguno entre, tiene un tiempo limitado para elegir y pagar. ¡Suerte!")


# --------------------------------------------------------------------------
# Menú
# --------------------------------------------------------------------------

def editar_personas(ruta, crudo):
    log("Escribí los nombres separados por coma (máximo %d). Una persona = una cuenta." % MAX_PERSONAS)
    log("Ejemplo: Yo, Sofi, Nico")
    try:
        r = input("> ").strip()
    except EOFError:
        return None
    if not r:
        return None
    try:
        personas = validar_personas([x.strip() for x in r.split(",") if x.strip()])
    except ErrorConfig as e:
        log(rojo(str(e)))
        return None
    guardar_personas(ruta, crudo, personas)
    log(verde("Guardado: " + ", ".join(personas)))
    return personas


def menu(cfg, crudo, op):
    while True:
        log("")
        cartel("BOT DE FILA · BOM en Quality Arena", amarillo)
        log("Venta: " + fecha_larga(op.venta_ts))
        log("Personas (una cuenta cada una): " + ", ".join(cfg["personas"]))
        log("")
        log("  1) Preparar: abrir una ventana por persona para iniciar sesión")
        log("  2) Bot: esperar la fila, avisar y abrir el show   <- dejalo corriendo antes de las 11")
        log("  3) Abrir el show ya en todas las ventanas")
        log("  4) Ver la hora de la ticketera y el estado de la fila")
        log("  5) Probar la alarma")
        log("  6) Cambiar las personas")
        log("  0) Salir")
        try:
            r = input("Elegí una opción: ").strip()
        except EOFError:
            return
        try:
            if r == "1":
                modo_preparar(cfg, op)
            elif r == "2":
                modo_bot(cfg, op)
            elif r == "3":
                modo_abrir(cfg, op)
            elif r == "4":
                modo_reloj(cfg, op)
            elif r == "5":
                modo_probar(cfg, op, interactivo=True)
            elif r == "6":
                nuevas = editar_personas(op.config, crudo)
                if nuevas:
                    cfg["personas"] = nuevas
                    crudo["personas"] = nuevas
            elif r in ("0", "q", "salir"):
                return
            else:
                log("Opción no válida.")
        except KeyboardInterrupt:
            log("")
            log("Cancelado.")


def main(argv=None):
    preparar_consola()
    p = argparse.ArgumentParser(
        prog="fila_bom.py",
        description="Bot de fila para la venta de BOM (Lali & Miranda!) en Quality Arena.")
    p.add_argument("modo", nargs="?", default="menu",
                   choices=["menu", "preparar", "bot", "abrir", "reloj", "probar"])
    p.add_argument("--config", default=CONFIG_PATH, help="archivo de configuración (config.json)")
    p.add_argument("--hora", help='hora de la venta: "12:00", "2026-12-02T12:00:00-03:00" o "+90s" (pruebas)')
    p.add_argument("--intervalo", type=float, help="segundos entre chequeos de la fila (mínimo 5)")
    p.add_argument("--navegador", help="ruta del navegador a usar (Chrome, Edge, Brave o Firefox)")
    p.add_argument("--id-funcion", type=int, help="avisar solo por esta función (idFuncion)")
    p.add_argument("--url-lista", help=argparse.SUPPRESS)
    p.add_argument("--url-reloj", help=argparse.SUPPRESS)
    p.add_argument("--url-show", help=argparse.SUPPRESS)
    p.add_argument("--fin-segundos", type=float, default=180, help=argparse.SUPPRESS)
    p.add_argument("--sin-sonido", action="store_true", help="no hacer sonar la alarma")
    p.add_argument("--sin-ventanas", action="store_true", help="no abrir navegadores (para probar)")
    p.add_argument("--ventanas", action="store_true", help="en 'probar', abrir también las ventanas")
    p.add_argument("--version", action="version", version="fila_bom " + VERSION)
    op = p.parse_args(argv)

    try:
        cfg, crudo = cargar_config(op.config)
    except ErrorConfig as e:
        log(rojo("Error de configuración: %s" % e))
        return 2
    for clave, valor in (("intervalo_segundos", op.intervalo), ("navegador", op.navegador),
                         ("id_funcion", op.id_funcion), ("url_lista_fila", op.url_lista),
                         ("url_reloj", op.url_reloj), ("url_show", op.url_show)):
        if valor is not None:
            cfg[clave] = valor
    try:
        op.venta_ts = parse_hora(op.hora or str(cfg["hora_venta"]))
    except ValueError:
        log(rojo('No entiendo la hora "%s". Usá por ejemplo 12:00.' % op.hora))
        return 2
    op.ventanas_abiertas = False

    try:
        if op.modo == "menu":
            menu(cfg, crudo, op)
        elif op.modo == "preparar":
            modo_preparar(cfg, op)
        elif op.modo == "bot":
            modo_bot(cfg, op)
        elif op.modo == "abrir":
            modo_abrir(cfg, op)
        elif op.modo == "reloj":
            modo_reloj(cfg, op)
        elif op.modo == "probar":
            modo_probar(cfg, op, interactivo=sys.stdin.isatty())
    except KeyboardInterrupt:
        log("")
        log("Cortado.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
