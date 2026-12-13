"""Quita Control PS4: programa, accesos directos, ajustes y su entrada en Configuración."""
import ctypes
import os
import shutil
import subprocess
import sys
import winreg
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
REGISTRO = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ControlPS4PC"
# Ruta completa: así no se ejecuta un programa falso con el mismo nombre.
POWERSHELL = str(Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")
BORRAR_ACCESOS = """
foreach ($c in 'Programs','Desktop') {
  $a = Join-Path ([Environment]::GetFolderPath($c)) 'Control PS4.lnk'
  if (Test-Path -LiteralPath $a) { Remove-Item -LiteralPath $a }
}
"""


def mensaje(texto, tipo):
    return ctypes.windll.user32.MessageBoxW(None, texto, "Control PS4", tipo)


def en_uso():
    sys.path.insert(0, str(CARPETA))
    import windows
    turno = windows.Turno("Programa")
    turno.soltar()
    return not turno.libre


def desinstalar():
    # Antes de borrar, se comprueba que esta es la carpeta instalada y no la del proyecto.
    if not CARPETA.name.startswith("ControlPS4PC") or not (CARPETA / "programa.py").exists():
        raise OSError("Esta no es la carpeta de instalación de Control PS4. No se borró nada.")
    if en_uso():
        raise OSError("Control PS4 está abierto. Ciérralo y vuelve a intentarlo.")
    subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", BORRAR_ACCESOS], creationflags=0x08000000)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REGISTRO)
    except FileNotFoundError:
        pass
    shutil.rmtree(Path(os.environ["APPDATA"]) / "ControlPS4PC", ignore_errors=True)
    os.chdir(CARPETA.parent)
    shutil.rmtree(CARPETA)


if __name__ == "__main__":
    if mensaje("¿Quieres desinstalar Control PS4? También se borrarán sus ajustes.", 0x24) == 6:
        try:
            desinstalar()
            mensaje("Control PS4 se desinstaló. El driver ViGEmBus sigue instalado porque otros programas pueden usarlo.", 0x40)
        except OSError as e:
            mensaje(str(e), 0x30)
