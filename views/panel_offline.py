"""Consulta de copias protegidas y acciones locales."""
import json

from kivy.metrics import dp
from kivy.clock import Clock
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView

from services.fechas import mostrar_fecha_hora
from views.componentes import ajustar_ancho, boton_contorno, boton_enlace, campo_texto, mostrar_dialogo
from views.estilos import AZUL, FONDO


NOMBRES = {
    "admin": "Información general", "configuracion": "Configuración",
    "reservas/admin": "Reservas", "resumen": "Resumen", "calendario": "Calendario",
    "recursos": "Recursos", "servicios": "Servicios", "asociaciones": "Asociaciones",
    "horarios": "Horarios", "bloqueos": "Bloqueos", "imagenes/admin": "Imágenes",
    "requisitos-publicacion": "Publicación", "notificaciones": "Notificaciones",
    "auth/mis-establecimientos": "Mis establecimientos", "reservas/mis-reservas": "Mis reservas",
}
ESTADOS = {
    "pendiente": "Pendiente de sincronización", "sincronizando": "Sincronizando",
    "conflicto": "En conflicto", "resultado_incierto": "Resultado incierto",
    "error_permanente": "Rechazada por el servidor",
}


def filas(valor, zona=None):
    if isinstance(valor, list):
        for fila in valor:
            yield from filas(fila, zona)
    elif isinstance(valor, dict):
        simples = []
        zona = (valor.get("establecimiento") or {}).get("zona_horaria", zona) if isinstance(
            valor.get("establecimiento"), dict
        ) else valor.get("zona_horaria", zona)
        for clave, dato in valor.items():
            if isinstance(dato, (dict, list)) or dato is None or clave == "zona_horaria":
                continue
            if clave.startswith("fecha") and isinstance(dato, str) and "T" in dato:
                dato = mostrar_fecha_hora(dato, zona)
            if isinstance(dato, bool):
                dato = "Sí" if dato else "No"
            simples.append(f"{clave.replace('_', ' ').capitalize()} · {dato}")
        if simples:
            yield "  |  ".join(simples)
        for dato in valor.values():
            if isinstance(dato, (dict, list)):
                yield from filas(dato, zona)


