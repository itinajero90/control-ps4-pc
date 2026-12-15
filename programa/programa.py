"""Control PS4: abre la ventana del programa y mantiene el motor en marcha."""
import ctypes
import json
import os
import subprocess
import sys
import threading
import webbrowser
import winreg
from pathlib import Path

import bandeja
import motor
import novedades
import servidor
import windows


MAX_PERFILES, MAX_ASIGNADOS = 12, 64


def es_perfil(p):
    return (isinstance(p, dict) and servidor.es_nombre(p.get("nombre")) and servidor.es_color(p.get("color"))
            and p.get("vibracion") in servidor.VIBRACIONES and type(p.get("vibracion")) is int)


class Ajustes:
    """Ajustes guardados: activar solo, perfiles y qué perfil usa cada control."""

    def __init__(self, ruta=None):
        self.ruta = ruta or Path(os.environ["APPDATA"]) / "ControlPS4PC" / "ajustes.json"
        self.candado = threading.RLock()
        self.auto, self.perfiles, self.asignados = False, [dict(motor.PERFIL_NORMAL)], {}
        try:
            d = json.loads(self.ruta.read_text("utf-8"))
            if not isinstance(d, dict):
                raise ValueError
            self.auto = d.get("auto") is True
            perfiles = {}
            for p in d.get("perfiles") or []:
                if es_perfil(p) and p["nombre"] not in perfiles and len(perfiles) < MAX_PERFILES:
                    perfiles[p["nombre"]] = {"nombre": p["nombre"], "color": p["color"], "vibracion": p["vibracion"]}
            if perfiles:
                self.perfiles = list(perfiles.values())
            elif servidor.es_color(d.get("color")):
                self.perfiles[0]["color"] = d["color"]  # ajustes de la versión anterior
            asignados = d.get("asignados")
            if isinstance(asignados, dict):
                self.asignados = {k: v for k, v in list(asignados.items())[-MAX_ASIGNADOS:]
                                  if servidor.es_id(k) and self._buscar(v)}
        except (OSError, ValueError, AttributeError, TypeError):
            pass  # primera vez o archivo dañado: valores normales

    def _buscar(self, nombre):
        return next((p for p in self.perfiles if p["nombre"] == nombre), None)

    def _guardar(self):
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            datos = {"auto": self.auto, "perfiles": self.perfiles, "asignados": self.asignados}
            self.ruta.write_text(json.dumps(datos, ensure_ascii=False), "utf-8")
        except OSError:
            pass  # no poder guardar un ajuste no debe detener el juego

    def lista(self):
        with self.candado:
            return json.loads(json.dumps(self.perfiles))

    def poner_auto(self, si):
        with self.candado:
            self.auto = bool(si)
            self._guardar()

    def perfil_de(self, control):
        with self.candado:
            p = self._buscar(self.asignados.get(control)) or self.perfiles[0]
            return json.loads(json.dumps(p))

    def usar(self, control, nombre):
        with self.candado:
            if not self._buscar(nombre):
                return False
            self.asignados.pop(control, None)
            self.asignados[control] = nombre
            while len(self.asignados) > MAX_ASIGNADOS:
                self.asignados.pop(next(iter(self.asignados)))
            self._guardar()
            return True

    def crear(self, nombre, control):
        """Perfil nuevo, copia del que usa ese control, y se le asigna."""
        with self.candado:
            if self._buscar(nombre) or len(self.perfiles) >= MAX_PERFILES:
                return False
            self.perfiles.append({**self.perfil_de(control), "nombre": nombre})
            return self.usar(control, nombre)

    def cambiar(self, nombre, color=None, vibracion=None):
        with self.candado:
            p = self._buscar(nombre)
            if not p:
                return False
            if color is not None:
                p["color"] = list(color)
            if vibracion is not None:
                p["vibracion"] = vibracion
            self._guardar()
            return True

    def borrar(self, nombre):
        """Los controles que lo usaban pasan al primer perfil. Siempre queda uno."""
        with self.candado:
            p = self._buscar(nombre)
            if not p or len(self.perfiles) == 1:
                return False
            self.perfiles.remove(p)
            self.asignados = {k: v for k, v in self.asignados.items() if v != nombre}
            self._guardar()
            return True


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
    m = motor.Motor(ajustes.perfil_de)
    m.auto = ajustes.auto and ventana
    try:
        web = servidor.Servidor(m, ajustes)
    except OSError:
        mensaje(f"Otro programa está usando el puerto {servidor.PUERTO}. Reinicia el equipo y vuelve a abrir Control PS4.")
        return 1
    m.iniciar()
    icono = bandeja.Bandeja(Path(__file__).parent / "ui" / "icono.ico", abrir_ventana, web.cerrar_todo)
    icono.iniciar()
    avisado = []

    def al_ocultar():
        # Solo la primera vez: después la persona ya sabe dónde está.
        if not avisado:
            avisado.append(True)
            icono.avisar("Control PS4 sigue funcionando", "Para abrirlo o salir, usa este icono junto al reloj.")

    web.al_ocultar = al_ocultar
    web.novedades = novedades.Novedades()
    web.novedades.iniciar()
    if ventana:
        abrir_ventana()
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        web.novedades.terminar()
        icono.quitar()
        m.terminar()
        web.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
