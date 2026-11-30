from kivy.metrics import dp
from kivy.uix.image import AsyncImage
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from views.componentes import tarjeta, boton_contorno, mostrar_dialogo
from views.estilos import AZUL, GRIS_TEXTO


def tarjeta_establecimiento(datos):
    nombre = datos.get('nombre') or 'Establecimiento'
    categoria = (datos.get('categoria') or {}).get('nombre', '')
    ubicacion = ', '.join(datos[k] for k in ('ciudad', 'region') if datos.get(k))
    imagen = datos.get('logo_url')
    caja = tarjeta()
    if imagen and imagen.startswith(('http://', 'https://')):
        caja.add_widget(AsyncImage(source=imagen, size_hint_y=None, height=dp(100)))
    caja.add_widget(MDLabel(text=nombre, bold=True, adaptive_height=True))
    caja.add_widget(MDLabel(text=' · '.join(filter(None, (categoria, ubicacion))), adaptive_height=True, theme_text_color='Custom', text_color=GRIS_TEXTO))
    caja.add_widget(boton_contorno('Ver información', AZUL, lambda *_: mostrar_dialogo(nombre, datos.get('descripcion') or 'Sin descripción disponible.')))
    return caja
