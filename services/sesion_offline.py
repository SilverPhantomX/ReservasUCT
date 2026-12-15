"""Acceso limitado, separado de la sesión que autoriza peticiones HTTP."""
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from threading import RLock

from requests.exceptions import ConnectionError, SSLError, Timeout

from services.api_client import APIClient
from services.archivo_privado import ArchivoPrivado
from services.logging_seguro import logger
from services.sesion import Sesion


PERFIL = {"id_usuario", "nombre", "correo", "fecha_registro", "activo"}
CAMPOS_PRIVADOS = {
    "codigo_acceso", "codigo", "token", "access_token", "refresh_token", "contrasena",
    "password", "observaciones", "motivo", "motivo_cancelacion", "telefono",
    "correo", "email", "usuario", "cliente", "mensaje", "cuerpo", "contenido", "imagen_url", "logo_url",
    "nombre_cliente", "nombre_usuario", "correo_cliente", "correo_usuario", "id_usuario", "id_cliente",
}
RUTAS_ADMIN = {
    "admin", "configuracion", "reservas/admin", "calendario/admin", "recursos",
    "servicios", "asociaciones", "horarios", "bloqueos", "imagenes/admin", "requisitos-publicacion",
}


def ahora():
    return datetime.now(timezone.utc)


def proyectar(valor):
    if isinstance(valor, list):
        return [proyectar(item) for item in valor[:250]]
    if isinstance(valor, dict):
        return {k: proyectar(v) for k, v in valor.items() if k.lower() not in CAMPOS_PRIVADOS}
    return valor[:400] if isinstance(valor, str) else valor


class ClienteObservado(APIClient):
    estado = "desconocida"

    def _enviar(self, metodo, endpoint, **kwargs):
        try:
            respuesta = super()._enviar(metodo, endpoint, **kwargs)
        except (ConnectionError, Timeout) as error:
            self.estado = "error_tls" if isinstance(error, SSLError) else (
                "servidor_inaccesible" if isinstance(error, Timeout) else "sin_enlace_api"
            )
            raise
        codigo = respuesta.status_code
        if codigo in (502, 503, 504):
            self.estado = "servidor_inaccesible"
        elif codigo == 401 or (codigo == 403 and endpoint in {"/auth/refresh", "/auth/perfil"}):
            self.estado = "sesion_rechazada"
        else:
            self.estado = "online"
        return respuesta


