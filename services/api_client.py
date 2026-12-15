from functools import lru_cache
from urllib.parse import urlsplit

import requests
from kivy.utils import platform

from config.api_config import API_URL, API_TIMEOUT
from services.logging_seguro import registrar_error_red, registrar_estado_http


@lru_cache(maxsize=1)
def _depuracion_android():
    from jnius import autoclass

    actividad = autoclass("org.kivy.android.PythonActivity").mActivity
    info = autoclass("android.content.pm.ApplicationInfo")
    return bool(actividad.getApplicationInfo().flags & info.FLAG_DEBUGGABLE)


class TransporteAndroid(requests.Session):
    def send(self, request, **kwargs):
        destino = urlsplit(request.url)
        if destino.scheme != "https" and not (
            destino.scheme == "http"
            and destino.hostname == urlsplit(API_URL).hostname
            and destino.port in (None, 80)
            and _depuracion_android()
        ):
            raise requests.exceptions.InvalidURL("Android requiere HTTPS para este servidor.")
        return super().send(request, **kwargs)


class APIClient:

    def __init__(self):
        self.base_url = API_URL
        self.timeout = API_TIMEOUT

    def get(self, endpoint, **kwargs):
        return self._enviar("GET", endpoint, **kwargs)

    def post(self, endpoint, datos=None, **kwargs):
        return self._enviar("POST", endpoint, json=datos, **kwargs)

    def patch(self, endpoint, datos=None, **kwargs):
        return self._enviar("PATCH", endpoint, json=datos, **kwargs)

    def _enviar(self, metodo, endpoint, **kwargs):
        url = f"{self.base_url}{endpoint}"
        try:
            if platform == "android":
                with TransporteAndroid() as sesion:
                    respuesta = sesion.request(metodo, url, timeout=self.timeout, **kwargs)
            else:
                respuesta = requests.request(metodo, url, timeout=self.timeout, **kwargs)
        except requests.exceptions.RequestException as error:
            registrar_error_red(metodo, endpoint, error)
            raise
        registrar_estado_http(metodo, endpoint, respuesta.status_code)
        return respuesta


def extraer_detalle_error(respuesta, defecto):
    """Extrae un mensaje legible desde la respuesta JSON de FastAPI."""
    try:
        cuerpo = respuesta.json()
    except ValueError:
        return defecto
    if not isinstance(cuerpo, dict):
        return defecto
    detalle = cuerpo.get("detail")
    if isinstance(detalle, str) and detalle.strip():
        return detalle.strip()
    if isinstance(detalle, list) and detalle:
        return "Los datos ingresados no son válidos. Revisa los campos e intenta nuevamente."
    return defecto
