from functools import lru_cache

from services.logging_seguro import categoria_error, logger
from kivy.utils import platform


SERVICIO = "TurtlyUsuario"
CLAVE = "refresh_token"


class ErrorAlmacenamiento(Exception):
    pass


class LlaveroEscritorio:
    def guardar(self, token):
        import keyring
        keyring.set_password(SERVICIO, CLAVE, token)

    def recuperar(self):
        import keyring
        return keyring.get_password(SERVICIO, CLAVE)

    def eliminar(self):
        import keyring
        if self.recuperar() is not None:
            keyring.delete_password(SERVICIO, CLAVE)


@lru_cache(maxsize=1)
def _almacen():
    if platform == "android":
        from services.almacenamiento_android import LlaveroAndroid
        return LlaveroAndroid()
    return LlaveroEscritorio()


def _ejecutar(operacion, *args):
    try:
        return getattr(_almacen(), operacion)(*args)
    except Exception as error:
        logger.error("Sesión: almacenamiento operacion=%s error=%s", operacion, categoria_error(error))
        raise ErrorAlmacenamiento("No se pudo acceder al almacenamiento seguro.") from None


def guardar_token(token):
    _ejecutar("guardar", token)


def recuperar_token():
    return _ejecutar("recuperar")


def eliminar_token():
    _ejecutar("eliminar")
