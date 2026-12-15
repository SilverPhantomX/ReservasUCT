import json
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from requests import Response
from requests.exceptions import ConnectionError, ReadTimeout, SSLError

from services.archivo_privado import ArchivoPrivado
from services.sesion_offline import SesionOffline, ahora


def respuesta(codigo, datos):
    salida = Response()
    salida.status_code = codigo
    salida._content = json.dumps(datos).encode()
    return salida


class OfflineTest(unittest.TestCase):
    def setUp(self):
        carpeta = TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.raiz = Path(carpeta.name)
        self.token = None
        mocks = (
            patch("services.sesion.guardar_token", lambda token: setattr(self, "token", token)),
            patch("services.sesion.recuperar_token", lambda: self.token),
            patch("services.sesion.eliminar_token", lambda: setattr(self, "token", None)),
            patch("services.api_client.APIClient._enviar", side_effect=self.servidor),
        )
        for mock in mocks:
            mock.start()
            self.addCleanup(mock.stop)
        self.error = None
        self.revocada = False
        self.sesion = self.nueva()
        self.assertEqual(self.sesion.iniciar("cuenta@ejemplo.test", "prueba"), [])

    def nueva(self):
        return SesionOffline(self.raiz, admin=False)

    def servidor(self, metodo, ruta, **kwargs):
        if self.error:
            raise self.error
        if ruta == "/auth/refresh" and self.revocada:
            return respuesta(401, {})
        if ruta in {"/auth/login", "/auth/refresh"}:
            return respuesta(200, {"access_token": "access-ejemplo", "refresh_token": "refresh-ejemplo"})
        if ruta == "/auth/perfil":
            return respuesta(200, {"nombre": "Nombre protegido", "id_usuario": 41})
        if ruta == "/auth/logout":
            return respuesta(204, {})
        return respuesta(200, [])

    def test_reinicio_offline_y_revocacion(self):
        contenido = (self.raiz / "acceso_local.json").read_text(encoding="utf-8")
        self.assertNotIn("Nombre protegido", contenido)
        self.assertNotIn("refresh-ejemplo", contenido)
        self.error = ConnectionError()
        sesion = self.nueva()
        self.assertTrue(sesion.restaurar())
        self.assertTrue(sesion.acceso_local())
        self.assertFalse(sesion.esta_activa())
        self.assertIsNone(sesion.post("/operacion"))
        self.error, self.revocada = None, True
        self.assertTrue(sesion.restaurar())
        self.assertFalse(sesion.acceso_local())
        self.assertIsNone(self.token)

    def test_rechaza_acceso_con_token_distinto_o_fuera_del_plazo(self):
        self.error = ReadTimeout()
        self.token = "otra-sesion"
        sesion = self.nueva()
        sesion.restaurar()
        self.assertFalse(sesion.acceso_local())
        self.token = "refresh-ejemplo"
        self.sesion.marcador.actualizar(lambda d: dict(d, fecha=(ahora() - timedelta(days=5)).isoformat()))
        sesion.restaurar()
        self.assertFalse(sesion.acceso_local())

    def test_tls_no_autoriza_acceso_offline(self):
        self.error = SSLError()
        sesion = self.nueva()
        self.assertTrue(sesion.restaurar())
        self.assertFalse(sesion.acceso_local())

    def test_arranque_abre_consulta_local_en_la_interfaz(self):
        from kivy.app import App
        from main import MiApp
        from services.logging_seguro import cerrar_logging

        self.addCleanup(setattr, App, "_running_app", App.get_running_app())
        app = MiApp()
        app._user_data_dir = str(self.raiz)
        with patch("services.analytics_service.platform", "linux"):
            app.root = app.build()
        self.addCleanup(cerrar_logging)
        self.error = ConnectionError()
        errores = app.sesion.restaurar()
        with patch.object(app, "revisar_conexion"):
            app.resultado_restauracion(errores)
        self.assertEqual(app.sm.current, "inicio")
        self.assertEqual(app.sm.current_screen.saludo.text, "Hola, Nombre protegido")
        self.assertGreater(app.aviso_offline.height, 0)
        self.assertFalse(app.barra.disabled)
        self.assertFalse(app.sesion.esta_activa())
        self.assertFalse(app.sm.has_screen("diagnostico"))

        app.analitica.iniciar_sesion()
        anteriores = app.analitica.consultar_eventos()
        perfil = app.sm.get_screen("perfil")
        with patch("views.reserva_view.ReservaScreen.cargar"):
            app.sm.current = "perfil"
            perfil.ir_a_reservas()
        self.assertEqual(app.sm.current, "reservas")
        with patch("views.perfil_view.ejecutar_con_carga", side_effect=lambda tarea, terminar, *_: terminar(tarea())):
            perfil.cerrar_sesion()
        self.assertEqual(app.sm.current, "login")
        self.assertEqual(app.analitica.consultar_eventos(), anteriores)
        app.analitica.cerrar()

    def test_preparacion_por_establecimiento_conserva_avance_y_reutiliza_recursos(self):
        from datetime import date, datetime, timezone
        from services.catalogo_service import CatalogoService, FichaCatalogo

        catalogo = CatalogoService(self.raiz)
        ficha = FichaCatalogo({"id_establecimiento": 7, "zona_horaria": "America/Santiago"},
                             [{"id_servicio": 9, "duracion_minutos": 60}], [],
                             {"modo_asignacion": "manual", "anticipacion_maxima_dias": 40})
        recursos = [{"id_recurso": 3, "capacidad": 2}, {"id_recurso": 5, "capacidad": 6}]
        disponible = {"cantidad_personas": 1, "modo_asignacion": "manual",
                      "horarios": [{"recursos": recursos, "cantidad_recursos_disponibles": 2}]}
        instante = datetime(2026, 12, 16, 1, tzinfo=timezone.utc)
        with patch("services.preparacion_offline.ahora", return_value=instante), \
             patch("services.preparacion_offline.PAUSA", 0), \
             patch("services.preparacion_offline.obtener_recursos_establecimiento",
                   return_value=([], recursos)) as consultar_recursos, \
             patch("services.preparacion_offline.obtener_disponibilidad") as consultar:
            self.assertEqual(catalogo.preparador.plan(ficha), (date(2026, 12, 15), date(2027, 1, 14)))
            self.assertEqual(catalogo.preparador.estado(7), "")
            def con_un_fallo(sitio, servicio, dia, cantidad):
                if dia == "2026-12-16":
                    return ["Falló una fecha"], None
                return [], disponible if dia == "2026-12-15" else dict(disponible, horarios=[])

            consultar.side_effect = con_un_fallo
            self.assertFalse(catalogo.preparador.preparar(ficha))
            self.assertEqual(consultar.call_count, 31)
            self.assertEqual(catalogo.preparador.estado(7), "Descarga parcial")
            errores, datos = catalogo.disponibilidad(7, 9, "2026-12-15", 4, 5, offline=True)
            self.assertFalse(errores)
            self.assertEqual(datos["horarios"][0]["recursos"], [recursos[1]])
            self.assertTrue(catalogo.disponibilidad(7, 9, "2026-12-16", 1, 3, offline=True)[0])
            self.assertEqual(catalogo.disponibilidad(7, 9, "2026-12-17", 1, 3, offline=True)[1]["horarios"], [])
            consultar.reset_mock(side_effect=True)
            consultar.return_value = [], dict(disponible, horarios=[])
            self.assertTrue(catalogo.preparador.preparar(ficha))
            consultar.assert_called_once_with(7, 9, "2026-12-16", 1)
            consultar_recursos.assert_called_once_with(7, 9, 1)
            catalogo.preparador.actual = 7
            self.assertEqual(catalogo.preparador.estado(7), "Listo para usar offline")
            self.assertEqual(catalogo.disponibilidad(7, 9, "2026-12-16", 1, 3, offline=True)[1]["horarios"], [])
            self.assertEqual(catalogo.preparador.estado(42), "")

    def test_preparacion_pausa_ante_fallos_consecutivos(self):
        from services.catalogo_service import CatalogoService, FichaCatalogo
        from services.preparacion_offline import MAX_FALLOS_CONSECUTIVOS

        catalogo = CatalogoService(self.raiz)
        ficha = FichaCatalogo({"id_establecimiento": 7, "zona_horaria": "UTC"},
                             [{"id_servicio": 9}], [], {"modo_asignacion": "automatica"})
        with (
            patch("services.preparacion_offline.PAUSA", 0),
            patch("services.preparacion_offline.obtener_disponibilidad",
                  return_value=(["Sin conexión"], None)) as consultar,
        ):
            self.assertFalse(catalogo.preparador.preparar(ficha))
        self.assertEqual(consultar.call_count, MAX_FALLOS_CONSECUTIVOS)
        self.assertEqual(catalogo.preparador.estado(7), "Descarga parcial")

    def test_preparacion_no_indica_exito_si_faltan_datos_de_zona_horaria(self):
        from zoneinfo import ZoneInfoNotFoundError
        from services.catalogo_service import CatalogoService, FichaCatalogo
        from services.preparacion_offline import ZONA_NO_DISPONIBLE

        catalogo = CatalogoService(self.raiz)
        ficha = FichaCatalogo({"id_establecimiento": 7, "zona_horaria": "America/Santiago"},
                             [{"id_servicio": 9}], [],
                             {"modo_asignacion": "automatica", "anticipacion_maxima_dias": 0})
        with (
            patch("services.preparacion_offline.ZoneInfo", side_effect=ZoneInfoNotFoundError),
            patch("services.preparacion_offline.obtener_disponibilidad") as consultar,
        ):
            self.assertFalse(catalogo.preparador.preparar(ficha))
            self.assertEqual(catalogo.preparador.estado(7), ZONA_NO_DISPONIBLE)
            self.assertFalse(catalogo.preparador.archivo(7).ruta.exists())
            consultar.assert_not_called()
        datos = {"modo_asignacion": "automatica", "cantidad_personas": 1, "horarios": []}
        with (
            patch("services.preparacion_offline.PAUSA", 0),
            patch("services.preparacion_offline.obtener_disponibilidad", return_value=([], datos)) as consultar,
        ):
            self.assertTrue(catalogo.preparador.preparar(ficha))
            self.assertEqual(catalogo.preparador.estado(7), "Listo para usar offline")
            consultar.assert_called_once()

    def test_reinicio_reanuda_descarga_guardada_sin_volver_a_visitar(self):
        from datetime import datetime, time, timezone
        from services.catalogo_service import CatalogoService

        sede = {"id_establecimiento": 7, "nombre": "Sala", "zona_horaria": "UTC",
                "activo": True, "publicado": True}
        servicio = {"id_servicio": 9, "nombre": "Ensayo", "duracion_minutos": 60,
                    "precio": "1000", "moneda": "CLP"}
        recurso = {"id_recurso": 5, "nombre": "Sala 5", "tipo": "Sala", "capacidad": 4}
        reglas = {"modo_asignacion": "manual", "anticipacion_maxima_dias": 30}
        reloj = ahora().replace(day=15, hour=8, minute=0, second=0, microsecond=0)
        catalogo = CatalogoService(self.raiz)

        def responder(sitio, servicio_id, fecha, personas):
            inicio = datetime.combine(datetime.fromisoformat(fecha).date(), time(15), timezone.utc)
            horario = {"fecha_inicio": inicio.isoformat(), "fecha_termino": (inicio + timedelta(hours=1)).isoformat(),
                       "recursos": [recurso], "cantidad_recursos_disponibles": 1}
            return [], {"id_establecimiento": sitio, "id_servicio": servicio_id, "fecha": fecha,
                        "cantidad_personas": personas, "modo_asignacion": "manual",
                        "horarios": [horario] if inicio.weekday() != 6 and inicio <= reloj + timedelta(days=30) else []}

        guardar = catalogo.preparador.guardar
        def cerrar_tras_cinco(sitio, transformar):
            resultado = guardar(sitio, transformar)
            if resultado and len(catalogo.preparador.leer(sitio)["dias"]) == 5:
                catalogo.preparador.detener()
            return resultado

        with (
            patch("services.catalogo_service.cargar_detalle_establecimiento",
                  return_value=(sede, [], [servicio], reglas)),
            patch("services.preparacion_offline.PAUSA", 0),
            patch("services.preparacion_offline.ahora", return_value=reloj),
            patch("services.catalogo_service.datetime", wraps=datetime) as reloj_catalogo,
            patch("services.preparacion_offline.obtener_recursos_establecimiento", return_value=([], [recurso])),
            patch("services.preparacion_offline.obtener_disponibilidad", side_effect=responder) as consultas,
        ):
            reloj_catalogo.now.return_value = reloj
            ficha = catalogo.consultar_detalle(7)
            with patch.object(catalogo.preparador, "guardar", side_effect=cerrar_tras_cinco):
                self.assertFalse(catalogo.preparador.preparar(ficha))
            self.assertEqual(consultas.call_count, 5)
            parcial = json.loads(catalogo.preparador.archivo(7).ruta.read_text(encoding="utf-8"))
            self.assertTrue(parcial["pendiente"])
            inicial = parcial["dias"]
            self.assertEqual(len(inicial), 5)
            nuevo = CatalogoService(self.raiz)
            nuevo.preparador.reanudar()
            hilo = nuevo.preparador.hilo
            if hilo is not None:
                hilo.join(5)
                self.assertFalse(hilo.is_alive())
            completada = json.loads(nuevo.preparador.archivo(7).ruta.read_text(encoding="utf-8"))
            self.assertFalse(completada["pendiente"])
            final = completada["dias"]
            self.assertEqual(len(final), 31)
            self.assertEqual({dia: final[dia] for dia in inicial}, inicial)
            self.assertEqual(consultas.call_count, 31)
            self.assertEqual(nuevo.preparador.estado(7), "Listo para usar offline")
            desde, hasta = nuevo.preparador.plan(ficha)
            agenda = nuevo.disponibilidad_guardada_por_dia(sede, 9, 3, 5, desde, hasta, reglas)
            self.assertEqual(len(agenda), 31)
            self.assertNotEqual(desde.month, hasta.month)
            self.assertEqual([dia.isoformat() for dia in agenda], sorted(final))
            self.assertTrue(any(dia.month == desde.month and datos["horarios"] for dia, datos in agenda.items()))
            self.assertTrue(any(dia.month == hasta.month and datos["horarios"] for dia, datos in agenda.items()))
            self.assertEqual(sum(bool(r["horarios"]) for r in agenda.values()),
                             sum(bool(d["9"]["datos"]["horarios"]) for d in final.values()))
            self.assertFalse(nuevo.consultas.ruta.exists())

    def test_recupera_cache_anterior_parcial_y_omite_la_completa(self):
        from services.catalogo_service import CatalogoService

        catalogo = CatalogoService(self.raiz)
        dia = ahora().date()
        fila = {"9": {"fecha": ahora().isoformat(), "datos": {"horarios": []}}}
        plan = {"desde": dia.isoformat(), "hasta": (dia + timedelta(days=1)).isoformat(),
                "servicios": [9], "firma": {}, "modo": "automatica", "recursos": {}}
        parcial = dict(plan, dias={dia.isoformat(): fila})
        completo = dict(plan, dias={dia.isoformat(): fila, (dia + timedelta(days=1)).isoformat(): fila})
        catalogo.preparador.archivo(7).actualizar({}, lambda _: parcial)
        catalogo.preparador.archivo(8).actualizar({}, lambda _: completo)
        catalogo.preparador.recuperar_descargas()
        self.assertEqual(catalogo.preparador.pendientes, {7: None})

    def test_preparacion_automatica_no_infiere_capacidad(self):
        from services.preparacion_offline import seleccionar_disponibilidad
        horarios = {"modo_asignacion": "automatica", "cantidad_personas": 1, "horarios": []}
        self.assertEqual(seleccionar_disponibilidad(horarios, 1, None), horarios)
        self.assertIsNone(seleccionar_disponibilidad(horarios, 2, None))
        self.assertIsNone(seleccionar_disponibilidad(horarios, 1, 3))

    def test_horarios_guardados_respetan_dia_local_y_anticipacion(self):
        from datetime import date, datetime, timezone
        from services.catalogo_service import horarios_guardados_para_dia

        util = {"fecha_inicio": "2026-12-16T02:00:00Z", "fecha_termino": "2026-12-16T03:00:00Z"}
        anterior = dict(util, fecha_inicio="2026-12-16T00:45:00Z")
        otro_dia = dict(util, fecha_inicio="2026-12-16T03:30:00Z", fecha_termino="2026-12-16T04:30:00Z")
        invalido = dict(util, fecha_inicio="2026-12-15T22:00:00")
        with patch("services.catalogo_service.datetime", wraps=datetime) as reloj:
            reloj.now.return_value = datetime(2026, 12, 16, 0, 30, tzinfo=timezone.utc)
            filtrados = horarios_guardados_para_dia(
                {"horarios": [anterior, util, otro_dia, invalido]},
                date(2026, 12, 15), {"anticipacion_minima_minutos": 30}, "America/Santiago",
            )
        self.assertEqual(filtrados["horarios"], [util])

    def test_indice_offline_reutiliza_consultas_exactas_solo_para_la_misma_seleccion(self):
        from datetime import datetime, time, timezone
        from services.catalogo_service import CatalogoService

        catalogo = CatalogoService(self.raiz)
        sede = {"id_establecimiento": 7, "nombre": "Sala", "zona_horaria": "UTC",
                "activo": True, "publicado": True}
        catalogo.local.guardar_detalle(sede, [])
        dia = ahora().date() + timedelta(days=3)
        entrada = datetime.combine(dia, time(12), timezone.utc)
        horario = {"fecha_inicio": entrada.isoformat(),
                   "fecha_termino": (entrada + timedelta(hours=1)).isoformat(),
                   "cantidad_recursos_disponibles": 1}
        with patch("services.catalogo_service.obtener_disponibilidad", return_value=([], {"horarios": [horario]})):
            catalogo.disponibilidad(7, 9, dia.isoformat(), 3, 5)
        with patch("services.catalogo_service.obtener_disponibilidad") as red:
            dias = catalogo.disponibilidad_guardada_por_dia(sede, 9, 3, 5, dia, dia + timedelta(days=1), {})
            self.assertEqual(set(dias), {dia})
            self.assertEqual(dias[dia]["horarios"], [horario])
            self.assertEqual(catalogo.disponibilidad_guardada_por_dia(sede, 9, 4, 5, dia, dia, {}), {})
            self.assertEqual(catalogo.disponibilidad_guardada_por_dia(sede, 9, 3, 6, dia, dia, {}), {})
            red.assert_not_called()

    def test_formulario_recupera_horario_preparado_y_sincroniza_el_mismo_inicio(self):
        from datetime import datetime, time, timezone
        from zoneinfo import ZoneInfo
        from kivy.app import App
        from kivy.base import EventLoop
        from kivy.clock import Clock
        from kivy.core.window import Window
        from kivy.input.motionevent import MotionEvent
        from main import MiApp
        from services.logging_seguro import cerrar_logging
        from services.solicitudes_offline import Solicitudes
        from views.componentes import BotonAncho, visible_en_scroll

        self.addCleanup(setattr, App, "_running_app", App.get_running_app())
        app = MiApp()
        app._user_data_dir = str(self.raiz)
        app.root = app.build()
        self.addCleanup(cerrar_logging)
        Window.add_widget(app.root)
        self.addCleanup(Window.remove_widget, app.root)
        tamano = Window.size
        self.addCleanup(setattr, Window, "size", tamano)
        Window.size = (400, 500)
        app.sesion = self.sesion
        app.solicitudes.sesion = self.sesion
        zona = ZoneInfo("America/Santiago")
        hoy = ahora().astimezone(zona).date()
        fecha = hoy + timedelta(days=2)
        fecha_vacia = fecha + timedelta(days=1)
        fecha_lejana = hoy + timedelta(days=45)
        inicio = datetime.combine(fecha, time(11), zona)
        sede = {"id_establecimiento": 7, "nombre": "Sala", "zona_horaria": zona.key,
                "activo": True, "publicado": True}
        servicios = [{"id_servicio": n, "nombre": f"Servicio {n}", "duracion_minutos": d,
                      "precio": "1000", "moneda": "CLP"} for n, d in ((9, 60), (10, 45))]
        recursos = [{"id_recurso": n, "nombre": f"Sala {n}", "tipo": "Sala", "capacidad": c}
                    for n, c in ((3, 2), (5, 6))]
        reglas = {"modo_asignacion": "manual", "anticipacion_maxima_dias": 60, "permite_acompanantes": True}

        def disponibilidad(sitio, servicio, dia, cantidad, recurso=None):
            candidatos = [r for r in recursos if r["capacidad"] >= cantidad
                          and (recurso is None or r["id_recurso"] == recurso)]
            desde = datetime.combine(datetime.fromisoformat(dia).date(), time(11), zona)
            hasta = desde + timedelta(minutes=45)
            horarios = [{"fecha_inicio": desde.astimezone(timezone.utc).isoformat(), "fecha_termino": hasta.isoformat(),
                         "recursos": candidatos, "cantidad_recursos_disponibles": len(candidatos)}
                        ] if dia in {fecha.isoformat(), fecha_lejana.isoformat()} and servicio == 10 and candidatos else []
            return [], {"fecha": dia, "id_establecimiento": sitio, "id_servicio": servicio,
                        "zona_horaria": zona.key, "modo_asignacion": "manual",
                        "cantidad_personas": cantidad, "duracion_minutos": 45 if servicio == 10 else 60,
                        "horarios": horarios}

        def ejecutar(tarea, completar, fallar, *_):
            completar(tarea())

        def cuadros(n=8):
            for _ in range(n):
                Clock.tick()
                Clock.tick_draw()

        def esperar(predicado):
            for _ in range(60):
                if predicado():
                    return
                cuadros(1)
            self.assertTrue(predicado())

        class Toque(MotionEvent):
            def depack(self, posicion):
                self.sx, self.sy = posicion
                super().depack(posicion)

        def pulsar_borde(boton):
            x, y = boton.to_window(boton.right - 8, boton.center_y)
            posicion = x / (Window.width - 1), y / (Window.height - 1)
            toque = Toque("prueba", 1, posicion, is_touch=True, type_id="touch")
            toque.profile = ["pos"]
            EventLoop.post_dispatch_input("begin", toque)
            EventLoop.post_dispatch_input("end", toque)
            esperar(lambda: app.sm.current == "formulario")

        catalogo = app.catalogo
        with (
            patch("services.catalogo_service.cargar_detalle_establecimiento",
                  return_value=(sede, [], servicios, reglas)),
            patch("services.preparacion_offline.PAUSA", 0),
            patch("services.preparacion_offline.obtener_disponibilidad", side_effect=disponibilidad) as descargar,
            patch("services.preparacion_offline.obtener_recursos_establecimiento", return_value=([], recursos)),
            patch("views.detalle_establecimiento.ejecutar_con_carga", side_effect=ejecutar),
            patch.object(catalogo.preparador, "programar", side_effect=catalogo.preparador.preparar),
        ):
            detalle = app.sm.get_screen("detalle_establecimiento")
            detalle.seleccionar_establecimiento(sede)
            app.sm.current = detalle.name
            cuadros(3)
            self.assertEqual(catalogo.preparador.estado(7), "Listo para usar offline")
            esperar(lambda: detalle.lbl_barra_subtitulo.text == "Listo para usar offline")
            self.assertEqual(descargar.call_count, 62)

        fecha_no_descargada = fecha_vacia + timedelta(days=1)
        def dejar_descarga_parcial(datos):
            datos["dias"].pop(fecha_no_descargada.isoformat())
            return datos
        catalogo.preparador.archivo(7).actualizar({}, dejar_descarga_parcial)

        self.error = ConnectionError()
        app.sesion.restaurar()
        app.catalogo = type(catalogo)(self.raiz)
        with (
            patch("views.detalle_establecimiento.ejecutar_con_carga", side_effect=ejecutar),
            patch("views.formulario.ejecutar_con_carga", side_effect=ejecutar),
            patch("views.calendario.ejecutar_con_carga", side_effect=ejecutar),
            patch("views.calendario.ejecutar_tarea", side_effect=ejecutar),
            patch("services.catalogo_service.obtener_disponibilidad") as red,
            patch("services.catalogo_service.obtener_recursos_establecimiento") as recursos_red,
        ):
            detalle.cargar_datos(forzar=True)
            detalle.btn_reservar.dispatch("on_release")
            formulario = app.sm.get_screen("formulario")
            self.assertEqual(app.sm.current, formulario.name)
            formulario._seleccionar_servicio(formulario.servicios[1])
            self.assertEqual(len(formulario.recursos), 2)
            formulario._seleccionar_recurso(formulario.recursos[0])
            formulario.cambiar_personas(2)
            self.assertEqual(formulario.recurso_actual["id_recurso"], 5)
            self.assertTrue(formulario.btn_confirmar.disabled)
            formulario.btn_fecha.dispatch("on_release")
            calendario = app.sm.current_screen
            esperar(lambda: not app.sm.transition.is_active)
            self.assertEqual(len(calendario.dias_guardados), 30)
            self.assertIn(fecha_vacia, calendario.dias_guardados)
            self.assertNotIn(fecha_no_descargada, calendario.dias_guardados)
            self.assertEqual(calendario._fecha_maxima(), hoy + timedelta(days=30))
            calendario.seleccionar_fecha(fecha_vacia)
            self.assertFalse(any(isinstance(v, BotonAncho) for v in calendario.lista_horarios.children))
            self.assertEqual(calendario.disponibilidad_actual["horarios"], [])
            calendario.seleccionar_fecha(fecha_no_descargada)
            self.assertEqual(calendario.fecha_seleccionada, fecha_vacia)
            calendario.seleccionar_fecha(fecha_lejana)
            self.assertEqual(calendario.fecha_seleccionada, fecha_vacia)
            calendario.seleccionar_fecha(fecha)
            cuadros()
            boton = next(v for v in calendario.lista_horarios.children if isinstance(v, BotonAncho))
            self.assertFalse(boton.disabled)
            self.assertEqual(boton.etiqueta.text, "11:00 – 11:45")
            self.assertTrue(visible_en_scroll(boton, calendario.scroll))
            pulsar_borde(boton)
            self.assertEqual(app.sm.current, formulario.name)
            self.assertFalse(formulario.btn_horario.disabled)
            self.assertFalse(formulario.btn_confirmar.disabled)
            self.assertEqual(formulario.txt_horario.text, "Horario: 11:00 – 11:45")
            formulario.guardar_solicitud()
            red.assert_not_called()
            recursos_red.assert_not_called()

        reinicio = self.nueva()
        reinicio.restaurar()
        self.assertTrue(reinicio.acceso_local())
        cola = Solicitudes(reinicio)
        datos = cola.listar()[0]["datos"]
        self.assertEqual(datos["fecha_inicio"], inicio.astimezone(timezone.utc).isoformat())
        self.assertEqual((datos["id_servicio"], datos["id_recurso"], datos["cantidad_personas"]), (10, 5, 3))
        self.error = None
        reinicio.restaurar()
        with patch.object(reinicio, "post", return_value=respuesta(201, {"id_reserva": 22})) as enviar:
            self.assertEqual(cola.sincronizar(), 1)
            self.assertEqual(cola.sincronizar(), 0)
            enviar.assert_called_once_with("/establecimientos/7/reservas", datos=datos)

        with (
            patch("views.formulario.ejecutar_con_carga", side_effect=ejecutar),
            patch("views.calendario.ejecutar_con_carga", side_effect=ejecutar),
            patch("views.calendario.ejecutar_tarea", side_effect=ejecutar),
            patch("services.catalogo_service.obtener_disponibilidad", side_effect=disponibilidad) as red,
            patch("services.catalogo_service.obtener_recursos_establecimiento", return_value=([], recursos)),
        ):
            app.sm.current = formulario.name
            formulario.solicitud_editada = cola.listar()[0]["id"]
            formulario.btn_fecha.dispatch("on_release")
            self.assertTrue(calendario.offline)
            app.sesion = reinicio
            app.estado_conexion(True, 0, False, False)
            self.assertFalse(calendario.offline)
            self.assertFalse(formulario.offline)
            self.assertTrue(formulario.guarda_en_cola())
            self.assertEqual(calendario._fecha_maxima(), hoy + timedelta(days=60))
            red.reset_mock()
            calendario.reglas = dict(reglas, anticipacion_maxima_dias=30)
            calendario.seleccionar_fecha(fecha_lejana)
            red.assert_not_called()
            calendario.reglas = reglas
            calendario.seleccionar_fecha(hoy + timedelta(days=61))
            red.assert_not_called()
            calendario.seleccionar_fecha(fecha_lejana)
            boton = next(v for v in calendario.lista_horarios.children if isinstance(v, BotonAncho))
            boton.dispatch("on_release")
            self.assertEqual(formulario.txt_horario.text, "Horario: 11:00 – 11:45")
            self.assertEqual(formulario.fecha_seleccionada, fecha_lejana)
            red.assert_called_once_with(7, 10, fecha_lejana.isoformat(), 3, 5)

    def test_privado_corrupto_se_conserva_y_no_cruza_ambitos(self):
        archivo = ArchivoPrivado(self.raiz, "prueba.json", "cuenta41")
        archivo.actualizar(lambda _: {"dato": "privado"})
        ajeno = ArchivoPrivado(self.raiz, "prueba.json", "cuenta42")
        with self.assertRaises(ValueError):
            ajeno.leer()
        archivo.archivo.ruta.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            archivo.actualizar(lambda _: {})
        self.assertEqual(archivo.archivo.ruta.read_text(encoding="utf-8"), "{")

    def test_cierre_impide_escrituras_tardias(self):
        cache = self.sesion.archivo_cuenta("consultas.json")
        cache.actualizar(lambda _: {"previo": True})
        anterior = cache.archivo.ruta.read_bytes()
        self.sesion.detener()
        with self.assertRaises(ValueError):
            cache.actualizar(lambda _: {"tardio": True})
        self.assertFalse(self.sesion.esta_activa())
        self.assertEqual(cache.archivo.ruta.read_bytes(), anterior)

    def solicitud(self, cola):
        return cola.guardar(7, {"id_servicio": 9, "id_recurso": 3, "cantidad_personas": 1,
                                "fecha_inicio": (ahora() + timedelta(days=2)).isoformat()},
                             {"establecimiento": "Sala", "servicio": "Ensayo", "recurso": "Sala 3"})

    def test_crud_reinicio_y_un_solo_post_verificado(self):
        from services.solicitudes_offline import Solicitudes
        cola = Solicitudes(self.sesion)
        uid = self.solicitud(cola)
        with self.assertRaisesRegex(ValueError, "Ya hay"):
            cola.guardar(7, cola.listar()[0]["datos"], {})
        sus = self.nueva()
        sus.restaurar()
        cola = Solicitudes(sus)
        fila = cola.listar()[0]
        cola.guardar(7, dict(fila["datos"], motivo="editada"), fila["resumen"], local=uid)
        with patch.object(sus, "post", return_value=respuesta(201, {"id_reserva": 22})) as enviar:
            self.assertEqual(cola.sincronizar(), 1)
            self.assertEqual(cola.sincronizar(), 0)
            enviar.assert_called_once()
        self.assertEqual(cola.listar()[0]["id_remoto"], 22)
        with self.assertRaises(ValueError):
            cola.eliminar(uid)

    def test_timeout_y_conflicto_no_se_reenvian(self):
        from services.solicitudes_offline import Solicitudes
        cola = Solicitudes(self.sesion)
        uid = self.solicitud(cola)
        with patch.object(self.sesion, "post", side_effect=ReadTimeout()) as enviar:
            cola.sincronizar()
            cola.sincronizar()
            enviar.assert_called_once()
        self.assertEqual(cola.listar()[0]["estado"], "resultado_incierto")
        with self.assertRaises(ValueError):
            cola.eliminar(uid)
        datos = dict(cola.listar()[0]["datos"], fecha_inicio=(ahora() + timedelta(days=3)).isoformat())
        otro = cola.guardar(7, datos, {})
        with patch.object(self.sesion, "post", return_value=respuesta(409, {})) as enviar:
            cola.sincronizar()
            cola.sincronizar()
            enviar.assert_called_once()
        cola.eliminar(otro)
        self.assertEqual([f["id"] for f in cola.listar()], [uid])

    def test_reinicio_durante_envio_y_aislamiento(self):
        from services.solicitudes_offline import Solicitudes
        cola = Solicitudes(self.sesion)
        uid = self.solicitud(cola)
        def empezar(filas):
            filas[uid]["estado"] = "sincronizando"
            return filas
        cola._archivo().actualizar(empezar)
        with patch.object(self.sesion, "post") as enviar:
            cola.sincronizar()
            enviar.assert_not_called()
        self.assertEqual(cola.listar()[0]["estado"], "resultado_incierto")
        self.sesion.identidad = 42
        self.assertEqual(cola.listar(), [])

    def test_dos_trabajadores_no_envian_la_misma_solicitud(self):
        from concurrent.futures import ThreadPoolExecutor
        from services.solicitudes_offline import Solicitudes

        cola = Solicitudes(self.sesion)
        self.solicitud(cola)
        with patch.object(self.sesion, "post", return_value=respuesta(201, {"id_reserva": 51})) as enviar:
            with ThreadPoolExecutor(max_workers=2) as ejecutor:
                resultados = list(ejecutor.map(lambda _: cola.sincronizar(), range(2)))
            self.assertEqual(sum(resultados), 1)
            enviar.assert_called_once()

    def test_disponibilidad_guardada_depende_de_fecha_recurso_y_cantidad(self):
        from services.catalogo_service import CatalogoService

        catalogo = CatalogoService(self.raiz)
        catalogo.local.guardar_detalle({"id_establecimiento": 7, "activo": True, "publicado": True,
                                       "nombre": "Sala"}, [])
        with patch("services.catalogo_service.obtener_disponibilidad", return_value=([], {
                "horarios": [{"fecha_inicio": "2027-05-02T14:00:00+00:00", "correo": "privado"}],
        })) as consultar:
            catalogo.disponibilidad(7, 9, "2027-05-02", 1, 3)
            errores, datos = catalogo.disponibilidad(7, 9, "2027-05-02", 1, 3, offline=True)
            self.assertFalse(errores)
            self.assertNotIn("correo", datos["horarios"][0])
            self.assertTrue(catalogo.disponibilidad(7, 9, "2027-05-02", 2, 3, offline=True)[0])
            consultar.assert_called_once()
