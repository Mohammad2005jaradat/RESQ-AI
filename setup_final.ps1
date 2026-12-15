$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command pixi -ErrorAction SilentlyContinue)) { throw 'Install Pixi first; see REQUIREMENTS.md.' }
if (-not (Test-Path 'setup_resq.bat')) { throw 'Extract into the original repository.' }
& cmd.exe /d /c 'call setup_resq.bat && python -c "import rclpy,numpy"'
if ($LASTEXITCODE -ne 0) { throw 'Configure the original ROS Jazzy / Pixi Windows environments first.' }
& pixi install
if ($LASTEXITCODE -ne 0) { throw 'Original Pixi setup failed.' }
Write-Host 'Original environment verified. run_final.bat installs the local OpenCV wheel if necessary.'