class PanelOffline(MDScreen):
    def __init__(self, *, admin=False, **kwargs):
        super().__init__(md_bg_color=FONDO, **kwargs)
        self.admin = admin
        self.version = 0
        self.refiltrar = Clock.create_trigger(self.actualizar, 0.3)
        base = MDBoxLayout(orientation="vertical")
        scroll = MDScrollView(do_scroll_x=False)
        cuerpo = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(10))
        ajustar_ancho(cuerpo)
        scroll.add_widget(cuerpo)
        base.add_widget(scroll)
        self.add_widget(base)
        cuerpo.add_widget(MDLabel(text="Datos guardados", bold=True, adaptive_height=True))
        self.estado = MDLabel(adaptive_height=True)
        cuerpo.add_widget(self.estado)
        cuerpo.add_widget(boton_enlace("Actualizar", lambda *_: MDApp.get_running_app().revisar_conexion(forzar=True)))
        if not admin:
            cuerpo.add_widget(boton_enlace("Volver al catálogo", lambda *_: setattr(self.manager, "current", "inicio")))
            cuerpo.add_widget(boton_enlace("Ir a Mis reservas", self.volver_reservas))
        cuerpo.add_widget(boton_enlace("Cerrar sesión", self.confirmar_cierre))
        self.buscar = campo_texto("Filtrar datos guardados", "magnify")
        self.buscar.bind(text=self.filtrar)
        cuerpo.add_widget(self.buscar)
        self.lista = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(9))
        cuerpo.add_widget(self.lista)

    def on_pre_enter(self, *_):
        self.actualizar()
        MDApp.get_running_app().revisar_conexion(forzar=False)

    def volver_reservas(self, *_):
        if MDApp.get_running_app().sesion.esta_activa():
            self.manager.current = "reservas"

    def confirmar_cierre(self, *_):
        app = MDApp.get_running_app()
        texto = "Se eliminará la copia privada de esta cuenta y sus solicitudes locales, si existen."
        def cerrar():
            from services.tareas import ejecutar_tarea
            ejecutar_tarea(app.sesion.cerrar, app.sm.get_screen("perfil").resultado_cierre,
                           lambda mensaje: mostrar_dialogo("No se pudo cerrar sesión", mensaje))
        mostrar_dialogo("Cerrar sesión", texto, [("Volver", None), ("Cerrar sesión", cerrar)])

    def filtrar(self, *_):
        self.refiltrar()

    def on_pre_leave(self, *_):
        self.version += 1
        self.refiltrar.cancel()
        self.lista.clear_widgets()

    def actualizar(self, *_):
        app = MDApp.get_running_app()
        sesion = app.sesion
        self.lista.clear_widgets()
        offline = getattr(sesion, "acceso_local", lambda: False)()
        self.estado.text = (
            "Sin conexión · Solo datos guardados. Los estados pueden haber cambiado."
            if offline else "Datos disponibles en esta cuenta."
        )
        if not (offline or sesion.esta_activa()):
            self.estado.text = "Necesitas iniciar sesión con conexión."
            return
        self.version += 1
        version = self.version
        identidad = getattr(sesion, "identidad", None)
        filtro = self.buscar.text.strip().casefold()
        from services.tareas import ejecutar_tarea
        def leer():
            guardadas, error = [], False
            if not self.admin and hasattr(app, "solicitudes"):
                try:
                    guardadas = app.solicitudes.listar()
                except (ValueError, OSError):
                    error = True
            copias = sesion.consultar_copias() if offline else []
            return copias, guardadas, error
        def mostrar(resultado):
            if (self.version == version and self.manager.current == self.name
                    and app.sesion is sesion and getattr(sesion, "identidad", None) == identidad):
                self.mostrar_datos(app, sesion, offline, filtro, *resultado)
        ejecutar_tarea(leer, mostrar, lambda _: mostrar(([], [], True)))

    def mostrar_datos(self, app, sesion, offline, filtro, copias, guardadas, error):
        if not self.admin:
            self.mostrar_solicitudes(app, guardadas, error)
        if not hasattr(sesion, "consultar_copias"):
            return
        perfil = sesion.perfil_local or {}
        if perfil:
            self.lista.add_widget(MDLabel(text=f"Perfil · {perfil.get('nombre', '')}", bold=True, adaptive_height=True))
            if perfil.get("correo"):
                self.lista.add_widget(MDLabel(text=perfil["correo"], adaptive_height=True))
        if not copias and offline:
            self.lista.add_widget(MDLabel(text="Aún no hay consultas privadas guardadas.", adaptive_height=True))
        for registro in copias[:100]:
            ruta = registro["ruta"].strip("/")
            if ruta.startswith("establecimientos/"):
                origen, identificador, ruta = ruta.split("/", 2)
                titulo = f"Establecimiento #{identificador} · "
            else:
                titulo = ""
            nombre = next((v for k, v in sorted(NOMBRES.items(), key=lambda kv: -len(kv[0]))
                           if ruta == k or ruta.startswith(k + "/")), ruta)
            registros = list(filas(registro["datos"]))
            if filtro:
                registros = [r for r in registros if filtro in r.casefold() or filtro in nombre.casefold()]
                if not registros:
                    continue
            fecha = mostrar_fecha_hora(registro["fecha"], dispositivo=True)
            alcance = json.dumps(registro["params"], ensure_ascii=False) if registro["params"] else "consulta previa"
            self.lista.add_widget(boton_contorno(titulo + nombre, AZUL,
                lambda _, n=nombre, f=fecha, a=alcance, r=registros: self.abrir_copia(n, f, a, r)))
        if offline:
            self.lista.add_widget(MDLabel(text="Las copias reflejan solo las páginas y filtros consultados.", adaptive_height=True))

    def abrir_copia(self, nombre, fecha, alcance, filas_copia):
        self.lista.clear_widgets()
        self.lista.add_widget(boton_enlace("Volver a las consultas", self.actualizar))
        self.lista.add_widget(MDLabel(text=f"{nombre} · Actualizado {fecha}\nAlcance: {alcance}", adaptive_height=True))
        for fila in filas_copia or ["Sin registros guardados para esta consulta."]:
            self.lista.add_widget(MDLabel(text=fila, adaptive_height=True))

    def mostrar_solicitudes(self, app, guardadas, error):
        if not hasattr(app, "solicitudes"):
            return
        self.lista.add_widget(MDLabel(text="Pendientes de sincronización", bold=True, adaptive_height=True))
        if app.cambios_solicitudes:
            self.lista.add_widget(MDLabel(
                text="Se actualizaron solicitudes locales. Las reservas creadas aparecen en Mis reservas.",
                adaptive_height=True,
            ))
            app.cambios_solicitudes = 0
        if error:
            self.lista.add_widget(MDLabel(text="El archivo de solicitudes no pudo leerse. Se conservó para recuperación.", adaptive_height=True))
            return
        for solicitud in guardadas:
            estado = solicitud["estado"]
            if estado == "sincronizada":
                continue
            datos = solicitud["datos"]
            resumen = solicitud["resumen"]
            fecha = mostrar_fecha_hora(datos["fecha_inicio"], resumen.get("zona"))
            texto = f"{resumen['establecimiento']} · {resumen['servicio']} · {resumen['recurso']}\n{fecha}\n{ESTADOS.get(estado, estado)}"
            if solicitud.get("error"):
                texto += "\n" + solicitud["error"]
            self.lista.add_widget(MDLabel(text=texto, adaptive_height=True))
            if estado in {"pendiente", "conflicto", "error_permanente"}:
                self.lista.add_widget(boton_enlace("Editar solicitud", lambda _, s=solicitud: self.editar(app, s)))
                self.lista.add_widget(boton_enlace("Eliminar solicitud", lambda _, s=solicitud: self.eliminar(app, s)))
            if estado == "resultado_incierto" and app.sesion.esta_activa():
                self.lista.add_widget(boton_enlace("Buscar coincidencias", lambda _, s=solicitud: self.conciliar(app, s)))

    def conciliar(self, app, solicitud):
        from services.tareas import ejecutar_tarea
        def mostrar(ids):
            texto = ("Posibles coincidencias en la primera página: " + ", ".join(map(str, ids)) + "."
                     if ids else "No hay coincidencias en la primera página consultada.")
            mostrar_dialogo("Resultado incierto", texto + " Esto no confirma si se creó la reserva.")
        ejecutar_tarea(lambda: app.solicitudes.buscar_coincidencias(solicitud), mostrar,
                       lambda mensaje: mostrar_dialogo("Resultado incierto", mensaje))

    def editar(self, app, solicitud):
        from services.tareas import ejecutar_tarea
        def listo(ficha):
            formulario = self.manager.get_screen("formulario")
            if formulario.editar_solicitud(ficha, solicitud):
                self.manager.current = "formulario"
        ejecutar_tarea(lambda: app.catalogo.consultar_detalle(solicitud["establecimiento"], solo_guardado=True), listo,
                       lambda mensaje: mostrar_dialogo("Copia no disponible", mensaje))

    def eliminar(self, app, solicitud):
        def borrar():
            from services.tareas import ejecutar_tarea
            def eliminado(_):
                app.analitica.registrar("solicitud_offline_eliminada")
                self.actualizar()
            ejecutar_tarea(lambda: app.solicitudes.eliminar(solicitud["id"]), eliminado,
                           lambda mensaje: mostrar_dialogo("No se pudo eliminar", mensaje))
        mostrar_dialogo("Eliminar solicitud", "¿Quieres eliminar esta solicitud guardada?", [("Volver", None), ("Eliminar", borrar)])
