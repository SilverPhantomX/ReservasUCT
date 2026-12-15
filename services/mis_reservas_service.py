"""
Servicio de "Mis reservas" del cliente: listar, ver el detalle y cancelar.

Separa las reservas en próximas e historial, normaliza los estados y habla con el backend.
Las rutas están en las constantes de abajo para ajustarlas en un solo lugar si el backend cambia.
"""
import unicodedata
from datetime import datetime, timezone

import requests

from services.api_client import extraer_detalle_error
from services.logging_seguro import logger
from services.reserva_service import (
    formatear_fecha_hora_iso,
    formatear_precio,
    parsear_iso_local,
)

# ---------- rutas del backend ----------
RUTA_MIS_RESERVAS = "/reservas/mis-reservas"
RUTA_DETALLE_RESERVA = "/reservas/mis-reservas/{id_reserva}"
RUTA_CANCELAR_RESERVA = RUTA_DETALLE_RESERVA + "/cancelar"

TAMANO_PAGINA = 20      # tamaño de página habitual del backend (el mismo que usa /establecimientos)
MAX_PAGINAS = 10        # tope de seguridad al pedir todas las reservas

MSG_SESION = "Tu sesión expiró. Vuelve a iniciar sesión."
MSG_TIMEOUT = "El servidor tardó demasiado en responder."
MSG_CONEXION = "No se pudo conectar con el servidor."
MSG_CANCELAR = "No se pudo cancelar la reserva. Intenta nuevamente."
RESTRICCIONES_CANCELACION = {
    "La reserva ya tiene un ingreso registrado",
    "La reserva no se puede cancelar en su estado actual",
    "La reserva ha expirado",
    "La reserva ya comenzó",
    "Configuración no disponible",
    "El establecimiento no permite cancelaciones",
    "Se superó el plazo permitido para cancelar",
}

# ---------- estados ----------
ESTADOS_ACTIVOS = ("pendiente", "confirmada")
ETIQUETAS_ESTADO = {
    "pendiente": "Pendiente",
    "confirmada": "Confirmada",
    "cancelada": "Cancelada",
    "finalizada": "Finalizada",
    "rechazada": "Rechazada",
    "no_asistio": "No asistió",
    "expirada": "Expirada",
}


def normalizar_estado(estado):
    """'No asistió' -> 'no_asistio', 'Confirmada' -> 'confirmada'."""
    texto = unicodedata.normalize("NFD", str(estado or ""))
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return texto.strip().lower().replace(" ", "_")


def etiqueta_estado(estado):
    clave = normalizar_estado(estado)
    return ETIQUETAS_ESTADO.get(clave) or (str(estado).strip().capitalize() if estado else "Sin estado")


def es_activa(reserva):
    return normalizar_estado(reserva.get("estado")) in ESTADOS_ACTIVOS


def _a_datetime(texto):
    try:
        return datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _ahora_como(dt):
    """Hora actual comparable con `dt` (con o sin zona horaria)."""
    return datetime.now(timezone.utc) if dt.tzinfo else datetime.now()


def es_proxima(reserva):
    """Reserva vigente (pendiente o confirmada) que todavía no termina."""
    if not es_activa(reserva):
        return False
    termino = _a_datetime(reserva.get("fecha_termino")) or _a_datetime(reserva.get("fecha_inicio"))
    if termino is None:
        return True
    return termino >= _ahora_como(termino)


def puede_cancelar(reserva):
    """Se puede cancelar si está vigente y todavía no parte. El backend valida además
    las reglas del establecimiento (plazo mínimo, si permite cancelación, etc.)."""
    if not es_activa(reserva):
        return False
    inicio = _a_datetime(reserva.get("fecha_inicio"))
    if inicio is None:
        return True
    return inicio > _ahora_como(inicio)


def muestra_codigo(reserva):
    """El código de acceso solo sirve mientras la reserva está vigente."""
    return bool(reserva.get("codigo_acceso")) and es_proxima(reserva)


