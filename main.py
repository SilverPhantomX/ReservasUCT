from kivymd.app import MDApp
from kivy.core.window import Window
from kivymd.uix.screenmanager import MDScreenManager
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
from kivy.uix.screenmanager import NoTransition
from kivy.clock import Clock
from services.sesion import Sesion
from services.tareas import ejecutar_tarea
from views.login import LoginScreen
from views.registro import RegistroScreen
from views.inicio import InicioScreen
from views.detalle_establecimiento import DetalleEstablecimientoScreen
from views.calendario import Calendario
from views.formulario import FormularioScreen
from views.confirmacion_reserva import ConfirmacionReservaScreen
from views.reserva_view import ReservaScreen
from views.detalle_reserva import DetalleReservaScreen
from views.perfil_view import PerfilView
from views.barra_navegacion import BarraNavegacion
from kivymd.uix.boxlayout import MDBoxLayout
from views.componentes import logo
from kivy.utils import platform
from views.estilos import AZUL, FONDO, LOGO

if platform in ("win", "linux", "macosx"):
    Window.size = (400, 600)

class MiApp(MDApp):
    def build(self):
        self.title = 'Turtly'
        self.icon = LOGO
        self.theme_cls.primary_palette = "Lightseagreen"   # diálogos y campos con el tono de Turtly
        Window.clearcolor = FONDO
        self.sesion = Sesion()
        sm = MDScreenManager(transition=NoTransition())
        carga = MDScreen(name='carga')
        columna = MDBoxLayout(orientation='vertical', adaptive_height=True, pos_hint={'center_y': 0.5})
        columna.add_widget(logo(120))
        columna.add_widget(MDLabel(text='Cargando Turtly...', halign='center', adaptive_height=True,
                                   theme_text_color='Custom', text_color=AZUL))
        carga.add_widget(columna)
        sm.add_widget(carga)
        sm.add_widget(LoginScreen(name='login'))
        sm.add_widget(RegistroScreen(name='registro'))
        sm.add_widget(InicioScreen(name='inicio'))
        sm.add_widget(DetalleEstablecimientoScreen(name='detalle_establecimiento'))
        sm.add_widget(Calendario(name='calendario'))
        sm.add_widget(FormularioScreen(name='formulario'))
        sm.add_widget(ConfirmacionReservaScreen(name='confirmacion_reserva'))
        sm.add_widget(ReservaScreen(name='reservas'))
        sm.add_widget(DetalleReservaScreen(name='detalle_reserva'))
        sm.add_widget(PerfilView(name='perfil'))
        sm.current = 'carga'
        self.sm = sm
        self.barra = BarraNavegacion(sm)
        raiz = MDBoxLayout(orientation='vertical')
        raiz.add_widget(sm)
        raiz.add_widget(self.barra)
        return raiz

    def on_start(self):
        Clock.schedule_once(self.restaurar_sesion, 0.5)

    def restaurar_sesion(self, dt):
        ejecutar_tarea(self.sesion.restaurar, self.resultado_restauracion, self.error_restauracion)

    def resultado_restauracion(self, errores):
        self.sm.current = 'login' if errores else 'inicio'

    def error_restauracion(self, mensaje):
        self.sm.current = 'login'

if __name__ == '__main__':
    MiApp().run()
