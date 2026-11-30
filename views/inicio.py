from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.spinner import Spinner
from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText
from views.componentes import banner, boton_contorno
from views.estilos import AZUL, BLANCO
from views.tarjeta_establecimiento import tarjeta_establecimiento
from services.categoria_service import obtener_categorias
from services.establecimiento_service import obtener_establecimientos
from services.tareas import ejecutar_tarea


class InicioScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.procesando = False
        self.categorias = {'Todas las categorías': None}
        self.categorias_cargadas = False
        self.desplazamiento = 0
        self.filtro = ('', None)
        self._version = 0
        self._pendiente = False
        self._silencio = False
        self._buscar_trigger = Clock.create_trigger(self._buscar_programada, 0.35)
        base = MDBoxLayout(orientation='vertical', md_bg_color=BLANCO)
        base.add_widget(banner('Turtly'))
        scroll = MDScrollView()
        cuerpo = MDBoxLayout(orientation='vertical', adaptive_height=True, padding=dp(16), spacing=dp(12))
        self.saludo = MDLabel(text='Explora establecimientos', adaptive_height=True, bold=True)
        cuerpo.add_widget(self.saludo)
        self.buscar = MDTextField(MDTextFieldHintText(text='Buscar establecimientos'), mode='outlined')
        cuerpo.add_widget(self.buscar)
        self.selector = Spinner(text='Todas las categorías', values=['Todas las categorías'], size_hint_y=None, height=dp(44))
        cuerpo.add_widget(self.selector)
        self.estado = MDLabel(text='', adaptive_height=True)
        cuerpo.add_widget(self.estado)
        self.lista = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(10))
        cuerpo.add_widget(self.lista)
        self.mas = boton_contorno('Cargar más', AZUL, self.cargar_mas)
        self.mas.disabled = True
        cuerpo.add_widget(self.mas)
        self.reintentar = boton_contorno('Reintentar', AZUL, self.cargar)
        self.reintentar.disabled = True
        self.reintentar.opacity = 0
        self.cuerpo = cuerpo
        scroll.add_widget(cuerpo)
        base.add_widget(scroll)
        self.add_widget(base)
        self.buscar.bind(text=self._cambio_texto)
        self.selector.bind(text=self._cambio_categoria)

    def on_pre_enter(self, *args):
        usuario = MDApp.get_running_app().sesion.usuario or {}
        self.saludo.text = 'Hola, ' + usuario.get('nombre', '')
        self.cargar()

    def _cambio_texto(self, *args):
        if not self._silencio:
            self._invalidar()
            self._buscar_trigger.cancel()
            self._buscar_trigger()

    def _cambio_categoria(self, *args):
        if not self._silencio:
            self.cargar()

    def _invalidar(self):
        self._version += 1
        self._pendiente = False
        self.mas.disabled = True
        self.estado.text = 'Buscando establecimientos...'
        self.lista.clear_widgets()
        self.desplazamiento = 0
        self._mostrar_reintentar(False)

    def _buscar_programada(self, dt):
        self._iniciar_busqueda()

    def cargar(self, *args):
        self._buscar_trigger.cancel()
        self._invalidar()
        self._iniciar_busqueda()

    def _iniciar_busqueda(self):
        if self.procesando:
            self._pendiente = True
            return
        self._pendiente = False
        self.filtro = (self.buscar.text.strip(), self.categorias.get(self.selector.text))
        self.desplazamiento = 0
        self.lista.clear_widgets()
        self._consultar()

    def cargar_mas(self, *args):
        if not self.procesando and not self.mas.disabled:
            self._consultar()

    def _consultar(self):
        self.procesando = True
        self.mas.disabled = True
        self.estado.text = 'Cargando establecimientos...'
        version = self._version
        nombre, categoria = self.filtro
        offset = self.desplazamiento
        cargar_categorias = not self.categorias_cargadas
        def tarea():
            categorias = obtener_categorias() if cargar_categorias else None
            return categorias, obtener_establecimientos(nombre, categoria, offset)
        ejecutar_tarea(tarea, lambda resultado: self._resultado(version, resultado),
                       lambda mensaje: self._error(version, mensaje))

    def _fin(self):
        self.procesando = False
        if self._pendiente:
            self._iniciar_busqueda()

    def _resultado(self, version, resultado):
        if version == self._version:
            categorias, establecimientos = resultado
            if categorias is not None:
                self.categorias = {'Todas las categorías': None}
                self.categorias.update({c['nombre']: c['id_categoria'] for c in categorias})
                self._silencio = True
                self.selector.values = list(self.categorias)
                self._silencio = False
                self.categorias_cargadas = True
            for datos in establecimientos:
                self.lista.add_widget(tarjeta_establecimiento(datos))
            self.desplazamiento += len(establecimientos)
            self.mas.disabled = len(establecimientos) < 20
            self.estado.text = f'{self.desplazamiento} establecimientos mostrados' if self.desplazamiento else 'No se encontraron establecimientos.'
        self._fin()

    def _mostrar_reintentar(self, visible):
        self.reintentar.disabled = not visible
        self.reintentar.opacity = int(visible)
        if visible and self.reintentar.parent is None:
            self.cuerpo.add_widget(self.reintentar)
        elif not visible and self.reintentar.parent is self.cuerpo:
            self.cuerpo.remove_widget(self.reintentar)

    def _error(self, version, mensaje):
        if version == self._version:
            self.estado.text = 'No se pudo cargar. Comprueba la conexión.'
            self._mostrar_reintentar(True)
        self._fin()

    def limpiar(self):
        self._buscar_trigger.cancel()
        self._version += 1
        self._pendiente = False
        self._silencio = True
        self.buscar.text = ''
        self.selector.text = 'Todas las categorías'
        self._silencio = False
        self.categorias_cargadas = False
        self.lista.clear_widgets()
        self.desplazamiento = 0
        self.mas.disabled = True
