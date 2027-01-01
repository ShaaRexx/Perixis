"""Separate Windows taskbar/tray live battery percentage icons with standard category glyphs.

Renders crisp 64x64 icons showing a standard device silhouette (headset, mouse,
keyboard, gamepad) above the live battery percentage so users can instantly tell
which peripheral each tray battery indicator belongs to.
"""
from __future__ import annotations

import ctypes
import threading
import uuid
from typing import Callable

import pystray
from PIL import Image, ImageDraw, ImageFont

try:
    from pystray._util import win32 as _pystray_win32
except Exception:
    _pystray_win32 = None

NIF_GUID = 0x00000020
PERIXIS_TRAY_NAMESPACE = uuid.UUID("7a4c9f10-3c4b-4d8a-9b62-5e1f8c2a4d01")


def _make_win32_guid(stable_key: str):
    """Build a deterministic Windows GUID so Windows 11 treats each tray icon independently."""
    if _pystray_win32 is None:
        return None
    u = uuid.uuid5(PERIXIS_TRAY_NAMESPACE, stable_key)
    d1, d2, d3 = u.fields[0], u.fields[1], u.fields[2]
    d4 = (ctypes.c_ubyte * 8)(*u.bytes[8:])
    return _pystray_win32.NOTIFYICONDATAW.GUID(d1, d2, d3, d4)


class GuidTrayIcon(pystray.Icon):
    """pystray.Icon subclass with a stable per-icon Win32 GUID (independent taskbar pinning)."""

    def __init__(self, name: str, *args, guid_key: str | None = None,
                 on_devices_changed: Callable[[], None] | None = None, **kwargs):
        super().__init__(name, *args, **kwargs)
        self._win32_guid = _make_win32_guid(guid_key or name)

        # Only the main top-level tray window listens for WM_DEVICECHANGE.
        # The window procedure must never block on a HID read.
        if on_devices_changed and hasattr(self, "_message_handlers"):
            def device_event(event, _data):
                if event in (0x0007, 0x8000, 0x8004):  # nodes changed, arrival, removal
                    on_devices_changed()
                return 1

            self._message_handlers[0x0219] = device_event

    def _message(self, code, flags, **kwargs):
        if _pystray_win32 is not None and self._win32_guid is not None:
            _pystray_win32.Shell_NotifyIcon(
                code,
                _pystray_win32.NOTIFYICONDATAW(
                    cbSize=ctypes.sizeof(_pystray_win32.NOTIFYICONDATAW),
                    hWnd=self._hwnd,
                    uID=0,
                    uFlags=flags | NIF_GUID,
                    guidItem=self._win32_guid,
                    **kwargs,
                ),
            )
            return
        super()._message(code, flags, **kwargs)


def _load_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _draw_category_glyph(draw: ImageDraw.ImageDraw, category: str) -> None:
    """Draw a high-contrast standard white mini-icon in the top band (y: 7..22)."""
    fg = (244, 244, 245, 255)
    cat = (category or "").lower()
    if cat == "headset":
        # Headband arc + left/right earcups
        draw.arc((20, 7, 44, 25), start=180, end=360, fill=fg, width=3)
        draw.rounded_rectangle((17, 14, 23, 23), radius=2, fill=fg)
        draw.rounded_rectangle((41, 14, 47, 23), radius=2, fill=fg)
    elif cat == "mouse":
        # Rounded mouse body + center scroll wheel tick
        draw.rounded_rectangle((24, 7, 40, 23), radius=7, outline=fg, width=3)
        draw.line((32, 10, 32, 15), fill=fg, width=2)
    elif cat == "keyboard":
        # Wide keyboard outline + key dots
        draw.rounded_rectangle((14, 9, 50, 22), radius=3, outline=fg, width=2)
        for x in (19, 25, 31, 37, 43):
            draw.rectangle((x, 13, x + 2, 15), fill=fg)
        draw.rectangle((22, 18, 42, 19), fill=fg)
    elif cat == "gamepad":
        # Controller silhouette + D-pad / buttons
        draw.rounded_rectangle((15, 9, 49, 22), radius=6, outline=fg, width=2)
        draw.line((21, 15, 27, 15), fill=fg, width=2)
        draw.line((24, 12, 24, 18), fill=fg, width=2)
        draw.ellipse((39, 12, 43, 16), fill=fg)
        draw.ellipse((35, 15, 39, 19), fill=fg)


