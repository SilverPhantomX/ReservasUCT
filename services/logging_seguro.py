"""Registros operativos con campos controlados y rotación local."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from time import gmtime

from requests.exceptions import ConnectionError, RequestException, SSLError, Timeout


logger = logging.getLogger("turtly.operaciones")
FUENTES = (logger, logging.getLogger("services.persistencia_local"), logging.getLogger("services.remote_config"))
METODOS = {"GET", "POST", "PATCH", "PUT", "DELETE"}
AREAS = {"auth", "establecimientos", "categorias", "reservas", "notificaciones"}
handler_actual = None


class PrivacidadImagenes(logging.Filter):
    def filter(self, record):
        if record.getMessage().startswith((
            "Loader: Failed to load image", "Image: Not found", "Image: Error loading",
            "AsyncImage: Not found",
        )):
            record.msg = "Imágenes: no se pudo cargar un recurso"
            record.args = ()
            record.exc_info = record.exc_text = record.stack_info = None
        return True


def configurar_logging(directorio):
    global handler_actual
    kivy = logging.getLogger("kivy")
    if not any(isinstance(filtro, PrivacidadImagenes) for filtro in kivy.filters):
        kivy.addFilter(PrivacidadImagenes())
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    cerrar_logging()
    try:
        ruta = Path(directorio) / "logs"
        ruta.mkdir(parents=True, exist_ok=True, mode=0o700)
        handler_actual = RotatingFileHandler(
            ruta / "turtly.log", maxBytes=256 * 1024, backupCount=2, encoding="utf-8",
        )
    except OSError:
        logger.warning("No se pudo iniciar el registro operativo local")
        return

    formato = logging.Formatter("%(asctime)sZ %(levelname)s %(name)s %(message)s", "%Y-%m-%dT%H:%M:%S")
    formato.converter = gmtime
    handler_actual.setFormatter(formato)
    handler_actual.setLevel(logging.WARNING)
    for fuente in FUENTES:
        fuente.addHandler(handler_actual)
        fuente.propagate = False


def cerrar_logging():
    global handler_actual
    if handler_actual is not None:
        for fuente in FUENTES:
            fuente.removeHandler(handler_actual)
            fuente.propagate = True
        handler_actual.close()
        handler_actual = None


def categoria_error(error):
    if isinstance(error, Timeout):
        return "tiempo_agotado"
    if isinstance(error, SSLError):
        return "tls"
    if isinstance(error, ConnectionError):
        return "conexion"
    if isinstance(error, ValueError):
        return "datos_invalidos"
    if isinstance(error, RequestException):
        return "transporte"
    if isinstance(error, OSError):
        return "escritura_o_lectura"
    return "inesperado"


def operacion_http(metodo, endpoint):
    area = endpoint.lstrip("/").partition("/")[0]
    return metodo if metodo in METODOS else "OTRO", area if area in AREAS else "otra"


def registrar_error_red(metodo, endpoint, error):
    logger.warning("HTTP %s area=%s error=%s", *operacion_http(metodo, endpoint), categoria_error(error))


def registrar_estado_http(metodo, endpoint, estado):
    if type(estado) is int and 400 <= estado <= 599:
        logger.warning("HTTP %s area=%s estado=%d", *operacion_http(metodo, endpoint), estado)


def registrar_error_tarea(error):
    logger.error("Tarea en segundo plano error=%s", categoria_error(error))
