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
from views.calendario import Calendario
from views.formulario import FormularioScreen
from views.reserva_view import ReservaScreen
from views.perfil_view import PerfilView
from views.barra_navegacion import BarraNavegacion
from kivymd.uix.boxlayout import MDBoxLayout

Window.size = (400, 600)

class MiApp(MDApp):
    def build(self):
        self.title = 'Turtly'
        Window.clearcolor = (1, 1, 1, 1)
        self.sesion = Sesion()
        sm = MDScreenManager(transition=NoTransition())
        carga = MDScreen(name='carga')
        carga.add_widget(MDLabel(text='Cargando Turtly...', halign='center', theme_text_color='Custom', text_color=(0, 0, 0, 1)))
        sm.add_widget(carga)
        sm.add_widget(LoginScreen(name='login'))
        sm.add_widget(RegistroScreen(name='registro'))
        sm.add_widget(InicioScreen(name='inicio'))
        sm.add_widget(Calendario(name='calendario'))
        sm.add_widget(FormularioScreen(name='formulario'))
        sm.add_widget(ReservaScreen(name='reservas'))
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
