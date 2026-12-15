"""Icono junto al reloj de Windows: el programa sigue funcionando aunque se cierre la ventana."""
import ctypes as c
import threading
from ctypes import wintypes as w

u32 = c.WinDLL("user32", use_last_error=True)
shell = c.WinDLL("shell32", use_last_error=True)
k32 = c.WinDLL("kernel32", use_last_error=True)

LRESULT = c.c_ssize_t
WNDPROC = c.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
AVISO_ICONO = 0x8000 + 1  # WM_APP + 1
WM_DESTROY, WM_CLOSE, WM_COMMAND, WM_NULL = 0x0002, 0x0010, 0x0111, 0x0000
WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP, WM_CONTEXTMENU = 0x0202, 0x0203, 0x0205, 0x007B
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 1, 2, 4, 0x10
ABRIR, SALIR = 1, 2


class ClaseVentana(c.Structure):
    _fields_ = [("tam", w.UINT), ("estilo", w.UINT), ("proc", WNDPROC), ("extra_clase", c.c_int),
                ("extra_ventana", c.c_int), ("instancia", w.HINSTANCE), ("icono", w.HICON), ("cursor", w.HANDLE),
                ("fondo", w.HBRUSH), ("menu", w.LPCWSTR), ("nombre", w.LPCWSTR), ("icono_chico", w.HICON)]


class DatosIcono(c.Structure):  # NOTIFYICONDATAW
    _fields_ = [("tam", w.DWORD), ("ventana", w.HWND), ("id", w.UINT), ("flags", w.UINT), ("mensaje", w.UINT),
                ("icono", w.HICON), ("consejo", w.WCHAR * 128), ("estado", w.DWORD), ("mascara", w.DWORD),
                ("info", w.WCHAR * 256), ("version", w.UINT), ("titulo", w.WCHAR * 64), ("info_flags", w.DWORD),
                ("guid", c.c_byte * 16), ("icono_aviso", w.HICON)]


class Mensaje(c.Structure):
    _fields_ = [("ventana", w.HWND), ("mensaje", w.UINT), ("w", w.WPARAM), ("l", w.LPARAM),
                ("hora", w.DWORD), ("punto", w.POINT), ("privado", w.DWORD)]


def _firma(f, res, *args):
    f.restype, f.argtypes = res, args


