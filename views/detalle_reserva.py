from kivy.metrics import dp
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDIconButton
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView

from services.logging_seguro import registrar_error_tarea
from services.mis_reservas_service import (
    cancelar_reserva,
    etiqueta_estado,
    muestra_codigo,
    normalizar_estado,
    obtener_reserva,
    puede_cancelar,
    resumir_reserva,
)
from services.reserva_service import formatear_fecha_hora_iso
from services.tareas import ejecutar_tarea
from views.componentes import (
    ajustar_ancho,
    boton_contorno,
    boton_principal,
    chip,
    ejecutar_con_carga,
    estado_vacio,
    fila_icono,
    mostrar_dialogo,
    tarjeta,
)
from views.estilos import (
    ALTO_BARRA,
    AZUL,
    AZUL_SUAVE,
    BLANCO,
    COLOR_ESTADO,
    FONDO,
    GRIS_TEXTO,
    GUINDA,
)

# estado -> (ícono, título de la cabecera)
CABECERA_ESTADO = {
    "pendiente": ("clock-outline", "Reserva pendiente de confirmación"),
    "confirmada": ("check-circle", "Reserva confirmada"),
    "cancelada": ("close-circle", "Reserva cancelada"),
    "rechazada": ("close-circle", "Reserva rechazada"),
    "finalizada": ("flag-checkered", "Reserva finalizada"),
    "expirada": ("timer-off-outline", "Reserva expirada"),
    "no_asistio": ("account-off-outline", "No asististe a esta reserva"),
}


