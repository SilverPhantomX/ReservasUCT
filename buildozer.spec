[app]

title = ReservasUCT
package.name = reservasuct
package.domain = org.uct

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,db,sqlite,txt,ttf
source.exclude_dirs = .git,.github,.venv,venv,tests,bin

version = 0.1

requirements = python3,kivy==2.3.1,kivymd==2.0.0,pillow,materialyoucolor==3.0.3,materialshapes,pycairo,exceptiongroup,asyncgui,asynckivy,android,requests

orientation = portrait
fullscreen = 0

android.permissions = INTERNET,ACCESS_NETWORK_STATE
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.sdk_path = /usr/local/lib/android/sdk
android.skip_update = True

[buildozer]

log_level = 2
warn_on_root = 1