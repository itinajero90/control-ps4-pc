"""Conversión de datos del DualShock 4 entre Bluetooth y USB. Sin acceso a hardware."""
import struct
import zlib

LARGO_BT = 78
LARGO_USB = 63  # informe 0x01 sin su número
NEUTRO = bytes([128, 128, 128, 128, 8]) + bytes(LARGO_USB - 5)


def _crc(semilla, datos):
    return struct.pack("<I", zlib.crc32(bytes([semilla]) + datos))


def entrada_bt_a_usb(informe):
    """Informe completo 0x11 de Bluetooth -> datos USB, sin cambiar ningún botón. None si no sirve."""
    if len(informe) < LARGO_BT or informe[0] != 0x11:
        return None
    informe = informe[:LARGO_BT]
    if _crc(0xA1, informe[:74]) != informe[74:]:
        return None
    # 32 bytes comunes, cantidad de toques y hasta 3 toques de 9 bytes (Bluetooth admite 4).
    datos = bytearray(informe[3:63]) + bytes(3)
    datos[32] = min(datos[32], 3)
    return bytes(datos)


def salida_usb_a_bt(informe):
    """Vibración y luz que pide el juego (informe USB 0x05) -> informe 0x11 de Bluetooth."""
    if len(informe) < 11 or informe[0] != 0x05:
        return None
    bt = bytearray(74)
    bt[0], bt[1] = 0x11, 0xC4
    bt[3] = informe[1] & 0x07  # solo vibración, color y parpadeo
    bt[6:13] = informe[4:11]
    return bytes(bt) + _crc(0xA2, bytes(bt))


SIN_VIBRACION = salida_usb_a_bt(bytes([0x05, 0x01]) + bytes(9))
