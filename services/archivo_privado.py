"""JSON privado cifrado y autenticado por el sistema operativo."""
import base64
import json
from contextlib import nullcontext
from functools import lru_cache

from kivy.utils import platform

from services.persistencia_local import ArchivoJSON


INEXISTENTE = object()


def _dpapi(datos, cifrar):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("longitud", wintypes.DWORD), ("puntero", ctypes.c_void_p)]

    buffer = ctypes.create_string_buffer(datos)
    entrada = Blob(len(datos), ctypes.addressof(buffer))
    salida = Blob()
    api = ctypes.WinDLL("crypt32", use_last_error=True)
    liberar = ctypes.WinDLL("kernel32").LocalFree
    liberar.argtypes = [ctypes.c_void_p]
    operacion = api.CryptProtectData if cifrar else api.CryptUnprotectData
    if not operacion(ctypes.byref(entrada), None, None, None, None, 1, ctypes.byref(salida)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(salida.puntero, salida.longitud)
    finally:
        liberar(salida.puntero)


@lru_cache(maxsize=1)
def _android():
    from services.almacenamiento_android import LlaveroAndroid

    class DatosAndroid(LlaveroAndroid):
        ALIAS = LlaveroAndroid.ALIAS + ".datos"

        def cifrar(self, texto):
            with self.lock:
                return self._cifrar(texto)

        def descifrar(self, texto):
            with self.lock:
                bloque = base64.b64decode(texto, validate=True)
                clave = self._clave()
                if clave is None or len(bloque) < 28:
                    raise ValueError("Cifrado local inválido")
                cifrador = self.Cipher.getInstance(self.TRANSFORMACION)
                cifrador.init(self.Cipher.DECRYPT_MODE, clave, self.GCM(128, bytearray(bloque[:12])))
                return self._bytes(cifrador.doFinal(bytearray(bloque[12:]))).decode("utf-8")

    return DatosAndroid()


class ArchivoPrivado:
    def __init__(self, directorio, nombre, ambito, acceso=nullcontext):
        self.archivo = ArchivoJSON(directorio, nombre)
        self.ambito = f"{ambito}/{nombre}"
        self.acceso = acceso

    def _abrir(self, envoltura):
        if not isinstance(envoltura, dict) or envoltura.get("v") != 1:
            raise ValueError("Formato privado inválido")
        try:
            cifrado = envoltura["cifrado"]
            if platform == "android":
                contenido = _android().descifrar(cifrado)
            elif platform == "win":
                contenido = _dpapi(base64.b64decode(cifrado, validate=True), False)
            else:
                raise ValueError("No hay protección local disponible")
            datos = json.loads(contenido)
            if datos["ambito"] != self.ambito or not isinstance(datos["datos"], dict):
                raise ValueError("Ámbito privado inválido")
            return datos["datos"]
        except Exception:
            raise ValueError("No se pudo recuperar el archivo privado") from None

    def _sellar(self, datos):
        texto = json.dumps({"ambito": self.ambito, "datos": datos}, ensure_ascii=False, allow_nan=False)
        try:
            if platform == "android":
                cifrado = _android().cifrar(texto)
            elif platform == "win":
                cifrado = base64.b64encode(_dpapi(texto.encode("utf-8"), True)).decode("ascii")
            else:
                raise ValueError("No hay protección local disponible")
        except Exception:
            raise ValueError("No se pudo proteger el archivo privado") from None
        return {"v": 1, "cifrado": cifrado}

    def leer(self):
        with self.acceso():
            datos = self.archivo.leer(INEXISTENTE, estricto=True)
            return {} if datos is INEXISTENTE else self._abrir(datos)

    def actualizar(self, transformar):
        error_local = None
        def aplicar(envoltura):
            nonlocal error_local
            anterior = {} if envoltura is INEXISTENTE else self._abrir(envoltura)
            try:
                datos = transformar(anterior)
            except ValueError as error:
                error_local = error
                raise
            return self._sellar(datos)
        with self.acceso():
            if not self.archivo.actualizar(INEXISTENTE, aplicar, estricto=True):
                if error_local is not None:
                    raise error_local
                raise ValueError("No se guardaron los datos. Se conservó el archivo anterior.")
