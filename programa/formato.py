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


def ordenes(vibracion=None, color=None):
    """Informe USB con vibración (débil, fuerte) o color. Lo que falta no se toca."""
    d = bytearray(11)
    d[0] = 0x05
    if vibracion:
        d[1] |= 0x01
        d[4:6] = bytes(vibracion)
    if color:
        d[1] |= 0x02
        d[6:9] = bytes(color)
    return bytes(d)


_CRUCETA = (("up",), ("up", "right"), ("right",), ("right", "down"), ("down",),
            ("down", "left"), ("left",), ("up", "left"))
_BOTONES = ((4, 0x10, "square"), (4, 0x20, "cross"), (4, 0x40, "circle"), (4, 0x80, "triangle"),
            (5, 0x01, "l1"), (5, 0x02, "r1"), (5, 0x04, "l2"), (5, 0x08, "r2"),
            (5, 0x10, "share"), (5, 0x20, "options"), (5, 0x40, "l3"), (5, 0x80, "r3"),
            (6, 0x01, "ps"), (6, 0x02, "touchpad"))


def legible(d):
    """Datos USB -> lo que necesita la pantalla."""
    n = d[4] & 0x0F
    pulsados = list(_CRUCETA[n]) if n < 8 else []
    pulsados += [nombre for byte, mascara, nombre in _BOTONES if d[byte] & mascara]
    toques = []
    if d[32]:
        for i in (34, 38):
            if not d[i] & 0x80:
                toques.append([d[i + 1] | (d[i + 2] & 0x0F) << 8, d[i + 2] >> 4 | d[i + 3] << 4])
    return {"palancas": list(d[:4]), "gatillos": list(d[7:9]), "pulsados": pulsados, "toques": toques,
            "bateria": min(d[29] & 0x0F, 10) * 10, "cargando": bool(d[29] & 0x10)}


SIN_VIBRACION = salida_usb_a_bt(bytes([0x05, 0x01]) + bytes(9))
