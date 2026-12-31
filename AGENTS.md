# Perixis — Codex Agent Instructions (`AGENTS.md`)

Welcome to **Perixis**, an open-source, lightweight Windows desktop peripheral control center for headsets, esports mice, keyboards, and gamepads.

## Project Architecture
- **Runtime:** Python 3.12–3.14 (`.\.venv\Scripts\python.exe`) + `pywebview` (Edge WebView2) + `hidapi` (`hid`) + `pycaw` / `comtypes` + `pystray` + `Pillow` + `psutil`.
- **Entry Point & JS Bridge:** `main.py` (`GearHubAPI` exposed to `window.pywebview.api`, tray icon, mini flyout, hotkeys, macros, audio watcher).
- **Core Modules (`core/`):**
  - `scanner.py`: `DeviceManager` — USB HID scanning, `is_internal_laptop_hid()` filter, catalog & smart brand detection, update self-healing (`last_seen_version`), hidden device management, `discover_unknown_devices()`.
  - `config_manager.py`: Thread-safe `%APPDATA%\Perixis\config.json` persistence (profiles, custom devices, hidden devices, macros, hotkeys, per-headset settings, TR/EN auto-detected language, theme/accent).
  - `audio_manager.py`: Windows CoreAudio mixer & device switcher. **CRITICAL:** ALL COM / `pycaw` / `IPolicyConfig` calls MUST execute on `_AUDIO_STA` (single dedicated COM STA thread) and device change notifications use `RegNotifyChangeKeyValue` on `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio` — **NEVER** register `pycaw` `IMMNotificationClient` COM callbacks (they crash with `0xC0000005` / `0xC0000409` on Python 3.14 x64).
  - `profiles.py`: `ProfileEngine` — applies profiles universally across all connected headsets, mice (`WraithW1`, `CompxMouse`, `AsusRogMouse`, `LogitechGMouse`), and global `WinKeyBlocker`.
  - `monitor.py`: `BackgroundMonitor` — live battery polling (via lightweight `get_battery()`), low-battery alerts, and automatic game/app profile switching.
  - `updater.py` & `catalog_updater.py`: Hybrid GitHub Releases auto-updater (`APP_VERSION` lives in `core/catalog_updater.py`), SHA-256 verification, Inno Setup `/VERYSILENT` + Portable ZIP support, and version-prioritized catalog loader.
  - `hotkeys.py`, `macro_engine.py`, `battery_tray.py`, `app_scanner.py`: Global hotkeys, mouse macros (`WH_MOUSE_LL`), independent taskbar battery % icons (`GuidTrayIcon`), and installed app icon scanner.
- **Device Drivers (`devices/`):**
  - `logitech_g733.py`: Logitech G733 LIGHTSPEED (HID++ 2.0 battery, dual-zone RGB, 10-band hardware EQ, sidetone).
  - `wraith_w1.py`: Wraith W1 Freestyle (PAW3950 8K, 4-stage DPI, LOD, Motion Sync, Debounce, Sleep, live battery).
  - `compx_mouse.py`: Compx / ATK / VXE / Scyrox / Lamzu / WLmouse / Pulsar / MCHOSE / Zaopin / Endgame Gear esports mice (multi-pipe `0xFF02`/`0xFF04`/`0xFF05` fallback + EEPROM/battery caching; rejects wireless keyboards with `>=2` keyboard interfaces like `0x3554:0xFA09`).
  - `asus_mouse.py`: 26+ ASUS ROG / TUF mice + ROG Omni Receiver (`0x0B05:0x1ACE`), excluding internal laptop PIDs (`0x19B6` etc.).
  - `headset_family.py`: Multi-brand headsets (SteelSeries Arctis/Nova, HyperX, Corsair, Razer, Wraith/ATK Neptune N9 `0x373B:0x1204`, MCHOSE V9, VXE Siren V1, ASUS ROG/TUF including Fusion 300 `0x0B05:0x1859`).
  - `gamepad_family.py`: Sony DualSense / DS4 (rumble, USB Lightbar RGB, Adaptive Triggers, Player LEDs), Xbox, Flydigi, 8BitDo, GameSir, BigBig Won, Fantech, Monster Pusat, EasySMX, GuliKit.
  - `generic_keyboard.py` & `generic_usb.py`: `WinKeyBlocker`, media keys, `classify_hid_category()`, `probe_usb_protocol()`, `GenericUSBDevice`.
  - `catalog.json`: Bundled USB device catalog (bump `"version"` whenever adding entries so newer bundled catalog beats any cached `%APPDATA%\Perixis\catalog.json`).
- **Frontend UI (`ui/`):**
  - Vanilla HTML/CSS/JS (`index.html`, `flyout.html`, `style.css`, `app.js`, `js/i18n.js`, `js/colorways.js`, `js/mixer.js`, `js/macros.js`).
  - **Design Aesthetic:** Minimalist **OLED Carbon Glassmorphic** (pure `#000000` dark / crisp `#FFFFFF` light + 7 accent themes). Keep topbar headers clean (no verbose subtitle paragraphs). Never add placebo/non-working hardware buttons.
  - **Product Visuals (`ui/assets/`):** Every device uses either its dedicated studio 3D render (`g733-*`, `wraith-w1-*`, `gamepower-kb-*`, `asus-fusion-300-*`, `atk-n9-dark.jpg`) or its category studio 3D render (`studio-headset-*`, `studio-mouse-*`, `studio-keyboard-*`, `studio-gamepad-*`) in `getDeviceAsset()`. Never reference a missing asset file.
  - **100% TR / EN Localization:** Every user-facing string must work in both Turkish (`tr`) and English (`en`) via `I18N_DICT` / `TR_TO_EN_EXACT` in `ui/js/i18n.js`.

## Verification & Build Commands (Windows PowerShell)
Always run tests and JS syntax checks after edits:
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check ui\app.js
node --check ui\js\i18n.js
node --check ui\js\colorways.js
node --check ui\js\mixer.js
node --check ui\js\macros.js
```

Local executable build (only when needed; stop running `Perixis.exe` first):
```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm Perixis.spec
```

## Guardrails
- **NEVER** blindly write guessed/undocumented register bytes to unknown USB MCU/EEPROM addresses (risk of bricking user hardware).
- **NEVER** push git commits or release tags (`v*`) unless explicitly instructed — GitHub Actions (`.github/workflows/release.yml`) builds and publishes public releases automatically on `v*` tags.
- Keep `tests/test_perixis.py` updated with regression tests for every bug fix or new device/feature.
