"""
Widgets reutilizables de la interfaz (solo presentación, sin lógica de negocio).
Así cada pantalla arma su vista con las mismas piezas y el estilo queda en un solo lugar.
"""
from kivy.metrics import dp
from kivy.core.text import Label as MedidorTexto
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.image import Image
from kivy.uix.modalview import ModalView
from kivymd.uix.anchorlayout import MDAnchorLayout
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonIcon, MDButtonText, MDIconButton
from kivymd.uix.dialog import MDDialog, MDDialogButtonContainer, MDDialogHeadlineText, MDDialogSupportingText
from kivymd.uix.label import MDLabel, MDIcon
from kivymd.uix.progressindicator import MDCircularProgressIndicator
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText, MDTextFieldLeadingIcon

from services.tareas import ejecutar_tarea
from views.estilos import AZUL, AZUL_SUAVE, BLANCO, BORDE, GRIS_ICONO, GRIS_TEXTO, ALTO_BARRA, ANCHO_MAXIMO, LOGO, LOGO_BLANCO


# ---------- estructura ----------

def logo(tamano=64, fuente=LOGO):
    return Image(source=fuente, size_hint=(None, None), size=(dp(tamano), dp(tamano)),
                 pos_hint={"center_x": 0.5, "center_y": 0.5})


def banner(texto, subtitulo="", accion=None):
    """Barra superior con el logo, el título, un subtítulo opcional y, si se pasa
    `accion`, un botón para recargar a la derecha."""
    barra = MDBoxLayout(size_hint_y=None, height=ALTO_BARRA, md_bg_color=AZUL,
                        padding=(dp(12), dp(8)), spacing=dp(12))
    barra.add_widget(logo(40, LOGO_BLANCO))
    textos = MDBoxLayout(orientation="vertical", adaptive_height=True, pos_hint={"center_y": 0.5})
    textos.add_widget(MDLabel(text=texto, adaptive_height=True, bold=True, font_style="Title",
                              role="large", theme_text_color="Custom", text_color=BLANCO))
    if subtitulo:
        textos.add_widget(MDLabel(text=subtitulo, adaptive_height=True, font_style="Body", role="small",
                                  theme_text_color="Custom", text_color=(1, 1, 1, 0.75)))
    barra.add_widget(textos)
    if accion:
        barra.add_widget(MDIconButton(icon="refresh", theme_icon_color="Custom", icon_color=BLANCO,
                                      pos_hint={"center_y": 0.5}, on_release=lambda *args: accion()))
    return barra


def ajustar_ancho(caja):
    """Centra el contenido con un ancho máximo para que se vea bien en pantallas grandes."""
    def ajustar(*args):
        lado = max(dp(16), (caja.width - ANCHO_MAXIMO) / 2)
        caja.padding = (lado, dp(20), lado, dp(20))
    caja.bind(width=ajustar)
    ajustar()


def icono_grande(icono, tamano=70):
    return MDButtonIcon(icon=icono, pos_hint={"center_x": 0.5},
                        theme_icon_color="Custom", icon_color=GRIS_ICONO,
                        theme_font_size="Custom", font_size=dp(tamano))


class TarjetaPulsable(ButtonBehavior, MDBoxLayout):
    def on_state(self, _, estado):
        self.md_bg_color = BORDE if estado == "down" else self.color_base


def tarjeta(*widgets, color=AZUL_SUAVE, accion=None):
    """Recuadro de presentación con una acción opcional sobre toda su superficie."""
    tipo = TarjetaPulsable if accion is not None else MDBoxLayout
    card = tipo(orientation="vertical", adaptive_height=True, padding=dp(16), spacing=dp(8),
                md_bg_color=color, radius=[dp(14)], line_color=BORDE)
    if accion is not None:
        card.color_base = color
        card.bind(on_release=accion)
    for widget in widgets:
        card.add_widget(widget)
    return card


