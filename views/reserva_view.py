from kivy.metrics import dp
from views.solicitudes import dibujar_solicitudes
from kivy.uix.behaviors import ButtonBehavior
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView

from services.mis_reservas_service import (
    ETIQUETAS_ESTADO,
    etiqueta_estado,
    filtrar_por_estado,
    listar_mis_reservas,
    muestra_codigo,
    normalizar_estado,
    resumir_reserva,
    separar_reservas,
)
from services.tareas import ejecutar_tarea
from views.componentes import (
    BarraFiltros,
    ajustar_ancho,
    banner,
    boton_contorno,
    boton_principal,
    chip,
    estado_vacio,
    fila_icono,
    mostrar_dialogo,
)
from views.estilos import AZUL, BLANCO, BORDE, COLOR_ESTADO, FONDO, GRIS_SUAVE, GRIS_TEXTO

PROXIMAS, HISTORIAL = "proximas", "historial"


class _TarjetaReserva(ButtonBehavior, MDBoxLayout):
    """Tarjeta de una reserva que se puede tocar para abrir su detalle."""


def tarjeta_reserva(reserva, al_tocar):
    datos = resumir_reserva(reserva)
    clave = normalizar_estado(reserva.get("estado"))
    vigente = clave in ("pendiente", "confirmada")
    caja = _TarjetaReserva(orientation="vertical", adaptive_height=True, padding=dp(16), spacing=dp(8),
                           md_bg_color=BLANCO if vigente else GRIS_SUAVE, radius=[dp(14)], line_color=BORDE,
                           on_release=lambda *_: al_tocar(reserva))
    encabezado = MDBoxLayout(adaptive_height=True, spacing=dp(8))
    encabezado.add_widget(MDLabel(text=datos["establecimiento"], bold=True, adaptive_height=True,
                                  font_style="Title", role="medium", pos_hint={"center_y": 0.5}))
    encabezado.add_widget(chip(datos["estado"], COLOR_ESTADO.get(clave, GRIS_TEXTO)))
    caja.add_widget(encabezado)
    caja.add_widget(fila_icono("room-service-outline", datos["servicio"]))
    cuando = f"{datos['fecha']}  ·  {datos['horario']}" if datos["horario"] else datos["fecha"]
    caja.add_widget(fila_icono("calendar-outline", cuando))
    if datos["recurso"]:
        caja.add_widget(fila_icono("door-open", datos["recurso"]))
    pie = MDBoxLayout(adaptive_height=True, spacing=dp(8))
    pie.add_widget(MDLabel(text=f"{datos['precio']}  ·  {datos['personas']} persona(s)", adaptive_height=True,
                           font_style="Label", role="large", theme_text_color="Custom", text_color=GRIS_TEXTO,
                           pos_hint={"center_y": 0.5}))
    pie.add_widget(MDIcon(icon="chevron-right", theme_text_color="Custom", text_color=GRIS_TEXTO,
                          pos_hint={"center_y": 0.5}))
    if muestra_codigo(reserva):
        caja.add_widget(fila_icono("key-outline", f"Código de acceso: {reserva['codigo_acceso']}", AZUL))
    caja.add_widget(pie)
    return caja


