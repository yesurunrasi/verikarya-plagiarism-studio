# VeriKarya Fullstack Local Development Runner (Windows PowerShell 5.1)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$apiDir = Join-Path $root "services\api"
$apiPy = Join-Path $apiDir ".venv\Scripts\python.exe"
$env:PYTHONPATH = @(
  (Join-Path $apiDir "src"),
  (Join-Path $root "packages\similarity_core\src"),
  (Join-Path $root "packages\citation_auditor\src"),
  (Join-Path $root "packages\turnitin_pdf\src"),
  (Join-Path $root "packages\tca_adapter\src"),
  (Join-Path $root "packages\ai_detector\src")
) -join ";"

Write-Host "Starting VeriKarya FastAPI Backend on http://127.0.0.1:8000 ..."
$apiProc = Start-Process -FilePath $apiPy `
  -ArgumentList "-m", "uvicorn", "verikarya_api.main:app", "--host", "127.0.0.1", "--port", "8000" `
  -WorkingDirectory $apiDir `
  -PassThru

Write-Host "Starting VeriKarya Next.js Frontend on http://127.0.0.1:3000 ..."
Set-Location (Join-Path $root "apps\web")
try {
  npm run dev
} finally {
  if ($apiProc -and -not $apiProc.HasExited) {
    Stop-Process -Id $apiProc.Id -Force
  }
}
