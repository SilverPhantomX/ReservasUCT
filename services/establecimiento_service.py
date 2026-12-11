import requests

from services.api_client import APIClient, extraer_detalle_error


def obtener_establecimientos(nombre='', id_categoria=None, desplazamiento=0):
    params = {'limite': 20, 'desplazamiento': desplazamiento}
    if nombre.strip():
        params['nombre'] = nombre.strip()[:150]
    if id_categoria is not None:
        params['id_categoria'] = id_categoria
    respuesta = APIClient().get('/establecimientos', params=params)
    respuesta.raise_for_status()
    return respuesta.json()


def obtener_establecimiento_detalle(id_establecimiento):
    respuesta = APIClient().get(f'/establecimientos/{id_establecimiento}')
    if respuesta.status_code != 200:
        raise ValueError(extraer_detalle_error(respuesta, 'No se pudo cargar el establecimiento.'))
    return respuesta.json()


def obtener_imagenes_establecimiento(id_establecimiento):
    respuesta = APIClient().get(f'/establecimientos/{id_establecimiento}/imagenes')
    if respuesta.status_code != 200:
        return []
    return respuesta.json()


def obtener_servicios_establecimiento(id_establecimiento):
    respuesta = APIClient().get(f'/establecimientos/{id_establecimiento}/catalogo/servicios')
    if respuesta.status_code != 200:
        raise ValueError(extraer_detalle_error(respuesta, 'No se pudieron cargar los servicios.'))
    return respuesta.json()


def obtener_reglas_establecimiento(id_establecimiento):
    respuesta = APIClient().get(f'/establecimientos/{id_establecimiento}/catalogo/reglas')
    if respuesta.status_code != 200:
        raise ValueError(extraer_detalle_error(respuesta, 'No se pudieron cargar las reglas del establecimiento.'))
    return respuesta.json()


def obtener_recursos_establecimiento(id_establecimiento, id_servicio, cantidad_personas=1):
    """Consulta los recursos compatibles para un servicio y cantidad de personas.
    Devuelve (errores, recursos)."""
    try:
        respuesta = APIClient().get(
            f'/establecimientos/{id_establecimiento}/catalogo/recursos',
            params={'id_servicio': id_servicio, 'cantidad_personas': cantidad_personas},
        )
        if respuesta.status_code != 200:
            return [extraer_detalle_error(respuesta, 'No se pudieron cargar los recursos disponibles.')], []
        return [], respuesta.json()
    except requests.exceptions.Timeout:
        return ['El servidor tardó demasiado en responder.'], []
    except requests.exceptions.RequestException:
        return ['No se pudo conectar con el servidor.'], []


def cargar_detalle_establecimiento(id_establecimiento):
    """Carga detalle, imágenes, servicios y reglas de un establecimiento.
    Devuelve (errores, detalle, imagenes, servicios, reglas)."""
    try:
        detalle = obtener_establecimiento_detalle(id_establecimiento)
        imagenes = obtener_imagenes_establecimiento(id_establecimiento)
        servicios = obtener_servicios_establecimiento(id_establecimiento)
        reglas = obtener_reglas_establecimiento(id_establecimiento)
        return [], detalle, imagenes, servicios, reglas
    except ValueError as error:
        return [str(error)], None, [], [], None
    except requests.exceptions.Timeout:
        return ['El servidor tardó demasiado en responder.'], None, [], [], None
    except requests.exceptions.RequestException:
        return ['No se pudo conectar con el servidor.'], None, [], [], None
