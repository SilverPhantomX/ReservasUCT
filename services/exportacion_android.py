"""Exporta JSON mediante el selector de documentos del sistema."""

from kivy.clock import Clock

from services.diagnostico_service import NOMBRE_EXPORTACION
from services.logging_seguro import registrar_error_tarea
from services.tareas import ejecutar_tarea


SOLICITUD_EXPORTACION = 0x4A51


def guardar_en_android(contenido, completar):
    from android import activity
    from android.runnable import run_on_ui_thread
    from jnius import autoclass

    intent_class = autoclass("android.content.Intent")
    activity_class = autoclass("android.app.Activity")
    python_activity = autoclass("org.kivy.android.PythonActivity").mActivity
    intent = intent_class(intent_class.ACTION_CREATE_DOCUMENT)
    intent.addCategory(intent_class.CATEGORY_OPENABLE)
    intent.setType("application/json")
    intent.putExtra(intent_class.EXTRA_TITLE, NOMBRE_EXPORTACION)

    def recibir(solicitud, resultado, datos):
        if solicitud == SOLICITUD_EXPORTACION:
            Clock.schedule_once(lambda _: procesar(resultado, datos), 0)

    def procesar(resultado, datos):
        activity.unbind(on_activity_result=recibir)
        if resultado != activity_class.RESULT_OK:
            completar("cancelada")
        elif datos is None:
            completar("error")
        else:
            ejecutar_tarea(
                lambda: escribir(datos),
                lambda _: completar("guardada"),
                lambda _: completar("error"),
            )

    def escribir(datos):
        uri = datos.getData()
        if uri is None:
            raise OSError("El selector no devolvió un destino")
        flujo = python_activity.getContentResolver().openOutputStream(uri, "wt")
        if flujo is None:
            raise OSError("El selector no pudo abrir el destino")
        escritor = None
        try:
            escritor = autoclass("java.io.OutputStreamWriter")(flujo, "UTF-8")
            escritor.write(contenido)
        finally:
            if escritor is None:
                flujo.close()
            else:
                escritor.close()

    def fallo_al_abrir(_dt):
        activity.unbind(on_activity_result=recibir)
        completar("error")

    @run_on_ui_thread
    def abrir_selector():
        try:
            python_activity.startActivityForResult(intent, SOLICITUD_EXPORTACION)
        except Exception as error:
            registrar_error_tarea(error)
            Clock.schedule_once(fallo_al_abrir, 0)

    activity.bind(on_activity_result=recibir)
    abrir_selector()
