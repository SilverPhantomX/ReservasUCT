from unittest import TestCase
from unittest.mock import Mock, patch

from services import almacenamiento_seguro
from services.almacenamiento_seguro import ErrorAlmacenamiento
from services.sesion import Sesion


class AlmacenamientoSeguroTest(TestCase):
    def tearDown(self):
        almacenamiento_seguro._almacen.cache_clear()

    def test_android_no_importa_keyring_de_escritorio(self):
        with patch.dict("sys.modules", {"keyring": None}), patch.object(
            almacenamiento_seguro, "platform", "android"
        ), patch("services.almacenamiento_android.LlaveroAndroid") as llavero:
            almacenamiento_seguro._almacen.cache_clear()
            almacenamiento_seguro.guardar_token("valor de prueba")
            almacenamiento_seguro.recuperar_token()
            almacenamiento_seguro.eliminar_token()
        llavero.assert_called_once()
        llavero.return_value.guardar.assert_called_once_with("valor de prueba")
        llavero.return_value.recuperar.assert_called_once()
        llavero.return_value.eliminar.assert_called_once()

    @patch("services.sesion.eliminar_token")
    @patch("services.sesion.guardar_token", side_effect=ErrorAlmacenamiento())
    def test_fallo_del_llavero_impide_login_y_revoca_el_token(self, guardar, eliminar):
        sesion = Sesion()
        sesion.api = Mock()
        sesion.api.post.return_value = Mock(status_code=200)
        sesion.api.post.return_value.json.return_value = {
            "access_token": "acceso de prueba",
            "refresh_token": "renovación de prueba",
        }
        sesion.api.get.return_value = Mock(status_code=200)
        sesion.api.get.return_value.json.return_value = {"id_usuario": 1}
        self.assertEqual(
            sesion.iniciar("usuario@example.invalid", "clave de prueba"),
            ["No se pudo guardar la sesión de forma segura."],
        )
        guardar.assert_called_once_with("renovación de prueba")
        eliminar.assert_called_once()
        sesion.api.post.assert_called_with("/auth/logout", headers={"Authorization": "Bearer acceso de prueba"})
        self.assertFalse(sesion.esta_activa())

    @patch("services.sesion.recuperar_token", side_effect=ErrorAlmacenamiento())
    def test_fallo_de_lectura_no_contacta_al_backend(self, recuperar):
        sesion = Sesion()
        sesion.api = Mock()
        self.assertEqual(sesion.restaurar(), ["No se pudo recuperar la sesión guardada."])
        sesion.api.post.assert_not_called()
        sesion.api.get.assert_not_called()
