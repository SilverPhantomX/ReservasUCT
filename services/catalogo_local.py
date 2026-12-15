"""Proyección pública y de sólo lectura del catálogo en el dispositivo."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from services.persistencia_local import ArchivoJSON


POR_PAGINA = 20
MAX_PAGINAS = 10
MAX_DETALLES = 100
MAX_SERVICIOS = 100


def identificador(valor):
    return type(valor) is int and valor > 0


def texto(valor, maximo=160):
    return valor.strip()[:maximo] if isinstance(valor, str) else ""


def establecimiento_publico(datos):
    if not isinstance(datos, dict) or not identificador(datos.get("id_establecimiento")):
        return None
    if datos.get("activo") is not True or datos.get("publicado") is not True:
        return None
    nombre = texto(datos.get("nombre"))
    if not nombre:
        return None
    seguro = {
        "id_establecimiento": datos["id_establecimiento"],
        "nombre": nombre,
        "activo": True,
        "publicado": True,
    }
    for campo in ("ciudad", "region", "pais"):
        valor = texto(datos.get(campo))
        if valor:
            seguro[campo] = valor
    categoria = datos.get("categoria")
    if isinstance(categoria, dict) and identificador(categoria.get("id_categoria")):
        nombre_categoria = texto(categoria.get("nombre"))
        if nombre_categoria:
            seguro["categoria"] = {"id_categoria": categoria["id_categoria"], "nombre": nombre_categoria}
    return seguro


def servicio_publico(datos):
    if not isinstance(datos, dict):
        return None
    nombre = texto(datos.get("nombre"))
    duracion = datos.get("duracion_minutos")
    moneda = datos.get("moneda")
    if (
        not nombre or not identificador(duracion)
        or not isinstance(moneda, str) or len(moneda) != 3 or not moneda.isascii() or not moneda.isalpha()
    ):
        return None
    precio = datos.get("precio")
    if type(precio) not in (int, str, float) or len(str(precio)) > 24:
        return None
    try:
        valor = Decimal(str(precio))
    except InvalidOperation:
        return None
    if not valor.is_finite() or not 0 <= valor <= 10 ** 12:
        return None
    seguro = {"nombre": nombre, "duracion_minutos": duracion, "precio": str(valor), "moneda": moneda.upper()}
    if identificador(datos.get("id_servicio")):
        seguro["id_servicio"] = datos["id_servicio"]
    return seguro


REGLAS = {
    "confirmacion_automatica", "anticipacion_minima_minutos", "anticipacion_maxima_dias",
    "intervalo_reserva_minutos", "requiere_motivo", "permite_acompanantes", "modo_asignacion",
}


def portada_publica(imagenes):
    for imagen in imagenes:
        url = imagen.get("imagen_url", "")
        if imagen.get("es_portada") is not True or not isinstance(url, str):
            continue
        try:
            partes = urlsplit(url)
            if partes.scheme in {"http", "https"} and partes.hostname and not (
                partes.username or partes.query or partes.fragment
            ):
                return [{"es_portada": True, "imagen_url": url}]
        except ValueError:
            continue
    return []


def fecha_guardada(valor):
    if not isinstance(valor, str) or len(valor) > 32:
        return None
    try:
        fecha = datetime.fromisoformat(valor)
        return fecha if fecha.utcoffset() == timedelta(0) else None
    except ValueError:
        return None


def aviso_catalogo_guardado(fecha):
    antiguo = datetime.now(timezone.utc) - fecha >= timedelta(hours=24)
    estado = "Datos guardados desactualizados" if antiguo else "Datos guardados, vigencia sin verificar"
    return f"{estado}. Última actualización: {fecha.astimezone():%d/%m/%Y %H:%M}."


class CatalogoLocal:
    def __init__(self, directorio):
        self.archivo = ArchivoJSON(directorio, "catalogo_publico.json")

    def leer(self):
        return self._normalizar(self.archivo.leer({}))

    def guardar_pagina(self, desplazamiento, establecimientos):
        if desplazamiento not in range(0, POR_PAGINA * MAX_PAGINAS, POR_PAGINA):
            return
        fecha = datetime.now(timezone.utc).isoformat(timespec="seconds")
        pagina = self._pagina({"fecha": fecha, "establecimientos": establecimientos})
        if pagina is None:
            return

        def guardar(datos):
            clave = str(desplazamiento)
            datos["paginas"][clave] = pagina
            if len(establecimientos) < POR_PAGINA:
                # Se alcanzó el final en la fuente y las páginas siguientes quedaron invalidadas.
                for anterior in list(datos["paginas"]):
                    if int(anterior) > desplazamiento:
                        del datos["paginas"][anterior]
                if desplazamiento == 0:
                    ids = {str(item["id_establecimiento"]) for item in pagina["establecimientos"]}
                    for anterior in list(datos["detalles"]):
                        if anterior not in ids:
                            del datos["detalles"][anterior]

        self._actualizar(guardar)

    def guardar_detalle(self, establecimiento, servicios, reglas=None, imagenes=None):
        fecha = datetime.now(timezone.utc).isoformat(timespec="seconds")
        ficha = self.normalizar_detalle({"fecha": fecha, "establecimiento": establecimiento, "servicios": servicios,
                               "reglas": reglas or {}, "imagenes": imagenes or []})
        if ficha is None:
            return

        def guardar(datos):
            detalles = datos["detalles"]
            clave = str(ficha["establecimiento"]["id_establecimiento"])
            detalles.pop(clave, None)
            detalles[clave] = ficha
            if len(detalles) > MAX_DETALLES:
                del detalles[next(iter(detalles))]

        self._actualizar(guardar)

    def descartar(self, id_establecimiento=None):
        def quitar(datos):
            if id_establecimiento is None:
                datos["paginas"].clear()
                datos["detalles"].clear()
                return
            datos["detalles"].pop(str(id_establecimiento), None)
            for pagina in datos["paginas"].values():
                pagina["establecimientos"] = [
                    datos for datos in pagina["establecimientos"]
                    if datos["id_establecimiento"] != id_establecimiento
                ]

        self._actualizar(quitar)

    def _actualizar(self, operacion):
        def aplicar(datos):
            seguros = self._normalizar(datos)
            operacion(seguros)
            return seguros

        self.archivo.actualizar({}, aplicar)

    @staticmethod
    def _pagina(datos):
        if not isinstance(datos, dict) or not fecha_guardada(datos.get("fecha")):
            return None
        elementos = datos.get("establecimientos")
        if not isinstance(elementos, list):
            return None
        return {
            "fecha": datos["fecha"],
            "establecimientos": [
                seguro for elemento in elementos[:POR_PAGINA]
                if (seguro := establecimiento_publico(elemento)) is not None
            ],
        }

    @staticmethod
    def normalizar_detalle(datos):
        if not isinstance(datos, dict) or not fecha_guardada(datos.get("fecha")):
            return None
        original = datos.get("establecimiento")
        establecimiento = establecimiento_publico(original)
        servicios = datos.get("servicios")
        if establecimiento is None or not isinstance(servicios, list):
            return None
        if original.get("zona_horaria"):
            for campo in ("zona_horaria", "descripcion", "direccion"):
                valor = texto(original.get(campo), 1200)
                if valor:
                    establecimiento[campo] = valor
        reglas = datos.get("reglas", {})
        imagenes = datos.get("imagenes", [])
        return {
            "fecha": datos["fecha"],
            "establecimiento": establecimiento,
            "reglas": {k: v for k, v in reglas.items() if k in REGLAS and type(v) in (bool, int, str)}
                if isinstance(reglas, dict) else {},
            "imagenes": portada_publica([i for i in imagenes if isinstance(i, dict)]) if isinstance(imagenes, list) else [],
            "servicios": [
                seguro for servicio in servicios[:MAX_SERVICIOS]
                if (seguro := servicio_publico(servicio)) is not None
            ],
        }

    def _normalizar(self, datos):
        resultado = {"paginas": {}, "detalles": {}}
        if not isinstance(datos, dict):
            return resultado
        paginas = datos.get("paginas")
        if isinstance(paginas, dict):
            for offset in range(0, POR_PAGINA * MAX_PAGINAS, POR_PAGINA):
                clave = str(offset)
                if (pagina := self._pagina(paginas.get(clave))) is not None:
                    resultado["paginas"][clave] = pagina
        detalles = datos.get("detalles")
        if isinstance(detalles, dict):
            for datos in list(detalles.values())[-MAX_DETALLES:]:
                if (ficha := self.normalizar_detalle(datos)) is not None:
                    clave = str(ficha["establecimiento"]["id_establecimiento"])
                    resultado["detalles"][clave] = ficha
        return resultado
