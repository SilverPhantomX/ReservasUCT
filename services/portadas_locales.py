"""Copias pequeñas de portadas HTTPS consultadas en fichas públicas."""
from hashlib import sha256
from io import BytesIO
import os
from tempfile import NamedTemporaryFile
from time import time

from PIL import Image
from requests import get
from requests.exceptions import RequestException

from services.catalogo_local import portada_publica


class PortadasLocales:
    def __init__(self, raiz):
        self.raiz = raiz

    def ruta(self, id_establecimiento, imagenes):
        imagen = portada_publica(imagenes)
        if not imagen or type(id_establecimiento) is not int:
            return None
        url = imagen[0]["imagen_url"]
        if not url.startswith("https://"):
            return None
        sufijo = sha256(url.encode()).hexdigest()[:32]
        return self.raiz / f"{id_establecimiento}-{sufijo}.jpg"

    def disponible(self, id_establecimiento, imagenes):
        ruta = self.ruta(id_establecimiento, imagenes)
        try:
            return str(ruta) if ruta and time() - ruta.stat().st_mtime <= 30 * 86400 else None
        except OSError:
            return None

    def guardar(self, id_establecimiento, imagenes):
        ruta = self.ruta(id_establecimiento, imagenes)
        if ruta is None or self.disponible(id_establecimiento, imagenes):
            return
        temporal = None
        try:
            url = portada_publica(imagenes)[0]["imagen_url"]
            with get(url, timeout=(2, 3), stream=True, allow_redirects=False) as respuesta:
                if respuesta.status_code != 200:
                    return
                datos = bytearray()
                for tramo in respuesta.iter_content(chunk_size=65536):
                    datos.extend(tramo)
                    if len(datos) > 1_000_000:
                        return
            with Image.open(BytesIO(datos)) as foto:
                if foto.format not in {"JPEG", "PNG", "WEBP"} or max(foto.size) > 4096:
                    return
                foto.thumbnail((640, 640))
                self.raiz.mkdir(parents=True, exist_ok=True, mode=0o700)
                with NamedTemporaryFile(dir=self.raiz, suffix=".tmp", delete=False) as archivo:
                    temporal = archivo.name
                    foto.convert("RGB").save(archivo, format="JPEG", quality=80)
                os.replace(temporal, ruta)
                temporal = None
            fotos = sorted(self.raiz.glob("*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
            for anterior in fotos[40:]:
                anterior.unlink(missing_ok=True)
        except (RequestException, ValueError, OSError, Image.DecompressionBombError):
            return
        finally:
            if temporal is not None:
                try:
                    os.unlink(temporal)
                except OSError:
                    pass
