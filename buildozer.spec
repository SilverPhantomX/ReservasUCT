[app]

# Informacion de la aplicacion
title = Turtly
package.name = reservasuct
package.domain = org.uct
version = 0.3

# Archivos del proyecto
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json,db,sqlite,txt,ttf,otf,webp,svg
source.exclude_dirs = .git,.github,.venv,venv,tests,bin,.buildozer,.vscode,__pycache__,build,dist

# Dependencias
requirements = python3==3.14.2,hostpython3==3.14.2,kivy==2.3.2,kivymd==2.0.0,pillow,materialyoucolor==3.0.3,materialshapes,pycairo,exceptiongroup,asyncgui==0.6.3,asynckivy==0.6.4,android,requests

# Configuracion visual
orientation = portrait
fullscreen = 0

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

[buildozer]

log_level = 2
warn_on_root = 1
