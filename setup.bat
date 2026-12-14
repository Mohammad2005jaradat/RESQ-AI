@echo off
if not defined IRBID_ROS_ROOT set "IRBID_ROS_ROOT=%USERPROFILE%\r2j"
set "IRBID_DEPS=%IRBID_ROS_ROOT%\.pixi\envs\default"
if not exist "%IRBID_DEPS%\python.exe" exit /b 1
if not exist "%IRBID_ROS_ROOT%\ros2-windows\local_setup.bat" exit /b 1
set "PATH=%IRBID_DEPS%;%IRBID_DEPS%\Library\bin;%IRBID_DEPS%\Scripts;%IRBID_DEPS%\bin;%PATH%"
set "QT_QPA_PLATFORM_PLUGIN_PATH=%IRBID_DEPS%\Library\plugins\platforms"
set "GZ_IP=127.0.0.1"
set "GZ_PARTITION=irbid_box"
set "ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST"
set "ROS_DOMAIN_ID=42"
call "%IRBID_ROS_ROOT%\ros2-windows\local_setup.bat"
