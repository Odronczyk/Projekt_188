$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    Write-Host 'Brak środowiska .venv. Wykonaj kroki instalacji z README.md.'
    exit 1
}
try {
    & $projectPython --version 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Nie działa interpreter Python.' }
} catch {
    Write-Host 'Środowisko .venv odwołuje się do niedostępnego Pythona.'
    Write-Host 'Odtwórz środowisko zgodnie z częścią "Instalacja i konfiguracja" w README.md.'
    exit 1
}
try {
    & $projectPython -c 'import fastapi, uvicorn, tzdata' 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Brak bibliotek aplikacji.' }
} catch {
    Write-Host 'Brakuje bibliotek aplikacji. W folderze projektu wykonaj:'
    Write-Host '.\.venv\Scripts\python.exe -m pip install -r requirements.txt'
    exit 1
}
& $projectPython (Join-Path $PSScriptRoot 'run_local.py') --open-browser
exit $LASTEXITCODE
