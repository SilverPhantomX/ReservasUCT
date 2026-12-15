"""Preparación progresiva del catálogo visitado para los próximos 30 días."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Lock, Thread
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from services.catalogo_local import CatalogoLocal, REGLAS, fecha_guardada
from services.logging_seguro import logger
from services.persistencia_local import ArchivoJSON
from services.reserva_service import obtener_disponibilidad
from services.establecimiento_service import obtener_recursos_establecimiento

HORIZONTE = 30
FRESCURA = timedelta(hours=12)
VIGENCIA = timedelta(days=7)
MAX_SITIOS = 30
MAX_SERVICIOS = 30
PAUSA = 1.0
BACKOFF = timedelta(minutes=5)
MAX_FALLOS_CONSECUTIVOS = 3
ZONA_NO_DISPONIBLE = "No se pudo cargar la zona horaria para preparar el modo offline"


def ahora():
    return datetime.now(timezone.utc)


def vigente(registro, plazo=VIGENCIA):
    fecha = fecha_guardada(registro.get("fecha")) if isinstance(registro, dict) else None
    return bool(fecha and timedelta() <= ahora() - fecha < plazo)


def seleccionar_disponibilidad(datos, cantidad, recurso):
    if not isinstance(datos, dict) or not isinstance(datos.get("horarios"), list):
        return None
    modo = datos.get("modo_asignacion")
    if modo not in {"manual", "automatica"} or type(cantidad) is not int or cantidad <= 0:
        return None
    if modo == "automatica":
        return datos if recurso is None and cantidad == datos.get("cantidad_personas") else None
    base = datos.get("cantidad_personas")
    if type(base) is not int or cantidad < base:
        return None
    horarios = []
    for hora in datos.get("horarios", []):
        if not isinstance(hora, dict) or not isinstance(hora.get("recursos"), list):
            return None
        candidatos = [r for r in hora["recursos"] if isinstance(r, dict) and
                      type(r.get("capacidad")) is int and r["capacidad"] >= cantidad
                      and (recurso is None or r.get("id_recurso") == recurso)]
        if candidatos:
            horarios.append(dict(hora, recursos=candidatos, cantidad_recursos_disponibles=len(candidatos)))
    return dict(datos, cantidad_personas=cantidad, horarios=horarios)


class Preparador:
    def __init__(self, directorio, proyectar, recuperar_ficha):
        self.raiz = Path(directorio) / "establecimientos_guardados"
        self.proyectar = proyectar
        self.recuperar_ficha = recuperar_ficha
        self.lock = Lock()
        self.escritura = Lock()
        self.parar = Event()
        self.pendientes = {}
        self.demoras = {}
        self.zonas_no_disponibles = set()
        self.actual = None
        self.hilo = None
        self.pendientes_recuperados = False

    def archivo(self, sitio):
        if type(sitio) is not int or sitio <= 0:
            raise ValueError("Establecimiento inválido")
        return ArchivoJSON(self.raiz, f"establecimiento_{sitio}.json")

    def leer(self, sitio):
        valor = self.archivo(sitio).leer({})
        if (not isinstance(valor, dict) or not isinstance(valor.get("servicios"), list)
                or any(not isinstance(valor.get(k), dict) for k in ("firma", "recursos", "dias"))):
            return {}
        valor["dias"] = {dia: v for dia, v in valor["dias"].items() if isinstance(v, dict)}
        return valor

    def detener(self):
        self.parar.set()
        with self.escritura:
            pass

    def programar(self, ficha):
        sitio = ficha.establecimiento["id_establecimiento"]
        if not ficha.servicios or ficha.actualizado_en:
            return
        with self.lock:
            if sitio != self.actual:
                self.pendientes[sitio] = ficha
        self.reanudar()

    def reanudar(self):
        with self.lock:
            if self.parar.is_set() or (self.hilo and self.hilo.is_alive()):
                return
            if self.pendientes_recuperados and not self.pendientes:
                return
            self.hilo = Thread(target=self._trabajar, name="catalogo-offline", daemon=True)
            self.hilo.start()

    def recuperar_descargas(self):
        sitios = []
        for ruta in self.raiz.glob("establecimiento_*.json"):
            codigo = ruta.stem.removeprefix("establecimiento_")
            if not codigo.isascii() or not codigo.isdecimal() or int(codigo) <= 0:
                continue
            sitio = int(codigo)
            plan = self.leer(sitio)
            if plan.get("pendiente") is True or (
                plan and "pendiente" not in plan and not plan.get("limitado") and self.estado(sitio) == "Descarga parcial"
            ):
                sitios.append(sitio)
        with self.lock:
            for sitio in sitios:
                self.pendientes.setdefault(sitio, None)
            self.pendientes_recuperados = True

    def _trabajar(self):
        if not self.pendientes_recuperados:
            self.recuperar_descargas()
        while not self.parar.is_set():
            with self.lock:
                elegible = next((s for s in self.pendientes if self.demoras.get(s, ahora()) <= ahora()), None)
                if elegible is None:
                    self.hilo = None
                    return
                pendiente = self.pendientes.pop(elegible)
                self.actual = elegible
            try:
                ficha = pendiente if pendiente is not None else self.recuperar_ficha(elegible)
                completo = ficha is not None and ficha.actualizado_en is None and self.preparar(ficha)
            except (ValueError, OSError, TypeError, KeyError, AttributeError):
                completo = False
            with self.lock:
                self.actual = None
                if not completo and elegible not in self.pendientes:
                    self.pendientes[elegible] = pendiente
                    self.demoras[elegible] = ahora() + BACKOFF

    def invalidar_dias(self, sitio, dias):
        if not self.archivo(sitio).ruta.exists():
            return

        def quitar(plan):
            plan["dias"] = {dia: datos for dia, datos in plan.get("dias", {}).items() if dia not in dias}
            plan["revision_disponibilidad"] = plan.get("revision_disponibilidad", 0) + 1
            plan["pendiente"] = True
            return plan

        if self.guardar(sitio, quitar):
            with self.lock:
                self.pendientes.setdefault(sitio, None)
                self.demoras.pop(sitio, None)
            self.reanudar()

    def guardar(self, sitio, transformar):
        with self.escritura:
            return not self.parar.is_set() and self.archivo(sitio).actualizar({}, transformar)

    @staticmethod
    def plan(ficha):
        zona = ZoneInfo(ficha.establecimiento.get("zona_horaria"))
        hoy = ahora().astimezone(zona).date()
        maximo = ficha.reglas.get("anticipacion_maxima_dias", HORIZONTE)
        limite = min(HORIZONTE, max(0, maximo)) if type(maximo) is int else HORIZONTE
        return hoy, hoy + timedelta(days=limite)

    def preparar(self, ficha):
        sitio = ficha.establecimiento["id_establecimiento"]
        try:
            hoy, fin = self.plan(ficha)
        except (ZoneInfoNotFoundError, TypeError, ValueError):
            with self.lock:
                registrar = sitio not in self.zonas_no_disponibles
                self.zonas_no_disponibles.add(sitio)
            if registrar:
                logger.warning("No se pudo cargar la zona IANA para preparar la disponibilidad local")
            return False
        with self.lock:
            self.zonas_no_disponibles.discard(sitio)
        anterior = self.leer(sitio)
        revision = anterior.get("revision_disponibilidad", 0)
        if not anterior and self.raiz.exists() and sum(1 for _ in self.raiz.glob("establecimiento_*.json")) >= MAX_SITIOS:
            return True
        servicios = [v for s in ficha.servicios[:MAX_SERVICIOS]
                     if type((v := s.get("id_servicio"))) is int and v > 0]
        modo = ficha.reglas.get("modo_asignacion")
        if not servicios or modo not in {"manual", "automatica"}:
            return True
        desde, hasta = hoy.isoformat(), fin.isoformat()
        activos = set(map(str, servicios))
        reglas = {k: v for k, v in ficha.reglas.items() if k in REGLAS and type(v) in (bool, int, str)}
        firma = {str(s["id_servicio"]): [s.get("duracion_minutos"), s.get("precio"),
                                       ficha.establecimiento["zona_horaria"], reglas] for s in ficha.servicios
                 if s.get("id_servicio") in servicios}
        anterior_firma = anterior.get("firma", {})
        compatibles = {s for s in activos if anterior_firma.get(s) == firma.get(s)}
        dias = {d: {s: v for s, v in lista.items() if s in compatibles}
                for d, lista in anterior.get("dias", {}).items() if desde <= d <= hasta and isinstance(lista, dict)}
        recursos = {s: v for s, v in anterior.get("recursos", {}).items() if s in compatibles}
        publica = CatalogoLocal.normalizar_detalle({
            "fecha": ahora().isoformat(timespec="seconds"), "establecimiento": ficha.establecimiento,
            "servicios": ficha.servicios, "reglas": reglas, "imagenes": ficha.imagenes,
        })
        plan = {"desde": desde, "hasta": hasta, "servicios": servicios, "firma": firma,
                "modo": modo, "recursos": recursos, "dias": dias, "ficha": publica,
                "limitado": len(ficha.servicios) > len(servicios), "pendiente": True,
                "revision_disponibilidad": revision}

        def guardar_plan():
            coincide = True
            def reemplazar(previo):
                nonlocal coincide
                coincide = previo.get("revision_disponibilidad", 0) == revision
                return plan if coincide else previo
            return self.guardar(sitio, reemplazar) and coincide

        if not guardar_plan():
            return False

        completo = True
        fallos = 0

        def continuar_descarga(registros, clave, consultar, es_valido):
            nonlocal completo, fallos
            if self.parar.is_set():
                return False
            if vigente(registros.get(clave), FRESCURA):
                return True
            errores, datos = consultar()
            if errores or not es_valido(datos):
                completo = False
                fallos += 1
            else:
                fallos = 0
                registros[clave] = {"fecha": ahora().isoformat(timespec="seconds"), "datos": self.proyectar(datos)}
                if not guardar_plan():
                    return False
            return fallos < MAX_FALLOS_CONSECUTIVOS and not self.parar.wait(PAUSA)

        def disponibilidad_valida(datos):
            return (isinstance(datos, dict) and datos.get("modo_asignacion") == modo
                    and seleccionar_disponibilidad(datos, 1, None) is not None)

        for servicio in servicios if modo == "manual" else ():
            if not continuar_descarga(recursos, str(servicio),
                                      lambda: obtener_recursos_establecimiento(sitio, servicio, 1),
                                      lambda datos: isinstance(datos, list)):
                return False

        for n in range((fin - hoy).days + 1):
            dia = (hoy + timedelta(days=n)).isoformat()
            por_servicio = dias.setdefault(dia, {})
            for servicio in servicios:
                if not continuar_descarga(por_servicio, str(servicio),
                                          lambda: obtener_disponibilidad(sitio, servicio, dia, 1),
                                          disponibilidad_valida):
                    return False
        if not completo:
            return False
        plan["pendiente"] = False
        return guardar_plan()

    def estado(self, sitio):
        with self.lock:
            if sitio in self.zonas_no_disponibles:
                return ZONA_NO_DISPONIBLE
            preparando = self.actual == sitio
        incompleto = "Preparando para usar sin conexión…" if preparando else "Descarga parcial"
        plan = self.leer(sitio)
        servicios = plan.get("servicios", [])
        dias = plan.get("dias", {})
        if not servicios:
            return "Preparando para usar sin conexión…" if preparando else ""
        desde, hasta = plan.get("desde", ""), plan.get("hasta", "")
        try:
            primero, ultimo = date.fromisoformat(desde), date.fromisoformat(hasta)
        except (ValueError, TypeError):
            return incompleto
        intervalo = (ultimo - primero).days
        if not 0 <= intervalo <= HORIZONTE or plan.get("limitado"):
            return incompleto
        claves = [(primero + timedelta(days=n)).isoformat() for n in range(intervalo + 1)]
        muestras = [dias.get(dia, {}).get(str(servicio)) for dia in claves for servicio in servicios]
        if any(muestra is None for muestra in muestras):
            return incompleto
        if not all(vigente(m) for m in muestras):
            return "Preparando para usar sin conexión…" if preparando else "Disponibilidad desactualizada"
        if plan.get("modo") == "manual" and not all(vigente(plan.get("recursos", {}).get(str(s))) for s in servicios):
            return incompleto
        return "Listo para usar offline"

    def datos(self, sitio, servicio, *, dia=None, cantidad=1, recurso=None, plan=None):
        if plan is None:
            plan = self.leer(sitio)
        clave = str(servicio)
        if dia is None:
            copia = plan.get("recursos", {}).get(clave)
            if vigente(copia) and isinstance(copia.get("datos"), list):
                return [r for r in copia["datos"] if isinstance(r, dict)
                        and type(r.get("capacidad")) is int and r["capacidad"] >= cantidad]
            return None
        copia = plan.get("dias", {}).get(dia, {}).get(clave)
        if not vigente(copia):
            return None
        datos = seleccionar_disponibilidad(copia.get("datos"), cantidad, recurso)
        return dict(datos, consultado_en=copia["fecha"]) if datos is not None else None
