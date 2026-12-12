import requests

from config.api_config import API_URL, API_TIMEOUT
from services.logging_seguro import registrar_error_red, registrar_estado_http


class APIClient:

    def __init__(self):
        self.base_url = API_URL
        self.timeout = API_TIMEOUT

    def get(self, endpoint, **kwargs):
        return self._enviar("GET", endpoint, **kwargs)

    def post(self, endpoint, datos=None, **kwargs):
        return self._enviar("POST", endpoint, json=datos, **kwargs)

    def _enviar(self, metodo, endpoint, **kwargs):
        try:
            respuesta = requests.request(metodo, f"{self.base_url}{endpoint}", timeout=self.timeout, **kwargs)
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
    detalle = cuerpo.get("detail")
    if isinstance(detalle, str) and detalle.strip():
        return detalle.strip()
    if isinstance(detalle, list) and detalle:
        return "Los datos ingresados no son válidos. Revisa los campos e intenta nuevamente."
    return defecto
