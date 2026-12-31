"""Hybrid GitHub Releases self-updater for Perixis.

Architecture (Hybrid Model):
1. Checks GitHub Releases API (with zero-rate-limit web redirect fallback) and
   extracts both `Perixis-Setup.exe` and `Perixis-Windows.zip` URLs + SHA-256
   checksums published in the release notes.
2. Downloads the update package in a background thread while reporting real-time
   progress (percent, MB downloaded/total, speed, stage) to the in-app UI.
3. Verifies SHA-256 integrity (when checksum is published) and archive safety.
4. Applies the update cleanly:
   - Setup-installed instances (`unins000.exe` present): runs `Perixis-Setup.exe`
     in `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /DIR=...`
     mode via a detached PowerShell supervisor that guarantees relaunch.
   - Portable / ZIP instances: mirrors extracted files via PowerShell
     `robocopy /MIR` with retry on locked DLLs and relaunches `Perixis.exe`.
5. Writes `%APPDATA%\\Perixis\\just_updated.json` so the relaunched app greets
   the user with a clean confirmation toast.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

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


def _appdata_dir() -> Path:
    d = Path(os.environ.get("APPDATA", Path.home())) / "Perixis"
    d.mkdir(parents=True, exist_ok=True)
    return d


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


def _local_feed_path() -> Path:
    return _appdata_dir() / "local_update_feed.json"


def _is_trusted_update_url(url: str) -> bool:
    if _is_trusted_github_url(url):
        return True
    # Allow strictly 127.0.0.1 loopback ONLY while a local developer test feed is active
    if _local_feed_path().exists():
        try:
            parsed = urllib.parse.urlparse(url)
            return parsed.scheme == "http" and (parsed.hostname or "") == "127.0.0.1"
        except Exception:
            return False
    return False


def _extract_sha256_map(release_body: str) -> dict[str, str]:
    """Parse `<64-hex>  <filename>` or `filename: <64-hex>` lines from GitHub release notes."""
    result: dict[str, str] = {}
    if not release_body:
        return result
    # Pattern 1: sha256sum format (`<hex>  Perixis-Setup.exe` or `<hex> *Perixis-Windows.zip`)
    for m in re.finditer(r"([a-fA-F0-9]{64})\s+\*?([A-Za-z0-9_.-]+\.(?:exe|zip))", release_body):
        result[m.group(2).lower()] = m.group(1).lower()
    # Pattern 2: `Perixis-Setup.exe: <hex>` or backticked
    for m in re.finditer(r"([A-Za-z0-9_.-]+\.(?:exe|zip))`?\s*[:=\-]\s*`?([a-fA-F0-9]{64})", release_body):
        result[m.group(1).lower()] = m.group(2).lower()
    return result


def _compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    """Extract zip while blocking Zip-Slip path traversal entries."""
    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            target = (dest_resolved / member.filename).resolve()
            if not str(target).startswith(str(dest_resolved)):
                raise ValueError(f"Güvenlik hatası: geçersiz arşiv yolu ({member.filename})")
        zf.extractall(dest_resolved)


def is_setup_installation(install_dir: Path | None = None) -> bool:
    """Return True when Perixis was installed via Perixis-Setup.exe (Inno Setup)."""
    target_dir = install_dir
    if target_dir is None:
        if not getattr(sys, "frozen", False):
            return False
        target_dir = Path(sys.executable).parent
    return (target_dir / "unins000.exe").exists()


def consume_just_updated_marker() -> dict[str, Any] | None:
    """Read and delete the post-update marker written before restart."""
    marker = _appdata_dir() / "just_updated.json"
    if not marker.exists():
        return None
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except Exception:
        data = None
    try:
        marker.unlink(missing_ok=True)
    except Exception:
        pass
    return data if isinstance(data, dict) else None


def _write_just_updated_marker(from_version: str, to_version: str) -> None:
    try:
        marker = _appdata_dir() / "just_updated.json"
        marker.write_text(
            json.dumps({"from": from_version, "to": to_version}, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass


def _check_via_redirect_fallback(repo: str) -> dict[str, Any]:
    """Rate-limit-free fallback: follow https://github.com/{repo}/releases/latest redirect."""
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
    setup_url = f"https://github.com/{repo}/releases/download/{tag}/Perixis-Setup.exe"
    zip_url = f"https://github.com/{repo}/releases/download/{tag}/Perixis-Windows.zip"
    mode = "setup" if is_setup_installation() else "zip"
    return {
        "ok": True,
        "update_available": is_newer,
        "current_version": APP_VERSION,
        "latest_version": latest_ver or tag,
        "release_name": tag,
        "notes": "",
        "setup_url": setup_url,
        "download_url": zip_url,
        "sha256_setup": None,
        "sha256_zip": None,
        "update_mode": mode,
        "html_url": final_url,
    }


