from kivy.metrics import dp
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from views.componentes import chip, fila_icono, tarjeta
from views.estilos import AZUL, BLANCO, GRIS_TEXTO
from views.portada import Portada, portada_publica

ALTO_IMAGEN = dp(150)


def _abrir_detalle(datos, guardado):
    sm = MDApp.get_running_app().sm
    detalle = sm.get_screen("detalle_establecimiento")
    detalle.seleccionar_establecimiento(datos, guardado=guardado)
    sm.current = "detalle_establecimiento"


def tarjeta_establecimiento(datos, *, guardado=False):
    nombre = datos.get('nombre') or 'Establecimiento'
    categoria = (datos.get('categoria') or {}).get('nombre', '')
    ubicacion = ', '.join(datos[k] for k in ('ciudad', 'region') if datos.get(k))
    descripcion = (datos.get('descripcion') or '').strip()
    if len(descripcion) > 110:
        descripcion = descripcion[:107].rstrip() + '...'
    def consultar():
        return portada_publica(datos["id_establecimiento"])

    encabezado = MDBoxLayout(adaptive_height=True, spacing=dp(8))
    encabezado.add_widget(MDLabel(text=nombre, bold=True, adaptive_height=True, font_style='Title', role='medium',
                                  pos_hint={'center_y': 0.5}))
    if categoria:
        encabezado.add_widget(chip(categoria, AZUL))

    partes = [Portada(size_hint_y=None, height=ALTO_IMAGEN, consultar=None if guardado else consultar), encabezado]
    if ubicacion:
        partes.append(fila_icono('map-marker-outline', ubicacion, GRIS_TEXTO))
    if descripcion:
        partes.append(MDLabel(text=descripcion, adaptive_height=True, font_style='Body', role='medium',
                              theme_text_color='Custom', text_color=GRIS_TEXTO))
    texto = 'Ver detalle guardado' if guardado else 'Ver detalle y reservar'
    partes.append(MDLabel(text=texto, halign="center", size_hint_y=None, height=dp(48),
                          theme_text_color="Custom", text_color=AZUL))
    return tarjeta(*partes, color=BLANCO, accion=lambda *_: _abrir_detalle(datos, guardado))
