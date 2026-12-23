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
import novedades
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


class Novedades(unittest.TestCase):
    def respuesta(self, **d):
        return json.dumps({"tag_name": "v9.0.0", "html_url": novedades.PAGINA + "tag/v9.0.0", **d}).encode()

    def test_avisa_solo_si_es_mas_nueva(self):
        self.assertEqual(novedades.leer_respuesta(self.respuesta()),
                         {"version": "9.0.0", "pagina": novedades.PAGINA + "tag/v9.0.0"})
        for tag in (novedades.VERSION, "v0.1.0", "1.0", "latest", 5, "v1.2.3-beta"):
            self.assertIsNone(novedades.leer_respuesta(self.respuesta(tag_name=tag)), tag)
        self.assertIsNone(novedades.leer_respuesta(self.respuesta(prerelease=True)))
        self.assertIsNone(novedades.leer_respuesta(self.respuesta(draft=True)))
        for malo in (b"", b"[]", b"{", b'"x"'):
            self.assertIsNone(novedades.leer_respuesta(malo))

    def test_nunca_abre_otra_pagina(self):
        for url in ("https://malo.example/x", "javascript:alert(1)", novedades.PAGINA + "tag/v9.0.0/../../../otro",
                    "https://github.com/otro/repo/releases/tag/v9.0.0", None):
            self.assertEqual(novedades.leer_respuesta(self.respuesta(html_url=url))["pagina"], novedades.PAGINA + "latest")

    def test_sin_internet_no_avisa(self):
        def falla(*a, **k):
            raise OSError("sin red")
        self.assertIsNone(novedades.consultar(falla))

    def test_consulta_github_por_https_sin_datos_personales(self):
        pedidos = []

        class Respuesta:
            def __enter__(s):
                return s

            def __exit__(s, *a):
                pass

            def read(s, n):
                return self.respuesta()

        def abrir(pedido, timeout):
            pedidos.append(pedido)
            return Respuesta()

        self.assertEqual(novedades.consultar(abrir)["version"], "9.0.0")
        self.assertTrue(pedidos[0].full_url.startswith("https://api.github.com/"))
        self.assertEqual(pedidos[0].get_header("User-agent"), "ControlPS4PC")


class Driver(unittest.TestCase):
    def test_serie_valida(self):
        self.assertEqual(windows.serie_valida("90895F5AE7B6"), "90895f5ae7b6")
        self.assertEqual(windows.serie_valida("90:89:5f:5a:e7:b6"), "90895f5ae7b6")
        for mala in ("", "000000000000", "ffffffffffff", "1234", "no es una serie"):
            self.assertEqual(windows.serie_valida(mala), "")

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

    def __init__(self, ruta, exclusivo):
        self.ruta, self.exclusivo, self.abierto, self.desconectado, self.escrito = ruta, exclusivo, True, False, []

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


def color_bt(rgb):
    return formato.salida_usb_a_bt(formato.ordenes(color=rgb))


