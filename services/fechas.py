from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def zona_iana(nombre):
    if not isinstance(nombre, str) or not nombre:
        return None
    try:
        return ZoneInfo(nombre)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def fecha_local(valor, zona=None, *, dispositivo=False):
    if isinstance(valor, str):
        valor = datetime.fromisoformat(valor)
    if not isinstance(valor, datetime):
        raise ValueError("Se esperaba una fecha y hora")
    if isinstance(zona, str):
        zona = zona_iana(zona)
    if valor.utcoffset() is None:
        # Sin offset se conserva la hora escrita, sin adivinar el instante.
        return valor
    if zona is not None or dispositivo:
        return valor.astimezone(zona)
    return valor


def mostrar_fecha_hora(valor, zona=None, *, formato="%d/%m/%Y %H:%M", dispositivo=False):
    try:
        return fecha_local(valor, zona, dispositivo=dispositivo).strftime(formato)
    except (ValueError, OverflowError):
        return "—"


def mostrar_fecha(valor):
    try:
        fecha = valor if isinstance(valor, date) else date.fromisoformat(valor)
        return fecha.strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return "—"