class SesionOffline(Sesion):
    def __init__(self, directorio, *, admin=False):
        super().__init__()
        self.api = ClienteObservado()
        self.admin = admin
        self.raiz = Path(directorio)
        self._almacen_lock = RLock()
        self._terminada = False
        self.marcador = ArchivoPrivado(self.raiz, "acceso_local.json", "sesion", self.acceso_archivos)
        self.modo_offline = False
        self.perfil_local = None
        self.identidad = None
        self.vence_local = None
        limite = 8 if admin else 72
        try:
            horas = int(os.environ.get("TURTLY_OFFLINE_HORAS", limite))
        except ValueError:
            horas = limite
        self.vigencia = timedelta(hours=max(1, min(horas, limite)))

    @property
    def sin_api(self):
        return self.api.estado in {"sin_enlace_api", "servidor_inaccesible"}

    def acceso_local(self):
        return self.modo_offline and self.vence_local is not None and ahora() <= self.vence_local

    def esta_activa(self):
        return not self._terminada and not self.modo_offline and not self.sin_api and super().esta_activa()

    def archivo_cuenta(self, nombre):
        if self.identidad is None:
            raise ValueError("No hay una cuenta local")
        cuenta = str(self.identidad)
        origen = sha256(self.api.base_url.encode()).hexdigest()[:20]
        return ArchivoPrivado(self.raiz / "cuentas" / origen / cuenta, nombre, f"{origen}/{cuenta}",
                              self.acceso_archivos)

    @contextmanager
    def acceso_archivos(self):
        with self._almacen_lock:
            if self._terminada:
                raise ValueError("El almacenamiento de la sesión está cerrado")
            yield

    def detener(self):
        with self._almacen_lock:
            self._terminada = True

    def _huella(self):
        return sha256(f"{self.api.base_url}\n{self.refresh_token}".encode()).hexdigest()

    def _validada(self):
        if self.modo_offline or not self.usuario or not self.refresh_token:
            return
        cuenta = self.usuario.get("id_usuario")
        if type(cuenta) is not int or cuenta <= 0:
            return
        perfil = {k: self.usuario[k] for k in PERFIL if k in self.usuario}
        if self.admin:
            perfil.pop("correo", None)
        self.identidad, self.perfil_local = cuenta, perfil
        try:
            self.marcador.actualizar(lambda _: {
                "cuenta": cuenta, "perfil": perfil, "fecha": ahora().isoformat(),
                "huella": self._huella(),
            })
        except ValueError:
            logger.warning("No se pudo renovar el acceso local protegido")

    def iniciar(self, correo, contrasena):
        with self._lock:
            errores = super().iniciar(correo, contrasena)
            if not errores:
                self.modo_offline = False
                self._validada()
            return errores

    def renovar(self):
        errores = super().renovar()
        if not errores:
            self._validada()
        return errores

    def restaurar(self):
        with self._lock:
            self.usuario = self.access_token = None
            errores = super().restaurar()
            if not errores:
                self.modo_offline = False
                self._validada()
                return []
            if self.sin_api and self.refresh_token:
                self._habilitar_copia()
            elif self.api.estado == "sesion_rechazada":
                self._descartar_sesion()
            return errores

    def _habilitar_copia(self):
        try:
            datos = self.marcador.leer()
            fecha = datetime.fromisoformat(datos.get("fecha", ""))
            cuenta, perfil = datos["cuenta"], datos["perfil"]
            if (not self.refresh_token or datos["huella"] != self._huella()
                    or type(cuenta) is not int or perfil.get("id_usuario") != cuenta
                    or not timedelta() <= ahora() - fecha <= self.vigencia):
                return False
            self.usuario = self.access_token = None
            self.identidad, self.perfil_local = cuenta, perfil
            self.vence_local = fecha + self.vigencia
            self.modo_offline = True
            return True
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return False

    def _descartar_sesion(self, revocar=False):
        try:
            cuenta = self.identidad
            if cuenta is None and self.refresh_token:
                anterior = self.marcador.leer()
                if anterior.get("huella") == self._huella():
                    self.identidad = anterior.get("cuenta")
            if type(self.identidad) is int:
                for nombre in ("consultas.json", "reservas_pendientes.json"):
                    archivo = self.archivo_cuenta(nombre).archivo
                    if archivo.ruta.exists():
                        from services.persistencia_local import bloquear_archivo
                        with bloquear_archivo(archivo.candado):
                            archivo.ruta.unlink(missing_ok=True)
            if self.marcador.archivo.ruta.exists():
                self.marcador.archivo.ruta.unlink(missing_ok=True)
        except (ValueError, OSError):
            logger.warning("No se pudo limpiar todo el almacenamiento protegido")
        finally:
            self.identidad = self.perfil_local = self.vence_local = None
            self.modo_offline = False
            super()._descartar_sesion(revocar)

    def get(self, endpoint, **kwargs):
        with self._lock:
            if self.acceso_local():
                from requests import Response
                salida = Response()
                salida.status_code = 200
                salida.encoding = "utf-8"
                valor = self.perfil_local if endpoint == "/auth/perfil" else next(
                    (c["datos"] for c in self.consultar_copias() if c["ruta"] == endpoint
                     and c["params"] == (kwargs.get("params") or {})), None,
                )
                if valor is None:
                    salida.status_code = 503
                    valor = {"detail": "No hay información guardada para esta sección."}
                salida._content = json.dumps(valor, ensure_ascii=False).encode()
                return salida
            respuesta = super().get(endpoint, **kwargs)
            if respuesta is not None and self.identidad is not None:
                if endpoint == "/auth/perfil" and respuesta.status_code == 200:
                    self._validada()
                self._registrar_consulta(endpoint, kwargs.get("params"), respuesta)
            return respuesta

    def patch(self, endpoint, datos=None, **kwargs):
        with self._lock:
            respuesta = super().patch(endpoint, datos=datos, **kwargs)
            cancelacion = re.fullmatch(r"/reservas/mis-reservas/([1-9][0-9]*)/cancelar", endpoint)
            if cancelacion and self.identidad is not None:
                from services.mis_reservas_service import detalle_cancelado

                reserva = detalle_cancelado(respuesta, int(cancelacion[1]))
                if reserva is not None:
                    self._guardar_cancelacion(reserva)
            return respuesta

    def _guardar_cancelacion(self, reserva):
        base = "/reservas/mis-reservas"
        identificador = reserva["id_reserva"]
        detalle = f"{base}/{identificador}"
        clave_detalle = json.dumps([detalle, {}], sort_keys=True)
        copia = proyectar(reserva)

        def actualizar(consultas):
            for clave, consulta in tuple(consultas.items()):
                if consulta["ruta"] == f"{base}/resumen":
                    del consultas[clave]
                elif consulta["ruta"] == base and isinstance(consulta["datos"], list):
                    params = consulta["params"]
                    admite = not params.get("solo_proximas") and params.get("estado") in (None, "Cancelada")
                    consulta["datos"] = [
                        fila if fila.get("id_reserva") != identificador else {**fila, **copia}
                        for fila in consulta["datos"]
                        if admite or fila.get("id_reserva") != identificador
                    ]
            consultas.pop(clave_detalle, None)
            consultas[clave_detalle] = {"ruta": detalle, "params": {}, "datos": copia, "fecha": ahora().isoformat()}
            while len(consultas) > 100:
                del consultas[next(iter(consultas))]
            return consultas

        try:
            self.archivo_cuenta("consultas.json").actualizar(actualizar)
        except (ValueError, OSError, TypeError, KeyError, AttributeError):
            logger.warning("No se pudo actualizar la copia privada de la reserva cancelada")

    def _registrar_consulta(self, endpoint, parametros, respuesta):
        sitio = re.fullmatch(r"/establecimientos/([1-9][0-9]*)/(.+)", endpoint)
        if self.admin:
            if endpoint not in {"/auth/mis-establecimientos", "/notificaciones", "/notificaciones/resumen"}:
                if not sitio or not any(sitio[2] == r or sitio[2].startswith(r + "/") for r in RUTAS_ADMIN):
                    return
        elif not endpoint.startswith("/reservas/mis-reservas"):
            return
        clave = json.dumps([endpoint, parametros or {}], sort_keys=True)
        try:
            if respuesta.status_code in (403, 404) and sitio:
                prefijo = f"/establecimientos/{sitio[1]}/"
                self.archivo_cuenta("consultas.json").actualizar(
                    lambda datos: {k: v for k, v in datos.items() if not v.get("ruta", "").startswith(prefijo)}
                )
            if respuesta.status_code == 200 and len(respuesta.content) <= 300_000:
                valor = proyectar(respuesta.json())
                nuevo = {"ruta": endpoint, "params": parametros or {}, "datos": valor, "fecha": ahora().isoformat()}
                def guardar(datos):
                    if self.admin and endpoint == "/auth/mis-establecimientos":
                        previo = datos.get(clave, {}).get("datos", [])
                        def roles(filas):
                            return {m["establecimiento"]["id_establecimiento"]: m.get("rol")
                                    for m in filas if m.get("activo", True)}
                        anterior, actual = roles(previo), roles(valor)
                        for k, registro in tuple(datos.items()):
                            est = re.match(r"/establecimientos/([0-9]+)/", registro.get("ruta", ""))
                            if est and anterior.get(int(est[1])) != actual.get(int(est[1])):
                                del datos[k]
                        if anterior.keys() - actual.keys():
                            for k, registro in tuple(datos.items()):
                                if registro.get("ruta", "").startswith("/notificaciones"):
                                    del datos[k]
                    datos.pop(clave, None)
                    datos[clave] = nuevo
                    while len(datos) > 100:
                        del datos[next(iter(datos))]
                    return datos
                self.archivo_cuenta("consultas.json").actualizar(guardar)
        except (ValueError, OSError, AttributeError, TypeError, KeyError):
            logger.warning("No se pudo actualizar la copia privada de una consulta")

    def consultar_copias(self):
        try:
            limite = ahora() - self.vigencia
            datos = self.archivo_cuenta("consultas.json").leer()
            return [r for r in reversed(list(datos.values())) if datetime.fromisoformat(r["fecha"]) >= limite]
        except (ValueError, OSError, TypeError, KeyError):
            return []
