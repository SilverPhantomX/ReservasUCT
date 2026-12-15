"""Agenda sondeos limitados y entrega los cambios de conectividad a la UI."""
from time import monotonic

from services.logging_seguro import logger
from services.tareas import ejecutar_tarea


class ControlConexion:
    def __init__(self, app, sondeo_usuario=False):
        self.app = app
        self.ocupado = False
        self.ultimo = 0
        self.sondeo_usuario = sondeo_usuario

    def revisar(self, forzar=False):
        sesion = self.app.sesion
        if self.ocupado or not hasattr(sesion, "acceso_local") or sesion.identidad is None:
            return
        ahora = monotonic()
        identidad = sesion.identidad
        estaba_offline = sesion.modo_offline
        if not forzar and not estaba_offline and not sesion.sin_api and ahora - self.ultimo < 115:
            # Solo la cola de Usuario requiere revisar cada 30s.
            if not self.sondeo_usuario:
                return
        self.ocupado = True

        def tarea():
            try:
                espera = self.sondeo_usuario and self.app.solicitudes.pendientes()
            except (OSError, ValueError):
                espera = False
                logger.warning("No se pudo consultar la cola local")
            if not (forzar or estaba_offline or sesion.sin_api or espera or ahora - self.ultimo >= 115):
                return False, 0, False
            with sesion._lock:
                if sesion.identidad != identidad:
                    return False, 0, False
                errores = sesion.restaurar() if (forzar or estaba_offline or sesion.sin_api or espera) else None
                if errores is None:
                    sesion.get("/auth/perfil")
                    if sesion.sin_api:
                        sesion.restaurar()
                cambios = self.app.solicitudes.sincronizar() if espera and sesion.esta_activa() else 0
                return True, cambios, not sesion.esta_activa() and not sesion.acceso_local()

        def completar(resultado):
            self.ocupado = False
            if self.app.sesion is not sesion or sesion.identidad not in (identidad, None):
                return
            consultado, cambios, expirada = resultado
            if consultado:
                self.ultimo = ahora
            self.app.estado_conexion(estaba_offline, cambios, expirada, forzar)

        def fallo(_):
            self.ocupado = False
            if self.app.sesion is sesion and sesion.sin_api:
                self.app.estado_conexion(estaba_offline, 0, False, forzar)

        ejecutar_tarea(tarea, completar, fallo)
