from kivy.clock import Clock
from kivy.metrics import dp
from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.scrollview import MDScrollView
from views.componentes import BarraFiltros, banner, boton_contorno, boton_enlace, campo_texto
from views.estilos import AZUL, FONDO, GRIS_TEXTO
from views.tarjeta_establecimiento import tarjeta_establecimiento
from services.catalogo_local import aviso_catalogo_guardado
from services.catalogo_service import CatalogoNoDisponible
from services.tareas import ejecutar_tarea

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
        self._lista_guardada = False
        self._fecha_mas_antigua = None
        self._sesion_activa = None
        self._buscar_trigger = Clock.create_trigger(self._buscar_programada, 0.35)

        base = MDBoxLayout(orientation='vertical')
        base.add_widget(banner('Turtly', 'Encuentra y reserva tu próximo lugar', accion=self.actualizar_catalogo))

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
        self.cabecera = cabecera
        self.acceder = boton_enlace('Iniciar sesión', lambda *_: setattr(self.manager, 'current', 'login'))
        self.datos_offline = boton_enlace('Datos guardados y solicitudes', lambda *_: setattr(self.manager, 'current', 'offline'))
        base.add_widget(self.cabecera)

        scroll = MDScrollView()
        cuerpo = MDBoxLayout(orientation='vertical', adaptive_height=True,
                             padding=(dp(16), dp(4), dp(16), dp(16)), spacing=dp(12))
        self.estado = MDLabel(text='', adaptive_height=True, font_style='Label', role='large',
                              theme_text_color='Custom', text_color=GRIS_TEXTO)
        self.cabecera.add_widget(self.estado)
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
        sesion = MDApp.get_running_app().sesion
        usuario = sesion.usuario or {}
        activa = sesion.esta_activa()
        offline = getattr(sesion, "acceso_local", lambda: False)()
        self.saludo.text = 'Hola, ' + usuario.get('nombre', '') if activa else 'Catálogo guardado'
        if activa and self.acceder.parent is not None:
            self.cabecera.remove_widget(self.acceder)
        elif not activa and not offline and self.acceder.parent is None:
            self.cabecera.add_widget(self.acceder)
        if offline and self.acceder.parent is not None:
            self.cabecera.remove_widget(self.acceder)
        if offline and self.datos_offline.parent is None:
            self.cabecera.add_widget(self.datos_offline)
        elif not offline and self.datos_offline.parent is not None:
            self.cabecera.remove_widget(self.datos_offline)
        cambio_sesion = self._sesion_activa != activa
        self._sesion_activa = activa
        if not self.lista.children or cambio_sesion:
            self.cargar()
        elif self._lista_guardada:
            self._cambio_categoria(self.filtros.valor)

    def _cambio_texto(self, *args):
        if not self._silencio:
            self._invalidar()
            self._buscar_trigger.cancel()
            self._buscar_trigger()

    def _cambio_categoria(self, valor):
        if not self._silencio:
            self._buscar_trigger.cancel()
            self._invalidar()
            self._iniciar_busqueda()

    def _invalidar(self):
        self._version += 1
        self._pendiente = False
        self.mas.disabled = True
        self.estado.text = 'Buscando establecimientos...'
        self.lista.clear_widgets()
        self.desplazamiento = 0
        self._fecha_mas_antigua = None
        self._mostrar(self.reintentar, False)
        self._mostrar(self.limpiar_filtros, False)

    def _buscar_programada(self, dt):
        self._iniciar_busqueda()

    def cargar(self, *args):
        self._buscar_trigger.cancel()
        self._lista_guardada = False
        self.categorias_cargadas = False
        self._invalidar()
        self._iniciar_busqueda()

    def actualizar_catalogo(self):
        MDApp.get_running_app().revisar_conexion(forzar=True)
        self.cargar()

    def reiniciar_filtros(self, *args):
        """Borra el texto y vuelve a 'Todas' las categorías."""
        self._silencio = True
        self.buscar.text = ''
        self.filtros.seleccionar(None, notificar=False)
        self._silencio = False
        self._cambio_categoria(None)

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
        if self._fecha_mas_antigua is None:
            self.estado.text = 'Cargando establecimientos...'
        version = self._version
        nombre, categoria = self.filtro
        offset = self.desplazamiento
        cargar_categorias = not self.categorias_cargadas
        app = MDApp.get_running_app()
        solo_guardado = self._lista_guardada or not app.sesion.esta_activa()

        def tarea():
            try:
                if getattr(app.sesion, "acceso_local", lambda: False)():
                    return app.catalogo._lista_guardada(nombre, categoria, offset, visitados=True)
                return app.catalogo.consultar_lista(
                    nombre, categoria, offset, cargar_categorias, solo_guardado=solo_guardado,
                )
            except CatalogoNoDisponible as error:
                return error
        ejecutar_tarea(tarea, lambda resultado: self._resultado(version, resultado),
                       lambda mensaje: self._error(version, mensaje))

    def _fin(self):
        self.procesando = False
        if self._pendiente:
            self._iniciar_busqueda()

    def _resultado(self, version, resultado):
        if isinstance(resultado, CatalogoNoDisponible):
            self._error(version, str(resultado))
            return
        if version == self._version:
            guardado = resultado.actualizado_en is not None
            if guardado and not self._lista_guardada:
                self.lista.clear_widgets()
                self.desplazamiento = 0
            self._lista_guardada = guardado
            if resultado.categorias is not None:
                opciones = [TODAS] + [(c['nombre'], c['id_categoria']) for c in resultado.categorias]
                self._silencio = True
                opcion = self.filtros.valor
                if opcion is None or any(valor == opcion for _, valor in opciones):
                    self.filtros.establecer(opciones, opcion)
                self._silencio = False
                self.categorias_cargadas = not guardado
            for datos in resultado.establecimientos:
                self.lista.add_widget(tarjeta_establecimiento(datos, guardado=guardado))
            self.desplazamiento += len(resultado.establecimientos)
            self.mas.disabled = not resultado.hay_mas
            if self.desplazamiento:
                texto = f'{self.desplazamiento} establecimientos mostrados'
            else:
                texto = 'No hay coincidencias guardadas.' if guardado else 'No se encontraron establecimientos.'
                hay_filtros = bool(self.filtro[0] or self.filtro[1] is not None)
                self._mostrar(self.limpiar_filtros, hay_filtros)
            if guardado:
                fecha = resultado.actualizado_en
                self._fecha_mas_antigua = min(self._fecha_mas_antigua or fecha, fecha)
                texto = f'{aviso_catalogo_guardado(self._fecha_mas_antigua)} {texto}'
            self.estado.text = texto
            self._mostrar(self.reintentar, guardado and MDApp.get_running_app().sesion.esta_activa())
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
            self.lista.clear_widgets()
            self.desplazamiento = 0
            self.mas.disabled = True
            self.estado.text = mensaje
            self._mostrar(self.reintentar, MDApp.get_running_app().sesion.esta_activa())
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
        self._lista_guardada = False
        self._fecha_mas_antigua = None
        self._sesion_activa = None
        self.lista.clear_widgets()
        self.desplazamiento = 0
        self.mas.disabled = True
        self._mostrar(self.reintentar, False)
        self._mostrar(self.limpiar_filtros, False)
