"""Acceso al control por Bluetooth (HID) y al driver ViGEmBus, solo con la API de Windows."""
import ctypes as c
import re
import struct
import time
from ctypes import wintypes as w

k32 = c.WinDLL("kernel32", use_last_error=True)
setupapi = c.WinDLL("setupapi", use_last_error=True)
hid = c.WinDLL("hid", use_last_error=True)
cfgmgr = c.WinDLL("cfgmgr32")

INVALIDO = c.c_void_p(-1).value
PENDIENTE, ESPERA_AGOTADA = 997, 258
SONY, PIDS = 0x054C, (0x05C4, 0x09CC)
BT_HID = "{00001124-0000-1000-8000-00805f9b34fb}"


class GUID(c.Structure):
    _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", c.c_ubyte * 8)]


class Interfaz(c.Structure):
    _fields_ = [("tam", w.DWORD), ("guid", GUID), ("flags", w.DWORD), ("res", c.c_void_p)]


class Overlapped(c.Structure):
    _fields_ = [("i", c.c_void_p), ("ih", c.c_void_p), ("off", w.DWORD), ("offh", w.DWORD), ("evento", w.HANDLE)]


class Atributos(c.Structure):
    _fields_ = [("tam", w.ULONG), ("vid", w.USHORT), ("pid", w.USHORT), ("ver", w.USHORT)]


class Capacidades(c.Structure):
    _fields_ = [("uso", w.USHORT), ("pagina", w.USHORT), ("entrada", w.USHORT), ("salida", w.USHORT),
                ("feature", w.USHORT), ("resto", w.USHORT * 27)]



class Proceso(c.Structure):
    _fields_ = [("tam", w.DWORD), ("uso", w.DWORD), ("id", w.DWORD), ("monton", c.c_void_p), ("modulo", w.DWORD),
                ("hilos", w.DWORD), ("padre", w.DWORD), ("prioridad", w.LONG), ("flags", w.DWORD),
                ("nombre", w.WCHAR * 260)]


def _firma(f, res, *args):
    f.restype, f.argtypes = res, args


P = c.c_void_p
_firma(k32.CreateFileW, P, w.LPCWSTR, w.DWORD, w.DWORD, P, w.DWORD, w.DWORD, P)
_firma(k32.CreateEventW, P, P, w.BOOL, w.BOOL, w.LPCWSTR)
_firma(k32.CreateMutexW, P, P, w.BOOL, w.LPCWSTR)
_firma(k32.CloseHandle, w.BOOL, P)
_firma(k32.CreateToolhelp32Snapshot, P, w.DWORD, w.DWORD)
_firma(k32.Process32FirstW, w.BOOL, P, P)
_firma(k32.Process32NextW, w.BOOL, P, P)
_firma(k32.ReadFile, w.BOOL, P, P, w.DWORD, P, P)
_firma(k32.WriteFile, w.BOOL, P, P, w.DWORD, P, P)
_firma(k32.DeviceIoControl, w.BOOL, P, w.DWORD, P, w.DWORD, P, w.DWORD, P, P)
_firma(k32.GetOverlappedResult, w.BOOL, P, P, P, w.BOOL)
_firma(k32.WaitForSingleObject, w.DWORD, P, w.DWORD)
_firma(k32.CancelIoEx, w.BOOL, P, P)
_firma(setupapi.SetupDiGetClassDevsW, P, P, w.LPCWSTR, P, w.DWORD)
_firma(setupapi.SetupDiEnumDeviceInterfaces, w.BOOL, P, P, P, w.DWORD, P)
_firma(setupapi.SetupDiGetDeviceInterfaceDetailW, w.BOOL, P, P, P, w.DWORD, P, P)
_firma(setupapi.SetupDiDestroyDeviceInfoList, w.BOOL, P)
_firma(cfgmgr.CM_Get_Device_ID_List_SizeW, w.DWORD, P, w.LPCWSTR, w.ULONG)
_firma(cfgmgr.CM_Get_Device_ID_ListW, w.DWORD, w.LPCWSTR, P, w.ULONG, w.ULONG)
_firma(cfgmgr.CM_Locate_DevNodeW, w.DWORD, P, w.LPCWSTR, w.ULONG)
_firma(cfgmgr.CM_Get_DevNode_Status, w.DWORD, P, P, w.DWORD, w.ULONG)
_firma(hid.HidD_GetHidGuid, None, P)
_firma(hid.HidD_GetAttributes, c.c_ubyte, P, P)
_firma(hid.HidD_GetPreparsedData, c.c_ubyte, P, P)
_firma(hid.HidD_FreePreparsedData, c.c_ubyte, P)
_firma(hid.HidP_GetCaps, w.LONG, P, P)
_firma(hid.HidD_GetSerialNumberString, c.c_ubyte, P, P, w.ULONG)
_firma(hid.HidD_GetFeature, c.c_ubyte, P, P, w.ULONG)


