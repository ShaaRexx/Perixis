"""Windows installed applications & games scanner with real icon extraction.

Discovers installed apps and games from Start Menu shortcuts, Desktop shortcuts,
and active user processes, resolves .lnk targets, filters out uninstallers/system
tools, and extracts crisp 32x32 PNG icons (base64 data URIs) via Win32 APIs.
"""
from __future__ import annotations

import base64
import ctypes
import io
import os
import re
import winreg
from ctypes import wintypes
from pathlib import Path
from typing import Any

import comtypes
import comtypes.client
import psutil
from PIL import Image

_SKIP_EXE_PATTERNS = (
    "unins",
    "uninstall",
    "setup",
    "install",
    "update",
    "updater",
    "crash",
    "report",
    "redist",
    "vcredist",
    "dxsetup",
    "helper",
    "launcher_helper",
    "elevation",
    "perixis",
    "cmd.exe",
    "powershell",
    "conhost",
    "explorer.exe",
    "mmc.exe",
    "regedit",
    "taskmgr",
    "msiexec",
    "rundll32",
    "werfault",
    "svchost",
    "service",
    "agent",
    "daemon",
    "broker",
    "host.exe",
    "ctrl.exe",
    "tray.exe",
    "watchdog",
    "telemetry",
    "notifier",
    "background",
)

_SKIP_NAME_PATTERNS = (
    "uninstall",
    "kaldır",
    "remove ",
    "readme",
    "help",
    "manual",
    "documentation",
    "license",
    "website",
)

_CACHE: list[dict[str, Any]] | None = None


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


