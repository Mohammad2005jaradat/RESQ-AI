@echo off
setlocal
cd /d "%~dp0"
if /i "%~1"=="offline" goto offline
if not exist irbid_ros.py (echo Extract this update into your original RESQ-AI checkout. & exit /b 1)
if not exist boxed_irbid\routes.json (echo Missing original city assets. Restore them from the teammate checkout. & exit /b 1)
if not exist "%USERPROFILE%\gz-ws\pixi.toml" (echo Configure original Gazebo Pixi environment first. & exit /b 1)
set "GZ_PARTITION=resq_live"
set "GZ_IP=127.0.0.1"
set "RESQ_SDF=irbid_multi.sdf"
if not defined RESQ_FPS set "RESQ_FPS=30"
if not defined RESQ_WIDTH set "RESQ_WIDTH=480"
if not defined RESQ_FAST set "RESQ_FAST=1"
pixi run python irbid_sensor_world.py
if errorlevel 1 exit /b 1
call setup_resq.bat
if errorlevel 1 exit /b 1
if not exist "RESQ_AI_ROS2\.winlibs\cv2" (
  python -m pip install --target RESQ_AI_ROS2\.winlibs --no-deps --only-binary=:all: opencv-python-headless==4.11.0.86
  if errorlevel 1 exit /b 1
)
python -c "import rclpy,cv2,numpy; print('ROS Python dependencies OK')"
if errorlevel 1 exit /b 1
set "RESQ_RUNTIME=%LOCALAPPDATA%\RESQ_Irbid\final"
set "RESQ_MODE=irbid"
set "RESQ_PORT=8765"
set "RESQ_TOOL_PORT=8766"
set "RESQ_IRBID_VISION=1"
if not exist "RESQ_AI_ROS2\resq\vision.py" (echo Original Irbid detector missing. Restore original repo files before using live mode. & exit /b 1)
set "PYTHONPATH=%CD%\RESQ_AI_ROS2;%PYTHONPATH%"
for /f "delims=" %%i in ('python -c "import secrets; print(secrets.token_hex(32))"') do set "RESQ_BRIDGE_TOKEN=%%i"
if not defined RESQ_BRIDGE_TOKEN (echo Bridge token generation failed. & exit /b 1)
start "RESQ Gazebo" cmd /c call resq_final\simulation\irbid_native.bat gazebo
start "RESQ Traffic" cmd /c call resq_final\simulation\irbid_native.bat traffic
start "RESQ Final relay" cmd /c python -u resq_final\simulation\irbid_relay_final.py
start "RESQ Final backend" cmd /c "cd resq_final && python -u -m agent_phase2.run"
start "RESQ Final controller" cmd /c python -u resq_final\simulation\controller.py irbid
cd resq_final
python -u -m agent_phase2.camera_node
exit /b
:offline
set "RESQ_MODE=offline"
set "RESQ_IRBID_VISION=0"
set "RESQ_RUNTIME=%LOCALAPPDATA%\RESQ_Irbid\offline_final"
cd resq_final
py -3 -m agent_phase2.run
