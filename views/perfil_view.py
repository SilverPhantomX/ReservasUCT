from kivymd.uix.screen import MDScreen
from kivymd.uix.label import MDLabel
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.scrollview import MDScrollView
from kivy.metrics import dp
from kivymd.app import MDApp
from services.perfil_service import obtener_perfil
from services.fechas import mostrar_fecha_hora
from views.componentes import (banner, icono_grande, tarjeta, fila_dato, indicador, boton_contorno, boton_enlace,
                               ajustar_ancho, ejecutar_con_carga, mostrar_dialogo)
from views.estilos import GUINDA, GRIS_TEXTO, BLANCO, FONDO, VERDE, NARANJO


# (clave en el resumen del backend, texto, icono, color)
ESTADOS_PERFIL = [
    ("pendientes", "Pendientes", "clock-outline", NARANJO),
    ("confirmadas", "Confirmadas", "check-circle-outline", VERDE),
    ("canceladas", "Canceladas", "close-circle-outline", GUINDA),
    ("finalizadas", "Finalizadas", "flag-checkered", GRIS_TEXTO)
]
# Estados menos comunes: se muestran en una línea debajo para que la suma cuadre con el total
OTROS_ESTADOS = [("rechazadas", "Rechazadas"), ("no_asistio", "No asistió"), ("expiradas", "Expiradas")]

def label(texto="", **kwargs):
    return MDLabel(text=texto, adaptive_height=True, **kwargs)

