from threading import Thread
from kivy.clock import Clock
from services.logging_seguro import registrar_error_tarea


def ejecutar_tarea(tarea, al_completar, al_error):

    def ejecutar():
        try:
            resultado = tarea()

        except Exception as error:
            registrar_error_tarea(error)
            Clock.schedule_once(
                lambda dt: al_error(
                    "Ocurrió un error inesperado."
                ), 0
            )
            return

        Clock.schedule_once(
            lambda dt: al_completar(resultado), 0
        )

    Thread(
        target=ejecutar,
        daemon=True
    ).start()