def rutas(guid):
    """Rutas de los dispositivos conectados que ofrecen esa interfaz."""
    lista = setupapi.SetupDiGetClassDevsW(c.byref(guid), None, None, 0x12)
    if lista == INVALIDO:
        return []
    try:
        salida, n = [], 0
        datos = Interfaz(tam=c.sizeof(Interfaz))
        while setupapi.SetupDiEnumDeviceInterfaces(lista, None, c.byref(guid), n, c.byref(datos)):
            n += 1
            tam = w.DWORD()
            setupapi.SetupDiGetDeviceInterfaceDetailW(lista, c.byref(datos), None, 0, c.byref(tam), None)
            buf = c.create_string_buffer(max(tam.value, 8))
            struct.pack_into("I", buf, 0, 8)  # tamaño fijo de la cabecera en 64 bits
            if setupapi.SetupDiGetDeviceInterfaceDetailW(lista, c.byref(datos), buf, tam, None, None):
                salida.append(c.wstring_at(c.addressof(buf) + 4))
        return salida
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(lista)



def rutas_hid():
    guid = GUID()
    hid.HidD_GetHidGuid(c.byref(guid))
    return [r.lower() for r in rutas(guid)]


def serie_valida(texto):
    """Número de serie en minúsculas, o vacío si no distingue a un control (algunas copias traen ceros)."""
    s = re.sub("[:-]", "", texto).lower()
    return s if re.fullmatch("[0-9a-f]{12}", s) and len(set(s)) > 1 else ""


def serie(ruta):
    """Número de serie del control: no cambia al emparejarlo otra vez. Vacío si no tiene uno útil."""
    for intento in range(3):  # recién conectado puede tardar en responder
        if intento:
            time.sleep(0.1)
        # Sin pedir lectura ni escritura: funciona aunque otro programa lo tenga en exclusiva.
        h = k32.CreateFileW(ruta, 0, 3, None, 3, 0, None)
        if h == INVALIDO:
            continue
        try:
            buf = c.create_unicode_buffer(127)
            if hid.HidD_GetSerialNumberString(h, buf, c.sizeof(buf)):
                return serie_valida(buf.value)
        finally:
            k32.CloseHandle(h)
    return ""


def hay_cable():
    """Control de PS4 real por USB. El virtual no tiene «mi_03» en su ruta."""
    return any("vid_054c" in r and "mi_03" in r and ("pid_09cc" in r or "pid_05c4" in r) for r in rutas_hid())


def bluetooth_atascado():
    """Windows conectó el control por Bluetooth, pero falló al arrancar la parte que lee los botones."""
    tam = w.ULONG()
    if cfgmgr.CM_Get_Device_ID_List_SizeW(c.byref(tam), "BTHENUM", 1) or not tam.value:
        return False
    buf = c.create_unicode_buffer(tam.value)
    if cfgmgr.CM_Get_Device_ID_ListW("BTHENUM", buf, tam, 1):
        return False
    for nombre in buf[:].split("\0"):
        bajo = nombre.lower()
        if BT_HID not in bajo or "054c" not in bajo or not ("pid&09cc" in bajo or "pid&05c4" in bajo):
            continue
        nodo, estado, problema = w.DWORD(), w.ULONG(), w.ULONG()
        if cfgmgr.CM_Locate_DevNodeW(c.byref(nodo), nombre, 0):
            continue  # emparejado, pero no presente
        if not cfgmgr.CM_Get_DevNode_Status(c.byref(estado), c.byref(problema), nodo, 0) and problema.value == 10:
            return True
    return False


def procesos():
    """Nombres de los programas abiertos, en minúsculas."""
    foto = k32.CreateToolhelp32Snapshot(2, 0)
    if foto == INVALIDO:
        return set()
    try:
        p, nombres = Proceso(tam=c.sizeof(Proceso)), set()
        sigue = k32.Process32FirstW(foto, c.byref(p))
        while sigue:
            nombres.add(p.nombre.lower())
            sigue = k32.Process32NextW(foto, c.byref(p))
        return nombres
    finally:
        k32.CloseHandle(foto)


