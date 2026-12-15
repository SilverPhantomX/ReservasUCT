from kivy.metrics import dp
from kivy.uix.image import AsyncImage
from views.portada import Portada, url_portada
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDIconButton
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView

from services.fechas import mostrar_fecha_hora
from services.catalogo_service import CatalogoNoDisponible
from services.reserva_service import formatear_precio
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
    BORDE,
    FONDO,
    GRIS_TEXTO,
    NARANJO,
    VERDE,
)


def _formatear_anticipacion(minutos):
    if minutos is None or minutos <= 0:
        return "Sin anticipación mínima"
    if minutos < 60:
        return f"{minutos} min"
    horas = minutos // 60
    resto = minutos % 60
    if horas < 24:
        return f"{horas} h {resto} min" if resto else f"{horas} h"
    dias = horas // 24
    return f"{dias} día(s)"


class DetalleEstablecimientoScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(theme_bg_color="Custom", md_bg_color=FONDO, **kwargs)
        self.id_establecimiento = None
        self.establecimiento = None
        self.imagenes = []
        self.servicios = []
        self.reglas = None
        self.actualizado_en = None
        self.servicios_guardados = False
        self.cargando = False
        self._cargado_id = None
        self._version = 0
        self._cargando_version = None

        raiz = MDBoxLayout(orientation="vertical")

        barra = MDBoxLayout(
            size_hint_y=None,
            height=ALTO_BARRA,
            md_bg_color=AZUL,
            padding=(dp(8), dp(8)),
            spacing=dp(8),
        )
        barra.add_widget(
            MDIconButton(
                icon="arrow-left",
                theme_icon_color="Custom",
                icon_color=BLANCO,
                pos_hint={"center_y": 0.5},
                on_release=self.volver_inicio,
            )
        )
        textos_barra = MDBoxLayout(
            orientation="vertical",
            adaptive_height=True,
            pos_hint={"center_y": 0.5},
        )
        self.lbl_barra_titulo = MDLabel(
            text="Establecimiento",
            adaptive_height=True,
            bold=True,
            font_style="Title",
            role="medium",
            theme_text_color="Custom",
            text_color=BLANCO,
            shorten=True,
            shorten_from="right",
        )
        self.lbl_barra_subtitulo = MDLabel(
            text="Detalle y servicios",
            adaptive_height=True,
            font_style="Body",
            role="small",
            theme_text_color="Custom",
            text_color=(1, 1, 1, 0.8),
        )
        textos_barra.add_widget(self.lbl_barra_titulo)
        textos_barra.add_widget(self.lbl_barra_subtitulo)
        barra.add_widget(textos_barra)
        barra.add_widget(
            MDIconButton(
                icon="refresh",
                theme_icon_color="Custom",
                icon_color=BLANCO,
                pos_hint={"center_y": 0.5},
                on_release=lambda *_: self.cargar_datos(forzar=True),
            )
        )
        raiz.add_widget(barra)

        self.contenido = MDBoxLayout(
            orientation="vertical",
            adaptive_height=True,
            spacing=dp(14),
        )
        ajustar_ancho(self.contenido)

        scroll = MDScrollView()
        scroll.add_widget(self.contenido)
        raiz.add_widget(scroll)

        self.pie = MDBoxLayout(
            adaptive_height=True,
            padding=(dp(16), dp(10)),
            md_bg_color=BLANCO,
            line_color=BORDE,
        )
        self.btn_reservar = boton_principal(
            "RESERVAR EN ESTE ESTABLECIMIENTO",
            lambda *_: self.iniciar_reserva(),
            icono="calendar-check",
        )
        self.btn_reservar.disabled = True
        self.pie.add_widget(self.btn_reservar)
        raiz.add_widget(self.pie)

        self.add_widget(raiz)

    def seleccionar_establecimiento(self, datos_basicos):
        """Prepara la pantalla con los datos iniciales desde Inicio."""
        nuevo_id = datos_basicos.get("id_establecimiento")
        self._version += 1
        self._cargando_version = None
        self.cargando = False
        self._cargado_id = None
        self.servicios = []
        self.imagenes = []
        self.reglas = None
        self.actualizado_en = None
        self.servicios_guardados = False
        self.id_establecimiento = nuevo_id
        self.establecimiento = datos_basicos
        self.lbl_barra_titulo.text = datos_basicos.get("nombre") or "Establecimiento"
        categoria = (datos_basicos.get("categoria") or {}).get("nombre", "")
        self.lbl_barra_subtitulo.text = categoria or "Detalle y servicios"
        self.btn_reservar.disabled = True
        self._mostrar_estado_cargando()

    def on_enter(self, *args):
        from kivy.clock import Clock
        self.sondeo_preparacion = Clock.schedule_interval(self.actualizar_preparacion, 4)
        if self.id_establecimiento is None:
            self.contenido.clear_widgets()
            self.contenido.add_widget(
                estado_vacio(
                    "store-outline",
                    "Sin establecimiento seleccionado",
                    "Elige un establecimiento en Inicio para ver su detalle.",
                )
            )
            return
        app = MDApp.get_running_app()
        if self.actualizado_en is not None and app.sesion.esta_activa():
            self.cargar_datos(forzar=True)
        elif self._cargado_id != self.id_establecimiento and self._cargando_version != self._version:
            self.cargar_datos()

    def _mostrar_estado_cargando(self):
        self.contenido.clear_widgets()
        self.contenido.add_widget(
            MDLabel(
                text="Cargando información del establecimiento...",
                halign="center",
                adaptive_height=True,
                theme_text_color="Custom",
                text_color=GRIS_TEXTO,
            )
        )

    def cargar_datos(self, forzar=False):
        if self.id_establecimiento is None or (self.cargando and not forzar):
            return
        if not forzar and self._cargado_id == self.id_establecimiento:
            return
        if forzar:
            self._version += 1
        self.cargando = True
        self.btn_reservar.disabled = True
        version = self._version
        self._cargando_version = version
        id_objetivo = self.id_establecimiento
        app = MDApp.get_running_app()
        solo_guardado = not app.sesion.esta_activa()

        def consultar():
            try:
                return app.catalogo.consultar_detalle(id_objetivo, solo_guardado=solo_guardado)
            except CatalogoNoDisponible as error:
                return error

        ejecutar_con_carga(
            consultar,
            lambda resultado: self._al_cargar(version, id_objetivo, resultado),
            lambda mensaje: self._al_error(version, mensaje),
            "Cargando detalle...",
        )

    def _al_cargar(self, version, id_objetivo, resultado):
        if version != self._version or id_objetivo != self.id_establecimiento:
            return
        self.cargando = False
        self._cargando_version = None
        if isinstance(resultado, CatalogoNoDisponible):
            self._al_error(version, str(resultado))
            return

        self.establecimiento = resultado.establecimiento
        self.imagenes = resultado.imagenes
        self.servicios = resultado.servicios or []
        self.reglas = resultado.reglas
        self.actualizado_en = resultado.actualizado_en
        self.servicios_guardados = resultado.servicios is not None
        self._cargado_id = id_objetivo
        self._renderizar()
        if resultado.actualizado_en is None:
            MDApp.get_running_app().catalogo.preparador.programar(resultado)
        self.actualizar_preparacion()

    def on_leave(self, *_):
        evento = getattr(self, "sondeo_preparacion", None)
        if evento:
            evento.cancel()

    def actualizar_preparacion(self, *_):
        if self.cargando or not self.id_establecimiento or self._cargado_id != self.id_establecimiento:
            return
        sitio = self.id_establecimiento
        version = self._version
        app = MDApp.get_running_app()
        def presentar(texto):
            if version == self._version and self.manager.current == self.name:
                categoria = (self.establecimiento.get("categoria") or {}).get("nombre")
                self.lbl_barra_subtitulo.text = texto or categoria or "Detalle y servicios"
        from services.tareas import ejecutar_tarea
        ejecutar_tarea(lambda: app.catalogo.preparador.estado(sitio), presentar, lambda _: None)

    def _al_error(self, version, mensaje):
        if version != self._version:
            return
        self.cargando = False
        self._cargando_version = None
        self._cargado_id = None
        self.servicios = []
        self.btn_reservar.disabled = True
        self.contenido.clear_widgets()
        self.contenido.add_widget(estado_vacio("alert-circle-outline", "No se pudo cargar", mensaje))
        if MDApp.get_running_app().sesion.esta_activa():
            self.contenido.add_widget(
                boton_contorno("REINTENTAR", AZUL, lambda *_: self.cargar_datos(forzar=True))
            )

    def _renderizar(self):
        self.contenido.clear_widgets()
        est = self.establecimiento or {}
        nombre = est.get("nombre") or "Establecimiento"
        categoria = (est.get("categoria") or {}).get("nombre", "")
        self.lbl_barra_titulo.text = nombre
        self.lbl_barra_subtitulo.text = categoria or "Detalle y servicios"
        guardado = self.actualizado_en is not None
        self.btn_reservar.etiqueta.text = "Preparar solicitud" if guardado else "RESERVAR EN ESTE ESTABLECIMIENTO"
        if guardado:
            self.contenido.add_widget(tarjeta(
                MDLabel(
                    text=f"Actualizado el {mostrar_fecha_hora(self.actualizado_en.isoformat(), dispositivo=True)}",
                    adaptive_height=True, theme_text_color="Custom", text_color=GRIS_TEXTO,
                ),
                color=AZUL_SUAVE,
            ))

        # Imagen principal / portada
        portada = (MDApp.get_running_app().catalogo.portadas.disponible(est.get("id_establecimiento"), self.imagenes)
                   if guardado else url_portada(self.imagenes))
        self.contenido.add_widget(Portada(url=portada, size_hint_y=None, height=dp(180)))

        # Galería adicional si hay más imágenes
        extras = [
            img.get("imagen_url")
            for img in self.imagenes
            if not guardado and img.get("imagen_url") and img.get("imagen_url") != portada
            and str(img.get("imagen_url")).startswith(("http://", "https://"))
        ]
        if extras:
            galeria_scroll = MDScrollView(do_scroll_x=True, do_scroll_y=False, size_hint_y=None, height=dp(96))
            fila_galeria = MDBoxLayout(adaptive_width=True, spacing=dp(8), padding=(0, dp(4)))
            for url in extras[:10]:
                fila_galeria.add_widget(
                    AsyncImage(source=url, size_hint=(None, None), size=(dp(120), dp(88)))
                )
            galeria_scroll.add_widget(fila_galeria)
            self.contenido.add_widget(galeria_scroll)

        # Información general
        bloque_info = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        encabezado = MDBoxLayout(adaptive_height=True, spacing=dp(8))
        encabezado.add_widget(
            MDLabel(text=nombre, bold=True, adaptive_height=True, font_style="Headline", role="small")
        )
        if categoria:
            encabezado.add_widget(chip(categoria, AZUL))
        bloque_info.add_widget(encabezado)

        descripcion = (est.get("descripcion") or "").strip()
        if not guardado:
            bloque_info.add_widget(
                MDLabel(
                    text=descripcion or "Sin descripción registrada.",
                    adaptive_height=True,
                    theme_text_color="Custom",
                    text_color=GRIS_TEXTO,
                )
            )

        ubicacion_partes = [est[k] for k in ("direccion", "ciudad", "region", "pais") if est.get(k)]
        if ubicacion_partes:
            bloque_info.add_widget(fila_icono("map-marker-outline", ", ".join(ubicacion_partes)))
        if est.get("telefono"):
            bloque_info.add_widget(fila_icono("phone-outline", est["telefono"]))
        if est.get("correo"):
            bloque_info.add_widget(fila_icono("email-outline", est["correo"]))
        if est.get("zona_horaria"):
            bloque_info.add_widget(fila_icono("earth", f"Zona horaria: {est['zona_horaria']}"))

        self.contenido.add_widget(tarjeta(bloque_info, color=BLANCO))

        # Reglas del establecimiento
        if self.reglas:
            self.contenido.add_widget(self._construir_tarjeta_reglas(self.reglas))

        # Servicios disponibles
        self.contenido.add_widget(
            MDLabel(
                text="Servicios guardados" if guardado else "Servicios disponibles",
                bold=True,
                adaptive_height=True,
                font_style="Title",
                role="medium",
            )
        )

        if not self.servicios:
            mensaje = "Este establecimiento no tiene servicios disponibles en este momento."
            if guardado:
                mensaje = (
                    "La última consulta no encontró servicios." if self.servicios_guardados
                    else "Los servicios de este establecimiento aún no están guardados."
                )
            self.contenido.add_widget(
                tarjeta(
                    MDLabel(
                        text=mensaje,
                        adaptive_height=True,
                        theme_text_color="Custom",
                        text_color=GRIS_TEXTO,
                    ),
                    color=BLANCO,
                )
            )
            self.btn_reservar.disabled = True
        else:
            self.btn_reservar.disabled = guardado and not self.puede_preparar_offline()
            for servicio in self.servicios:
                self.contenido.add_widget(self._construir_tarjeta_servicio(servicio, guardado=guardado))

    def _construir_tarjeta_reglas(self, reglas):
        confirmacion = (
            "Confirmación automática al reservar"
            if reglas.get("confirmacion_automatica")
            else "Requiere aprobación del establecimiento"
        )
        asignacion = (
            "Asignación automática de recurso"
            if reglas.get("modo_asignacion") == "automatica"
            else "Puedes elegir el recurso disponible"
        )
        acompanantes = (
            "Permite acompañantes según capacidad"
            if reglas.get("permite_acompanantes")
            else "Solo reserva individual (1 persona)"
        )
        motivo = (
            "Motivo de reserva obligatorio"
            if reglas.get("requiere_motivo")
            else "Motivo de reserva opcional"
        )
        min_ant = _formatear_anticipacion(reglas.get("anticipacion_minima_minutos"))
        max_dias = reglas.get("anticipacion_maxima_dias", 30)
        cancelacion = (
            f"Cancelación permitida hasta {reglas.get('horas_limite_cancelacion', 0)} h antes"
            if reglas.get("permite_cancelacion")
            else "No permite cancelación desde la app"
        )

        elementos = [
            MDLabel(text="Reglas de reserva", bold=True, adaptive_height=True, font_style="Title", role="small"),
            fila_icono("check-decagram-outline", confirmacion, VERDE if reglas.get("confirmacion_automatica") else NARANJO),
            fila_icono("door-open", asignacion),
            fila_icono("account-group-outline", acompanantes),
            fila_icono("text-box-outline", motivo),
            fila_icono("clock-outline", f"Anticipación: mín. {min_ant} · máx. {max_dias} días"),
            fila_icono("calendar-remove-outline", cancelacion),
        ]

        if reglas.get("max_reservas_activas") is not None:
            elementos.append(
                fila_icono(
                    "counter",
                    f"Máximo {reglas['max_reservas_activas']} reserva(s) activa(s) en este lugar",
                )
            )

        if reglas.get("requiere_codigo_acceso"):
            elementos.append(
                fila_icono("key-outline", "Genera código de acceso al confirmarse")
            )

        instrucciones = (reglas.get("instrucciones_reserva") or "").strip()
        if instrucciones:
            elementos.append(
                MDLabel(
                    text=f"Instrucciones: {instrucciones}",
                    adaptive_height=True,
                    theme_text_color="Custom",
                    text_color=GRIS_TEXTO,
                    font_style="Body",
                    role="small",
                )
            )

        return tarjeta(*elementos, color=AZUL_SUAVE)

    def _construir_tarjeta_servicio(self, servicio, *, guardado=False):
        nombre = servicio.get("nombre") or "Servicio"
        descripcion = (servicio.get("descripcion") or "").strip()
        duracion = servicio.get("duracion_minutos", 0)
        precio = formatear_precio(servicio.get("precio", 0), servicio.get("moneda", "CLP"))

        cabecera = MDBoxLayout(adaptive_height=True, spacing=dp(8))
        cabecera.add_widget(MDLabel(text=nombre, bold=True, adaptive_height=True))
        cabecera.add_widget(chip(precio, AZUL))

        elementos = [cabecera]
        if descripcion:
            elementos.append(
                MDLabel(
                    text=descripcion,
                    adaptive_height=True,
                    theme_text_color="Custom",
                    text_color=GRIS_TEXTO,
                )
            )
        elementos.append(fila_icono("timer-outline", f"Duración: {duracion} minutos"))
        if not guardado:
            elementos.append(
                boton_contorno(
                    "Reservar este servicio",
                    AZUL,
                    lambda *_, s=servicio: self.iniciar_reserva(s),
                    icono="calendar-plus",
                )
            )
        return tarjeta(*elementos, color=BLANCO)

    def iniciar_reserva(self, servicio=None):
        app = MDApp.get_running_app()
        offline = self.actualizado_en is not None
        if self.cargando or (offline and not self.puede_preparar_offline()) or (not offline and not app.sesion.esta_activa()):
            return
        if not self.servicios:
            mostrar_dialogo("Sin servicios", "Este establecimiento aún no tiene servicios disponibles.")
            return
        servicio_inicial = servicio or self.servicios[0]
        formulario = self.manager.get_screen("formulario")
        formulario.configurar_reserva(
            establecimiento=self.establecimiento,
            servicios=self.servicios,
            reglas=self.reglas,
            servicio_inicial=servicio_inicial,
            offline=offline,
        )
        self.manager.current = "formulario"
        if not offline:
            app.analitica.registrar("flujo_reserva_iniciado")

    def puede_preparar_offline(self):
        sesion = MDApp.get_running_app().sesion
        return (getattr(sesion, "acceso_local", lambda: False)()
                and self.reglas.get("modo_asignacion") in {"manual", "automatica"}
                and bool(self.servicios) and all("id_servicio" in s for s in self.servicios))

    def volver_inicio(self, *args):
        self.manager.current = "inicio"
