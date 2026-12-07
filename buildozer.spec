[app]
title = ReservasUCT
package.name = reservasuct
package.domain = org.uct
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,db,sqlite,txt,ttf
version = 0.1

# IMPORTANTE: Agrega aquí las librerías de tu requirements.txt separadas por coma
requirements = python3,kivy,kivymd,requests,urllib3,certifi,charset-normalizer,idna

orientation = portrait
fullscreen = 0

# Permisos de Android (necesario si conectas a internet o base de datos remota)
android.permissions = INTERNET,ACCESS_NETWORK_STATE
android.api = 33
android.minapi = 21
android.archs = arm64-v8a

[buildozer]
log_level = 2
warn_on_root = 1
