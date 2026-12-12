from kivy.clock import Clock
from kivy.metrics import dp
from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.scrollview import MDScrollView
from views.componentes import BarraFiltros, banner, boton_contorno, campo_texto
from views.estilos import AZUL, FONDO, GRIS_TEXTO
from views.tarjeta_establecimiento import tarjeta_establecimiento
from services.categoria_service import obtener_categorias
from services.establecimiento_service import obtener_establecimientos
from services.tareas import ejecutar_tarea

POR_PAGINA = 20
TODAS = ('Todas', None)


class InicioScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(theme_bg_color='Custom', md_bg_color=FONDO, **kwargs)
        self.procesando = False
        self.categorias_cargadas = False
        self.desplazamiento = 0
        self.filtro = ('', None)
        self._version = 0
        self._pendiente = False
        self._silencio = False
        self._buscar_trigger = Clock.create_trigger(self._buscar_programada, 0.35)

        base = MDBoxLayout(orientation='vertical')
        base.add_widget(banner('Turtly', 'Encuentra y reserva tu próximo lugar', accion=self.cargar))

        # Zona fija: saludo, buscador y categorías. La lista de abajo es la que se desplaza.
        cabecera = MDBoxLayout(orientation='vertical', adaptive_height=True,
                               padding=(dp(16), dp(12), dp(16), dp(4)), spacing=dp(8))
        self.saludo = MDLabel(text='Explora establecimientos', adaptive_height=True, bold=True,
                              font_style='Title', role='large')
        cabecera.add_widget(self.saludo)
        self.buscar = campo_texto('Buscar establecimientos', 'magnify')
        cabecera.add_widget(self.buscar)
        self.filtros = BarraFiltros(self._cambio_categoria)
        self.filtros.establecer([TODAS])
        cabecera.add_widget(self.filtros)
        base.add_widget(cabecera)

        scroll = MDScrollView()
        cuerpo = MDBoxLayout(orientation='vertical', adaptive_height=True,
                             padding=(dp(16), dp(4), dp(16), dp(16)), spacing=dp(12))
        self.estado = MDLabel(text='', adaptive_height=True, font_style='Label', role='large',
                              theme_text_color='Custom', text_color=GRIS_TEXTO)
        cuerpo.add_widget(self.estado)
        self.lista = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(12))
        cuerpo.add_widget(self.lista)
        self.mas = boton_contorno('Cargar más', AZUL, self.cargar_mas)
        self.mas.disabled = True
        cuerpo.add_widget(self.mas)
        self.reintentar = boton_contorno('Reintentar', AZUL, self.cargar)
        self.limpiar_filtros = boton_contorno('Limpiar búsqueda', AZUL, self.reiniciar_filtros)
        for boton in (self.reintentar, self.limpiar_filtros):
            boton.disabled = True
            boton.opacity = 0
        self.cuerpo = cuerpo
        scroll.add_widget(cuerpo)
        base.add_widget(scroll)
        self.add_widget(base)
        self.buscar.bind(text=self._cambio_texto)

    def on_pre_enter(self, *args):
        usuario = MDApp.get_running_app().sesion.usuario or {}
        self.saludo.text = 'Hola, ' + usuario.get('nombre', '')
        # Al volver desde el detalle se conserva la lista; solo se carga si está vacía.
        if not self.lista.children:
            self.cargar()

    def _cambio_texto(self, *args):
        if not self._silencio:
            self._invalidar()
            self._buscar_trigger.cancel()
            self._buscar_trigger()

    def _cambio_categoria(self, valor):
        if not self._silencio:
            self.cargar()

    def _invalidar(self):
        self._version += 1
        self._pendiente = False
        self.mas.disabled = True
        self.estado.text = 'Buscando establecimientos...'
        self.lista.clear_widgets()
        self.desplazamiento = 0
        self._mostrar(self.reintentar, False)
        self._mostrar(self.limpiar_filtros, False)

    def _buscar_programada(self, dt):
        self._iniciar_busqueda()

    def cargar(self, *args):
        self._buscar_trigger.cancel()
        self._invalidar()
        self._iniciar_busqueda()

    def reiniciar_filtros(self, *args):
        """Borra el texto y vuelve a 'Todas' las categorías."""
        self._silencio = True
        self.buscar.text = ''
        self.filtros.seleccionar(None, notificar=False)
        self._silencio = False
        self.cargar()

    def _iniciar_busqueda(self):
        if self.procesando:
            self._pendiente = True
            return
        self._pendiente = False
        self.filtro = (self.buscar.text.strip(), self.filtros.valor)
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
                opciones = [TODAS] + [(c['nombre'], c['id_categoria']) for c in categorias]
                self._silencio = True
                self.filtros.establecer(opciones, self.filtros.valor)
                self._silencio = False
                self.categorias_cargadas = True
            for datos in establecimientos:
                self.lista.add_widget(tarjeta_establecimiento(datos))
            self.desplazamiento += len(establecimientos)
            self.mas.disabled = len(establecimientos) < POR_PAGINA
            if self.desplazamiento:
                self.estado.text = f'{self.desplazamiento} establecimientos mostrados'
            else:
                self.estado.text = 'No se encontraron establecimientos.'
                hay_filtros = bool(self.filtro[0] or self.filtro[1] is not None)
                self._mostrar(self.limpiar_filtros, hay_filtros)
        self._fin()

    def _mostrar(self, boton, visible):
        boton.disabled = not visible
        boton.opacity = int(visible)
        if visible and boton.parent is None:
            self.cuerpo.add_widget(boton)
        elif not visible and boton.parent is self.cuerpo:
            self.cuerpo.remove_widget(boton)

    def _error(self, version, mensaje):
        if version == self._version:
            self.estado.text = 'No se pudo cargar. Comprueba la conexión.'
            self._mostrar(self.reintentar, True)
        self._fin()

    def limpiar(self):
        self._buscar_trigger.cancel()
        self._version += 1
        self._pendiente = False
        self._silencio = True
        self.buscar.text = ''
        self.filtros.establecer([TODAS])
        self._silencio = False
        self.categorias_cargadas = False
        self.lista.clear_widgets()
        self.desplazamiento = 0
        self.mas.disabled = True
        self._mostrar(self.reintentar, False)
        self._mostrar(self.limpiar_filtros, False)
