"""Conecta la pantalla con el motor. Solo acepta este equipo y peticiones de la propia ventana."""
import hmac
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PUERTO = 47841
DIRECCION = f"http://127.0.0.1:{PUERTO}/"
UI = Path(__file__).parent / "ui"
ARCHIVOS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/icono.ico": ("icono.ico", "image/x-icon"),
}


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # en Windows permitiría dos programas en el mismo puerto

    def __init__(self, motor, ajustes, puerto=PUERTO):
        self.motor, self.ajustes = motor, ajustes
        self.clave = secrets.token_urlsafe(24)
        self.cierre = None
        super().__init__(("127.0.0.1", puerto), Peticion)

    def pedir_cierre(self):
        """Al recargar la página también llega el aviso: se espera por si vuelve."""
        self.cancelar_cierre()
        self.cierre = threading.Timer(3, self.shutdown)
        self.cierre.daemon = True
        self.cierre.start()

    def cancelar_cierre(self):
        if self.cierre:
            self.cierre.cancel()
            self.cierre = None


class Peticion(BaseHTTPRequestHandler):
    server: Servidor
    timeout = 10  # una conexión que no avanza se cierra y no ocupa recursos

    def log_message(self, *_):
        pass

    def _responder(self, codigo, cuerpo=b"", tipo="application/json"):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
                         "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _host_valido(self):
        # Impide que una página web llegue aquí con un nombre de dominio engañoso.
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def _clave_valida(self, clave):
        return isinstance(clave, str) and hmac.compare_digest(clave.encode(), self.server.clave.encode())

    def do_GET(self):
        ruta, _, consulta = self.path.partition("?")
        if not self._host_valido():
            return self._responder(403)
        if ruta == "/estado":
            if not self._clave_valida(consulta.removeprefix("clave=")):
                return self._responder(403)
            return self._transmitir()
        if ruta not in ARCHIVOS:
            return self._responder(404)
        nombre, tipo = ARCHIVOS[ruta]
        cuerpo = (UI / nombre).read_bytes()
        if ruta == "/":
            self.server.cancelar_cierre()
            cuerpo = cuerpo.replace(b"{{CLAVE}}", self.server.clave.encode())
        self._responder(200, cuerpo, tipo)

    def _transmitir(self):
        self.server.cancelar_cierre()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        anterior, enviado = None, 0.0
        try:
            while self.server.motor.vivo:
                estado = json.dumps({**self.server.motor.estado(), "auto": self.server.ajustes.auto})
                if estado != anterior or time.monotonic() - enviado > 5:
                    self.wfile.write(f"data: {estado}\n\n".encode())
                    self.wfile.flush()
                    anterior, enviado = estado, time.monotonic()
                time.sleep(1 / 40)
        except OSError:
            pass  # la ventana se ocultó o se cerró

    def do_POST(self):
        try:
            largo = int(self.headers.get("Content-Length", 0))
            if not self._host_valido() or not 0 < largo <= 1024:
                return self._responder(403)
            datos = json.loads(self.rfile.read(largo))
            if not isinstance(datos, dict) or not self._clave_valida(datos.get("clave")):
                return self._responder(403)
            valor = datos.get("valor")
            motor, ajustes = self.server.motor, self.server.ajustes
            if self.path == "/salir":
                self.server.pedir_cierre()
            elif self.path == "/activar" and isinstance(valor, bool):
                motor.activar(valor)
            elif self.path == "/auto" and isinstance(valor, bool):
                ajustes.guardar(auto=valor)
            elif self.path == "/vibrar" and isinstance(valor, bool):
                motor.vibrar(valor)
            elif self.path in ("/color", "/guardar-color") and es_color(valor):
                motor.pintar(valor)
                if self.path == "/guardar-color":
                    ajustes.guardar(color=valor)
            else:
                return self._responder(400)
            self._responder(204)
        except ValueError:
            self._responder(400)


def es_color(v):
    return isinstance(v, list) and len(v) == 3 and all(type(n) is int and 0 <= n <= 255 for n in v)
