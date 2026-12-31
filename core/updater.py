"""Verified Perixis releases, portable file updates and silent setup."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

from core.catalog_updater import APP_VERSION

# Official GitHub repository for Perixis releases & live catalog updates
DEFAULT_GITHUB_REPO = "ShaaRexx/Perixis"

RELEASE_URL = r"https://github\.com/ShaaRexx/Perixis/releases/download/[vV]?(\d+(?:\.\d+){1,3})/(Perixis-Setup\.exe|Perixis-Windows\.zip)"
MAX_FILES = 12000
MAX_EXPANDED = 1024 * 1024 * 1024
MAX_UPDATE_BYTES = 250 * 1024 * 1024  # 250 MB safety cap


def _appdata_dir() -> Path:
    d = Path(os.environ.get("APPDATA", Path.home())) / "Perixis"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _parse_ver(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", tag or "0")
    return tuple(int(n) for n in nums) if nums else (0,)


def _is_trusted_github_url(url: str) -> bool:
    return isinstance(url, str) and bool(re.fullmatch(RELEASE_URL, url))


def _test_feed_enabled() -> bool:
    return os.environ.get("PERIXIS_ALLOW_LOCAL_UPDATES") == "1"


def _local_feed_path() -> Path:
    return _appdata_dir() / "local_update_feed.json"


def _is_trusted_update_url(url: str) -> bool:
    return _is_trusted_github_url(url) or (
        _test_feed_enabled() and isinstance(url, str)
        and bool(re.fullmatch(r"http://127\.0\.0\.1(?::[0-9]{1,5})?/[\w./-]+", url))
        and _local_feed_path().is_file()
    )


def _valid_package(url: str | None, mode: str, version: str, digest: str | None) -> bool:
    if not (_is_trusted_update_url(url) and isinstance(digest, str)
            and re.fullmatch("[a-fA-F0-9]{64}", digest)
            and isinstance(version, str) and len(version) <= 40 and re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}", version)
            and _parse_ver(version) > _parse_ver(APP_VERSION)):
        return False
    match = re.fullmatch(RELEASE_URL, url)
    return not match or (match[1] == version and match[2].endswith(".exe" if mode == "setup" else ".zip"))


def _asset_redirect(url: str) -> bool:
    return bool(re.fullmatch(r"https://(?:objects|release-assets)\.githubusercontent\.com/[^\s]+", url))


class _ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not ((_is_trusted_github_url(req.full_url) or _asset_redirect(req.full_url))
                and _asset_redirect(newurl)):
            raise ValueError("GitHub")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_release(req, timeout):
    return urllib.request.build_opener(_ReleaseRedirect()).open(req, timeout=timeout)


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
    """Validate Windows paths and expansion limits before creating any files."""
    root = dest_dir.resolve()
    if zip_path.stat().st_size > MAX_UPDATE_BYTES:
        raise ValueError("ZIP size")
    if dest_dir.is_symlink() or dest_dir.is_junction() or (root.exists() and any(root.iterdir())):
        raise ValueError("ZIP destination")
    with zipfile.ZipFile(zip_path) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_FILES:
            raise ValueError("ZIP count")
        seen = set()
        total = 0
        for item in entries:
            parts = item.orig_filename.removesuffix("/").split("/")
            kind = stat.S_IFMT(item.external_attr >> 16)
            total += item.file_size
            if (kind not in (0, stat.S_IFDIR, stat.S_IFREG) or item.external_attr & 0x400
                    or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    or item.flag_bits & 1 or item.file_size > MAX_UPDATE_BYTES
                    or total > MAX_EXPANDED or item.file_size > 250 * max(1, item.compress_size)
                    or len(parts) > 32 or len(item.orig_filename) > 512
                    or any(not p or p.endswith((".", " ")) or re.search(r'[\\:*?"<>|\x00-\x1f]', p)
                           or re.fullmatch(r"(?i)(con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])", p.split(".")[0].strip())
                           for p in parts)):
                raise ValueError("ZIP")
            target = root.joinpath(*parts)
            if target in seen or not target.resolve().is_relative_to(root):
                raise ValueError("ZIP path")
            seen.add(target)
        for item in entries:
            target = root / item.filename
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item) as src, target.open("xb") as out:
                shutil.copyfileobj(src, out, 65536)
                if out.tell() != item.file_size:
                    raise ValueError("ZIP size")


def is_setup_installation(install_dir: Path | None = None) -> bool:
    """Return True when Perixis was installed via Perixis-Setup.exe (Inno Setup)."""
    target_dir = install_dir
    if target_dir is None:
        if not getattr(sys, "frozen", False):
            return False
        target_dir = Path(sys.executable).parent
    return (target_dir / "unins000.exe").exists()


def consume_just_updated_marker() -> dict[str, Any] | None:
    """A successful supervisor passes the receipt only to the launched process."""
    receipt = os.environ.pop("PERIXIS_UPDATE_RECEIPT", None)
    marker = _appdata_dir() / "just_updated.json"
    try:
        raw = receipt or marker.read_text(encoding="utf-8")
        marker.unlink(missing_ok=True)
        data = json.loads(raw)
        if (isinstance(data, dict) and data.get("to") == APP_VERSION
                and isinstance(data.get("from"), str)
                and re.fullmatch(r"\d+(?:\.\d+){1,3}", data["from"])
                and _parse_ver(data["from"]) < _parse_ver(APP_VERSION)):
            return data
    except (OSError, ValueError, RecursionError):
        pass
    return None


def check_for_updates(github_repo: str) -> dict[str, Any]:
    """Check GitHub Releases for a newer version."""
    if github_repo != DEFAULT_GITHUB_REPO:
        return {"ok": False, "update_available": False, "error": DEFAULT_GITHUB_REPO}
    # Local developer update test feed (auto-cleans itself once updated)
    feed_path = _local_feed_path() if _test_feed_enabled() else None
    if feed_path and feed_path.exists():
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

    repo = DEFAULT_GITHUB_REPO
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        req = urllib.request.Request(
            api_url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"Perixis/{APP_VERSION}",
            },
        )
        with _open_release(req, timeout=10) as resp:
            if resp.geturl() != api_url:
                raise ValueError("GitHub")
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
            if not _is_trusted_github_url(candidate) or candidate.rsplit("/", 2)[1:] != [tag, asset["name"]]:
                continue
            if name.endswith(".exe") and "setup" in name and not setup_url:
                setup_url = candidate
            elif name.endswith(".zip") and not zip_url:
                zip_url = candidate

        use_setup = is_setup_installation()
        if is_newer and not _valid_package(
            setup_url if use_setup else zip_url, "setup" if use_setup else "zip", latest_ver,
            sha_map.get("perixis-setup.exe" if use_setup else "perixis-windows.zip"),
        ):
            return {"ok": False, "update_available": False, "error": "GitHub / SHA-256"}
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
            "html_url": f"https://github.com/{repo}/releases",
        }
    except Exception as exc:
        return {"ok": False, "update_available": False, "current_version": APP_VERSION, "error": str(exc)}


def _ps_quote(p: Path | str) -> str:
    return "'" + str(p).replace("'", "''") + "'"


_PS_SHA256_HELPER = r"""
function Get-PerixisSha256([string]$Path) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($Path)
    try {
        return ([BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '').ToLowerInvariant())
    } finally {
        $stream.Dispose()
        $sha.Dispose()
    }
}
"""


def _spawn_detached_ps1(ps1_path: Path) -> None:
    env = os.environ.copy()
    env.pop("PSModulePath", None)
    subprocess.Popen(
        [
            str(Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"),
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-WindowStyle",
            "Hidden",
            "-File",
            str(ps1_path),
        ],
        env=env,
        creationflags=(
            subprocess.CREATE_NO_WINDOW
            | subprocess.CREATE_NEW_PROCESS_GROUP
        ),
        close_fds=True,
    )


def _launch_update(work: Path, exe: Path, version: str, apply: str) -> None:
    receipt = json.dumps({"from": APP_VERSION, "to": version})
    script = work / "apply_update.ps1"
    script.write_text(f"""$ErrorActionPreference = 'Stop'