class PruebaMotor(unittest.TestCase):
    def setUp(self):
        self.controles, self.virtuales, self.presentes = [], [], ["bt-1"]
        prueba = self

        class Bluetooth:
            @staticmethod
            def rutas():
                return list(prueba.presentes)

            def __new__(cls, ruta, exclusivo=False):
                if ruta not in prueba.presentes:
                    raise OSError("no está")
                prueba.controles.append(ControlFalso(ruta, exclusivo))
                return prueba.controles[-1]

        def virtual():
            self.virtuales.append(VirtualFalso())
            return self.virtuales[-1]

        self.series = {}  # ruta -> número de serie; sin él, se reconoce por la ruta
        for nombre, valor in (("ControlBluetooth", Bluetooth), ("serie", lambda ruta: self.series.get(ruta, "")), ("ControlVirtual", virtual), ("Turno", TurnoFalso),
                              ("procesos", set), ("hay_cable", lambda: False), ("bluetooth_atascado", lambda: True)):
            p = mock.patch.object(windows, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        self.perfiles = {}
        self.m = motor.Motor(lambda id_: self.perfiles.get(id_, dict(motor.PERFIL_NORMAL)))
        self.m.auto = False  # cada prueba decide cuándo se enciende el modo juego
        self.addCleanup(self.m.terminar)

    def ranura(self, n=1):
        return next((r for r in self.m.ranuras.values() if r.numero == n), None)

    def control(self, n=1):
        r = self.ranura(n)
        return r and r.control

    def jugar(self):
        self.m.activar(True)
        self.m.iniciar()
        self.assertTrue(esperar(lambda: self.virtuales and self.virtuales[0].enviados and self.control()))

    def test_sin_activar_no_crea_control_virtual(self):
        self.m.iniciar()
        self.assertTrue(esperar(lambda: self.m.estado()["controles"] and self.m.estado()["controles"][0]["entrada"]))
        self.assertEqual(self.virtuales, [])
        self.assertFalse(self.controles[0].exclusivo)

    def test_activar_toma_el_control_en_exclusiva_y_copia_las_entradas(self):
        self.jugar()
        self.assertTrue(self.control().exclusivo)
        self.assertTrue(esperar(lambda: formato.entrada_bt_a_usb(informe_bt()) in self.virtuales[0].enviados))
        self.assertTrue(esperar(lambda: self.m.estado()["jugando"]))

    def test_al_perder_el_control_suelta_todo_y_vuelve_a_buscar(self):
        self.jugar()
        self.presentes = []
        self.control().desconectado = True
        self.assertTrue(esperar(lambda: self.virtuales[0].enviados[-1] == formato.NEUTRO))
        self.assertTrue(self.m.estado()["jugando"])
        self.presentes = ["bt-1"]
        self.assertTrue(esperar(lambda: self.control() and self.virtuales[0].enviados[-1] != formato.NEUTRO))
        self.assertEqual(len(self.virtuales), 1)

    def test_quita_el_virtual_si_el_control_no_vuelve_y_lo_crea_si_regresa(self):
        with mock.patch.object(motor, "AUSENCIA", 0.4):
            self.jugar()
            self.presentes = []
            self.control().desconectado = True
            self.assertTrue(esperar(lambda: self.virtuales[0].cerrado and not self.m.ranuras))
            self.assertFalse(self.m.estado()["jugando"])
            self.presentes = ["bt-1"]
            self.assertTrue(esperar(lambda: len(self.virtuales) == 2 and self.virtuales[1].enviados and self.control()))
            self.assertTrue(esperar(lambda: self.m.estado()["jugando"]))

    def test_quita_el_virtual_aunque_windows_siga_mostrando_el_control(self):
        with mock.patch.object(motor, "AUSENCIA", 0.4):
            self.jugar()
            with mock.patch.object(ControlFalso, "modo_completo", lambda _: False):
                self.control().desconectado = True
                self.assertTrue(esperar(lambda: self.virtuales[0].cerrado))
                self.assertFalse(self.m.estado()["jugando"])
            # Sin desaparecer de Windows, vuelve a responder.
            self.assertTrue(esperar(lambda: len(self.virtuales) == 2 and self.virtuales[1].enviados))

    def test_si_no_responde_espera_cada_vez_mas(self):
        with mock.patch.object(ControlFalso, "modo_completo", lambda _: False):
            self.m.iniciar()
            time.sleep(2)
            # Con espera fija de 0,15 s serían unos 13 intentos.
            self.assertTrue(2 <= len(self.controles) <= 5, len(self.controles))
            self.presentes = []
            self.assertTrue(esperar(lambda: not self.m.ranuras))
        self.presentes = ["bt-1"]
        self.assertTrue(esperar(self.control, 1))

    def test_si_abre_pero_falla_al_leer_tambien_espera(self):
        with mock.patch.object(ControlFalso, "leer", mock.Mock(side_effect=OSError)):
            self.m.iniciar()
            time.sleep(2)
            self.assertTrue(2 <= len(self.controles) <= 5, len(self.controles))

    def test_la_espera_tiene_tope_y_se_borra_al_volver(self):
        self.addCleanup(self.m.iniciar)  # la limpieza cierra el motor: debe haber arrancado
        r = motor.Ranura(self.m, "bt-1", 1)
        for _ in range(20):
            r._tropiezo()
        self.assertEqual(r.pausa, motor.PAUSA_MAX)
        self.assertFalse(r._abrir())
        self.assertEqual(self.controles, [])
        r.volvio()
        self.assertTrue(r._abrir())
        r._soltar()

    def test_cada_control_tiene_su_control_para_el_juego(self):
        self.presentes = ["bt-1", "bt-2"]
        self.jugar()
        self.assertTrue(esperar(lambda: len(self.virtuales) == 2 and all(v.enviados for v in self.virtuales)))
        e = self.m.estado()
        self.assertEqual([c["numero"] for c in e["controles"]], [1, 2])
        self.assertTrue(e["jugando"] and all(c["jugando"] for c in e["controles"]))
        self.assertNotEqual(e["controles"][0]["id"], e["controles"][1]["id"])

    def test_si_queda_un_solo_control_es_el_1(self):
        self.presentes = ["bt-1", "bt-2"]
        self.m.iniciar()
        self.assertTrue(esperar(lambda: self.control(2)))
        self.presentes = ["bt-2"]
        self.ranura(1).control.desconectado = True
        self.assertTrue(esperar(lambda: [c["numero"] for c in self.m.estado()["controles"]] == [1]))
        self.assertEqual(self.control(1).ruta, "bt-2")
        self.presentes = ["bt-1", "bt-2"]
        self.assertTrue(esperar(lambda: self.control(2) and self.control(2).ruta == "bt-1"))
        self.assertEqual(self.control(1).ruta, "bt-2")

    def test_un_control_emparejado_otra_vez_es_el_1_aunque_se_espere_al_anterior(self):
        self.jugar()
        self.presentes = ["bt-nuevo"]
        self.control().desconectado = True
        self.assertTrue(esperar(lambda: self.control(1) and self.control(1).ruta == "bt-nuevo"))
        self.assertEqual(self.ranura(2).ruta, "bt-1")
        self.assertIsNone(self.control(2))

    def test_reconoce_por_la_serie_un_control_emparejado_otra_vez(self):
        self.series = {"bt-1": "90895f5ae7b6", "bt-nuevo": "90895f5ae7b6"}
        self.perfiles[motor.identidad("90895f5ae7b6")] = {"nombre": "Rojo", "color": [255, 0, 0], "vibracion": 100}
        self.jugar()
        id_ = self.ranura().id
        self.presentes = ["bt-nuevo"]
        self.control().desconectado = True
        self.assertTrue(esperar(lambda: self.control() and self.control().ruta == "bt-nuevo"))
        controles = self.m.estado()["controles"]
        self.assertEqual([(c["id"], c["numero"], c["perfil"]) for c in controles], [(id_, 1, "Rojo")])
        self.assertEqual(len(self.virtuales), 1)
        self.assertFalse(self.virtuales[0].cerrado)
        enviados = len(self.virtuales[0].enviados)
        self.assertTrue(esperar(lambda: len(self.virtuales[0].enviados) > enviados + 5))

    def test_dos_controles_con_la_misma_serie_no_se_mezclan(self):
        self.series = {"bt-1": "90895f5ae7b6", "bt-2": "90895f5ae7b6"}
        self.presentes = ["bt-1", "bt-2"]
        self.jugar()
        self.assertTrue(esperar(lambda: self.control(1) and self.control(2)))
        self.assertNotEqual(self.ranura(1).id, self.ranura(2).id)

    def test_un_corte_corto_no_cambia_los_numeros(self):
        self.presentes = ["bt-1", "bt-2"]
        self.jugar()
        self.assertTrue(esperar(lambda: self.control(1) and self.control(2)))
        self.presentes = ["bt-2"]
        self.control(1).desconectado = True
        self.assertTrue(esperar(lambda: self.ranura(1).ruta == "bt-2"))
        self.presentes = ["bt-1", "bt-2"]
        self.assertTrue(esperar(lambda: self.control(1) and self.control(1).ruta == "bt-1"
                                and self.control(2) and self.control(2).ruta == "bt-2"))

    def test_se_activa_solo_apenas_ve_un_control(self):
        self.presentes, self.m.auto = [], True
        self.m.iniciar()
        time.sleep(0.3)
        self.assertFalse(self.m.quiere)
        self.assertEqual(self.virtuales, [])
        self.presentes = ["bt-1"]
        self.assertTrue(esperar(lambda: self.virtuales and self.virtuales[0].enviados and self.control().exclusivo))
        self.assertTrue(esperar(lambda: self.m.estado()["jugando"]))

    def test_ya_conectado_al_abrir_el_programa_se_activa_solo(self):
        self.m.auto = True
        self.m.iniciar()
        self.assertTrue(esperar(lambda: self.virtuales and self.virtuales[0].enviados))

    def test_tras_un_fallo_no_insiste_sin_parar_y_reintenta_al_pedirlo(self):
        intentos = []

        def sin_driver():
            intentos.append(1)
            raise OSError("sin ViGEmBus")

        with mock.patch.object(windows, "ControlVirtual", sin_driver):
            self.m.auto = True
            self.m.iniciar()
            self.assertTrue(esperar(lambda: self.m.error))
            time.sleep(0.8)
            self.assertEqual(len(intentos), 1)
            self.assertFalse(self.m.quiere)
        self.m.activar(True)  # botón Reintentar
        self.assertTrue(esperar(lambda: self.virtuales and self.virtuales[0].enviados))
        self.assertEqual(self.m.error, "")

    def test_tras_un_fallo_reintenta_al_conectar_otro_control(self):
        with mock.patch.object(windows, "ControlVirtual", mock.Mock(side_effect=OSError)):
            self.m.auto = True
            self.m.iniciar()
            self.assertTrue(esperar(lambda: self.m.error))
        self.presentes = ["bt-1", "bt-2"]
        self.assertTrue(esperar(lambda: len(self.virtuales) == 2))

    def test_lleva_la_vibracion_y_la_luz_del_juego_con_la_fuerza_del_perfil(self):
        self.jugar()
        self.perfiles[self.ranura().id] = {**motor.PERFIL_NORMAL, "vibracion": 50}
        self.m.recargar_perfiles()
        pedido = bytes([5, 3, 0, 0, 200, 100, 1, 2, 3, 0, 0])
        self.virtuales[0].pedidos.append(pedido)
        esperado = formato.salida_usb_a_bt(bytes([5, 3, 0, 0, 100, 50, 1, 2, 3, 0, 0]))
        self.assertTrue(esperar(lambda: esperado in self.control().escrito))
        self.assertEqual(self.m.estado()["controles"][0]["color"], [1, 2, 3])

    def test_el_perfil_pone_la_luz_del_control(self):
        self.m.iniciar()
        self.assertTrue(esperar(self.control))
        self.assertIn(color_bt(motor.PERFIL_NORMAL["color"]), self.control().escrito)
        self.perfiles[self.ranura().id] = {"nombre": "Rojo", "color": [255, 0, 0], "vibracion": 100}
        self.m.recargar_perfiles()
        self.assertTrue(esperar(lambda: color_bt([255, 0, 0]) in self.control().escrito))
        self.assertEqual(self.m.estado()["controles"][0]["perfil"], "Rojo")

    def test_desactivar_quita_el_virtual_y_comparte_el_control(self):
        self.jugar()
        self.m.activar(False)
        self.assertTrue(esperar(lambda: self.virtuales[0].cerrado and self.control() and not self.control().exclusivo))
        self.assertFalse(self.m.estado()["jugando"])

    def test_la_prueba_de_vibracion_se_apaga_sola(self):
        self.m.iniciar()
        esperar(self.control)
        self.m.vibrar(self.ranura().id, True)
        apagar = formato.salida_usb_a_bt(formato.ordenes(vibracion=(0, 0)))
        self.assertTrue(esperar(lambda: self.controles[0].escrito[-1:] == [apagar]))

    def test_el_color_llega_al_control_en_orden(self):
        self.m.iniciar()
        esperar(self.control)
        colores = [(n, 0, 255 - n) for n in range(0, 250, 10)]
        for color in colores:
            self.m.pintar(self.ranura().id, color)
        informes = [color_bt(x) for x in colores]
        self.assertTrue(esperar(lambda: self.controles[0].escrito[-1:] == informes[-1:]))
        self.assertEqual(self.controles[0].escrito[-len(informes):], informes)

    def test_avisa_si_windows_no_arranco_el_bluetooth(self):
        self.m.iniciar()
        self.assertTrue(esperar(lambda: self.m.estado()["atascado"]))

    def test_terminar_cierra_todo(self):
        self.presentes = ["bt-1", "bt-2"]
        self.jugar()
        self.assertTrue(esperar(lambda: len(self.virtuales) == 2))
        self.m.terminar()
        self.assertTrue(all(v.cerrado for v in self.virtuales))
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

    def orden(self, ruta, valor):
        return self.pedir("POST", ruta, {"clave": self.s.clave, "valor": valor}).status

    def test_valores_invalidos(self):
        uno = demo.MotorFalso.IDS[0]
        for ruta, valor in (("/auto", True), ("/activar", True), ("/color", {"control": uno, "color": [1, 2, 300]}),
                            ("/color", {"control": uno, "color": [True, 1, 1]}), ("/color", [1, 2, 3]),
                            ("/vibrar", {"control": "../x", "fuerte": True}), ("/otra", True),
                            ("/perfil/crear", {"control": uno, "nombre": ""}),
                            ("/perfil/crear", {"control": uno, "nombre": "a" * 25}),
                            ("/perfil/crear", {"control": uno, "nombre": "uno\ndos"}),
                            ("/perfil/cambiar", {"nombre": "Principal", "vibracion": 70}),
                            ("/perfil/cambiar", {"nombre": "Principal", "vibracion": True}),
                            ("/perfil/borrar", 5)):
            self.assertEqual(self.orden(ruta, valor), 400, (ruta, valor))

    def test_ordenes_y_ajustes_guardados(self):
        uno = demo.MotorFalso.IDS[0]
        for ruta, valor in (("/reintentar", None), ("/vibrar", {"control": uno, "fuerte": False}),
                            ("/color", {"control": uno, "color": [9, 9, 9]})):
            self.assertEqual(self.orden(ruta, valor), 204)
        self.assertEqual(self.motor.pedidos, [("activar", True), ("vibrar", uno, False), ("color", uno, [9, 9, 9])])
        self.assertEqual(programa.Ajustes(self.ruta).perfil_de(uno), motor.PERFIL_NORMAL)

    def test_perfiles(self):
        uno, dos = demo.MotorFalso.IDS
        self.assertEqual(self.orden("/perfil/cambiar", {"nombre": "Principal", "color": [1, 2, 3]}), 204)
        self.assertEqual(self.orden("/perfil/crear", {"control": uno, "nombre": "Ñandú suave"}), 204)
        self.assertEqual(self.orden("/perfil/crear", {"control": dos, "nombre": "Ñandú suave"}), 409)
        self.assertEqual(self.orden("/perfil/cambiar", {"nombre": "Ñandú suave", "vibracion": 50}), 204)
        self.assertEqual(self.orden("/perfil/usar", {"control": dos, "nombre": "No existe"}), 409)
        self.assertIn(("perfiles",), self.motor.pedidos)
        a = programa.Ajustes(self.ruta)
        self.assertEqual(a.perfil_de(uno), {"nombre": "Ñandú suave", "color": [1, 2, 3], "vibracion": 50})
        self.assertEqual(a.perfil_de(dos)["nombre"], "Principal")
        self.assertEqual(self.orden("/perfil/borrar", "Ñandú suave"), 204)
        self.assertEqual(self.orden("/perfil/borrar", "Principal"), 409)  # siempre queda uno
        self.assertEqual(programa.Ajustes(self.ruta).perfil_de(uno)["nombre"], "Principal")

    def test_no_pasa_del_maximo_de_perfiles(self):
        uno = demo.MotorFalso.IDS[0]
        for n in range(programa.MAX_PERFILES - 1):
            self.assertEqual(self.orden("/perfil/crear", {"control": uno, "nombre": f"P{n}"}), 204)
        self.assertEqual(self.orden("/perfil/crear", {"control": uno, "nombre": "Uno más"}), 409)

    def test_el_estado_lleva_los_perfiles(self):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=3)
        self.addCleanup(c.close)
        c.request("GET", f"/estado?clave={self.s.clave}")
        r = c.getresponse()
        linea = r.fp.readline()
        e = json.loads(linea.removeprefix(b"data: "))
        self.assertEqual(e["perfiles"], [motor.PERFIL_NORMAL])
        self.assertEqual(e["controles"][0]["perfil"], "Principal")

    def test_ajustes_danados(self):
        for texto in ("{", "[]", '{"color": "rojo", "auto": 1}', '{"perfiles": [{"nombre": 3}], "asignados": []}',
                      '{"perfiles": "x", "asignados": {"zz": "Principal"}}'):
            self.ruta.parent.mkdir(exist_ok=True)
            self.ruta.write_text(texto)
            a = programa.Ajustes(self.ruta)
            self.assertEqual((a.lista(), a.asignados), ([motor.PERFIL_NORMAL], {}))

    def test_conserva_el_color_de_la_version_anterior(self):
        self.ruta.parent.mkdir(exist_ok=True)
        self.ruta.write_text('{"auto": true, "color": [10, 20, 30]}')
        a = programa.Ajustes(self.ruta)
        self.assertEqual(a.lista()[0]["color"], [10, 20, 30])

    def test_cerrar_la_ventana_no_detiene_el_programa(self):
        avisos = []
        self.s.al_ocultar = lambda: avisos.append(1)
        self.assertEqual(self.orden("/oculta", None), 204)
        self.assertEqual(avisos, [1])
        time.sleep(0.3)
        self.assertEqual(self.pedir("GET", "/").status, 200)

    def test_actualizar_abre_solo_la_pagina_que_decide_el_programa(self):
        self.s.novedades = novedades.Novedades()
        with mock.patch.object(servidor.webbrowser, "open") as abrir:
            self.assertEqual(self.orden("/actualizar", "https://malo.example"), 409)  # no hay versión nueva
            self.s.novedades.nueva = {"version": "9.0.0", "pagina": novedades.PAGINA + "latest"}
            self.assertEqual(self.orden("/actualizar", "https://malo.example"), 204)
        abrir.assert_called_once_with(novedades.PAGINA + "latest")

    def test_salir_detiene_el_programa(self):
        with mock.patch.object(self.s, "shutdown") as parar:
            self.assertEqual(self.orden("/salir", None), 204)
            self.assertTrue(esperar(lambda: parar.called))

if __name__ == "__main__":
    unittest.main()
