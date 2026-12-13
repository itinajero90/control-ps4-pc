"""Abre la pantalla con un control simulado. No toca ningún dispositivo.

Uso: python test/demo.py [estado]   estados: apagado, conectado, jugando, steam, error, atascado
"""
import math
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "programa"))
import formato
import programa
import servidor


class MotorFalso:
    vivo = True

    def __init__(self, modo="conectado"):
        self.modo, self.jugando, self.quiere = modo, modo in ("jugando", "steam"), modo in ("jugando", "steam")
        self.color, self.pedidos, self.error = [47, 107, 255], [], ""

    def activar(self, si):
        self.pedidos.append(("activar", si))
        self.quiere, self.error = si, ""
        if self.modo == "error":
            self.quiere, self.error = False, "El puente anterior sigue abierto. Cierra su ventana negra y vuelve a activar."
            return
        threading.Timer(0.4, lambda: setattr(self, "jugando", si)).start()

    def vibrar(self, fuerte):
        self.pedidos.append(("vibrar", fuerte))

    def pintar(self, rgb):
        self.pedidos.append(("color", rgb))
        self.color = rgb

    def estado(self):
        conectado = self.modo not in ("apagado", "atascado")
        d = bytearray(formato.NEUTRO)
        a = time.monotonic() * 2
        d[0], d[1] = int(128 + 110 * math.cos(a)), int(128 + 110 * math.sin(a))
        d[4], d[5], d[7], d[8], d[29], d[32] = 0x20, 0x01, 60, 230, 7, 1
        d[34:42] = bytes([5, 0xE8, 0x43, 0x1F, 0x80, 0, 0, 0])
        return {"conectado": conectado, "aviso": "", "error": self.error, "quiere": self.quiere, "jugando": self.jugando,
                "exclusivo": self.modo != "steam", "ritmo": 235, "color": self.color, "steam": self.modo == "steam",
                "cable": False, "atascado": self.modo == "atascado", "entrada": formato.legible(d) if conectado else None}


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "conectado"
    ajustes = programa.Ajustes(Path(tempfile.mkdtemp()) / "ajustes.json")
    s = servidor.Servidor(MotorFalso(modo), ajustes, 47850)
    s.pedir_cierre = lambda: None
    print("http://127.0.0.1:47850/", flush=True)
    s.serve_forever()
