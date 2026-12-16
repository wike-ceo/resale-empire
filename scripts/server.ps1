param([string]$Command="status", [string]$File)
$ErrorActionPreference="Stop"
Set-Location (Split-Path $PSScriptRoot)
$python=Join-Path $PWD ".venv\Scripts\python.exe"
$homeDir=Join-Path $env:LOCALAPPDATA "ResaleEmpire"
if ($Command -eq "install") {
    New-Item -ItemType Directory -Force $homeDir | Out-Null
    $me=[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    icacls.exe $homeDir /inheritance:r /grant:r "*${me}:(OI)(CI)F" | Out-Null
    if ($LASTEXITCODE) {throw "Revisa permisos NTFS"}
    py -3.12 -m venv .venv
    if ($LASTEXITCODE) {throw "Instala Python 3.12"}
}
if ($Command -in "install","update") {
    if ($Command -eq "update") { & $python -m empire.host offline; if ($LASTEXITCODE) {throw "Detén el servicio"} }
    & $python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
    if ($LASTEXITCODE) {throw "Dependencias"}
    & $python -m pip check
    if ($LASTEXITCODE) {throw "Entorno incompatible"}
    $Command="init"
}
if ($Command -eq "enable") {
    $action=New-ScheduledTaskAction -Execute $python -Argument "-m empire.host run" -WorkingDirectory $PWD.Path
    $settings=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 2) -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $user=[System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    Register-ScheduledTask -TaskName ResaleEmpire -Action $action -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $user) -Settings $settings -User $user
    return
}
if ($Command -in "disable","uninstall") {
    Unregister-ScheduledTask -TaskName ResaleEmpire -Confirm
    return
}
if ($File) { & $python -m empire.host $Command $File } else { & $python -m empire.host $Command }
exit $LASTEXITCODE