def fila_dato(icono, titulo, valor_label):
    """Fila 'icono  Título / valor'. `valor_label` es un MDLabel que la vista actualiza."""
    fila = MDBoxLayout(adaptive_height=True, spacing=dp(12))
    fila.add_widget(MDIcon(icon=icono, theme_text_color="Custom", text_color=AZUL,
                           pos_hint={"center_y": 0.5}))
    textos = MDBoxLayout(orientation="vertical", adaptive_height=True)
    textos.add_widget(MDLabel(text=titulo, adaptive_height=True, font_style="Label", role="medium",
                              theme_text_color="Custom", text_color=GRIS_TEXTO))
    textos.add_widget(valor_label)
    fila.add_widget(textos)
    return fila


def fila_icono(icono, texto, color=AZUL):
    """Fila simple 'icono  texto' de una sola línea."""
    fila = MDBoxLayout(adaptive_height=True, spacing=dp(10))
    fila.add_widget(MDIcon(icon=icono, theme_text_color="Custom", text_color=color,
                           theme_font_size="Custom", font_size=dp(18), pos_hint={"center_y": 0.5}))
    fila.add_widget(MDLabel(text=texto, adaptive_height=True, font_style="Body", role="medium",
                            pos_hint={"center_y": 0.5}))
    return fila


def chip(texto, color):
    """Etiqueta pequeña con fondo de color (por ejemplo, el estado de una reserva)."""
    caja = MDBoxLayout(adaptive_size=True, padding=(dp(10), dp(4)), md_bg_color=color,
                       radius=[dp(10)], pos_hint={"center_y": 0.5})
    caja.add_widget(MDLabel(text=texto, adaptive_size=True, font_style="Label", role="medium",
                            bold=True, theme_text_color="Custom", text_color=BLANCO))
    return caja


def estado_vacio(icono, titulo, texto):
    """Mensaje centrado para cuando una lista no tiene elementos."""
    caja = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8),
                       padding=(0, dp(60), 0, 0))
    caja.add_widget(icono_grande(icono, tamano=64))
    caja.add_widget(MDLabel(text=titulo, halign="center", bold=True, adaptive_height=True))
    caja.add_widget(MDLabel(text=texto, halign="center", adaptive_height=True,
                            font_style="Body", role="medium",
                            theme_text_color="Custom", text_color=GRIS_TEXTO))
    return caja


def indicador(icono, color, numero_label, texto):
    """Columna 'icono / número / texto' para resúmenes. `numero_label` lo actualiza la vista."""
    columna = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(2))
    columna.add_widget(MDIcon(icon=icono, theme_text_color="Custom", text_color=color,
                              pos_hint={"center_x": 0.5}))
    columna.add_widget(numero_label)
    columna.add_widget(MDLabel(text=texto, halign="center", adaptive_height=True,
                               font_style="Label", role="small",
                               theme_text_color="Custom", text_color=GRIS_TEXTO))
    return columna


# ---------- filtros ----------

class _ChipFiltro(ButtonBehavior, MDBoxLayout):
    """Chip que se puede tocar (los chips de `chip()` solo muestran información)."""


