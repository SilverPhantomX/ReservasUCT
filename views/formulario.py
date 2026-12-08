from kivymd.app import MDApp
from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton
from kivymd.uix.screen import MDScreen
from kivymd.uix.menu import MDDropdownMenu
from kivymd.uix.label import MDLabel
from kivymd.uix.button import MDButtonText
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText
from models.reserva_model import (SALAS, HORAS, MOTIVOS, MAX_ACOMPANANTES)
from kivy.utils import get_color_from_hex



from views.componentes import mostrar_dialogo

from views.estilos import AZUL  # color principal de Turtly
GUINDA = get_color_from_hex("#7B1D35")

class FormularioScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        caja = MDBoxLayout(orientation="vertical")
        caja.add_widget(self.crear_titulo("FORMULARIO DE RESERVA"))
        
        formulario = MDBoxLayout(orientation="vertical", adaptive_height=True, padding=dp(20), spacing=dp(14))
        self.campo_nombre = MDTextField(MDTextFieldHintText(text="Nombre completo"), mode="outlined")
        self.campo_correo = MDTextField(MDTextFieldHintText(text="Correo (ej: jperez@uct.cl)"), mode="outlined")
        formulario.add_widget(MDLabel(text="Vista provisional: no permite crear reservas.", halign="center", adaptive_height=True))
        formulario.add_widget(self.campo_nombre)
        formulario.add_widget(self.campo_correo)
        
        formulario.add_widget(self.crear_boton_menu("sala", "Elegir sala", SALAS))
        self.texto_fecha = MDButtonText(
            text="Fecha no seleccionada",
            pos_hint={
                "center_x": 0.5,
                "center_y": 0.5
            }
        )
    
        self.boton_fecha = MDButton(
            self.texto_fecha,
            style="outlined",
            theme_width="Custom",
            size_hint_x=1,
            on_release = self.ir_a_calendario
        )

        formulario.add_widget(self.boton_fecha)
        formulario.add_widget(self.crear_boton_menu("hora_inicio", "Elegir hora de inicio", HORAS))
        formulario.add_widget(self.crear_boton_menu("hora_termino", "Elegir hora de termino", HORAS))
        formulario.add_widget(self.crear_boton_menu("motivo", "Motivo de la reserva", MOTIVOS))
        formulario.add_widget(self.crear_boton_menu("acompanantes", "Acompañantes: 0", list(range(MAX_ACOMPANANTES + 1))))
        
        confirmar = self.crear_boton("CONFIRMAR RESERVA", GUINDA, lambda *_: None)
        confirmar.disabled = True
        formulario.add_widget(confirmar)
        formulario.add_widget(self.crear_boton("VER MIS RESERVAS", AZUL, self.ir_a_reservas))
        

        scroll = MDScrollView()
        scroll.add_widget(formulario)
        caja.add_widget(scroll)
        self.add_widget(caja)
        
    def crear_titulo(self, texto):
        barra = MDBoxLayout(size_hint_y=None, height=dp(70), md_bg_color=AZUL)
        barra.add_widget(MDLabel(text=texto, halign="center", bold=True, theme_text_color="Custom", text_color=(1, 1, 1, 1)))
        return barra
    
    def crear_boton(self, texto, color, accion):
        return MDButton(
            MDButtonText(text=texto, theme_text_color="Custom", text_color=(1, 1, 1, 1), pos_hint={"center_x": 0.5,"center_y": 0.5}),
            style="filled", theme_bg_color="Custom", md_bg_color=color, theme_width="Custom", size_hint_x=1, on_release=accion
        )

    def crear_boton_menu(self, campo, texto, opciones):
        texto_boton = MDButtonText(text=texto, pos_hint={"center_x": 0.5,"center_y": 0.5})
        boton = MDButton(texto_boton, style="outlined", theme_width="Custom", size_hint_x=1, disabled=True)
        return boton

    def ir_a_calendario(self, *args):
        self.manager.current = "calendario"

    def ir_a_reservas(self, *args):
        self.manager.current = "reservas"

    def recibir_fecha(self, fecha):
        self.texto_fecha.text = fecha

    def on_pre_enter(self, *args):
        usuario = MDApp.get_running_app().sesion.usuario or {}
        self.campo_nombre.text = usuario.get("nombre", "")
        self.campo_correo.text = usuario.get("correo", "")
