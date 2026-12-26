$ErrorActionPreference = 'SilentlyContinue'
. (Join-Path $PSScriptRoot 'common.ps1')
$pluginRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
if (Test-Path -LiteralPath (Join-Path $pluginRoot '.disabled')) { exit 0 }
$deadline = (Get-Date).AddSeconds(60)
$portNumber = 0
while ((Get-Date) -lt $deadline) {
    $portNumber = Find-CodexPort
    if ($portNumber) { break }
    Start-Sleep -Milliseconds 800
}
if (-not $portNumber) { exit 0 }
$activate = Join-Path $PSScriptRoot 'activate.ps1'
$arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $activate + '"'), '-Port', [string]$portNumber)
Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -WindowStyle Hidden -ArgumentList $arguments | Out-Null