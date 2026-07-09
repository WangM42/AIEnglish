$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$Py = ".\.venv\Scripts\python.exe"
if (!(Test-Path $Py)) {
  throw "Virtual env not found. Please run .\setup_env.ps1 first."
}

Write-Host "Starting AIEnglish backend on http://127.0.0.1:5001"
& $Py -c "from app import create_app; app=create_app(); app.run(host='127.0.0.1', port=5001, debug=False)"
