"""Colores, medidas y logo de Turtly: se cambian aquí y se aplican en todas las vistas."""
import os

from kivy.metrics import dp
from kivy.utils import get_color_from_hex

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
LOGO = os.path.join(ASSETS, "logo.png")
LOGO_BLANCO = os.path.join(ASSETS, "logo_blanco.png")   # versión para fondos de color (header)

AZUL = get_color_from_hex("#02a88a")         # color principal de Turtly (verde turquesa)
GUINDA = get_color_from_hex("#7B1D35")
VERDE = get_color_from_hex("#2e7d32")
NARANJO = get_color_from_hex("#ef6c00")
BLANCO = (1, 1, 1, 1)
FONDO = get_color_from_hex("#f5f7fa")         # fondo de las pantallas
BORDE = get_color_from_hex("#e3e8ef")
GRIS_ICONO = (0.25, 0.25, 0.25, 1)
GRIS_TEXTO = (0.45, 0.45, 0.45, 1)
AZUL_SUAVE = get_color_from_hex("#e6f6f3")   # versión clara del color principal (fondo de tarjetas)
GRIS_SUAVE = get_color_from_hex("#f2f2f2")   # fondo de tarjetas inactivas (historial)

ALTO_BARRA = dp(64)
ANCHO_MAXIMO = dp(480)   # ancho máximo del contenido en pantallas grandes

# Color de cada estado de reserva (clave normalizada: sin tildes, en minúsculas)
COLOR_ESTADO = {
    "pendiente": NARANJO,
    "confirmada": VERDE,
    "cancelada": GUINDA,
    "rechazada": GUINDA,
    "finalizada": GRIS_TEXTO,
    "expirada": GRIS_TEXTO,
    "no_asistio": NARANJO,
}
