"""Avisa si hay una versión nueva publicada en GitHub. Solo consulta: nunca descarga ni instala nada.

La consulta no envía datos de la persona: solo pide la última versión publicada del proyecto.
"""
import json
import re
import threading
import urllib.request

VERSION = "1.4.0"
REPO = "itinajero90/control-ps4-pc"
CONSULTA = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGINA = f"https://github.com/{REPO}/releases/"
CADA = 24 * 60 * 60  # una vez al día
MAXIMO = 512 * 1024  # una respuesta más grande no es la de GitHub


def numero(texto):
    """'v1.4.0' -> (1, 4, 0). None si no es una versión."""
    m = isinstance(texto, str) and re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})", texto)
    return tuple(int(n) for n in m.groups()) if m else None


def leer_respuesta(datos):
    """Respuesta de GitHub -> {'version', 'pagina'} o None. Desconfía de todo lo que llega."""
    try:
        d = json.loads(datos)
    except ValueError:
        return None
    if not isinstance(d, dict) or d.get("draft") or d.get("prerelease"):
        return None
    version = numero(d.get("tag_name"))
    if not version or version <= numero(VERSION):
        return None
    pagina = d.get("html_url")
    # Solo se abre una página de este proyecto en GitHub, nunca otra dirección.
    if not isinstance(pagina, str) or not re.fullmatch(re.escape(PAGINA) + r"tag/v?[\d.]{5,14}", pagina):
        pagina = PAGINA + "latest"
    return {"version": ".".join(map(str, version)), "pagina": pagina}


def consultar(abrir=urllib.request.urlopen):
    pedido = urllib.request.Request(CONSULTA, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "ControlPS4PC"})
    try:
        with abrir(pedido, timeout=10) as r:  # HTTPS con certificado comprobado
            return leer_respuesta(r.read(MAXIMO + 1)[:MAXIMO])
    except (OSError, ValueError):
        return None  # sin internet, repositorio privado o sin versiones: no se avisa


class Novedades:
    def __init__(self, consultar=consultar):
        self.consultar = consultar
        self.nueva = None
        self.alto = threading.Event()
        self.hilo = threading.Thread(target=self._correr, daemon=True)

    def iniciar(self):
        self.hilo.start()

    def terminar(self):
        self.alto.set()

    def estado(self):
        return {"actual": VERSION, "nueva": self.nueva["version"] if self.nueva else None}

    def _correr(self):
        self.alto.wait(5)  # que arranque primero lo importante
        while not self.alto.is_set():
            self.nueva = self.consultar() or self.nueva
            self.alto.wait(CADA)
