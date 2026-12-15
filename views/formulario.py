from kivy.metrics import dp
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonText, MDIconButton
from kivymd.uix.label import MDLabel
from kivymd.uix.menu import MDDropdownMenu
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText

from services.reserva_service import (
    crear_reserva,
    formatear_fecha_legible,
    formatear_hora_iso,
    formatear_precio,
)
from views.componentes import (
    ajustar_ancho,
    boton_contorno,
    boton_principal,
    ejecutar_con_carga,
    estado_vacio,
    fila_icono,
    mostrar_dialogo,
    tarjeta,
    visible_en_scroll,
)
from views.estilos import (
    ALTO_BARRA,
    AZUL,
    AZUL_SUAVE,
    BLANCO,
    BORDE,
    FONDO,
    GRIS_TEXTO,
    GUINDA,
)


class FormularioScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(theme_bg_color="Custom", md_bg_color=FONDO, **kwargs)

        self.establecimiento = None
        self.servicios = []
        self.reglas = {}
        self.servicio_actual = None
        self.recursos = []
        self.recurso_actual = None
        self.cantidad_personas = 1
        self.fecha_seleccionada = None
        self.disponibilidad = None
        self.horario_seleccionado = None
        self.offline = False
        self.solicitud_editada = None
        self.procesando = False
        self._menu_abierto = None
        self._recursos_version = 0

        raiz = MDBoxLayout(orientation="vertical")

        # Barra superior con botón volver
        barra = MDBoxLayout(
            size_hint_y=None,
            height=ALTO_BARRA,
            md_bg_color=AZUL,
            padding=(dp(8), dp(8)),
            spacing=dp(8),
        )
        self.btn_volver = MDIconButton(
            icon="arrow-left",
            theme_icon_color="Custom",
            icon_color=BLANCO,
            pos_hint={"center_y": 0.5},
            on_release=self.volver_detalle,
        )
        barra.add_widget(self.btn_volver)
        textos_barra = MDBoxLayout(orientation="vertical", adaptive_height=True, pos_hint={"center_y": 0.5})
        textos_barra.add_widget(
            MDLabel(
                text="Nueva reserva",
                adaptive_height=True,
                bold=True,
                font_style="Title",
                role="medium",
                theme_text_color="Custom",
                text_color=BLANCO,
            )
        )
        self.lbl_establecimiento_barra = MDLabel(
            text="Configura tu reserva",
            adaptive_height=True,
            font_style="Body",
            role="small",
            theme_text_color="Custom",
            text_color=(1, 1, 1, 0.8),
            shorten=True,
            shorten_from="right",
        )
        textos_barra.add_widget(self.lbl_establecimiento_barra)
        barra.add_widget(textos_barra)
        raiz.add_widget(barra)

        self.scroll = MDScrollView()
        self.contenido = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(14))
        ajustar_ancho(self.contenido)

        # Contenedor del formulario real
        self.caja_formulario = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(14))

        # Tarjeta de resumen / instrucciones del establecimiento
        self.lbl_resumen_servicio = MDLabel(text="", adaptive_height=True, bold=True)
        self.lbl_reglas_info = MDLabel(
            text="",
            adaptive_height=True,
            theme_text_color="Custom",
            text_color=GRIS_TEXTO,
            font_style="Body",
            role="small",
        )
        self.tarjeta_info = tarjeta(self.lbl_resumen_servicio, self.lbl_reglas_info, color=AZUL_SUAVE)
        self.caja_formulario.add_widget(self.tarjeta_info)

        # Selector de servicio
        self.caja_formulario.add_widget(MDLabel(text="Servicio", bold=True, adaptive_height=True))
        self.txt_servicio = MDButtonText(text="Seleccionar servicio", pos_hint={"center_x": 0.5, "center_y": 0.5})
        self.btn_servicio = MDButton(
            self.txt_servicio,
            style="outlined",
            theme_width="Custom",
            size_hint_x=1,
            on_release=self.abrir_menu_servicios,
        )
        self.caja_formulario.add_widget(self.btn_servicio)

        # Selector de cantidad de personas
        self.caja_formulario.add_widget(MDLabel(text="Cantidad de personas", bold=True, adaptive_height=True))
        fila_personas = MDBoxLayout(
            adaptive_height=True,
            spacing=dp(12),
            padding=(dp(12), dp(6)),
            md_bg_color=BLANCO,
            radius=[dp(12)],
            line_color=BORDE,
        )
        self.btn_menos = MDIconButton(
            icon="minus-circle-outline",
            theme_icon_color="Custom",
            icon_color=AZUL,
            on_release=lambda *_: self.cambiar_personas(-1),
        )
        self.lbl_personas = MDLabel(
            text="1 persona",
            halign="center",
            bold=True,
            adaptive_height=True,
            pos_hint={"center_y": 0.5},
        )
        self.btn_mas = MDIconButton(
            icon="plus-circle-outline",
            theme_icon_color="Custom",
            icon_color=AZUL,
            on_release=lambda *_: self.cambiar_personas(1),
        )
        fila_personas.add_widget(self.btn_menos)
        fila_personas.add_widget(self.lbl_personas)
        fila_personas.add_widget(self.btn_mas)
        self.caja_formulario.add_widget(fila_personas)
        self.lbl_nota_personas = MDLabel(
            text="",
            adaptive_height=True,
            theme_text_color="Custom",
            text_color=GRIS_TEXTO,
            font_style="Body",
            role="small",
        )
        self.caja_formulario.add_widget(self.lbl_nota_personas)

        # Selector de recurso (se adapta a modo_asignacion)
        self.lbl_titulo_recurso = MDLabel(text="Recurso", bold=True, adaptive_height=True)
        self.caja_formulario.add_widget(self.lbl_titulo_recurso)
        self.txt_recurso = MDButtonText(text="Seleccionar recurso", pos_hint={"center_x": 0.5, "center_y": 0.5})
        self.btn_recurso = MDButton(
            self.txt_recurso,
            style="outlined",
            theme_width="Custom",
            size_hint_x=1,
            on_release=self.abrir_menu_recursos,
        )
        self.caja_formulario.add_widget(self.btn_recurso)
        self.lbl_estado_recurso = MDLabel(
            text="",
            adaptive_height=True,
            theme_text_color="Custom",
            text_color=GRIS_TEXTO,
            font_style="Body",
            role="small",
        )
        self.caja_formulario.add_widget(self.lbl_estado_recurso)

        # Fecha y horario (conectados con Calendario y API /disponibilidad)
        self.caja_formulario.add_widget(MDLabel(text="Fecha y horario", bold=True, adaptive_height=True))
        self.txt_fecha = MDButtonText(text="Elegir fecha en el calendario", pos_hint={"center_x": 0.5, "center_y": 0.5})
        self.btn_fecha = MDButton(
            self.txt_fecha,
            style="outlined",
            theme_width="Custom",
            size_hint_x=1,
            on_release=self.ir_a_calendario,
        )
        self.caja_formulario.add_widget(self.btn_fecha)

        self.txt_horario = MDButtonText(text="Horario no seleccionado", pos_hint={"center_x": 0.5, "center_y": 0.5})
        self.btn_horario = MDButton(
            self.txt_horario,
            style="outlined",
            theme_width="Custom",
            size_hint_x=1,
            disabled=True,
            on_release=self.abrir_menu_horarios,
        )
        self.caja_formulario.add_widget(self.btn_horario)

        # Motivo y observaciones según reglas
        self.lbl_titulo_motivo = MDLabel(text="Motivo de la reserva", bold=True, adaptive_height=True)
        self.caja_formulario.add_widget(self.lbl_titulo_motivo)
        self.hint_motivo = MDTextFieldHintText(text="Motivo de la reserva")
        self.campo_motivo = MDTextField(self.hint_motivo, mode="outlined", multiline=False)
        self.caja_formulario.add_widget(self.campo_motivo)

        self.campo_observaciones = MDTextField(
            MDTextFieldHintText(text="Observaciones (opcional)"),
            mode="outlined",
            multiline=True,
        )
        self.caja_formulario.add_widget(self.campo_observaciones)

        self.btn_confirmar = boton_principal(
            "CONFIRMAR RESERVA",
            self.solicitar_confirmacion,
            icono="check-circle-outline",
        )
        self.texto_confirmar = next(
            hijo for hijo in self.btn_confirmar.children if isinstance(hijo, MDButtonText)
        )
        self.variante_confirmar = None
        self.caja_formulario.add_widget(self.btn_confirmar)
        self.campo_motivo.bind(text=self.actualizar_boton_guardar)
        self.campo_observaciones.bind(text=self.actualizar_boton_guardar)
        self.caja_formulario.add_widget(
            boton_contorno("VER MIS RESERVAS", AZUL, lambda *_: setattr(self.manager, "current", "reservas"))
        )

        # Estado vacío cuando no hay establecimiento seleccionado
        self.caja_vacia = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(12))

        self.scroll.add_widget(self.contenido)
        raiz.add_widget(self.scroll)
        self.add_widget(raiz)
        self._renderizar_contenedor()

    def configurar_reserva(self, establecimiento, servicios, reglas, servicio_inicial=None, *, offline=False, editar=None):
        """Inicializa el formulario con el establecimiento, servicios y reglas obtenidos de la API."""
        self.offline, self.solicitud_editada = offline, editar
        self.establecimiento = establecimiento
        self.servicios = servicios or []
        self.reglas = reglas or {}
        self.servicio_actual = servicio_inicial or (self.servicios[0] if self.servicios else None)
        self.cantidad_personas = 1
        self.recursos = []
        self.recurso_actual = None
        self.fecha_seleccionada = None
        self.disponibilidad = None
        self.horario_seleccionado = None
        self.campo_motivo.text = ""
        self.campo_observaciones.text = ""

        self.lbl_establecimiento_barra.text = (establecimiento or {}).get("nombre", "Nueva reserva")
        self._actualizar_campos_reglas()
        self._renderizar_contenedor()
        self._cargar_recursos_si_corresponde()

    def editar_solicitud(self, ficha, solicitud):
        datos = solicitud["datos"]
        servicio = next((s for s in ficha.servicios or [] if s.get("id_servicio") == datos["id_servicio"]), None)
        if not servicio or ficha.reglas.get("modo_asignacion") not in {"manual", "automatica"}:
            mostrar_dialogo("Copia incompleta", "Consulta el establecimiento con conexión antes de editar.")
            return False
        self.configurar_reserva(ficha.establecimiento, ficha.servicios, ficha.reglas, servicio,
                                offline=MDApp.get_running_app().sin_conexion(), editar=solicitud["id"])
        self.cantidad_personas = datos["cantidad_personas"]
        self.campo_motivo.text = datos.get("motivo") or ""
        self.campo_observaciones.text = datos.get("observaciones") or ""
        self._cargar_recursos_si_corresponde()
        self._actualizar_campos_reglas()
        return True

    def on_pre_enter(self, *args):
        self.cambiar_conexion(MDApp.get_running_app().sin_conexion())
        self._renderizar_contenedor()
        self.actualizar_configuracion(registrar=False)

    def cambiar_conexion(self, offline):
        if self.offline == offline or not self._tiene_contexto():
            return
        self.offline = offline
        self._limpiar_fecha_y_horario()
        self._actualizar_campos_reglas()
        self._cargar_recursos_si_corresponde()
        self.actualizar_configuracion(registrar=False)

    def actualizar_configuracion(self, _dt=0, *, registrar=True):
        if self.manager.current != self.name or not self._tiene_contexto():
            return
        if self.guarda_en_cola():
            self.texto_confirmar.text = "Guardar solicitud"
            return
        app = MDApp.get_running_app()
        app.configuracion_remota.recargar()
        texto, self.variante_confirmar = app.configuracion_remota.presentacion(app.analitica.sesion)
        self.texto_confirmar.text = texto
        if registrar and visible_en_scroll(self.texto_confirmar, self.scroll):
            app.analitica.registrar_variante(self.variante_confirmar)

    def guarda_en_cola(self):
        return self.offline or self.solicitud_editada is not None

    def _tiene_contexto(self):
        return self.establecimiento is not None and bool(self.servicios)

    def _renderizar_contenedor(self):
        self.contenido.clear_widgets()
        if not self._tiene_contexto():
            self.btn_volver.opacity = 0
            self.btn_volver.disabled = True
            self.lbl_establecimiento_barra.text = "Sin establecimiento"
            self.caja_vacia.clear_widgets()
            self.caja_vacia.add_widget(
                estado_vacio(
                    "calendar-edit",
                    "Elige un establecimiento",
                    "Selecciona un establecimiento en Inicio para ver sus servicios y crear una reserva.",
                )
            )
            self.caja_vacia.add_widget(
                boton_contorno("IR A INICIO", AZUL, lambda *_: setattr(self.manager, "current", "inicio"))
            )
            self.contenido.add_widget(self.caja_vacia)
            return

        self.btn_volver.opacity = 1
        self.btn_volver.disabled = False
        self.contenido.add_widget(self.caja_formulario)
        self._actualizar_campos_reglas()

    def _actualizar_campos_reglas(self):
        if not self._tiene_contexto():
            return

        # Servicio seleccionado
        if self.servicio_actual:
            precio = formatear_precio(
                self.servicio_actual.get("precio", 0),
                self.servicio_actual.get("moneda", "CLP"),
            )
            duracion = self.servicio_actual.get("duracion_minutos", 0)
            self.txt_servicio.text = f"{self.servicio_actual['nombre']} · {duracion} min · {precio}"
            self.lbl_resumen_servicio.text = f"{self.servicio_actual['nombre']} ({duracion} min · {precio})"
        else:
            self.txt_servicio.text = "Seleccionar servicio"
            self.lbl_resumen_servicio.text = "Selecciona un servicio"

        # Información de reglas
        notas_reglas = []
        if self.reglas.get("confirmacion_automatica"):
            notas_reglas.append("Confirmación automática")
        else:
            notas_reglas.append("Sujeta a confirmación del establecimiento")
        if self.reglas.get("requiere_codigo_acceso"):
            notas_reglas.append("Incluye código de acceso")
        instrucciones = (self.reglas.get("instrucciones_reserva") or "").strip()
        texto_reglas = " · ".join(notas_reglas)
        if instrucciones:
            texto_reglas += f"\nInstrucciones: {instrucciones}"
        self.lbl_reglas_info.text = texto_reglas

        # Acompañantes / cantidad de personas
        permite_acomp = bool(self.reglas.get("permite_acompanantes", True))
        if not permite_acomp:
            self.cantidad_personas = 1
            self.btn_menos.disabled = True
            self.btn_mas.disabled = True
            self.lbl_nota_personas.text = "Este establecimiento solo permite reservas individuales (1 persona)."
        else:
            self.btn_menos.disabled = self.cantidad_personas <= 1
            max_cap = self._capacidad_maxima_actual()
            if self.offline and self.reglas.get("modo_asignacion") == "automatica":
                max_cap = max(self.cantidad_personas, 1)
            self.btn_mas.disabled = max_cap is not None and self.cantidad_personas >= max_cap
            self.lbl_nota_personas.text = (
                f"Capacidad máxima disponible: {max_cap} persona(s)."
                if max_cap is not None
                else "Ajusta la cantidad de personas según necesites."
            )
            if self.offline and self.reglas.get("modo_asignacion") == "automatica":
                self.lbl_nota_personas.text = "La preparación automática guarda horarios para una persona."
        self.lbl_personas.text = f"{self.cantidad_personas} persona{'s' if self.cantidad_personas != 1 else ''}"

        # Modo de asignación de recurso
        modo = self.reglas.get("modo_asignacion", "manual")
        if modo == "automatica":
            self.btn_recurso.disabled = True
            self.txt_recurso.text = "Asignación automática"
            self.lbl_estado_recurso.text = "El establecimiento asignará automáticamente un recurso compatible."
        else:
            if self.recurso_actual:
                self.txt_recurso.text = (
                    f"{self.recurso_actual['nombre']} ({self.recurso_actual['tipo']}, cap. {self.recurso_actual['capacidad']})"
                )
            elif self.recursos:
                self.txt_recurso.text = "Seleccionar recurso"
            else:
                self.txt_recurso.text = "Sin recursos disponibles"
            self.btn_recurso.disabled = len(self.recursos) == 0

        # Fecha y horario
        if self.fecha_seleccionada:
            self.txt_fecha.text = f"Fecha: {formatear_fecha_legible(self.fecha_seleccionada)}"
        else:
            self.txt_fecha.text = "Elegir fecha en el calendario"

        horarios = (self.disponibilidad or {}).get("horarios") or []
        zona = (self.disponibilidad or {}).get("zona_horaria") or self.establecimiento.get("zona_horaria")
        if self.horario_seleccionado:
            ini = formatear_hora_iso(self.horario_seleccionado["fecha_inicio"], zona)
            fin = formatear_hora_iso(self.horario_seleccionado["fecha_termino"], zona)
            self.txt_horario.text = f"Horario: {ini} – {fin}"
            self.btn_horario.disabled = False
        elif horarios:
            self.txt_horario.text = "Seleccionar horario disponible"
            self.btn_horario.disabled = False
        else:
            self.txt_horario.text = "Elige una fecha para ver horarios"
            self.btn_horario.disabled = True

        # Motivo obligatorio vs opcional
        if self.reglas.get("requiere_motivo"):
            self.lbl_titulo_motivo.text = "Motivo de la reserva (obligatorio) *"
            self.hint_motivo.text = "Indica el motivo de tu reserva *"
        else:
            self.lbl_titulo_motivo.text = "Motivo de la reserva (opcional)"
            self.hint_motivo.text = "Motivo de la reserva (opcional)"
        self.actualizar_boton_guardar()

    def actualizar_boton_guardar(self, *_):
        self.btn_confirmar.disabled = bool(self.guarda_en_cola() and self._validar_formulario())

    def _capacidad_maxima_actual(self):
        if self.reglas.get("modo_asignacion", "manual") == "manual" and self.recursos:
            return max(r.get("capacidad", 1) for r in self.recursos)
        return None

    def _limpiar_fecha_y_horario(self):
        self.fecha_seleccionada = None
        self.disponibilidad = None
        self.horario_seleccionado = None

    def cambiar_personas(self, delta):
        if not self.reglas.get("permite_acompanantes", True):
            return
        nuevo = max(1, self.cantidad_personas + delta)
        if nuevo == self.cantidad_personas:
            return
        self.cantidad_personas = nuevo
        self._limpiar_fecha_y_horario()
        self._actualizar_campos_reglas()
        self._cargar_recursos_si_corresponde()

    def _cargar_recursos_si_corresponde(self):
        if not self._tiene_contexto() or not self.servicio_actual:
            return
        if self.reglas.get("modo_asignacion", "manual") == "automatica":
            self.recursos = []
            self.recurso_actual = None
            self._actualizar_campos_reglas()
            return

        self._recursos_version += 1
        version = self._recursos_version
        id_est = self.establecimiento["id_establecimiento"]
        id_srv = self.servicio_actual["id_servicio"]
        cantidad = self.cantidad_personas

        self.lbl_estado_recurso.text = "Cargando recursos compatibles..."
        self.btn_recurso.disabled = True

        app = MDApp.get_running_app()
        offline = self.offline
        ejecutar_con_carga(
            lambda: app.catalogo.recursos(id_est, id_srv, cantidad, offline=offline),
            lambda resultado: self._al_cargar_recursos(version, resultado),
            lambda mensaje: self._al_error_recursos(version, mensaje),
            "Cargando recursos...",
        )

    def _al_cargar_recursos(self, version, resultado):
        if version != self._recursos_version:
            return
        errores, recursos = resultado
        if errores:
            self.recursos = []
            self.recurso_actual = None
            self.lbl_estado_recurso.text = "\n".join(errores)
            self._actualizar_campos_reglas()
            return

        self.recursos = recursos or []
        if self.recurso_actual:
            coincide = next(
                (r for r in self.recursos if r["id_recurso"] == self.recurso_actual["id_recurso"]),
                None,
            )
            self.recurso_actual = coincide
        if self.recurso_actual is None and len(self.recursos) == 1:
            self.recurso_actual = self.recursos[0]

        if not self.recursos:
            self.lbl_estado_recurso.text = (
                f"No hay recursos con capacidad para {self.cantidad_personas} persona(s)."
            )
        else:
            self.lbl_estado_recurso.text = f"{len(self.recursos)} recurso(s) compatible(s) encontrado(s)."
        self._actualizar_campos_reglas()

    def _al_error_recursos(self, version, mensaje):
        if version != self._recursos_version:
            return
        self.recursos = []
        self.recurso_actual = None
        self.lbl_estado_recurso.text = mensaje
        self._actualizar_campos_reglas()

    def _abrir_menu(self, caller, items):
        if self._menu_abierto:
            self._menu_abierto.dismiss()
        self._menu_abierto = MDDropdownMenu(caller=caller, items=items)
        self._menu_abierto.open()

    def abrir_menu_servicios(self, *args):
        if not self.servicios:
            return
        items = []
        for s in self.servicios:
            precio = formatear_precio(s.get("precio", 0), s.get("moneda", "CLP"))
            texto = f"{s['nombre']} ({s.get('duracion_minutos', 0)} min · {precio})"
            items.append({"text": texto, "on_release": lambda srv=s: self._seleccionar_servicio(srv)})
        self._abrir_menu(self.btn_servicio, items)

    def _seleccionar_servicio(self, servicio):
        if self._menu_abierto:
            self._menu_abierto.dismiss()
        if self.servicio_actual and servicio["id_servicio"] == self.servicio_actual["id_servicio"]:
            return
        self.servicio_actual = servicio
        self.recurso_actual = None
        self._limpiar_fecha_y_horario()
        self._actualizar_campos_reglas()
        self._cargar_recursos_si_corresponde()

    def abrir_menu_recursos(self, *args):
        if not self.recursos:
            return
        items = []
        for r in self.recursos:
            texto = f"{r['nombre']} · {r['tipo']} (cap. {r['capacidad']})"
            items.append({"text": texto, "on_release": lambda rec=r: self._seleccionar_recurso(rec)})
        self._abrir_menu(self.btn_recurso, items)

    def _seleccionar_recurso(self, recurso):
        if self._menu_abierto:
            self._menu_abierto.dismiss()
        if self.recurso_actual and recurso["id_recurso"] == self.recurso_actual["id_recurso"]:
            return
        self.recurso_actual = recurso
        self._limpiar_fecha_y_horario()
        self._actualizar_campos_reglas()

    def abrir_menu_horarios(self, *args):
        horarios = (self.disponibilidad or {}).get("horarios") or []
        if not horarios:
            return
        zona = (self.disponibilidad or {}).get("zona_horaria") or self.establecimiento.get("zona_horaria")
        modo = (self.disponibilidad or {}).get("modo_asignacion") or self.reglas.get("modo_asignacion", "manual")
        items = []
        for h in horarios:
            ini = formatear_hora_iso(h["fecha_inicio"], zona)
            fin = formatear_hora_iso(h["fecha_termino"], zona)
            etiqueta = f"{ini} – {fin}"
            if modo == "automatica":
                cupos = h.get("cantidad_recursos_disponibles", 0)
                etiqueta += f" ({cupos} disp.)"
            items.append({"text": etiqueta, "on_release": lambda hor=h: self._seleccionar_horario(hor)})
        self._abrir_menu(self.btn_horario, items)

    def _seleccionar_horario(self, horario):
        if self._menu_abierto:
            self._menu_abierto.dismiss()
        self.horario_seleccionado = horario
        self._actualizar_campos_reglas()

    def ir_a_calendario(self, *args):
        if not self.servicio_actual:
            mostrar_dialogo("Falta servicio", "Primero selecciona un servicio.")
            return
        if self.reglas.get("modo_asignacion", "manual") == "manual" and not self.recurso_actual:
            mostrar_dialogo("Falta recurso", "Primero selecciona un recurso disponible.")
            return
        calendario = self.manager.get_screen("calendario")
        calendario.offline = self.offline
        calendario.configurar_contexto(
            establecimiento=self.establecimiento,
            servicio=self.servicio_actual,
            reglas=self.reglas,
            cantidad_personas=self.cantidad_personas,
            recurso=self.recurso_actual,
            fecha_seleccionada=self.fecha_seleccionada,
        )
        self.manager.current = "calendario"

    def recibir_disponibilidad(self, fecha_dia, datos_disponibilidad, horario):
        """Recibe la fecha, la disponibilidad completa y el horario elegido desde el calendario."""
        self.fecha_seleccionada = fecha_dia
        self.disponibilidad = datos_disponibilidad
        self.horario_seleccionado = horario
        self._actualizar_campos_reglas()

    def _validar_formulario(self):
        errores = []
        if not self.servicio_actual:
            errores.append("Debes seleccionar un servicio.")
        if self.reglas.get("modo_asignacion", "manual") == "manual" and not self.recurso_actual:
            errores.append("Debes seleccionar un recurso.")
        if not self.fecha_seleccionada or not self.horario_seleccionado:
            errores.append("Debes seleccionar una fecha y un horario disponible.")
        motivo = self.campo_motivo.text.strip()
        if self.reglas.get("requiere_motivo") and not motivo:
            errores.append("Este establecimiento exige ingresar un motivo para la reserva.")
        if len(motivo) > 1000:
            errores.append("El motivo no puede superar los 1000 caracteres.")
        if len(self.campo_observaciones.text.strip()) > 2000:
            errores.append("Las observaciones no pueden superar los 2000 caracteres.")
        return errores

    def solicitar_confirmacion(self, *args):
        if self.procesando:
            return
        if not self.guarda_en_cola():
            MDApp.get_running_app().analitica.registrar_variante(self.variante_confirmar)
        errores = self._validar_formulario()
        if errores:
            mostrar_dialogo("Revisa los datos", "\n".join(errores))
            return

        zona = (self.disponibilidad or {}).get("zona_horaria") or self.establecimiento.get("zona_horaria")
        ini = formatear_hora_iso(self.horario_seleccionado["fecha_inicio"], zona)
        fin = formatear_hora_iso(self.horario_seleccionado["fecha_termino"], zona)
        precio = formatear_precio(self.servicio_actual.get("precio", 0), self.servicio_actual.get("moneda", "CLP"))
        recurso_texto = (
            self.recurso_actual["nombre"]
            if self.recurso_actual
            else "Asignación automática"
        )
        resumen = (
            f"Establecimiento: {self.establecimiento.get('nombre', '')}\n"
            f"Servicio: {self.servicio_actual.get('nombre', '')}\n"
            f"Recurso: {recurso_texto}\n"
            f"Fecha: {formatear_fecha_legible(self.fecha_seleccionada)}\n"
            f"Horario: {ini} – {fin}\n"
            f"Personas: {self.cantidad_personas}\n"
            f"Precio: {precio}"
        )
        motivo = self.campo_motivo.text.strip()
        if motivo:
            resumen += f"\nMotivo: {motivo}"

        if self.guarda_en_cola():
            mostrar_dialogo("Guardar solicitud", resumen + "\nLa disponibilidad se verificará al sincronizar.",
                            [("Volver", None), ("Guardar solicitud", self.guardar_solicitud)])
            return
        mostrar_dialogo(
            "Confirmar reserva",
            resumen,
            [
                ("CANCELAR", None),
                ("CONFIRMAR", self.enviar_reserva),
            ],
        )

    def guardar_solicitud(self):
        from services.catalogo_local import CatalogoLocal
        from services.solicitudes_offline import ahora, inicio_utc, timedelta
        app = MDApp.get_running_app()
        if self.procesando or not self.guarda_en_cola() or self._validar_formulario():
            return
        inicio = self.horario_seleccionado["fecha_inicio"]
        try:
            anticipacion = inicio_utc(inicio) - ahora()
            minimo = timedelta(minutes=self.reglas.get("anticipacion_minima_minutos", 0))
            dias = self.reglas.get("anticipacion_maxima_dias")
            if anticipacion < minimo or (type(dias) is int and anticipacion > timedelta(days=dias)):
                raise ValueError("La fecha está fuera del plazo de reserva guardado.")
            if self.recurso_actual and self.cantidad_personas > self.recurso_actual["capacidad"]:
                raise ValueError("La cantidad supera la capacidad guardada.")
            if not self.recurso_actual and not self.horario_seleccionado.get("cantidad_recursos_disponibles"):
                raise ValueError("El horario guardado no tiene recursos compatibles.")
        except (KeyError, TypeError, ValueError) as error:
            mostrar_dialogo("Revisa el horario", str(error))
            return
        datos = {"id_servicio": self.servicio_actual["id_servicio"], "fecha_inicio": inicio,
                 "cantidad_personas": self.cantidad_personas, "motivo": self.campo_motivo.text.strip(),
                 "observaciones": self.campo_observaciones.text.strip()}
        if self.recurso_actual:
            datos["id_recurso"] = self.recurso_actual["id_recurso"]
        resumen = {"establecimiento": self.establecimiento["nombre"], "servicio": self.servicio_actual["nombre"],
                   "recurso": self.recurso_actual["nombre"] if self.recurso_actual else "Asignación automática",
                   "zona": self.establecimiento.get("zona_horaria")}
        ficha = CatalogoLocal.normalizar_detalle({
            "fecha": ahora().isoformat(), "establecimiento": self.establecimiento,
            "servicios": [self.servicio_actual], "reglas": self.reglas,
        })
        id_establecimiento, local = self.establecimiento["id_establecimiento"], self.solicitud_editada
        cuenta = app.sesion.identidad
        self.procesando = True
        def terminar(_):
            self.procesando = False
            app.analitica.registrar("solicitud_offline_editada" if local else "solicitud_offline_creada")
            self.manager.current = "reservas"
        def fallar(mensaje):
            self.procesando = False
            mostrar_dialogo("No se pudo guardar", mensaje)
        ejecutar_con_carga(lambda: app.solicitudes.guardar(
            id_establecimiento, datos, resumen, local=local, cuenta_esperada=cuenta, ficha=ficha,
        ),
                           terminar, fallar, "Guardando solicitud…")

    def enviar_reserva(self):
        if self.procesando:
            return
        app = MDApp.get_running_app()
        if not app.sesion.esta_activa():
            self.manager.current = "login"
            mostrar_dialogo("Sesión requerida", "Inicia sesión para poder realizar una reserva.")
            return

        self.procesando = True
        id_est = self.establecimiento["id_establecimiento"]
        id_srv = self.servicio_actual["id_servicio"]
        id_rec = (
            self.recurso_actual["id_recurso"]
            if self.reglas.get("modo_asignacion", "manual") == "manual" and self.recurso_actual
            else None
        )
        fecha_inicio_iso = self.horario_seleccionado["fecha_inicio"]
        cantidad = self.cantidad_personas
        motivo = self.campo_motivo.text.strip() or None
        observaciones = self.campo_observaciones.text.strip() or None
        intento = app.analitica.iniciar_intento()

        def completar(resultado):
            errores, reserva, sesion_expirada = resultado
            if sesion_expirada:
                desenlace = "sesion_expirada"
            elif errores or not isinstance(reserva, dict) or not reserva.get("id_reserva"):
                desenlace = "sin_confirmar"
            else:
                desenlace = "confirmado"
            app.analitica.terminar_intento(intento, desenlace)
            self._al_crear_reserva(resultado)

        def fallar(mensaje):
            app.analitica.terminar_intento(intento, "sin_confirmar")
            self._al_error_reserva(mensaje)

        ejecutar_con_carga(
            lambda: crear_reserva(
                app.sesion,
                id_est,
                id_srv,
                fecha_inicio_iso,
                cantidad,
                id_rec,
                motivo,
                observaciones,
            ),
            completar,
            fallar,
            "Registrando reserva...",
        )

    def _al_crear_reserva(self, resultado):
        self.procesando = False
        errores, reserva, sesion_expirada = resultado
        if sesion_expirada:
            self.manager.current = "login"
            mostrar_dialogo("Sesión expirada", "Vuelve a iniciar sesión para continuar.")
            return
        if errores:
            mostrar_dialogo("No se pudo reservar", "\n".join(errores))
            return

        confirmacion = self.manager.get_screen("confirmacion_reserva")
        confirmacion.mostrar_resultado(
            reserva=reserva,
            establecimiento=self.establecimiento,
            servicio=self.servicio_actual,
            recurso=self.recurso_actual,
            reglas=self.reglas,
            horario_slot=self.horario_seleccionado,
        )
        self.manager.current = "confirmacion_reserva"

    def _al_error_reserva(self, mensaje):
        self.procesando = False
        mostrar_dialogo("Error", mensaje)

    def volver_detalle(self, *args):
        self.manager.current = "detalle_establecimiento"
