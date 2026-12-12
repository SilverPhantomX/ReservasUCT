from datetime import datetime, date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import requests

from services.api_client import APIClient, extraer_detalle_error


def fecha_hoy_zona(zona_horaria=None):
    """Devuelve la fecha actual en la zona horaria del establecimiento (o local como respaldo)."""
    if zona_horaria:
        try:
            return datetime.now(ZoneInfo(zona_horaria)).date()
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return datetime.now().date()


def parsear_iso_local(fecha_iso, zona_horaria=None, tz_respaldo=None):
    """Convierte un timestamp ISO en datetime con la zona o desplazamiento local."""
    dt = datetime.fromisoformat(fecha_iso.replace("Z", "+00:00"))
    if zona_horaria:
        try:
            return dt.astimezone(ZoneInfo(zona_horaria))
        except (ZoneInfoNotFoundError, ValueError):
            pass
    if tz_respaldo is not None:
        return dt.astimezone(tz_respaldo)
    return dt


def formatear_hora_iso(fecha_iso, zona_horaria=None, tz_respaldo=None):
    return parsear_iso_local(fecha_iso, zona_horaria, tz_respaldo).strftime("%H:%M")


def formatear_fecha_hora_iso(fecha_iso, zona_horaria=None, tz_respaldo=None):
    return parsear_iso_local(fecha_iso, zona_horaria, tz_respaldo).strftime("%d/%m/%Y %H:%M")


def formatear_fecha_legible(fecha_valor):
    """Convierte 'YYYY-MM-DD' o date a 'DD/MM/YYYY'."""
    if isinstance(fecha_valor, date):
        return fecha_valor.strftime("%d/%m/%Y")
    if isinstance(fecha_valor, str) and "-" in fecha_valor:
        partes = fecha_valor[:10].split("-")
        if len(partes) == 3:
            return f"{partes[2]}/{partes[1]}/{partes[0]}"
    return str(fecha_valor or "")


def formatear_precio(precio, moneda="CLP"):
    try:
        valor = float(precio)
    except (TypeError, ValueError):
        return f"{precio} {moneda}".strip()
    if valor == 0:
        return "Gratis"
    if moneda == "CLP":
        return f"${int(round(valor)):,}".replace(",", ".") + " CLP"
    if valor.is_integer():
        return f"{int(valor):,}".replace(",", ".") + f" {moneda}"
    return f"{valor:,.2f} {moneda}"


def obtener_disponibilidad(id_establecimiento, id_servicio, fecha_iso, cantidad_personas=1, id_recurso=None):
    """Consulta los horarios disponibles para una fecha (YYYY-MM-DD).
    Devuelve (errores, datos)."""
    params = {
        "id_servicio": id_servicio,
        "fecha": fecha_iso,
        "cantidad_personas": cantidad_personas,
    }
    if id_recurso is not None:
        params["id_recurso"] = id_recurso
    try:
        respuesta = APIClient().get(
            f"/establecimientos/{id_establecimiento}/disponibilidad",
            params=params,
        )
        if respuesta.status_code != 200:
            return [extraer_detalle_error(respuesta, "No se pudo consultar la disponibilidad.")], None
        return [], respuesta.json()
    except requests.exceptions.Timeout:
        return ["El servidor tardó demasiado en responder."], None
    except requests.exceptions.RequestException:
        return ["No se pudo conectar con el servidor."], None


def crear_reserva(
    sesion,
    id_establecimiento,
    id_servicio,
    fecha_inicio_iso,
    cantidad_personas=1,
    id_recurso=None,
    motivo=None,
    observaciones=None,
):
    """Envía la creación de una reserva al backend y consulta su detalle completo.
    Devuelve (errores, reserva, sesion_expirada)."""
    payload = {
        "id_servicio": id_servicio,
        "fecha_inicio": fecha_inicio_iso,
        "cantidad_personas": cantidad_personas,
    }
    if id_recurso is not None:
        payload["id_recurso"] = id_recurso
    if motivo is not None and motivo.strip():
        payload["motivo"] = motivo.strip()
    if observaciones is not None and observaciones.strip():
        payload["observaciones"] = observaciones.strip()

    try:
        respuesta = sesion.post(
            f"/establecimientos/{id_establecimiento}/reservas",
            datos=payload,
        )
        if respuesta is None:
            return ["Tu sesión expiró. Vuelve a iniciar sesión."], None, True

        if respuesta.status_code == 401:
            return ["Tu sesión expiró. Vuelve a iniciar sesión."], None, True

        if respuesta.status_code == 429:
            return ["Demasiados intentos. Espera un momento e intenta nuevamente."], None, False

        if respuesta.status_code != 201:
            return [extraer_detalle_error(respuesta, "No se pudo crear la reserva.")], None, False

        reserva = respuesta.json()
        id_reserva = reserva.get("id_reserva")
        if id_reserva:
            try:
                detalle = sesion.get(f"/reservas/mis-reservas/{id_reserva}")
                if detalle is not None and detalle.status_code == 200:
                    datos = detalle.json()
                    if isinstance(datos, dict) and datos.get("id_reserva") == id_reserva:
                        reserva = datos
            except requests.exceptions.RequestException:
                pass
        return [], reserva, False

    except requests.exceptions.Timeout:
        return ["El servidor tardó demasiado en responder."], None, False
    except requests.exceptions.RequestException:
        return ["No se pudo conectar con el servidor."], None, False
