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
from services.sesion_offline import SesionOffline
from services.control_conexion import ControlConexion
from services.solicitudes_offline import Solicitudes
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
from views.panel_offline import PanelOffline
from views.barra_navegacion import BarraNavegacion
from kivymd.uix.boxlayout import MDBoxLayout
from views.componentes import logo
from kivy.utils import platform
from kivy.metrics import dp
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
        self.sesion = SesionOffline(self.user_data_dir)
        self.conexion = ControlConexion(self, sondeo_usuario=True)
        self.catalogo = CatalogoService(self.user_data_dir)
        self.analitica = AnaliticaLocal(self.user_data_dir, "usuario")
        self.cambios_solicitudes = 0
        self.solicitudes = Solicitudes(
            self.sesion, lambda evento: Clock.schedule_once(lambda _: self.analitica.registrar(evento), 0),
        )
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
        sm.add_widget(PanelOffline(name='offline'))
        sm.current = 'carga'
        self.sm = sm
        self.barra = BarraNavegacion(sm, self.sesion.esta_activa)
        raiz = MDBoxLayout(orientation='vertical')
        self.aviso_offline = MDLabel(
            text="Sin conexión · Datos guardados", halign="center", size_hint_y=None, height=0, opacity=0,
        )
        raiz.add_widget(self.aviso_offline)
        raiz.add_widget(sm)
        raiz.add_widget(self.barra)
        return raiz

    def on_start(self):
        self.area_android = preparar_area_android(self.root)
        self.analitica.iniciar_sesion()
        formulario = self.sm.get_screen("formulario")
        self.sondeo_configuracion = Clock.schedule_interval(formulario.actualizar_configuracion, 0.5)
        Clock.schedule_once(self.restaurar_sesion, 0.5)
        self.sondeo_offline = Clock.schedule_interval(lambda _: self.revisar_conexion(), 30)

    def on_stop(self):
        detener = getattr(self.sesion, "detener", None)
        if detener is not None:
            detener()
        if self.area_android is not None:
            self.area_android.cancel()
        self.sondeo_configuracion.cancel()
        self.sondeo_offline.cancel()
        self.analitica.cerrar()
        cerrar_logging()

    def on_pause(self):
        return True

    def on_resume(self):
        self.revisar_conexion(forzar=True)

    def revisar_conexion(self, forzar=False):
        self.conexion.revisar(forzar)

    def estado_conexion(self, estaba_offline, cambios, expirada, forzar):
        offline = getattr(self.sesion, "acceso_local", lambda: False)()
        if offline and not estaba_offline:
            self.analitica.registrar("modo_offline_activado")
        self.aviso_offline.height = dp(26) if offline else 0
        self.aviso_offline.opacity = int(offline)
        if expirada:
            self.cambios_solicitudes = 0
            self.sm.get_screen("perfil").limpiar()
            self.sm.get_screen("reservas").limpiar()
            self.sm.get_screen("detalle_reserva").limpiar()
            self.sm.current = "login"
        elif offline and not estaba_offline and self.sm.current not in {"inicio", "formulario", "calendario"}:
            self.sm.current = "offline"
        elif estaba_offline and not offline:
            self.sm.get_screen("inicio").cargar()
            if self.sm.current == "offline":
                self.sm.current = "inicio"
        self.cambios_solicitudes += cambios
        if cambios and self.sm.current == "reservas":
            self.sm.current_screen.cargar()
        elif (cambios or forzar) and self.sm.current == "offline":
            self.sm.current_screen.actualizar()

    def restaurar_sesion(self, dt):
        ejecutar_tarea(self.sesion.restaurar, self.resultado_restauracion, self.error_restauracion)

    def resultado_restauracion(self, errores):
        if getattr(self.sesion, "acceso_local", lambda: False)():
            self.estado_conexion(False, 0, False, False)
        else:
            self.sm.current = 'login' if errores else 'inicio'
            if not errores:
                self.revisar_conexion()

    def error_restauracion(self, mensaje):
        self.sm.current = 'login'

if __name__ == '__main__':
    MiApp().run()
