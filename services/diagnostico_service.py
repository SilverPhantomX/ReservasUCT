"""Lectura y exportación de una instantánea validada de la telemetría."""

import json
from pathlib import Path

from services.persistencia_local import ArchivoJSON


NOMBRE_EXPORTACION = "analytics_events.json"


class Diagnostico:
    def __init__(self, directorio, analitica):
        self.analitica = analitica
        self.exportacion = ArchivoJSON(Path(directorio) / "exportaciones", NOMBRE_EXPORTACION)

    def consultar(self):
        return self.analitica.consultar_eventos()

    def exportar_local(self, eventos):
        seguros = self._preparar(eventos)
        if not self.exportacion.actualizar([], lambda _: seguros):
            raise OSError("No se pudo escribir la exportación")
        return self.exportacion.ruta

    def serializar(self, eventos):
        return json.dumps(self._preparar(eventos), ensure_ascii=False, indent=2) + "\n"

    def _preparar(self, eventos):
        seguros = self.analitica.eventos_validos(eventos)
        if not seguros:
            raise ValueError("No hay eventos válidos para exportar")
        return seguros
