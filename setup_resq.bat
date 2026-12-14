@echo off
call "%~dp0setup.bat"
if errorlevel 1 exit /b 1
set "ROS_DOMAIN_ID=43"
set "GZ_PARTITION=resq_live"
set "RESQ_RUNTIME=%LOCALAPPDATA%\RESQ_Irbid\live"
set "PYTHONPATH=%~dp0RESQ_AI_ROS2\.winlibs;%PYTHONPATH%"
