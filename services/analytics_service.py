"""Telemetría local con un conjunto cerrado de eventos y campos."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import UUID, uuid4

from kivy.utils import platform

from services.persistencia_local import ArchivoJSON
from services.remote_config import EXPERIMENTOS, VARIANTES


NOMBRE_EVENTOS = "analytics_events.json"
EVENTOS = {
    "usuario": {"sesion_iniciada", "flujo_reserva_iniciado", "modo_offline_activado",
                "solicitud_offline_creada", "solicitud_offline_editada", "solicitud_offline_eliminada",
                "sincronizacion_iniciada", "sincronizacion_exitosa", "sincronizacion_fallida",
                "conflicto_sincronizacion"},
    "admin": {"sesion_iniciada", "calendario_abierto", "detalle_reserva_abierto", "modo_offline_activado"},
}
INTENTOS = {
    "usuario": "intento_reserva",
    "admin": "intento_accion_reserva",
}
RESULTADOS = {
    "usuario": {"reserva_creada", "reserva_no_confirmada"},
    "admin": {"resultado_accion_reserva"},
}
ACCIONES = {"confirmar", "rechazar", "cancelar", "finalizar", "marcar_inasistencia"}
DESENLACES = {
    "usuario": {"confirmado", "sin_confirmar", "sesion_expirada"},
    "admin": {"confirmado", "sin_confirmar", "sin_permiso", "sesion_expirada", "rechazado"},
}


def es_uuid_anonimo(valor):
    if type(valor) is not str or len(valor) != 32:
        return False
    try:
        identificador = UUID(valor)
        return identificador.version == 4 and identificador.hex == valor
    except ValueError:
        return False


def es_fecha_utc(valor):
    if type(valor) is not str or len(valor) != 24 or not valor.endswith("Z"):
        return False
    try:
        fecha = datetime.fromisoformat(valor[:-1] + "+00:00")
        return fecha.isoformat(timespec="milliseconds").replace("+00:00", "Z") == valor
    except ValueError:
        return False


class AnaliticaLocal:
    """Recibe eventos en el hilo de UI y escribe en un único trabajador."""

    def __init__(self, directorio, aplicacion, *, proyecto=None):
        raiz = Path(directorio)
        self.aplicacion = aplicacion
        self.archivo = ArchivoJSON(raiz / "data" if platform == "android" else raiz, NOMBRE_EVENTOS)
        self.legado = ArchivoJSON(raiz, NOMBRE_EVENTOS) if platform == "android" else None
        self.copia_windows = None
        if platform == "win" and proyecto is not None:
            copia = ArchivoJSON(Path(proyecto) / "data", NOMBRE_EVENTOS)
            if copia.ruta.resolve() != self.archivo.ruta.resolve():
                self.copia_windows = copia
        self.sesion = None
        self.exposicion_registrada = False
        self.intentos = {}
        self.escritor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="telemetria")
        self.cerrada = False
        self._estado = RLock()

    def iniciar_sesion(self):
        with self._estado:
            if self.sesion is None and not self.cerrada:
                self.sesion = uuid4().hex
                self._emitir("sesion_iniciada")

    def registrar(self, evento):
        if type(evento) is str and evento != "sesion_iniciada" and evento in EVENTOS[self.aplicacion]:
            self._emitir(evento)

    def registrar_variante(self, variante):
        with self._estado:
            if self.sesion is None or self.cerrada or self.exposicion_registrada:
                return
            if type(variante) is str and variante in VARIANTES:
                self.exposicion_registrada = True
                self._emitir("variante_mostrada", experimento=EXPERIMENTOS[self.aplicacion], variante=variante)

    def iniciar_intento(self, accion=None):
        if self.aplicacion == "admin":
            if type(accion) is not str or accion not in ACCIONES:
                return None
        elif accion is not None:
            return None

        with self._estado:
            if self.sesion is None or self.cerrada:
                return None
            intento = uuid4().hex
            propiedades = {"accion": accion} if accion is not None else {}
            self.intentos[intento] = propiedades
            self._emitir(INTENTOS[self.aplicacion], intento_id=intento, **propiedades)
            return intento

    def terminar_intento(self, intento, resultado):
        if not es_uuid_anonimo(intento) or type(resultado) is not str:
            return
        if resultado not in DESENLACES[self.aplicacion]:
            return
        with self._estado:
            propiedades = self.intentos.pop(intento, None)
            if propiedades is None:
                return
            if self.aplicacion == "usuario":
                evento = "reserva_creada" if resultado == "confirmado" else "reserva_no_confirmada"
            else:
                evento = "resultado_accion_reserva"
            self._emitir(evento, intento_id=intento, resultado=resultado, **propiedades)

    def cerrar(self):
        with self._estado:
            self.cerrada = True
            self.intentos.clear()
        self.escritor.shutdown(wait=True)

    def consultar_eventos(self):
        if self.cerrada:
            return self._leer_eventos()
        try:
            lectura = self.escritor.submit(self._leer_eventos)
        except RuntimeError:
            return self._leer_eventos()
        return lectura.result()

    def _leer_eventos(self):
        datos = self.archivo.leer([], estricto=True)
        if not isinstance(datos, list):
            raise ValueError("El archivo de eventos debe contener una lista")
        return self.eventos_validos(datos)

    def eventos_validos(self, datos):
        return [evento for evento in datos if self._es_valido(evento)] if isinstance(datos, list) else []

    def _emitir(self, nombre, **propiedades):
        with self._estado:
            if self.sesion is None or self.cerrada:
                return
            evento = {
                "evento": nombre,
                "fecha": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "aplicacion": self.aplicacion,
                "sesion_id": self.sesion,
                **propiedades,
            }
            self.escritor.submit(self._guardar, evento)

    def _guardar(self, evento):
        anteriores = self.eventos_validos(self.legado.leer([])) if self.legado is not None else []

        def agregar(datos):
            eventos = self.eventos_validos(datos)
            if anteriores:
                eventos = self._combinar_historial(eventos, anteriores)
            eventos.append(evento)
            return eventos

        if self.archivo.actualizar([], agregar):
            self.legado = None
            self._actualizar_copia_windows()

    @staticmethod
    def _combinar_historial(actuales, anteriores):
        # Conserva repeticiones legítimas, incluso si tienen el mismo milisegundo.
        vistos = Counter(tuple(sorted(evento.items())) for evento in anteriores)
        nuevos = []
        for evento in actuales:
            clave = tuple(sorted(evento.items()))
            if vistos[clave]:
                vistos[clave] -= 1
            else:
                nuevos.append(evento)
        return sorted(anteriores + nuevos, key=lambda evento: evento["fecha"])

    def _actualizar_copia_windows(self):
        if self.copia_windows is not None:
            # Lee el principal mientras se tiene el candado de la copia para evitar escrituras atrasadas.
            self.copia_windows.actualizar([], lambda _: self._leer_eventos())

    def _es_valido(self, evento):
        if not isinstance(evento, dict) or evento.get("aplicacion") != self.aplicacion:
            return False
        nombre = evento.get("evento")
        if type(nombre) is not str or not es_uuid_anonimo(evento.get("sesion_id")) or not es_fecha_utc(evento.get("fecha")):
            return False

        campos = {"evento", "fecha", "aplicacion", "sesion_id"}
        if nombre in EVENTOS[self.aplicacion]:
            return evento.keys() == campos
        if nombre == "variante_mostrada":
            return (
                evento.keys() == campos | {"experimento", "variante"}
                and type(evento["experimento"]) is str
                and evento["experimento"] == EXPERIMENTOS[self.aplicacion]
                and type(evento["variante"]) is str
                and evento["variante"] in VARIANTES
            )
        if nombre != INTENTOS[self.aplicacion] and nombre not in RESULTADOS[self.aplicacion]:
            return False
        if not es_uuid_anonimo(evento.get("intento_id")):
            return False
        campos.add("intento_id")
        if self.aplicacion == "admin":
            accion = evento.get("accion")
            if type(accion) is not str or accion not in ACCIONES:
                return False
            campos.add("accion")
        if nombre in RESULTADOS[self.aplicacion]:
            resultado = evento.get("resultado")
            if type(resultado) is not str or resultado not in DESENLACES[self.aplicacion]:
                return False
            campos.add("resultado")
        return evento.keys() == campos
