from services.api_client import APIClient


def obtener_categorias():
    respuesta = APIClient().get('/categorias')
    respuesta.raise_for_status()
    return respuesta.json()
