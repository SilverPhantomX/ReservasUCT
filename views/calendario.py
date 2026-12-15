import calendar
from datetime import datetime, timedelta

from kivy.clock import Clock
from kivy.metrics import dp
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonIcon, MDButtonText, MDIconButton
from kivymd.uix.gridlayout import MDGridLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView

from services.catalogo_service import horarios_guardados_para_dia
from services.reserva_service import (
    fecha_hoy_zona,
    formatear_fecha_legible,
    formatear_hora_iso,
)
from services.mis_reservas_service import listar_mis_reservas, separar_reservas
from services.preparacion_offline import HORIZONTE
from services.tareas import ejecutar_tarea
from views.componentes import (
    ajustar_ancho,
    boton_contorno,
    boton_principal,
    ejecutar_con_carga,
    estado_vacio,
    tarjeta,
)
from views.estilos import ALTO_BARRA, AZUL, AZUL_SUAVE, BLANCO, FONDO, GRIS_TEXTO


MESES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]


class Calendario(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(theme_bg_color="Custom", md_bg_color=FONDO, **kwargs)

        hoy = datetime.now().date()
        self.mes_actual = hoy.month
        self.anio_actual = hoy.year

        self.establecimiento = None
        self.servicio = None
        self.reglas = None
        self.cantidad_personas = 1
        self.recurso = None
        self.fecha_seleccionada = None
        self.disponibilidad_actual = None
        self.offline = False
        self.dias_guardados = {}
        self.cargando = False
        self._version = 0

        principal = MDBoxLayout(orientation="vertical")

        # Barra superior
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
            on_release=self.volver_atras,
        )
        barra.add_widget(self.btn_volver)
        textos = MDBoxLayout(orientation="vertical", adaptive_height=True, pos_hint={"center_y": 0.5})
        textos.add_widget(
            MDLabel(
                text="Disponibilidad",
                adaptive_height=True,
                bold=True,
                font_style="Title",
                role="medium",
                theme_text_color="Custom",
                text_color=BLANCO,
            )
        )
        self.lbl_contexto = MDLabel(
            text="Selecciona una fecha",
            adaptive_height=True,
            font_style="Body",
            role="small",
            theme_text_color="Custom",
            text_color=(1, 1, 1, 0.8),
            shorten=True,
            shorten_from="right",
        )
        textos.add_widget(self.lbl_contexto)
        barra.add_widget(textos)
        principal.add_widget(barra)

        self.scroll = MDScrollView()
        self.contenido = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(12))
        ajustar_ancho(self.contenido)

        # Bloque cuando aún no hay establecimiento/servicio seleccionado
        self.caja_sin_contexto = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(12))

        # Bloque calendario + horarios
        self.caja_calendario = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(12))

        selector_mes = MDBoxLayout(size_hint_y=None, height=dp(50), padding=(dp(4), 0))
        btn_mes_anterior = MDButton(
            MDButtonIcon(icon="chevron-left", theme_text_color="Custom", text_color=AZUL),
            style="text",
            size_hint=(None, None),
            on_release=self.mes_anterior,
        )
        self.lbl_mes = MDLabel(
            text="",
            halign="center",
            bold=True,
            theme_text_color="Custom",
            text_color=AZUL,
        )
        btn_mes_siguiente = MDButton(
            MDButtonIcon(icon="chevron-right", theme_text_color="Custom", text_color=AZUL),
            style="text",
            size_hint=(None, None),
            on_release=self.mes_siguiente,
        )
        selector_mes.add_widget(btn_mes_anterior)
        selector_mes.add_widget(self.lbl_mes)
        selector_mes.add_widget(btn_mes_siguiente)

        self.calendario = MDGridLayout(cols=7, adaptive_height=True, spacing=dp(2), padding=dp(4))
        self.tarjeta_mes = tarjeta(selector_mes, self.calendario, color=BLANCO)
        self.caja_calendario.add_widget(self.tarjeta_mes)

        self.lbl_horarios_titulo = MDLabel(
            text="Horarios disponibles",
            bold=True,
            adaptive_height=True,
            font_style="Title",
            role="small",
        )
        self.caja_calendario.add_widget(self.lbl_horarios_titulo)

        self.lista_horarios = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        self.caja_calendario.add_widget(self.lista_horarios)

        self.scroll.add_widget(self.contenido)
        principal.add_widget(self.scroll)
        self.add_widget(principal)

        self._renderizar_vista()

    def configurar_contexto(
        self,
        establecimiento,
        servicio,
        reglas,
        cantidad_personas=1,
        recurso=None,
        fecha_seleccionada=None,
    ):
        """Configura el establecimiento, servicio y reglas antes de mostrar el calendario."""
        self.establecimiento = establecimiento
        self.servicio = servicio
        self.reglas = reglas or {}
        self.cantidad_personas = cantidad_personas or 1
        self.recurso = recurso
        self.disponibilidad_actual = None
        self._version += 1
        self.scroll.scroll_y = 1

        hoy = self._fecha_minima()
        fecha_en_rango = fecha_seleccionada and self._fecha_en_rango(fecha_seleccionada)
        self.fecha_seleccionada = fecha_seleccionada if fecha_en_rango else None
        referencia = self.fecha_seleccionada or hoy
        self.mes_actual = referencia.month
        self.anio_actual = referencia.year

        nombre_est = (establecimiento or {}).get("nombre", "")
        nombre_srv = (servicio or {}).get("nombre", "")
        self.lbl_contexto.text = " · ".join(filter(None, (nombre_est, nombre_srv))) or "Selecciona una fecha"

        self.recargar_fechas()

    def on_enter(self, *args):
        self._renderizar_vista()

    def abrir_personal(self):
        self.establecimiento = self.servicio = None
        self._version += 1
        self.cargando = False

    def actualizar_reserva_cancelada(self, reserva):
        establecimiento = (reserva.get("establecimiento") or {}).get("id_establecimiento")
        if self._tiene_contexto() and self.establecimiento.get("id_establecimiento") != establecimiento:
            return
        self._version += 1
        if self.manager.current == self.name:
            self.recargar_fechas()

    def cambiar_conexion(self, offline):
        formulario = self.manager.get_screen("formulario")
        self.offline = offline
        if self._tiene_contexto():
            formulario.cambiar_conexion(offline)
        self._version += 1
        self.recargar_fechas()

    def recargar_fechas(self):
        self.dias_guardados = {}
        self.cargando = False
        self.disponibilidad_actual = None
        self.lista_horarios.clear_widgets()
        if self.fecha_seleccionada and not self._fecha_en_rango(self.fecha_seleccionada):
            self.fecha_seleccionada = None
        self._renderizar_vista()
        if not self._tiene_contexto():
            return
        if not self.offline:
            if self.fecha_seleccionada:
                self.consultar_horarios_fecha(self.fecha_seleccionada)
            return

        app = MDApp.get_running_app()
        version = self._version
        argumentos = (self.establecimiento, self.servicio["id_servicio"], self.cantidad_personas,
                      self.recurso.get("id_recurso") if self.recurso else None,
                      self._fecha_minima(), self._fecha_maxima(), self.reglas)

        def completar(dias):
            if version != self._version:
                return
            self.dias_guardados = dias
            if self.fecha_seleccionada not in dias:
                self.fecha_seleccionada = None
            self._renderizar_vista()
            if self.fecha_seleccionada:
                self.consultar_horarios_fecha(self.fecha_seleccionada)

        ejecutar_tarea(lambda: app.catalogo.disponibilidad_guardada_por_dia(*argumentos),
                       completar, lambda _: completar({}))

    def mostrar_personal(self, app):
        from views.reserva_view import tarjeta_reserva
        sesion = app.sesion
        self._version += 1
        version, identidad = self._version, getattr(sesion, "identidad", None)
        self.lbl_contexto.text = "Próximas reservas"
        self.caja_sin_contexto.add_widget(MDLabel(text="Consultando tus reservas…", adaptive_height=True))

        def mostrar(resultado):
            if (version != self._version or self.manager.current != self.name
                    or app.sesion is not sesion or getattr(sesion, "identidad", None) != identidad):
                return
            errores, reservas, _ = resultado
            proximas, _ = separar_reservas(reservas)
            self.caja_sin_contexto.clear_widgets()
            vista = self.manager.get_screen("reservas")
            for reserva in proximas:
                self.caja_sin_contexto.add_widget(tarjeta_reserva(reserva, vista.abrir_detalle))
            if not proximas:
                mensaje = errores[0] if errores else "No tienes próximas reservas."
                self.caja_sin_contexto.add_widget(estado_vacio("calendar-search", mensaje, ""))

        ejecutar_tarea(lambda: listar_mis_reservas(sesion), mostrar,
                       lambda mensaje: mostrar(([mensaje], [], False)))

    def _tiene_contexto(self):
        return self.establecimiento is not None and self.servicio is not None

    def _fecha_minima(self):
        zona = (self.establecimiento or {}).get("zona_horaria")
        return fecha_hoy_zona(zona)

    def _fecha_maxima(self):
        dias = (self.reglas or {}).get("anticipacion_maxima_dias")
        dias = dias if type(dias) is int else 30
        if self.offline:
            dias = min(dias, HORIZONTE)
        return self._fecha_minima() + timedelta(days=dias)

    def _fecha_en_rango(self, fecha):
        return self._fecha_minima() <= fecha <= self._fecha_maxima()

    def _renderizar_vista(self):
        self.contenido.clear_widgets()
        if not self._tiene_contexto():
            self.btn_volver.opacity = 0
            self.btn_volver.disabled = True
            self.lbl_contexto.text = "Elige un establecimiento en Inicio"
            self.caja_sin_contexto.clear_widgets()
            app = MDApp.get_running_app()
            if self.manager and (app.sesion.esta_activa() or app.sin_conexion()):
                self.contenido.add_widget(self.caja_sin_contexto)
                self.mostrar_personal(app)
                return
            self.caja_sin_contexto.add_widget(
                estado_vacio(
                    "calendar-search",
                    "Sin establecimiento seleccionado",
                    "Primero elige un establecimiento y un servicio en Inicio para consultar fechas y horarios reales.",
                )
            )
            self.caja_sin_contexto.add_widget(
                boton_contorno("IR A INICIO", AZUL, lambda *_: setattr(self.manager, "current", "inicio"))
            )
            self.contenido.add_widget(self.caja_sin_contexto)
            return

        self.btn_volver.opacity = 1
        self.btn_volver.disabled = False
        self.lbl_horarios_titulo.text = "Horarios disponibles" if self.fecha_seleccionada is None else (
            f"Horarios para el {formatear_fecha_legible(self.fecha_seleccionada)}"
        )
        self.contenido.add_widget(self.caja_calendario)
        self.actualizar_mes()
        if self.fecha_seleccionada is None:
            self.lista_horarios.clear_widgets()
            self.lista_horarios.add_widget(
                tarjeta(
                    MDLabel(
                        text=("Elige un día dentro del periodo guardado de hasta 30 días."
                              if self.offline else "Elige un día para consultar los horarios disponibles."),
                        adaptive_height=True,
                        theme_text_color="Custom",
                        text_color=GRIS_TEXTO,
                    ),
                    color=AZUL_SUAVE,
                )
            )

    def mes_anterior(self, *args):
        self.mes_actual -= 1
        if self.mes_actual == 0:
            self.mes_actual = 12
            self.anio_actual -= 1
        self.actualizar_mes()

    def mes_siguiente(self, *args):
        self.mes_actual += 1
        if self.mes_actual == 13:
            self.mes_actual = 1
            self.anio_actual += 1
        self.actualizar_mes()

    def actualizar_mes(self):
        self.lbl_mes.text = f"{MESES[self.mes_actual - 1]} {self.anio_actual}"
        self.actualizar_calendario()

    def actualizar_calendario(self):
        self.calendario.clear_widgets()
        dias_semana = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
        for dia_semana in dias_semana:
            self.calendario.add_widget(
                MDLabel(
                    text=dia_semana,
                    halign="center",
                    bold=True,
                    size_hint_y=None,
                    height=dp(36),
                    theme_text_color="Custom",
                    text_color=GRIS_TEXTO,
                )
            )

        fecha_min = self._fecha_minima()
        fecha_max = self._fecha_maxima()
        semanas = calendar.monthcalendar(self.anio_actual, self.mes_actual)

        for semana in semanas:
            for dia in semana:
                if dia == 0:
                    self.calendario.add_widget(MDLabel(text="", size_hint_y=None, height=dp(42)))
                    continue

                fecha_dia = datetime(self.anio_actual, self.mes_actual, dia).date()
                deshabilitado = (fecha_dia < fecha_min or fecha_dia > fecha_max
                                 or self.offline and fecha_dia not in self.dias_guardados)
                seleccionado = self.fecha_seleccionada == fecha_dia

                if seleccionado and not deshabilitado:
                    texto_btn = MDButtonText(
                        text=str(dia),
                        theme_text_color="Custom",
                        text_color=BLANCO,
                    )
                    boton_dia = MDButton(
                        texto_btn,
                        style="filled",
                        theme_bg_color="Custom",
                        md_bg_color=AZUL,
                        theme_width="Custom",
                        size_hint_x=1,
                        size_hint_y=None,
                        height=dp(42),
                    )
                else:
                    texto_btn = MDButtonText(
                        text=str(dia),
                        theme_text_color="Custom",
                        text_color=AZUL if fecha_dia == fecha_min and not deshabilitado else (0.15, 0.15, 0.15, 1),
                    )
                    boton_dia = MDButton(
                        texto_btn,
                        style="text",
                        theme_width="Custom",
                        size_hint_x=1,
                        size_hint_y=None,
                        height=dp(42),
                        disabled=deshabilitado,
                    )

                boton_dia.bind(on_release=lambda _btn, f=fecha_dia: self.seleccionar_fecha(f))
                self.calendario.add_widget(boton_dia)

    def seleccionar_fecha(self, fecha_dia):
        if not self._fecha_en_rango(fecha_dia) or (self.offline and fecha_dia not in self.dias_guardados):
            return
        self.fecha_seleccionada = fecha_dia
        self.actualizar_calendario()
        self.consultar_horarios_fecha(fecha_dia)

    def consultar_horarios_fecha(self, fecha_dia):
        if not self._tiene_contexto():
            return
        self._version += 1
        version = self._version
        self.cargando = True
        self.lbl_horarios_titulo.text = f"Horarios para el {formatear_fecha_legible(fecha_dia)}"
        if self.offline:
            datos = self.dias_guardados.get(fecha_dia)
            if datos is None:
                self.cargando = False
                return
            filtrados = horarios_guardados_para_dia(datos, fecha_dia, self.reglas, self.establecimiento.get("zona_horaria"))
            self._al_cargar_disponibilidad(version, fecha_dia, ([], filtrados))
            return
        self.lista_horarios.clear_widgets()
        self.lista_horarios.add_widget(
            MDLabel(
                text="Consultando disponibilidad...",
                adaptive_height=True,
                theme_text_color="Custom",
                text_color=GRIS_TEXTO,
            )
        )

        id_establecimiento = self.establecimiento["id_establecimiento"]
        id_servicio = self.servicio["id_servicio"]
        id_recurso = self.recurso.get("id_recurso") if self.recurso else None
        cantidad = self.cantidad_personas

        app = MDApp.get_running_app()

        def consultar():
            return app.catalogo.disponibilidad(
                id_establecimiento, id_servicio, fecha_dia.isoformat(), cantidad, id_recurso,
            )

        def completar(resultado):
            self._al_cargar_disponibilidad(version, fecha_dia, resultado)

        def fallar(mensaje):
            self._al_error_disponibilidad(version, mensaje)

        ejecutar_con_carga(consultar, completar, fallar, "Consultando horarios...")

    def mostrar_resultados_guardados(self, version, destino):
        if not self.offline:
            return

        def desplazar(_):
            if self._version == version and self.manager and self.manager.current == self.name:
                self.scroll.scroll_to(destino, padding=16, animate=False)

        Clock.schedule_once(desplazar, 0)

    def _al_cargar_disponibilidad(self, version, fecha_dia, resultado):
        if version != self._version:
            return
        self.cargando = False
        errores, datos = resultado
        self.lista_horarios.clear_widgets()

        if errores:
            self.disponibilidad_actual = None
            aviso = tarjeta(
                MDLabel(
                    text="\n".join(errores),
                    adaptive_height=True,
                    theme_text_color="Custom",
                    text_color=GRIS_TEXTO,
                ),
                color=BLANCO,
            )
            self.lista_horarios.add_widget(aviso)
            self.mostrar_resultados_guardados(version, aviso)
            return

        self.disponibilidad_actual = datos
        if self.offline:
            self.lista_horarios.add_widget(MDLabel(
                text="La disponibilidad se verificará al recuperar la conexión.",
                adaptive_height=True,
            ))
        horarios = (datos or {}).get("horarios") or []
        zona = (datos or {}).get("zona_horaria") or (self.establecimiento or {}).get("zona_horaria")
        modo = (datos or {}).get("modo_asignacion") or (self.reglas or {}).get("modo_asignacion", "manual")

        if not horarios:
            aviso = tarjeta(
                MDLabel(
                    text=("La disponibilidad guardada no muestra horarios para este día."
                          if self.offline else "No hay horarios disponibles para esta fecha. Prueba con otro día."),
                    adaptive_height=True,
                    theme_text_color="Custom",
                    text_color=GRIS_TEXTO,
                ),
                color=BLANCO,
            )
            self.lista_horarios.add_widget(aviso)
            self.mostrar_resultados_guardados(version, aviso)
            return

        formulario = self.manager.get_screen("formulario")
        seleccionado = formulario.horario_seleccionado if formulario.fecha_seleccionada == fecha_dia else None
        destino = None
        for horario in horarios:
            inicio = formatear_hora_iso(horario["fecha_inicio"], zona)
            termino = formatear_hora_iso(horario["fecha_termino"], zona)
            cupos = horario.get("cantidad_recursos_disponibles", 0)
            etiqueta = f"{inicio} – {termino}"
            if modo == "automatica":
                etiqueta += f"  ({cupos} disponible{'s' if cupos != 1 else ''})"
            accion = lambda *_, h=horario: self._elegir_horario(fecha_dia, datos, h)
            elegido = seleccionado and horario["fecha_inicio"] == seleccionado["fecha_inicio"]
            boton = (boton_principal(etiqueta, accion, icono="check") if elegido
                     else boton_contorno(etiqueta, AZUL, accion, icono="clock-outline"))
            self.lista_horarios.add_widget(boton)
            if destino is None or elegido:
                destino = boton
        self.mostrar_resultados_guardados(version, destino)

    def _al_error_disponibilidad(self, version, mensaje):
        if version != self._version:
            return
        self.cargando = False
        self.lista_horarios.clear_widgets()
        aviso = tarjeta(
            MDLabel(text=mensaje, adaptive_height=True, theme_text_color="Custom", text_color=GRIS_TEXTO),
            color=BLANCO,
        )
        self.lista_horarios.add_widget(aviso)
        self.mostrar_resultados_guardados(version, aviso)

    def _elegir_horario(self, fecha_dia, datos_disponibilidad, horario):
        if self.manager.current != self.name or datos_disponibilidad is not self.disponibilidad_actual:
            return
        formulario = self.manager.get_screen("formulario")
        formulario.recibir_disponibilidad(fecha_dia, datos_disponibilidad, horario)
        self.manager.current = "formulario"

    def volver_atras(self, *args):
        if self._tiene_contexto():
            self.manager.current = "formulario"
        else:
            self.manager.current = "inicio"
