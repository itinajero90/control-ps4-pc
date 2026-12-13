"""Puente: lee el control de PS4 por Bluetooth y lo presenta como control de PS4 por cable.

Copia las entradas tal cual: no cambia botones ni agrega macros o ayudas.
"""
import os
import subprocess
import sys
import threading
import time

import formato
import windows


def buscar_control():
    control = windows.ControlBluetooth.buscar()
    if control and not control.modo_completo():
        control.cerrar()
        raise OSError("El control no aceptó el modo completo. Apágalo y enciéndelo.")
    return control


def steam_abierto():
    tasklist = os.path.join(os.environ["SystemRoot"], "System32", "tasklist.exe")
    r = subprocess.run([tasklist, "/FI", "IMAGENAME eq steam.exe", "/NH"], capture_output=True, text=True)
    return "steam.exe" in r.stdout.lower()


def diagnostico():
    """Comprueba control y driver sin crear ningún control virtual."""
    virtual = windows.ControlVirtual()
    virtual.cerrar()
    print("Driver ViGEmBus: responde")
    control = buscar_control()
    if not control:
        print("Control por Bluetooth: no encontrado. Pulsa PS para encenderlo.")
        return 1
    validos = otros = 0
    fin = time.monotonic() + 3
    try:
        while time.monotonic() < fin:
            informe = control.leer(100)
            if informe and formato.entrada_bt_a_usb(informe):
                validos += 1
            elif informe:
                otros += 1
    finally:
        control.cerrar()
    print(f"Control por Bluetooth: {validos / 3:.0f} lecturas por segundo ({otros} descartadas)")
    return 0 if validos else 1


class Puente:
    def __init__(self, virtual):
        self.virtual = virtual
        self.control = None
        self.candado = threading.Lock()
        self.activo = True

    def vibracion(self):
        """Hilo: lleva al control real lo que pide el juego."""
        while self.activo:
            try:
                informe = self.virtual.recibir(200)
                bt = informe and formato.salida_usb_a_bt(informe)
                if bt:
                    self._escribir(bt)
            except OSError:
                time.sleep(0.2)

    def _escribir(self, informe):
        with self.candado:
            if self.control:
                try:
                    self.control.escribir(informe)
                except OSError:
                    pass  # si se desconectó, lo detecta la lectura

    def soltar(self):
        """Todo en reposo: nunca se queda un botón pulsado."""
        self.virtual.enviar(formato.NEUTRO)
        with self.candado:
            if self.control:
                self.control.cerrar()
                self.control = None

    def correr(self):
        hilo = threading.Thread(target=self.vibracion, daemon=True)
        hilo.start()
        aviso, ultimo = "", 0.0
        try:
            while True:
                if not self.control:
                    try:
                        nuevo, texto = buscar_control(), "Esperando el control. Pulsa el botón PS."
                    except OSError as e:
                        nuevo, texto = None, f"No se pudo abrir el control: {e}"
                    if nuevo:
                        with self.candado:
                            self.control = nuevo
                        texto, ultimo = "Control conectado. Ya puedes jugar.", time.monotonic()
                    if texto != aviso:
                        print(texto, flush=True)
                        aviso = texto
                    if not nuevo:
                        time.sleep(1)
                        continue
                try:
                    informe = self.control.leer(100)
                except OSError:
                    self.soltar()
                    continue
                datos = informe and formato.entrada_bt_a_usb(informe)
                if datos:
                    self.virtual.enviar(datos)
                    ultimo = time.monotonic()
                elif time.monotonic() - ultimo > 1:
                    self.soltar()  # sin datos: se vuelve a buscar
        finally:
            self.activo = False
            hilo.join(1)
            self._escribir(formato.SIN_VIBRACION)
            self.soltar()


def main():
    if "--diagnostico" in sys.argv:
        return diagnostico()
    if not windows.unica_instancia():
        print("El puente ya está abierto en otra ventana.")
        return 1
    if steam_abierto():
        print("Aviso: Steam está abierto y puede tomar el control. Ciérralo con Steam > Salir.")
    virtual = windows.ControlVirtual()
    try:
        virtual.conectar()
        print("Control de PS4 virtual creado. Deja esta ventana abierta mientras juegas.")
        print("Para terminar, pulsa Ctrl+C.")
        Puente(virtual).correr()
    except KeyboardInterrupt:
        print("Puente cerrado.")
    finally:
        virtual.cerrar()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OSError as e:
        print(f"Error: {e}")
        sys.exit(1)
