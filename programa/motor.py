"""Lee los controles de PS4 por Bluetooth y, si se activa, presenta cada uno como control de PS4 por cable.

Copia las entradas tal cual: no cambia botones ni agrega macros o ayudas.
"""
import hashlib
import queue
import threading
import time

import formato
import windows

PERFIL_NORMAL = {"nombre": "Principal", "color": [47, 107, 255], "vibracion": 100}
AUSENCIA = 60  # segundos sin datos del control real antes de quitar el virtual
PAUSA_MIN, PAUSA_MAX = 0.15, 5  # espera entre intentos de abrir un control que no responde

SILENCIO = 3  # segundos sin datos para dejar de contarlo como conectado al numerar


def identidad(texto):
    """Identificador para la pantalla y los perfiles: nunca muestra la ruta ni el número de serie."""
    return hashlib.sha1(texto.encode()).hexdigest()[:12]


class Ranura:
    """Un control real y, en modo juego, el control virtual que lo representa ante el juego."""

    def __init__(self, motor, ruta, numero, id_=None):
        self.motor, self.ruta, self.numero = motor, ruta, numero
        self.id = id_ or identidad(ruta)
        self.presente, self.fin = True, False
        self.control = self.virtual = self.datos = None
        self.ultimo = 0.0
        self.visto = time.monotonic()  # último dato válido; abrirlo no cuenta
        self.dormido = False  # ausente demasiado tiempo: sin control virtual hasta que vuelva
        self.pausa = self.reintento = 0.0
        self.cuenta, self.desde, self.ritmo = 0, time.monotonic(), 0
        self.aviso = ""
        self.perfil, self.color_perfil, self.vibracion = "", None, 100
        self.color = list(PERFIL_NORMAL["color"])
        self.cargar_perfil()
        self.ordenes = queue.Queue()
        self.candado = threading.Lock()
        self.alto = threading.Event()
        self.hilo_juego = None
        self.hilo = threading.Thread(target=self._correr, daemon=True)

    def cargar_perfil(self):
        """Toma el perfil asignado. Solo cambia la luz si cambió el perfil o su color."""
        p = self.motor.perfil_de(self.id)
        self.vibracion = p["vibracion"]
        if (p["nombre"], p["color"]) != (self.perfil, self.color_perfil):
            self.perfil, self.color_perfil = p["nombre"], list(p["color"])
            if hasattr(self, "ordenes"):
                self.ordenes.put(("color", tuple(p["color"])))
            else:
                self.color = list(p["color"])

    def activa(self):
        return self.presente and time.monotonic() - self.visto < SILENCIO

    def estado(self):
        datos, control = self.datos, self.control
        return {
            "id": self.id,
            "numero": self.numero,
            "conectado": bool(control),
            "jugando": bool(self.virtual),
            "exclusivo": bool(control and control.exclusivo),
            "ritmo": self.ritmo if control else 0,
            "color": self.color,
            "perfil": self.perfil,
            "vibracion": self.vibracion,
            "entrada": formato.legible(datos) if control and datos else None,
        }

    # --- Hilo del control ---

    def _correr(self):
        parar_vibracion = 0.0
        try:
            while self.motor.vivo and not self.fin:
                if not self.control and time.monotonic() - self.visto > AUSENCIA:
                    self.dormido = True
                if self._debe_jugar() != bool(self.virtual):
                    self._cambiar_modo()
                if not self.control and not self._abrir():
                    time.sleep(PAUSA_MIN)  # corto, para tomar el control antes que Steam
                    continue
                while not self.ordenes.empty():
                    tipo, valor = self.ordenes.get()
                    if tipo == "vibrar":
                        self._escribir(formato.ordenes(vibracion=self._suavizar(valor)))
                        parar_vibracion = time.monotonic() + 0.6
                    else:
                        self.color = list(valor)
                        self._escribir(formato.ordenes(color=valor))
                if parar_vibracion and time.monotonic() >= parar_vibracion:
                    parar_vibracion = 0.0
                    self._escribir(formato.ordenes(vibracion=(0, 0)))
                self._leer()
        finally:
            self._cerrar_virtual()
            self._soltar()

    def _suavizar(self, vibracion):
        return tuple(v * self.vibracion // 100 for v in vibracion)

    def _debe_jugar(self):
        return self.motor.en_juego() and not self.dormido

    def _tropiezo(self):
        """Cada fallo seguido duplica la espera, para no saturar el Bluetooth."""
        self.pausa = min(max(self.pausa * 2, PAUSA_MIN), PAUSA_MAX)
        self.reintento = time.monotonic() + self.pausa

    def volvio(self):
        """El control acaba de aparecer: se intenta abrir sin esperar."""
        self.pausa = self.reintento = 0.0

    def _abrir(self):
        if not self.presente or time.monotonic() < self.reintento:
            return False
        try:
            nuevo = windows.ControlBluetooth(self.ruta, exclusivo=bool(self.virtual))
            if not nuevo.modo_completo():
                nuevo.cerrar()
                raise OSError("no respondió")
        except OSError:
            self.aviso = "Windows ve el control, pero no responde. Apágalo y enciéndelo."
            self._tropiezo()
            return False
        self.aviso = ""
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
            self._tropiezo()
            return
        datos = informe and formato.entrada_bt_a_usb(informe)
        ahora = time.monotonic()
        if datos:
            self.datos, self.ultimo, self.visto = datos, ahora, ahora
            self.dormido, self.pausa = False, 0.0
            self.cuenta += 1
            if self.virtual:
                try:
                    self.virtual.enviar(datos)
                except OSError:
                    self.motor.fallo("El control para el juego dejó de responder. Pulsa Reintentar.")
        elif ahora - self.ultimo > 1:
            self._soltar()  # sin datos: se vuelve a abrir
            self._tropiezo()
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
        if not self._debe_jugar():
            self._cerrar_virtual()
        else:
            virtual = None
            try:
                virtual = windows.ControlVirtual()
                virtual.conectar()
            except OSError:
                if virtual:
                    virtual.cerrar()
                self.motor.fallo("No se pudo crear el control para el juego. Revisa que ViGEmBus esté instalado.")
                return
            self.virtual = virtual
            self.alto.clear()
            self.hilo_juego = threading.Thread(target=self._escuchar_juego, args=(virtual,), daemon=True)
            self.hilo_juego.start()
        self._soltar()  # se reabre en exclusiva al jugar, y compartido al terminar

    def _cerrar_virtual(self):
        virtual, self.virtual = self.virtual, None
        if virtual:
            self.alto.set()
            self.hilo_juego.join(2)
            virtual.cerrar()

    def _escuchar_juego(self, virtual):
        """Lleva al control real la vibración y la luz que pide el juego, con la fuerza del perfil."""
        while not self.alto.is_set():
            try:
                informe = virtual.recibir(100)
            except OSError:
                self.alto.wait(0.2)
                continue
            if informe and len(informe) >= 11 and informe[0] == 0x05:
                informe = bytearray(informe)
                informe[4:6] = self._suavizar(informe[4:6])
                if informe[1] & 0x02:
                    self.color = list(informe[6:9])
                self._escribir(bytes(informe))


class Motor:
    def __init__(self, perfil_de=None):
        self.vivo = True
        self.quiere = False  # modo juego encendido
        self.auto = True  # se enciende solo apenas hay un control
        self.turno = None
        self.error = ""  # problema con el modo juego
        self.perfil_de = perfil_de or (lambda _id: dict(PERFIL_NORMAL))
        self.ranuras = {}  # ruta -> Ranura, por orden de llegada
        self.sistema = {"steam": False, "cable": False, "atascado": False}
        self.candado = threading.Lock()
        self.despertar = threading.Event()
        self.hilos = [threading.Thread(target=f, daemon=True) for f in (self._correr, self._vigilar)]

    def iniciar(self):
        for h in self.hilos:
            h.start()

    def terminar(self):
        self.vivo = False
        self.despertar.set()
        self.hilos[0].join(5)

    def en_juego(self):
        return self.quiere and self.turno is not None

    def fallo(self, texto):
        self.quiere, self.error = False, texto
        self.despertar.set()

    def _ranura(self, id_):
        with self.candado:
            return next((r for r in self.ranuras.values() if r.id == id_), None)

    # --- Órdenes desde la pantalla ---

    def activar(self, si):
        """Enciende o apaga el modo juego. La pantalla solo lo usa para reintentar tras un fallo."""
        self.error = ""
        self.quiere = bool(si)
        self.despertar.set()

    def vibrar(self, id_, fuerte):
        if r := self._ranura(id_):
            r.ordenes.put(("vibrar", (0, 220) if fuerte else (180, 0)))

    def pintar(self, id_, rgb):
        """Muestra un color en un control mientras se elige. No lo guarda."""
        if r := self._ranura(id_):
            r.ordenes.put(("color", tuple(rgb)))

    def recargar_perfiles(self):
        with self.candado:
            ranuras = list(self.ranuras.values())
        for r in ranuras:
            r.cargar_perfil()

    def estado(self):
        with self.candado:
            ranuras = sorted(self.ranuras.values(), key=lambda r: r.numero)
        controles = [r.estado() for r in ranuras]
        if self.quiere:
            jugando = (self.turno is not None and any(r.virtual for r in ranuras)
                       and all(r.virtual for r in ranuras if r.presente and not r.dormido))
        else:
            jugando = any(c["jugando"] for c in controles)
        return {
            "conectado": any(c["conectado"] for c in controles),
            "aviso": next((r.aviso for r in ranuras if r.aviso and r.presente), ""),
            "error": self.error,
            "quiere": self.quiere,
            "jugando": jugando,
            "controles": controles,
            **self.sistema,
        }

    # --- Hilo principal: busca controles nuevos y lleva el turno del modo juego ---

    def _correr(self):
        try:
            while self.vivo:
                self._turno_al_dia()
                nuevos = self._buscar()
                with self.candado:
                    alguno = any(r.control for r in self.ranuras.values())
                    hay = any(r.presente for r in self.ranuras.values())
                # Tras un fallo no se insiste sin parar: se reintenta cuando se conecta un control o lo pide la persona.
                if self.auto and hay and not self.quiere and (nuevos or not self.error):
                    self.activar(True)
                    continue
                # Sin controles se busca seguido, para tomar el control antes que Steam.
                self.despertar.wait(0.5 if alguno else 0.15)
                self.despertar.clear()
        finally:
            self.quiere = False
            with self.candado:
                ranuras = list(self.ranuras.values())
            for r in ranuras:
                r.fin = True
            for r in ranuras:
                r.hilo.join(3)
            self._soltar_turno()

    def _buscar(self):
        """Avisa si apareció un control: uno nuevo o uno que volvió."""
        try:
            presentes = set(windows.ControlBluetooth.rutas())
        except OSError:
            return False
        nuevos, terminadas = False, []
        # Solo este hilo cambia la lista de ranuras. La serie se lee sin el candado: puede tardar.
        series = {ruta: windows.serie(ruta) for ruta in sorted(presentes - self.ranuras.keys())}
        with self.candado:
            for ruta, serie in series.items():
                id_ = identidad(serie or ruta)
                r = next((r for r in self.ranuras.values() if r.id == id_), None)
                if r and r.ruta not in presentes:
                    # El mismo control, emparejado otra vez: conserva perfil, número y control virtual.
                    self.ranuras = {ruta if x is r else k: x for k, x in self.ranuras.items()}
                    r.ruta = ruta
                    r.volvio()
                else:
                    if r:
                        id_ = identidad(ruta)  # dos controles con la misma serie
                    r = self.ranuras[ruta] = Ranura(self, ruta, len(self.ranuras) + 1, id_)
                    r.hilo.start()
                nuevos = True
            for ruta, r in list(self.ranuras.items()):
                antes, r.presente = r.presente, ruta in presentes
                if r.presente and not antes:
                    nuevos = True
                    r.volvio()
                # Un control que se fue se olvida. Al jugar, su control virtual lo espera un rato (AUSENCIA).
                if not r.presente and not r.control and (r.dormido or not self.en_juego()):
                    r.fin = True
                    terminadas.append(self.ranuras.pop(ruta))
            self._numerar()
        for r in terminadas:
            r.hilo.join(2)
        return nuevos

    def _numerar(self):
        """1, 2, 3… por orden de llegada, primero los conectados: si hay uno solo, es el 1.

        Un control sin número de serie parece nuevo al emparejarlo otra vez; el anterior
        sigue un rato en la lista y no debe quitarle el número.
        """
        for n, r in enumerate(sorted(self.ranuras.values(), key=lambda r: not r.activa()), 1):
            r.numero = n

    def _turno_al_dia(self):
        if self.quiere and not self.turno:
            turno = windows.Turno("Puente")
            if turno.libre:
                self.turno = turno
            else:
                self.fallo("El puente anterior sigue abierto. Cierra su ventana negra y pulsa Reintentar.")
        elif not self.quiere and self.turno:
            with self.candado:
                ocupado = any(r.virtual for r in self.ranuras.values())
            if not ocupado:
                self._soltar_turno()

    def _soltar_turno(self):
        turno, self.turno = self.turno, None
        if turno:
            turno.soltar()

    # --- Otros programas ---

    def _vigilar(self):
        while self.vivo:
            self.sistema = {
                "steam": "steam.exe" in windows.procesos(),
                "cable": windows.hay_cable(),
                "atascado": windows.bluetooth_atascado(),
            }
            time.sleep(2)