class BarraFiltros(MDScrollView):
    """Fila de chips con desplazamiento horizontal donde se elige una sola opción.
    `al_cambiar(valor)` se llama cuando el usuario toca otra opción."""

    def __init__(self, al_cambiar, **kwargs):
        super().__init__(do_scroll_x=True, do_scroll_y=False, bar_width=0,
                         size_hint_y=None, height=dp(44), **kwargs)
        self.al_cambiar = al_cambiar
        self.valor = None
        self._chips = {}
        self._fila = MDBoxLayout(adaptive_width=True, spacing=dp(8), padding=(dp(2), dp(4)))
        self.add_widget(self._fila)

    def establecer(self, opciones, valor=None):
        """`opciones` es una lista de (texto, valor). No dispara `al_cambiar`."""
        self._fila.clear_widgets()
        self._chips = {}
        for texto, clave in opciones:
            etiqueta = MDLabel(text=texto, adaptive_size=True, font_style="Label", role="large",
                               pos_hint={"center_y": 0.5}, theme_text_color="Custom")
            chip_filtro = _ChipFiltro(size_hint=(None, None), height=dp(36), padding=(dp(14), 0),
                                      radius=[dp(18)], line_color=BORDE,
                                      on_release=lambda _, v=clave: self.seleccionar(v))
            chip_filtro.add_widget(etiqueta)
            chip_filtro.bind(minimum_width=chip_filtro.setter("width"))
            self._fila.add_widget(chip_filtro)
            self._chips[clave] = (chip_filtro, etiqueta)
        self.seleccionar(valor, notificar=False)

    def seleccionar(self, valor, notificar=True):
        if valor not in self._chips:
            valor = next(iter(self._chips), None)
        cambio = valor != self.valor
        self.valor = valor
        for clave, (caja, etiqueta) in self._chips.items():
            activo = clave == valor
            caja.md_bg_color = AZUL if activo else BLANCO
            etiqueta.text_color = BLANCO if activo else GRIS_TEXTO
            etiqueta.bold = activo
        if notificar and cambio:
            self.al_cambiar(valor)


# ---------- campos y botones ----------

def campo_texto(hint, icono, password=False):
    """Campo con contorno, ícono a la izquierda y el azul de la marca al enfocarlo."""
    return MDTextField(MDTextFieldLeadingIcon(icon=icono),
                       MDTextFieldHintText(text=hint),
                       mode="outlined", password=password, multiline=False,
                       theme_line_color="Custom", line_color_normal=BORDE, line_color_focus=AZUL)


def visible_en_scroll(control, scroll):
    """Comprueba que el centro del control esté dentro de la zona visible."""
    if control.get_root_window() is None:
        return False
    x, y = control.to_window(*control.center)
    izquierda, abajo = scroll.to_window(*scroll.pos)
    return izquierda < x < izquierda + scroll.width and abajo < y < abajo + scroll.height


def boton_principal(texto, accion, icono=None):
    """Botón azul relleno de ancho completo (acción principal de la pantalla)."""
    return BotonAncho(texto, AZUL, accion, icono, relleno=True)


class BotonAncho(MDButton):
    """Botón de ancho flexible con altura fija para los contenedores adaptativos."""

    def __init__(self, texto, color, accion, icono=None, *, relleno=False, **kwargs):
        color_contenido = BLANCO if relleno else color
        self.etiqueta = MDButtonText(
            text=texto, theme_text_color="Custom", text_color=color_contenido,
            adaptive_size=False, adaptive_width=False, adaptive_height=True,
            size_hint=(None, None), halign="center", shorten=True,
            shorten_from="right", max_lines=1,
        )
        self.icono = MDButtonIcon(
            icon=icono, theme_icon_color="Custom", icon_color=color_contenido,
        ) if icono else None
        partes = (self.icono, self.etiqueta) if self.icono else (self.etiqueta,)
        self.color_accion = color
        sin_fondo = (0, 0, 0, 0)
        super().__init__(
            *partes, style="filled" if relleno else "outlined",
            theme_width="Custom", theme_height="Custom", size_hint=(1, None), height=dp(48),
            theme_bg_color="Custom", md_bg_color=color if relleno else sin_fondo,
            theme_line_color="Custom", line_color=sin_fondo if relleno else color,
            on_release=accion, **kwargs,
        )
        self.bind(width=self.adjust_pos, state=self.actualizar_color, disabled=self.actualizar_color)
        if self.icono:
            self.etiqueta.bind(text=self.adjust_pos, font_size=self.adjust_pos, font_name=self.adjust_pos)
        self.adjust_pos()
        self.actualizar_color()

    def adjust_pos(self, *_):
        margen = dp(12)
        ancho = max(0, self.width - margen * 2)
        izquierda = margen
        if self.icono:
            espacio_icono = self.icono.width + dp(8)
            medidor = MedidorTexto(font_size=self.etiqueta.font_size, font_name=self.etiqueta.font_name)
            ancho_texto = medidor.get_extents(self.etiqueta.text)[0] + dp(2)
            ancho = min(max(0, ancho - espacio_icono), ancho_texto)
            self.icono.x = max(margen, (self.width - ancho - espacio_icono) / 2)
            izquierda = self.icono.x + espacio_icono
        self.etiqueta.x = izquierda
        self.etiqueta.width = ancho
        self.etiqueta.text_size = (ancho, None)

    def actualizar_color(self, *_):
        pulsado = self.state == "down" and not self.disabled
        rojo, verde, azul, alfa = self.color_accion
        if self.disabled:
            self.etiqueta.disabled_color = GRIS_TEXTO
            if self.icono:
                self.icono.disabled_color = GRIS_TEXTO
        if self.style == "filled":
            self.md_bg_color = BORDE if self.disabled else (
                (rojo * 0.85, verde * 0.85, azul * 0.85, alfa) if pulsado else self.color_accion
            )
        else:
            self.line_color = (*GRIS_TEXTO[:3], 0.42) if self.disabled else self.color_accion
            self.md_bg_color = (rojo, verde, azul, 0.12 if pulsado else 0)


