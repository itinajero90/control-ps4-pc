"""Lee el control de PS4 por Bluetooth y, si se activa, lo presenta como control de PS4 por cable.

Copia las entradas tal cual: no cambia botones ni agrega macros o ayudas.
"""
import queue
import threading
import time

import formato
import windows


class Motor:
    def __init__(self, color=(47, 107, 255)):
        self.vivo = True
        self.quiere = False  # lo que pidió la persona
        self.virtual = None
        self.turno = None
        self.control = None
        self.datos = None
        self.ultimo = 0.0
        self.cuenta, self.desde, self.ritmo = 0, time.monotonic(), 0
        self.aviso = ""  # problema con el control
        self.error = ""  # problema con el modo juego
        self.color = list(color)
        self.sistema = {"steam": False, "cable": False, "atascado": False}
        self.ordenes = queue.Queue()
        self.candado = threading.Lock()
        self.alto = threading.Event()
        self.hilo_juego = None
        self.hilos = [threading.Thread(target=f, daemon=True) for f in (self._correr, self._vigilar)]

    def iniciar(self):
        for h in self.hilos:
            h.start()

    def terminar(self):
        self.vivo = False
        self.hilos[0].join(5)

    # --- Órdenes desde la pantalla ---

    def activar(self, si):
        self.error = ""
        self.quiere = bool(si)

    def vibrar(self, fuerte):
        self.ordenes.put(("vibrar", (0, 220) if fuerte else (180, 0)))

    def pintar(self, rgb):
        self.ordenes.put(("color", tuple(rgb)))

    def estado(self):
        datos, control = self.datos, self.control
        return {
            "conectado": bool(control),
            "aviso": self.aviso,
            "error": self.error,
            "quiere": self.quiere,
            "jugando": bool(self.virtual),
            "exclusivo": bool(control and control.exclusivo),
            "ritmo": self.ritmo if control else 0,
            "color": self.color,
            "entrada": formato.legible(datos) if control and datos else None,
            **self.sistema,
        }

    # --- Hilo principal ---

    def _correr(self):
        parar_vibracion = 0.0
        try:
            while self.vivo:
                if self.quiere != bool(self.virtual):
                    self._cambiar_modo()
                if not self.control and not self._buscar():
                    time.sleep(0.15)  # corto, para tomar el control antes que Steam
                    continue
                while not self.ordenes.empty():
                    tipo, valor = self.ordenes.get()
                    if tipo == "vibrar":
                        self._escribir(formato.ordenes(vibracion=valor))
                        parar_vibracion = time.monotonic() + 0.6
                    else:
                        self.color = list(valor)
                        self._escribir(formato.ordenes(color=valor))
                if parar_vibracion and time.monotonic() >= parar_vibracion:
                    parar_vibracion = 0.0
                    self._escribir(formato.ordenes(vibracion=(0, 0)))
                self._leer()
        finally:
            self.quiere = False
            self._cerrar_virtual()
            self._soltar()

    def _buscar(self):
        try:
            nuevo = windows.ControlBluetooth.buscar(exclusivo=bool(self.virtual))
            if nuevo and not nuevo.modo_completo():
                nuevo.cerrar()
                raise OSError("no respondió")
        except OSError:
            self.aviso = "Windows ve el control, pero no responde. Apágalo y enciéndelo."
            return False
        self.aviso = ""
        if not nuevo:
            return False
        with self.candado:
            self.control = nuevo
        self.ultimo = time.monotonic()
        self._escribir(formato.ordenes(color=self.color))
        return True

    def _leer(self):
        try:
            informe = self.control.leer(50)
        except OSError:
            self._soltar()
            return
        datos = informe and formato.entrada_bt_a_usb(informe)
        ahora = time.monotonic()
        if datos:
            self.datos, self.ultimo = datos, ahora
            self.cuenta += 1
            if self.virtual:
                try:
                    self.virtual.enviar(datos)
                except OSError:
                    self.quiere = False
                    self.error = "El control para el juego dejó de responder. Actívalo otra vez."
        elif ahora - self.ultimo > 1:
            self._soltar()  # sin datos: se vuelve a buscar
        if ahora - self.desde >= 1:
            self.ritmo = round(self.cuenta / (ahora - self.desde))
            self.cuenta, self.desde = 0, ahora

    def _soltar(self):
        """Todo en reposo: nunca se queda un botón pulsado ni el control vibrando."""
        self._escribir(formato.ordenes(vibracion=(0, 0)))
        with self.candado:
            if self.control:
                self.control.cerrar()
                self.control = None
        self.datos = None
        if self.virtual:
            try:
                self.virtual.enviar(formato.NEUTRO)
            except OSError:
                pass

    def _escribir(self, informe_usb):
        bt = formato.salida_usb_a_bt(informe_usb)
        with self.candado:
            if bt and self.control:
                try:
                    self.control.escribir(bt)
                except OSError:
                    pass  # si se desconectó, lo detecta la lectura

    # --- Modo juego ---

    def _cambiar_modo(self):
        if not self.quiere:
            self._cerrar_virtual()
        else:
            self.turno = windows.Turno("Puente")
            if not self.turno.libre:
                self._fallo("El puente anterior sigue abierto. Cierra su ventana negra y vuelve a activar.")
                return
            virtual = None
            try:
                virtual = windows.ControlVirtual()
                virtual.conectar()
            except OSError:
                if virtual:
                    virtual.cerrar()
                self._fallo("No se pudo crear el control para el juego. Revisa que ViGEmBus esté instalado.")
                return
            self.virtual = virtual
            self.alto.clear()
            self.hilo_juego = threading.Thread(target=self._escuchar_juego, args=(virtual,), daemon=True)
            self.hilo_juego.start()
        self._soltar()  # se reabre en exclusiva al jugar, y compartido al terminar

    def _fallo(self, texto):
        self.quiere, self.error = False, texto
        self._liberar_turno()

    def _liberar_turno(self):
        if self.turno:
            self.turno.soltar()
            self.turno = None

    def _cerrar_virtual(self):
        virtual, self.virtual = self.virtual, None
        if virtual:
            self.alto.set()
            self.hilo_juego.join(2)
            virtual.cerrar()
        self._liberar_turno()

    def _escuchar_juego(self, virtual):
        """Lleva al control real la vibración y la luz que pide el juego."""
        while not self.alto.is_set():
            try:
                informe = virtual.recibir(100)
            except OSError:
                self.alto.wait(0.2)
                continue
            if informe:
                if informe[0] == 0x05 and informe[1] & 0x02:
                    self.color = list(informe[6:9])
                self._escribir(informe)

    # --- Otros programas ---

    def _vigilar(self):
        while self.vivo:
            self.sistema = {
                "steam": "steam.exe" in windows.procesos(),
                "cable": windows.hay_cable(),
                "atascado": windows.bluetooth_atascado(),
            }
            time.sleep(2)
