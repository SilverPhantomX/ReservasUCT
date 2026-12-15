"""Consulta de catálogo público con respaldo local de sólo lectura."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from threading import Lock

from requests.exceptions import ConnectionError, HTTPError, RequestException, SSLError, Timeout

from services.catalogo_local import CatalogoLocal, POR_PAGINA, establecimiento_publico, fecha_guardada
from services.categoria_service import obtener_categorias
from services.establecimiento_service import cargar_detalle_establecimiento, obtener_establecimientos, obtener_recursos_establecimiento
from services.fechas import zona_iana
from services.persistencia_local import ArchivoJSON
from services.reserva_service import obtener_disponibilidad
from services.portadas_locales import PortadasLocales
from services.preparacion_offline import Preparador


CAMPOS_RESERVA_PUBLICA = {
    "id_establecimiento", "id_servicio", "id_recurso", "nombre", "tipo", "capacidad",
    "fecha", "fecha_inicio", "fecha_termino", "zona_horaria", "modo_asignacion",
    "cantidad_personas", "cantidad_recursos_disponibles", "duracion_minutos", "intervalo_minutos",
    "precio", "moneda", "horarios", "recursos",
}


def proyectar_disponibilidad(datos):
    if isinstance(datos, list):
        return [proyectar_disponibilidad(item) for item in datos[:240]]
    if isinstance(datos, dict):
        return {k: proyectar_disponibilidad(v) for k, v in datos.items() if k in CAMPOS_RESERVA_PUBLICA}
    return datos[:190] if isinstance(datos, str) else datos


def horarios_guardados_para_dia(datos, fecha, reglas, zona_horaria):
    zona = zona_iana(datos.get("zona_horaria") or zona_horaria)
    instante = datetime.now(timezone.utc)
    minimo = instante + timedelta(minutes=reglas.get("anticipacion_minima_minutos", 0))
    maximo = instante + timedelta(days=reglas.get("anticipacion_maxima_dias", 30))
    horarios = []
    for horario in datos.get("horarios", []):
        try:
            inicio = datetime.fromisoformat(horario["fecha_inicio"])
            termino = datetime.fromisoformat(horario["fecha_termino"])
        except (KeyError, TypeError, ValueError):
            continue
        if inicio.utcoffset() is None or termino.utcoffset() is None:
            continue
        dia = inicio.astimezone(zona).date() if zona else inicio.date()
        if dia == fecha and minimo <= inicio <= maximo and termino > inicio:
            horarios.append(horario)
    return dict(datos, horarios=horarios)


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
        self.consultas = ArchivoJSON(directorio, "disponibilidad_publica.json")
        self.portadas = PortadasLocales(Path(directorio) / "portadas")
        self.preparador = Preparador(directorio, proyectar_disponibilidad, self._ficha_para_reanudar)
        self._lock_consultas = Lock()
        self._revisiones_disponibilidad = {}

    def _ficha_para_reanudar(self, sitio):
        try:
            return self.consultar_detalle(sitio)
        except CatalogoNoDisponible:
            return None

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

        self.local.guardar_detalle(establecimiento, servicios, reglas, imagenes)
        self.portadas.guardar(id_establecimiento, imagenes)
        return FichaCatalogo(establecimiento, servicios, imagenes, reglas)

    def _lista_guardada(self, nombre, categoria, offset, *, visitados=False):
        datos = self.local.leer()
        fichas = {}
        for registro in (() if visitados else datos["paginas"].values()):
            fecha = fecha_guardada(registro["fecha"])
            for establecimiento in registro["establecimientos"]:
                clave = establecimiento["id_establecimiento"]
                if clave not in fichas or fichas[clave][1] < fecha:
                    fichas[clave] = establecimiento, fecha
        for registro in datos["detalles"].values():
            establecimiento = registro["establecimiento"]
            clave = establecimiento["id_establecimiento"]
            fecha = fecha_guardada(registro["fecha"])
            if visitados and datetime.now(timezone.utc) - fecha > timedelta(days=30):
                continue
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
            fecha = fecha_guardada(ficha["fecha"])
            if datetime.now(timezone.utc) - fecha <= timedelta(days=30):
                return FichaCatalogo(ficha["establecimiento"], ficha["servicios"],
                                    ficha["imagenes"], ficha["reglas"], fecha)
        paginas = sorted(datos["paginas"].values(), key=lambda pagina: pagina["fecha"], reverse=True)
        for pagina in paginas:
            for establecimiento in pagina["establecimientos"]:
                if establecimiento["id_establecimiento"] == id_establecimiento:
                    preparada = CatalogoLocal.normalizar_detalle(self.preparador.leer(id_establecimiento).get("ficha"))
                    if preparada:
                        fecha = fecha_guardada(preparada["fecha"])
                        if datetime.now(timezone.utc) - fecha <= timedelta(days=30):
                            return FichaCatalogo(preparada["establecimiento"], preparada["servicios"],
                                                preparada["imagenes"], preparada["reglas"], fecha)
                    return FichaCatalogo(establecimiento, None, [], {}, fecha_guardada(pagina["fecha"]))
        raise CatalogoNoDisponible("El detalle no está guardado. Conéctate para consultarlo.")

    def _consulta_reserva(self, operacion, argumentos, funcion, *, offline):
        clave = json.dumps([operacion, *argumentos])
        ahora = datetime.now(timezone.utc)
        if offline:
            datos = self._copia_consulta(self.consultas.leer({}), clave, ahora)
            if datos is not None:
                return [], datos
            return ["No hay información guardada para esta selección."], None
        sitio = argumentos[0]
        with self._lock_consultas:
            revision = self._revisiones_disponibilidad.get(sitio, 0)
        errores, datos = funcion(*argumentos)
        if not errores and str(argumentos[0]) in self.local.leer()["detalles"]:
            copia = proyectar_disponibilidad(datos)
            def guardar(registros):
                registros = registros if isinstance(registros, dict) else {}
                registros.pop(clave, None)
                registros[clave] = {"fecha": ahora.isoformat(timespec="seconds"), "datos": copia}
                return dict(list(registros.items())[-120:])
            with self._lock_consultas:
                if operacion != "horarios" or revision == self._revisiones_disponibilidad.get(sitio, 0):
                    self.consultas.actualizar({}, guardar)
        return errores, datos

    def invalidar_disponibilidad_cancelada(self, reserva):
        establecimiento = reserva.get("establecimiento") or {}
        sitio = reserva.get("id_establecimiento") or establecimiento.get("id_establecimiento")
        zona = zona_iana(establecimiento.get("zona_horaria"))
        try:
            inicio = datetime.fromisoformat(reserva["fecha_inicio"])
            termino = datetime.fromisoformat(reserva["fecha_termino"])
        except (KeyError, TypeError, ValueError):
            return
        if type(sitio) is not int or sitio <= 0 or not zona or inicio.utcoffset() is None or termino.utcoffset() is None:
            return
        primero = inicio.astimezone(zona).date()
        ultimo = (termino.astimezone(timezone.utc) - timedelta(microseconds=1)).astimezone(zona).date()
        dias = {(primero + timedelta(days=n)).isoformat() for n in range((ultimo - primero).days + 1)}
        if not dias:
            return

        def quitar(registros):
            if not isinstance(registros, dict):
                return {}
            restantes = {}
            for clave, copia in registros.items():
                try:
                    operacion, lugar, _, fecha, *_ = json.loads(clave)
                except (ValueError, TypeError):
                    restantes[clave] = copia
                    continue
                if not (operacion == "horarios" and lugar == sitio and fecha in dias):
                    restantes[clave] = copia
            return restantes

        with self._lock_consultas:
            self._revisiones_disponibilidad[sitio] = self._revisiones_disponibilidad.get(sitio, 0) + 1
            if self.consultas.ruta.exists():
                self.consultas.actualizar({}, quitar)
        self.preparador.invalidar_dias(sitio, dias)

    @staticmethod
    def _copia_consulta(registros, clave, ahora):
        copia = registros.get(clave) if isinstance(registros, dict) else None
        fecha = fecha_guardada(copia.get("fecha")) if isinstance(copia, dict) else None
        if fecha and timedelta() <= ahora - fecha <= timedelta(days=7):
            datos = proyectar_disponibilidad(copia.get("datos"))
            if isinstance(datos, dict):
                datos["consultado_en"] = copia["fecha"]
            return datos
        return None

    def disponibilidad_guardada_por_dia(self, establecimiento, servicio, cantidad, recurso, desde, hasta, reglas):
        sitio = establecimiento["id_establecimiento"]
        zona = establecimiento.get("zona_horaria")
        plan = self.preparador.leer(sitio)
        exactas = self.consultas.leer({})
        ahora = datetime.now(timezone.utc)
        resultados = {}
        for n in range((hasta - desde).days + 1):
            dia = desde + timedelta(days=n)
            iso = dia.isoformat()
            datos = self.preparador.datos(sitio, servicio, dia=iso, cantidad=cantidad, recurso=recurso, plan=plan)
            if datos is None:
                clave = json.dumps(["horarios", sitio, servicio, iso, cantidad, recurso])
                datos = self._copia_consulta(exactas, clave, ahora)
            if isinstance(datos, dict) and isinstance(datos.get("horarios"), list):
                resultados[dia] = horarios_guardados_para_dia(datos, dia, reglas, zona)
        return resultados

    def recursos(self, establecimiento, servicio, cantidad, *, offline=False):
        if offline:
            recursos = self.preparador.datos(establecimiento, servicio, cantidad=cantidad)
            if recursos is not None:
                return [], recursos
        return self._consulta_reserva("recursos", (establecimiento, servicio, cantidad),
                                      obtener_recursos_establecimiento, offline=offline)

    def disponibilidad(self, establecimiento, servicio, fecha, cantidad, recurso, *, offline=False):
        if offline:
            preparada = self.preparador.datos(establecimiento, servicio, dia=fecha, cantidad=cantidad, recurso=recurso)
            if preparada is not None:
                return [], preparada
        errores, datos = self._consulta_reserva("horarios", (establecimiento, servicio, fecha, cantidad, recurso),
                                               obtener_disponibilidad, offline=offline)
        if offline and (errores or not isinstance(datos, dict) or not isinstance(datos.get("horarios"), list)):
            return ["La disponibilidad de este día no está guardada para esta selección."], None
        return errores, datos