class ReservaScreen(MDScreen):
    """Mis reservas: próximas e historial, con filtro por estado y acceso al detalle."""

    def __init__(self, **kwargs):
        super().__init__(theme_bg_color="Custom", md_bg_color=FONDO, **kwargs)
        self.reservas = []
        self.proximas = []
        self.historial = []
        self.cargando = False
        self.cargado = False
        self._version = 0

        raiz = MDBoxLayout(orientation="vertical")
        raiz.add_widget(banner("Mis reservas", "Próximas e historial", accion=self.cargar))

        # Zona fija: pestañas (próximas / historial) y filtro por estado
        filtros = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4),
                              padding=(dp(16), dp(10), dp(16), 0))
        self.pestanas = BarraFiltros(self._cambio_pestana)
        self.pestanas.establecer([("Próximas", PROXIMAS), ("Historial", HISTORIAL)], PROXIMAS)
        self.filtro_estado = BarraFiltros(self._cambio_estado)
        self.filtro_estado.establecer([("Todas", None)])
        filtros.add_widget(self.pestanas)
        filtros.add_widget(self.filtro_estado)
        raiz.add_widget(filtros)

        self.lista = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(12))
        ajustar_ancho(self.lista)
        scroll = MDScrollView()
        cuerpo = MDBoxLayout(orientation="vertical", adaptive_height=True)
        self.solicitudes_visibles = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        ajustar_ancho(self.solicitudes_visibles)
        cuerpo.add_widget(self.solicitudes_visibles)
        cuerpo.add_widget(self.lista)
        scroll.add_widget(cuerpo)
        raiz.add_widget(scroll)
        self.add_widget(raiz)

    # ---------- ciclo de vida ----------

    def on_pre_enter(self, *args):
        preferida = MDApp.get_running_app().preferencias.obtener("pestana_reservas")
        if self.pestanas.valor != preferida:
            self.pestanas.seleccionar(preferida, notificar=False)
            self._preparar_estados(reiniciar=True)
        # Se muestra al tiro lo último que se tenía y se actualiza desde el backend.
        if self.cargado:
            self._pintar_lista()
        self.cargar()

    def cargar(self, *args):
        app = MDApp.get_running_app()
        if args:
            app.revisar_conexion(forzar=True)
        self.cargar_solicitudes()
        if self.cargando:
            return

        self._cargar_en_linea()

    def cargar_solicitudes(self):
        app = MDApp.get_running_app()
        cuenta = getattr(app.sesion, "identidad", None)
        self.solicitudes_visibles.clear_widgets()
        if not cuenta or not hasattr(app, "solicitudes"):
            return
        def mostrar(datos, error=False):
            if self.manager.current == self.name and getattr(app.sesion, "identidad", None) == cuenta:
                dibujar_solicitudes(self, app, datos, error)
        ejecutar_tarea(app.solicitudes.listar, mostrar, lambda _: mostrar([], True))

    def _cargar_en_linea(self):
        self.cargando = True
        if not self.cargado:
            self._mensaje("Cargando tus reservas...")
        version = self._version
        sesion = MDApp.get_running_app().sesion
        ejecutar_tarea(lambda: listar_mis_reservas(sesion),
                       lambda resultado: self._al_cargar(version, resultado),
                       lambda mensaje: self._al_fallar(version, mensaje))

    def _al_cargar(self, version, resultado):
        if version != self._version:
            return
        self.cargando = False
        errores, reservas, sesion_expirada = resultado
        if sesion_expirada:
            self._sesion_expirada()
            return
        if errores:
            self._al_fallar(version, "\n".join(errores))
            return
        self.reservas = reservas
        self.cargado = True
        self._separar()
        self._actualizar_pestanas()
        self._preparar_estados()
        self._pintar_lista()

    def _al_fallar(self, version, mensaje):
        if version != self._version:
            return
        self.cargando = False
        if self.cargado:
            # Ya hay datos en pantalla: se avisa sin taparlos.
            mostrar_dialogo("Error", mensaje)
        else:
            self._error(mensaje)

    def _sesion_expirada(self):
        self.limpiar()
        self.manager.current = "login"
        mostrar_dialogo("Sesión expirada", "Vuelve a iniciar sesión para continuar.")

    def limpiar(self):
        """Olvida las reservas para que el próximo usuario vea las suyas."""
        self._version += 1
        self.cargando = False
        self.cargado = False
        self.reservas, self.proximas, self.historial = [], [], []
        self.pestanas.establecer([("Próximas", PROXIMAS), ("Historial", HISTORIAL)], PROXIMAS)
        self.filtro_estado.establecer([("Todas", None)])
        self.lista.clear_widgets()
        self.solicitudes_visibles.clear_widgets()

    def marcar_cancelada(self, cancelada):
        """Mueve de inmediato la reserva confirmada por la API al historial."""
        self._version += 1
        self.cargando = False
        identificador = cancelada["id_reserva"]
        for indice, reserva in enumerate(self.reservas):
            if reserva.get("id_reserva") == identificador:
                self.reservas[indice] = {**reserva, **cancelada}
                break
        else:
            self.reservas.append(cancelada)
        self.cargado = True
        self._separar()
        self._actualizar_pestanas()
        self._preparar_estados()
        self._pintar_lista()
        if self.manager.current == self.name:
            self.cargar()

    # ---------- filtros ----------

    def _separar(self):
        self.proximas, self.historial = separar_reservas(self.reservas)

    def _actualizar_pestanas(self):
        self.pestanas.establecer(
            [(f"Próximas ({len(self.proximas)})", PROXIMAS), (f"Historial ({len(self.historial)})", HISTORIAL)],
            self.pestanas.valor or PROXIMAS)

    def _base(self):
        return self.proximas if self.pestanas.valor != HISTORIAL else self.historial

    def _preparar_estados(self, reiniciar=False):
        """Arma los chips de estado con los que realmente aparecen en la pestaña actual."""
        presentes = {}
        for reserva in self._base():
            presentes[normalizar_estado(reserva.get("estado"))] = etiqueta_estado(reserva.get("estado"))
        orden = list(ETIQUETAS_ESTADO)
        claves = sorted(presentes, key=lambda k: orden.index(k) if k in orden else len(orden))
        opciones = [("Todas", None)] + [(presentes[k], k) for k in claves]
        self.filtro_estado.establecer(opciones, None if reiniciar else self.filtro_estado.valor)

    def _cambio_pestana(self, valor):
        MDApp.get_running_app().preferencias.guardar("pestana_reservas", valor)
        self._preparar_estados(reiniciar=True)
        self._pintar_lista()

    def _cambio_estado(self, valor):
        self._pintar_lista()

    # ---------- pintar ----------

    def _mensaje(self, texto):
        self.lista.clear_widgets()
        self.lista.add_widget(MDLabel(text=texto, halign="center", adaptive_height=True,
                                      theme_text_color="Custom", text_color=GRIS_TEXTO))

    def _error(self, mensaje):
        self.lista.clear_widgets()
        self.lista.add_widget(estado_vacio("wifi-off", "No se pudieron cargar tus reservas", mensaje))
        self.lista.add_widget(boton_contorno("REINTENTAR", AZUL, self.cargar, icono="refresh"))

    def _pintar_lista(self):
        self.lista.clear_widgets()
        if getattr(MDApp.get_running_app().sesion, "acceso_local", lambda: False)():
            self._mensaje("Reservas guardadas · Los estados pueden haber cambiado")
        base = self._base()
        visibles = filtrar_por_estado(base, self.filtro_estado.valor)
        if not visibles:
            self._pintar_vacio(hay_base=bool(base))
            return
        for reserva in visibles:
            self.lista.add_widget(tarjeta_reserva(reserva, self.abrir_detalle))

    def _pintar_vacio(self, hay_base):
        if hay_base:
            etiqueta = etiqueta_estado(self.filtro_estado.valor).lower()
            self.lista.add_widget(estado_vacio("filter-off-outline", "Sin resultados",
                                               f"No tienes reservas con estado {etiqueta} en esta lista."))
        elif self.pestanas.valor == HISTORIAL:
            self.lista.add_widget(estado_vacio("history", "Sin historial",
                                               "Aquí verás tus reservas finalizadas, canceladas o vencidas."))
        else:
            self.lista.add_widget(estado_vacio("calendar-blank-outline", "No tienes reservas próximas",
                                               "Explora los establecimientos y reserva tu primer horario."))
            self.lista.add_widget(boton_principal("EXPLORAR ESTABLECIMIENTOS",
                                                  lambda *_: setattr(self.manager, "current", "inicio"),
                                                  icono="magnify"))

    # ---------- navegación ----------

    def abrir_detalle(self, reserva):
        pantalla = self.manager.get_screen("detalle_reserva")
        pantalla.mostrar(reserva)
        self.manager.current = "detalle_reserva"
