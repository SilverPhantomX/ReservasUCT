import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from services.analytics_service import AnaliticaLocal, NOMBRE_EVENTOS
from services.persistencia_local import ArchivoJSON


class AnaliticaLocalTest(unittest.TestCase):
    def setUp(self):
        temporal = TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.datos = self.raiz / "perfil"
        self.proyecto = self.raiz / "proyecto"

    def nueva(self, plataforma):
        with patch("services.analytics_service.platform", plataforma):
            analitica = AnaliticaLocal(self.datos, "usuario", proyecto=self.proyecto)
        self.addCleanup(analitica.cerrar)
        return analitica

    def test_windows_escribe_automaticamente_y_conserva_exposicion_intento_y_resultado(self):
        servicio = self.nueva("win")
        principal = self.datos / NOMBRE_EVENTOS
        copia = self.proyecto / "data" / NOMBRE_EVENTOS
        servicio.registrar("modo_offline_activado")
        self.assertFalse(principal.exists())
        self.assertFalse(copia.exists())

        servicio.iniciar_sesion()
        primeros = servicio.consultar_eventos()
        self.assertEqual([e["evento"] for e in primeros], ["sesion_iniciada"])
        self.assertEqual(copia.read_bytes(), principal.read_bytes())
        servicio.registrar_variante("A")
        servicio.registrar_variante("B")
        servicio.registrar("modo_offline_activado")
        intento = servicio.iniciar_intento()
        servicio.terminar_intento(intento, "confirmado")
        servicio.terminar_intento(intento, "confirmado")
        anteriores = servicio.consultar_eventos()
        self.assertEqual(copia.read_bytes(), principal.read_bytes())
        self.assertEqual(len(anteriores), 5)
        self.assertEqual(anteriores[1]["evento"], "variante_mostrada")
        self.assertEqual(anteriores[1]["variante"], "A")
        self.assertEqual(anteriores[-2]["intento_id"], anteriores[-1]["intento_id"])
        self.assertEqual(anteriores[-1]["evento"], "reserva_creada")
        servicio.cerrar()

        nuevo = self.nueva("win")
        nuevo.iniciar_sesion()
        self.assertEqual(nuevo.consultar_eventos()[:-1], anteriores)
        self.assertEqual(copia.read_bytes(), principal.read_bytes())

    def test_windows_escritores_concurrentes_conservan_eventos_y_la_copia(self):
        servicios = [self.nueva("win"), self.nueva("win")]
        for servicio in servicios:
            servicio.iniciar_sesion()
        with ThreadPoolExecutor(max_workers=4) as origen:
            list(origen.map(lambda i: servicios[i % 2].registrar("modo_offline_activado"), range(30)))
        for servicio in servicios:
            servicio.cerrar()
        eventos = servicios[0].consultar_eventos()
        self.assertEqual(len(eventos), 32)
        self.assertEqual(sum(e["evento"] == "modo_offline_activado" for e in eventos), 30)
        self.assertEqual(servicios[0].archivo.ruta.read_bytes(), servicios[0].copia_windows.ruta.read_bytes())

    def test_fallo_de_la_copia_windows_conserva_el_principal_y_se_repone(self):
        servicio = self.nueva("win")
        servicio.iniciar_sesion()
        anteriores = servicio.consultar_eventos()
        reemplazar = os.replace

        def fallar_copia(temporal, destino):
            if Path(destino) == servicio.copia_windows.ruta:
                raise OSError("Disco no disponible")
            reemplazar(temporal, destino)

        with patch("services.persistencia_local.os.replace", side_effect=fallar_copia):
            with self.assertLogs("services.persistencia_local", level="WARNING"):
                servicio.registrar("modo_offline_activado")
                self.assertEqual(len(servicio.consultar_eventos()), 2)
        self.assertEqual(json.loads(servicio.copia_windows.ruta.read_text(encoding="utf-8")), anteriores)
        servicio.registrar_variante("A")
        self.assertEqual(len(servicio.consultar_eventos()), 3)
        self.assertEqual(servicio.archivo.ruta.read_bytes(), servicio.copia_windows.ruta.read_bytes())

    def test_android_migra_sin_duplicar_ni_perder_repeticiones_y_usa_almacenamiento_privado(self):
        antiguo = self.nueva("win")
        antiguo.iniciar_sesion()
        antiguo.registrar("modo_offline_activado")
        inicio, repetido = antiguo.consultar_eventos()
        antiguo.cerrar()
        previo = [inicio, repetido, repetido, dict(repetido, correo="dato-privado")]
        ArchivoJSON(self.datos, NOMBRE_EVENTOS).actualizar([], lambda _: previo)
        principal = ArchivoJSON(self.datos / "data", NOMBRE_EVENTOS)
        principal.actualizar([], lambda _: [inicio, repetido])

        migrado = self.nueva("android")
        migrado.iniciar_sesion()
        eventos = migrado.consultar_eventos()
        self.assertEqual(migrado.archivo.ruta, principal.ruta)
        self.assertEqual(eventos[:-1], previo[:3])
        self.assertNotIn("dato-privado", principal.ruta.read_text(encoding="utf-8"))
        self.assertIsNone(migrado.copia_windows)
        migrado.cerrar()

        reinicio = self.nueva("android")
        reinicio.iniciar_sesion()
        self.assertEqual(reinicio.consultar_eventos()[:-1], eventos)

    def test_android_recupera_json_corrupto_en_la_primera_escritura(self):
        servicio = self.nueva("android")
        ruta = servicio.archivo.ruta
        ruta.parent.mkdir(parents=True)
        ruta.write_bytes(b"{JSON truncado")
        with self.assertLogs("services.persistencia_local", level="WARNING"):
            servicio.iniciar_sesion()
            self.assertEqual(len(servicio.consultar_eventos()), 1)
        self.assertEqual(json.loads(ruta.read_text(encoding="utf-8"))[0]["evento"], "sesion_iniciada")

    def test_conserva_eventos_de_solicitudes_y_sincronizacion_offline(self):
        servicio = self.nueva("win")
        nombres = ["solicitud_offline_creada", "sincronizacion_iniciada", "sincronizacion_exitosa",
                   "sincronizacion_fallida", "conflicto_sincronizacion"]
        servicio.iniciar_sesion()
        for nombre in nombres:
            servicio.registrar(nombre)
        self.assertEqual([e["evento"] for e in servicio.consultar_eventos()][1:], nombres)
