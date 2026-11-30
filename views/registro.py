from kivy.uix.screenmanager import Screen
from kivymd.uix.label import MDLabel
from kivymd.uix.button import MDButton, MDButtonIcon, MDButtonText
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.anchorlayout import MDAnchorLayout
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText
from kivymd.app import MDApp
from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from views.componentes import mostrar_dialogo
from services.tareas import ejecutar_tarea

AZUL = get_color_from_hex("#01568e")

class RegistroScreen(Screen):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.procesando = False

        principal = MDBoxLayout(orientation="vertical")

        # Banner
        banner = MDBoxLayout(
            size_hint_y=None,
            height=dp(70),
            md_bg_color=AZUL
        )

        titulo = MDLabel(
            text="ReservasUCT",
            halign="center",
            bold=True,
            theme_text_color="Custom",
            text_color=(1, 1, 1, 1)
        )

        banner.add_widget(titulo)

        # Scroll
        scroll = MDScrollView()

        # Contenido
        contenido = MDBoxLayout(
            orientation="vertical",
            adaptive_height=True,
            size_hint_x=0.9,
            spacing=dp(15),
            padding=dp(20)
        )

        # Icono
        contenido.add_widget(
            MDButtonIcon(
                icon="account-plus",
                theme_text_color="Custom",
                text_color=(0.25, 0.25, 0.25, 1),
                theme_font_size="Custom",
                font_size=dp(70),
                pos_hint={"center_x": 0.5}
            )
        )

        # Nombre
        self.campo_nombre = MDTextField(
            MDTextFieldHintText(text="Nombre completo"),
            mode="outlined"
        )

        # Correo
        self.campo_correo = MDTextField(
            MDTextFieldHintText(text="Correo"),
            mode="outlined"
        )

        # Contraseña
        self.campo_contrasena = MDTextField(
            MDTextFieldHintText(text="Contraseña"),
            mode="outlined", password=True
        )

        contenido.add_widget(self.campo_nombre)
        contenido.add_widget(self.campo_correo)
        contenido.add_widget(self.campo_contrasena)

        # Centrar contenido
        contenedor_centro = MDAnchorLayout(
            anchor_x="center",
            anchor_y="center"
        )

        contenedor_centro.add_widget(contenido)
        scroll.add_widget(contenedor_centro)

        # Footer
        navegacion = MDBoxLayout(
            size_hint_y=None,
            height=dp(70),
            md_bg_color=AZUL
        )

        zona_login = MDAnchorLayout(
            size_hint_x=1,
            anchor_x="center",
            anchor_y="center"
        )

        zona_registro = MDAnchorLayout(
            size_hint_x=1,
            anchor_x="center",
            anchor_y="center"
        )

        btn_login = MDButton(
            MDButtonIcon(
                icon="login",
                theme_text_color="Custom",
                text_color=(1, 1, 1, 1)
            ),
            MDButtonText(
                text="Iniciar sesión",
                theme_text_color="Custom",
                text_color=(1, 1, 1, 1)
            ),
            style="text",
            size_hint=(None, None),
            on_release=lambda x: setattr(
                self.manager,
                "current",
                "login"
            )
        )

        btn_registrarse = MDButton(
            MDButtonIcon(
                icon="account-plus",
                theme_text_color="Custom",
                text_color=(1, 1, 1, 1)
            ),
            MDButtonText(
                text="Registrarse",
                theme_text_color="Custom",
                text_color=(1, 1, 1, 1)
            ),
            style="text",
            size_hint=(None, None),
            on_release=self.crear_cuenta
        )

        zona_login.add_widget(btn_login)
        zona_registro.add_widget(btn_registrarse)

        navegacion.add_widget(zona_login)
        navegacion.add_widget(zona_registro)

        principal.add_widget(banner)
        principal.add_widget(scroll)
        principal.add_widget(navegacion)

        self.add_widget(principal)
        
    def crear_cuenta(self, *args):

        if self.procesando:
            return

        app = MDApp.get_running_app()

        nombre = self.campo_nombre.text.strip()
        correo = self.campo_correo.text.strip()
        contrasena = self.campo_contrasena.text

        if not nombre or not correo or not contrasena:
            mostrar_dialogo(
                "Error",
                "Debes completar todos los campos."
            )
            return

        if not 2 <= len(nombre) <= 100:
            mostrar_dialogo(
                "Error",
                "El nombre debe tener entre 2 y 100 caracteres."
            )
            return

        if not 8 <= len(contrasena) <= 128:
            mostrar_dialogo(
                "Error",
                "La contraseña debe tener entre 8 y 128 caracteres."
            )
            return

        self.procesando = True

        ejecutar_tarea(
            tarea=lambda: app.sesion.registrar(
                nombre,
                correo,
                contrasena
            ),
            al_completar=self.resultado_registro,
            al_error=self.error_registro
        )
        
    def resultado_registro(self, errores):

        self.procesando = False
    
        if errores:
            mostrar_dialogo(
                "No se pudo crear la cuenta",
                "\n".join(errores)
            )
            return
    
        self.campo_nombre.text = ""
        self.campo_correo.text = ""
        self.campo_contrasena.text = ""
    
        self.manager.current = "login"
    
        mostrar_dialogo(
            "Cuenta creada",
            "Usuario registrado correctamente."
        )
    
    
    def error_registro(self, mensaje):
    
        self.procesando = False
    
        mostrar_dialogo(
            "Error",
            mensaje
        )