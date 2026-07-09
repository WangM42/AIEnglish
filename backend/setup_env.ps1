param(
  [string]$PythonExe = "py -3.11",
  [string]$VenvDir = ".venv"
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "==> Creating virtual environment at $VenvDir"
if (!(Test-Path $VenvDir)) {
  Invoke-Expression "$PythonExe -m venv $VenvDir"
}

$Py = Join-Path $VenvDir "Scripts\python.exe"
if (!(Test-Path $Py)) {
  throw "Virtual environment python not found: $Py"
}

Write-Host "==> Upgrading pip/setuptools/wheel"
& $Py -m pip install --upgrade pip setuptools wheel

Write-Host "==> Installing requirements with fallback indexes"
try {
  & $Py -m pip install -r requirements.txt -i https://pypi.org/simple
} catch {
  Write-Warning "Primary index failed, trying Tsinghua mirror..."
  & $Py -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
}

Write-Host "==> Verifying critical imports"
& $Py -c "import cv2, numpy; print('opencv/numpy ok')"
& $Py -c "import mediapipe as mp; print('mediapipe ok:', mp.__version__)"

Write-Host ""
Write-Host "Environment setup completed."
Write-Host "Run backend with: .\run_backend.ps1"
