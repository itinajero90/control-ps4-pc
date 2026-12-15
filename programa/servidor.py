"""Conecta la pantalla con el motor. Solo acepta este equipo y peticiones de la propia ventana."""
import hmac
import json
import secrets
import threading
import time
import webbrowser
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
        self.al_ocultar = None  # lo pone el programa: avisa que sigue funcionando
        self.novedades = None  # lo pone el programa: busca versiones nuevas
        super().__init__(("127.0.0.1", puerto), Peticion)

    def version(self):
        return self.novedades.estado() if self.novedades else {"actual": "", "nueva": None}

    def cerrar_todo(self):
        """Detiene el programa. Se hace en otro hilo para poder responder antes."""
        threading.Thread(target=self.shutdown, daemon=True).start()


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
            cuerpo = cuerpo.replace(b"{{CLAVE}}", self.server.clave.encode())
        self._responder(200, cuerpo, tipo)

    def _transmitir(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        anterior, enviado = None, 0.0
        try:
            while self.server.motor.vivo:
                ajustes = self.server.ajustes
                estado = json.dumps({**self.server.motor.estado(), "auto": ajustes.auto, "perfiles": ajustes.lista(),
                                     "version": self.server.version()},
                                    ensure_ascii=False)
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
            self._responder(self._orden(self.path, datos.get("valor")))
        except ValueError:
            self._responder(400)

    def _orden(self, ruta, valor):
        """204 si se hizo, 400 si los datos no sirven, 409 si no se puede hacer ahora."""
        motor, ajustes = self.server.motor, self.server.ajustes
        v = valor if isinstance(valor, dict) else {}
        control, nombre = v.get("control"), v.get("nombre")
        if ruta == "/salir":
            self.server.cerrar_todo()
        elif ruta == "/oculta":
            if self.server.al_ocultar:
                self.server.al_ocultar()
        elif ruta == "/actualizar":
            # La dirección la decide el programa, no la pantalla.
            nueva = self.server.novedades and self.server.novedades.nueva
            if not nueva:
                return 409
            webbrowser.open(nueva["pagina"])
        elif ruta == "/activar" and isinstance(valor, bool):
            motor.activar(valor)
        elif ruta == "/auto" and isinstance(valor, bool):
            ajustes.poner_auto(valor)
            motor.auto = valor
        elif ruta == "/vibrar" and es_id(control) and isinstance(v.get("fuerte"), bool):
            motor.vibrar(control, v["fuerte"])
        elif ruta == "/color" and es_id(control) and es_color(v.get("color")):
            motor.pintar(control, v["color"])
        elif ruta.startswith("/perfil/"):
            vib = v.get("vibracion")
            if ruta == "/perfil/usar" and es_id(control) and es_nombre(nombre):
                hecho = ajustes.usar(control, nombre)
            elif ruta == "/perfil/crear" and es_id(control) and es_nombre(nombre):
                hecho = ajustes.crear(nombre, control)
            elif (ruta == "/perfil/cambiar" and es_nombre(nombre)
                  and ("color" not in v or es_color(v["color"]))
                  and ("vibracion" not in v or (type(vib) is int and vib in VIBRACIONES))):
                hecho = ajustes.cambiar(nombre, v.get("color"), vib)
            elif ruta == "/perfil/borrar" and es_nombre(valor):
                hecho = ajustes.borrar(valor)
            else:
                return 400
            if not hecho:
                return 409
            motor.recargar_perfiles()
        else:
            return 400
        return 204


VIBRACIONES = (0, 50, 100)  # apagada, suave, normal


def es_nombre(v):
    return isinstance(v, str) and v == v.strip() and 1 <= len(v) <= 24 and v.isprintable()


def es_id(v):
    return isinstance(v, str) and len(v) == 12 and all(ch in "0123456789abcdef" for ch in v)


def es_color(v):
    return isinstance(v, list) and len(v) == 3 and all(type(n) is int and 0 <= n <= 255 for n in v)