def check_for_updates(github_repo: str) -> dict[str, Any]:
    """Check GitHub Releases for a newer version (REST API with rate-limit-free fallback)."""
    # Local developer update test feed (auto-cleans itself once updated)
    feed_path = _local_feed_path()
    if feed_path.exists():
        try:
            feed = json.loads(feed_path.read_text(encoding="utf-8"))
            latest_ver = str(feed.get("latest_version") or "").lstrip("vV")
            if _parse_ver(latest_ver) > _parse_ver(APP_VERSION):
                return {
                    "ok": True,
                    "update_available": True,
                    "current_version": APP_VERSION,
                    "latest_version": latest_ver,
                    "release_name": feed.get("release_name") or f"v{latest_ver}",
                    "notes": feed.get("notes") or "",
                    "setup_url": feed.get("setup_url"),
                    "download_url": feed.get("download_url"),
                    "sha256_setup": feed.get("sha256_setup"),
                    "sha256_zip": feed.get("sha256_zip"),
                    "update_mode": "setup" if (feed.get("setup_url") and is_setup_installation()) else "zip",
                    "html_url": feed.get("html_url") or "",
                }
            # Already updated to or past the local test version -> clean up feed
            feed_path.unlink(missing_ok=True)
        except Exception:
            feed_path.unlink(missing_ok=True)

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
        body = str(data.get("body") or "")
        sha_map = _extract_sha256_map(body)

        setup_url = None
        zip_url = None
        for asset in data.get("assets", []):
            name = str(asset.get("name", "")).lower()
            candidate = str(asset.get("browser_download_url") or "")
            if not _is_trusted_github_url(candidate):
                continue
            if name.endswith(".exe") and "setup" in name and not setup_url:
                setup_url = candidate
            elif name.endswith(".zip") and not zip_url:
                zip_url = candidate

        use_setup = bool(setup_url and is_setup_installation())
        return {
            "ok": True,
            "update_available": is_newer,
            "current_version": APP_VERSION,
            "latest_version": latest_ver or tag,
            "release_name": data.get("name") or tag,
            "notes": body[:500],
            "setup_url": setup_url,
            "download_url": zip_url,
            "sha256_setup": sha_map.get("perixis-setup.exe"),
            "sha256_zip": sha_map.get("perixis-windows.zip"),
            "update_mode": "setup" if use_setup else "zip",
            "html_url": data.get("html_url", f"https://github.com/{repo}/releases"),
        }
    except Exception:
        try:
            return _check_via_redirect_fallback(repo)
        except Exception as exc2:
            return {
                "ok": False,
                "update_available": False,
                "current_version": APP_VERSION,
                "error": f"GitHub kontrol hatası: {exc2}",
            }


def _ps_quote(p: Path | str) -> str:
    return "'" + str(p).replace("'", "''") + "'"


def _spawn_detached_ps1(ps1_path: Path) -> None:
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