$exe = {_ps_quote(exe)}
$dst = {_ps_quote(exe.parent)}
$parent = Get-Process -Id {os.getpid()} -ErrorAction SilentlyContinue
if ($parent -and !$parent.WaitForExit(30000)) {{ throw 'Timeout' }}
{apply}
$env:PERIXIS_UPDATE_RECEIPT = {_ps_quote(receipt)}
Start-Process -FilePath $exe -WorkingDirectory $dst
Remove-Item -LiteralPath {_ps_quote(work)} -Recurse -Force -ErrorAction SilentlyContinue
""", encoding="utf-8-sig")
    _spawn_detached_ps1(script)


def _launch_silent_setup_updater(setup: Path, exe: Path, work: Path, version: str, digest: str) -> None:
    _launch_update(work, exe, version, _PS_SHA256_HELPER + f"""
$setup = {_ps_quote(setup)}
if ((Get-PerixisSha256 $setup) -ne {_ps_quote(digest)}) {{ throw 'SHA-256' }}
Unblock-File -LiteralPath $setup
$argsLine = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /PERIXISUPDATE=1 /DIR="' + $dst + '"'
$proc = Start-Process -FilePath $setup -ArgumentList $argsLine -Wait -PassThru
if ($proc.ExitCode -ne 0) {{ throw 'Setup' }}
""")


def _portable_copy_script(source: Path) -> str:
    """Only replace manifest files. Never traverse the destination or prune absent files."""
    exe = source / "Perixis.exe"
    internal = source / "_internal"
    files = [p for p in internal.rglob("*") if p.is_file()]
    if not files or not exe.is_file():
        raise ValueError("Perixis.exe / _internal")
    manifest = [{"path": str(p.relative_to(source)), "sha": _compute_sha256(p)}
                for p in [*files, exe]]
    return _PS_SHA256_HELPER + f"""
