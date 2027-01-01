# Perixis Windows .exe Build Script
# Run from project root: .\build_exe.ps1

$ErrorActionPreference = "Stop"

.\.venv\Scripts\python.exe scripts\build_catalog.py --check
if ($LASTEXITCODE -ne 0) { throw "Device catalog validation failed." }

Write-Host "[1/3] Preparing Perixis icon from ui/assets/perixis_logo.png..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -c @"
from PIL import Image
img = Image.open('ui/assets/perixis_logo.png').convert('RGBA')
img.save('ui/assets/perixis.ico', format='ICO', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])
print('Icon ready: ui/assets/perixis.ico')
"@

Write-Host "[2/4] Building dist\Perixis\Perixis.exe with PyInstaller..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name "Perixis" `
    --icon "ui\assets\perixis.ico" `
    --add-data "ui;ui" `
    --add-data "devices\catalog.json;devices" `
    --collect-all webview `
    --collect-all clr_loader `
    --collect-all pythonnet `
    --collect-binaries hid `
    --hidden-import pystray._win32 `
    --hidden-import comtypes.stream `
    main.py

if ($LASTEXITCODE -ne 0) {
    Write-Host "Build FAILED!" -ForegroundColor Red
    exit 1
}

# Allow .NET Framework (pythonnet) to load bundled DLLs even from Internet-downloaded ZIP folders
$exeConfig = @"
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <runtime>
    <loadFromRemoteSources enabled="true" />
  </runtime>
</configuration>
"@
Set-Content -Path "dist\Perixis\Perixis.exe.config" -Value $exeConfig -Encoding UTF8

Write-Host "[3/3] Migrating config.json into AppData\Perixis (if needed)..." -ForegroundColor Cyan
$appDataDir = Join-Path $env:APPDATA "Perixis"
if (-not (Test-Path $appDataDir)) { New-Item -ItemType Directory -Path $appDataDir | Out-Null }
$destCfg = Join-Path $appDataDir "config.json"
$legacyCfg = Join-Path $env:APPDATA "GearHub\config.json"
if (-not (Test-Path $destCfg)) {
    if (Test-Path $legacyCfg) {
        Copy-Item $legacyCfg $destCfg -Force
        Write-Host "Migrated $legacyCfg -> $destCfg" -ForegroundColor Green
    } elseif (Test-Path "config.json") {
        Copy-Item "config.json" $destCfg -Force
        Write-Host "Copied config.json -> $destCfg" -ForegroundColor Green
    }
}

Write-Host "`n[4/4] Packaging GitHub Release ZIP (dist\Perixis-Windows.zip)..." -ForegroundColor Cyan
$zipDest = "dist\Perixis-Windows.zip"
if (Test-Path $zipDest) { Remove-Item $zipDest -Force }
Compress-Archive -Path "dist\Perixis\*" -DestinationPath $zipDest -CompressionLevel Optimal

Write-Host "`nDONE! Built: dist\Perixis\Perixis.exe & dist\Perixis-Windows.zip" -ForegroundColor Green
