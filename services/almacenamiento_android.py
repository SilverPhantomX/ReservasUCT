"""Almacenamiento privado cifrado con una clave no exportable de Android."""
import base64
from threading import RLock

from kivy.logger import Logger


class LlaveroAndroid:
    PROVEEDOR = "AndroidKeyStore"
    ALIAS = "org.uct.reservasuct.refresh.aes.v1"
    CLAVE_PREFERENCIA = "refresh_cifrado_v1"
    TRANSFORMACION = "AES/GCM/NoPadding"
    CLAVE_INVALIDA = {"KeyPermanentlyInvalidatedException", "UnrecoverableKeyException"}
    CIFRADO_INVALIDO = {"AEADBadTagException", "BadPaddingException"}

    def __init__(self):
        from jnius import JavaException, autoclass

        self.JavaException = JavaException
        actividad = autoclass("org.kivy.android.PythonActivity").mActivity
        contexto = actividad.getApplicationContext()
        self.preferencias = contexto.getSharedPreferences("sesion_segura", 0)
        self.keystore = autoclass("java.security.KeyStore").getInstance(self.PROVEEDOR)
        self.keystore.load(None)
        self.Cipher = autoclass("javax.crypto.Cipher")
        self.GCM = autoclass("javax.crypto.spec.GCMParameterSpec")
        self.Generador = autoclass("javax.crypto.KeyGenerator")
        self.Builder = autoclass("android.security.keystore.KeyGenParameterSpec$Builder")
        self.Propiedades = autoclass("android.security.keystore.KeyProperties")
        self.lock = RLock()

    def _clave(self, crear=False):
        clave = self.keystore.getKey(self.ALIAS, None)
        if clave is not None or not crear:
            return clave
        props = self.Propiedades
        builder = self.Builder(self.ALIAS, props.PURPOSE_ENCRYPT | props.PURPOSE_DECRYPT)
        builder.setBlockModes(props.BLOCK_MODE_GCM)
        builder.setEncryptionPaddings(props.ENCRYPTION_PADDING_NONE)
        builder.setKeySize(256)
        generador = self.Generador.getInstance(props.KEY_ALGORITHM_AES, self.PROVEEDOR)
        generador.init(builder.build())
        return generador.generateKey()

    @staticmethod
    def _bytes(arreglo):
        return bytes(valor & 0xFF for valor in arreglo)

    @staticmethod
    def _nombre(error):
        return (getattr(error, "classname", "") or "").replace("/", ".").rstrip(";").rsplit(".", 1)[-1]

    def _cifrar(self, token):
        cifrador = self.Cipher.getInstance(self.TRANSFORMACION)
        cifrador.init(self.Cipher.ENCRYPT_MODE, self._clave(crear=True))
        cifrado = self._bytes(cifrador.doFinal(bytearray(token, "utf-8")))
        iv = self._bytes(cifrador.getIV())
        return base64.b64encode(iv + cifrado).decode("ascii")

    def guardar(self, token):
        with self.lock:
            try:
                cifrado = self._cifrar(token)
            except self.JavaException as error:
                if self._nombre(error) not in self.CLAVE_INVALIDA:
                    raise
                self.keystore.deleteEntry(self.ALIAS)
                cifrado = self._cifrar(token)
            if not self.preferencias.edit().putString(self.CLAVE_PREFERENCIA, cifrado).commit():
                raise OSError("No se pudo escribir la sesión cifrada.")

    def recuperar(self):
        with self.lock:
            guardado = self.preferencias.getString(self.CLAVE_PREFERENCIA, None)
            if guardado is None:
                return None
            try:
                contenido = base64.b64decode(guardado, validate=True)
                if len(contenido) <= 28:
                    raise ValueError("Formato de sesión inválido.")
                clave = self._clave()
                if clave is not None:
                    cifrador = self.Cipher.getInstance(self.TRANSFORMACION)
                    cifrador.init(self.Cipher.DECRYPT_MODE, clave, self.GCM(128, bytearray(contenido[:12])))
                    return self._bytes(cifrador.doFinal(bytearray(contenido[12:]))).decode("utf-8")
            except ValueError:
                pass
            except self.JavaException as error:
                if self._nombre(error) in self.CLAVE_INVALIDA:
                    self.keystore.deleteEntry(self.ALIAS)
                elif self._nombre(error) not in self.CIFRADO_INVALIDO:
                    raise
            Logger.warning("Sesión: se descartó un token cifrado que Android no pudo recuperar")
            self.eliminar()
            return None

    def eliminar(self):
        with self.lock:
            if not self.preferencias.edit().remove(self.CLAVE_PREFERENCIA).commit():
                raise OSError("No se pudo eliminar la sesión cifrada.")