def render_battery_badge_image(
    percent: int | None,
    charging: bool = False,
    category: str = "",
) -> Image.Image:
    """Draw a high-contrast 64x64 category + numeric battery percentage icon."""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if percent is None:
        bg_outline = (113, 113, 122, 255)
        text_color = (161, 161, 170, 255)
        label = "--"
    elif charging:
        bg_outline = (56, 189, 248, 255)
        text_color = (56, 189, 248, 255)
        label = str(min(100, max(0, int(percent))))
    elif percent <= 15:
        bg_outline = (239, 68, 68, 255)
        text_color = (248, 113, 113, 255)
        label = str(int(percent))
    elif percent <= 35:
        bg_outline = (245, 158, 11, 255)
        text_color = (251, 191, 36, 255)
        label = str(int(percent))
    else:
        bg_outline = (34, 197, 94, 255)
        text_color = (74, 222, 128, 255)
        label = str(min(100, int(percent)))

    # Rounded dark OLED badge with status border
    draw.rounded_rectangle(
        (2, 2, 62, 62),
        radius=14,
        fill=(9, 11, 15, 255),
        outline=bg_outline,
        width=3,
    )

    # Top standard device category icon (headset / mouse / keyboard / gamepad)
    _draw_category_glyph(draw, category)

    # Crisp centered percentage digits below the icon
    font_size = 21 if len(label) >= 3 else 25
    font = _load_bold_font(font_size)
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (64 - tw) // 2
    ty = 25 + (24 - th) // 2 - bbox[1]
    draw.text((tx, ty), label, fill=text_color, font=font)

    # Bottom thin fill bar
    if percent is not None:
        bar_w = max(4, round((min(100, max(0, percent)) / 100.0) * 44))
        draw.rounded_rectangle((10, 53, 54, 57), radius=2, fill=(39, 39, 42, 255))
        draw.rounded_rectangle((10, 53, 10 + bar_w, 57), radius=2, fill=bg_outline)

    return img


class BatteryTrayIcon:
    """Manages an individual live numeric battery tray icon for one wireless device."""

    def __init__(
        self,
        name: str,
        label_prefix: str,
        on_click: Callable[[], None],
        category: str = "",
    ):
        self.name = name
        self.label_prefix = label_prefix
        self.on_click = on_click
        self.category = category
        self._icon: pystray.Icon | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._last_state: tuple[int | None, bool] = (None, False)

    def start(self, percent: int | None = None, charging: bool = False) -> None:
        if self._running:
            self.update(percent, charging)
            return
        self._running = True
        self._last_state = (percent, charging)

        def _run():
            menu = pystray.Menu(
                pystray.MenuItem("Perixis'i Aç", lambda _i, _m: self.on_click(), default=True),
            )
            initial = self._last_state
            title = self._format_title(*initial)
            icon = GuidTrayIcon(
                self.name,
                render_battery_badge_image(*initial, self.category),
                title,
                menu,
                guid_key=self.name,
            )
            self._icon = icon
            try:
                if self._last_state != initial:
                    icon.icon = render_battery_badge_image(*self._last_state, self.category)
                    icon.title = self._format_title(*self._last_state)
                if self._running:
                    icon.run()
            finally:
                self._running = False
                self._icon = None

        self._thread = threading.Thread(target=_run, name=f"BatTray-{self.name}", daemon=True)
        self._thread.start()

    def _format_title(self, percent: int | None, charging: bool) -> str:
        if percent is None:
            return f"{self.label_prefix}: Beklemede"
        suffix = " (Şarj Oluyor)" if charging else ""
        return f"{self.label_prefix}: %{percent}{suffix}"

    def update(self, percent: int | None, charging: bool = False) -> None:
        if not self._running:
            return
        if (percent, charging) == self._last_state:
            return
        self._last_state = (percent, charging)
        if self._icon is None:
            return
        try:
            self._icon.icon = render_battery_badge_image(percent, charging, self.category)
            self._icon.title = self._format_title(percent, charging)
        except Exception:
            pass

    def stop(self) -> None:
        self._running = False
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=0.5)
