"""Abre la pantalla con un control simulado. No toca ningún dispositivo.

Uso: python test/demo.py [estado]   estados: apagado, conectado, dos, nueva, jugando, steam, error, atascado
"""
import math
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "programa"))
import formato
import novedades
import programa
import servidor


class MotorFalso:
    vivo = True
    IDS = ("a1b2c3d4e5f6", "0f1e2d3c4b5a")

    def __init__(self, modo="conectado", perfil_de=None):
        # El modo juego se enciende solo apenas hay un control.
        hay = modo not in ("apagado", "atascado", "error")
        self.modo, self.jugando, self.quiere = modo, hay, hay
        self.pedidos, self.auto = [], True
        self.error = "No se pudo crear el control para el juego. Revisa que ViGEmBus esté instalado." if modo == "error" else ""
        self.perfil_de = perfil_de or (lambda _id: {"nombre": "Principal", "color": [47, 107, 255], "vibracion": 100})
        self.colores = {}

    def activar(self, si):
        self.pedidos.append(("activar", si))
        self.quiere, self.error = si, ""
        if self.modo == "error":
            self.quiere, self.error = False, "El puente anterior sigue abierto. Cierra su ventana negra y pulsa Reintentar."
            return
        threading.Timer(0.4, lambda: setattr(self, "jugando", si)).start()

    def vibrar(self, id_, fuerte):
        self.pedidos.append(("vibrar", id_, fuerte))

    def pintar(self, id_, rgb):
        self.pedidos.append(("color", id_, rgb))
        self.colores[id_] = rgb

    def recargar_perfiles(self):
        self.pedidos.append(("perfiles",))
        self.colores.clear()

    def estado(self):
        conectado = self.modo not in ("apagado", "atascado")
        cuantos = 2 if self.modo in ("dos", "jugando") else 1 if conectado else 0
        d = bytearray(formato.NEUTRO)
        a = time.monotonic() * 2
        d[0], d[1] = int(128 + 110 * math.cos(a)), int(128 + 110 * math.sin(a))
        d[4], d[5], d[7], d[8], d[29], d[32] = 0x20, 0x01, 60, 230, 7, 1
        d[34:42] = bytes([5, 0xE8, 0x43, 0x1F, 0x80, 0, 0, 0])
        controles = []
        for n, id_ in enumerate(self.IDS[:cuantos], 1):
            p = self.perfil_de(id_)
            controles.append({"id": id_, "numero": n, "conectado": True, "jugando": self.jugando,
                              "exclusivo": self.modo != "steam", "ritmo": 235, "color": self.colores.get(id_, p["color"]),
                              "perfil": p["nombre"], "vibracion": p["vibracion"], "entrada": formato.legible(d)})
        return {"conectado": cuantos > 0, "aviso": "", "error": self.error, "quiere": self.quiere,
                "jugando": self.jugando, "controles": controles, "steam": self.modo == "steam",
                "cable": False, "atascado": self.modo == "atascado"}


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "conectado"
    ajustes = programa.Ajustes(Path(tempfile.mkdtemp()) / "ajustes.json")
    s = servidor.Servidor(MotorFalso(modo, ajustes.perfil_de), ajustes, 47850)
    s.cerrar_todo = lambda: None
    s.novedades = novedades.Novedades()
    if modo == "nueva":
        s.novedades.nueva = {"version": "9.9.9", "pagina": novedades.PAGINA + "latest"}
    print("http://127.0.0.1:47850/", flush=True)
    s.serve_forever()
