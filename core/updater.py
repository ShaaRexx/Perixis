"""GitHub Releases self-updater for Perixis.

Checks GitHub Releases API for newer versions, downloads the full cumulative
Perixis-Windows.zip release asset (so jumping from any older version straight
to the latest works without intermediate updates), validates archive safety
(HTTPS GitHub host allowlist + Zip-Slip protection), and swaps the installed
app cleanly while preserving %APPDATA%\\Perixis\\config.json.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from core.catalog_updater import APP_VERSION

# Official GitHub repository for Perixis releases & live catalog updates
DEFAULT_GITHUB_REPO = "ShaaRexx/Perixis"

ALLOWED_DOWNLOAD_HOSTS = {
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "codeload.github.com",
}
MAX_UPDATE_BYTES = 250 * 1024 * 1024  # 250 MB safety cap


def _parse_ver(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", tag or "0")
    return tuple(int(n) for n in nums) if nums else (0,)


def _is_trusted_github_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
        return (
            parsed.scheme == "https"
            and (parsed.hostname or "").lower() in ALLOWED_DOWNLOAD_HOSTS
        )
    except Exception:
        return False


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    """Extract zip while blocking Zip-Slip path traversal entries."""
    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            target = (dest_resolved / member.filename).resolve()
            if not str(target).startswith(str(dest_resolved)):
                raise ValueError(f"Güvenlik hatası: geçersiz arşiv yolu ({member.filename})")
        zf.extractall(dest_resolved)


def _check_via_redirect_fallback(repo: str) -> dict[str, Any]:
    """Rate-limit-free fallback: follow https://github.com/{repo}/releases/latest redirect to get latest tag."""
    latest_url = f"https://github.com/{repo}/releases/latest"
    req = urllib.request.Request(latest_url, headers={"User-Agent": f"Perixis/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        final_url = resp.geturl()
    m = re.search(r"/releases/tag/([^/?#]+)", final_url)
    if not m:
        raise ValueError("Son sürüm etiketi okunamadı")
    tag = m.group(1).strip()
    latest_ver = tag.lstrip("vV")
    is_newer = _parse_ver(latest_ver) > _parse_ver(APP_VERSION)
    zip_url = f"https://github.com/{repo}/releases/download/{tag}/Perixis-Windows.zip"
    return {
        "ok": True,
        "update_available": is_newer,
        "current_version": APP_VERSION,
        "latest_version": latest_ver or tag,
        "release_name": tag,
        "notes": "",
        "download_url": zip_url,
        "html_url": final_url,
    }


def check_for_updates(github_repo: str) -> dict[str, Any]:
    """Check GitHub Releases for a newer version (REST API with rate-limit-free redirect fallback)."""
    repo = (github_repo or "").strip().strip("/")
    if repo.startswith("https://github.com/"):
        repo = repo.replace("https://github.com/", "").strip("/")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        return {
            "ok": False,
            "update_available": False,
            "current_version": APP_VERSION,
            "error": "GitHub repo adı 'kullanici/repo' formatında olmalı.",
        }

    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        req = urllib.request.Request(
            api_url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"Perixis/{APP_VERSION}",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read(2 * 1024 * 1024).decode("utf-8"))

        tag = str(data.get("tag_name") or "").strip()
        latest_ver = tag.lstrip("vV")
        is_newer = _parse_ver(latest_ver) > _parse_ver(APP_VERSION)

        zip_url = None
        for asset in data.get("assets", []):
            name = str(asset.get("name", "")).lower()
            candidate = str(asset.get("browser_download_url") or "")
            if name.endswith(".zip") and _is_trusted_github_url(candidate):
                zip_url = candidate
                break

        return {
            "ok": True,
            "update_available": is_newer,
            "current_version": APP_VERSION,
            "latest_version": latest_ver or tag,
            "release_name": data.get("name") or tag,
            "notes": (data.get("body") or "")[:500],
            "download_url": zip_url,
            "html_url": data.get("html_url", f"https://github.com/{repo}/releases"),
        }
    except Exception:
        # Fallback to zero-rate-limit GitHub web redirect if API hits 403 rate limit or transient error
        try:
            return _check_via_redirect_fallback(repo)
        except Exception as exc2:
            return {
                "ok": False,
                "update_available": False,
                "current_version": APP_VERSION,
                "error": f"GitHub kontrol hatası: {exc2}",
            }


def download_and_launch_updater(download_url: str) -> dict[str, Any]:
    """Download latest cumulative release zip, verify safety, and cleanly replace installed files."""
    if not getattr(sys, "frozen", False):
        return {
            "ok": False,
            "error": "Otomatik güncelleme sadece paketlenmiş Perixis.exe içinde çalışır.",
        }
    if not _is_trusted_github_url(download_url):
        return {"ok": False, "error": "Sadece resmi GitHub HTTPS indirme bağlantıları kabul edilir."}

    try:
        work_dir = Path(tempfile.gettempdir()) / "perixis_update"
        if work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)
        work_dir.mkdir(parents=True, exist_ok=True)
        zip_path = work_dir / "Perixis-Update.zip"
        extract_dir = work_dir / "extracted"

        req = urllib.request.Request(download_url, headers={"User-Agent": f"Perixis/{APP_VERSION}"})
        total = 0
        with urllib.request.urlopen(req, timeout=60) as resp, open(zip_path, "wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UPDATE_BYTES:
                    raise ValueError("Güncelleme paketi izin verilen maksimum boyutu aşıyor.")
                out.write(chunk)

        extract_dir.mkdir(parents=True, exist_ok=True)
        _safe_extract_zip(zip_path, extract_dir)

        # Verify Perixis.exe exists inside the extracted archive
        source_dir = None
        for candidate in extract_dir.rglob("Perixis.exe"):
            source_dir = candidate.parent
            break
        if source_dir is None:
            return {"ok": False, "error": "İndirilen pakette Perixis.exe bulunamadı."}

        install_dir = Path(sys.executable).parent
        exe_path = Path(sys.executable)
        bat_path = work_dir / "apply_update.bat"

        # Use robocopy with retry (/R:8 /W:1) so locked DLLs/WebView2 never leave a half-copied blank UI
        bat_content = f"""@echo off
setlocal
set /a tries=0
:waitloop
tasklist /FI "IMAGENAME eq Perixis.exe" 2>NUL | find /I "Perixis.exe" >NUL
if "%ERRORLEVEL%"=="0" (
    set /a tries+=1
    if %tries% GEQ 4 taskkill /F /T /IM Perixis.exe >nul 2>&1
    if %tries% LSS 12 (
        timeout /t 1 /nobreak >nul
        goto waitloop
    )
)
timeout /t 2 /nobreak >nul
robocopy "{source_dir}" "{install_dir}" /E /IS /IT /R:8 /W:1 /NFL /NDL /NJH /NJS >nul
timeout /t 1 /nobreak >nul
if exist "{exe_path}" start "" /D "{install_dir}" "{exe_path}"
rmdir /S /Q "{work_dir}" >nul 2>&1
"""
        bat_path.write_text(bat_content, encoding="utf-8")

        subprocess.Popen(
            ["cmd.exe", "/c", str(bat_path)],
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS,
            close_fds=True,
        )
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": f"Güncelleme indirilemedi: {exc}"}
