import http.client
import json
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
import weakref
import zlib
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).parent.parent / "programa"), str(Path(__file__).parent)]
import demo
import formato
import motor
import programa
import servidor
import windows


def informe_bt(toques=1):
    comun = bytes(range(1, 33)) + bytes([toques]) + bytes(range(100, 136))
    sin_crc = (bytes([0x11, 0xC0, 0]) + comun).ljust(74, b"\0")
    return sin_crc + struct.pack("<I", zlib.crc32(b"\xa1" + sin_crc))


def esperar(condicion, segundos=3):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        if condicion():
            return True
        time.sleep(0.01)
    return False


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

    def test_salida_vibracion_y_luz(self):
        bt = formato.salida_usb_a_bt(bytes([5, 0xFF, 4, 0, 10, 20, 1, 2, 3, 4, 5]).ljust(64, b"\0"))
        self.assertEqual(bt[:13], bytes([0x11, 0xC4, 0, 7, 0, 0, 10, 20, 1, 2, 3, 4, 5]))
        self.assertEqual(struct.unpack("<I", bt[74:])[0], zlib.crc32(b"\xa2" + bt[:74]))
        self.assertIsNone(formato.salida_usb_a_bt(b"\x01" + bytes(20)))

    def test_ordenes_solo_tocan_lo_pedido(self):
        self.assertEqual(formato.ordenes(vibracion=(1, 2)), bytes([5, 1, 0, 0, 1, 2, 0, 0, 0, 0, 0]))
        self.assertEqual(formato.ordenes(color=(7, 8, 9)), bytes([5, 2, 0, 0, 0, 0, 7, 8, 9, 0, 0]))

    def test_legible(self):
        d = bytearray(formato.NEUTRO)
        self.assertEqual(formato.legible(d)["pulsados"], [])
        d[4], d[5], d[6], d[29], d[32] = 0x21, 0x01, 0x01, 0x17, 1
        d[34:42] = bytes([5, 0xE8, 0x43, 0x1F, 0x80, 0, 0, 0])
        e = formato.legible(d)
        self.assertEqual(e["pulsados"], ["up", "right", "cross", "l1", "ps"])
        self.assertEqual((e["toques"], e["bateria"], e["cargando"]), ([[1000, 500]], 70, True))


class Driver(unittest.TestCase):
    def test_codigos_del_driver(self):
        self.assertEqual(windows.CONECTAR, 0x2AA004)
        self.assertEqual(windows.VERSION, 0x2AA00C)
        self.assertEqual(windows.ENVIAR, 0x2AA80C)
        self.assertEqual(windows.SALIDA, 0x2AE820)

    def test_lo_enviado_sigue_en_memoria_hasta_que_windows_termina(self):
        canal, vivos = windows.Canal(None), []
        self.addCleanup(canal.cerrar)

        def iniciar(funcion, datos, largo):
            canal.prueba = weakref.ref(datos)

        def terminar(ms):
            vivos.append(canal.prueba() is not None)
            return 3

        with mock.patch.object(canal, "_iniciar", iniciar), mock.patch.object(canal, "_terminar", terminar):
            canal.escribir(b"abc")
        self.assertEqual(vivos, [True])


class ControlFalso:
    """Imita el control real; falla si alguien lo usa después de cerrarlo."""

    def __init__(self, exclusivo):
        self.exclusivo, self.abierto, self.desconectado, self.escrito = exclusivo, True, False, []

    def modo_completo(self):
        return True

    def leer(self, ms):
        assert self.abierto
        if self.desconectado:
            raise OSError
        time.sleep(0.002)
        return informe_bt()

    def escribir(self, d):
        assert self.abierto
        self.escrito.append(d)

    def cerrar(self):
        self.abierto = False


class VirtualFalso:
    def __init__(self):
        self.enviados, self.pedidos, self.cerrado = [], [], False

    def conectar(self):
        pass

    def enviar(self, d):
        assert not self.cerrado
        self.enviados.append(d)
        return True

    def recibir(self, ms):
        assert not self.cerrado
        time.sleep(0.005)
        return self.pedidos.pop() if self.pedidos else None

    def cerrar(self):
        self.cerrado = True


