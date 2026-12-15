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
        app.root = app.build()
        self.addCleanup(cerrar_logging)
        self.error = ConnectionError()
        errores = app.sesion.restaurar()
        with patch.object(app, "revisar_conexion"):
            app.resultado_restauracion(errores)
        self.assertEqual(app.sm.current, "offline")
        self.assertIn("Sin conexión", app.sm.current_screen.estado.text)
        self.assertFalse(app.sesion.esta_activa())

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
