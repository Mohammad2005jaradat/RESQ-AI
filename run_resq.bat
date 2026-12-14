@echo off
setlocal
cd /d "%~dp0"
set "GZ_PARTITION=resq_live"
set "GZ_IP=127.0.0.1"
if not defined RESQ_FPS set "RESQ_FPS=60"
if not defined RESQ_WIDTH set "RESQ_WIDTH=480"
if not defined RESQ_FAST set "RESQ_FAST=1"
set "RESQ_SDF=irbid_multi.sdf"
set "GZ_MANIFEST=%USERPROFILE%\gz-ws\pixi.toml"
if /i "%~1"=="viewer" goto viewer
if /i "%~1"=="agent" goto agent
if /i "%~1"=="test" goto test
if not exist "RESQ_AI_ROS2\.winlibs\cv2" (
  "%USERPROFILE%\r2j\.pixi\envs\default\python.exe" -m pip install --target RESQ_AI_ROS2\.winlibs --no-deps --only-binary=:all: opencv-python-headless==4.11.0.86
  if errorlevel 1 exit /b 1
)
pixi run python irbid_sensor_world.py
if errorlevel 1 exit /b 1
start "RESQ Gazebo" cmd /c pixi run --manifest-path "%GZ_MANIFEST%" gz sim -s -r "%CD%\boxed_irbid\irbid_multi.sdf"
start "RESQ Traffic" cmd /c pixi run python -u irbid_traffic.py
:agent
call setup_resq.bat
if errorlevel 1 exit /b 1
start "RESQ relay" cmd /c python -u irbid_ros.py
cd RESQ_AI_ROS2
start "RESQ dashboard" cmd /c python -u run.py
python -u simulation/camera_node.py
exit /b
:viewer
set "QSG_RENDER_LOOP=basic"
pixi run --manifest-path "%GZ_MANIFEST%" python irbid_camera_keys.py
exit /b
:test
call setup_resq.bat
if errorlevel 1 exit /b 1
python check_irbid_ros.py --multi
if errorlevel 1 exit /b 1
cd RESQ_AI_ROS2
python tests/check.py
if errorlevel 1 exit /b 1
python tests/check_camera.py
if errorlevel 1 exit /b 1
python tests/check_scenarios.py