def _extract_icon_data_uri(exe_path: str, size: int = 32) -> str:
    """Extract the primary icon from a Windows .exe/.ico and return a PNG data URI."""
    if not exe_path or not os.path.isfile(exe_path):
        return ""
    shell32 = ctypes.windll.shell32
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    large_icon = wintypes.HICON()
    count = shell32.ExtractIconExW(exe_path, 0, ctypes.byref(large_icon), None, 1)
    if count <= 0 or not large_icon.value:
        return ""

    hicon = large_icon.value
    hdc = None
    mem_dc = None
    hbmp = None
    try:
        hdc = user32.GetDC(0)
        mem_dc = gdi32.CreateCompatibleDC(hdc)

        bmi = _BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.biWidth = size
        bmi.biHeight = -size  # top-down DIB
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0  # BI_RGB

        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        if not hbmp or not bits.value:
            return ""

        old_bmp = gdi32.SelectObject(mem_dc, hbmp)
        # Draw icon with alpha onto transparent 32-bit DIB (DI_NORMAL = 3)
        user32.DrawIconEx(mem_dc, 0, 0, hicon, size, size, 0, 0, 3)

        buf_len = size * size * 4
        raw = ctypes.string_at(bits.value, buf_len)
        gdi32.SelectObject(mem_dc, old_bmp)

        img = Image.frombuffer("RGBA", (size, size), raw, "raw", "BGRA", 0, 1).copy()
        # If alpha channel is completely zero (legacy 24-bit icon), make non-black pixels opaque
        alpha = img.getchannel("A")
        if alpha.getextrema() == (0, 0):
            rgb_data = list(img.getdata())
            if any((r or g or b) for r, g, b, _ in rgb_data):
                img.putdata([(r, g, b, 255 if (r or g or b) else 0) for r, g, b, _ in rgb_data])
            else:
                return ""

        out = io.BytesIO()
        img.save(out, format="PNG", optimize=True)
        b64 = base64.b64encode(out.getvalue()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    except Exception:
        return ""
    finally:
        if hbmp:
            gdi32.DeleteObject(hbmp)
        if mem_dc:
            gdi32.DeleteDC(mem_dc)
        if hdc:
            user32.ReleaseDC(0, hdc)
        user32.DestroyIcon(hicon)


def _should_skip(exe_name: str, display_name: str) -> bool:
    el = exe_name.lower()
    nl = display_name.lower()
    if not el.endswith(".exe"):
        return True
    if any(p in el for p in _SKIP_EXE_PATTERNS):
        return True
    if any(p in nl for p in _SKIP_NAME_PATTERNS):
        return True
    return False


def _clean_display_name(raw: str, exe_name: str) -> str:
    name = re.sub(r"\s+", " ", (raw or "").strip())
    if not name:
        name = exe_name[:-4] if exe_name.lower().endswith(".exe") else exe_name
    return name


def list_installed_apps(force_refresh: bool = False) -> list[dict[str, Any]]:
    """Return sorted list of installed Windows apps & games with real PNG icons."""
    global _CACHE
    if _CACHE is not None and not force_refresh:
        return _CACHE

    apps_by_exe: dict[str, dict[str, Any]] = {}

    # 1. Resolve Start Menu & Desktop .lnk shortcuts via WScript.Shell
    shortcut_roots = [
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path.home() / "Desktop",
        Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop",
    ]
    try:
        comtypes.CoInitialize()
        shell = comtypes.client.CreateObject("WScript.Shell")
        for root in shortcut_roots:
            if not root.exists():
                continue
            for lnk in root.rglob("*.lnk"):
                try:
                    sc = shell.CreateShortcut(str(lnk))
                    target = (sc.TargetPath or "").strip()
                    if not target or not os.path.isfile(target):
                        continue
                    exe_name = os.path.basename(target)
                    disp = _clean_display_name(lnk.stem, exe_name)
                    if _should_skip(exe_name, disp):
                        continue
                    key = exe_name.lower()
                    if key not in apps_by_exe:
                        icon_loc = (sc.IconLocation or "").split(",")[0].strip()
                        icon_src = icon_loc if (icon_loc and os.path.isfile(icon_loc)) else target
                        apps_by_exe[key] = {
                            "name": disp,
                            "exe": exe_name,
                            "path": target,
                            "icon": _extract_icon_data_uri(icon_src) or _extract_icon_data_uri(target),
                        }
                except Exception:
                    continue
    except Exception:
        pass

    # 2. Scan Windows Uninstall registry for installed games & apps with DisplayIcon (.exe)
    reg_roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, sub in reg_roots:
        try:
            with winreg.OpenKey(hive, sub) as root_key:
                for i in range(winreg.QueryInfoKey(root_key)[0]):
                    try:
                        sk_name = winreg.EnumKey(root_key, i)
                        with winreg.OpenKey(root_key, sk_name) as sk:
                            disp = ""
                            icon_raw = ""
                            try:
                                disp = str(winreg.QueryValueEx(sk, "DisplayName")[0] or "").strip()
                            except OSError:
                                continue
                            try:
                                icon_raw = str(winreg.QueryValueEx(sk, "DisplayIcon")[0] or "").strip()
                            except OSError:
                                continue
                            if not disp or not icon_raw:
                                continue
                            exe_path = icon_raw.split(",")[0].strip().strip('"')
                            if not exe_path.lower().endswith(".exe") or not os.path.isfile(exe_path):
                                continue
                            exe_name = os.path.basename(exe_path)
                            if _should_skip(exe_name, disp):
                                continue
                            key = exe_name.lower()
                            if key not in apps_by_exe:
                                apps_by_exe[key] = {
                                    "name": _clean_display_name(disp, exe_name),
                                    "exe": exe_name,
                                    "path": exe_path,
                                    "icon": _extract_icon_data_uri(exe_path),
                                }
                    except OSError:
                        continue
        except OSError:
            continue

    # 3. Also include currently running user GUI apps (filtering out Windows & background services)
    win_dir = os.environ.get("WINDIR", r"C:\Windows").lower()
    for proc in psutil.process_iter(["name", "exe"]):
        try:
            exe_path = proc.info.get("exe") or ""
            exe_name = proc.info.get("name") or ""
            if not exe_path or exe_path.lower().startswith(win_dir):
                continue
            key = exe_name.lower()
            if key in apps_by_exe:
                continue
            disp = _clean_display_name(Path(exe_name).stem, exe_name)
            if _should_skip(exe_name, disp):
                continue
            if os.path.isfile(exe_path):
                icon = _extract_icon_data_uri(exe_path)
                if icon:
                    apps_by_exe[key] = {
                        "name": disp,
                        "exe": exe_name,
                        "path": exe_path,
                        "icon": icon,
                    }
        except Exception:
            continue

    result = sorted(apps_by_exe.values(), key=lambda x: x["name"].lower())
    _CACHE = result
    return result