def _clave_inicio(reserva):
    inicio = _a_datetime(reserva.get("fecha_inicio"))
    if inicio is None:
        return 0.0
    if inicio.tzinfo is None:
        inicio = inicio.replace(tzinfo=timezone.utc)
    return inicio.timestamp()


def separar_reservas(reservas):
    """Devuelve (proximas, historial). Próximas: la más cercana primero. Historial: la más reciente primero."""
    proximas = sorted((r for r in reservas if es_proxima(r)), key=_clave_inicio)
    historial = sorted((r for r in reservas if not es_proxima(r)), key=_clave_inicio, reverse=True)
    return proximas, historial


def filtrar_por_estado(reservas, estado):
    """`estado` es una clave normalizada ('confirmada', ...) o None para no filtrar."""
    if not estado:
        return list(reservas)
    return [r for r in reservas if normalizar_estado(r.get("estado")) == estado]


# ---------- presentación ----------

def resumir_reserva(reserva):
    """Textos listos para mostrar en la tarjeta o el detalle de una reserva."""
    est = reserva.get("establecimiento") or {}
    srv = reserva.get("servicio") or {}
    rec = reserva.get("recurso") or {}
    zona = est.get("zona_horaria")
    try:
        inicio = parsear_iso_local(reserva["fecha_inicio"], zona)
        fecha = inicio.strftime("%d/%m/%Y")
        termino = parsear_iso_local(reserva["fecha_termino"], zona)
        fin = f"{termino:%H:%M}" if termino.date() == inicio.date() else f"{termino:%d/%m/%Y %H:%M}"
        horario = f"{inicio:%H:%M} – {fin}"
    except (KeyError, TypeError, ValueError, AttributeError):
        fecha, horario = "Fecha no disponible", ""
    nombre_recurso = rec.get("nombre") or ""
    if nombre_recurso and rec.get("tipo"):
        nombre_recurso = f"{nombre_recurso} ({rec['tipo']})"
    return {
        "id": reserva.get("id_reserva"),
        "establecimiento": est.get("nombre") or "Establecimiento",
        "servicio": srv.get("nombre") or "Servicio",
        "recurso": nombre_recurso,
        "fecha": fecha,
        "horario": horario,
        "personas": reserva.get("cantidad_personas", 1),
        "precio": formatear_precio(reserva.get("precio", 0), reserva.get("moneda", "CLP")),
        "estado": etiqueta_estado(reserva.get("estado")),
        "ubicacion": ", ".join(est[k] for k in ("direccion", "ciudad") if est.get(k)),
        "expira": _expiracion(reserva, zona),
    }


def _expiracion(reserva, zona):
    if normalizar_estado(reserva.get("estado")) != "pendiente" or not reserva.get("fecha_expiracion"):
        return ""
    try:
        return formatear_fecha_hora_iso(reserva["fecha_expiracion"], zona)
    except (TypeError, ValueError):
        return ""


# ---------- backend ----------

def _extraer_lista(cuerpo):
    if isinstance(cuerpo, list):
        return cuerpo
    if isinstance(cuerpo, dict):
        for clave in ("items", "reservas", "resultados", "data"):
            if isinstance(cuerpo.get(clave), list):
                return cuerpo[clave]
    return []


def _fallo_comun(respuesta, defecto):
    """Interpreta las respuestas de error. Devuelve (errores, sesion_expirada)."""
    if respuesta is None or respuesta.status_code == 401:
        return [MSG_SESION], True
    if respuesta.status_code == 429:
        return ["Demasiados intentos. Espera un momento e intenta nuevamente."], False
    return [extraer_detalle_error(respuesta, defecto)], False


