@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ====================================================
echo   Perixis - Otomatik Kurulum, Derleme ve Kisayol
echo ====================================================
echo.

echo [1/4] Acik Perixis uygulamasi kapatiliyor...
taskkill /F /IM Perixis.exe >nul 2>&1

echo [2/4] Python sanal ortami (.venv) kontrol ediliyor...
.\.venv\Scripts\python.exe -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo     .venv yenileniyor ve paketler kuruluyor...
    rmdir /S /Q .venv >nul 2>&1
    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
)

echo [3/4] Perixis.exe ve GitHub Release ZIP derleniyor...
powershell -ExecutionPolicy Bypass -File ".\build_exe.ps1"
if errorlevel 1 (
    echo.
    echo HATA: Derleme basarisiz oldu! Yukaridaki mesaji kontrol edin.
    pause
    exit /b 1
)

echo [4/4] Masaustu kisayolu yenileniyor ve Perixis baslatiliyor...
powershell -NoProfile -Command "$W = New-Object -ComObject WScript.Shell; Remove-Item \"$env:USERPROFILE\Desktop\GearHub.lnk\" -Force -ErrorAction SilentlyContinue; $S = $W.CreateShortcut(\"$env:USERPROFILE\Desktop\Perixis.lnk\"); $S.TargetPath = \"%~dp0dist\Perixis\Perixis.exe\"; $S.WorkingDirectory = \"%~dp0dist\Perixis\"; $S.IconLocation = \"%~dp0dist\Perixis\Perixis.exe,0\"; $S.Description = 'Perixis — OLED Control Center'; $S.Save()"

start "" "%~dp0dist\Perixis\Perixis.exe"
echo.
echo TAMAMLANDI! Perixis acildi ve masaustu kisayolu guncellendi.
timeout /t 4 >nul