def boton_contorno(texto, color, accion, icono=None):
    """Botón de ancho completo solo con borde (acción secundaria)."""
    return BotonAncho(texto, color, accion, icono)


def boton_enlace(texto, accion):
    """Botón de solo texto, para enlaces como '¿No tienes cuenta? Regístrate'."""
    return MDButton(MDButtonText(text=texto, theme_text_color="Custom", text_color=AZUL),
                    style="text", pos_hint={"center_x": 0.5}, on_release=accion)


# ---------- carga ----------

def ejecutar_con_carga(tarea, al_completar, al_error, texto="Cargando..."):
    """Igual que ejecutar_tarea, pero muestra una ventana de carga mientras espera al backend."""
    ventana = ModalView(auto_dismiss=False, size_hint=(None, None), size=(dp(200), dp(130)),
                        background="", background_color=(0, 0, 0, 0))
    caja = MDBoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12),
                       md_bg_color=BLANCO, radius=[dp(16)])
    centro = MDAnchorLayout()
    centro.add_widget(MDCircularProgressIndicator(size_hint=(None, None), size=(dp(40), dp(40)),
                                                  color=AZUL))
    caja.add_widget(centro)
    caja.add_widget(MDLabel(text=texto, halign="center", adaptive_height=True))
    ventana.add_widget(caja)
    ventana.open()

    def completar(resultado):
        ventana.dismiss()
        al_completar(resultado)

    def fallar(mensaje):
        ventana.dismiss()
        al_error(mensaje)

    ejecutar_tarea(tarea, completar, fallar)


# ---------- diálogos ----------

def mostrar_dialogo(titulo, texto, botones=None):
    """
    Abre un MDDialog. `botones` es una lista de (texto, accion); cada botón cierra
    el diálogo y luego ejecuta su accion (o solo cierra si accion es None).
    Por defecto muestra un único botón "ENTENDIDO".
    """
    botones = botones or [("ENTENDIDO", None)]
    referencia = {}  # el diálogo se crea después de los botones

    def crear_al_presionar(accion):
        def al_presionar(*args):
            referencia["dialogo"].dismiss()
            if accion is not None:
                accion()
        return al_presionar

    contenedor = MDDialogButtonContainer(spacing="8dp")
    for texto_boton, accion in botones:
        contenedor.add_widget(MDButton(MDButtonText(text=texto_boton, theme_text_color="Custom",
                                                    text_color=AZUL), style="text",
                                       on_release=crear_al_presionar(accion)))

    dialogo = MDDialog(MDDialogHeadlineText(text=titulo),
                       MDDialogSupportingText(text=texto),
                       contenedor)
    referencia["dialogo"] = dialogo
    dialogo.open()
    return dialogo
