"""Configuración local de presentación que se puede editar con la app abierta."""

import hashlib
import json
import logging
from pathlib import Path


logger = logging.getLogger(__name__)

EXPERIMENTOS = {"usuario": "boton_reserva", "admin": "titulo_resumen"}
VARIANTES = ("A", "B")
TEXTOS_BASE = {
    "boton_reserva": ("CONFIRMAR RESERVA", "RESERVAR AHORA"),
    "titulo_resumen": ("Resumen de reservas", "Estado de tus reservas"),
}
LIMITE_ARCHIVO = 8192


class ConfiguracionRemota:
    def __init__(self, directorio, archivo_empaquetado, aplicacion):
        self.experimento = EXPERIMENTOS[aplicacion]
        self.texto_base, alternativo = TEXTOS_BASE[self.experimento]
        self.datos = {"activo": False, "A": self.texto_base, "B": alternativo}
        self.ruta = Path(directorio) / "remote_config.json"
        self.ultima_entrada = None
        self.lectura_fallida = False

        try:
            self.datos = self._validar(self._leer_bytes(Path(archivo_empaquetado)))
        except (OSError, ValueError, RecursionError):
            logger.warning("Configuración de presentación empaquetada inválida. Se usará el texto base")

        self._crear_copia()
        self.recargar()

    def _crear_copia(self):
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with self.ruta.open("x", encoding="utf-8") as archivo:
                json.dump(
                    {self.experimento: self.datos}, archivo, ensure_ascii=False, indent=2,
                )
                archivo.write("\n")
        except FileExistsError:
            pass
        except OSError:
            logger.warning("No se pudo crear la copia editable de la configuración")

    @staticmethod
    def _leer_bytes(ruta):
        with ruta.open("rb") as archivo:
            return archivo.read(LIMITE_ARCHIVO + 1)

    def _validar(self, contenido):
        if len(contenido) > LIMITE_ARCHIVO:
            raise ValueError
        configuracion = json.loads(contenido.decode("utf-8-sig"))
        if not isinstance(configuracion, dict):
            raise ValueError
        opcion = configuracion.get(self.experimento)
        if not isinstance(opcion, dict) or type(opcion.get("activo")) is not bool:
            raise ValueError

        datos = {"activo": opcion["activo"]}
        for variante in VARIANTES:
            texto = opcion.get(variante)
            if not isinstance(texto, str) or not texto.isprintable() or not 1 <= len(texto.strip()) <= 32:
                raise ValueError
            datos[variante] = texto.strip()
        return datos

    def recargar(self):
        try:
            contenido = self._leer_bytes(self.ruta)
        except FileNotFoundError:
            return
        except OSError:
            if not self.lectura_fallida:
                logger.warning("No se pudo leer la configuración de presentación")
                self.lectura_fallida = True
            return

        self.lectura_fallida = False
        if contenido == self.ultima_entrada:
            return
        self.ultima_entrada = contenido
        try:
            self.datos = self._validar(contenido)
        except (ValueError, RecursionError):
            logger.warning("Configuración de presentación inválida. Se conserva el último valor válido")

    def presentacion(self, sesion):
        if not self.datos["activo"] or sesion is None:
            return self.texto_base, None

        clave = f"{self.experimento}:{sesion}".encode("utf-8")
        variante = VARIANTES[hashlib.sha256(clave).digest()[0] % len(VARIANTES)]
        return self.datos[variante], variante