def _launch_silent_setup_updater(
    setup_exe: Path, install_dir: Path, exe_path: Path, work_dir: Path
) -> None:
    """Run Inno Setup silently into install_dir and guarantee Perixis.exe relaunches."""
    log_path = _appdata_dir() / "update.log"
    ps1_path = work_dir / "apply_setup_update.ps1"
    cur_pid = os.getpid()

    ps1_content = f"""$ErrorActionPreference = 'Continue'
$setup = {_ps_quote(setup_exe)}
$dst = {_ps_quote(install_dir)}
$exe = {_ps_quote(exe_path)}
$work = {_ps_quote(work_dir)}
$log = {_ps_quote(log_path)}
$parentPid = {cur_pid}

function Log($m) {{ Add-Content -Path $log -Value ("[" + (Get-Date -Format "HH:mm:ss") + "] " + $m) }}
Set-Content -Path $log -Value ("--- Perixis Hybrid Setup Updater Started " + (Get-Date) + " ---")

# 1. Wait cleanly for running Perixis.exe (including exact parent PID) to exit
for ($i = 0; $i -lt 12; $i++) {{
    $procs = @(Get-Process -Name "Perixis" -ErrorAction SilentlyContinue)
    $parent = Get-Process -Id $parentPid -ErrorAction SilentlyContinue | Where-Object {{ $_.ProcessName -like "Perixis*" }}
    if ($procs.Count -eq 0 -and -not $parent) {{ break }}
    if ($i -ge 4) {{
        Log "Force-stopping remaining Perixis.exe..."
        $procs | Stop-Process -Force -ErrorAction SilentlyContinue
        if ($parent) {{ Stop-Process -Id $parentPid -Force -ErrorAction SilentlyContinue }}
    }}
    Start-Sleep -Milliseconds 400
}}
Start-Sleep -Milliseconds 600

# 2. Strip Mark-of-the-Web on downloaded installer and run Inno Setup silently
Unblock-File -Path $setup -ErrorAction SilentlyContinue
# Properly quote /DIR so paths containing spaces or non-ASCII characters never split in PS 5.1
$argLine = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /DIR="' + $dst + '"'
Log "Running silent setup: $setup $argLine"
$proc = Start-Process -FilePath $setup -ArgumentList $argLine -PassThru
$proc.WaitForExit()
Log ("Setup exit code: " + $proc.ExitCode)

# 3. Guarantee Perixis.exe is running (Inno Setup [Run] with WizardSilent launches it,
#    but we double-check after 1.8s as a safety net)
Start-Sleep -Milliseconds 1800
$running = Get-Process -Name "Perixis" -ErrorAction SilentlyContinue
if (-not $running -and (Test-Path $exe)) {{
    Log "Relaunching updated Perixis.exe (fallback)..."
    Start-Process -FilePath $exe -WorkingDirectory $dst
}} else {{
    Log "Updated Perixis.exe is running."
}}

Start-Sleep -Seconds 2
Remove-Item -Path $work -Recurse -Force -ErrorAction SilentlyContinue
"""
    ps1_path.write_text(ps1_content, encoding="utf-8")
    _spawn_detached_ps1(ps1_path)


