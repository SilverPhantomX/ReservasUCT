"""Comprueba el contenido real del APK generado, incluidas sus dos cargas tar."""
from configparser import ConfigParser
from io import BytesIO
from json import loads
from pathlib import Path
import re
from subprocess import check_output
import sys
import tarfile
from zipfile import ZipFile


MODULOS_APP = {
    "org.uct.reservasuct": (
        "services/catalogo_service", "services/preparacion_offline", "services/solicitudes_offline",
        "services/mis_reservas_service", "views/formulario", "views/reserva_view", "views/solicitudes",
    ),
    "org.uct.turtlyadmin": (
        "services/lecturas_offline", "services/portadas_offline", "views/gestion", "views/reservas",
    ),
}
EXPERIMENTOS = {"org.uct.reservasuct": "boton_reserva", "org.uct.turtlyadmin": "titulo_resumen"}


def exigir(condicion, mensaje):
    if not condicion:
        raise SystemExit(mensaje)


def verificar_orientacion(manifiesto, configuracion):
    orientaciones = {
        "portrait": ("portrait", "0x0*1"),
        "all": ("unspecified", "0xffffffff"),
    }
    exigir(configuracion in orientaciones, f"Orientación sin verificación: {configuracion}")
    nombre, valor = orientaciones[configuracion]
    patron = rf'screenOrientation[^\n]*(?:Raw: "{nombre}"|{valor})[ \t]*$'
    exigir(re.search(patron, manifiesto, re.M), f"Se esperaba screenOrientation={nombre}.")


def verificar(apk, aapt):
    spec = ConfigParser()
    raiz = Path(__file__).resolve().parents[1]
    spec.read(raiz / "buildozer.spec", encoding="utf-8")
    app = spec["app"]
    paquete = f"{app['package.domain']}.{app['package.name']}"
    badging = check_output([aapt, "dump", "badging", str(apk)], text=True)
    for dato in (
        f"package: name='{paquete}'", f"versionName='{app['version']}'",
        f"application-label:'{app['title']}'",
        f"sdkVersion:'{app['android.minapi']}'", f"targetSdkVersion:'{app['android.api']}'",
        "native-code: 'arm64-v8a'", "application-debuggable",
    ):
        exigir(dato in badging, f"No se encontró en el APK: {dato}")
    if "android.numeric_version" in app:
        exigir(f"versionCode='{app['android.numeric_version']}'" in badging, "Código de versión inesperado")
    permisos = set(re.findall(r"uses-permission: name='([^']+)'", badging))
    esperados = {"android.permission." + p for p in app["android.permissions"].split(",")}
    exigir(permisos == esperados, f"Permisos inesperados: {permisos ^ esperados}")
    manifiesto = check_output([aapt, "dump", "xmltree", str(apk), "AndroidManifest.xml"], text=True)
    exigir(re.search(r"allowBackup.*0x0\s*$", manifiesto, re.M), "Se esperaba allowBackup=false")
    exigir("networkSecurityConfig" in manifiesto, "Falta la política de red Android.")
    verificar_orientacion(manifiesto, app["orientation"])

    with ZipFile(apk) as archivo:
        iconos = set(re.findall(r"^application-icon-\d+:'([^']+)'", badging, re.M))
        logo = (raiz / app["icon.filename"]).read_bytes()
        exigir(logo[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(logo[16:20], "big") == 512
               and int.from_bytes(logo[20:24], "big") == 512 and logo[25] == 6,
               "El logo debe ser un PNG RGBA de 512 × 512")
        exigir(bool(iconos) and all(archivo.read(icono) == logo for icono in iconos),
               "El icono del lanzador no coincide con el logo oficial.")
        lib = "lib/arm64-v8a/"
        for ruta in ("libpython3.14.so", "libpybundle.so", "libSDL2.so"):
            exigir(lib + ruta in archivo.namelist(), f"Falta {ruta}")
        with archivo.open(lib + "libpybundle.so") as carga, tarfile.open(fileobj=carga, mode="r|*") as paquete_python:
            modulos = set()
            biblioteca = set()
            for miembro in paquete_python:
                modulos.add(miembro.name)
                if miembro.name.endswith("stdlib.zip"):
                    with ZipFile(BytesIO(paquete_python.extractfile(miembro).read())) as stdlib:
                        biblioteca = set(stdlib.namelist())
        exigir("encodings/__init__.pyc" in biblioteca or "encodings/__init__.py" in biblioteca,
               "La biblioteca estándar carece de encodings.")
        for zona in ("America/Santiago", "America/New_York", "Europe/Madrid", "UTC"):
            exigir(any(ruta.endswith(f"tzdata/zoneinfo/{zona}") for ruta in modulos), f"Falta tzdata para {zona}")
        for dependencia in ("jnius", "android", "kivy", "kivymd", "cairo", "materialyoucolor", "requests"):
            exigir(any(f"site-packages/{dependencia}/" in ruta for ruta in modulos), f"Falta {dependencia}")
        exigir(any(ruta.endswith("/data/fonts/Roboto-Regular.ttf") for ruta in modulos), "Falta la fuente de Kivy.")
        with archivo.open("assets/private.tar") as carga, tarfile.open(fileobj=carga, mode="r|*") as recursos:
            nombres = set()
            configuracion = None
            for miembro in recursos:
                nombre = miembro.name.removeprefix("./")
                nombres.add(nombre)
                if nombre == "data/remote_config.json":
                    configuracion = loads(recursos.extractfile(miembro).read())
        for ruta in ("assets/logo.png", "assets/logo_blanco.png"):
            exigir(ruta in nombres, f"Falta {ruta}")
        exigir(isinstance(configuracion, dict) and EXPERIMENTOS[paquete] in configuracion,
               "Falta la configuración inicial del experimento.")
        comunes = (
            "main", "services/analytics_service", "services/archivo_privado", "services/almacenamiento_android",
            "services/logging_seguro", "services/remote_config", "services/sesion_offline",
            "views/area_android", "views/compatibilidad_android", "views/componentes",
            "views/calendario", "views/detalle_reserva", "views/portada", "config/api_config",
        )
        for modulo in comunes + MODULOS_APP[paquete]:
            exigir(bool({f"{modulo}.py", f"{modulo}.pyc"} & nombres), f"Falta {modulo}")
        for ruta in nombres:
            partes = Path(ruta).parts
            exigir(not set(partes) & {".env", ".git", ".github", "tests", ".venv", "android_build"}
                   and not ruta.endswith((".pem", ".key", ".jks", ".keystore", ".p12", ".pfx")),
                   f"El APK contiene un archivo excluido: {ruta}")
            exigir(not ruta.startswith("data/") or ruta == "data/remote_config.json",
                   f"El APK contiene datos locales: {ruta}")
            exigir(not set(partes) & {"cuentas", "logs", "establecimientos_guardados", "exportaciones",
                                     "analytics_events.json", "acceso_local.json", "consultas.json",
                                     "reservas_pendientes.json", "preferencias.json", "catalogo_publico.json",
                                     "disponibilidad_publica.json"}, f"El APK contiene datos locales: {ruta}")
    for linea in badging.splitlines():
        if linea.startswith(("package:", "application-label:", "application-icon-")):
            print(linea)
    print("APK verificado: identidad, logo, permisos, ARM64, Python, fuentes y módulos de la aplicación.")


if __name__ == "__main__":
    verificar(Path(sys.argv[1]), sys.argv[2])
