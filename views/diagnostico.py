from kivy.metrics import dp
from kivy.utils import platform
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView

from services.logging_seguro import registrar_error_tarea
from services.tareas import ejecutar_tarea
from views.componentes import ajustar_ancho, banner, boton_contorno, boton_principal, tarjeta
from views.estilos import AZUL, BLANCO, FONDO, GRIS_TEXTO


POR_PAGINA = 20
METADATOS = (
    ("experimento", "Experimento"), ("variante", "Variante"), ("accion", "Acción"),
    ("resultado", "Resultado"), ("intento_id", "Intento"),
)


class DiagnosticoScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(theme_bg_color="Custom", md_bg_color=FONDO, **kwargs)
        self.eventos = []
        self.mostrados = 0
        self.ocupado = False
        self.version = 0

        raiz = MDBoxLayout(orientation="vertical")
        raiz.add_widget(banner("Diagnóstico"))
        cuerpo = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(10))
        ajustar_ancho(cuerpo)
        cuerpo.add_widget(boton_contorno("Volver al perfil", AZUL, self.volver, icono="arrow-left"))
        cuerpo.add_widget(boton_contorno("Actualizar eventos", AZUL, self.actualizar, icono="refresh"))
        self.boton_exportar = boton_principal("Exportar JSON", self.exportar, icono="download")
        self.boton_exportar.disabled = True
        cuerpo.add_widget(self.boton_exportar)
        self.estado = MDLabel(adaptive_height=True, theme_text_color="Custom", text_color=GRIS_TEXTO)
        cuerpo.add_widget(self.estado)
        self.lista = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(10))
        cuerpo.add_widget(self.lista)
        self.boton_mas = boton_contorno("Ver más eventos", AZUL, self.mostrar_mas)
        self.boton_mas.disabled = True
        cuerpo.add_widget(self.boton_mas)
        self.scroll = MDScrollView(do_scroll_x=False)
        self.scroll.add_widget(cuerpo)
        raiz.add_widget(self.scroll)
        self.add_widget(raiz)

    def on_pre_enter(self, *args):
        self.actualizar()

    def on_pre_leave(self, *args):
        self.version += 1
        self.ocupado = False
        self.eventos = []
        self.mostrados = 0
        self.lista.clear_widgets()
        self.boton_exportar.disabled = True
        self.boton_mas.disabled = True

    def volver(self, *args):
        self.manager.current = "perfil"

    def actualizar(self, *args):
        app = MDApp.get_running_app()
        if self.ocupado or not app.sesion.esta_activa():
            return
        self.ocupado = True
        self.boton_exportar.disabled = True
        self.boton_mas.disabled = True
        self.estado.text = "Leyendo eventos guardados…"
        version = self.version

        def completar(eventos):
            if version != self.version:
                return
            self.ocupado = False
            self.eventos = eventos or []
            self.mostrados = 0
            self.lista.clear_widgets()
            self.scroll.scroll_y = 1
            if eventos is None:
                self.estado.text = "No se pudo leer la telemetría local. Puedes reintentar."
            elif not self.eventos:
                self.estado.text = "Todavía no hay eventos guardados."
            else:
                self.estado.text = f"{len(self.eventos)} eventos guardados · fechas en UTC."
                self.mostrar_mas()
            self.boton_exportar.disabled = not self.eventos

        ejecutar_tarea(app.diagnostico.consultar, completar, lambda _: completar(None))

    def mostrar_mas(self, *args):
        fin = len(self.eventos) - self.mostrados
        pagina = self.eventos[max(0, fin - POR_PAGINA):fin]
        for evento in reversed(pagina):
            lineas = [evento["fecha"], f"Sesión: {evento['sesion_id']}"]
            lineas.extend(f"{titulo}: {evento[clave]}" for clave, titulo in METADATOS if clave in evento)
            self.lista.add_widget(tarjeta(
                MDLabel(text=evento["evento"], bold=True, adaptive_height=True),
                MDLabel(text="\n".join(lineas), adaptive_height=True),
                color=BLANCO,
            ))
        self.mostrados += len(pagina)
        self.boton_mas.disabled = self.mostrados >= len(self.eventos)

    def exportar(self, *args):
        app = MDApp.get_running_app()
        if self.ocupado or not self.eventos or not app.sesion.esta_activa():
            return
        self.ocupado = True
        self.boton_exportar.disabled = True
        self.estado.text = "Preparando exportación…"
        version = self.version
        eventos = self.eventos

        def completar(mensaje):
            if version == self.version:
                self.ocupado = False
                self.boton_exportar.disabled = False
                self.estado.text = mensaje

        fallo = "No se pudo exportar el archivo. Puedes reintentar."
        if platform == "android":
            def elegir_destino(contenido):
                if version != self.version or not app.sesion.esta_activa():
                    return
                from services.exportacion_android import guardar_en_android

                mensajes = {
                    "guardada": f"{len(eventos)} eventos exportados al archivo seleccionado.",
                    "cancelada": "Exportación cancelada.",
                    "error": fallo,
                }
                try:
                    guardar_en_android(contenido, lambda estado: completar(mensajes[estado]))
                except Exception as error:
                    registrar_error_tarea(error)
                    completar(fallo)

            ejecutar_tarea(lambda: app.diagnostico.serializar(eventos), elegir_destino, lambda _: completar(fallo))
        else:
            ejecutar_tarea(
                lambda: app.diagnostico.exportar_local(eventos),
                lambda ruta: completar(f"{len(eventos)} eventos exportados.\n{ruta}"),
                lambda _: completar(fallo),
            )
