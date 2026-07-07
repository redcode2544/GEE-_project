# Rain Forecast 72h — start script (Windows PowerShell)
# Usage:  .\run.ps1            (starts the server on http://localhost:8000)
#         .\run.ps1 -Setup     (first-time: venv + deps + boundaries)
param([switch]$Setup)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if ($Setup -or -not (Test-Path ".venv")) {
    Write-Host "[1/3] Creating venv + installing dependencies..." -ForegroundColor Cyan
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    Write-Host "[2/3] Preparing tambon boundaries (download ~11 MB)..." -ForegroundColor Cyan
    .\.venv\Scripts\python.exe scripts\prepare_boundaries.py
    Write-Host "[3/3] Setup done." -ForegroundColor Green
    Write-Host ""
    Write-Host "ก่อนใช้งานครั้งแรก ต้อง authenticate Earth Engine:" -ForegroundColor Yellow
    Write-Host "  .\.venv\Scripts\earthengine.exe authenticate" -ForegroundColor Yellow
    Write-Host "และตั้งค่า Google Cloud project ของคุณ:" -ForegroundColor Yellow
    Write-Host "  `$env:EE_PROJECT = 'your-project-id'" -ForegroundColor Yellow
}

if (-not $env:EE_PROJECT -and -not (Test-Path "data\ee_project.txt")) {
    Write-Host "คำเตือน: ยังไม่ได้ตั้ง project id ของ Earth Engine — ชั้นข้อมูล GEE จะใช้ไม่ได้ (Open-Meteo ยังทำงาน)" -ForegroundColor Yellow
    Write-Host "ตั้งได้ 2 วิธี: `$env:EE_PROJECT = 'your-project-id'  หรือสร้างไฟล์ data\ee_project.txt ใส่ project id บรรทัดเดียว" -ForegroundColor Yellow
}

Write-Host "Starting server at http://localhost:8000 ..." -ForegroundColor Green
.\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
