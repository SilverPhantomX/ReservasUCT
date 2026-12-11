import requests

from config.api_config import API_URL, API_TIMEOUT


class APIClient:

    def __init__(self):
        self.base_url = API_URL
        self.timeout = API_TIMEOUT

    def get(self, endpoint, **kwargs):
        return requests.get(
            f"{self.base_url}{endpoint}",
            timeout=self.timeout,
            **kwargs
        )

    def post(self, endpoint, datos=None, **kwargs):
        return requests.post(
            f"{self.base_url}{endpoint}",
            json=datos,
            timeout=self.timeout,
            **kwargs
        )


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