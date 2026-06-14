$ErrorActionPreference = "Stop"

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"

Set-Location $projectRoot

if (Test-Path $venvPython) {
    & $venvPython -m homesecurity
} else {
    & python -m homesecurity
}
