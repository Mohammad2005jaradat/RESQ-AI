@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH="
set "PYTHONHOME="
set "AMENT_PREFIX_PATH="
set "CMAKE_PREFIX_PATH="
if /i "%~1"=="gazebo" (
  pixi run --manifest-path "%USERPROFILE%\gz-ws\pixi.toml" gz sim -s -r "%CD%\boxed_irbid\irbid_multi.sdf"
) else if /i "%~1"=="traffic" (
  pixi run python -u irbid_traffic.py
) else exit /b 1