class Archivo:
    """Dispositivo abierto. Cada hilo usa su propio Canal."""

    def __init__(self, ruta, extra=0, compartir=3):
        self.h = k32.CreateFileW(ruta, 0xC0000000, compartir, None, 3, 0x40000000 | extra, None)
        if self.h == INVALIDO:
            self.h = None
            raise c.WinError(c.get_last_error())

    def cerrar(self):
        if self.h:
            k32.CloseHandle(self.h)
            self.h = None


class Canal:
    """Una operación a la vez, con tiempo límite. La operación puede seguir pendiente entre llamadas."""

    def __init__(self, archivo, tam=1):
        self.archivo = archivo
        self.buf = c.create_string_buffer(tam)
        self.evento = k32.CreateEventW(None, True, False, None)
        self.ov = Overlapped()
        self.pendiente = False

    def _iniciar(self, funcion, *args):
        self.ov = Overlapped(evento=self.evento)
        if not funcion(self.archivo.h, *args, None, c.byref(self.ov)):
            error = c.get_last_error()
            if error != PENDIENTE:
                raise c.WinError(error)
        self.pendiente = True

    def _terminar(self, ms):
        """Cantidad de bytes, o None si todavía no termina."""
        if k32.WaitForSingleObject(self.evento, ms) == ESPERA_AGOTADA:
            return None
        self.pendiente = False
        n = w.DWORD()
        if not k32.GetOverlappedResult(self.archivo.h, c.byref(self.ov), c.byref(n), False):
            raise c.WinError(c.get_last_error())
        return n.value

    def leer(self, ms):
        if not self.pendiente:
            self._iniciar(k32.ReadFile, self.buf, len(self.buf))
        n = self._terminar(ms)
        return None if n is None else self.buf.raw[:n]

    def escribir(self, datos, ms=500):
        self.ent = c.create_string_buffer(datos, len(datos))  # debe existir hasta que Windows termine
        self._iniciar(k32.WriteFile, self.ent, len(datos))
        if self._terminar(ms) is None:
            self.cancelar()
            raise TimeoutError("El control no respondió")

    def control(self, codigo, datos, ms=5000):
        self.ent = c.create_string_buffer(datos, len(datos))
        self._iniciar(k32.DeviceIoControl, codigo, self.ent, len(datos), None, 0)
        if self._terminar(ms) is None:
            self.cancelar()
            raise TimeoutError("ViGEmBus no respondió")

    def esperar_control(self, codigo, datos, ms):
        """Pide datos al driver y los espera. None si todavía no hay."""
        if not self.pendiente:
            self.buf = c.create_string_buffer(datos, len(datos))
            self._iniciar(k32.DeviceIoControl, codigo, self.buf, len(datos), self.buf, len(datos))
        n = self._terminar(ms)
        return None if n is None else self.buf.raw[:n]

    def cancelar(self):
        if self.pendiente and self.archivo.h:
            k32.CancelIoEx(self.archivo.h, c.byref(self.ov))
            k32.GetOverlappedResult(self.archivo.h, c.byref(self.ov), c.byref(w.DWORD()), True)
        self.pendiente = False

    def cerrar(self):
        self.cancelar()
        if self.evento:
            k32.CloseHandle(self.evento)
            self.evento = None


