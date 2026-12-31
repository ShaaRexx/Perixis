<div align="center">

<img src="ui/assets/perixis_logo.png" alt="Perixis Logo" width="96" />

# Perixis

**Headset, mouse, keyboard, and gamepad — all controlled from one lightweight app.**

[🇹🇷 Türkçe](README.md) · **🇬🇧 English**

Tired of running separate bloated vendor drivers for every single peripheral on Windows? Perixis brings your headset, mouse, keyboard, and gamepad controls into one clean, fast, open-source desktop app.

<br/>

[![Download for Windows](https://img.shields.io/badge/Download_for_Windows_(Setup)-v2.0.0-22c55e?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/ShaaRexx/Perixis/releases/latest/download/Perixis-Setup.exe)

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

## Supported Devices

| Category | Supported Models / Families |
| :--- | :--- |
| **Headsets** | Logitech G733 LIGHTSPEED (full hardware EQ/RGB/battery), SteelSeries Arctis / Nova, HyperX Cloud Flight / II / III / Alpha, Corsair Void / HS70 / HS80 / Virtuoso, Razer BlackShark / Barracuda |
| **Mice** | Wraith W1 Freestyle (PAW3950 8K full control), ATK F1, Scyrox V8, Ninjutso Sora V2, VXE Mad R / R1, VGN Dragonfly F1, Lamzu Atlantis / Thorn / Maya, WLmouse Beast X, Pulsar X2, Darmoshark M3, Logitech G Pro X Superlight 1/2, G305, G502 X, G703 |
| **Keyboards** | Gamepower Mechanical Keyboards, Wraith W75 (Hall Effect), and manually added USB keyboards |
| **Gamepads** | Sony DualSense (PS5) / Edge & DualShock 4 (rumble + USB Lightbar RGB), Xbox Series / One / 360, Flydigi, 8BitDo, GameSir |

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

## License

Released under the [MIT License](LICENSE).
