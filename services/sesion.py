import requests

from services.api_client import APIClient
from threading import RLock
from services.almacenamiento_seguro import (
    ErrorAlmacenamiento,
    guardar_token,
    recuperar_token,
    eliminar_token
)


class Sesion:

    def __init__(self):
        self.api = APIClient()
        self.usuario = None
        self.access_token = None
        self.refresh_token = None
        self._lock = RLock()

    def iniciar(self, correo, contrasena):

        try:
            respuesta = self.api.post(
                "/auth/login",
                datos={
                    "correo": correo,
                    "contrasena": contrasena
                }
            )

            if respuesta.status_code == 401:
                return ["Correo o contraseña incorrectos."]

            if respuesta.status_code == 422:
                return ["Los datos ingresados no son válidos."]

            if respuesta.status_code == 429:
                return ["Demasiados intentos. Intenta más tarde."]

            if respuesta.status_code != 200:
                return ["No se pudo iniciar sesión."]

            datos = respuesta.json()

            perfil = self.api.get(
                "/auth/perfil",
                headers={
                    "Authorization": f"Bearer {datos['access_token']}"
                }
            )

            if perfil.status_code != 200:
                return ["No se pudo obtener el perfil."]

            self.usuario = perfil.json()
            self.access_token = datos["access_token"]
            self.refresh_token = datos["refresh_token"]
            guardar_token(self.refresh_token)

            return []

        except ErrorAlmacenamiento:
            self._descartar_sesion(revocar=True)
            return ["No se pudo guardar la sesión de forma segura."]

        except requests.exceptions.Timeout:
            return ["El servidor tardó demasiado en responder."]

        except requests.exceptions.RequestException:
            return ["No se pudo conectar con el servidor."]

    def esta_activa(self):
        return self.usuario is not None and self.access_token is not None
    
    def registrar(self, nombre, correo, contrasena):

        try:
            respuesta = self.api.post(
                "/auth/registro",
                datos={
                    "nombre": nombre,
                    "correo": correo,
                    "contrasena": contrasena
                }
            )

            if respuesta.status_code == 201:
                return []

            if respuesta.status_code == 409:
                return ["El correo ya está registrado."]

            if respuesta.status_code == 422:
                return ["Los datos ingresados no son válidos."]

            if respuesta.status_code == 429:
                return ["Demasiados intentos. Intenta más tarde."]

            return ["No se pudo registrar el usuario."]

        except requests.exceptions.Timeout:
            return ["El servidor tardó demasiado en responder."]

        except requests.exceptions.RequestException:
            return ["No se pudo conectar con el servidor."]
        
    def cerrar(self):

        # self.post renueva el token si expiró. Aunque el servidor falle,
        # la sesión se cierra igual en el dispositivo para no dejar al usuario atrapado.
        try:
            self.post("/auth/logout")
        except requests.exceptions.RequestException:
            pass

        self._descartar_sesion()
        return []

    def _descartar_sesion(self, revocar=False):
        try:
            if revocar and self.access_token:
                self.api.post("/auth/logout", headers={"Authorization": f"Bearer {self.access_token}"})
        except requests.exceptions.RequestException:
            pass
        finally:
            self.usuario = self.access_token = self.refresh_token = None
            try:
                eliminar_token()
            except ErrorAlmacenamiento:
                pass
    
    def renovar(self):

        if not self.refresh_token:
            return ["No existe una sesión para renovar."]

        try:
            respuesta = self.api.post(
                "/auth/refresh",
                datos={
                    "refresh_token": self.refresh_token
                }
            )

            if respuesta.status_code == 401:
                self._descartar_sesion()

                return ["La sesión ha expirado."]

            if respuesta.status_code == 429:
                return ["Demasiados intentos. Intenta más tarde."]

            if respuesta.status_code != 200:
                return ["No se pudo renovar la sesión."]

            datos = respuesta.json()

            self.access_token = datos["access_token"]
            self.refresh_token = datos["refresh_token"]
            guardar_token(self.refresh_token)

            return []

        except ErrorAlmacenamiento:
            self._descartar_sesion(revocar=True)
            return ["No se pudo guardar la sesión de forma segura."]

        except requests.exceptions.Timeout:
            return ["El servidor tardó demasiado en responder."]

        except requests.exceptions.RequestException:
            return ["No se pudo conectar con el servidor."]
        
    def solicitud_autenticada(self, metodo, endpoint, **kwargs):

        with self._lock:

            if not self.esta_activa():
                return None

            headers = kwargs.pop("headers", {})
            headers["Authorization"] = f"Bearer {self.access_token}"

            respuesta = metodo(
                endpoint,
                headers=headers,
                **kwargs
            )

            if respuesta.status_code == 401:

                errores = self.renovar()

                if errores:
                    return respuesta

                headers["Authorization"] = f"Bearer {self.access_token}"

                respuesta = metodo(
                    endpoint,
                    headers=headers,
                    **kwargs
                )

            return respuesta
        
    def get(self, endpoint, **kwargs):
        return self.solicitud_autenticada(
            self.api.get,
            endpoint,
            **kwargs
        )

    def post(self, endpoint, datos=None, **kwargs):
        return self.solicitud_autenticada(
            self.api.post,
            endpoint,
            datos=datos,
            **kwargs
        )

    def patch(self, endpoint, datos=None, **kwargs):
        return self.solicitud_autenticada(self.api.patch, endpoint, datos=datos, **kwargs)
        
    def restaurar(self):

        with self._lock:

            try:
                token = recuperar_token()
            except ErrorAlmacenamiento:
                return ["No se pudo recuperar la sesión guardada."]

            if not token:
                return ["No existe una sesión guardada."]

            self.refresh_token = token

            errores = self.renovar()

            if errores:
                return errores

            try:
                respuesta = self.api.get(
                    "/auth/perfil",
                    headers={
                        "Authorization": f"Bearer {self.access_token}"
                    }
                )

                if respuesta.status_code != 200:
                    return ["No se pudo recuperar el perfil."]

                self.usuario = respuesta.json()

                return []

            except requests.exceptions.RequestException:
                return ["No se pudo conectar con el servidor."]
            
            