class ControlBluetooth:
    """DualShock 4 real. Por la ruta solo acepta Bluetooth: nunca lee el control virtual."""

    def __init__(self, ruta, exclusivo=False):
        self.exclusivo = exclusivo
        try:
            self.archivo = Archivo(ruta, compartir=0 if exclusivo else 3)
        except OSError as e:
            # Otro programa, como Steam, ya lo tenía abierto: se comparte.
            if not exclusivo or e.winerror not in (5, 32):
                raise
            self.exclusivo = False
            self.archivo = Archivo(ruta)
        try:
            info = Atributos(tam=c.sizeof(Atributos))
            if not hid.HidD_GetAttributes(self.archivo.h, c.byref(info)) or info.vid != SONY or info.pid not in PIDS:
                raise OSError("No es un control de PS4")
            self.caps = self._capacidades()
        except Exception:
            self.archivo.cerrar()
            raise
        self.lectura = Canal(self.archivo, self.caps.entrada)
        self.escritura = Canal(self.archivo)

    def _capacidades(self):
        previo, caps = c.c_void_p(), Capacidades()
        if not hid.HidD_GetPreparsedData(self.archivo.h, c.byref(previo)):
            raise c.WinError(c.get_last_error())
        hid.HidP_GetCaps(previo, c.byref(caps))
        hid.HidD_FreePreparsedData(previo)
        return caps

    @staticmethod
    def rutas():
        """Rutas de los controles de PS4 conectados por Bluetooth. Cada control tiene la suya."""
        return [r for r in rutas_hid() if BT_HID in r and "054c" in r]

    def modo_completo(self):
        """Leer la calibración hace que el control envíe todos sus datos (informe 0x11)."""
        for numero in (0x05, 0x02):
            buf = c.create_string_buffer(bytes([numero]), max(self.caps.feature, 64))
            if hid.HidD_GetFeature(self.archivo.h, buf, len(buf)):
                return True
        return False

    def leer(self, ms):
        return self.lectura.leer(ms)

    def escribir(self, informe):
        self.escritura.escribir(informe.ljust(self.caps.salida, b"\0"))

    def cerrar(self):
        self.lectura.cerrar()
        self.escritura.cerrar()
        self.archivo.cerrar()


def _ioctl(n, acceso):
    return (0x2A << 16) | (acceso << 14) | ((0x801 + n) << 2)


CONECTAR, QUITAR, VERSION, LISTO = (_ioctl(n, 2) for n in range(4))
ENVIAR, SALIDA = _ioctl(0x202, 2), _ioctl(0x207, 3)
VIGEM = GUID(0x96E42B22, 0xF5E9, 0x42F8, (c.c_ubyte * 8)(0xB0, 0x43, 0xED, 0x0F, 0x93, 0x2F, 0x01, 0x4F))


class ControlVirtual:
    """Control de PS4 por cable, simulado por ViGEmBus. Desaparece al cerrar."""

    def __init__(self):
        encontrados = rutas(VIGEM)
        if not encontrados:
            raise OSError("No se encontró el driver ViGEmBus")
        self.archivo = Archivo(encontrados[0], 0x20000000 | 0x80000000)
        self.canal = Canal(self.archivo)
        self.salida = Canal(self.archivo)
        self.serie = 0
        try:
            self.canal.control(VERSION, struct.pack("<II", 8, 1))
        except Exception:
            self.cerrar()
            raise

    def conectar(self):
        for serie in range(1, 17):
            try:
                self.canal.control(CONECTAR, struct.pack("<IIIHH", 16, serie, 2, SONY, 0x05C4))
            except OSError:
                continue  # número ocupado por otro programa
            self.serie = serie
            self.canal.control(LISTO, struct.pack("<II", 8, serie), 15000)
            return
        raise OSError("ViGEmBus no pudo crear el control")

    def enviar(self, datos):
        """Falso si Windows aún no había recogido el dato anterior; el siguiente lo reemplaza."""
        try:
            self.canal.control(ENVIAR, struct.pack("<II", 71, self.serie) + datos)
            return True
        except TimeoutError:
            raise
        except OSError:
            return False

    def recibir(self, ms):
        """Vibración y luz pedidas por el juego, o None."""
        r = self.salida.esperar_control(SALIDA, struct.pack("<II", 72, 0) + bytes(64), ms)
        if r is None or len(r) < 72 or struct.unpack_from("<I", r, 4)[0] != self.serie:
            return None
        return r[8:]

    def cerrar(self):
        self.salida.cerrar()
        if self.serie:
            try:
                self.canal.control(QUITAR, struct.pack("<II", 8, self.serie))
            except OSError:
                pass  # al cerrar el archivo, el driver también lo retira
            self.serie = 0
        self.canal.cerrar()
        self.archivo.cerrar()


class Turno:
    """Evita que dos copias hagan lo mismo a la vez. Windows lo libera si el programa se cierra."""

    def __init__(self, nombre):
        self.h = k32.CreateMutexW(None, False, f"Local\\ControlPS4PC-{nombre}")
        self.libre = c.get_last_error() != 183
        if not self.libre:
            self.soltar()

    def soltar(self):
        if self.h:
            k32.CloseHandle(self.h)
            self.h = None
