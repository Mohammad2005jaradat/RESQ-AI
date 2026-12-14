@echo off
setlocal
cd /d "%~dp0"
if /i "%~1"=="start" (
  pixi run python irbid_sensor_world.py
  if errorlevel 1 exit /b 1
  set "IRBID_WORLD=irbid_ros.sdf"
  call run_boxed_irbid.bat
  if errorlevel 1 exit /b 1
)
call setup.bat
if errorlevel 1 exit /b 1
python -u irbid_ros.py
