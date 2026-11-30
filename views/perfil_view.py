from kivymd.uix.screen import MDScreen
from kivymd.uix.label import MDLabel
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.scrollview import MDScrollView
from kivy.metrics import dp
from kivymd.app import MDApp
from services.tareas import ejecutar_tarea
from views.componentes import (banner, icono_grande, tarjeta, fila_dato, indicador, boton_contorno, boton_enlace, mostrar_dialogo)
from views.estilos import AZUL, GUINDA, GRIS_TEXTO, BLANCO


ESTADOS_PERFIL = [
    ("Pendiente", "Pendientes", "clock-outline", AZUL),
    ("Confirmada", "Confirmadas", "check-circle-outline", AZUL),
    ("Cancelada", "Canceladas", "close-circle-outline", GUINDA),
    ("Finalizada", "Finalizadas", "flag-checkered", GRIS_TEXTO)
]

def label(texto="", **kwargs):
    return MDLabel(text=texto, adaptive_height=True, **kwargs)

class PerfilView(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.cerrando = False
        # Labels que se rellenan en on_enter con los datos del usuario actual
        self.lbl_nombre = label(halign="center", bold=True, font_style="Title", role="large")
        self.lbl_correo = label(halign="center", theme_text_color="Custom", text_color=GRIS_TEXTO)
        self.lbl_rol = label()
        self.lbl_registro = label()
        self.lbl_total = label(font_style="Label", role="medium",
                               theme_text_color="Custom", text_color=GRIS_TEXTO)
        self.lbl_estados = {}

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
        for estado, texto, icono, color in ESTADOS_PERFIL:
            numero = label("0", halign="center", bold=True, font_style="Title", role="large")
            self.lbl_estados[estado] = numero
            franja.add_widget(indicador(icono, color, numero, texto))

        resumen = tarjeta(titulo_resumen, franja,
                          boton_enlace("Ver mis reservas", self.ir_a_reservas))

        # Datos de la cuenta
        cuenta = tarjeta(
            label("Datos de la cuenta", bold=True),
            fila_dato("shield-account-outline", "Rol", self.lbl_rol),
            fila_dato("calendar-clock-outline", "Miembro desde", self.lbl_registro),
        )

        contenido = MDBoxLayout(orientation="vertical", adaptive_height=True,
                                padding=dp(20), spacing=dp(16))
        contenido.add_widget(cabecera)
        contenido.add_widget(resumen)
        contenido.add_widget(cuenta)
        contenido.add_widget(boton_contorno("CERRAR SESIÓN", GUINDA, self.preguntar_cerrar_sesion,
                                            icono="logout"))

        scroll = MDScrollView()
        scroll.add_widget(contenido)

        principal = MDBoxLayout(orientation="vertical")
        principal.add_widget(banner("MI PERFIL"))
        principal.add_widget(scroll)
        self.add_widget(principal)
        
    def on_enter(self, *args):
        self.actualizar()
        
    def actualizar(self):
        app = MDApp.get_running_app()

        usuario = app.sesion.usuario or {}
        self.lbl_nombre.text = usuario.get("nombre", "")
        self.lbl_correo.text = usuario.get("correo", "")
        self.lbl_rol.text = "Usuario"
        self.lbl_registro.text = str(usuario.get("fecha_registro", ""))[:10]
        self.lbl_total.text = "Pendiente de conectar"
        for numero in self.lbl_estados.values():
            numero.text = "—"

    def ir_a_reservas(self, *args):
        self.manager.current = "reservas"
        
    def preguntar_cerrar_sesion(self, *args):
        mostrar_dialogo(
            "¿Cerrar sesión?",
            "Tendrás que volver a ingresar tu correo y contraseña.",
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
        ejecutar_tarea(app.sesion.cerrar, self.resultado_cierre, self.error_cierre)

    def resultado_cierre(self, errores):
        self.cerrando = False
        app = MDApp.get_running_app()
        app.barra.marcar()
        if errores:
            mostrar_dialogo("Error", "\n".join(errores))
            return
        self.manager.get_screen("inicio").limpiar()
        self.manager.current = "login"

    def error_cierre(self, mensaje):
        self.cerrando = False
        MDApp.get_running_app().barra.marcar()
        mostrar_dialogo("Error", mensaje)
