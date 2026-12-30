"""Separate Windows taskbar/tray live battery percentage icons (Battery Hub style).

Renders crisp numeric battery percentage icons (e.g. '50', '78') directly in the
Windows system tray for wireless peripherals, toggleable from Perixis Settings.
"""
from __future__ import annotations

import threading
from typing import Callable

import pystray
from PIL import Image, ImageDraw, ImageFont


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


def render_battery_badge_image(percent: int | None, charging: bool = False, tag: str = "") -> Image.Image:
    """Draw a high-contrast 64x64 numeric battery percentage icon for the Windows taskbar."""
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
        width=4,
    )

    # Bottom thin fill bar
    if percent is not None:
        bar_w = max(4, round((min(100, max(0, percent)) / 100.0) * 44))
        draw.rounded_rectangle((10, 50, 54, 55), radius=2, fill=(39, 39, 42, 255))
        draw.rounded_rectangle((10, 50, 10 + bar_w, 55), radius=2, fill=bg_outline)

    # Crisp centered percentage digits
    font_size = 24 if len(label) >= 3 else 30
    font = _load_bold_font(font_size)
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (64 - tw) // 2
    ty = (48 - th) // 2 - bbox[1] + 1
    draw.text((tx, ty), label, fill=text_color, font=font)

    return img


class BatteryTrayIcon:
    """Manages an individual live numeric battery tray icon for one wireless device."""

    def __init__(
        self,
        name: str,
        label_prefix: str,
        on_click: Callable[[], None],
    ):
        self.name = name
        self.label_prefix = label_prefix
        self.on_click = on_click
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
            title = self._format_title(percent, charging)
            icon = pystray.Icon(
                self.name,
                render_battery_badge_image(percent, charging),
                title,
                menu,
            )
            self._icon = icon
            try:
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
        if not self._running or self._icon is None:
            return
        if (percent, charging) == self._last_state:
            return
        self._last_state = (percent, charging)
        try:
            self._icon.icon = render_battery_badge_image(percent, charging)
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
