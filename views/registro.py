from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.app import MDApp
from views.componentes import campo_texto, boton_principal, boton_enlace, ejecutar_con_carga, mostrar_dialogo
from views.estilos import FONDO, GRIS_TEXTO
from views.login import formulario_acceso


class RegistroScreen(MDScreen):

    def __init__(self, **kwargs):
        super().__init__(theme_bg_color="Custom", md_bg_color=FONDO, **kwargs)
        self.procesando = False

        self.campo_nombre = campo_texto("Nombre completo", "account-outline")
        self.campo_correo = campo_texto("Correo", "email-outline")
        self.campo_contrasena = campo_texto("Contraseña", "lock-outline", password=True)

        self.add_widget(formulario_acceso("Crear cuenta", [
            self.campo_nombre,
            self.campo_correo,
            self.campo_contrasena,
            boton_principal("Registrarse", self.crear_cuenta, icono="account-plus"),
            MDLabel(text="¿Ya tienes cuenta?", halign="center", adaptive_height=True,
                    theme_text_color="Custom", text_color=GRIS_TEXTO),
            boton_enlace("Iniciar sesión", lambda x: setattr(self.manager, "current", "login")),
        ]))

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

        ejecutar_con_carga(
            tarea=lambda: app.sesion.registrar(
                nombre,
                correo,
                contrasena
            ),
            al_completar=self.resultado_registro,
            al_error=self.error_registro,
            texto="Creando cuenta..."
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