_firma(u32.DefWindowProcW, LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_firma(u32.RegisterClassExW, w.ATOM, c.c_void_p)
_firma(u32.CreateWindowExW, w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, c.c_int, c.c_int, c.c_int, c.c_int,
       w.HWND, w.HMENU, w.HINSTANCE, c.c_void_p)
_firma(u32.DestroyWindow, w.BOOL, w.HWND)
_firma(u32.GetMessageW, w.BOOL, c.c_void_p, w.HWND, w.UINT, w.UINT)
_firma(u32.TranslateMessage, w.BOOL, c.c_void_p)
_firma(u32.DispatchMessageW, LRESULT, c.c_void_p)
_firma(u32.PostMessageW, w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_firma(u32.PostQuitMessage, None, c.c_int)
_firma(u32.RegisterWindowMessageW, w.UINT, w.LPCWSTR)
_firma(u32.LoadImageW, w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, c.c_int, c.c_int, w.UINT)
_firma(u32.LoadIconW, w.HICON, w.HINSTANCE, c.c_void_p)
_firma(u32.DestroyIcon, w.BOOL, w.HICON)
_firma(u32.CreatePopupMenu, w.HMENU)
_firma(u32.AppendMenuW, w.BOOL, w.HMENU, w.UINT, c.c_size_t, w.LPCWSTR)
_firma(u32.SetMenuDefaultItem, w.BOOL, w.HMENU, w.UINT, w.UINT)
_firma(u32.TrackPopupMenu, w.BOOL, w.HMENU, w.UINT, c.c_int, c.c_int, c.c_int, w.HWND, c.c_void_p)
_firma(u32.DestroyMenu, w.BOOL, w.HMENU)
_firma(u32.GetCursorPos, w.BOOL, c.c_void_p)
_firma(u32.SetForegroundWindow, w.BOOL, w.HWND)
_firma(shell.Shell_NotifyIconW, w.BOOL, w.DWORD, c.c_void_p)
_firma(k32.GetModuleHandleW, w.HMODULE, w.LPCWSTR)


class Bandeja:
    """Icono con menú «Abrir Control PS4» y «Salir». Vive en su propio hilo."""

    def __init__(self, icono, al_abrir, al_salir):
        self.ruta_icono, self.al_abrir, self.al_salir = str(icono), al_abrir, al_salir
        self.ventana = None
        self.listo = threading.Event()
        self.hilo = threading.Thread(target=self._correr, daemon=True)

    def iniciar(self):
        self.hilo.start()
        self.listo.wait(5)

    def avisar(self, titulo, texto):
        """Globo junto al icono."""
        if self.ventana:
            d = self._datos(NIF_INFO)
            d.titulo, d.info = titulo[:63], texto[:255]
            shell.Shell_NotifyIconW(NIM_MODIFY, c.byref(d))

    def quitar(self):
        if self.ventana:
            u32.PostMessageW(self.ventana, WM_CLOSE, 0, 0)
            self.hilo.join(3)

    # --- Hilo del icono ---

    def _datos(self, flags):
        d = DatosIcono(tam=c.sizeof(DatosIcono), ventana=self.ventana, id=1, flags=flags)
        d.mensaje, d.icono, d.consejo = AVISO_ICONO, self.icono, "Control PS4"
        return d

    def _poner(self):
        shell.Shell_NotifyIconW(NIM_ADD, c.byref(self._datos(NIF_MESSAGE | NIF_ICON | NIF_TIP)))

    def _correr(self):
        instancia = k32.GetModuleHandleW(None)
        self._proc = WNDPROC(self._recibir)  # debe vivir mientras exista la ventana
        clase = ClaseVentana(tam=c.sizeof(ClaseVentana), proc=self._proc, instancia=instancia, nombre="ControlPS4PC-Bandeja")
        u32.RegisterClassExW(c.byref(clase))
        self.explorador = u32.RegisterWindowMessageW("TaskbarCreated")
        self.icono = u32.LoadImageW(None, self.ruta_icono, 1, 0, 0, 0x10 | 0x40) or u32.LoadIconW(None, c.c_void_p(32512))
        self.ventana = u32.CreateWindowExW(0, "ControlPS4PC-Bandeja", "Control PS4", 0, 0, 0, 0, 0,
                                           None, None, instancia, None)
        if not self.ventana:
            self.listo.set()
            return
        self._poner()
        self.listo.set()
        m = Mensaje()
        while u32.GetMessageW(c.byref(m), None, 0, 0) > 0:
            u32.TranslateMessage(c.byref(m))
            u32.DispatchMessageW(c.byref(m))
        self.ventana = None

    def _recibir(self, ventana, mensaje, wp, lp):
        if mensaje == AVISO_ICONO:
            if lp in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self.al_abrir()
            elif lp in (WM_RBUTTONUP, WM_CONTEXTMENU):
                self._menu(ventana)
            return 0
        if mensaje == self.explorador:  # el explorador de Windows se reinició
            self._poner()
            return 0
        if mensaje == WM_CLOSE:
            u32.DestroyWindow(ventana)
            return 0
        if mensaje == WM_DESTROY:
            shell.Shell_NotifyIconW(NIM_DELETE, c.byref(self._datos(0)))
            u32.PostQuitMessage(0)
            return 0
        return u32.DefWindowProcW(ventana, mensaje, wp, lp)

    def _menu(self, ventana):
        menu = u32.CreatePopupMenu()
        u32.AppendMenuW(menu, 0, ABRIR, "Abrir Control PS4")
        u32.AppendMenuW(menu, 0x800, 0, None)  # separador
        u32.AppendMenuW(menu, 0, SALIR, "Salir (deja de funcionar el control para el juego)")
        u32.SetMenuDefaultItem(menu, ABRIR, 0)
        punto = w.POINT()
        u32.GetCursorPos(c.byref(punto))
        u32.SetForegroundWindow(ventana)  # sin esto el menú no se cierra al hacer clic fuera
        elegido = u32.TrackPopupMenu(menu, 0x0100 | 0x0002, punto.x, punto.y, 0, ventana, None)  # devuelve la opción
        u32.PostMessageW(ventana, WM_NULL, 0, 0)
        u32.DestroyMenu(menu)
        if elegido == ABRIR:
            self.al_abrir()
        elif elegido == SALIR:
            self.al_salir()
