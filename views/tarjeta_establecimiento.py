from kivy.metrics import dp
from kivy.uix.image import AsyncImage
from kivymd.app import MDApp
from kivymd.uix.anchorlayout import MDAnchorLayout
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDIcon, MDLabel
from views.componentes import boton_principal, chip, fila_icono, tarjeta
from views.estilos import AZUL, AZUL_SUAVE, BLANCO, GRIS_ICONO, GRIS_TEXTO

ALTO_IMAGEN = dp(150)
CLAVES_IMAGEN = ('imagen_portada_url', 'portada_url', 'imagen_url', 'logo_url')


def _abrir_detalle(datos, guardado):
    sm = MDApp.get_running_app().sm
    detalle = sm.get_screen("detalle_establecimiento")
    detalle.seleccionar_establecimiento(datos, guardado=guardado)
    sm.current = "detalle_establecimiento"


def _url_imagen(datos):
    for clave in CLAVES_IMAGEN:
        url = str(datos.get(clave) or '')
        if url.startswith(('http://', 'https://')):
            return url
    return None


def _marcador_imagen():
    """Recuadro con un ícono para los establecimientos que no tienen imagen."""
    caja = MDAnchorLayout(size_hint_y=None, height=ALTO_IMAGEN, md_bg_color=AZUL_SUAVE, radius=[dp(10)])
    caja.add_widget(MDIcon(icon='store-outline', theme_text_color='Custom', text_color=GRIS_ICONO,
                           theme_font_size='Custom', font_size=dp(48)))
    return caja


def _imagen(url):
    """Imagen recortada para llenar el recuadro. Si no carga, el fondo queda del color suave."""
    contenedor = MDBoxLayout(size_hint_y=None, height=ALTO_IMAGEN, md_bg_color=AZUL_SUAVE, radius=[dp(10)])
    contenedor.add_widget(AsyncImage(source=url, fit_mode='cover'))
    return contenedor


def tarjeta_establecimiento(datos, *, guardado=False):
    nombre = datos.get('nombre') or 'Establecimiento'
    categoria = (datos.get('categoria') or {}).get('nombre', '')
    ubicacion = ', '.join(datos[k] for k in ('ciudad', 'region') if datos.get(k))
    descripcion = (datos.get('descripcion') or '').strip()
    if len(descripcion) > 110:
        descripcion = descripcion[:107].rstrip() + '...'
    url = _url_imagen(datos)

    encabezado = MDBoxLayout(adaptive_height=True, spacing=dp(8))
    encabezado.add_widget(MDLabel(text=nombre, bold=True, adaptive_height=True, font_style='Title', role='medium',
                                  pos_hint={'center_y': 0.5}))
    if categoria:
        encabezado.add_widget(chip(categoria, AZUL))

    partes = [_imagen(url) if url else _marcador_imagen(), encabezado]
    if ubicacion:
        partes.append(fila_icono('map-marker-outline', ubicacion, GRIS_TEXTO))
    if descripcion:
        partes.append(MDLabel(text=descripcion, adaptive_height=True, font_style='Body', role='medium',
                              theme_text_color='Custom', text_color=GRIS_TEXTO))
    texto = 'Ver detalle guardado' if guardado else 'Ver detalle y reservar'
    partes.append(boton_principal(texto, lambda *_: _abrir_detalle(datos, guardado)))
    return tarjeta(*partes, color=BLANCO)
