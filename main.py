import os
from pathlib import Path

os.environ["KIVY_NO_FILELOG"] = "1"

from kivymd.app import MDApp
from kivy.core.window import Window
from kivymd.uix.screenmanager import MDScreenManager
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
from kivy.uix.screenmanager import NoTransition
from kivy.clock import Clock
from services.analytics_service import AnaliticaLocal
from services.catalogo_service import CatalogoService
from services.diagnostico_service import Diagnostico
from services.logging_seguro import cerrar_logging, configurar_logging
from services.persistencia_local import PreferenciasLocales
from services.remote_config import ConfiguracionRemota
from services.sesion import Sesion
from services.tareas import ejecutar_tarea
from views.login import LoginScreen
from views.area_android import preparar_area_android
from views.registro import RegistroScreen
from views.inicio import InicioScreen
from views.detalle_establecimiento import DetalleEstablecimientoScreen
from views.calendario import Calendario
from views.formulario import FormularioScreen
from views.confirmacion_reserva import ConfirmacionReservaScreen
from views.compatibilidad_android import configurar_graficos
from views.reserva_view import ReservaScreen
from views.detalle_reserva import DetalleReservaScreen
from views.diagnostico import DiagnosticoScreen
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
        configurar_graficos()
        self.title = 'Turtly'
        self.icon = LOGO
        self.theme_cls.primary_palette = "Lightseagreen"   # diálogos y campos con el tono de Turtly
        Window.clearcolor = FONDO
        configurar_logging(self.user_data_dir)
        self.sesion = Sesion()
        self.catalogo = CatalogoService(self.user_data_dir)
        self.analitica = AnaliticaLocal(self.user_data_dir, "usuario")
        self.diagnostico = Diagnostico(self.user_data_dir, self.analitica)
        self.configuracion_remota = ConfiguracionRemota(
            self.user_data_dir, Path(__file__).with_name("data") / "remote_config.json", "usuario",
        )
        self.preferencias = PreferenciasLocales(
            self.user_data_dir, {"pestana_reservas": ("proximas", "historial")},
        )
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
        sm.add_widget(DiagnosticoScreen(name='diagnostico'))
        sm.current = 'carga'
        self.sm = sm
        self.barra = BarraNavegacion(sm, self.sesion.esta_activa)
        raiz = MDBoxLayout(orientation='vertical')
        raiz.add_widget(sm)
        raiz.add_widget(self.barra)
        return raiz

    def on_start(self):
        self.area_android = preparar_area_android(self.root)
        self.analitica.iniciar_sesion()
        formulario = self.sm.get_screen("formulario")
        self.sondeo_configuracion = Clock.schedule_interval(formulario.actualizar_configuracion, 0.5)
        Clock.schedule_once(self.restaurar_sesion, 0.5)

    def on_stop(self):
        if self.area_android is not None:
            self.area_android.cancel()
        self.sondeo_configuracion.cancel()
        self.analitica.cerrar()
        cerrar_logging()

    def on_pause(self):
        return True

    def restaurar_sesion(self, dt):
        ejecutar_tarea(self.sesion.restaurar, self.resultado_restauracion, self.error_restauracion)

    def resultado_restauracion(self, errores):
        self.sm.current = 'login' if errores else 'inicio'

    def error_restauracion(self, mensaje):
        self.sm.current = 'login'

if __name__ == '__main__':
    MiApp().run()
