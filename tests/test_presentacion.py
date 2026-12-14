import unittest

from services.fechas import mostrar_fecha, mostrar_fecha_hora
from views.area_android import caja_visible
from views.portada import url_portada


class PresentacionTest(unittest.TestCase):
    def test_horario_local_en_verano_e_invierno(self):
        ejemplos = (
            ("2026-12-22T17:00:00Z", "America/Santiago", "22/12/2026 14:00"),
            ("2026-07-22T18:00:00Z", "America/Santiago", "22/07/2026 14:00"),
            ("2026-12-22T14:00:00-03:00", "America/Santiago", "22/12/2026 14:00"),
            ("2026-12-22T16:00:00Z", "Asia/Tokyo", "23/12/2026 01:00"),
        )
        for fecha, zona, esperado in ejemplos:
            with self.subTest(fecha=fecha, zona=zona):
                self.assertEqual(mostrar_fecha_hora(fecha, zona), esperado)

    def test_fechas_sin_zona_o_invalidas(self):
        self.assertEqual(mostrar_fecha_hora("2026-12-22T14:00:12", "Asia/Tokyo"), "22/12/2026 14:00")
        self.assertEqual(mostrar_fecha_hora("2026-12-22T14:00:00+02:00", "Zona/Desconocida"), "22/12/2026 14:00")
        self.assertEqual(mostrar_fecha_hora("inválida"), "—")
        self.assertEqual(mostrar_fecha("2026-12-22"), "22/12/2026")

    def test_area_segura_con_barras_recorte_y_teclado(self):
        self.assertEqual(caja_visible((0, 0, 1000, 500), (40, 0, 980, 480), (1000, 500)), (40, 20, 940, 480))
        self.assertEqual(caja_visible((0, 0, 400, 800), (0, 30, 400, 460), (400, 800)), (0, 340, 400, 430))
        self.assertEqual(caja_visible((0, 30, 400, 430), (0, 30, 400, 460), (400, 430)), (0, 0, 400, 430))

    def test_portada_activa_y_url_valida(self):
        portada = "https://example.test/portada.jpg"
        incorrectas = [
            {"es_portada": True, "activo": False, "imagen_url": portada},
            {"es_portada": False, "activo": True, "imagen_url": portada},
            {"es_portada": True, "activo": True, "imagen_url": "https://["},
        ]
        self.assertIsNone(url_portada(incorrectas))
        self.assertEqual(url_portada(incorrectas + [{"es_portada": True, "activo": True, "imagen_url": portada}]), portada)
        self.assertEqual(url_portada([{"es_portada": True, "imagen_url": portada}]), portada)
