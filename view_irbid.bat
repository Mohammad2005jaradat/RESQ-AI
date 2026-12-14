@echo off
setlocal
cd /d "%~dp0"
set "GZ_PARTITION=irbid_box"
set "GZ_IP=127.0.0.1"
set "QSG_RENDER_LOOP=basic"
set "QT_ENABLE_HIGHDPI_SCALING=1"
set "QT_SCALE_FACTOR_ROUNDING_POLICY=PassThrough"
pixi run --manifest-path "%USERPROFILE%\gz-ws\pixi.toml" python -u irbid_camera_keys.py
