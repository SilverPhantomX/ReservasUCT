from kivy.metrics import dp
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView
from kivy.uix.anchorlayout import AnchorLayout
from views.componentes import (logo, tarjeta, campo_texto, boton_principal, boton_enlace,
                               ajustar_ancho, ejecutar_con_carga, mostrar_dialogo)
from views.estilos import AZUL, BLANCO, FONDO, GRIS_TEXTO


def formulario_acceso(titulo, widgets):

    contenido = MDBoxLayout(
        orientation="vertical",
        adaptive_height=True,
        spacing=dp(16)
    )

    ajustar_ancho(contenido)

    contenido.add_widget(logo(96))

    contenido.add_widget(
        MDLabel(
            text="Turtly",
            halign="center",
            adaptive_height=True,
            bold=True,
            font_style="Headline",
            role="medium",
            theme_text_color="Custom",
            text_color=AZUL
        )
    )

    caja = tarjeta(
        MDLabel(
            text=titulo,
            adaptive_height=True,
            bold=True,
            font_style="Title",
            role="large"
        ),
        *widgets,
        color=BLANCO
    )

    caja.spacing = dp(14)
    contenido.add_widget(caja)

    scroll = MDScrollView(
        do_scroll_x=False,
        do_scroll_y=True
    )

    centro = AnchorLayout(
        anchor_x="center",
        anchor_y="center",
        size_hint=(1, None)
    )

    centro.add_widget(contenido)
    scroll.add_widget(centro)

    def actualizar_altura(*args):
        centro.height = max(
            scroll.height,
            contenido.height
        )

    scroll.bind(height=actualizar_altura)
    contenido.bind(height=actualizar_altura)

    actualizar_altura()

    return scroll


class LoginScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(theme_bg_color="Custom", md_bg_color=FONDO, **kwargs)
        self.procesando = False

        self.campo_correo = campo_texto("Correo", "email-outline")
        self.campo_contrasena = campo_texto("Contraseña", "lock-outline", password=True)

        registro = boton_enlace("Regístrate", lambda x: setattr(self.manager, 'current', 'registro'))
        self.add_widget(formulario_acceso("Iniciar sesión", [
            self.campo_correo,
            self.campo_contrasena,
            boton_principal("Ingresar", self.iniciar_sesion, icono="login"),
            MDLabel(text="¿No tienes cuenta?", halign="center", adaptive_height=True,
                    theme_text_color="Custom", text_color=GRIS_TEXTO),
            registro,
        ]))
        self.caja_acceso = registro.parent
        self.abrir_guardado = boton_enlace(
            "Ver catálogo guardado", lambda *_: setattr(self.manager, "current", "inicio"),
        )

    def on_pre_enter(self, *args):
        hay_guardado = MDApp.get_running_app().catalogo.hay_guardado()
        if hay_guardado and self.abrir_guardado.parent is None:
            self.caja_acceso.add_widget(self.abrir_guardado)
        elif not hay_guardado and self.abrir_guardado.parent is not None:
            self.caja_acceso.remove_widget(self.abrir_guardado)

    def iniciar_sesion(self, *args):

        if self.procesando:
            return

        app = MDApp.get_running_app()

        correo = self.campo_correo.text.strip()
        contrasena = self.campo_contrasena.text

        if not correo or not contrasena:
            mostrar_dialogo(
                "Error",
                "Debes completar todos los campos."
            )

            return

        self.procesando = True

        ejecutar_con_carga(
            tarea=lambda: app.sesion.iniciar(
                correo,
                contrasena
            ),
            al_completar=self.resultado_login,
            al_error=self.error_login,
            texto="Iniciando sesión..."
        )

    def resultado_login(self, errores):

        self.procesando = False

        if errores:
            mostrar_dialogo(
                "Error",
                "\n".join(errores)
            )
            return

        self.campo_correo.text = ""
        self.campo_contrasena.text = ""

        self.manager.current = "inicio"

    def error_login(self, mensaje):

        self.procesando = False

        mostrar_dialogo(
            "Error",
            mensaje
        )
