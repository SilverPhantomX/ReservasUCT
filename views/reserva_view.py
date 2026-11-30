from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton
from kivymd.uix.label import MDLabel
from kivymd.uix.button import MDButtonText
from kivy.metrics import dp
from kivymd.uix.scrollview import MDScrollView
from views.componentes import (
    banner,
    tarjeta,
    fila_icono,
    chip,
    estado_vacio,
    boton_contorno,
    mostrar_dialogo
)

from views.estilos import (
    AZUL,
    AZUL_SUAVE,
    GRIS_SUAVE,
    GRIS_TEXTO,
    GUINDA,
    VERDE
)


COLOR_ESTADO = {
    "Pendiente": AZUL,
    "Confirmada": VERDE,
    "Cancelada": GUINDA,
    "Finalizada": GRIS_TEXTO
}

class ReservaScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        caja = MDBoxLayout(orientation="vertical")
        caja.add_widget(banner("MIS RESERVAS"))
        
        self.lista = MDBoxLayout(orientation="vertical", adaptive_height=True, padding=dp(20), spacing=dp(10))
        scroll = MDScrollView()
        scroll.add_widget(self.lista)
        
        volver = MDBoxLayout(adaptive_height=True, padding=dp(20))
        volver.add_widget(self.crear_boton("VER FORMULARIO", AZUL, self.ir_a_formulario))
        
        caja.add_widget(scroll)
        caja.add_widget(volver)
        self.add_widget(caja)
        
    def on_enter(self, *args):
        self.lista.clear_widgets()
        self.lista.add_widget(estado_vacio("calendar-blank-outline", "Vista provisional", "Las reservas reales se conectarán al backend más adelante."))

    def crear_boton(self, texto, color, accion):
        return MDButton(
            MDButtonText(text=texto, theme_text_color="Custom",  text_color=(1, 1, 1, 1), pos_hint={"center_x": 0.5,"center_y": 0.5}),
            style="filled", theme_bg_color="Custom", md_bg_color=color, theme_width="Custom", size_hint_x=1, on_release=accion
        )
        
    def ir_a_formulario(self, *args):    
        self.manager.current = "formulario"
        
