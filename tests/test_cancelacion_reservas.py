from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from requests import Response
from requests.exceptions import ConnectionError

from services.mis_reservas_service import cancelar_reserva, listar_mis_reservas, obtener_reserva, separar_reservas
from services.sesion_offline import SesionOffline


RUTA = "/reservas/mis-reservas"
CANCELAR = f"{RUTA}/8/cancelar"


class CancelacionReservasTest(unittest.TestCase):
    def setUp(self):
        carpeta = TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.raiz = Path(carpeta.name)
        self.token = None
        self.sin_red = False
        self.error_cancelacion = None
        self.peticiones = []
        self.reserva = {}
        for doble in (
            patch("services.api_client.requests.request", side_effect=self.servidor),
            patch("services.sesion.guardar_token", lambda token: setattr(self, "token", token)),
            patch("services.sesion.recuperar_token", lambda: self.token),
            patch("services.sesion.eliminar_token", lambda: setattr(self, "token", None)),
        ):
            doble.start()
            self.addCleanup(doble.stop)

    def servidor(self, metodo, url, **opciones):
        from urllib.parse import urlsplit
        ruta = urlsplit(url).path
        self.peticiones.append((metodo, ruta, opciones))
        if self.sin_red:
            raise ConnectionError()
        codigo = 200
        if ruta in {"/auth/login", "/auth/refresh"}:
            cuerpo = {"access_token": "token-prueba", "refresh_token": "renovacion-prueba"}
        elif ruta == "/auth/perfil":
            cuerpo = {"id_usuario": 41, "nombre": "Perfil de prueba"}
        elif ruta == CANCELAR:
            if metodo != "PATCH":
                codigo, cuerpo = 405, {"detail": "Method Not Allowed"}
            elif self.error_cancelacion:
                codigo, detalle = self.error_cancelacion
                cuerpo = {"detail": detalle}
            else:
                self.assertIsInstance(opciones.get("json"), dict)
                self.reserva.update(estado="Cancelada", fecha_cancelacion="2026-12-15T09:00:00Z",
                                    motivo_cancelacion=opciones["json"].get("motivo_cancelacion"))
                cuerpo = self.reserva
        elif ruta == f"{RUTA}/8":
            cuerpo = self.reserva
        elif ruta == f"{RUTA}/resumen":
            cuerpo = {"total": 1, "canceladas": 0}
        elif ruta == RUTA:
            cuerpo = [self.reserva]
        else:
            codigo, cuerpo = 404, {}
        respuesta = Response()
        respuesta.status_code = codigo
        respuesta.encoding = "utf-8"
        respuesta._content = json.dumps(cuerpo, ensure_ascii=False).encode()
        return respuesta

    def iniciar(self, estado):
        inicio = datetime.now(timezone.utc) + timedelta(days=3)
        self.reserva = {
            "id_reserva": 8, "id_establecimiento": 7, "estado": estado,
            "fecha_inicio": inicio.isoformat(), "fecha_termino": (inicio + timedelta(hours=1)).isoformat(),
            "establecimiento": {"id_establecimiento": 7, "nombre": "Sala", "zona_horaria": "America/Santiago"},
            "servicio": {"id_servicio": 10, "nombre": "Ensayo"},
            "recurso": {"id_recurso": 5, "nombre": "Sala 5"},
        }
        sesion = SesionOffline(self.raiz)
        self.assertEqual(sesion.iniciar("cuenta@ejemplo.test", "prueba"), [])
        return sesion

    def test_cancelacion_pendiente_y_confirmada_actualiza_historial_privado(self):
        for estado, motivo in (("Pendiente", None), ("Confirmada", "Motivo privado de prueba")):
            with self.subTest(estado=estado):
                self.sin_red = False
                sesion = self.iniciar(estado)
                self.assertEqual(listar_mis_reservas(sesion)[1][0]["estado"], estado)
                obtener_reserva(sesion, 8)
                sesion.get(f"{RUTA}/resumen")

                errores, cancelada, expirada = cancelar_reserva(sesion, 8, motivo=motivo)
                self.assertEqual((errores, expirada), ([], False))
                self.assertEqual(cancelada["estado"], "Cancelada")
                self.assertEqual(cancelada["motivo_cancelacion"], motivo)
                metodo, ruta, opciones = self.peticiones[-1]
                self.assertEqual((metodo, ruta), ("PATCH", CANCELAR))
                self.assertEqual(opciones["json"], {} if motivo is None else {"motivo_cancelacion": motivo})
                self.assertIn("Authorization", opciones["headers"])

                self.sin_red = True
                sesion = SesionOffline(self.raiz)
                self.assertTrue(sesion.restaurar())
                self.assertTrue(sesion.acceso_local())
                proximas, historial = separar_reservas(listar_mis_reservas(sesion)[1])
                self.assertEqual(proximas, [])
                self.assertEqual(historial[0]["estado"], "Cancelada")
                detalle = obtener_reserva(sesion, 8)[1]
                self.assertEqual(detalle["fecha_cancelacion"], cancelada["fecha_cancelacion"])
                self.assertNotIn("motivo_cancelacion", detalle)
                self.assertEqual(sesion.get(f"{RUTA}/resumen").status_code, 503)

    def test_restricciones_en_espanol_y_405_solo_tecnico_en_el_log(self):
        sesion = self.iniciar("Confirmada")
        for codigo, detalle, esperado in (
            (409, "El establecimiento no permite cancelaciones", "El establecimiento no permite cancelaciones"),
            (409, "Se superó el plazo permitido para cancelar", "Se superó el plazo permitido para cancelar"),
            (405, "Method Not Allowed", "No se pudo cancelar la reserva. Intenta nuevamente."),
        ):
            self.error_cancelacion = codigo, detalle
            with self.assertLogs("turtly.operaciones", level="WARNING") as logs:
                self.assertEqual(cancelar_reserva(sesion, 8), ([esperado], None, False))
            self.assertIn(f"HTTP PATCH area=reservas estado={codigo}", " ".join(logs.output))
            self.assertEqual(self.reserva["estado"], "Confirmada")

    def test_sin_conexion_no_cancela_la_reserva_ni_elimina_solicitudes(self):
        from services.solicitudes_offline import Solicitudes

        sesion = self.iniciar("Pendiente")
        cola = Solicitudes(sesion)
        cola.guardar(7, {"id_servicio": 10, "id_recurso": 5, "cantidad_personas": 1,
                         "fecha_inicio": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()}, {})
        self.sin_red = True
        sesion.restaurar()
        antes = len(self.peticiones)
        self.assertEqual(cancelar_reserva(sesion, 8), (["Conéctate a Internet para cancelar la reserva."], None, False))
        self.assertEqual(len(self.peticiones), antes)
        self.assertEqual(len(cola.listar()), 1)

    def test_invalida_solo_las_fechas_y_el_establecimiento_de_la_cancelacion(self):
        from services.catalogo_service import CatalogoService

        catalogo = CatalogoService(self.raiz)
        fechas = ["2026-12-15", "2026-12-16", "2026-12-17"]
        plan = {"dias": dict.fromkeys(fechas, {"10": {}}), "firma": {}, "servicios": [10], "recursos": {}}
        archivo = catalogo.preparador.archivo(7)
        archivo.actualizar({}, lambda _: plan)
        claves = [json.dumps(["horarios", sitio, 10, fecha, 2, 5]) for sitio in (7, 11) for fecha in fechas]
        recursos = json.dumps(["recursos", 7, 10, 2])
        catalogo.consultas.actualizar({}, lambda _: dict.fromkeys([*claves, recursos], {}))
        reserva = {"id_establecimiento": 7, "establecimiento": {"zona_horaria": "America/Santiago"},
                   "fecha_inicio": "2026-12-16T02:30:00Z", "fecha_termino": "2026-12-16T03:30:00Z"}
        with patch.object(catalogo.preparador, "reanudar"):
            catalogo.invalidar_disponibilidad_cancelada(reserva)
        self.assertEqual(set(catalogo.consultas.leer({})), {*claves[2:], recursos})
        self.assertEqual(set(archivo.leer({})["dias"]), {fechas[2]})
        self.assertTrue(archivo.leer({})["pendiente"])

    def test_descarga_anterior_a_la_cancelacion_no_repone_disponibilidad_invalida(self):
        from services.catalogo_service import CatalogoService, FichaCatalogo

        catalogo = CatalogoService(self.raiz)
        establecimiento = {"id_establecimiento": 7, "zona_horaria": "UTC", "nombre": "Sala",
                           "activo": True, "publicado": True}
        ficha = FichaCatalogo(establecimiento, [{"id_servicio": 10}], [],
                             {"modo_asignacion": "automatica", "anticipacion_maxima_dias": 0})
        catalogo.local.guardar_detalle(establecimiento, ficha.servicios, ficha.reglas)
        instante = datetime(2026, 12, 16, 1, tzinfo=timezone.utc)
        reserva = {"id_establecimiento": 7, "establecimiento": establecimiento,
                   "fecha_inicio": "2026-12-16T02:00:00Z", "fecha_termino": "2026-12-16T03:00:00Z"}
        def cancelar_mientras_se_consulta(*_):
            catalogo.invalidar_disponibilidad_cancelada(reserva)
            return [], {"modo_asignacion": "automatica", "cantidad_personas": 1, "horarios": []}

        with (
            patch.object(catalogo.preparador, "reanudar"),
            patch("services.preparacion_offline.ahora", return_value=instante),
            patch("services.preparacion_offline.obtener_disponibilidad", side_effect=cancelar_mientras_se_consulta),
            patch("services.catalogo_service.obtener_disponibilidad", side_effect=cancelar_mientras_se_consulta),
        ):
            self.assertFalse(catalogo.preparador.preparar(ficha))
            catalogo.disponibilidad(7, 10, "2026-12-16", 1, None)
        self.assertEqual(catalogo.preparador.leer(7)["dias"], {})
        self.assertEqual(catalogo.consultas.leer({}), {})

    def test_detalle_y_vistas_reciben_la_confirmacion_del_backend(self):
        from kivy.app import App
        from main import MiApp
        from services.logging_seguro import cerrar_logging

        self.addCleanup(setattr, App, "_running_app", App.get_running_app())
        sesion = self.iniciar("Pendiente")
        app = MiApp()
        app._user_data_dir = str(self.raiz)
        app.root = app.build()
        app.sesion = sesion
        self.addCleanup(cerrar_logging)
        detalle = app.sm.get_screen("detalle_reserva")
        lista = app.sm.get_screen("reservas")
        calendario = app.sm.get_screen("calendario")
        lista.reservas = [dict(self.reserva)]
        detalle.reserva = dict(self.reserva)
        app.sm.current = "detalle_reserva"
        with (
            patch("views.detalle_reserva.ejecutar_con_carga", side_effect=lambda tarea, terminar, *_: terminar(tarea())),
            patch("views.detalle_reserva.mostrar_dialogo"),
            patch.object(lista, "cargar"),
            patch.object(calendario, "actualizar_reserva_cancelada", wraps=calendario.actualizar_reserva_cancelada) as refrescar,
        ):
            detalle.cancelar()
        self.assertEqual(detalle.reserva["estado"], "Cancelada")
        self.assertEqual(detalle.reserva["fecha_cancelacion"], self.reserva["fecha_cancelacion"])
        self.assertEqual(lista.proximas, [])
        self.assertEqual(lista.historial[0]["estado"], "Cancelada")
        self.assertEqual(app.sm.current, "reservas")
        refrescar.assert_called_once_with(self.reserva)
