param()

Write-Host "[bootstrap] Ensuring virtual environment" -ForegroundColor Cyan
if (-not (Test-Path .\.venv\Scripts\Activate.ps1)) {
    py -3.11 -m venv .venv
}

$venvPython = ".\.venv\Scripts\python.exe"

Write-Host "[bootstrap] Upgrading pip" -ForegroundColor Cyan
& $venvPython -m pip install --upgrade pip | Out-Host

Write-Host "[bootstrap] Installing project dependencies" -ForegroundColor Cyan
& $venvPython -m pip install -r requirements.txt | Out-Host
& $venvPython -m pip install -r requirements-dev.txt | Out-Host
& $venvPython -m pip install -e . | Out-Host

Write-Host "[bootstrap] Installing pre-commit hooks" -ForegroundColor Cyan
& .\.venv\Scripts\pre-commit.exe install | Out-Host

Write-Host "[bootstrap] Verifying CLI" -ForegroundColor Cyan
& .\.venv\Scripts\mvb.exe --help | Out-Host

Write-Host "[bootstrap] Completed" -ForegroundColor Green
