<div align="center">

<img src="ui/assets/perixis_logo.png" alt="Perixis Logo" width="96" />

# Perixis

**Headset, mouse, keyboard, and gamepad — all controlled from one lightweight app.**

[🇹🇷 Türkçe](README.md) · **🇬🇧 English**

Tired of running separate bloated vendor drivers for every single peripheral on Windows? Perixis brings your headset, mouse, keyboard, and gamepad controls into one clean, fast, open-source desktop app.

<br/>

[![Download for Windows](https://img.shields.io/badge/Download_for_Windows_(Setup)-v3.1.1-22c55e?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/ShaaRexx/Perixis/releases/latest/download/Perixis-Setup.exe)

<sub>Run <strong>Perixis-Setup.exe</strong> to install cleanly (no admin required, automatic updates built-in). · <a href="https://github.com/ShaaRexx/Perixis/releases/latest/download/Perixis-Windows.zip">Download Portable ZIP</a></sub>

</div>

---

## Screenshots

<div align="center">

<img src="docs/screenshots/perixis-overview.png" alt="Perixis — Overview" width="100%" />

<sub><strong>Command Overview:</strong> Live status of all connected peripherals, quick actions, and one-click profile switching</sub>

<br/><br/>

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/perixis-headset.png" alt="Perixis — Headset Control" width="100%" /><br/>
      <sub><strong>Headset Panel</strong> — 10-band hardware EQ, dual-zone RGB & Sidetone</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/perixis-mouse.png" alt="Perixis — Mouse Control" width="100%" /><br/>
      <sub><strong>Mouse Panel</strong> — 4-stage DPI, up to 8K Hz Polling, LOD & Macros</sub>
    </td>
  </tr>
</table>

<br/>

<img src="docs/screenshots/perixis-mixer.png" alt="Perixis — Studio Audio Mixer" width="100%" />

<sub><strong>Vertical Studio Audio Mixer:</strong> Control master output, microphone, and per-app volumes (Spotify, Discord, Chrome, games) in one place</sub>

</div>

---

## Key Features

- **Unified Peripheral Control:** Auto-detects supported headsets, mice, keyboards, and gamepads. Unknown USB devices can be added manually in **Device Discovery**.
- **Vertical Studio Audio Mixer:** Adjust master volume, mic, and individual app volumes without Alt-Tabbing to Windows Sound settings.
- **Mouse Macro Studio:** Bind custom key combos, clicks, and delays to Mouse 4 / Mouse 5 / Middle Click.
- **Profiles & Auto Game Detection:** Automatically switches to FPS mode (footstep EQ, high polling rate, Win-Key lock) when games launch, and restores when closed. Export/import profiles as JSON.
- **Live Taskbar Battery Icons & Quick Flyout:** Optional numeric battery % icons in the Windows taskbar for wireless devices, plus a mini quick-control popup on tray left-click.
- **Dark / Light Themes + 7 Accents & TR/EN Languages:** Pure black OLED Dark theme or crisp Light theme, switchable between Turkish and English in Settings.
- **One-Click Cumulative Auto-Updater:** Updates straight to the latest GitHub release while keeping your settings intact.

---

## Update fix in 3.1.1

Legacy shortcut entries no longer block pre-update backups. Disabled shortcuts stay disabled. Separate messages explain incompatible settings, permission errors and low disk space.

If an older version stops at backup, exit Perixis from the system tray and keep a copy of %APPDATA%\Perixis\config.json. For installed copies, run the new installer. For portable copies, keep the old folder as a backup and extract the new ZIP to an empty folder.

## What’s new in 3.1.0

- Apply Logitech G733 EQ bands and presets, and save three EQ settings per supported headset.
- Wraith W1 Freestyle now tracks the active DPI stage live and waits for delayed receiver responses when confirming sensor and polling changes.
- Search the support catalog by model, USB ID or feature. More product images and body colors are available.
- Test simultaneous key presses and measure XInput stick offset. Improved 8BitDo Ultimate 2C wireless receiver detection.
- Edit macro steps, preview profile changes and optionally prioritize the foreground app.
- Limit diagnostics to one device. Reduced redundant battery queries and improved tray window shutdown.

## Device additions in 3.0.0

| Devices | Available controls |
| --- | --- |
| Keychron Q1 V2, Q2 and Q3 (ANSI, ISO and knob variants) | Windows key lock and media controls |
| ROCCAT Kone XTD, EMP, Pure, Pure Optical Black, Pure SE and Glorious Model O, O-, D | Windows pointer speed and precision |
| Jabra Evolve 20, 65, Evolve2 65, 85 and Plantronics GameCom 780 | Volume and mute on matched Windows speaker and mic endpoints |
| Turtle Beach Recon and Stealth Ultra, Nacon Pro Compact and GC-100/XF, PowerA Enhanced Wired, FUSION Pro 4 and MOGA XP-Ultra, PDP Victrix Pro BFG Wired | Vibration and live input testing on active XInput connections |

We checked these 35 USB IDs against reference data and simulated devices. Available controls depend on the connection. With multiple controllers, XInput slots may appear separately. Choose **Start test** to see buttons, trigger levels and raw stick values. Testing stops when you switch windows or after 60 seconds.

**USB identities and input data** · [QMK](https://github.com/qmk/qmk_firmware/tree/master/keyboards/keychron) · [libratbag](https://github.com/libratbag/libratbag/tree/master/data/devices) · [USB IDs](https://github.com/usbids/usbids/blob/master/usb.ids) · [Linux USB Audio](https://github.com/torvalds/linux/blob/master/sound/usb/quirks.c) · [Linux xpad](https://github.com/torvalds/linux/blob/master/drivers/input/joystick/xpad.c) · [XInput](https://learn.microsoft.com/en-us/windows/win32/api/xinput/ns-xinput-xinput_gamepad)

Use **Overview** to sync supported lights. In **Settings**, view battery history and back up your preferences to a .perixis file. Battery history and Windows startup registration stay on this PC.

## Supported Devices

| Category | Supported Models / Families |
| :--- | :--- |
| **Headsets** | Logitech G733 LIGHTSPEED (full hardware EQ/RGB/battery), ATK Neptune N9 / N9 V2 / Mercury M1, VXE Siren V1, MCHOSE V9/S9, Wraith EVA/Sense, ASUS ROG / TUF (Strix Go, Delta, Pelta, Fusion), SteelSeries Arctis / Nova, HyperX Cloud Flight / II / III / Alpha, Corsair Void / HS70 / HS80 / Virtuoso, Razer BlackShark / Barracuda, Havit Gamenote |
| **Mice** | Wraith W1 Freestyle (PAW3950 8K full control), ASUS ROG / TUF (Harpe Ace, Gladius III, Keris, Chakram, Spatha, Omni), ATK F1 / X1 / Z1, Scyrox V8, Ninjutso Sora V2, VXE Mad R / R1, VGN Dragonfly F1, Lamzu Atlantis / Thorn / Maya, WLmouse Beast X, Pulsar X2, MCHOSE, Zaopin, Endgame Gear, Darmoshark M3, Logitech G Pro X Superlight 1/2, G305, G502 X, G703 |
| **Keyboards** | Gamepower, Monster Pusat, Rampage, GameBooster, James Donkey, Redragon, ASUS ROG / TUF (Azoth, Falchion, Scope), Wraith W75, Wooting, Fantech HE68, ATK / Madlions, and manually added USB keyboards |
| **Gamepads** | Sony DualSense (PS5) / Edge & DualShock 4 (USB Lightbar RGB), Xbox Series / One / 360, Flydigi, 8BitDo, GameSir, BigBig Won, Fantech, Monster Pusat, EasySMX, GuliKit |

---

## Request a Device or Report a Bug

Want your mouse, headset, keyboard, or gamepad added — or spotted a bug?
Open a quick ticket on our **[GitHub Issues](https://github.com/ShaaRexx/Perixis/issues/new/choose)** page! For new devices, you can copy the **HID Report** directly inside Perixis (*Device Discovery → Copy HID Report*) and paste it into the **New Device Request** form.

---

## Build from Source

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

To build `Perixis.exe` & `Perixis-Windows.zip`:
```powershell
.\build_exe.ps1
```

## Adding a device

- Shared device behavior lives in `devices/categories/`, Windows controls and USB fallbacks in `devices/generic/`, and shared communication code in `devices/protocols/`. Keep vendor and model drivers in `devices/brands/`.
- Start with a panel in `ui/js/categories/` and controls in `ui/js/components/`. If a model needs its own panel, add it under `ui/js/brands/` and register it in `ui/js/core/panels.js`. Declare deferred panels with a `module-*` template in `ui/index.html`. Use `renderDeviceHero` for product images and `renderDeviceLayout` for settings cards.
- Declare each new control ID in its category under `ui/js/layout/templates/`. Set the driver capability with `requires`, ascending reading order with `priority` and the preferred slot with `preferredPosition`. Supply the matching card body and working event handler in the renderer. A capability alone creates no button.
- `XS` attaches a setting to its `group`. An `S` card can specify `stackUnder`. Use `M` for normal cards, `L` for large panels, and `Full` for a whole row. The macro editor loads last when near the viewport. Run `node tests/layout.js` for example combinations.
- Edit the relevant JSON file in `devices/catalog/`. Give each entry a unique `order` to preserve scan priority. Increment `version.txt` and run `python scripts/build_catalog.py`. The app and updater both use the generated `devices/catalog.json`. Run `python scripts/build_catalog.py --check` to verify it without writing.

## License

Released under the [MIT License](LICENSE).
