"""Outbox persistente de reservas. Un POST ambiguo nunca se vuelve a enviar."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from requests.exceptions import RequestException

from services.persistencia_local import bloquear_archivo
from services.sesion_offline import ahora


EDITABLES = {"pendiente", "conflicto", "error_permanente"}
ACTIVAS = EDITABLES | {"sincronizando", "resultado_incierto"}
CAMPOS = {"id_servicio", "id_recurso", "fecha_inicio", "cantidad_personas", "motivo", "observaciones"}


def inicio_utc(valor):
    marca = datetime.fromisoformat(valor)
    if marca.utcoffset() is None:
        raise ValueError("El horario guardado carece de zona.")
    return marca.astimezone(timezone.utc)


class Solicitudes:
    def __init__(self, sesion, notificar=None):
        self.sesion = sesion
        self.notificar = notificar or (lambda _: None)

    def _archivo(self):
        return self.sesion.archivo_cuenta("reservas_pendientes.json")

    def listar(self):
        return list(self._archivo().leer().values()) if self.sesion.identidad else []

    def pendientes(self):
        instante = ahora()
        return any(
            fila["estado"] == "sincronizando" or (
                fila["estado"] == "pendiente" and (
                    not fila.get("reintentar") or datetime.fromisoformat(fila["reintentar"]) <= instante
                )
            )
            for fila in self.listar()
        )

    def guardar(self, establecimiento, datos, resumen, *, local=None, cuenta_esperada=None, ficha=None):
        with self.sesion._lock:
            if cuenta_esperada is not None and self.sesion.identidad != cuenta_esperada:
                raise ValueError("Cambió la cuenta de la solicitud.")
            return self._guardar(establecimiento, datos, resumen, local, ficha)

    def _guardar(self, establecimiento, datos, resumen, local, ficha):
        cuenta = self.sesion.identidad
        if cuenta is None or not (self.sesion.esta_activa() or self.sesion.acceso_local()):
            raise ValueError("Necesitas una sesión local vigente.")
        if (type(establecimiento) is not int or establecimiento <= 0
                or any(type(datos.get(k)) is not int or datos[k] <= 0 for k in ("id_servicio", "cantidad_personas"))
                or ("id_recurso" in datos and (type(datos["id_recurso"]) is not int or datos["id_recurso"] <= 0))
                or inicio_utc(datos.get("fecha_inicio", "")) <= ahora()
                or any(len(datos.get(k) or "") > n for k, n in (("motivo", 1000), ("observaciones", 2000)))):
            raise ValueError("Revisa el servicio, la cantidad y el horario de la solicitud.")
        datos = {k: v for k, v in datos.items() if k in CAMPOS and v is not None}
        datos["fecha_inicio"] = inicio_utc(datos["fecha_inicio"]).isoformat()
        clave = local or str(uuid4())
        hoy = ahora().isoformat()
        def cambiar(filas):
            previo = filas.get(clave)
            if local and (not previo or previo["estado"] not in EDITABLES):
                raise ValueError("Esta solicitud ya no admite edición.")
            for uid, otra in filas.items():
                if (uid != clave and otra["estado"] in ACTIVAS | {"sincronizada"}
                        and otra["establecimiento"] == establecimiento
                        and all(otra["datos"].get(k) == datos.get(k) for k in ("id_servicio", "id_recurso", "fecha_inicio"))):
                    raise ValueError("Ya hay una solicitud para ese horario.")
            if len(filas) >= 150 and not previo:
                anteriores = [k for k, f in filas.items() if f["estado"] == "sincronizada"]
                if not anteriores:
                    raise ValueError("Alcanzaste el límite de solicitudes locales.")
                del filas[anteriores[0]]
            filas[clave] = {
                "id": clave, "cuenta": cuenta, "establecimiento": establecimiento,
                "datos": datos, "resumen": resumen, "estado": "pendiente",
                "creada": previo["creada"] if previo else hoy, "intentos": 0,
            }
            if ficha or previo and previo.get("ficha"):
                filas[clave]["ficha"] = ficha or previo["ficha"]
            return filas
        self._archivo().actualizar(cambiar)
        return clave

    def eliminar(self, clave):
        def quitar(filas):
            if clave not in filas or filas[clave]["estado"] not in EDITABLES:
                raise ValueError("Esta solicitud ya no se puede eliminar.")
            del filas[clave]
            return filas
        self._archivo().actualizar(quitar)

    def sincronizar(self):
        sesion = self.sesion
        with sesion._lock:
            if not sesion.esta_activa() or not sesion.identidad:
                return 0
            archivo = self._archivo()
            archivo.archivo.ruta.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with bloquear_archivo(archivo.archivo.ruta.with_suffix(".sync.lock")):
                return self._enviar(archivo, sesion.identidad)

    def _enviar(self, archivo, cuenta):
        cambios = 0
        for fila in archivo.leer().values():
            if fila["cuenta"] != cuenta:
                continue
            clave = fila["id"]
            def aplicar(esperada=None, **campos):
                actualizada = False
                def cambiar(filas):
                    nonlocal actualizada
                    if clave in filas and (esperada is None or filas[clave] == esperada):
                        filas[clave].update(campos)
                        actualizada = True
                    return filas
                archivo.actualizar(cambiar)
                return actualizada
            if fila["estado"] == "sincronizando":
                aplicar(estado="resultado_incierto", error="La aplicación se cerró durante el envío. Revisa Mis reservas.")
                self.notificar("sincronizacion_fallida")
                cambios += 1
                continue
            if fila["estado"] != "pendiente" or (fila.get("reintentar") and datetime.fromisoformat(fila["reintentar"]) > ahora()):
                continue
            if inicio_utc(fila["datos"]["fecha_inicio"]) <= ahora():
                if aplicar(esperada=fila, estado="conflicto", error="El horario solicitado ya pasó."):
                    cambios += 1
                    self.notificar("conflicto_sincronizacion")
                continue
            intento = fila["intentos"] + 1
            if not aplicar(esperada=fila, estado="sincronizando", intentos=intento,
                           ultimo_intento=ahora().isoformat(), error=None):
                continue
            self.notificar("sincronizacion_iniciada")
            try:
                respuesta = self.sesion.post(
                    f"/establecimientos/{fila['establecimiento']}/reservas", datos=fila["datos"],
                )
                if self.sesion.identidad != cuenta:
                    return cambios
                codigo = respuesta.status_code if respuesta is not None else 401
                if codigo == 201:
                    remoto = respuesta.json().get("id_reserva")
                    if type(remoto) is not int or remoto <= 0:
                        raise ValueError("Respuesta sin identificador")
                    aplicar(estado="sincronizada", id_remoto=remoto, error=None)
                    self.notificar("sincronizacion_exitosa")
                elif codigo in (401, 429):
                    espera = timedelta(seconds=min(1800, 30 * 2 ** min(intento, 6)))
                    aplicar(estado="pendiente", reintentar=(ahora() + espera).isoformat(),
                            error="Sesión o servicio temporalmente indisponible.")
                    self.notificar("sincronizacion_fallida")
                    break
                elif codigo in (400, 403, 404, 409, 410, 422):
                    mensajes = {
                        403: "El servidor no permite esta solicitud.", 404: "El establecimiento, servicio o recurso ya no está disponible.",
                        409: "El horario o recurso ya no está disponible.", 410: "La oferta ya no está disponible.",
                        400: "La solicitud no cumple las reglas actuales.", 422: "Revisa los datos y las reglas actuales.",
                    }
                    aplicar(estado="conflicto", error=mensajes[codigo])
                    self.notificar("conflicto_sincronizacion")
                elif 400 <= codigo < 500:
                    aplicar(estado="error_permanente", error="El servidor rechazó la solicitud.")
                    self.notificar("sincronizacion_fallida")
                else:
                    raise ValueError("El resultado no es verificable")
            except (RequestException, ValueError, AttributeError):
                if self.sesion.identidad == cuenta:
                    aplicar(estado="resultado_incierto", error="No se pudo verificar el envío. Revisa Mis reservas antes de volver a solicitar.")
                    self.notificar("sincronizacion_fallida")
            cambios += 1
        return cambios

    def buscar_coincidencias(self, solicitud):
        with self.sesion._lock:
            if not self.sesion.esta_activa() or self.sesion.identidad != solicitud["cuenta"]:
                raise ValueError("Conéctate con la cuenta propietaria para revisar el resultado.")
            respuesta = self.sesion.get("/reservas/mis-reservas")
            if respuesta is None or respuesta.status_code != 200:
                raise ValueError("No se pudo consultar el listado de reservas.")
            datos = respuesta.json()
            pedido = solicitud["datos"]
            return [r["id_reserva"] for r in datos if isinstance(r, dict)
                    and r.get("id_establecimiento") == solicitud["establecimiento"]
                    and r.get("id_servicio") == pedido["id_servicio"]
                    and (pedido.get("id_recurso") is None or pedido["id_recurso"] == r.get("id_recurso"))
                    and r.get("fecha_inicio") and inicio_utc(r["fecha_inicio"]) == inicio_utc(pedido["fecha_inicio"])]
