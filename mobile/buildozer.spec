[app]
title = Video Baixador
package.name = videobaixador
package.domain = org.videobaixador
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,txt
source.exclude_dirs = __pycache__, .buildozer, bin
version = 1.1.0
requirements = python3,kivy,certifi
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.build_tools = 35.0.0
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True
p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
