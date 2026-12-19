$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

Write-Host "1/4 Building React frontend..."
npm --prefix frontend run build
if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }

$VenvDir = Join-Path $RootDir ".venv-build"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$VenvPip = Join-Path $VenvDir "Scripts\pip.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "2/4 Creating isolated build venv..."
    python -m venv $VenvDir
}

Write-Host "3/4 Installing backend & PyInstaller dependencies into .venv-build..."
& $VenvPip install --upgrade pip
& $VenvPip install -r (Join-Path $RootDir "backend\requirements.txt") pyinstaller

Write-Host "4/4 Packaging standalone Windows executable..."
& $VenvPython -m PyInstaller --noconfirm --clean (Join-Path $PSScriptRoot "AccutaiExamPortal.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

Write-Host "Done! Standalone executable created at: $RootDir\dist\AccutaiExamPortal.exe"