def _launch_zip_mirror_updater(
    source_dir: Path, install_dir: Path, exe_path: Path, work_dir: Path
) -> None:
    """Mirror extracted ZIP files via robocopy /MIR (for portable installs) and relaunch."""
    log_path = _appdata_dir() / "update.log"
    ps1_path = work_dir / "apply_update.ps1"
    cur_pid = os.getpid()

    ps1_content = f"""$ErrorActionPreference = 'Continue'
$src = {_ps_quote(source_dir)}
$dst = {_ps_quote(install_dir)}
$exe = {_ps_quote(exe_path)}
$work = {_ps_quote(work_dir)}
$log = {_ps_quote(log_path)}
$parentPid = {cur_pid}

function Log($m) {{ Add-Content -Path $log -Value ("[" + (Get-Date -Format "HH:mm:ss") + "] " + $m) }}
Set-Content -Path $log -Value ("--- Perixis Hybrid ZIP Updater Started " + (Get-Date) + " ---")

# 1. Wait cleanly for Perixis.exe to exit (force-stop after 2s if still alive)
for ($i = 0; $i -lt 12; $i++) {{
    $procs = @(Get-Process -Name "Perixis" -ErrorAction SilentlyContinue)
    $parent = Get-Process -Id $parentPid -ErrorAction SilentlyContinue | Where-Object {{ $_.ProcessName -like "Perixis*" }}
    if ($procs.Count -eq 0 -and -not $parent) {{ break }}
    if ($i -ge 4) {{
        Log "Force-stopping remaining Perixis.exe..."
        $procs | Stop-Process -Force -ErrorAction SilentlyContinue
        if ($parent) {{ Stop-Process -Id $parentPid -Force -ErrorAction SilentlyContinue }}
    }}
    Start-Sleep -Milliseconds 400
}}
Start-Sleep -Milliseconds 600

# 2. Strip Mark-of-the-Web on extracted files so pythonnet DLLs never fail to load
Get-ChildItem -Path $src -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue

# 3. Mirror extracted update into install folder with retry on any momentarily locked DLL
Log "Copying files via robocopy /MIR from $src to $dst"
& robocopy $src $dst /MIR /R:10 /W:1 /NFL /NDL /NJH /NJS | Out-Null
$rc = $LASTEXITCODE
Log "Robocopy exit code: $rc"
if ($rc -ge 8) {{
    Log "ERROR: Robocopy reported copy failure ($rc)"
}}

# 4. Relaunch updated Perixis.exe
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
    _spawn_detached_ps1(ps1_path)


class HybridUpdateSession:
    """Thread-safe background update manager with live progress reporting."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: dict[str, Any] = {
            "state": "idle",
            "percent": 0,
            "downloaded_mb": 0.0,
            "total_mb": 0.0,
            "speed_mbps": 0.0,
            "mode": "setup",
            "version": "",
            "message": "",
            "error": None,
        }
        self._running = False

    def get_progress(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def _set(self, **kwargs: Any) -> None:
        with self._lock:
            self._state.update(kwargs)

    def start(
        self,
        setup_url: str | None,
        zip_url: str | None,
        latest_version: str = "",
        sha256_setup: str | None = None,
        sha256_zip: str | None = None,
        on_ready_to_quit: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        if not getattr(sys, "frozen", False):
            return {
                "ok": False,
                "error": "Otomatik güncelleme sadece paketlenmiş Perixis.exe içinde çalışır.",
            }
        with self._lock:
            if self._running:
                return {"ok": True, "already_running": True}
            self._running = True

        use_setup = bool(setup_url and _is_trusted_update_url(setup_url) and is_setup_installation())
        chosen_url = setup_url if use_setup else zip_url
        chosen_sha = sha256_setup if use_setup else sha256_zip
        mode = "setup" if use_setup else "zip"

        # Fallback to setup_url if zip_url is missing
        if not chosen_url and setup_url and _is_trusted_update_url(setup_url):
            chosen_url = setup_url
            chosen_sha = sha256_setup
            mode = "setup"

        if not chosen_url or not _is_trusted_update_url(chosen_url):
            with self._lock:
                self._running = False
            return {
                "ok": False,
                "error": "Sadece resmi GitHub HTTPS indirme bağlantıları kabul edilir.",
            }

        self._set(
            state="downloading",
            percent=0,
            downloaded_mb=0.0,
            total_mb=0.0,
            speed_mbps=0.0,
            mode=mode,
            version=latest_version,
            message="İndirme başlatılıyor...",
            error=None,
        )

        t = threading.Thread(
            target=self._worker,
            args=(chosen_url, mode, latest_version, chosen_sha, on_ready_to_quit),
            daemon=True,
            name="PerixisHybridUpdater",
        )
        t.start()
        return {"ok": True, "mode": mode}

    def _worker(
        self,
        url: str,
        mode: str,
        latest_version: str,
        expected_sha256: str | None,
        on_ready_to_quit: Callable[[], None] | None,
    ) -> None:
        try:
            work_dir = Path(tempfile.gettempdir()) / "perixis_update"
            if work_dir.exists():
                shutil.rmtree(work_dir, ignore_errors=True)
            work_dir.mkdir(parents=True, exist_ok=True)

            target_file = work_dir / ("Perixis-Setup.exe" if mode == "setup" else "Perixis-Update.zip")
            req = urllib.request.Request(url, headers={"User-Agent": f"Perixis/{APP_VERSION}"})

            total_downloaded = 0
            start_ts = time.monotonic()
            with urllib.request.urlopen(req, timeout=90) as resp, open(target_file, "wb") as out:
                final_url = resp.geturl()
                if not _is_trusted_update_url(final_url):
                    raise ValueError("Güvenilir olmayan yönlendirme adresi engellendi.")
                if getattr(resp, "status", 200) != 200:
                    raise ValueError(f"Sunucu hatası (HTTP {getattr(resp, 'status', '?')}).")
                content_length = int(resp.headers.get("Content-Length") or 0)
                total_mb = round(content_length / (1024 * 1024), 1) if content_length > 0 else 0.0
                self._set(total_mb=total_mb, message="Güncelleme indiriliyor...")

                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total_downloaded += len(chunk)
                    if total_downloaded > MAX_UPDATE_BYTES:
                        raise ValueError("Güncelleme paketi izin verilen maksimum boyutu aşıyor.")
                    out.write(chunk)

                    elapsed = max(0.05, time.monotonic() - start_ts)
                    speed = round((total_downloaded / (1024 * 1024)) / elapsed, 1)
                    dl_mb = round(total_downloaded / (1024 * 1024), 1)
                    # Reserve 0..85% for download, 85..95% for verify/extract, 95..100% for handoff
                    if content_length > 0:
                        pct = min(85, int((total_downloaded / content_length) * 85))
                    else:
                        pct = min(80, int(dl_mb * 2))
                    self._set(
                        percent=pct,
                        downloaded_mb=dl_mb,
                        total_mb=total_mb,
                        speed_mbps=speed,
                    )

            # Verify SHA-256 if published in release notes
            if expected_sha256:
                self._set(state="verifying", percent=88, message="Dosya bütünlüğü doğrulanıyor (SHA-256)...")
                actual_sha = _compute_sha256(target_file)
                if actual_sha != expected_sha256.lower():
                    raise ValueError("SHA-256 doğrulaması başarısız! İndirilen dosya bozuk olabilir.")

            install_dir = Path(sys.executable).parent
            exe_path = Path(sys.executable)

            if mode == "setup":
                self._set(state="applying", percent=96, message="Güncelleme uygulanıyor, yeniden başlatılıyor...")
                _write_just_updated_marker(APP_VERSION, latest_version or "yeni")
                _launch_silent_setup_updater(target_file, install_dir, exe_path, work_dir)
            else:
                self._set(state="extracting", percent=90, message="Paket hazırlanıyor...")
                extract_dir = work_dir / "extracted"
                extract_dir.mkdir(parents=True, exist_ok=True)
                _safe_extract_zip(target_file, extract_dir)

                source_dir = None
                for candidate in extract_dir.rglob("Perixis.exe"):
                    source_dir = candidate.parent
                    break
                if source_dir is None:
                    raise ValueError("İndirilen pakette Perixis.exe bulunamadı.")

                self._set(state="applying", percent=96, message="Güncelleme uygulanıyor, yeniden başlatılıyor...")
                _write_just_updated_marker(APP_VERSION, latest_version or "yeni")
                _launch_zip_mirror_updater(source_dir, install_dir, exe_path, work_dir)

            self._set(percent=100)
            if callable(on_ready_to_quit):
                threading.Timer(0.45, on_ready_to_quit).start()
        except Exception as exc:
            self._set(
                state="error",
                message=f"Güncelleme başarısız: {exc}",
                error=str(exc),
            )
            with self._lock:
                self._running = False


# Global singleton update session used by main.py API
update_session = HybridUpdateSession()


def download_and_launch_updater(download_url: str) -> dict[str, Any]:
    """Legacy synchronous wrapper retained for backwards compatibility."""
    return update_session.start(
        setup_url=download_url if download_url.lower().endswith(".exe") else None,
        zip_url=download_url if download_url.lower().endswith(".zip") else None,
    )
