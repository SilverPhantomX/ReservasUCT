import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from requests import Response
from requests.exceptions import ConnectionError, HTTPError, Timeout

from services.catalogo_local import aviso_catalogo_guardado
from services.catalogo_service import CatalogoNoDisponible, CatalogoService


def establecimiento(numero=1, nombre="Salas del centro"):
    return {
        "id_establecimiento": numero, "nombre": nombre, "activo": True, "publicado": True,
        "categoria": {"id_categoria": 2, "nombre": "Salas"},
        "ciudad": "Temuco", "correo": "privado", "telefono": "privado",
        "descripcion": "privado", "logo_url": "https://ejemplo.local/?token=privado",
    }


def denegacion(codigo):
    respuesta = Response()
    respuesta.status_code = codigo
    return HTTPError(response=respuesta)


class CatalogoOfflineTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.catalogo = CatalogoService(self.raiz)

    def test_guarda_y_reabre_catalogo_con_busqueda_local_sin_datos_privados(self):
        local = establecimiento()
        servicio = {"nombre": "Ensayo", "duracion_minutos": 60, "precio": "0.00", "moneda": "CLP",
                    "descripcion": "privado", "id_recurso": 4}
        with patch("services.catalogo_service.obtener_establecimientos", return_value=[local]):
            self.assertIsNone(self.catalogo.consultar_lista("", None, 0, False).actualizado_en)
        with patch("services.catalogo_service.cargar_detalle_establecimiento",
                   return_value=(local, [{"imagen_url": "privado"}], [servicio], {"motivo": "privado"})):
            self.catalogo.consultar_detalle(1)

        reabierto = CatalogoService(self.raiz)
        with patch("services.catalogo_service.obtener_establecimientos") as api:
            lista = reabierto.consultar_lista("CENTRO", 2, 0, True, solo_guardado=True)
            vacia = reabierto.consultar_lista("no existe", None, 0, False, solo_guardado=True)
            api.assert_not_called()
        self.assertEqual([item["nombre"] for item in lista.establecimientos], [local["nombre"]])
        self.assertEqual(lista.categorias, [local["categoria"]])
        self.assertEqual(vacia.establecimientos, [])
        self.assertIsNotNone(vacia.actualizado_en)
        detalle = reabierto.consultar_detalle(1, solo_guardado=True)
        self.assertEqual(detalle.servicios, [{"nombre": "Ensayo", "duracion_minutos": 60,
                                              "precio": "0.00", "moneda": "CLP"}])
        self.assertEqual(detalle.imagenes, [])
        self.assertEqual(detalle.reglas, {})
        self.assertNotIn("privado", (self.raiz / "catalogo_publico.json").read_text())
        self.assertNotIn("no existe", (self.raiz / "catalogo_publico.json").read_text())

    def test_transicion_de_pagina_en_linea_a_guardada_y_reconexion(self):
        pagina = [establecimiento(indice, f"Sala {indice:02}") for indice in range(1, 21)]
        with patch("services.catalogo_service.obtener_establecimientos",
                   side_effect=[pagina, [establecimiento(21, "Sala 21")], Timeout(), []]):
            self.assertTrue(self.catalogo.consultar_lista("", None, 0, False).hay_mas)
            self.assertFalse(self.catalogo.consultar_lista("", None, 20, False).hay_mas)
            caida = self.catalogo.consultar_lista("", None, 20, False)
            self.assertIsNotNone(caida.actualizado_en)
            self.assertEqual(caida.establecimientos[0]["id_establecimiento"], 1)
            siguiente = self.catalogo.consultar_lista("", None, 20, False, solo_guardado=True)
            self.assertEqual(len(siguiente.establecimientos), 1)
            nueva = self.catalogo.consultar_lista("", None, 0, False)
            self.assertIsNone(nueva.actualizado_en)
            self.assertFalse(self.catalogo.hay_guardado())

    def test_distingue_ficha_basica_de_servicios_guardados_y_antiguedad(self):
        self.catalogo.local.guardar_pagina(0, [establecimiento()])
        with patch("services.catalogo_service.cargar_detalle_establecimiento", side_effect=ConnectionError()):
            ficha = self.catalogo.consultar_detalle(1)
        self.assertIsNone(ficha.servicios)
        self.assertIn("vigencia sin verificar", aviso_catalogo_guardado(ficha.actualizado_en))
        path = self.raiz / "catalogo_publico.json"
        datos = json.loads(path.read_text())
        datos["paginas"]["0"]["fecha"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        path.write_text(json.dumps(datos), encoding="utf-8")
        ficha_antigua = self.catalogo.consultar_detalle(1, solo_guardado=True)
        self.assertIn("desactualizados", aviso_catalogo_guardado(ficha_antigua.actualizado_en))

    def test_denegaciones_no_muestran_respaldo_y_descartan_datos(self):
        for codigo in (401, 403, 404):
            with self.subTest(codigo=codigo):
                self.catalogo.local.guardar_pagina(0, [establecimiento()])
                self.catalogo.local.guardar_detalle(establecimiento(), [])
                with patch("services.catalogo_service.cargar_detalle_establecimiento",
                           side_effect=denegacion(codigo)):
                    with self.assertRaises(CatalogoNoDisponible):
                        self.catalogo.consultar_detalle(1)
                self.assertFalse(self.catalogo.hay_guardado())
        self.catalogo.local.guardar_pagina(0, [establecimiento()])
        with patch("services.catalogo_service.obtener_establecimientos", side_effect=denegacion(403)):
            with self.assertRaisesRegex(CatalogoNoDisponible, "no permite"):
                self.catalogo.consultar_lista("", None, 0, True)
        self.assertFalse(self.catalogo.hay_guardado())

    def test_sin_copia_o_json_corrupto_da_estado_recuperable(self):
        with patch("services.catalogo_service.obtener_establecimientos", side_effect=ConnectionError()):
            with self.assertRaisesRegex(CatalogoNoDisponible, "no hay datos guardados"):
                self.catalogo.consultar_lista("", None, 0, True)
        (self.raiz / "catalogo_publico.json").write_text("{", encoding="utf-8")
        with self.assertLogs("services.persistencia_local", level="WARNING"):
            self.assertFalse(self.catalogo.hay_guardado())
            self.catalogo.local.guardar_pagina(0, [establecimiento()])
        self.assertTrue(self.catalogo.hay_guardado())
