"""Tarjetas de la cola local dentro de Mis reservas."""
from kivymd.uix.label import MDLabel

from services.fechas import mostrar_fecha_hora
from services.catalogo_local import fecha_guardada
from services.catalogo_service import CatalogoNoDisponible, FichaCatalogo
from services.tareas import ejecutar_tarea
from views.componentes import boton_enlace, mostrar_dialogo, tarjeta
from views.estilos import BLANCO

ESTADOS = {
    "pendiente": "Pendiente de sincronización", "sincronizando": "Sincronizando",
    "conflicto": "En conflicto", "resultado_incierto": "Resultado incierto",
    "error_permanente": "Rechazada por el servidor",
}


def dibujar_solicitudes(pantalla, app, solicitudes, error):
    lista = pantalla.solicitudes_visibles
    lista.clear_widgets()
    pendientes = [s for s in solicitudes if s.get("estado") != "sincronizada"]
    if not (pendientes or error or app.cambios_solicitudes):
        return
    lista.add_widget(MDLabel(text="Pendientes de sincronización", bold=True, adaptive_height=True))
    if app.cambios_solicitudes:
        lista.add_widget(MDLabel(text="La cola se actualizó. Las reservas creadas aparecen en el listado.", adaptive_height=True))
        app.cambios_solicitudes = 0
    if error:
        lista.add_widget(MDLabel(text="No se pudieron leer las solicitudes guardadas.", adaptive_height=True))
    for solicitud in pendientes:
        estado = solicitud["estado"]
        resumen = solicitud["resumen"]
        fecha = mostrar_fecha_hora(solicitud["datos"]["fecha_inicio"], resumen.get("zona"))
        titulo = " · ".join(resumen.get(k, "") for k in ("establecimiento", "servicio", "recurso"))
        panel = tarjeta(MDLabel(text=titulo, bold=True, adaptive_height=True),
                        MDLabel(text=f"{fecha} · {ESTADOS.get(estado, estado)}", adaptive_height=True), color=BLANCO)
        if solicitud.get("error"):
            panel.add_widget(MDLabel(text=solicitud["error"], adaptive_height=True))
        if estado in {"pendiente", "conflicto", "error_permanente"}:
            panel.add_widget(boton_enlace("Editar", lambda _, s=solicitud: editar(pantalla, app, s)))
            panel.add_widget(boton_enlace("Eliminar", lambda _, s=solicitud: eliminar(pantalla, app, s)))
        elif estado == "resultado_incierto" and app.sesion.esta_activa():
            panel.add_widget(boton_enlace("Buscar coincidencias", lambda _, s=solicitud: conciliar(app, s)))
        lista.add_widget(panel)


def editar(pantalla, app, solicitud):
    def consultar():
        try:
            ficha = app.catalogo.consultar_detalle(solicitud["establecimiento"], solo_guardado=app.sin_conexion())
            if ficha.servicios:
                return ficha
        except CatalogoNoDisponible:
            pass
        respaldo = solicitud.get("ficha")
        if respaldo:
            return FichaCatalogo(respaldo["establecimiento"], respaldo["servicios"], [],
                                 respaldo["reglas"], fecha_guardada(respaldo["fecha"]))
        raise CatalogoNoDisponible("El detalle no está guardado. Conéctate para consultarlo.")

    def listo(ficha):
        if pantalla.manager.current != pantalla.name or app.sesion.identidad != solicitud["cuenta"]:
            return
        formulario = pantalla.manager.get_screen("formulario")
        if formulario.editar_solicitud(ficha, solicitud):
            pantalla.manager.current = "formulario"
    ejecutar_tarea(consultar, listo,
                   lambda mensaje: mostrar_dialogo("Copia no disponible", mensaje))


def eliminar(pantalla, app, solicitud):
    def borrar():
        def eliminado(_):
            app.analitica.registrar("solicitud_offline_eliminada")
            pantalla.cargar_solicitudes()
        ejecutar_tarea(lambda: app.solicitudes.eliminar(solicitud["id"]), eliminado,
                       lambda mensaje: mostrar_dialogo("No se pudo eliminar", mensaje))
    mostrar_dialogo("Eliminar solicitud", "¿Quieres eliminar esta solicitud guardada?",
                    [("Volver", None), ("Eliminar", borrar)])


def conciliar(app, solicitud):
    def mostrar(ids):
        texto = ("Posibles coincidencias: " + ", ".join(map(str, ids)) if ids
                 else "No hay coincidencias en la primera página consultada.")
        mostrar_dialogo("Resultado incierto", texto + " Esto no confirma si se creó la reserva.")
    ejecutar_tarea(lambda: app.solicitudes.buscar_coincidencias(solicitud), mostrar,
                   lambda mensaje: mostrar_dialogo("Resultado incierto", mensaje))
