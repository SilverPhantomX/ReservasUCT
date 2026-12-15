"""Almacenamiento JSON de la app. La raíz se recibe desde App.user_data_dir."""

import json
import logging
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


logger = logging.getLogger(__name__)


@contextmanager
def bloquear_archivo(ruta):
    # El candado lateral tiene identidad estable aunque el JSON se reemplace.
    with ruta.open("a+b") as candado:
        if os.name == "nt":
            import msvcrt

            candado.seek(0)
            msvcrt.locking(candado.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(candado.fileno(), fcntl.LOCK_EX)
        yield


class ArchivoJSON:
    def __init__(self, directorio, nombre):
        self.ruta = Path(directorio) / nombre
        self.candado = self.ruta.with_suffix(".lock")

    def _leer(self, defecto, *, estricto=False):
        try:
            with self.ruta.open(encoding="utf-8") as archivo:
                return json.load(archivo)
        except FileNotFoundError:
            return defecto
        except (ValueError, RecursionError):
            logger.warning("Se descartó un JSON local ilegible")
            if estricto:
                raise
            return defecto

    def leer(self, defecto, *, estricto=False):
        try:
            with bloquear_archivo(self.candado):
                return self._leer(defecto, estricto=estricto)
        except FileNotFoundError:
            return defecto
        except OSError:
            logger.warning("No se pudo leer el almacenamiento local")
            if estricto:
                raise
            return defecto

    def actualizar(self, defecto, transformar, *, estricto=False):
        temporal = None
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with bloquear_archivo(self.candado):
                datos = transformar(self._leer(defecto, estricto=estricto))
                with NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=self.ruta.parent, suffix=".tmp", delete=False
                ) as archivo:
                    temporal = Path(archivo.name)
                    json.dump(datos, archivo, ensure_ascii=False, allow_nan=False)
                    archivo.write("\n")
                    archivo.flush()
                    os.fsync(archivo.fileno())
                os.replace(temporal, self.ruta)
                temporal = None
                return True
        except (OSError, ValueError, TypeError):
            logger.warning("No se pudo actualizar el almacenamiento local")
            return False
        finally:
            if temporal is not None:
                try:
                    temporal.unlink(missing_ok=True)
                except OSError:
                    logger.warning("No se pudo limpiar una escritura local incompleta")


class PreferenciasLocales:
    def __init__(self, directorio, opciones):
        self.archivo = ArchivoJSON(directorio, "preferencias.json")
        self.opciones = opciones

    def _validar(self, clave, valor):
        opciones = self.opciones.get(clave, ())
        return any(type(valor) is type(opcion) and valor == opcion for opcion in opciones)

    def obtener(self, clave):
        opciones = self.opciones[clave]
        datos = self.archivo.leer({})
        valor = datos.get(clave) if isinstance(datos, dict) else None
        return valor if self._validar(clave, valor) else opciones[0]

    def guardar(self, clave, valor):
        if not self._validar(clave, valor):
            return

        def actualizar(datos):
            seguros = {
                nombre: anterior for nombre, anterior in datos.items()
                if self._validar(nombre, anterior)
            } if isinstance(datos, dict) else {}
            if valor == self.opciones[clave][0]:
                seguros.pop(clave, None)
            else:
                seguros[clave] = valor
            return seguros

        self.archivo.actualizar({}, actualizar)
