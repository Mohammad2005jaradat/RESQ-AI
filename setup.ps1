$vars = & cmd.exe /d /c "call `"$PSScriptRoot\setup.bat`" && set"
if ($LASTEXITCODE) { throw "ROS environment setup failed" }
foreach ($line in $vars) {
    if ($line -match '^([^=]+)=(.*)$') {
        [Environment]::SetEnvironmentVariable($matches[1],$matches[2],'Process')
    }
}