def listar_mis_reservas(sesion):
    """Pide todas las reservas del usuario. Devuelve (errores, reservas, sesion_expirada)."""
    try:
        reservas, vistos = [], set()
        for pagina in range(MAX_PAGINAS):
            respuesta = sesion.get(RUTA_MIS_RESERVAS, params={"desplazamiento": pagina * TAMANO_PAGINA} if pagina else None)
            if respuesta is None or respuesta.status_code != 200:
                if pagina == 0:
                    errores, expirada = _fallo_comun(respuesta, "No se pudieron cargar tus reservas.")
                    return errores, [], expirada
                break
            lote = _extraer_lista(respuesta.json())
            nuevas = [r for r in lote if r.get("id_reserva") not in vistos]
            vistos.update(r.get("id_reserva") for r in nuevas)
            reservas.extend(nuevas)
            # Sigue solo si la página vino llena y trajo reservas nuevas (si el backend no pagina, se corta aquí).
            if len(lote) < TAMANO_PAGINA or not nuevas:
                break
        return [], reservas, False
    except requests.exceptions.Timeout:
        return [MSG_TIMEOUT], [], False
    except (requests.exceptions.RequestException, ValueError):
        return [MSG_CONEXION], [], False


def obtener_reserva(sesion, id_reserva):
    """Consulta el detalle completo de una reserva. Devuelve (errores, reserva, sesion_expirada)."""
    try:
        respuesta = sesion.get(RUTA_DETALLE_RESERVA.format(id_reserva=id_reserva))
        if respuesta is None or respuesta.status_code != 200:
            if respuesta is not None and respuesta.status_code == 404:
                return ["No se encontró la reserva."], None, False
            errores, expirada = _fallo_comun(respuesta, "No se pudo cargar la reserva.")
            return errores, None, expirada
        return [], respuesta.json(), False
    except requests.exceptions.Timeout:
        return [MSG_TIMEOUT], None, False
    except (requests.exceptions.RequestException, ValueError):
        return [MSG_CONEXION], None, False


def detalle_cancelado(respuesta, id_reserva):
    if respuesta is not None and respuesta.status_code == 200:
        try:
            reserva = respuesta.json()
        except ValueError:
            return None
        if (isinstance(reserva, dict) and reserva.get("id_reserva") == id_reserva
                and reserva.get("estado") == "Cancelada"):
            return reserva
    return None


def cancelar_reserva(sesion, id_reserva, *, motivo=None):
    """Solicita la cancelación. Devuelve (errores, reserva_actualizada_o_None, sesion_expirada)."""
    if getattr(sesion, "acceso_local", lambda: False)() or getattr(sesion, "sin_api", False) is True:
        return ["Conéctate a Internet para cancelar la reserva."], None, False
    try:
        datos = {"motivo_cancelacion": motivo} if motivo is not None else {}
        respuesta = sesion.patch(RUTA_CANCELAR_RESERVA.format(id_reserva=id_reserva), datos=datos)
        if respuesta is None or respuesta.status_code == 401:
            return [MSG_SESION], None, True
        estado = respuesta.status_code
        if estado == 200:
            reserva = detalle_cancelado(respuesta, id_reserva)
            if reserva is not None:
                return [], reserva, False
            logger.warning("Cancelación HTTP PATCH area=reservas error=respuesta_invalida")
            return ["No se pudo verificar la cancelación. Actualiza el detalle de la reserva."], None, False
        if estado == 409:
            detalle = extraer_detalle_error(respuesta, MSG_CANCELAR)
            mensaje = detalle if detalle in RESTRICCIONES_CANCELACION else "La reserva no admite la cancelación en este momento."
            return [mensaje], None, False
        mensajes = {
            403: "No tienes permiso para cancelar esta reserva.",
            404: "No se encontró la reserva.",
            422: "Los datos de la cancelación no son válidos.",
            429: "Demasiados intentos. Espera un momento e intenta nuevamente.",
        }
        return [mensajes.get(estado, MSG_CANCELAR)], None, False
    except requests.exceptions.Timeout:
        return [MSG_TIMEOUT], None, False
    except requests.exceptions.RequestException:
        return [MSG_CONEXION], None, False
