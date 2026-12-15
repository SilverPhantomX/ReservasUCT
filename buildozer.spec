[app]

# Informacion de la aplicacion
title = Turtly
package.name = reservasuct
package.domain = org.uct
version = 0.3

# Archivos del proyecto
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json,db,sqlite,txt,ttf,otf,webp,svg
source.exclude_dirs = .git,.github,.venv,venv,tests,bin,.buildozer,.vscode,__pycache__,build,dist,datos,android_build,artifacts
source.exclude_exts = md,pem,key,keystore,jks,p12,pfx,env,log,apk,zip,tmp
source.exclude_patterns = data/usuarios.json,data/sesion.json,data/reservas.json,data/analytics_events.json,data/catalogo_publico.json

# Dependencias
requirements = python3==3.14.2,hostpython3==3.14.2,kivy==2.3.2,kivymd==2.0.0,pillow,materialyoucolor==3.0.3,materialshapes==0.3,pycairo,exceptiongroup,asyncgui==0.6.3,asynckivy==0.6.4,android,pyjnius,requests==2.34.2,certifi,charset-normalizer,idna,urllib3,tzdata==2026.6

# Configuracion visual
orientation = all
fullscreen = 0
icon.filename = assets/logo.png

# Permisos
android.permissions = INTERNET,ACCESS_NETWORK_STATE

# Versiones de Android
android.api = 35
android.minapi = 26
android.ndk_api = 26
android.ndk = 28c

# Arquitectura
android.archs = arm64-v8a

# Configuracion SDK
android.accept_sdk_license = True
android.sdk_path = /home/runner/.android/sdk
android.skip_update = True

# Formato de compilacion
android.debug_artifact = apk

# Seguridad
android.allow_backup = False
android.add_resources = android_build/network_security.xml:xml/turtly_network.xml
android.extra_manifest_application_arguments = android_build/application_attributes.xml

p4a.bootstrap = sdl2
p4a.branch = v2026.05.09
p4a.commit = 58d21141f17c889bf8585f5665921d72028f8831
p4a.source_dir = .buildozer/p4a-turtly
p4a.hook = android_build/hook.py

[buildozer]

log_level = 2
warn_on_root = 1