class DetalleReservaScreen(MDScreen):
    """Detalle de una reserva del usuario, con su código de acceso y la opción de cancelarla."""

    def __init__(self, **kwargs):
        super().__init__(theme_bg_color="Custom", md_bg_color=FONDO, **kwargs)
        self.reserva = None
        self.cancelando = False
        self._version = 0

        raiz = MDBoxLayout(orientation="vertical")
        barra = MDBoxLayout(size_hint_y=None, height=ALTO_BARRA, md_bg_color=AZUL,
                            padding=(dp(8), dp(8)), spacing=dp(8))
        barra.add_widget(MDIconButton(icon="arrow-left", theme_icon_color="Custom", icon_color=BLANCO,
                                      pos_hint={"center_y": 0.5}, on_release=self.volver))
        textos = MDBoxLayout(orientation="vertical", adaptive_height=True, pos_hint={"center_y": 0.5})
        textos.add_widget(MDLabel(text="Detalle de reserva", adaptive_height=True, bold=True, font_style="Title",
                                  role="medium", theme_text_color="Custom", text_color=BLANCO))
        self.lbl_subtitulo = MDLabel(text="", adaptive_height=True, font_style="Body", role="small",
                                     theme_text_color="Custom", text_color=(1, 1, 1, 0.8))
        textos.add_widget(self.lbl_subtitulo)
        barra.add_widget(textos)
        barra.add_widget(MDIconButton(icon="refresh", theme_icon_color="Custom", icon_color=BLANCO,
                                      pos_hint={"center_y": 0.5},
                                      on_release=lambda *_: self.actualizar(silencioso=False)))
        raiz.add_widget(barra)

        self.contenido = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(14))
        ajustar_ancho(self.contenido)
        scroll = MDScrollView()
        scroll.add_widget(self.contenido)
        raiz.add_widget(scroll)
        self.add_widget(raiz)
        self._renderizar()

    # ---------- datos ----------

    def mostrar(self, reserva):
        """Muestra de inmediato lo que ya se sabe de la reserva y pide el detalle completo al backend."""
        self.reserva = dict(reserva)
        self._version += 1
        self._renderizar()
        self.actualizar(silencioso=True)

    def actualizar(self, silencioso=True):
        if self.cancelando or not self.reserva or not self.reserva.get("id_reserva"):
            return
        self._version += 1
        version = self._version
        id_reserva = self.reserva["id_reserva"]
        sesion = MDApp.get_running_app().sesion
        tarea = lambda: obtener_reserva(sesion, id_reserva)
        al_completar = lambda resultado: self._al_actualizar(version, resultado, silencioso)
        al_error = lambda mensaje: self._al_error_actualizar(version, mensaje, silencioso)
        if silencioso:
            ejecutar_tarea(tarea, al_completar, al_error)
        else:
            ejecutar_con_carga(tarea, al_completar, al_error, "Actualizando...")

    def _al_actualizar(self, version, resultado, silencioso):
        if version != self._version:
            return
        errores, detalle, sesion_expirada = resultado
        if sesion_expirada:
            self._sesion_expirada()
            return
        if errores:
            if not silencioso:
                mostrar_dialogo("Error", "\n".join(errores))
            return
        # El detalle manda, pero se conserva lo que la lista ya traía por si el detalle viene más corto.
        self.reserva = {**self.reserva, **detalle}
        self._renderizar()

    def _al_error_actualizar(self, version, mensaje, silencioso):
        if version == self._version and not silencioso:
            mostrar_dialogo("Error", mensaje)

    # ---------- pintar ----------

    def _renderizar(self):
        self.contenido.clear_widgets()
        reserva = self.reserva
        if not reserva:
            self.lbl_subtitulo.text = ""
            self.contenido.add_widget(estado_vacio("ticket-outline", "Sin reserva seleccionada",
                                                   "Elige una reserva desde Mis reservas."))
            self.contenido.add_widget(boton_contorno("VER MIS RESERVAS", AZUL, self.volver))
            return

        datos = resumir_reserva(reserva)
        clave = normalizar_estado(reserva.get("estado"))
        color = COLOR_ESTADO.get(clave, GRIS_TEXTO)
        icono, titulo = CABECERA_ESTADO.get(clave, ("information-outline", f"Reserva {etiqueta_estado(reserva.get('estado')).lower()}"))
        self.lbl_subtitulo.text = f"Comprobante #{datos['id']}" if datos["id"] else ""

        # Cabecera con el estado
        cabecera = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        cabecera.add_widget(MDIcon(icon=icono, theme_icon_color="Custom", icon_color=color,
                                   theme_font_size="Custom", font_size=dp(56), pos_hint={"center_x": 0.5}))
        cabecera.add_widget(MDLabel(text=titulo, halign="center", bold=True, adaptive_height=True,
                                    font_style="Headline", role="small"))
        caja_chip = MDBoxLayout(adaptive_size=True, pos_hint={"center_x": 0.5})
        caja_chip.add_widget(chip(datos["estado"], color))
        cabecera.add_widget(caja_chip)
        if clave == "pendiente":
            texto = (f"El establecimiento tiene hasta el {datos['expira']} para confirmar tu reserva."
                     if datos["expira"] else "Recibirás confirmación cuando el establecimiento apruebe tu solicitud.")
            cabecera.add_widget(MDLabel(text=texto, halign="center", adaptive_height=True, font_style="Body",
                                        role="small", theme_text_color="Custom", text_color=GRIS_TEXTO))
        self.contenido.add_widget(tarjeta(cabecera, color=BLANCO))

        # Código de acceso: solo mientras la reserva está vigente
        if muestra_codigo(reserva):
            bloque = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
            bloque.add_widget(MDLabel(text="Código de acceso", halign="center", adaptive_height=True,
                                      theme_text_color="Custom", text_color=GRIS_TEXTO))
            bloque.add_widget(MDLabel(text=str(reserva["codigo_acceso"]), halign="center", bold=True,
                                      adaptive_height=True, font_style="Headline", role="medium",
                                      theme_text_color="Custom", text_color=AZUL))
            self.contenido.add_widget(tarjeta(bloque, color=AZUL_SUAVE))

        # Datos de la reserva
        filas = [
            MDLabel(text="Datos de la reserva", bold=True, adaptive_height=True, font_style="Title", role="small"),
            fila_icono("store-outline", datos["establecimiento"]),
            fila_icono("room-service-outline", datos["servicio"]),
        ]
        if datos["recurso"]:
            filas.append(fila_icono("door-open", datos["recurso"]))
        filas.append(fila_icono("calendar-outline", f"Fecha: {datos['fecha']}"))
        if datos["horario"]:
            filas.append(fila_icono("clock-outline", f"Horario: {datos['horario']}"))
        filas.append(fila_icono("account-group-outline", f"Personas: {datos['personas']}"))
        filas.append(fila_icono("cash", f"Total: {datos['precio']}"))
        if datos["ubicacion"]:
            filas.append(fila_icono("map-marker-outline", datos["ubicacion"]))
        if reserva.get("motivo"):
            filas.append(fila_icono("text-box-outline", f"Motivo: {reserva['motivo']}"))
        if reserva.get("observaciones"):
            filas.append(fila_icono("note-text-outline", f"Observaciones: {reserva['observaciones']}"))
        if reserva.get("fecha_creacion"):
            try:
                zona = (reserva.get("establecimiento") or {}).get("zona_horaria")
                filas.append(fila_icono("calendar-plus", "Reservada el " + formatear_fecha_hora_iso(reserva["fecha_creacion"], zona)))
            except (TypeError, ValueError):
                pass
        self.contenido.add_widget(tarjeta(*filas, color=BLANCO))

        # Acciones
        if puede_cancelar(reserva) and MDApp.get_running_app().sesion.esta_activa():
            self.contenido.add_widget(boton_contorno("CANCELAR RESERVA", GUINDA, self.preguntar_cancelar,
                                                     icono="close-circle-outline"))
        self.contenido.add_widget(boton_principal("VOLVER A MIS RESERVAS", self.volver, icono="ticket-outline"))

    # ---------- cancelación ----------

    def preguntar_cancelar(self, *args):
        sesion = MDApp.get_running_app().sesion
        if self.cancelando or not self.reserva or not sesion.esta_activa() or not puede_cancelar(self.reserva):
            return
        datos = resumir_reserva(self.reserva)
        mostrar_dialogo(
            "¿Cancelar reserva?",
            f"{datos['establecimiento']} · {datos['fecha']} {datos['horario']}\n\n"
            "Esta acción no se puede deshacer. El establecimiento puede tener un plazo mínimo para cancelar.",
            [("VOLVER", None), ("SÍ, CANCELAR", self.cancelar)],
        )

    def cancelar(self):
        app = MDApp.get_running_app()
        sesion = app.sesion
        if self.cancelando or not self.reserva or not sesion.esta_activa() or not puede_cancelar(self.reserva):
            return
        self.cancelando = True
        self._version += 1
        cuenta = getattr(sesion, "identidad", None)
        id_reserva = self.reserva["id_reserva"]

        def cancelar_y_actualizar():
            resultado = cancelar_reserva(sesion, id_reserva)
            _, actualizada, _ = resultado
            if actualizada:
                try:
                    app.catalogo.invalidar_disponibilidad_cancelada(actualizada)
                except (OSError, ValueError, TypeError, KeyError) as error:
                    registrar_error_tarea(error)
            return resultado

        ejecutar_con_carga(
            cancelar_y_actualizar,
            lambda resultado: self._al_cancelar(sesion, cuenta, id_reserva, resultado),
            lambda mensaje: self._al_cancelar(sesion, cuenta, id_reserva, ([mensaje], None, False)),
            "Cancelando reserva...",
        )

    def _al_cancelar(self, sesion, cuenta, id_reserva, resultado):
        app = MDApp.get_running_app()
        identidad = getattr(sesion, "identidad", None)
        if app.sesion is not sesion or identidad != cuenta:
            if resultado[2] and app.sesion is sesion and identidad is None and self.manager.current == self.name:
                self._sesion_expirada()
            return
        self.cancelando = False
        errores, actualizada, sesion_expirada = resultado
        mismo_detalle = self.reserva is not None and self.reserva.get("id_reserva") == id_reserva
        visible = mismo_detalle and self.manager.current == self.name
        if sesion_expirada:
            if visible:
                self._sesion_expirada()
            return
        if errores:
            if visible:
                mostrar_dialogo("No se pudo cancelar", "\n".join(errores))
            return
        if mismo_detalle:
            self._version += 1
            self.reserva = {**self.reserva, **actualizada}
            self._renderizar()
        self.manager.get_screen("perfil").cargado = False
        self.manager.get_screen("calendario").actualizar_reserva_cancelada(actualizada)
        self.manager.get_screen("reservas").marcar_cancelada(actualizada)
        if visible:
            self.manager.current = "reservas"
            mostrar_dialogo("Reserva cancelada", "Tu reserva fue cancelada correctamente.")

    # ---------- navegación ----------

    def _sesion_expirada(self):
        self.reserva = None
        self.manager.get_screen("reservas").limpiar()
        self.manager.current = "login"
        mostrar_dialogo("Sesión expirada", "Vuelve a iniciar sesión para continuar.")

    def volver(self, *args):
        self.manager.current = "reservas"

    def limpiar(self):
        self.reserva = None
        self._version += 1
        self.cancelando = False
        self._renderizar()