class PerfilView(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(theme_bg_color="Custom", md_bg_color=FONDO, **kwargs)

        self.cerrando = False
        self.cargando = False
        self.cargado = False   # el perfil se pide una vez; luego se actualiza con el botón del header
        # Labels que se rellenan con los datos que entrega el backend
        self.lbl_nombre = label(halign="center", bold=True, font_style="Title", role="large")
        self.lbl_correo = label(halign="center", theme_text_color="Custom", text_color=GRIS_TEXTO)
        self.lbl_estado = label()
        self.lbl_registro = label()
        self.lbl_total = label(font_style="Label", role="medium",
                               theme_text_color="Custom", text_color=GRIS_TEXTO)
        self.lbl_estados = {}
        self.lbl_otros = label(halign="center", font_style="Label", role="small",
                               theme_text_color="Custom", text_color=GRIS_TEXTO)

        # Cabecera: avatar, nombre y correo
        cabecera = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
        cabecera.add_widget(icono_grande("account-circle", tamano=80))
        cabecera.add_widget(self.lbl_nombre)
        cabecera.add_widget(self.lbl_correo)

        # Resumen de reservas: título con el total y una franja con cada estado
        titulo_resumen = MDBoxLayout(adaptive_height=True)
        titulo_resumen.add_widget(label("Mis reservas", bold=True))
        self.lbl_total.halign = "right"
        titulo_resumen.add_widget(self.lbl_total)

        franja = MDBoxLayout(adaptive_height=True, padding=(dp(4), dp(12)),
                             md_bg_color=BLANCO, radius=[dp(12)])
        for clave, texto, icono, color in ESTADOS_PERFIL:
            numero = label("0", halign="center", bold=True, font_style="Title", role="large")
            self.lbl_estados[clave] = numero
            franja.add_widget(indicador(icono, color, numero, texto))

        resumen = tarjeta(titulo_resumen, franja, self.lbl_otros,
                          boton_enlace("Ver mis reservas", self.ir_a_reservas))

        # Datos de la cuenta
        cuenta = tarjeta(
            label("Datos de la cuenta", bold=True),
            fila_dato("shield-account-outline", "Estado", self.lbl_estado),
            fila_dato("calendar-clock-outline", "Miembro desde", self.lbl_registro),
            color=BLANCO
        )

        contenido = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(16))
        ajustar_ancho(contenido)
        contenido.add_widget(cabecera)
        contenido.add_widget(resumen)
        contenido.add_widget(cuenta)
        contenido.add_widget(boton_enlace("Diagnóstico", self.abrir_diagnostico))
        contenido.add_widget(boton_contorno("CERRAR SESIÓN", GUINDA, self.preguntar_cerrar_sesion,
                                            icono="logout"))

        scroll = MDScrollView()
        scroll.add_widget(contenido)

        principal = MDBoxLayout(orientation="vertical")
        principal.add_widget(banner("Mi perfil", "Tus datos y reservas", accion=self.actualizar))
        principal.add_widget(scroll)
        self.add_widget(principal)

    def on_enter(self, *args):
        if not self.cargado:
            self.actualizar()

    def abrir_diagnostico(self, *args):
        if MDApp.get_running_app().sesion.esta_activa():
            self.manager.current = "diagnostico"

    def actualizar(self):
        if self.cargando:
            return
        self.cargando = True
        sesion = MDApp.get_running_app().sesion
        ejecutar_con_carga(lambda: obtener_perfil(sesion), self.mostrar_datos,
                           self.error_carga, "Cargando perfil...")

    def mostrar_datos(self, resultado):
        self.cargando = False
        errores, usuario, resumen = resultado
        app = MDApp.get_running_app()
        if errores and not app.sesion.esta_activa():
            # El token no se pudo renovar: la sesión expiró y hay que volver a ingresar
            self.limpiar()
            self.manager.current = "login"
            mostrar_dialogo("Sesión expirada", "Vuelve a iniciar sesión para continuar.")
            return
        if errores:
            mostrar_dialogo("Error", "\n".join(errores))
            return

        self.cargado = True
        self.lbl_nombre.text = usuario.get("nombre", "")
        self.lbl_correo.text = usuario.get("correo", "")
        self.lbl_estado.text = "Activa" if usuario.get("activo") else "Inactiva"
        self.lbl_registro.text = mostrar_fecha_hora(
            usuario.get("fecha_registro"), formato="%d/%m/%Y", dispositivo=True,
        )
        self.lbl_total.text = f"Total: {resumen.get('total', '—')} · Próximas: {resumen.get('proximas', '—')}"
        for clave, numero in self.lbl_estados.items():
            numero.text = str(resumen.get(clave, '—'))
        self.lbl_otros.text = "  ·  ".join(f"{texto}: {resumen.get(clave, '—')}" for clave, texto in OTROS_ESTADOS)

    def error_carga(self, mensaje):
        self.cargando = False
        mostrar_dialogo("Error", mensaje)

    def ir_a_reservas(self, *args):
        self.manager.current = "reservas"

    def preguntar_cerrar_sesion(self, *args):
        mostrar_dialogo(
            "¿Cerrar sesión?",
            "Tendrás que volver a ingresar tus credenciales. Las solicitudes locales de esta cuenta, si existen, se eliminarán.",
            [
                ("CANCELAR", None),
                ("CERRAR SESIÓN", self.cerrar_sesion)
            ]
        )

    def cerrar_sesion(self):
        app = MDApp.get_running_app()
        if self.cerrando:
            return
        self.cerrando = True
        app.barra.disabled = True
        ejecutar_con_carga(app.sesion.cerrar, self.resultado_cierre, self.error_cierre,
                           "Cerrando sesión...")

    def resultado_cierre(self, errores):
        # sesion.cerrar() siempre cierra la sesión local, así que aquí no hay errores que mostrar
        self.cerrando = False
        MDApp.get_running_app().barra.marcar()
        # Se borran los datos del usuario anterior antes de volver al login
        self.limpiar()
        self.manager.get_screen("inicio").limpiar()
        self.manager.get_screen("reservas").limpiar()
        self.manager.get_screen("detalle_reserva").limpiar()
        self.manager.current = "login"
        MDApp.get_running_app().estado_conexion(False, 0, False, False)

    def limpiar(self):
        """Olvida los datos mostrados para que el próximo usuario vea los suyos."""
        self.cargado = False
        self.lbl_nombre.text = self.lbl_correo.text = ""

    def error_cierre(self, mensaje):
        self.cerrando = False
        MDApp.get_running_app().barra.marcar()
        mostrar_dialogo("Error", mensaje)
