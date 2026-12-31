"""GitHub Releases self-updater for Perixis.

Checks GitHub Releases API for newer versions, downloads the full cumulative
Perixis-Windows.zip release asset (so jumping from any older version straight
to the latest works without intermediate updates), validates archive safety
(HTTPS GitHub host allowlist + Zip-Slip protection), and swaps the installed
app cleanly while preserving %APPDATA%\\Perixis\\config.json.
"""
from __future__ import annotations

import json
import os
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
        log_path = Path(os.environ.get("APPDATA", Path.home())) / "Perixis" / "update.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        ps1_path = work_dir / "apply_update.ps1"

        # PowerShell updater (immune to cmd.exe timeout/stdin bugs, delayed-expansion bugs, and child-tree kills)
        def _ps_quote(p: Path) -> str:
            return "'" + str(p).replace("'", "''") + "'"

        ps1_content = f"""$ErrorActionPreference = 'Continue'
$src = {_ps_quote(source_dir)}
$dst = {_ps_quote(install_dir)}
$exe = {_ps_quote(exe_path)}
$work = {_ps_quote(work_dir)}
$log = {_ps_quote(log_path)}

function Log($m) {{ Add-Content -Path $log -Value ("[" + (Get-Date -Format "HH:mm:ss") + "] " + $m) }}
Set-Content -Path $log -Value ("--- Perixis Updater Started " + (Get-Date) + " ---")

# 1. Wait cleanly for Perixis.exe to exit (force-stop after 2s if still alive)
for ($i = 0; $i -lt 12; $i++) {{
    $procs = Get-Process -Name "Perixis" -ErrorAction SilentlyContinue
    if (-not $procs) {{ break }}
    if ($i -ge 4) {{
        Log "Force-stopping remaining Perixis.exe..."
        $procs | Stop-Process -Force -ErrorAction SilentlyContinue
    }}
    Start-Sleep -Milliseconds 500
}}
Start-Sleep -Milliseconds 500

# 2. Mirror extracted update into install folder with retry on any momentarily locked DLL
Log "Copying files via robocopy /MIR from $src to $dst"
& robocopy $src $dst /MIR /R:10 /W:1 /NFL /NDL /NJH /NJS | Out-Null
$rc = $LASTEXITCODE
Log "Robocopy exit code: $rc"

# 3. Relaunch updated Perixis.exe
if (Test-Path $exe) {{
    Log "Launching updated Perixis.exe..."
    Start-Process -FilePath $exe -WorkingDirectory $dst
}} else {{
    Log "ERROR: Perixis.exe missing after copy!"
}}

Start-Sleep -Seconds 2
Remove-Item -Path $work -Recurse -Force -ErrorAction SilentlyContinue
"""
        ps1_path.write_text(ps1_content, encoding="utf-8")

        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(ps1_path),
            ],
            creationflags=(
                subprocess.CREATE_NO_WINDOW
                | subprocess.CREATE_NEW_PROCESS_GROUP
            ),
            close_fds=True,
        )
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": f"Güncelleme indirilemedi: {exc}"}
