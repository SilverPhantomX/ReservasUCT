"""Consulta de catálogo público con respaldo local de sólo lectura."""

from dataclasses import dataclass
from datetime import datetime

from requests.exceptions import ConnectionError, HTTPError, RequestException, SSLError, Timeout

from services.catalogo_local import CatalogoLocal, POR_PAGINA, establecimiento_publico, fecha_guardada
from services.categoria_service import obtener_categorias
from services.establecimiento_service import cargar_detalle_establecimiento, obtener_establecimientos


class CatalogoNoDisponible(Exception):
    pass


@dataclass(frozen=True)
class ListaCatalogo:
    establecimientos: list
    hay_mas: bool
    categorias: list | None = None
    actualizado_en: datetime | None = None


@dataclass(frozen=True)
class FichaCatalogo:
    establecimiento: dict
    servicios: list | None
    imagenes: list
    reglas: dict
    actualizado_en: datetime | None = None


def estado_http(error):
    return error.response.status_code if isinstance(error, HTTPError) and error.response is not None else None


def puede_usar_copia(error):
    return (
        isinstance(error, (ConnectionError, Timeout)) and not isinstance(error, SSLError)
    ) or estado_http(error) in (502, 503, 504)


class CatalogoService:
    def __init__(self, directorio):
        self.local = CatalogoLocal(directorio)

    def hay_guardado(self):
        datos = self.local.leer()
        return bool(datos["detalles"] or any(pagina["establecimientos"] for pagina in datos["paginas"].values()))

    def consultar_lista(self, nombre, categoria, offset, cargar_categorias, *, solo_guardado=False):
        if solo_guardado:
            return self._lista_guardada(nombre, categoria, offset)
        try:
            establecimientos = obtener_establecimientos(nombre, categoria, offset)
        except RequestException as error:
            if puede_usar_copia(error):
                return self._lista_guardada(nombre, categoria, 0)
            if estado_http(error) in (401, 403):
                self.local.descartar()
                raise CatalogoNoDisponible("El servidor no permite consultar el catálogo.") from None
            raise CatalogoNoDisponible("No se pudo cargar el catálogo.") from None
        except ValueError:
            raise CatalogoNoDisponible("El servidor devolvió un catálogo inválido.") from None
        if not isinstance(establecimientos, list) or not all(establecimiento_publico(item) for item in establecimientos):
            raise CatalogoNoDisponible("El servidor devolvió un catálogo inválido.")

        if not nombre and categoria is None:
            self.local.guardar_pagina(offset, establecimientos)

        categorias = None
        if cargar_categorias:
            try:
                opciones = obtener_categorias()
                if isinstance(opciones, list) and all(
                    isinstance(item, dict) and "nombre" in item and "id_categoria" in item for item in opciones
                ):
                    categorias = opciones
            except (RequestException, ValueError):
                pass
        return ListaCatalogo(establecimientos, len(establecimientos) >= POR_PAGINA, categorias)

    def consultar_detalle(self, id_establecimiento, *, solo_guardado=False):
        if solo_guardado:
            return self._detalle_guardado(id_establecimiento)
        try:
            establecimiento, imagenes, servicios, reglas = cargar_detalle_establecimiento(id_establecimiento)
        except RequestException as error:
            if puede_usar_copia(error):
                return self._detalle_guardado(id_establecimiento)
            codigo = estado_http(error)
            if codigo in (401, 403, 404, 410):
                self.local.descartar(id_establecimiento)
                raise CatalogoNoDisponible("El establecimiento ya no está disponible para consulta.") from None
            raise CatalogoNoDisponible("No se pudo cargar el establecimiento.") from None
        except ValueError:
            raise CatalogoNoDisponible("El servidor devolvió un detalle inválido.") from None
        if (
            not establecimiento_publico(establecimiento) or establecimiento["id_establecimiento"] != id_establecimiento
            or not isinstance(servicios, list) or not all(isinstance(item, dict) for item in servicios)
            or not isinstance(imagenes, list) or not isinstance(reglas, dict)
        ):
            raise CatalogoNoDisponible("El servidor devolvió un detalle inválido.")

        self.local.guardar_detalle(establecimiento, servicios)
        return FichaCatalogo(establecimiento, servicios, imagenes, reglas)

    def _lista_guardada(self, nombre, categoria, offset):
        datos = self.local.leer()
        fichas = {}
        for registro in datos["paginas"].values():
            fecha = fecha_guardada(registro["fecha"])
            for establecimiento in registro["establecimientos"]:
                clave = establecimiento["id_establecimiento"]
                if clave not in fichas or fichas[clave][1] < fecha:
                    fichas[clave] = establecimiento, fecha
        for registro in datos["detalles"].values():
            establecimiento = registro["establecimiento"]
            clave = establecimiento["id_establecimiento"]
            fecha = fecha_guardada(registro["fecha"])
            if clave not in fichas or fichas[clave][1] < fecha:
                fichas[clave] = establecimiento, fecha
        if not fichas:
            raise CatalogoNoDisponible("Todavía no hay datos guardados. Conéctate para cargar el catálogo.")

        categorias = {}
        coincidencias = []
        termino = nombre.strip().casefold()
        for establecimiento, fecha in fichas.values():
            datos_categoria = establecimiento.get("categoria", {})
            clave = datos_categoria.get("id_categoria")
            if clave is not None:
                categorias[clave] = datos_categoria
            if (categoria is None or clave == categoria) and termino in establecimiento["nombre"].casefold():
                coincidencias.append((establecimiento, fecha))
        coincidencias.sort(key=lambda ficha: (ficha[0]["nombre"].casefold(), ficha[0]["id_establecimiento"]))
        pagina = coincidencias[offset:offset + POR_PAGINA]
        return ListaCatalogo(
            [establecimiento for establecimiento, _ in pagina],
            len(coincidencias) > offset + POR_PAGINA,
            sorted(categorias.values(), key=lambda datos: datos["nombre"].casefold()),
            min(fecha for _, fecha in (pagina or fichas.values())),
        )

    def _detalle_guardado(self, id_establecimiento):
        datos = self.local.leer()
        ficha = datos["detalles"].get(str(id_establecimiento))
        if ficha is not None:
            return FichaCatalogo(
                ficha["establecimiento"], ficha["servicios"], [], {}, fecha_guardada(ficha["fecha"]),
            )
        paginas = sorted(datos["paginas"].values(), key=lambda pagina: pagina["fecha"], reverse=True)
        for pagina in paginas:
            for establecimiento in pagina["establecimientos"]:
                if establecimiento["id_establecimiento"] == id_establecimiento:
                    return FichaCatalogo(establecimiento, None, [], {}, fecha_guardada(pagina["fecha"]))
        raise CatalogoNoDisponible("El detalle no está guardado. Conéctate para consultarlo.")