$src = {_ps_quote(source)}
$manifest = ConvertFrom-Json -InputObject {_ps_quote(json.dumps(manifest))}
""" + r"""
foreach ($entry in $manifest) {
    $from = [IO.Path]::Combine($src, $entry.path)
    $to = $dst
    foreach ($part in $entry.path.Split('\')) {
        $to = [IO.Path]::Combine($to, $part)
        if ((Test-Path -LiteralPath $to) -and
            ((Get-Item -Force -LiteralPath $to).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Reparse point'
        }
    }
    $dir = [IO.Path]::GetDirectoryName($to)
    [IO.Directory]::CreateDirectory($dir) | Out-Null
    $tmp = [IO.Path]::Combine($dir, [IO.Path]::GetRandomFileName())
    [IO.File]::Copy($from, $tmp, $false)
    try {
        if ((Get-PerixisSha256 $tmp) -ne $entry.sha) { throw 'SHA-256' }
        Unblock-File -LiteralPath $tmp
        if ([IO.File]::Exists($to)) {
            $backup = [IO.Path]::Combine($dir, [IO.Path]::GetRandomFileName())
            [IO.File]::Replace($tmp, $to, $backup)
            [IO.File]::Delete($backup)
        } else {
            [IO.File]::Move($tmp, $to)
        }
    } finally {
        [IO.File]::Delete($tmp)
    }
}
"""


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

        use_setup = is_setup_installation()
        chosen_url = setup_url if use_setup else zip_url
        chosen_sha = sha256_setup if use_setup else sha256_zip
        mode = "setup" if use_setup else "zip"

        if not _valid_package(chosen_url, mode, latest_version, chosen_sha):
            with self._lock:
                self._running = False
            return {
                "ok": False,
                "error": "GitHub / SHA-256",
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
        work_dir = None
        try:
            if not _valid_package(url, mode, latest_version, expected_sha256):
                raise ValueError("GitHub / SHA-256")
            work_dir = Path(tempfile.mkdtemp(prefix="perixis_update_"))

            target_file = work_dir / ("Perixis-Setup.exe" if mode == "setup" else "Perixis-Update.zip")
            req = urllib.request.Request(url, headers={"User-Agent": f"Perixis/{APP_VERSION}"})

            total_downloaded = 0
            start_ts = time.monotonic()
            with _open_release(req, timeout=90) as resp, open(target_file, "wb") as out:
                final_url = resp.geturl()
                if final_url != url and not (_is_trusted_github_url(url) and _asset_redirect(final_url)):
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

            self._set(state="verifying", percent=88, message="Dosya bütünlüğü doğrulanıyor (SHA-256)...")
            actual_sha = _compute_sha256(target_file)
            if actual_sha != expected_sha256.lower():
                raise ValueError("SHA-256 doğrulaması başarısız! İndirilen dosya bozuk olabilir.")

            exe_path = Path(sys.executable)

            if mode == "setup":
                self._set(state="applying", percent=96, message="Güncelleme uygulanıyor, yeniden başlatılıyor...")
                _launch_silent_setup_updater(target_file, exe_path, work_dir, latest_version, actual_sha)
            else:
                self._set(state="extracting", percent=90, message="Paket hazırlanıyor...")
                extract_dir = work_dir / "extracted"
                extract_dir.mkdir(parents=True, exist_ok=True)
                _safe_extract_zip(target_file, extract_dir)

                source_dir = extract_dir
                if not (source_dir / "Perixis.exe").is_file():
                    source_dir = extract_dir / "Perixis"
                if not (source_dir / "Perixis.exe").is_file():
                    raise ValueError("İndirilen pakette Perixis.exe bulunamadı.")

                self._set(state="applying", percent=96, message="Güncelleme uygulanıyor, yeniden başlatılıyor...")
                _launch_update(work_dir, exe_path, latest_version, _portable_copy_script(source_dir))

            work_dir = None  # The detached supervisor now owns cleanup.
            self._set(percent=100)
            if callable(on_ready_to_quit):
                threading.Timer(0.45, on_ready_to_quit).start()
        except Exception as exc:
            if work_dir is not None:
                shutil.rmtree(work_dir, ignore_errors=True)
            self._set(
                state="error",
                message=f"Güncelleme başarısız: {exc}",
                error=str(exc),
            )
            with self._lock:
                self._running = False


# Global singleton update session used by main.py API
update_session = HybridUpdateSession()


def download_and_launch_updater(download_url: str, on_ready_to_quit: Callable[[], None] | None = None) -> dict[str, Any]:
    """Legacy callers must also use release metadata retrieved by the backend."""
    release = check_for_updates(DEFAULT_GITHUB_REPO)
    key = "setup_url" if is_setup_installation() else "download_url"
    if not release.get("update_available") or not download_url or download_url != release.get(key):
        return {"ok": False, "error": "GitHub / SHA-256"}
    return update_session.start(
        release["setup_url"], release["download_url"], release["latest_version"],
        release["sha256_setup"], release["sha256_zip"], on_ready_to_quit,
    )
