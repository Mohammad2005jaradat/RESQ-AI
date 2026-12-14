@echo off
setlocal
cd /d "%~dp0"
set "GZ_IP=127.0.0.1"
set "GZ_PARTITION=irbid_box"
set "SIM_MANIFEST=%USERPROFILE%\gz-ws\pixi.toml"
if not defined IRBID_WORLD set "IRBID_WORLD=irbid_city.sdf"
if "%~1"=="server" goto server
if "%~1"=="traffic" goto traffic
if not exist boxed_irbid\irbid_city.sdf (
    pixi run python boxed_world.py
    if errorlevel 1 exit /b 1
)
start "Irbid Box Server" cmd /c pixi run --manifest-path "%SIM_MANIFEST%" cmd /d /c run_boxed_irbid.bat server
timeout /t 5 /nobreak >nul
set "QT_ENABLE_HIGHDPI_SCALING=1"
set "QT_SCALE_FACTOR_ROUNDING_POLICY=PassThrough"
set "QSG_RENDER_LOOP=basic"
start "Irbid Box GUI" cmd /c pixi run --manifest-path "%SIM_MANIFEST%" python -u irbid_camera_keys.py
start "Irbid Box Traffic" cmd /c run_boxed_irbid.bat traffic
exit /b

:server
set "GZ_SIM_RESOURCE_PATH=%CD%\boxed_irbid;%GZ_SIM_RESOURCE_PATH%"
call gz sim -s -r -v 3 "%CD%\boxed_irbid\%IRBID_WORLD%" >"%TEMP%\irbid_box_server.log" 2>&1
exit /b %errorlevel%

:traffic
pixi run python -u irbid_traffic.py >"%TEMP%\irbid_box_traffic.log" 2>&1
exit /b %errorlevel%