class TurnoFalso:
    libre = True

    def __init__(self, nombre):
        pass

    def soltar(self):
        pass


class PruebaMotor(unittest.TestCase):
    def setUp(self):
        self.controles, self.virtuales, self.hay = [], [], True

        def buscar(exclusivo=False):
            if not self.hay:
                return None
            self.controles.append(ControlFalso(exclusivo))
            return self.controles[-1]

        def virtual():
            self.virtuales.append(VirtualFalso())
            return self.virtuales[-1]

        for objeto, nombre, valor in ((windows.ControlBluetooth, "buscar", buscar), (windows, "ControlVirtual", virtual),
                                      (windows, "Turno", TurnoFalso), (windows, "procesos", set),
                                      (windows, "hay_cable", lambda: False), (windows, "bluetooth_atascado", lambda: True)):
            p = mock.patch.object(objeto, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        self.m = motor.Motor()
        self.addCleanup(self.m.terminar)

    def jugar(self):
        self.m.activar(True)
        self.m.iniciar()
        self.assertTrue(esperar(lambda: self.virtuales and self.virtuales[0].enviados and self.m.control))

    def test_sin_activar_no_crea_control_virtual(self):
        self.m.iniciar()
        self.assertTrue(esperar(lambda: self.m.estado()["entrada"]))
        self.assertEqual(self.virtuales, [])
        self.assertFalse(self.controles[0].exclusivo)

    def test_activar_toma_el_control_en_exclusiva_y_copia_las_entradas(self):
        self.jugar()
        self.assertTrue(self.m.control.exclusivo)
        self.assertTrue(esperar(lambda: formato.entrada_bt_a_usb(informe_bt()) in self.virtuales[0].enviados))

    def test_al_perder_el_control_suelta_todo_y_vuelve_a_buscar(self):
        self.jugar()
        self.hay = False
        self.m.control.desconectado = True
        self.assertTrue(esperar(lambda: self.virtuales[0].enviados[-1] == formato.NEUTRO))
        self.assertTrue(self.m.estado()["jugando"])
        self.hay = True
        self.assertTrue(esperar(lambda: self.m.control and self.virtuales[0].enviados[-1] != formato.NEUTRO))

    def test_lleva_la_vibracion_y_la_luz_del_juego(self):
        self.jugar()
        pedido = bytes([5, 3, 0, 0, 9, 8, 1, 2, 3, 0, 0])
        self.virtuales[0].pedidos.append(pedido)
        self.assertTrue(esperar(lambda: formato.salida_usb_a_bt(pedido) in self.m.control.escrito))
        self.assertEqual(self.m.estado()["color"], [1, 2, 3])

    def test_desactivar_quita_el_virtual_y_comparte_el_control(self):
        self.jugar()
        self.m.activar(False)
        self.assertTrue(esperar(lambda: self.virtuales[0].cerrado and self.m.control and not self.m.control.exclusivo))
        self.assertFalse(self.m.estado()["jugando"])

    def test_la_prueba_de_vibracion_se_apaga_sola(self):
        self.m.iniciar()
        esperar(lambda: self.m.control)
        self.m.vibrar(True)
        apagar = formato.salida_usb_a_bt(formato.ordenes(vibracion=(0, 0)))
        self.assertTrue(esperar(lambda: self.controles[0].escrito[-1:] == [apagar]))

    def test_el_color_llega_al_control_en_orden(self):
        self.m.iniciar()
        esperar(lambda: self.m.control)
        colores = [(n, 0, 255 - n) for n in range(0, 250, 10)]
        for color in colores:
            self.m.pintar(color)
        informes = [formato.salida_usb_a_bt(formato.ordenes(color=x)) for x in colores]
        self.assertTrue(esperar(lambda: self.controles[0].escrito[-1:] == informes[-1:]))
        self.assertEqual(self.controles[0].escrito[-len(informes):], informes)

    def test_avisa_si_windows_no_arranco_el_bluetooth(self):
        self.m.iniciar()
        self.assertTrue(esperar(lambda: self.m.estado()["atascado"]))

    def test_terminar_cierra_todo(self):
        self.jugar()
        self.m.terminar()
        self.assertTrue(self.virtuales[0].cerrado)
        self.assertFalse(any(c.abierto for c in self.controles))

    def test_puente_anterior_abierto(self):
        with mock.patch.object(TurnoFalso, "libre", False):
            self.m.activar(True)
            self.m.iniciar()
            self.assertTrue(esperar(lambda: self.m.error))
        self.assertFalse(self.m.quiere)
        self.assertEqual(self.virtuales, [])


class PruebaServidor(unittest.TestCase):
    def setUp(self):
        self.ruta = Path(tempfile.mkdtemp()) / "a" / "ajustes.json"
        self.motor = demo.MotorFalso()
        self.s = servidor.Servidor(self.motor, programa.Ajustes(self.ruta), 0)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)

    def pedir(self, metodo, ruta, cuerpo=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=3)
        self.addCleanup(c.close)
        texto = json.dumps(cuerpo) if cuerpo is not None else None
        c.request(metodo, ruta, texto, {"Host": host} if host else {})
        return c.getresponse()

    def test_rechaza_peticiones_ajenas(self):
        self.assertEqual(self.pedir("POST", "/activar", {"valor": True}).status, 403)
        self.assertEqual(self.pedir("POST", "/activar", {"clave": "ñ", "valor": True}).status, 403)
        self.assertEqual(self.pedir("GET", "/estado?clave=otra").status, 403)
        self.assertEqual(self.pedir("GET", "/", host="malo.example").status, 403)
        self.assertEqual(self.pedir("GET", "/../programa.py").status, 404)
        self.assertEqual(self.motor.pedidos, [])

    def test_cierra_las_conexiones_que_no_avanzan(self):
        self.assertEqual(servidor.Peticion.timeout, 10)
        with mock.patch.object(servidor.Peticion, "timeout", 0.2):
            with socket.create_connection(("127.0.0.1", self.s.server_port), timeout=3) as c:
                c.sendall(f"POST /activar HTTP/1.1\r\nHost: 127.0.0.1:{self.s.server_port}\r\nContent-Length: 100\r\n\r\n{{".encode())
                self.assertEqual(c.recv(100), b"")
        self.assertEqual(self.motor.pedidos, [])

    def test_valores_invalidos(self):
        for ruta, valor in (("/activar", 1), ("/color", [1, 2, 300]), ("/color", [True, 1, 1]), ("/otra", True)):
            self.assertEqual(self.pedir("POST", ruta, {"clave": self.s.clave, "valor": valor}).status, 400)

    def test_ordenes_y_ajustes_guardados(self):
        for ruta, valor in (("/activar", True), ("/vibrar", False), ("/guardar-color", [1, 2, 3]), ("/color", [9, 9, 9]), ("/auto", True)):
            self.assertEqual(self.pedir("POST", ruta, {"clave": self.s.clave, "valor": valor}).status, 204)
        self.assertEqual(self.motor.pedidos, [("activar", True), ("vibrar", False), ("color", [1, 2, 3]), ("color", [9, 9, 9])])
        otra_vez = programa.Ajustes(self.ruta)
        self.assertEqual((otra_vez.auto, otra_vez.color), (True, [1, 2, 3]))

    def test_ajustes_danados(self):
        for texto in ("{", "[]", '{"color": "rojo", "auto": 1}'):
            self.ruta.parent.mkdir(exist_ok=True)
            self.ruta.write_text(texto)
            a = programa.Ajustes(self.ruta)
            self.assertEqual((a.auto, a.color), (False, [47, 107, 255]))

    def test_recargar_no_cierra_el_programa(self):
        self.pedir("POST", "/salir", {"clave": self.s.clave})
        self.assertIsNotNone(self.s.cierre)
        self.pedir("GET", "/")
        self.assertIsNone(self.s.cierre)


if __name__ == "__main__":
    unittest.main()
