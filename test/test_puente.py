import struct
import sys
import unittest
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent / "puente"))
import formato
import puente
import windows


def informe_bt(toques=1):
    comun = bytes(range(1, 33)) + bytes([toques]) + bytes(range(100, 136))
    sin_crc = (bytes([0x11, 0xC0, 0]) + comun).ljust(74, b"\0")
    return sin_crc + struct.pack("<I", zlib.crc32(b"\xa1" + sin_crc))


class Formato(unittest.TestCase):
    def test_entrada_se_copia_sin_cambios(self):
        bt = informe_bt()
        usb = formato.entrada_bt_a_usb(bt.ljust(547, b"\0"))
        self.assertEqual(len(usb), 63)
        self.assertEqual(usb[:60], bt[3:63])

    def test_entrada_danada_corta_o_basica_se_descarta(self):
        malo = bytearray(informe_bt())
        malo[5] ^= 1
        for dato in (bytes(malo), b"", informe_bt()[:40], bytes([1]) + bytes(77)):
            self.assertIsNone(formato.entrada_bt_a_usb(dato))

    def test_limite_de_toques_de_usb(self):
        self.assertEqual(formato.entrada_bt_a_usb(informe_bt(4))[32], 3)

    def test_neutro_no_pulsa_nada(self):
        self.assertEqual(len(formato.NEUTRO), 63)
        self.assertEqual(formato.NEUTRO[:9], bytes([128, 128, 128, 128, 8, 0, 0, 0, 0]))

    def test_salida_vibracion_y_luz(self):
        bt = formato.salida_usb_a_bt(bytes([5, 0xFF, 4, 0, 10, 20, 1, 2, 3, 4, 5]).ljust(64, b"\0"))
        self.assertEqual(len(bt), 78)
        self.assertEqual(bt[:13], bytes([0x11, 0xC4, 0, 7, 0, 0, 10, 20, 1, 2, 3, 4, 5]))
        self.assertEqual(struct.unpack("<I", bt[74:])[0], zlib.crc32(b"\xa2" + bt[:74]))
        self.assertIsNone(formato.salida_usb_a_bt(b"\x01" + bytes(20)))


class Driver(unittest.TestCase):
    def test_codigos_del_driver(self):
        # CTL_CODE(0x2A, 0x801 + n, METHOD_BUFFERED, acceso)
        self.assertEqual(windows.CONECTAR, 0x2AA004)
        self.assertEqual(windows.VERSION, 0x2AA00C)
        self.assertEqual(windows.ENVIAR, 0x2AA80C)
        self.assertEqual(windows.SALIDA, 0x2AE820)



class Desconexion(unittest.TestCase):
    def test_al_perder_el_control_suelta_todo(self):
        enviados, cerrados = [], []

        class Virtual:
            def enviar(self, d):
                enviados.append(d)

            def recibir(self, ms):
                return None

        class Control:
            lecturas = [informe_bt()]

            def leer(self, ms):
                if self.lecturas:
                    return self.lecturas.pop()
                raise OSError("desconectado")

            def cerrar(self):
                cerrados.append(1)

        respuestas = iter([Control()])

        def buscar():
            try:
                return next(respuestas)
            except StopIteration:
                raise KeyboardInterrupt

        with mock.patch.object(puente, "buscar_control", buscar), mock.patch("builtins.print"):
            with self.assertRaises(KeyboardInterrupt):
                puente.Puente(Virtual()).correr()
        self.assertEqual(enviados[0][:4], bytes([1, 2, 3, 4]))
        self.assertEqual(enviados[-1], formato.NEUTRO)
        self.assertEqual(cerrados, [1])


if __name__ == "__main__":
    unittest.main()
