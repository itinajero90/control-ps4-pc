"""Instalador de Control PS4. Solo para el usuario actual: no pide permisos de administrador.

No descarga nada ni instala drivers.
"""
import os
import shutil
import subprocess
import sys
import threading
import winreg
from pathlib import Path

NOMBRE = "Control PS4"
ORIGEN = Path(__file__).resolve().parent.parent / "programa"
sys.path.insert(0, str(ORIGEN))
from novedades import VERSION  # noqa: E402  una sola fuente para el número de versión
DESTINO = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "ControlPS4PC"
REGISTRO = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ControlPS4PC"
VIGEM = "https://github.com/nefarius/ViGEmBus/releases/latest"
SIN_VENTANA = 0x08000000
# Ruta completa: así no se ejecuta un programa falso con el mismo nombre.
POWERSHELL = str(Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")

ACCESO = """
$ErrorActionPreference = 'Stop'
$w = New-Object -ComObject WScript.Shell
foreach ($carpeta in $env:CPS4_CARPETAS.Split('|')) {
  $a = $w.CreateShortcut((Join-Path ([Environment]::GetFolderPath($carpeta)) 'Control PS4.lnk'))
  $a.TargetPath = $env:CPS4_PYTHON
  $a.Arguments = '"' + $env:CPS4_PROGRAMA + '"'
  $a.WorkingDirectory = $env:USERPROFILE
  $a.IconLocation = $env:CPS4_ICONO
  $a.Description = 'Juega con tu control de PS4 por Bluetooth'
  $a.Save()
}
"""


def pythonw():
    return Path(sys.base_prefix) / "pythonw.exe"


def falta():
    """Motivo por el que no se puede instalar, o nada."""
    if sys.version_info < (3, 10) or sys.maxsize < 2**32:
        return "Necesitas Python 3.10 o superior de 64 bits."
    if not pythonw().exists():
        return "Tu instalación de Python no incluye pythonw.exe. Reinstala Python desde python.org."
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\ViGEmBus"))
    except OSError:
        return f"Falta el driver ViGEmBus. Descárgalo de su página oficial, instálalo y vuelve a abrir este instalador:\n{VIGEM}"
    return ""


def en_uso():
    import windows
    turno = windows.Turno("Programa")
    turno.soltar()
    return not turno.libre


def accesos(carpetas, destino):
    r = subprocess.run(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", ACCESO],
        env={**os.environ, "CPS4_CARPETAS": "|".join(carpetas), "CPS4_PYTHON": str(pythonw()),
             "CPS4_PROGRAMA": str(destino / "programa.py"), "CPS4_ICONO": str(destino / "ui" / "icono.ico")},
        capture_output=True, text=True, creationflags=SIN_VENTANA)
    if r.returncode:
        raise OSError("No se pudieron crear los accesos directos.")


def instalar(destino=DESTINO, escritorio=True):
    if en_uso():
        raise OSError("Control PS4 está abierto. Ciérralo y vuelve a intentarlo.")
    nuevo = destino.with_name(destino.name + ".nuevo")
    shutil.rmtree(nuevo, ignore_errors=True)
    shutil.copytree(ORIGEN, nuevo, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(Path(__file__).with_name("desinstalar.py"), nuevo)
    if destino.exists():
        shutil.rmtree(destino)
    nuevo.rename(destino)
    accesos(["Programs"] + (["Desktop"] if escritorio else []), destino)
    tam = sum(f.stat().st_size for f in destino.rglob("*") if f.is_file()) // 1024
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRO) as k:
        for nombre, valor in {
            "DisplayName": NOMBRE, "DisplayVersion": VERSION, "Publisher": "Noxkode",
            "DisplayIcon": str(destino / "ui" / "icono.ico"), "InstallLocation": str(destino),
            "UninstallString": f'"{pythonw()}" "{destino / "desinstalar.py"}"',
        }.items():
            winreg.SetValueEx(k, nombre, 0, winreg.REG_SZ, valor)
        for nombre, valor in {"EstimatedSize": tam, "NoModify": 1, "NoRepair": 1}.items():
            winreg.SetValueEx(k, nombre, 0, winreg.REG_DWORD, valor)


def abrir(destino=DESTINO):
    subprocess.Popen([str(pythonw()), str(destino / "programa.py")], cwd=os.environ["USERPROFILE"])


def ventana():
    import tkinter as tk

    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # texto nítido
    except OSError:
        pass
    FONDO, PANEL, TINTA, SUAVE, TECLA = "#10151d", "#1a212c", "#eaeff6", "#a9b5c5", "#536176"
    r = tk.Tk()
    r.title(f"Instalar {NOMBRE}")
    r.configure(bg=FONDO)
    r.resizable(False, False)
    r.iconbitmap(str(ORIGEN / "ui" / "icono.ico"))
    e = r.winfo_fpixels("1i") / 96
    px = lambda n: round(n * e)

    dibujo = tk.Canvas(r, width=px(460), height=px(120), bg=PANEL, highlightthickness=0)
    dibujo.pack()
    dibujo.create_line(px(150), px(22), px(310), px(22), fill="#2f6bff", width=px(5), capstyle="round")
    g, y = px(3), px(70)
    f = lambda x: px(x)
    dibujo.create_polygon(f(110), y - px(16), f(93), y + px(13), f(127), y + px(13), outline="#58cdac", fill="", width=g)
    dibujo.create_oval(f(174), y - px(16), f(206), y + px(16), outline="#f47872", width=g)
    dibujo.create_line(f(257), y - px(14), f(285), y + px(14), fill="#82acf6", width=g)
    dibujo.create_line(f(257), y + px(14), f(285), y - px(14), fill="#82acf6", width=g)
    dibujo.create_rectangle(f(336), y - px(14), f(364), y + px(14), outline="#e692ca", width=g)

    cuerpo = tk.Frame(r, bg=FONDO, padx=px(32), pady=px(24))
    cuerpo.pack(fill="both")
    titulo = tk.Label(cuerpo, text=NOMBRE, bg=FONDO, fg=TINTA, font=("Segoe UI Semibold", 18), anchor="w")
    titulo.pack(fill="x")
    texto = tk.Label(cuerpo, bg=FONDO, fg=SUAVE, font=("Segoe UI", 10), justify="left", anchor="w", wraplength=px(396),
                     text="Juega con tu control de PS4 por Bluetooth, como control de PS4.\nNo instala drivers ni pide permisos de administrador.")
    texto.pack(fill="x", pady=(px(4), px(16)))
    escritorio = tk.BooleanVar(value=True)
    casilla = tk.Checkbutton(cuerpo, text="Crear acceso directo en el escritorio", variable=escritorio, bg=FONDO, fg=TINTA,
                             selectcolor=PANEL, activebackground=FONDO, activeforeground=TINTA, font=("Segoe UI", 10),
                             anchor="w", bd=0, highlightthickness=1, highlightbackground=FONDO, highlightcolor="#8fb4ff")
    casilla.pack(fill="x", pady=(0, px(18)))
    boton = tk.Button(cuerpo, text="Instalar", bg=TINTA, fg="#0d131b", activebackground="#ffffff", disabledforeground=TECLA,
                      relief="flat", bd=0, font=("Segoe UI Semibold", 11), pady=px(9), cursor="hand2",
                      highlightthickness=2, highlightbackground=FONDO, highlightcolor="#8fb4ff")
    boton.pack(fill="x")

    def fin(error):
        if error:
            titulo.config(text="No se pudo instalar")
            texto.config(text=error)
            boton.config(state="normal", text="Reintentar")
            return
        titulo.config(text="Listo")
        texto.config(text="Encuentra Control PS4 en el menú Inicio.\nPara quitarlo, usa Configuración > Aplicaciones.")
        casilla.pack_forget()
        boton.config(state="normal", text="Abrir Control PS4", command=lambda: (abrir(), r.destroy()))

    def empezar():
        motivo = falta()
        if motivo:
            return fin(motivo)
        boton.config(state="disabled", text="Instalando…")
        con_escritorio, resultado = escritorio.get(), []

        def trabajo():
            try:
                instalar(escritorio=con_escritorio)
                resultado.append("")
            except OSError as ex:
                resultado.append(str(ex))

        def revisar():
            fin(resultado[0]) if resultado else r.after(100, revisar)

        threading.Thread(target=trabajo, daemon=True).start()
        revisar()

    boton.config(command=empezar)
    boton.focus_set()
    r.bind("<Return>", lambda _: boton.invoke())
    r.eval("tk::PlaceWindow . center")
    return r


if __name__ == "__main__":
    ventana().mainloop()
