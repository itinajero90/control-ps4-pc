"""Control PS4: abre la ventana del programa y mantiene el motor en marcha."""
import ctypes
import json
import os
import subprocess
import sys
import webbrowser
import winreg
from pathlib import Path

import servidor
import windows
from motor import Motor


class Ajustes:
    def __init__(self, ruta=None):
        self.ruta = ruta or Path(os.environ["APPDATA"]) / "ControlPS4PC" / "ajustes.json"
        self.auto, self.color = False, [47, 107, 255]
        try:
            d = json.loads(self.ruta.read_text("utf-8"))
            self.auto = d.get("auto") is True
            if servidor.es_color(d.get("color")):
                self.color = d["color"]
        except (OSError, ValueError, AttributeError):
            pass  # primera vez o archivo dañado: valores normales

    def guardar(self, **cambios):
        self.__dict__.update(cambios)
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            self.ruta.write_text(json.dumps({"auto": self.auto, "color": self.color}), "utf-8")
        except OSError:
            pass  # no poder guardar un ajuste no debe detener el juego


def abrir_ventana():
    """Ventana propia, sin barra de direcciones, con Edge o Chrome."""
    for exe in ("msedge.exe", "chrome.exe"):
        try:
            ruta = winreg.QueryValue(winreg.HKEY_LOCAL_MACHINE,
                                     rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}")
            subprocess.Popen([ruta, f"--app={servidor.DIRECCION}", "--window-size=1080,760"])
            return
        except OSError:
            continue
    webbrowser.open(servidor.DIRECCION)


def mensaje(texto):
    ctypes.windll.user32.MessageBoxW(None, texto, "Control PS4", 0x30)


def main():
    ventana = "--sin-ventana" not in sys.argv
    turno = windows.Turno("Programa")
    if not turno.libre:
        abrir_ventana()  # ya está en marcha: solo se vuelve a mostrar
        return 0
    ajustes = Ajustes()
    motor = Motor(ajustes.color)
    try:
        web = servidor.Servidor(motor, ajustes)
    except OSError:
        mensaje(f"Otro programa está usando el puerto {servidor.PUERTO}. Reinicia el equipo y vuelve a abrir Control PS4.")
        return 1
    if ajustes.auto and ventana:
        motor.activar(True)
    motor.iniciar()
    if ventana:
        abrir_ventana()
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        motor.terminar()
        web.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
