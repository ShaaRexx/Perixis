"""Automated test suite for Perixis core, security, macros, and device catalogs."""
from __future__ import annotations

import json
import hashlib
import io
import os
import re
import subprocess
import sys
import threading
from unittest.mock import MagicMock, patch

import core.updater as updater
import core.catalog_updater as catalogs
from core.scanner import DeviceManager
from core.monitor import BackgroundMonitor
from devices.brands.asus.mouse import AsusRogMouse
import tempfile
import unittest
import zipfile
from pathlib import Path

from core.catalog_updater import APP_VERSION, load_effective_catalog, update_catalog_from_url
from core.config_manager import ConfigManager
from core.macro_engine import VK_MAP
from core.scanner import is_internal_laptop_hid
from core.updater import (
    HybridUpdateSession,
    _extract_sha256_map,
    _is_trusted_github_url,
    _parse_ver,
    _safe_extract_zip,
    is_setup_installation,
)
from devices.brands.asus.mouse import ASUS_INTERNAL_EXCLUDED_PIDS, ASUS_MICE
from devices.protocols.compx import COMPX_MICE, CompxMouse
from devices.categories.gamepad import GAMEPAD_BRAND_VIDS, GAMEPAD_MODELS
from devices.generic.usb import classify_hid_category
from devices.categories.headset import HEADSET_MODELS
from devices.brands.logitech.mouse import LOGITECH_MICE


class TestPerixisSecurity(unittest.TestCase):
    def test_trusted_github_urls(self):
        self.assertTrue(_is_trusted_github_url("https://github.com/ShaaRexx/Perixis/releases/download/v1.6.0/Perixis-Windows.zip"))
        self.assertFalse(_is_trusted_github_url("https://objects.githubusercontent.com/abc/Perixis.zip"))
        self.assertFalse(_is_trusted_github_url("https://release-assets.githubusercontent.com/xyz/Perixis.zip"))
        self.assertFalse(_is_trusted_github_url("http://github.com/ShaaRexx/Perixis/a.zip"))
        self.assertFalse(_is_trusted_github_url("https://evil.example.com/Perixis.zip"))
        self.assertFalse(_is_trusted_github_url("file:///C:/Windows/cmd.exe"))

    def test_version_comparison(self):
        self.assertGreater(_parse_ver("1.7.0"), _parse_ver("1.6.0"))
        self.assertGreater(_parse_ver("2.0.0"), _parse_ver("1.9.9"))
        self.assertEqual(_parse_ver("v1.6.0"), _parse_ver("1.6.0"))
        self.assertTrue(len(APP_VERSION.split(".")) >= 2)

    def test_zip_slip_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / "bad.zip"
            out_dir = Path(td) / "out"
            out_dir.mkdir()
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("../../evil.txt", "blocked")
            with self.assertRaises(ValueError):
                _safe_extract_zip(zpath, out_dir)

    def test_catalog_updater_rejects_http(self):
        res = update_catalog_from_url("http://example.com/catalog.json")
        self.assertFalse(res["ok"])

    def test_hybrid_updater_sha256_parser_and_setup_detection(self):
        fake_sha_setup = "a" * 64
        fake_sha_zip = "b" * 64
        notes = (
            f"SHA-256:\n"
            f"{fake_sha_setup}  Perixis-Setup.exe\n"
            f"`Perixis-Windows.zip`: `{fake_sha_zip}`\n"
        )
        parsed = _extract_sha256_map(notes)
        self.assertEqual(parsed.get("perixis-setup.exe"), fake_sha_setup)
        self.assertEqual(parsed.get("perixis-windows.zip"), fake_sha_zip)

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self.assertFalse(is_setup_installation(d))
            (d / "unins000.exe").write_bytes(b"MZ")
            self.assertTrue(is_setup_installation(d))

        sess = HybridUpdateSession()
        prog = sess.get_progress()
        self.assertEqual(prog["state"], "idle")
        self.assertEqual(prog["percent"], 0)
    def test_internal_laptop_hid_filter(self):
        # ASUS TUF/ROG internal HIDI2C controller must be filtered out
        self.assertTrue(
            is_internal_laptop_hid(0x0B05, 0x19B6, [{"product_string": "HIDI2C Device", "manufacturer_string": "ASUS"}])
        )
        # Generic I2C bus_type=3 laptop touchpad must be filtered out
        self.assertTrue(
            is_internal_laptop_hid(0x1234, 0x5678, [{"bus_type": 3, "product_string": "Touchpad"}])
        )
        # Real external ASUS ROG mouse over USB must NOT be filtered out
        self.assertFalse(
            is_internal_laptop_hid(
                0x0B05,
                0x1958,
                [{"bus_type": 1, "path": b"\\\\?\\hid#vid_0b05&pid_1958", "product_string": "ROG Gladius III", "manufacturer_string": "ASUSTeK"}],
            )
        )


class TestPerixisCore(unittest.TestCase):
    def test_catalog_loads_valid_json(self):
        cat = load_effective_catalog()
        self.assertIn("devices", cat)
        self.assertIsInstance(cat["devices"], list)
        self.assertGreaterEqual(len(cat["devices"]), 5)

    def test_device_registries_populated(self):
        self.assertGreaterEqual(len(HEADSET_MODELS), 30)
        self.assertGreaterEqual(len(LOGITECH_MICE), 5)
        self.assertGreaterEqual(len(COMPX_MICE), 30)
        self.assertGreaterEqual(len(ASUS_MICE), 20)
        self.assertIn(0x19B6, ASUS_INTERNAL_EXCLUDED_PIDS)
        self.assertGreaterEqual(len(GAMEPAD_MODELS), 14)
        self.assertIn(0x37D7, GAMEPAD_BRAND_VIDS)  # Flydigi
        self.assertIn(0x2DC8, GAMEPAD_BRAND_VIDS)  # 8BitDo
        self.assertIn(0x3537, GAMEPAD_BRAND_VIDS)  # GameSir
        self.assertIn(0x413D, GAMEPAD_BRAND_VIDS)  # BigBig Won
        self.assertIn(0x20BC, GAMEPAD_BRAND_VIDS)  # Fantech

    def test_macro_vk_map_basics(self):
        for key in ("CTRL", "SHIFT", "ALT", "SPACE", "ENTER", "C", "V", "F1", "F12"):
            self.assertIn(key, VK_MAP)

    def test_config_manager_macros_and_language(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = ConfigManager(path=Path(td) / "config.json")
            self.assertIn(cfg.get_all()["app"]["language"], ("tr", "en"))
            cfg.set_app_setting("language", "en")
            self.assertEqual(cfg.get_all()["app"]["language"], "en")
            cfg.set_app_setting("language", "tr")
            self.assertEqual(cfg.get_all()["app"]["language"], "tr")

            cfg.upsert_macro({
                "id": "m1",
                "name": "Test Macro",
                "trigger": "mouse_x2",
                "enabled": True,
                "repeat": 2,
                "steps": [{"type": "key", "value": "CTRL+C"}],
            })
            macros = cfg.get_macros()
            self.assertTrue(any(m["id"] == "m1" for m in macros))
            self.assertTrue(cfg.delete_macro("m1"))

    def test_self_heal_purge_and_hidden_devices(self):
        from unittest.mock import patch
        import core.catalog_updater as cu
        from core.scanner import DeviceManager

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            cfg = ConfigManager(path=td_path / "config.json")

            # 1. Manual devices superseded by native/filter pairs get purged while others stay
            cfg.add_custom_device({"id": "c-atk", "name": "ATK Old", "vid": "0x373B", "pid": "0x1043", "category": "headset"})
            cfg.add_custom_device({"id": "c-keep", "name": "My DAC", "vid": "0x1234", "pid": "0x5678", "category": "headset"})
            purged = cfg.purge_custom_devices_by_pairs({(0x373B, 0x1043)})
            self.assertEqual(purged, 1)
            remaining_ids = [d["id"] for d in cfg.get_custom_devices()]
            self.assertEqual(remaining_ids, ["c-keep"])

            # 2. Hide / unhide / clear hidden device pairs
            cfg.hide_device_pair(0x0B05, 0x1958)
            self.assertIn((0x0B05, 0x1958), cfg.get_hidden_device_pairs())
            cfg.unhide_device_pair(0x0B05, 0x1958)
            self.assertNotIn((0x0B05, 0x1958), cfg.get_hidden_device_pairs())
            cfg.hide_device_pair(0x373B, 0x1043)
            self.assertIn((0x373B, 0x1043), cfg.get_hidden_device_pairs())

            # 3. Upgrades retain legacy hides without assuming previous driver support
            cfg.set_app_setting("last_seen_version", "2.2.1")
            dm = DeviceManager(config=cfg)
            self.assertEqual(cfg.get_hidden_device_pairs(), {(0x373B, 0x1043)})
            self.assertEqual(cfg.get_all()["app"]["last_seen_version"], APP_VERSION)
            dm.close_all()

            # 4. Catalog version precedence: newer bundled catalog beats older live cache
            old_live = td_path / "live_catalog.json"
            new_bundled = td_path / "bundled_catalog.json"
            entries = json.loads(cu.get_bundled_catalog_path().read_text(encoding="utf-8"))["devices"]
            old_live.write_text(json.dumps({"version": 1, "devices": entries[:1]}), encoding="utf-8")
            new_bundled.write_text(json.dumps({"version": 2, "devices": entries[:2]}), encoding="utf-8")
            with patch.object(cu, "get_live_catalog_path", return_value=old_live), \
                 patch.object(cu, "get_bundled_catalog_path", return_value=new_bundled):
                eff = cu.load_effective_catalog()
                self.assertEqual(eff["source"], "bundled")
                self.assertEqual(eff["version"], 2)
                self.assertEqual(len(eff["devices"]), 2)

    def test_real_hid_classification_atk_vxe_compx(self):
        from unittest.mock import patch
        import hid as _hid

        # 1. ATK N9 Ultra dongle (0x373B:0x1204) -> headset
        atk_n9 = [
            {"vendor_id": 0x373B, "product_id": 0x1204, "interface_number": 4, "usage_page": 0x000C, "usage": 0x0001, "product_string": "ATK N9 Ultra dongle", "manufacturer_string": "Beibinghe Technology", "path": b"p1"},
            {"vendor_id": 0x373B, "product_id": 0x1204, "interface_number": 3, "usage_page": 0xFF02, "usage": 0x0002, "product_string": "ATK N9 Ultra dongle", "manufacturer_string": "Beibinghe Technology", "path": b"p2"},
        ]
        self.assertEqual(classify_hid_category(atk_n9), "headset")
        self.assertIn((0x373B, 0x1204), HEADSET_MODELS)

        # 2. VXE Mouse 1K Dongle (0x373B:0x1085) -> mouse (NOT headset despite 0x000C + macro kbd)
        vxe_1k = [
            {"vendor_id": 0x373B, "product_id": 0x1085, "interface_number": 1, "usage_page": 0x0001, "usage": 0x0002, "product_string": "VXE Mouse 1K Dongle", "manufacturer_string": "VXE", "path": b"m1"},
            {"vendor_id": 0x373B, "product_id": 0x1085, "interface_number": 0, "usage_page": 0x0001, "usage": 0x0006, "product_string": "VXE Mouse 1K Dongle", "manufacturer_string": "VXE", "path": b"m2"},
            {"vendor_id": 0x373B, "product_id": 0x1085, "interface_number": 1, "usage_page": 0x000C, "usage": 0x0001, "product_string": "VXE Mouse 1K Dongle", "manufacturer_string": "VXE", "path": b"m3"},
            {"vendor_id": 0x373B, "product_id": 0x1085, "interface_number": 1, "usage_page": 0xFF02, "usage": 0x0002, "product_string": "VXE Mouse 1K Dongle", "manufacturer_string": "VXE", "path": b"m4"},
        ]
        self.assertEqual(classify_hid_category(vxe_1k), "mouse")
        self.assertIn((0x373B, 0x1085), COMPX_MICE)

        # 3. Compx 2.4G Wireless Receiver (0x3554:0xFA09) -> keyboard (2 KB ifaces; NEVER mouse or headset)
        compx_kb = [
            {"vendor_id": 0x3554, "product_id": 0xFA09, "interface_number": 1, "usage_page": 0x0001, "usage": 0x0002, "product_string": "2.4G Wireless Receiver", "manufacturer_string": "Compx", "path": b"k1"},
            {"vendor_id": 0x3554, "product_id": 0xFA09, "interface_number": 1, "usage_page": 0xFF02, "usage": 0x0002, "product_string": "2.4G Wireless Receiver", "manufacturer_string": "Compx", "path": b"k2"},
            {"vendor_id": 0x3554, "product_id": 0xFA09, "interface_number": 1, "usage_page": 0x0001, "usage": 0x0006, "product_string": "2.4G Wireless Receiver", "manufacturer_string": "Compx", "path": b"k3"},
            {"vendor_id": 0x3554, "product_id": 0xFA09, "interface_number": 0, "usage_page": 0x0001, "usage": 0x0006, "product_string": "2.4G Wireless Receiver", "manufacturer_string": "Compx", "path": b"k4"},
            {"vendor_id": 0x3554, "product_id": 0xFA09, "interface_number": 1, "usage_page": 0x000C, "usage": 0x0001, "product_string": "", "manufacturer_string": "Compx", "path": b"k5"},
        ]
        self.assertEqual(classify_hid_category(compx_kb), "keyboard")

        # CompxMouse.detect_all() must detect ONLY VXE Mouse 1K Dongle and NEVER the keyboard or headset
        with patch.object(_hid, "enumerate", return_value=atk_n9 + vxe_1k + compx_kb):
            mice = CompxMouse.detect_all()
            self.assertEqual(len(mice), 1)
            self.assertEqual((mice[0].vendor_id, mice[0].product_id), (0x373B, 0x1085))

    def test_asus_fusion_300_and_studio_assets(self):
        from devices.categories.headset import UniversalHeadset

        self.assertIn((0x0B05, 0x1859), HEADSET_MODELS)
        meta = HEADSET_MODELS[(0x0B05, 0x1859)]
        self.assertEqual(meta["id"], "asus-fusion-300")
        self.assertTrue(meta["wired"])
        self.assertFalse(meta["has_lighting"])

        hs = UniversalHeadset(b"dummy", 0x0B05, 0x1859, meta)
        bat = hs.get_battery()
        self.assertTrue(bat.get("wired"))
        self.assertFalse(bat.get("available"))

        # Verify all universal studio product renders exist for both dark & light themes
        assets_dir = Path(__file__).resolve().parent.parent / "ui" / "assets"
        for name in (
            "asus-fusion-300-dark.jpg",
            "asus-fusion-300-light.jpg",
            "atk-n9-dark.jpg",
            "studio-headset-dark.jpg",
            "studio-headset-light.jpg",
            "studio-mouse-dark.jpg",
            "studio-mouse-light.jpg",
            "studio-keyboard-dark.jpg",
            "studio-keyboard-light.jpg",
            "studio-gamepad-dark.jpg",
            "studio-gamepad-light.jpg",
        ):
            self.assertTrue((assets_dir / name).exists(), f"Missing studio asset: {name}")

    def test_universal_profile_engine_applies_to_all_brands_and_global_winlock(self):
        from unittest.mock import MagicMock
        from core.profiles import ProfileEngine
        from core.scanner import DeviceManager

        with tempfile.TemporaryDirectory() as td:
            cfg = ConfigManager(path=Path(td) / "config.json")
            dm = DeviceManager(config=cfg)
            mock_mouse = MagicMock(spec=CompxMouse)
            mock_mouse.get_info.return_value = MagicMock(name="VXE R1")
            mock_mouse.get_info.return_value.name = "VXE R1"
            dm._devices["vxe-r1-1k"] = mock_mouse

            mock_blocker = MagicMock()
            eng = ProfileEngine(manager=dm, config=cfg, global_win_blocker=mock_blocker)
            res = eng.apply_profile("fps")
            self.assertTrue(res["ok"])
            mock_mouse.set_polling_rate.assert_called()
            mock_blocker.set_enabled.assert_called_with(True)


class TestP0(unittest.TestCase):
    url = "https://github.com/ShaaRexx/Perixis/releases/download/v99.0.0/Perixis-Setup.exe"

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, APPDATA=str(self.root), PERIXIS_ALLOW_LOCAL_UPDATES="0"))
        os.environ.pop("PERIXIS_UPDATE_RECEIPT", None)

    def test_portable_real_copy_preserves_user_files_and_motw(self):
        src, dst = self.root / "src", self.root / "target [1]"
        for directory in (src, dst):
            (directory / "_internal").mkdir(parents=True)
            (directory / "Perixis.exe").write_text(directory.name)
            (directory / "_internal/engine.dll").write_text(directory.name)
            (directory / "personal.dll").write_text(directory.name)
        (dst / "other").mkdir()
        (dst / "other/file").write_text("mine")
        (dst / "_internal/extra").write_text("keep")
        zone = Path(str(dst / "personal.dll") + ":Zone.Identifier")
        zone.write_text("[ZoneTransfer]\nZoneId=3")
        script = "$ErrorActionPreference='Stop'\n$dst=" + updater._ps_quote(dst) + "\n"
        script += updater._portable_copy_script(src)
        self.run_ps(script)
        self.assertEqual((dst / "Perixis.exe").read_text(), "src")
        self.assertEqual((dst / "_internal/engine.dll").read_text(), "src")
        self.assertEqual((dst / "personal.dll").read_text(), dst.name)
        self.assertEqual((dst / "other/file").read_text(), "mine")
        self.assertEqual((dst / "_internal/extra").read_text(), "keep")
        self.assertIn("ZoneId=3", zone.read_text())

    def run_ps(self, script):
        path = self.root / "test.ps1"
        path.write_text(script, encoding="utf-8-sig")
        proc = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(path)],
                              capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_startup_motw_only_python_runtime(self):
        import main
        dll = self.root / "_internal/pythonnet/runtime/Python.Runtime.dll"
        dll.parent.mkdir(parents=True)
        files = [dll, self.root / "other.exe", self.root / "_internal/user.dll"]
        for path in files:
            path.touch()
            Path(str(path) + ":Zone.Identifier").write_text("test")
        with patch.object(sys, "frozen", True, create=True), patch.object(sys, "executable", str(self.root / "Perixis.exe")):
            main._unblock_motw_dlls()
        self.assertEqual([Path(str(p) + ":Zone.Identifier").exists() for p in files], [False, True, True])

    def test_sha_required_before_handoff(self):
        self.enterContext(patch.object(tempfile, "tempdir", str(self.root)))
        session = HybridUpdateSession()
        ready = MagicMock()
        launch = self.enterContext(patch.object(updater, "_launch_silent_setup_updater"))
        network = self.enterContext(patch.object(updater, "_open_release"))
        with patch.object(sys, "frozen", True, create=True), patch.object(updater, "is_setup_installation", return_value=True):
            self.assertFalse(session.start(self.url, None, "99.0.0")["ok"])
        session._worker(self.url, "setup", "99.0.0", None, ready)
        network.assert_not_called()
        for digest in ["0" * 64, hashlib.sha256(b"package").hexdigest()]:
            response = io.BytesIO(b"package")
            response.geturl = lambda: self.url
            response.headers = {}
            network.return_value = response
            session._worker(self.url, "setup", "99.0.0", digest, None)
            if digest.startswith("0000"):
                self.assertIn("SHA-256", session.get_progress()["error"])
                launch.assert_not_called()
        launch.assert_called_once()
        self.assertFalse((self.root / "Perixis/just_updated.json").exists())
        ready.assert_not_called()

    def test_loopback_feed_requires_explicit_opt_in(self):
        local = "http://127.0.0.1:8877/test.zip"
        updater._local_feed_path().write_text(json.dumps({"latest_version": "99.0.0", "download_url": local}))
        with patch.object(updater, "_open_release", side_effect=OSError):
            self.assertFalse(updater.check_for_updates(updater.DEFAULT_GITHUB_REPO)["ok"])
            self.assertFalse(updater._is_trusted_update_url(local))
            os.environ["PERIXIS_ALLOW_LOCAL_UPDATES"] = "1"
            self.assertTrue(updater._is_trusted_update_url(local))
            self.assertFalse(updater._is_trusted_update_url(local.replace("127.0.0.1", "example.org")))

    def test_official_release_bridge_and_redirects(self):
        from main import GearHubAPI
        api = GearHubAPI.__new__(GearHubAPI)
        with patch.object(updater, "_open_release") as network, patch.object(updater.update_session, "start") as start:
            self.assertFalse(api.check_app_update("Other/Perixis")["ok"])
            network.assert_not_called()
            self.assertFalse(api.start_app_update(self.url, None, "99.0.0", "a" * 64)["ok"])
            start.assert_not_called()
        self.assertFalse(updater._is_trusted_update_url(self.url.replace("ShaaRexx", "other")))
        self.assertFalse(updater._is_trusted_update_url(self.url.replace("v99", "../v99")))
        req = updater.urllib.request.Request(self.url)
        with self.assertRaises(ValueError):
            updater._ReleaseRedirect().redirect_request(req, None, 302, "", {}, "https://evil.example/a")

    def test_release_metadata_and_checksum_bound_to_bridge(self):
        from main import GearHubAPI
        api = GearHubAPI.__new__(GearHubAPI)
        api.on_quit_app = MagicMock()
        api.config = ConfigManager(self.root / "config.json")
        digest = "a" * 64
        release = {"tag_name": "v99.0.0", "assets": [
            {"name": "Perixis-Setup.exe", "browser_download_url": self.url}
        ]}
        network = self.enterContext(patch.object(updater, "_open_release"))
        self.enterContext(patch.object(updater, "is_setup_installation", return_value=True))
        response = network.return_value.__enter__.return_value
        response.geturl.return_value = "https://api.github.com/repos/ShaaRexx/Perixis/releases/latest"
        response.read.return_value = json.dumps(release).encode()
        self.assertFalse(api.check_app_update()["ok"])
        release["body"] = f"- `Perixis-Setup.exe`: `{digest}`"
        response.read.return_value = json.dumps(release).encode()
        self.assertTrue(api.check_app_update()["update_available"])
        with patch.object(updater.update_session, "start", return_value={"ok": True}) as start:
            self.assertFalse(api.start_app_update(self.url, None, "99.0.0", "b" * 64)["ok"])
            start.assert_not_called()
            self.assertTrue(api.start_app_update(self.url, None, "99.0.0", digest)["ok"])
            start.assert_called_once()
            self.assertTrue((self.root / "backups/before-update.perixis").is_file())

    def test_zip_windows_aliases_links_and_expansion(self):
        link = zipfile.ZipInfo("link")
        link.external_attr = 0o120777 << 16
        for name in ("../out2/escape", "..\\x", "C:/file", "a:b", "CON.txt", "dir./x", link, "bomb"):
            path = self.root / "bad.zip"
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("first", "ok")
                z.writestr(name, b"0" * 100000 if name == "bomb" else b"x")
            with self.subTest(name=name), self.assertRaises(ValueError):
                _safe_extract_zip(path, self.root / "out")
            self.assertFalse((self.root / "out/first").exists())
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("one", b"123")
            z.writestr("two", b"123")
        with patch.object(updater, "MAX_EXPANDED", 5), self.assertRaises(ValueError):
            _safe_extract_zip(path, self.root / "out")

    def test_marker_requires_running_target_and_is_consumed_once(self):
        marker = updater._appdata_dir() / "just_updated.json"
        marker.write_text(json.dumps({"from": APP_VERSION, "to": "99.0.0"}))
        self.assertIsNone(updater.consume_just_updated_marker())
        self.assertFalse(marker.exists())
        receipt = {"from": "1.0.0", "to": APP_VERSION}
        os.environ["PERIXIS_UPDATE_RECEIPT"] = json.dumps(receipt)
        self.assertEqual(updater.consume_just_updated_marker(), receipt)
        self.assertIsNone(updater.consume_just_updated_marker())

    def test_failed_supervisor_never_relaunches_or_sets_receipt(self):
        exe = self.root / "Perixis.exe"
        with patch.object(updater, "_spawn_detached_ps1"), patch.object(os, "getpid", return_value=2147483647):
            updater._launch_update(self.root, exe, "99.0.0", "throw 'copy failed'")
        script = (self.root / "apply_update.ps1").read_text(encoding="utf-8-sig")
        self.run_ps("function Start-Process { Set-Content launched yes }\n"
                    "Set-Location -LiteralPath " + updater._ps_quote(self.root) + "\ntry {\n" + script +
                    "\n} catch { if ($env:PERIXIS_UPDATE_RECEIPT) { exit 1 }; exit 0 }\nexit 1")
        self.assertFalse((self.root / "launched").exists())

    def test_setup_exit_failure_does_not_launch_or_notify(self):
        setup = self.root / "installer.bin"
        setup.write_bytes(b"test")
        work = self.root / "supervisor"
        work.mkdir()
        with patch.object(updater, "_spawn_detached_ps1"), patch.object(os, "getpid", return_value=2147483647):
            updater._launch_silent_setup_updater(
                setup, self.root / "Perixis.exe", work, "99.0.0", updater._compute_sha256(setup))
        script = (work / "apply_update.ps1").read_text(encoding="utf-8-sig")
        # The mock installer returns a nonzero exit code to the real supervisor.
        self.run_ps("""
$script:calls = 0
function Start-Process {
    $script:calls++
    return [pscustomobject]@{ExitCode=5}
}
try {
""" + script + """
} catch {
    if ($_.Exception.Message -eq 'Setup' -and $script:calls -eq 1 -and !$env:PERIXIS_UPDATE_RECEIPT) { exit 0 }
}
exit 1
""")
        self.assertFalse((self.root / "Perixis/just_updated.json").exists())

    def test_valid_zip_reaches_supervisor_without_early_receipt(self):
        url = self.url.replace("Perixis-Setup.exe", "Perixis-Windows.zip")
        response = io.BytesIO()
        with zipfile.ZipFile(response, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("Perixis.exe", b"new")
            z.writestr("_internal/dir/library.dll", b"dll")
            z.writestr("personal.txt", b"other")
        digest = hashlib.sha256(response.getvalue()).hexdigest()
        response.seek(0)
        response.geturl = lambda: "https://release-assets.githubusercontent.com/example"
        response.headers = {}
        session = HybridUpdateSession()
        with patch.object(updater, "_open_release", return_value=response), \
             patch.object(tempfile, "tempdir", str(self.root)), \
             patch.object(updater, "_launch_update") as launch:
            session._worker(url, "zip", "99.0.0", digest, None)
            launch.assert_called_once()
            self.assertEqual(session.get_progress()["percent"], 100)
            self.assertNotIn("personal.txt", launch.call_args.args[-1])
            self.assertNotIn("PERIXIS_UPDATE_RECEIPT", os.environ)
            self.assertFalse((self.root / "Perixis/just_updated.json").exists())

    def test_ui_renders_untrusted_text_without_html_or_attribute_injection(self):
        # Exercise the actual renderers and capture DOM writes, including the independent flyout.
        js = r"""
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
const payload = '"><img data-injected=1> &';
const input = {id: payload, name: payload, brand: payload, category: "mouse",
               stats: [{value: payload}], trigger: payload, steps: [], exe: payload, icon: payload};
const writes = [];
const element = () => ({
  set innerHTML(value) { writes.push(value); }, querySelectorAll: () => [], querySelector: element,
  children: [], insertBefore() {}, appendChild() {}, setAttribute() {}, focus() {}, addEventListener() {}, classList: { toggle() {} }
});
const api = {
  get_device_state: () => ({error: payload}), get_settings: () => ({}),
  get_overview_state: () => ({devices_summary: [input], profiles: [input]}),
  get_profiles_state: () => ({profiles: [input]}), list_installed_apps: () => [input],
  get_macros: () => [input]
};
const ctx = vm.createContext({
  window: {addEventListener() {}, pywebview: {api}},
  document: {querySelectorAll:()=>[], getElementById: element, createElement: element, documentElement: element(), body: element()},
  t: key => key, localizeProfileName: p => p.name, setTimeout() {}
});
function run(path) {
  let code = fs.readFileSync(path, "utf8");
  if (path.endsWith(".html")) code = code.split("<script>")[1].split("</script>")[0];
  vm.runInContext(code, ctx);
}
function check(count) {
  const html = writes.splice(0).join("");
  assert(!html.includes("<img data-injected"));
  assert(html.split("&quot;&gt;&lt;img data-injected=1&gt; &amp;").length > count);
  return html;
}
(async () => {
  for (const [,file] of fs.readFileSync("ui/index.html","utf8").matchAll(/<script src="([^"]+)"/g))
    if (file !== "js/i18n.js") run("ui/"+file);
  ctx.input = input;
  vm.runInContext("devices = [input]; renderSidebar()", ctx);
  check(2);
  await ctx.selectDevice(payload); check(1); // Only the error banner is rewritten.
  await ctx.openProfilesView(); check(4);
  await ctx.mountMouseMacroStudio("studio"); check(5);
  await ctx.openInstalledAppPickerModal([], () => {}); check(3);
  ctx.renderFamilyMousePanel(element(), input, {family:"asus_rog_mouse", hw_write_verified:false});
  const html = check(3);
  assert(html.includes("fm-spd") && !html.includes("fm-poll-btn") && !html.includes("fm-slot-sl"));
  run("ui/flyout.html");
  let loads = 0;
  const settings = api.get_settings;
  api.get_settings = () => { loads++; return settings(); };
  await Promise.all([ctx.refreshFlyout(), ctx.refreshFlyout()]);
  assert.equal(loads, 1);
  assert.equal(ctx.window.flyoutReady, true);
  check(4);
  await Promise.all([ctx.refreshFlyout(), ctx.refreshAfterAction()]);
  assert.equal(loads, 3);
  check(4);
})().catch(e => { console.error(e); process.exitCode = 1; });
"""
        result = subprocess.run(["node", "-e", js], cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))

    def test_asus_does_not_report_placeholder_slots(self):
        mouse = AsusRogMouse(b"", 0x0B05, 0x1A96, ASUS_MICE[0x0B05, 0x1A96])
        with patch.object(mouse, "_rog_xfer", return_value=None):
            self.assertEqual(mouse.get_state()["dpi_slots"], [])
            self.assertNotIn("dpi", mouse.get_info().capabilities)

    def test_asus_no_conflicting_or_fake_writes(self):
        mouse = AsusRogMouse(b"", 0x0B05, 0x1A96, ASUS_MICE[0x0B05, 0x1A96])
        with patch.object(mouse, "_rog_xfer") as transfer:
            for result in (mouse.set_motion_sync(False), mouse.set_ripple(True), mouse.set_polling_rate(125),
                           mouse.switch_dpi_slot(2), mouse.set_dpi_slot(1, 600), mouse.set_debounce(8)):
                self.assertFalse(result["ok"])
                self.assertTrue(result["error"])
            transfer.assert_not_called()
            self.assertEqual(mouse.read_dpi_slots(), [])

    def test_wildcards_cannot_enable_writes_by_metadata(self):
        meta = dict(id="unknown", brand="Example", name="Mouse", hw_write_verified=True)
        for cls, vid in [(CompxMouse, 0x373B), (AsusRogMouse, 0x0B05)]:
            mouse = cls(b"", vid, 0xFFFF, meta)
            with patch.object(mouse, "_ensure_open") as opened:
                self.assertFalse(mouse.get_state()["hw_write_verified"])
                self.assertFalse(mouse.get_info().extra["hw_write_verified"])
                for method in ("set_dpi", "set_lod", "set_motion_sync", "set_ripple", "switch_dpi_slot",
                               "set_angle_snap", "set_debounce", "set_sleep_timer", "set_polling_rate"):
                    self.assertFalse(getattr(mouse, method)(1)["ok"])
                opened.assert_not_called()

    def test_verified_compx_requires_bundled_opt_in(self):
        pair = (0x373B, 0x1085)
        with patch.dict(COMPX_MICE[pair], hw_write_verified=True):
            mouse = CompxMouse(b"", *pair, COMPX_MICE[pair])
            with patch.object(mouse, "_compx_xfer", return_value=[8, 7]) as transfer:
                self.assertFalse(mouse.set_dpi_slot(1, 800)["ok"])
                self.assertEqual(transfer.call_args.args[0], 8)
                self.assertFalse(mouse.set_polling_rate(125)["ok"])
                self.assertTrue(all(c.args[0] == 8 for c in transfer.call_args_list))

    def test_monitor_read_blocks_concurrent_close(self):
        dm = DeviceManager()
        mouse = MagicMock(spec=CompxMouse)
        dm._devices["mouse"] = mouse
        snapshot = dm.list_devices()
        snapshot.clear()
        self.assertIs(dm.get("mouse"), mouse)
        reading, resume, closing = threading.Event(), threading.Event(), threading.Event()
        def battery():
            reading.set()
            resume.wait(3)
            return {"available": True, "percent": 75}
        mouse.get_battery.side_effect = battery
        monitor = BackgroundMonitor(dm, MagicMock(), MagicMock())
        reader = threading.Thread(target=monitor._poll_battery_once)
        closer = threading.Thread(target=lambda: (closing.set(), dm.close_all()))
        reader.start()
        self.assertTrue(reading.wait(2))
        closer.start()
        self.assertTrue(closing.wait(2))
        self.assertFalse(dm.device_lock.acquire(timeout=0.05))
        mouse.close.assert_not_called()
        resume.set()
        reader.join(2)
        closer.join(2)
        mouse.close.assert_called_once()
        self.assertIsNone(dm.get("mouse"))

    def test_import_validation_before_save(self):
        from main import GearHubAPI
        from core.config_manager import DEFAULT_PROFILES
        api = GearHubAPI.__new__(GearHubAPI)
        api.config = ConfigManager(path=self.root / "config.json")
        before = api.config.get_profiles()
        for bad in ({"name": []}, {"w1": {"dpi_slot": True}}, {"w1": {"polling_hz": 999}},
                    {"g733": {"eq": [0] * 9}}, {"g733": {"color_top": "red"}},
                    {"keyboard": {"win_key_lock": "true"}}, {"exe_triggers": [None]}, {"unknown": 1},
                    {"disabled_controls": ["missing"]}, {"disabled_controls": ["eq", "eq"]},
                    {"app_volumes": {"bad/path.exe": 33}}, {"app_volumes": {"Music.exe": True}},
                    {"app_volumes": {"A.exe": 14, "a.exe": 21}}, {"output_volume": 104}):
            self.assertFalse(api.import_profile_json(json.dumps({"name": "Test", **bad}))["ok"])
        self.assertEqual(api.config.get_profiles(), before)
        for profile in DEFAULT_PROFILES:
            result = api.import_profile_json(json.dumps(profile))
            self.assertTrue(result["ok"], result)
            self.assertFalse(result["profile"]["builtin"])
            self.assertNotEqual(result["profile"]["id"], profile["id"])

    def test_bad_live_catalog_never_shadows_bundled_or_overwrites_cache(self):
        path = catalogs.get_live_catalog_path()
        item = load_effective_catalog()["devices"][0]
        url = "https://raw.githubusercontent.com/ShaaRexx/Perixis/main/devices/catalog.json"
        for bad in (None, {}, {**item, "vid": "xyz"}, {**item, "pids": [False]}, {**item, "brand": []}):
            raw = json.dumps({"version": 9999, "devices": [bad]}).encode()
            path.write_bytes(raw)
            self.assertEqual(load_effective_catalog()["source"], "bundled")
            path.write_bytes(b"old")
            with patch.object(catalogs.urllib.request, "urlopen") as download:
                response = download.return_value.__enter__.return_value
                response.geturl.return_value = url
                response.read.return_value = raw
                self.assertFalse(update_catalog_from_url(url)["ok"])
                self.assertEqual(path.read_bytes(), b"old")
        path.write_bytes(b"invalid")
        self.assertEqual(load_effective_catalog()["source"], "bundled")

    def test_poll_failures_isolated_and_loop_continues(self):
        dm, cfg, profiles = DeviceManager(), MagicMock(), MagicMock()
        cfg.get_all.return_value = {"app": {}, "profiles": [None, {"id": "valid", "exe_triggers": [1, "game.exe"]}]}
        bad, good = MagicMock(spec=CompxMouse), MagicMock(spec=CompxMouse)
        bad.get_info.side_effect = OSError()
        good.get_battery.return_value = {"percent": 77, "available": True}
        dm._devices.update(bad=bad, good=good)
        monitor = BackgroundMonitor(dm, cfg, profiles, battery_interval_sec=0, game_interval_sec=0)
        monitor._poll_battery_once()
        self.assertEqual(monitor.latest_batteries[0]["percent"], 77)
        with patch("core.monitor.psutil.process_iter", side_effect=[OSError(), [MagicMock(info={"pid": 1, "name": "game.exe"})]]):
            monitor._poll_games_once()
            monitor._poll_games_once()
            profiles.apply_profile.assert_called_once_with("valid", temporary=True)
        monitor._poll_games_once = MagicMock(side_effect=[RuntimeError(), None])
        monitor._poll_battery_once = MagicMock(side_effect=[RuntimeError(), None, None])
        monitor._wait = MagicMock(side_effect=[False, False, True])
        with patch("core.monitor.time.sleep"), self.assertLogs(level="ERROR"):
            monitor._loop()
        self.assertEqual(monitor._poll_games_once.call_count, 2)
        self.assertEqual(monitor._poll_battery_once.call_count, 3)


class TestP1(unittest.TestCase):
    def setUp(self):
        from main import GearHubAPI
        from core.profiles import ProfileEngine
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.config = ConfigManager(self.root / "config.json")
        self.manager = DeviceManager()
        self.engine = ProfileEngine(self.manager, self.config)
        self.api = GearHubAPI(self.manager, self.config, self.engine, MagicMock())

    def headset(self, family):
        from devices.categories.headset import UniversalHeadset
        meta = dict(id=family, family=family, name=family, brand="Test")
        device = UniversalHeadset(b"fake", 1, 1, meta)
        device.audio = MagicMock()
        device.audio.get_audio_state.return_value = {}
        device._xfer = MagicMock(return_value=None)
        device._feature_xfer = MagicMock(return_value=None)
        self.manager._devices[family] = device
        return device

    def assertFailure(self, result):
        self.assertIs(result["ok"], False)
        self.assertTrue(result["error"])

    def test_support_inventory_matches_every_simulated_usb_identity(self):
        from core.support_catalog import inventory
        from devices.brands.logitech.g733 import HIDPP_USAGE_PAGE, HIDPP_USAGE
        from devices.brands.logitech.mouse import LogitechGMouse
        from devices.brands.wraith.w1 import WraithW1
        from scripts.build_catalog import compile_catalog
        self.manager.catalog = compile_catalog()["devices"]
        seen = set()
        with patch("hid.device") as opened, patch("hid.enumerate") as enumerated, \
             patch.object(WraithW1, "_start_input_listener"), \
             patch.object(LogitechGMouse, "get_feature_index", return_value=1), \
             patch("devices.protocols.xinput.connected_slots") as slots:
            rows = inventory(self.manager.catalog)
            self.assertGreaterEqual(len(rows), 202)
            for row in rows:
                with self.subTest(usb=row["usb"], model=row["name"]):
                    self.assertNotIn(row["usb"], seen)
                    seen.add(row["usb"])
                    vid, pid = (int(n, 16) for n in row["usb"].split(":"))
                    driver, category = row["driver"], row["category"]
                    page, usage = {
                        "HID++": (HIDPP_USAGE_PAGE, HIDPP_USAGE),
                        "Compx": (0xff02, 2), "Wraith W1": (0xff05, 2),
                        "ASUS": (0xff01, 1),
                    }.get(driver, {"mouse": (1, 2), "keyboard": (1, 6), "gamepad": (1, 5),
                                    "headset": (0xff90, 1)}[category])
                    slots.return_value = [0] if driver == "XInput" else []
                    self.manager._scan([dict(vendor_id=vid, product_id=pid, path=b"mock", usage=usage,
                                             usage_page=page, interface_number=0)], full=True)
                    device, = self.manager.list_devices().values()
                    info = device.get_info()
                    self.assertEqual(info.category, category)
                    self.assertEqual((info.vendor_id, info.product_id), (vid, pid))
                    self.assertEqual(info.to_dict()["support"], row["support"])
                    self.assertEqual(set(info.capabilities) - {"generic"},
                                     set().union(*(row["support"][k] for k in ("hardware", "windows", "readings"))))
            opened.assert_not_called()
            enumerated.assert_not_called()

    def test_support_search_never_opens_devices_or_promotes_unknown_controls(self):
        from core.support import describe
        with patch("hid.device") as opened, patch("hid.enumerate") as enumerated:
            first = self.api.get_support_catalog()
            self.assertTrue(first)
            opened.assert_not_called()
            enumerated.assert_not_called()
        self.assertEqual(describe("mouse", ["fake", "rgb", "generic"])["level"], "identified")
        self.assertEqual(describe("mouse", ["pointer_speed"])["level"], "basic")
        self.assertEqual(describe("mouse", ["battery"])["level"], "partial")
        self.assertEqual(describe("mouse", ["battery"])["hardware"], [])
        self.assertEqual(describe("gamepad", [])["level"], "identified")
        labels = (Path(__file__).parents[1] / "ui/js/i18n.js").read_text(encoding="utf8")
        for row in first:
            self.assertNotEqual(row["support"]["level"], "full")
            for group in ("hardware", "windows", "readings"):
                for feature in row["support"][group]:
                    self.assertEqual(labels.count("    cap_" + feature + ":"), 2)

    def test_support_current_connection_does_not_claim_unmatched_audio(self):
        from devices.generic.usb import GenericUSBDevice
        dev = GenericUSBDevice("head", "Test", "Test", "headset", 2, 3)
        self.manager._devices["head"] = dev
        dev.audio = MagicMock()
        dev.audio.get_audio_state.return_value = {"matched_endpoint": False, "mic_matched_endpoint": False}
        self.assertEqual(self.api.get_device_state("head")["support"]["level"], "identified")
        dev.audio.get_audio_state.return_value["mic_matched_endpoint"] = True
        self.assertEqual(self.api.get_device_state("head")["support"]["windows"], ["audio"])

    def test_capabilities_in_info_and_state(self):
        from devices.categories.gamepad import UniversalGamepad
        from devices.generic.usb import GenericUSBDevice
        from devices.brands.logitech.mouse import LogitechGMouse
        logi = LogitechGMouse(b"", 0xC547, LOGITECH_MICE[0xC547])
        logi._hidpp_req = MagicMock(return_value=None)
        meta = dict(id="test", name="test", brand="test")
        for dev, expected in [
            (self.headset("steelseries_nova"), {"audio", "battery", "eq", "sidetone", "mic_led", "inactive_min"}),
            (CompxMouse(b"", 1, 2, meta), {"pointer_speed", "enhance_precision"}),
            (AsusRogMouse(b"", 1, 2, meta), {"pointer_speed", "enhance_precision"}),
            (logi, {"pointer_speed", "enhance_precision"}),
            (GenericUSBDevice("id", "kb", "brand", "keyboard", 1, 2), {"generic", "game_mode", "media_keys"}),
            (UniversalGamepad("id", "pad", "sony", "dualsense", 1, 2, b"path"),
             {"lightbar", "triggers", "player_leds"}),
        ]:
            with self.subTest(driver=type(dev).__name__):
                self.assertEqual(set(dev.get_info().capabilities), expected)
                self.assertEqual(set(dev.get_state()["capabilities"]), expected)

    def test_unsupported_headset_controls_never_write(self):
        for family in ("blk_5565", "hyperx_flight", "asus_fusion_300"):
            dev = self.headset(family)
            for kind in ("sidetone", "inactive_min", "mic_led"):
                self.assertFalse(dev.supports(kind))
                self.assertFailure(self.api.family_headset_set(family, kind, 42))
            dev._xfer.assert_not_called()
            self.assertEqual(self.config.get_headset_settings(family), {})

    def test_failed_writes_keep_config_and_last_valid_state(self):
        from devices.brands.logitech.g733 import LogitechG733
        dev = self.headset("steelseries_nova")
        dev._xfer.return_value = [1]
        self.assertTrue(self.api.family_headset_set(dev.family, "sidetone", 30)["ok"])
        before = self.config.path.read_bytes()
        dev._xfer.return_value = None
        for key, value in (("sidetone", 70), ("eq", [2]*10), ("inactive_min", 5)):
            self.assertFailure(self.api.family_headset_set(dev.family, key, value))
        self.assertEqual(dev._last_sidetone, 30)
        g = LogitechG733(b"fake")
        self.manager._devices["logitech-g733"] = g
        g.get_feature_index = MagicMock(return_value=1)
        g._hidpp_request = MagicMock(return_value=None)
        self.assertFailure(self.api.g733_set_rgb(0, "fixed", "#123456", 50, 500))
        self.assertFailure(self.api.g733_set_sidetone(90))
        self.assertFailure(self.api.g733_set_eq([3]*10))
        self.assertFailure(g.apply_saved_config(self.config.get_all()["g733"]))
        self.assertNotEqual(g._last_rgb[0]["color"], "#123456")
        self.assertEqual(g._last_sidetone, 0)
        self.assertEqual(self.config.path.read_bytes(), before)

    def test_short_writes_and_missing_reads_fail(self):
        from devices.brands.wraith.w1 import WraithW1
        from devices.categories.gamepad import UniversalGamepad
        from devices.brands.logitech.mouse import LogitechGMouse
        with patch.object(WraithW1, "_start_input_listener"):
            mouse = WraithW1(b"")
        mouse._dev = MagicMock()
        mouse._dev.send_feature_report.return_value = 1
        self.assertFailure(mouse.set_motion_sync(True))
        with patch.object(mouse, "_query_cmd", return_value=None):
            self.assertFailure(mouse.read_all_dpi())
        logi = LogitechGMouse(b"", 0xC547, LOGITECH_MICE[0xC547])
        logi.get_feature_index = MagicMock(return_value=1)
        logi._hidpp_req = MagicMock(return_value=None)
        self.assertFailure(logi.set_dpi(800))
        self.assertFailure(logi.get_polling_rate())
        self.assertFailure(logi.get_battery())
        pad = UniversalGamepad("pad", "pad", "Sony", "dualsense", 1, 1, b"fake")
        with patch("devices.categories.gamepad.hid.device") as factory:
            factory.return_value.write.return_value = -1
            self.assertFailure(pad.set_lightbar("#123456"))
            factory.return_value.close.assert_called_once()
            self.assertNotEqual(pad.get_state()["lightbar"], "#123456")

    def test_catalog_headsets_retain_identity(self):
        from devices.brands.logitech.g733 import HIDPP_USAGE_PAGE, HIDPP_USAGE, LogitechG733
        rows = [dict(vendor_id=0x046D, product_id=pid, usage_page=HIDPP_USAGE_PAGE,
                     usage=HIDPP_USAGE, path=b"fake") for pid in (0x0AC4, 0x0ADF)]
        with patch("hid.enumerate", return_value=rows) as enumerate_bus, patch("devices.protocols.xinput.connected_slots", return_value=[]):
            devices = self.manager.scan()
            enumerate_bus.assert_called_once_with()
        self.assertEqual({d["id"] for d in devices}, {"logitech-g535", "logitech-g435"})
        for d in devices:
            self.assertIn(d["id"].split("-")[1].upper(), d["name"])
            self.assertNotIn("rgb", d["capabilities"])
        self.assertIsNone(self.api._get_g733())
        with self.assertRaises(ValueError):
            LogitechG733(b"", 0x0AC4)

    def test_windows_catalog_identifies_new_usb_ids_and_exposes_only_system_controls(self):
        from scripts.build_catalog import compile_catalog
        devices = compile_catalog()["devices"]
        expected = {"keyboard": (6, {"generic", "game_mode", "media_keys"}),
                    "mouse": (2, {"generic", "pointer_speed", "enhance_precision"}),
                    "headset": (1, {"generic", "audio"})}
        count = 0
        with patch("devices.protocols.xinput.connected_slots", return_value=[]), patch("hid.device") as opened:
            for entry in devices:
                if entry["brand"] not in ("Keychron", "Glorious", "ROCCAT", "Jabra", "Plantronics"):
                    continue
                category = entry["category"]
                usage, caps = expected[category]
                for pid in entry["pids"]:
                    count += 1
                    row = dict(vendor_id=int(entry["vid"], 16), product_id=int(pid, 16),
                               usage_page=12 if category == "headset" else 1, usage=usage, path=b"mock")
                    with self.subTest(model=entry["name"], pid=pid):
                        self.manager._scan([row, dict(row, path=b"extra", usage_page=0xff00)], full=True)
                        dev, = self.manager.list_devices().values()
                        info = dev.get_info()
                        self.assertEqual((info.id, info.category), (entry["id"], category))
                        self.assertEqual(set(info.capabilities), caps)
            opened.assert_not_called()
            self.assertEqual(count, 25)
            self.manager._scan([dict(vendor_id=0x258A, product_id=0x0036, usage_page=1, usage=6, path=b"kb")], full=True)
            self.assertNotIn("glorious-model-o", self.manager.list_devices())

    def test_interface_without_descriptor_does_not_mask_other_headsets(self):
        from devices.categories.headset import UniversalHeadset
        found = UniversalHeadset.detect_all([
            dict(vendor_id=1, product_id=2, usage_page=1, path=b"kb"),
            dict(vendor_id=3, product_id=4, path=b"unknown"),
            dict(vendor_id=0x0B05, product_id=0x1859, usage_page=0xff00, path=b"asus")])
        self.assertEqual([d.get_info().product_id for d in found], [0x1859])

    def test_new_controllers_require_live_xinput_for_controls(self):
        from devices.categories.gamepad import GAMEPAD_MODELS, UniversalGamepad
        count = 0
        for (vid, pid), item in GAMEPAD_MODELS.items():
            if item["brand"] not in ("PDP", "Nacon", "PowerA", "Turtle Beach"):
                continue
            count += 1
            row = dict(vendor_id=vid, product_id=pid, usage_page=1, usage=5, path=b"pad")
            with patch("devices.protocols.xinput.connected_slots", return_value=[]) as slots:
                physical, = UniversalGamepad.detect_all([row])
                self.assertEqual(physical.get_info().capabilities, [])
                slots.return_value = [1]
                pad, = UniversalGamepad.detect_all([row])
                self.assertEqual(pad.brand, item["brand"])
                self.assertEqual(pad.xinput_slot, 1)
                self.assertIn("input_test", pad.get_info().capabilities)
                self.assertNotIn("lightbar", pad.get_info().capabilities)
                self.assertFalse(any(p.vendor_id for p in UniversalGamepad.detect_all([dict(row, usage=6)])))
        self.assertEqual(count, 10)

    def test_xinput_reports_levels_without_inventing_charge_or_percent(self):
        from devices.protocols import xinput
        from devices.categories.gamepad import UniversalGamepad
        def read(slot, index, ptr):
            ptr._obj.BatteryType, ptr._obj.BatteryLevel = kind, level
            return 0
        with patch.object(xinput, "_load_xinput") as load:
            getter = load.return_value.XInputGetBatteryInformation
            getter.side_effect = read
            kind = 2
            for level, expected in enumerate(("empty", "low", "medium", "full", None)):
                result = xinput.get_battery(0)
                self.assertIsNone(result["percent"])
                self.assertEqual(result["level"], expected)
                self.assertEqual(result["available"], expected is not None)
            kind = 1
            self.assertTrue(xinput.get_battery(0)["wired"])
            self.assertFalse(xinput.get_battery(0)["charging"])
            kind, level = 3, 1
            pad = UniversalGamepad("pad", "Pad", "Test", "xinput", 1, 1, xinput_slot=0)
            self.manager._devices["pad"] = pad
            notify = MagicMock()
            monitor = BackgroundMonitor(self.manager, self.config, self.engine, on_notify=notify)
            getter.reset_mock()
            self.assertEqual(pad.get_battery()["level"], "low")
            monitor._collect_batteries(False)
            monitor._collect_batteries(False)
            self.assertEqual(monitor.latest_batteries[0]["level"], "low")
            self.assertIsNone(monitor.latest_batteries[0]["percent"])
            getter.assert_called_once()
            notify.assert_called_once()

    def test_input_sample_handles_extremes_slot_zero_and_disconnect(self):
        import ctypes
        from devices.protocols import xinput
        from devices.categories.gamepad import UniversalGamepad
        self.assertEqual(ctypes.sizeof(xinput.XINPUT_STATE), 16)
        def read(slot, ptr):
            self.assertEqual(slot, 0)
            data = xinput.XINPUT_STATE(0xffffffff, 4098, 255, 0, -32768, 0, 0, 32767)
            ctypes.memmove(ptr, ctypes.byref(data), ctypes.sizeof(data))
            return 0
        with patch.object(xinput, "_load_xinput") as load:
            xi = load.return_value
            xi.XInputGetState.side_effect = read
            self.assertFalse(self.api.gamepad_inputs("missing")["ok"])
            self.assertFalse(xinput.read_inputs(4)["ok"])
            self.assertFalse(xinput.read_inputs(False)["ok"])
            xi.XInputGetState.assert_not_called()
            pad = UniversalGamepad("pad", "Pad", "Test", "xinput", 1, 1, xinput_slot=0)
            self.manager._devices["pad"] = pad
            self.assertEqual(self.api.gamepad_inputs("pad"), dict(ok=True, packet=0xffffffff,
                buttons=4098, lt=255, rt=0, lx=-32768, ly=0, rx=0, ry=32767))
            xi.XInputGetState.side_effect = None
            xi.XInputGetState.return_value = 1167
            self.assertFalse(self.api.gamepad_inputs("pad")["ok"])
            xi.XInputSetState.assert_not_called()

    def lighting_fixture(self):
        from devices.categories.gamepad import UniversalGamepad
        pad = UniversalGamepad("pad", "DualSense", "Sony", "dualsense", 1, 1, b"fake")
        self.manager._devices["pad"] = pad
        hid = self.enterContext(patch("devices.brands.sony.gamepad.hid.device")).return_value
        hid.write.side_effect = len
        hs = self.headset("asus_headset")
        hs._xfer.return_value = b"ok"
        scene = dict(ids=["pad", "asus_headset"], mode="fixed", brightness=50, color="#80ff00",
                     follow=True, sleep=True)
        return scene, hs, pad, hid

    def test_lighting_two_zones_and_clear_without_hardware_write(self):
        from devices.brands.logitech.g733 import LogitechG733
        scene, hs, pad, hid = self.lighting_fixture()
        dev = MagicMock(spec=LogitechG733)
        self.manager._devices["logitech-g733"] = dev
        dev.set_rgb_zone.side_effect = lambda z, m, c, b, speed: dict(
            ok=True, zone=z, mode=m, color=c, brightness=b, speed=speed)
        scene.update(ids=["logitech-g733", "asus_headset"], mode="breathing")
        self.assertTrue(self.api.apply_lighting(scene)["ok"])
        self.assertEqual([x.args[0] for x in dev.set_rgb_zone.call_args_list], [1, 0])
        for rgb in self.config.get_all()["g733"]["rgb"].values():
            self.assertEqual(rgb["mode"], "breathing")
        self.assertTrue(self.api.apply_lighting(dict(scene, ids=[], follow=False, sleep=False))["ok"])
        self.assertEqual(dev.set_rgb_zone.call_count, 2)
        hid.write.assert_not_called()

    def test_lighting_rejects_incompatible_effects_before_any_writes(self):
        scene, hs, pad, hid = self.lighting_fixture()
        for change in (dict(mode="cycle"), dict(color="#xxxxx0"), dict(ids=["pad","pad"]),
                       dict(brightness=True), dict(ids=["missing"]), dict(ids=["asus_headset", "missing"])):
            self.assertFalse(self.api.apply_lighting({**scene, **change})["ok"])
        pad.usb_output = False
        self.assertFalse(self.api.apply_lighting(scene)["ok"])
        hs._xfer.assert_not_called()
        hid.write.assert_not_called()

    def test_lighting_group_color_backup_and_profile_restore(self):
        from core.backup import export_settings, read_settings
        scene, hs, pad, hid = self.lighting_fixture()
        self.assertTrue(self.api.apply_lighting(scene)["ok"])
        self.assertEqual(pad._last_lightbar, "#408000")
        self.assertEqual(hs._lighting["color"], "#80ff00")
        self.assertEqual(hs._lighting["brightness"], 50)
        path = self.root / "lights.perixis"
        export_settings(self.config, path)
        self.assertEqual(read_settings(path)["app"]["lighting_sync"], scene)
        self.config.upsert_profile(dict(id="lights", name="Lights",
            g733=dict(rgb_mode="fixed", color_top="#0000ff", brightness=100)))
        before = self.config.get_all()
        self.assertTrue(self.engine.apply_profile("lights", temporary=True)["ok"])
        self.assertEqual(pad._last_lightbar, "#0000ff")
        self.assertEqual(hs._lighting["color"], "#0000ff")
        self.assertTrue(self.api.apply_lighting(scene)["temporary"])
        self.assertEqual(self.engine.end_temporary(), [])
        self.assertEqual(pad._last_lightbar, "#408000")
        self.assertEqual(hs._lighting["color"], "#80ff00")
        self.assertEqual(before, self.config.get_all())

    def test_lighting_sleep_preserves_state_and_skips_replacement(self):
        scene, hs, pad, hid = self.lighting_fixture()
        self.api.apply_lighting(scene)
        before = self.config.get_all()
        self.engine.lighting.display(True)
        self.assertEqual(hid.write.call_args.args[0][-3:], [0, 0, 0])
        self.assertEqual(pad._last_lightbar, "#408000")
        self.assertEqual(hs._lighting["mode"], "fixed")
        replacement = self.headset("asus_headset")
        self.engine.lighting.display(False)
        self.assertEqual(hid.write.call_args.args[0][-3:], [64, 128, 0])
        replacement._xfer.assert_not_called()
        self.assertEqual(self.config.get_all(), before)
        hid.reset_mock()
        self.config.set_app_setting("auto_reapply", False)
        self.engine.lighting.reconnect({"pad"})
        hid.write.assert_not_called()
        self.config.set_app_setting("auto_reapply", True)
        self.engine.lighting.reconnect({"pad"})
        hid.write.assert_called_once()

    def test_lighting_partial_failure_and_corsair_brightness(self):
        scene, hs, pad, hid = self.lighting_fixture()
        void = self.headset("corsair_void")
        void._xfer.return_value = b"ok"
        hs._xfer.return_value = None
        scene["ids"].append("corsair_void")
        res = self.api.apply_lighting(scene)
        self.assertEqual(res["failed"], ["asus_headset"])
        self.assertEqual(void._lighting["color"], "#408000")
        self.assertNotIn("lighting_sync", self.config.get_all()["app"])
        self.assertFalse(self.config.get_headset_settings("asus_headset").get("lighting"))

    def test_display_callback_filters_events_without_scanning(self):
        import ctypes
        from core.display_power import DISPLAY, PowerEvent
        monitor = BackgroundMonitor(self.manager, self.config, self.engine)
        event = PowerEvent((ctypes.c_ubyte * 16)(*DISPLAY), 4, 0)
        for state, wake in [(1, False), (2, False), (0, True), (0, False), (3, False), (1, True)]:
            event.state = state
            monitor._wake.clear()
            monitor.display._receive(None, 0x8013, ctypes.pointer(event))
            self.assertEqual(monitor._wake.is_set(), wake)
            self.assertFalse(monitor._usb_changed.is_set())

    def test_battery_history_observed_time_estimation_and_gaps(self):
        from core.battery_history import BatteryHistory
        path = self.root / "battery_history.json"
        history = BatteryHistory(path)
        def sample(t, p, charging=False):
            row = dict(id="hs", name="Headset", available=True, percent=p, charging=charging)
            result = history.record([row], t)
            return row["remaining_min"], result
        for minute in range(30):
            self.assertIsNone(sample(minute * 60, 80 - minute // 6)[0])
        self.assertEqual(sample(1800, 75)[0], 450)
        history.record([], 1820)
        sample(2600, 60)
        self.assertEqual(history.summary()[0]["seconds"], 1800)
        self.assertIsNone(sample(2660, 99, True)[0])
        self.assertEqual(sample(2720, 100)[1], ["hs"])
        self.assertEqual(sample(2780, 100)[1], [])
        history.flush()
        after = BatteryHistory(path).summary()[0]
        self.assertFalse(after["available"])
        self.assertEqual(after["seconds"], 60)
        self.assertEqual(after["points"][-1][1], 100)

    def test_per_device_notifications_do_not_add_hid_reads(self):
        dev = self.headset("steelseries_arctis")
        dev.get_battery = MagicMock(side_effect=[dict(available=True, percent=p, charging=c)
            for p, c in [(18, False), (17, False), (99, True), (100, False), (100, False)]])
        notify = MagicMock()
        monitor = BackgroundMonitor(self.manager, self.config, self.engine, on_notify=notify)
        self.api.monitor = monitor
        with patch("core.battery_history.time.time", side_effect=[1000, 1020, 1040, 1060, 1080]):
            monitor._poll_battery_once()
            self.assertTrue(self.api.set_battery_rule("steelseries_arctis", 20, True)["ok"])
            self.assertFalse(self.api.set_battery_rule("steelseries_arctis", 110, True)["ok"])
            for _ in range(4):
                monitor._poll_battery_once()
        self.assertEqual(dev.get_battery.call_count, 5)
        self.assertEqual(notify.call_count, 2)

    def test_legacy_shortcuts_survive_update_and_schema_one_restore(self):
        from core import backup
        data = self.config.get_all()
        data["app"]["prefer_foreground"] = True
        shortcuts = data["app"]["hotkeys"]
        shortcuts[0].pop("enabled")
        shortcuts[1]["enabled"] = False
        raw = json.dumps(data).encode()
        self.config.path.write_bytes(raw)
        self.api.config = ConfigManager(self.config.path)
        self.assertTrue(self.api.config.get_hotkeys()[0]["enabled"])
        self.api._release = dict(setup_url="setup", latest_version="99", sha256_setup="a"*64)
        with patch("main.update_session.start", return_value={"ok": True}) as start:
            self.assertTrue(self.api.start_app_update("setup", None, "99", "a"*64)["ok"])
            start.assert_called_once()
        self.assertEqual(self.config.path.read_bytes(), raw)
        path = self.root / "backups/before-update.perixis"
        saved = backup.read_settings(path)
        self.assertIs(saved["app"]["prefer_foreground"], True)
        shortcuts[0]["enabled"] = True
        self.assertEqual(saved["app"]["hotkeys"], shortcuts)
        doc = json.loads(path.read_bytes())
        app = doc["settings"]["app"]
        app.pop("prefer_foreground")
        app["hotkeys"][0].pop("enabled")
        path.write_text(json.dumps(doc), encoding="utf8")
        backup.restore_settings(self.config, backup.read_settings(path))
        self.assertIs(self.config.get_all()["app"]["prefer_foreground"], False)
        self.assertEqual(self.config.get_hotkeys(), shortcuts)

    def test_invalid_or_unwritable_backup_blocks_both_update_paths(self):
        import errno
        self.api._release = dict(setup_url="setup", latest_version="99", sha256_setup="a"*64)
        with patch("main.update_session.start") as start, patch("main.download_and_launch_updater") as launch:
            for exc, code in [(PermissionError(), "BACKUP_PERMISSION"),
                              (OSError(errno.ENOSPC, "full"), "BACKUP_SPACE"),
                              (OSError(), "BACKUP_IO")]:
                with patch("core.backup.write_json_atomic", side_effect=exc):
                    self.assertEqual(self.api.install_app_update("url")["error"], code)
                    self.assertEqual(self.api.start_app_update("setup", None, "99", "a"*64)["error"], code)
            app = self.config.data["app"]
            app["unknown_setting"] = True
            self.assertEqual(self.api.install_app_update("url")["error"], "BACKUP_INCOMPATIBLE")
            del app["unknown_setting"]
            app["hotkeys"][0]["enabled"] = "false"
            self.assertEqual(self.api.install_app_update("url")["error"], "BACKUP_INCOMPATIBLE")
            start.assert_not_called()
            launch.assert_not_called()

    def test_backup_round_trip_and_recovery_copy(self):
        from core import backup
        path = self.root / "settings.perixis"
        self.config.hide_device_pair(1, 2, name="Test", native=False)
        self.config.set_headset_setting("hs", "eq", [1] * 10)
        self.config.set_app_setting("battery_rules", {"hs": {"threshold": 10, "full": True}})
        self.config.set_app_setting("theme", "light")
        original = self.config.get_all()
        backup.export_settings(self.config, path)
        self.config.set_app_setting("theme", "dark")
        before = self.config.get_all()
        backup.restore_settings(self.config, backup.read_settings(path))
        self.assertEqual(self.config.get_all(), original)
        recovery = backup.read_settings(self.root / "backups/before-restore.perixis")
        self.assertFalse(recovery["app"]["start_with_windows"])
        recovery["app"]["start_with_windows"] = before["app"]["start_with_windows"]
        self.assertEqual(recovery, before)
        self.assertEqual(json.loads(self.config.path.read_bytes()), original)

    def test_backup_invalid_cancel_and_disk_error_leave_settings_untouched(self):
        from core import backup
        path = self.root / "settings.perixis"
        self.config.save()
        before = self.config.path.read_bytes()
        window = MagicMock()
        window.create_file_dialog.return_value = (str(path),)
        with patch("main.webview.windows", [window]):
            self.assertTrue(self.api.backup_settings()["ok"])
            window.create_confirmation_dialog.return_value = False
            self.assertTrue(self.api.backup_settings(True)["cancelled"])
            window.create_confirmation_dialog.return_value = True
            with patch("core.backup.write_json_atomic", side_effect=OSError()):
                self.assertFalse(self.api.backup_settings(True)["ok"])
            data = json.loads(path.read_bytes())
            data["settings"]["macros"][0]["steps"] = [{"type": "invalid"}]
            path.write_text(json.dumps(data))
            self.assertFalse(self.api.backup_settings(True)["ok"])
            path.write_bytes(b"x" * (backup.LIMIT + 1))
            self.assertFalse(self.api.backup_settings(True)["ok"])
        self.assertEqual(self.config.path.read_bytes(), before)

    def test_profile_audio_sessions_restore_independent_levels(self):
        from core import audio_manager as audio
        sessions = []
        for identifier, name, vol in [("one", "voice.exe", .12), ("two", "Voice.exe", .76),
                                      ("other", "app.exe", .5)]:
            session = MagicMock(InstanceIdentifier=identifier)
            session.Process.name.return_value = name
            session.SimpleAudioVolume.GetMasterVolume.return_value = vol
            sessions.append(session)
        with patch.object(audio.AudioUtilities, "GetAllSessions", return_value=sessions):
            levels = audio.apply_temporary_volume("Voice.exe", 22)
            self.assertEqual(levels, {"one": .12, "two": .76})
            for session in sessions[:2]:
                session.SimpleAudioVolume.SetMasterVolume.assert_called_once_with(.22, None)
            audio.restore_profile_volume("Voice.exe", levels)
            for session in sessions[:2]:
                self.assertEqual(session.SimpleAudioVolume.SetMasterVolume.call_args.args,
                                 (levels[session.InstanceIdentifier], None))
            sessions[2].SimpleAudioVolume.SetMasterVolume.assert_not_called()

    def test_profile_options_round_trip_and_disabled_controls(self):
        settings = {"disabled_controls": ["rgb", "eq", "sidetone", "win_key_lock"],
                    "app_volumes": {"Music.exe": 22}, "output_volume": 0}
        result = self.engine.update_profile("fps", settings)
        self.assertTrue(result["ok"])
        loaded = self.config.import_profile(result["profile"])
        for k, v in settings.items():
            self.assertEqual(loaded[k], v)
        dev = self.headset("steelseries_nova")
        self.engine.global_win_blocker = MagicMock()
        with patch("core.audio_manager.set_default_output_volume", return_value={"output_volume": 0}) as master, \
             patch("core.audio_manager.set_app_audio_volume", return_value={"ok": True}) as app:
            self.assertTrue(self.engine.apply_profile(loaded["id"])["ok"])
            master.assert_called_once_with(0)
            app.assert_called_once_with("Music.exe", 22)
        dev._xfer.assert_not_called()
        self.engine.global_win_blocker.set_enabled.assert_not_called()
        self.assertFalse(self.engine.update_profile("fps", {"output_volume": -1})["ok"])
        self.assertEqual(self.config.get_profile("fps")["output_volume"], 0)

    def test_discovery_reuses_interfaces_without_sharing_usb_paths(self):
        rows = [dict(vendor_id=0x1234, product_id=n, usage_page=1, usage=2, interface_number=1,
                     serial_number="test-serial", path=b"test-path") for n in range(20, 25)]
        with patch("hid.enumerate", return_value=rows) as scan:
            result = self.manager.discover_unknown_devices()
        self.assertEqual(len(result), 5)
        scan.assert_called_once_with()
        self.assertTrue(all(d["category_guess"] == "mouse" for d in result))
        self.assertNotIn("test-path", str(result))
        self.assertNotIn("test-serial", str(result))

    def test_shortcut_never_dispatches_partial_combo(self):
        from core import macro_engine
        with patch.object(macro_engine, "_send_inputs") as send:
            for key in ("CTRL+TYPO", "X+", "CTRL++V", "ALT+ALT"):
                macro_engine._send_key_combo(key)
                self.assertFailure(self.api.save_macro(dict(name="Bad", trigger="mouse_x1",
                                   steps=[dict(type="key", value=key)])))
            send.assert_not_called()
            macro_engine._send_key_combo("CTRL+C")
            self.assertEqual(send.call_count, 2)
        self.assertTrue(self.api.save_macro(dict(name="Copy", trigger="mouse_x1",
                        steps=[dict(type="key", value="CTRL+C")]))["ok"])

    def test_macro_step_zero_and_custom_delay(self):
        from core.macro_engine import play_macro_steps
        with patch("core.macro_engine.time.sleep") as sleep:
            play_macro_steps([{"type": "delay", "value": ms} for ms in (0, 125, 0)])
            sleep.assert_called_once_with(0.125)

    def test_macro_edit_persists_binding_once_and_rejects_truncation(self):
        from core.macro_engine import MouseMacroEngine
        old = self.config.get_macros()[0]
        self.config.set_macro_enabled(old["id"], True)
        new = dict(old, id=None, enabled=True, name="Other")
        with patch.object(self.config, "save", wraps=self.config.save) as save:
            result = self.api.save_macro(new)
            save.assert_called_once()
        self.assertTrue(result["ok"])
        self.assertFalse(result["macros"][0]["enabled"])
        edit = dict(result["macro"], trigger="mouse_middle", enabled=False, repeat=6)
        result = self.api.save_macro(edit)
        self.assertEqual(len(result["macros"]), 2)
        self.assertEqual(result["macros"][1], edit)
        for bad in (dict(steps=edit["steps"] * 17), dict(steps=[{}]), dict(trigger=None), dict(repeat=True)):
            self.assertFailure(self.api.save_macro({**edit, **bad}))
        self.assertEqual(self.config.get_macros()[1], edit)
        engine = MouseMacroEngine(self.config)
        with engine._playing:
            self.assertEqual(engine.test_macro(edit["id"])["error"], "MACRO_BUSY")
        engine.stop()

    def test_profile_preview_uses_metadata_without_writes_or_probes(self):
        from devices.brands.logitech.mouse import LogitechGMouse
        from devices.brands.wraith.w1 import WraithW1
        logi = LogitechGMouse(b"", 0xc547, LOGITECH_MICE[0xc547])
        logi._hidpp_req = MagicMock(side_effect=AssertionError("unexpected HID++ probe"))
        with patch.object(WraithW1, "_start_input_listener"):
            w1 = WraithW1(b"")
        w1.init_device = MagicMock(side_effect=AssertionError("unexpected init"))
        self.manager._devices.update(mouse=logi, wraith=w1)
        nova = self.headset("steelseries_nova")
        self.config.upsert_profile(dict(id="plan", name="Plan", disabled_controls=["eq"],
            g733={"rgb_mode":"fixed", "eq":[0]*10, "sidetone":0}, w1={"polling_hz":4000,"dpi_slot":1},
            keyboard={"win_key_lock":False}, output_volume=0, app_volumes={"Chat.exe":42}))
        before = self.config.get_all()
        self.engine.temporary_id = "match"
        self.assertFalse(self.api.preview_profile("missing")["ok"])
        def preview():
            result = self.api.preview_profile("plan")
            self.assertTrue(result["ok"])
            return {(r["name"], r["control"]):(r["status"], r["value"]) for r in result["rows"]}
        rows = preview()
        self.assertEqual(rows[(logi.meta["name"],"polling_rate")], ("pending", None))
        self.assertEqual(rows[(logi.meta["name"],"dpi_slot")][0], "skip")
        self.assertEqual(rows[(w1.get_info().name,"dpi_slot")], ("planned", 2))
        self.assertEqual(rows[("steelseries_nova","sidetone")], ("planned", 0))
        self.assertNotIn(("steelseries_nova", "eq"), rows)
        self.assertEqual(rows[("Windows","output")], ("planned", 0))
        self.assertEqual(rows[("Chat.exe","output")], ("pending", 42))
        logi._rate_codes = {125:8, 1000:1}
        self.assertEqual(preview()[(logi.meta["name"],"polling_rate")], ("planned", 1000))
        self.assertEqual(self.engine.temporary_id, "match")
        self.assertEqual(self.config.get_all(), before)
        logi._hidpp_req.assert_not_called()
        w1.init_device.assert_not_called()
        nova._xfer.assert_not_called()

    def test_preview_follows_group_lighting_and_disconnected_devices(self):
        from devices.categories.gamepad import UniversalGamepad
        pad = UniversalGamepad("pad", "Pad", "Test", "dualsense", 1, 1, hid_path=b"test")
        self.manager._devices["pad"] = pad
        self.config.set_app_setting("lighting_sync", dict(ids=["pad"], follow=True, sleep=False,
            color="#000000", mode="fixed", brightness=75))
        self.config.upsert_profile(dict(id="plan", name="Plan", g733={"rgb_mode":"cycle"}))
        self.assertEqual(self.api.preview_profile("plan")["rows"][0]["status"], "skip")
        self.config.upsert_profile(dict(id="plan", name="Plan", g733={"rgb_mode":"off"}))
        self.assertEqual(self.api.preview_profile("plan")["rows"][0]["status"], "planned")
        self.manager._devices.pop("pad")
        self.assertFalse(self.api.preview_profile("plan")["rows"])

    def test_auto_profile_change_event_only_on_transition(self):
        config, engine = MagicMock(), MagicMock()
        config.get_all.return_value = dict(app={}, profiles=[dict(id="game", exe_triggers=["test.exe"])])
        events = []
        monitor = BackgroundMonitor(self.manager, config, engine, on_game_change=events.append)
        row = MagicMock(info={"pid": 1, "name": "test.exe"})
        with patch("core.monitor.psutil.process_iter", side_effect=[[row], []]), patch("core.monitor.psutil.Process") as process:
            process.return_value.name.return_value = "test.exe"
            monitor._poll_games_once()
            monitor._poll_games_once()
            process.return_value.name.return_value = "else.exe"
            engine.end_temporary.return_value = []
            monitor._poll_games_once()
        self.assertEqual([event["auto_profile_id"] for event in events], ["game",None])
        engine.end_temporary.assert_called_once()

    def test_foreground_priority_is_optional_and_keeps_unlinked_windows_stable(self):
        cfg, engine = MagicMock(), MagicMock()
        cfg.get_all.return_value = {"app": {"prefer_foreground": True}, "profiles": [
            dict(id="a", exe_triggers=["a.exe"]), dict(id="b", exe_triggers=["b.exe"])]}
        monitor = BackgroundMonitor(self.manager, cfg, engine)
        with patch("core.monitor.foreground_app") as focus, patch("core.monitor.psutil.Process") as process, \
             patch("core.monitor.psutil.process_iter") as scan:
            focus.side_effect = [("A.exe", 1), ("b.exe", 2), ("other.exe", 3), ("", None)]
            process.return_value.name.return_value = "b.exe"
            for _ in range(4):
                monitor._check_games()
            cfg.get_all.return_value["app"]["prefer_foreground"] = False
            monitor._check_games()
            self.assertEqual(focus.call_count, 4)
            self.assertEqual([c.args[0] for c in engine.apply_profile.call_args_list], ["a", "b"])
            scan.assert_not_called()
            engine.end_temporary.assert_not_called()

    def test_trigger_conflicts_and_same_profile_process_handover(self):
        from core.monitor import profile_triggers
        profiles = [dict(id="first", exe_triggers=["GAME.exe"]),
                    dict(id="second", exe_triggers=["game.EXE", "next.exe", "NEXT.exe"])]
        assignments, conflicts = profile_triggers(profiles)
        self.assertEqual(conflicts, {"game.exe": "second"})
        self.assertEqual(assignments["game.exe"]["id"], "second")
        config, engine = MagicMock(), MagicMock()
        config.get_all.return_value = dict(app={}, profiles=profiles)
        monitor = BackgroundMonitor(self.manager, config, engine)
        first = MagicMock(info={"pid": 7, "name": "game.exe"})
        second = MagicMock(info={"pid": 9, "name": "next.exe"})
        with patch("core.monitor.psutil.process_iter", side_effect=[[first], [second]]) as scan, patch("core.monitor.psutil.Process") as proc:
            monitor._check_games()
            proc.return_value.name.return_value = "next.exe"
            monitor._check_games()
            self.assertEqual(monitor.get_game_status()["detected_game"], "next.exe")
            monitor._check_games()
            self.assertEqual(scan.call_count, 2)
            engine.apply_profile.assert_called_once_with("second", temporary=True)

    def test_temporary_profile_restores_audio_and_headset_without_persisting(self):
        self.config.upsert_profile(dict(id="match", name="Match", exe_triggers=["match.exe"],
                                        g733={"sidetone": 33}, app_volumes={"Chat.exe": 17}))
        dev = self.headset("steelseries_arctis")
        dev.get_state = MagicMock(return_value={"sidetone": 5})
        dev.set_sidetone = MagicMock(return_value={"ok": True})
        monitor = BackgroundMonitor(self.manager, self.config, self.engine)
        before = self.config.get_all()
        process = MagicMock(info={"pid": 8, "name": "MATCH.exe"})
        with patch("core.monitor.psutil.process_iter", side_effect=[[process], []]), \
             patch("core.monitor.psutil.Process", side_effect=__import__("psutil").NoSuchProcess(8)), \
             patch("core.audio_manager.apply_temporary_volume", return_value={"session": .71}) as apply, \
             patch("core.audio_manager.set_app_audio_volume", return_value={"ok": True}), \
             patch("core.audio_manager.restore_profile_volume") as undo:
            monitor._check_games()
            self.assertEqual(self.engine.temporary_id, "match")
            dev.set_sidetone.assert_called_once_with(33)
            monitor._check_games()
            apply.assert_called_once_with("Chat.exe", 17)
            undo.assert_called_once_with("Chat.exe", {"session": .71})
        self.assertEqual(dev.set_sidetone.call_args.args, (5,))
        self.assertIsNone(self.engine.temporary_id)
        self.assertEqual(self.config.get_all(), before)

    def test_profile_failure_rolls_back_successes_and_ignores_replacement_device(self):
        self.config.upsert_profile(dict(id="test", name="Test", g733={"sidetone": 25}, output_volume=20))
        dev = self.headset("steelseries_arctis")
        dev.get_state = MagicMock(return_value={"sidetone": 12})
        dev.set_sidetone = MagicMock(return_value={"ok": True})
        with patch("core.audio_manager.apply_temporary_volume", side_effect=OSError()):
            self.assertFalse(self.engine.apply_profile("test", temporary=True)["ok"])
        self.assertEqual([a.args for a in dev.set_sidetone.call_args_list], [(25,), (12,)])
        self.config.upsert_profile(dict(id="test", name="Test", g733={"sidetone": 25}))
        self.assertTrue(self.engine.apply_profile("test", temporary=True)["ok"])
        self.headset("steelseries_arctis")
        self.engine.end_temporary()
        self.assertEqual(dev.set_sidetone.call_count, 3)

    def test_unconfirmed_temporary_write_restores_original_once(self):
        from devices.brands.wraith.w1 import WraithW1
        self.config.upsert_profile(dict(id="match", name="Match", w1={"polling_hz": 2000}))
        dev = MagicMock(spec=WraithW1)
        dev.get_info.return_value.name = "W1"
        dev.polling_rates = [500, 2000]
        dev.get_state.return_value = {"polling_hz": 500}
        dev.set_polling_rate.side_effect = [{"ok": False, "error": "POLLING_NOT_CONFIRMED"}, {"ok": True}]
        self.manager._devices["mouse"] = dev
        self.assertFalse(self.engine.apply_profile("match", temporary=True)["ok"])
        self.engine.end_temporary()
        self.assertEqual([c.args[0] for c in dev.set_polling_rate.call_args_list], [2000, 500])

    def test_auto_disabled_restores_mouse_and_windows_once(self):
        from devices.brands.wraith.w1 import WraithW1
        self.config.upsert_profile(dict(id="match", name="Match", exe_triggers=["game.exe"],
                                        w1={"dpi_slot": 3, "polling_hz": 2000},
                                        keyboard={"win_key_lock": True}))
        mouse = MagicMock(spec=WraithW1)
        mouse.polling_rates = [500, 1000, 2000]
        mouse.get_info.return_value.name = "Test"
        mouse.get_state.return_value = {"active_dpi_slot": 1, "polling_hz": 500}
        mouse.switch_dpi_slot.return_value = mouse.set_polling_rate.return_value = {"ok": True}
        self.manager._devices["test"] = mouse
        lock = self.engine.global_win_blocker = MagicMock(enabled=False)
        lock.set_enabled.side_effect = lambda value: value
        monitor = BackgroundMonitor(self.manager, self.config, self.engine)
        with patch("core.monitor.psutil.process_iter", return_value=[MagicMock(info={"pid": 1, "name": "game.exe"})]):
            monitor._check_games()
            self.config.set_app_setting("auto_game_profiles", False)
            monitor._check_games()
            monitor._check_games()
        mouse.get_state.assert_called_once()
        self.assertEqual([a.args for a in mouse.switch_dpi_slot.call_args_list], [(3,), (1,)])
        self.assertEqual([a.args for a in mouse.set_polling_rate.call_args_list], [(2000,), (500,)])
        self.assertEqual([a.args for a in lock.set_enabled.call_args_list], [(True,), (False,)])

    def test_logitech_battery_poll_only_probes_battery_features(self):
        from devices.brands.logitech.mouse import LogitechGMouse, LOGITECH_MICE
        for asleep, budget in ((False, 4), (True, 8)):
            with self.subTest(asleep=asleep), patch("time.monotonic", return_value=100) as clock:
                dev = LogitechGMouse(b"", 0xc547, LOGITECH_MICE[0xc547])
                self.manager._devices["mouse"] = dev
                def report(index, fn, params=None):
                    if asleep:
                        return None
                    if index:
                        return [17, 1, 4, 0, 71, 0, 0]
                    feature = params[0] * 256 + params[1]
                    return [17, 1, 0, 0, {0x1004: 4, 0x2201: 3, 0x8060: 2}.get(feature, 0)]
                dev._hidpp_req = MagicMock(side_effect=report)
                dev.get_info()
                dev._hidpp_req.reset_mock()
                monitor = BackgroundMonitor(self.manager, MagicMock(), MagicMock())
                for _ in range(4):
                    clock.return_value += 20
                    monitor._collect_batteries(False)
                    sample = monitor.latest_batteries[0]
                    self.assertEqual(sample["percent"], None if asleep else 71)
                    self.assertEqual(sample["name"], dev.meta["name"])
                self.assertEqual(dev._hidpp_req.call_count, budget)
                for args, kwargs in dev._hidpp_req.call_args_list:
                    if args[0] == 0:
                        self.assertIn(args[2][:2], ([16, 4], [16, 0]))

    def test_hidpp_extended_rates_and_failed_confirmation(self):
        from devices.brands.logitech.mouse import LogitechGMouse
        dev = LogitechGMouse(b"", 0xc54d, LOGITECH_MICE[0xc54d])
        dev.get_feature_index = lambda f: 7 if f == 0x8061 else None
        dev._hidpp_req = MagicMock(side_effect=[[0,0,0,0,0,0x58], [1], [0,0,0,0,6], [1]] + [[0,0,0,0,6]] * 3)
        self.assertEqual(dev.polling_rates, (1000, 2000, 8000))
        self.assertFalse(dev.set_polling_rate(4000)["ok"])
        self.assertTrue(dev.set_polling_rate(8000)["ok"])
        self.assertEqual(dev.set_polling_rate(2000)["error"], "POLLING_NOT_CONFIRMED")
        self.assertEqual([c.args for c in dev._hidpp_req.call_args_list],
                         [(7,1), (7,3,[6]), (7,2), (7,3,[4])] + [(7,2)] * 3)

    def test_hidpp_sensor_choices_and_invalid_reports(self):
        from devices.protocols.hidpp_mouse import dpi_choices, rate_codes
        from devices.brands.logitech.mouse import LogitechGMouse
        header = [0x11, 1, 2, 0x1b, 0]
        self.assertEqual(dpi_choices(header + [1,144,0xe0,100,3,32,0,0]), (400,500,600,700,800))
        for data in ([], [0xe0,50], [1,144,0xe0,0], [1,144,0xe0,50,1,145], [1,144,0,50]):
            self.assertEqual(dpi_choices(header + data), ())
        self.assertFalse(rate_codes(header, True))
        self.assertEqual(rate_codes([0,0,0,0,0x89], False), {125:8,250:4,1000:1})
        dev = LogitechGMouse(b"", 0xc547, LOGITECH_MICE[0xc547])
        dev.get_feature_index = lambda f: 2 if f == 0x2201 else None
        dev._hidpp_req = MagicMock(side_effect=[header + [1,144,3,32,6,64,0,0],
                                               [1], header + [3,32], [1]] + [header + [0,0,3,32]] * 3)
        self.assertFalse(dev.set_dpi(850)["ok"])
        self.assertTrue(dev.set_dpi(800)["ok"])
        self.assertEqual(dev.set_dpi(1600)["error"], "DPI_NOT_CONFIRMED")
        self.assertEqual([c.args for c in dev._hidpp_req.call_args_list],
                         [(2,1,[0]),(2,3,[0,3,32]),(2,2,[0]),(2,3,[0,6,64])] + [(2,2,[0])] * 3)

    def test_mouse_dpi_read_only_and_no_hid_for_pointer_speed(self):
        from devices.brands.logitech.mouse import LogitechGMouse
        dev = LogitechGMouse(b"", 0xc547, LOGITECH_MICE[0xc547])
        self.manager._devices["mouse"] = dev
        dev.get_feature_index = MagicMock(side_effect=lambda f: 2 if f == 0x2201 else None)
        dev._hidpp_req = MagicMock(side_effect=[[17, 1, 2, 0, 0, 2, 238], None])
        with patch.object(dev, "set_pointer_speed", return_value={"ok": True}):
            self.assertTrue(self.api.family_mouse_set("mouse", "speed", 10)["ok"])
            dev.get_feature_index.assert_not_called()
        with patch("devices.brands.logitech.mouse.get_windows_mouse_settings",
                   return_value=dict(pointer_speed=10, enhance_precision=False)):
            state = self.api.get_device_state("mouse")
        self.assertEqual(state["dpi"], 750)
        self.assertNotIn("dpi", state["capabilities"])
        self.assertIn("dpi_read", state["support"]["readings"])

    def test_mouse_bridge_skips_unverified_settings_before_dispatch(self):
        dev = AsusRogMouse(b"", 0x0B05, 0x1A96, ASUS_MICE[0x0B05, 0x1A96])
        self.manager._devices["mouse"] = dev
        with patch.object(dev, "set_dpi") as send:
            self.assertFalse(self.api.family_mouse_set("mouse", "dpi", 1800)["ok"])
            send.assert_not_called()

    def test_profile_adapts_polling_and_reports_partial_failure(self):
        from devices.brands.logitech.mouse import LogitechGMouse
        logi = LogitechGMouse(b"", 0xC547, LOGITECH_MICE[0xC547])
        self.manager._devices["mouse"] = logi
        logi.get_feature_index = lambda feature: 1 if feature == 0x8060 else None
        logi._hidpp_req = MagicMock(side_effect=[[0, 0, 0, 0, 0x8b], [1], [0, 0, 0, 0, 1]])
        self.enterContext(patch.object(self.engine.global_win_blocker, "set_enabled", return_value=True))
        self.headset("blk_5565")
        result = self.engine.apply_profile("fps")
        self.assertTrue(result["ok"], result)
        self.assertEqual([c.args for c in logi._hidpp_req.call_args_list],
                         [(1, 0), (1, 2, [1]), (1, 1)])
        logi._hidpp_req.side_effect = None
        self.assertIn(logi.meta["name"], result["applied"])
        self.assertTrue(result["skipped"])
        logi._hidpp_req.return_value = None
        self.config.set_app_setting("active_profile_id", "default")
        result = self.engine.apply_profile("fps")
        self.assertFailure(result)
        self.assertNotIn(logi.meta["name"], result["applied"])
        self.assertTrue(result["errors"])
        self.assertEqual(self.config.get_all()["app"]["active_profile_id"], "default")

    def test_rest_measurement_uses_unchanged_packets_and_asymmetric_limits(self):
        import subprocess
        from pathlib import Path
        js = """
const fs = require("fs"), assert = require("assert/strict");
eval(fs.readFileSync("ui/js/categories/gamepad.js", "utf8"));
const measure = stickRestMeasurement();
for(let i = 0; i < 39; i++) assert.equal(measure({lx:-32768, ry:0}), null);
assert.equal(measure({lx:0, rx:32767, ry:32767}), "L 97.5% / 100.0% · R 2.5% / 100.0%");
assert.equal(stickDistance(0,0), 0);
"""
        subprocess.run(["node", "-e", js], cwd=Path(__file__).resolve().parents[1], check=True)

    def test_keyboard_lock_single_owner_across_scan_and_profiles(self):
        from devices.generic.keyboard import GLOBAL_WIN_BLOCKER
        from devices.brands.gamepower.keyboard import GamepowerKeyboard
        from devices.generic.usb import GenericUSBDevice
        first = GamepowerKeyboard()
        second = GenericUSBDevice("x", "kb", "test", "keyboard", 1, 2)
        self.manager._devices.update(a=first, b=second)
        self.assertIs(first.win_blocker, second.win_blocker)
        self.assertIs(first.win_blocker, self.api.global_win_blocker)
        with patch.object(GLOBAL_WIN_BLOCKER, "set_enabled", return_value=True) as setter:
            self.assertTrue(self.api.set_any_win_key_lock(True)["ok"])
            setter.assert_called_once_with(True)
            setter.reset_mock()
            self.engine.apply_profile("fps")
            self.manager.close_all()
            setter.assert_called_once_with(True)

    def test_duplicate_pads_and_verified_xinput_slot(self):
        from devices.categories.gamepad import UniversalGamepad
        rows = [dict(vendor_id=0x045E, product_id=0x028E, usage_page=1, usage=5, interface_number=0, path=p) for p in (b"a", b"b")]
        with patch("hid.enumerate", return_value=rows), patch("devices.protocols.xinput._load_xinput") as load:
            xi = load.return_value
            xi.XInputGetState.side_effect = lambda slot, ptr: 0 if slot in (2, 3) else 1167
            self.manager.scan()
            pads = [p for p in self.manager.list_devices().values() if getattr(p, "hid_path", None)]
            self.assertEqual(len({p.device_id for p in pads}), 2)
            self.assertFailure(pads[0].test_vibration())
            xi.XInputSetState.assert_not_called()
            rows.pop()
            xi.XInputGetState.side_effect = lambda slot, ptr: 0 if slot == 3 else 1167
            pad, = UniversalGamepad.detect_all()
            self.assertEqual(pad.xinput_slot, 3)
            xi.XInputSetState.return_value = 1167
            self.assertFailure(pad.test_vibration())
            self.assertEqual(xi.XInputSetState.call_args.args[0], 3)
            xi.XInputSetState.side_effect = [0, 0]
            with patch("devices.protocols.xinput.time.sleep"):
                self.assertTrue(pad.test_vibration()["ok"])

    def test_eq_memory_is_per_headset_and_only_recall_writes(self):
        from core.backup import validate
        dev = self.headset("steelseries_nova")
        self.headset("steelseries_arctis")
        for slot, gains in [("D", [0]*10), ("A", [13]*10), ("B", [False]*10), ("A", [1]*9)]:
            self.assertFailure(self.api.save_eq_slot("steelseries_nova", slot, gains))
        self.assertFailure(self.api.save_eq_slot("steelseries_arctis", "A", [1]*10))
        for slot in ("A", "B", "C"):
            self.assertTrue(self.api.save_eq_slot("steelseries_nova", slot, [1]*10)["ok"])
        self.api.save_eq_slot("steelseries_nova", "B", [-5]*10)
        slots = self.api.get_device_state("steelseries_nova")["eq_slots"]
        self.assertEqual(slots, {"A":[1]*10, "B":[-5]*10, "C":[1]*10})
        self.assertFalse(self.config.get_headset_settings("steelseries_arctis"))
        self.assertEqual(ConfigManager(self.config.path).get_headset_settings("steelseries_nova")["eq_slots"], slots)
        self.assertTrue(all(args.args[0][1] == 0xB0 for args in dev._xfer.call_args_list))
        data = self.config.get_all()
        validate(data)
        data["headset_settings"]["steelseries_nova"]["eq_slots"]["A"] = [14]*10
        with self.assertRaises(ValueError):
            validate(data)

    def test_audio_rejects_different_usb_id_and_partial_name(self):
        from core import audio_manager as audio
        actor = audio._AudioSTAActor()
        self.addCleanup(actor.stop)
        with patch.object(audio, "_AUDIO_STA", actor), patch.object(audio, "AudioUtilities") as util:
            collection = util.GetDeviceEnumerator.return_value.EnumAudioEndpoints.return_value
            collection.GetCount.return_value = 1
            wrapped = util.CreateDevice.return_value
            wrapped.id, wrapped.FriendlyName = "wrong", "Headset G733"
            wrapped.properties = {audio._AUDIO_HW_PROP_KEYS[0]: "USB VID_046D&PID_1234"}
            manager = audio.AudioManager("G733", vendor_id=0x046d, product_id=0x5678)
            self.assertFailure(manager.set_output_mute(True))
            wrapped.properties = {}
            wrapped.FriendlyName = "Headset G7330"
            self.assertFailure(manager.set_output_mute(True))
            collection.Item.return_value.Activate.assert_not_called()

    def test_audio_matches_unique_endpoint_then_pins_id(self):
        from core import audio_manager as audio
        actor = audio._AudioSTAActor()
        self.addCleanup(actor.stop)
        with patch.object(audio, "_AUDIO_STA", actor), patch.object(audio, "AudioUtilities") as util:
            enum = util.GetDeviceEnumerator.return_value
            collection = enum.EnumAudioEndpoints.return_value
            collection.GetCount.return_value = 1
            wrapped = util.CreateDevice.return_value
            wrapped.id, wrapped.FriendlyName = "first", "Speakers"
            manager = audio.AudioManager("ATK N9")
            self.assertFailure(manager.set_output_volume(32))
            enum.GetDefaultAudioEndpoint.assert_not_called()
            collection.Item.return_value.Activate.assert_not_called()
            wrapped.FriendlyName = "Headphones ATK N9"
            state = manager.get_audio_state()
            self.assertTrue(state["matched_endpoint"])
            self.assertEqual(state["endpoint_id"], "first")
            wrapped.FriendlyName = "Renamed"
            self.assertTrue(manager.set_output_mute(True)["ok"])
            wrapped.id, wrapped.FriendlyName = "other", "ATK N9"
            self.assertFailure(manager.set_output_mute(False))

    def test_sta_timeout_cancels_queued_and_late_work(self):
        from core.audio_manager import _AudioSTAActor
        actor = _AudioSTAActor()
        self.addCleanup(actor.stop)
        gate, writes = threading.Event(), []
        def slow():
            gate.wait(1)
            actor.check_active()
            writes.append("late")
        with self.assertRaises(TimeoutError):
            actor.call(slow, timeout=0.03)
        with self.assertRaises(TimeoutError):
            actor.call(lambda: writes.append("queued"), timeout=0.01)
        gate.set()
        actor.call(lambda: writes.append("new"))
        self.assertEqual(writes, ["new"])

    def test_macro_blocks_only_physical_bound_down_and_up(self):
        from core.macro_engine import MouseMacroEngine
        self.config.get_macros = MagicMock(return_value=[
            dict(enabled=True, trigger="mouse_x1", block_original=True),
            dict(enabled=True, trigger="mouse_middle", block_original=False)])
        engine = MouseMacroEngine(self.config)
        engine._dispatch = MagicMock()
        self.assertTrue(engine._handle_button(0x20B, 1 << 16, 0))
        self.assertTrue(engine._handle_button(0x20C, 1 << 16, 0))
        self.assertFalse(engine._handle_button(0x20B, 1 << 16, 1))
        self.assertFalse(engine._handle_button(0x20B, 2 << 16, 0))
        engine._dispatch.assert_called_once()
        self.assertFalse(engine._handle_button(0x207, 0, 0))
        self.assertEqual(engine._dispatch.call_count, 2)

    def test_hotkey_reload_unregisters_and_propagates_conflict(self):
        from core import hotkeys
        enabled = lambda: self.config.get_all()["app"]["hotkeys_enabled"]
        self.config.set_app_setting("hotkeys", [dict(action="test", combo="Ctrl+F1", enabled=True)])
        manager = hotkeys.GlobalHotkeyManager(lambda _: None, enabled, self.config.get_hotkeys)
        self.api.hotkeys = manager
        with patch.object(hotkeys.user32, "RegisterHotKey", return_value=1) as register, \
             patch.object(hotkeys.user32, "UnregisterHotKey") as unregister:
            manager.start()
            try:
                self.assertTrue(self.api.set_app_setting("hotkeys_enabled", False)["ok"])
                unregister.assert_called_once_with(None, 1)
                self.assertEqual(register.call_count, 1)
                self.api.set_app_setting("hotkeys_enabled", True)
                register.side_effect = [0, 1]
                with patch.object(hotkeys.kernel32, "GetLastError", return_value=1409):
                    result = self.api.set_hotkey_binding("test", "Ctrl+F2")
                self.assertFailure(result)
                self.assertIn("1409", result["error"])
                self.assertEqual(self.config.get_hotkeys()[0]["combo"], "Ctrl+F1")
            finally:
                manager.stop()
            self.assertFalse(manager._thread.is_alive())

    def test_passive_battery_retries_skip_keyboard_and_accept_live_report(self):
        from devices.brands.wraith.w1 import WraithW1
        from devices.brands.gamepower.keyboard import GamepowerKeyboard
        from core.monitor import BackgroundMonitor
        with patch.object(WraithW1, "_start_input_listener"):
            mouse = WraithW1(b"")
        mouse._query_cmd = MagicMock(return_value=None)
        kb = GamepowerKeyboard()
        kb.get_info = MagicMock(wraps=kb.get_info)
        manager, config = MagicMock(), MagicMock()
        config.get_all.return_value = {"app": {}}
        manager.list_devices.return_value = {"kb": kb, "mouse": mouse}
        monitor = BackgroundMonitor(manager, config, None)
        with patch("time.monotonic", return_value=100) as clock:
            for _ in range(10):
                monitor._collect_batteries(False)
            kb.get_info.assert_not_called()
            mouse._query_cmd.assert_called_once()
            clock.return_value += 1
            self.assertFailure(mouse.get_battery())
            self.assertEqual(mouse._query_cmd.call_count, 2)
            mouse._parse_input_report([74, 1, 0, 0, 1, 0, 0])
            self.assertEqual(mouse.get_battery()["percent"], 74)

    def test_battery_dpi_expiry_removes_stale_values(self):
        from devices.brands.wraith.w1 import WraithW1
        pair = (0x373B, 0x1085)
        c = CompxMouse(b"", *pair, COMPX_MICE[pair])
        a = AsusRogMouse(b"", 0x0B05, 0x1A96, ASUS_MICE[0x0B05, 0x1A96])
        with patch.object(WraithW1, "_start_input_listener"):
            w = WraithW1(b"")
        c._compx_xfer = MagicMock(side_effect=[[8, 4, 0, 0, 0, 0, 67, 0], None])
        a._rog_xfer = MagicMock(side_effect=[[0x12, 7, 0, 0, 67], None])
        w.prime_status = MagicMock()
        with patch("time.monotonic", return_value=100) as now:
            w._parse_input_report([67, 1, 0, 0, 1, 0, 0])
            for dev in (a, c, w):
                self.assertEqual(dev.get_battery()["percent"], 67)
                self.assertEqual(dev.get_battery()["percent"], 67)
            now.return_value += 13
            for dev in (a, c, w):
                self.assertFailure(dev.get_battery())
            w.prime_status.assert_called_once()
            w._query_cmd = MagicMock(return_value=[9, 140, 0, 15, 0])
            from devices.protocols.compx import _encode_dpi_block
            def read_block(cmd, addr, read_len):
                block = [1,84,2,83,0,85,0,85,0,85] if addr == 0 else _encode_dpi_block(800)[1] * 2
                return [8,8,0,0,addr,read_len] + block
            c._compx_xfer = MagicMock(side_effect=read_block)
            for read, query in [(w.read_all_dpi, w._query_cmd), (c.read_dpi_slots, c._compx_xfer)]:
                self.assertEqual(read()[0]["dpi"], 800)
                query.side_effect = None
                query.return_value = None
                self.assertEqual(read()[0]["dpi"], 800)
                now.return_value += 15
                self.assertFailure(read())

    def test_battery_tray_keeps_update_before_thread_start(self):
        from core import battery_tray
        icon = battery_tray.BatteryTrayIcon("test", "Test", lambda: None)
        with patch.object(battery_tray.threading, "Thread") as thread, \
             patch.object(battery_tray, "GuidTrayIcon") as tray, \
             patch.object(battery_tray, "render_battery_badge_image") as draw:
            icon.start()
            icon.update(83, True)
            thread.call_args.kwargs["target"]()
            draw.assert_called_once_with(83, True, "")
            self.assertIn("83", tray.call_args.args[2])

    def test_atomic_save_preserves_previous_file_on_replace_error(self):
        self.config.save()
        original = self.config.path.read_bytes()
        self.config.data["app"]["theme"] = "new"
        with patch("core.config_manager.os.replace", side_effect=OSError("busy")) as replace, \
             patch("core.config_manager.os.fsync", wraps=os.fsync) as sync:
            with self.assertRaises(OSError):
                self.config.save()
            sync.assert_called_once()
            self.assertEqual(replace.call_args.args[0].parent, self.config.path.parent)
        self.assertEqual(self.config.path.read_bytes(), original)
        self.assertEqual(list(self.root.iterdir()), [self.config.path])
        self.config.save()
        self.assertEqual(json.loads(self.config.path.read_text(encoding="utf-8"))["app"]["theme"], "new")

    def test_shared_battery_sample_and_disconnect(self):
        dev = self.headset("steelseries_arctis")
        dev._xfer.side_effect = [[0, 0, 71], None, [0, 0, 62]]
        self.api.get_master_audio = MagicMock(return_value={})
        monitor = BackgroundMonitor(self.manager, self.config, self.engine)
        with patch("time.monotonic", return_value=100) as clock:
            sample = self.api.get_all_batteries()[dev.meta["id"]]
            self.assertEqual(sample["percent"], 71)
            sample["percent"] = 0
            clock.return_value += 9
            monitor._poll_battery_once()
            self.assertEqual(monitor.latest_batteries[0]["percent"], 71)
            for compact in (True, False):
                data = self.api.get_overview_state(compact)
                self.assertEqual(data["devices_summary"][0]["battery"]["percent"], 71)
            self.assertEqual(dev._xfer.call_count, 1)
            clock.return_value += 1
            self.assertFalse(dev.get_battery()["available"])
            self.assertEqual(dev.get_battery()["percent"], 62)
            replacement = self.headset("steelseries_arctis")
            self.assertFalse(replacement.get_battery()["available"])

    def test_monitor_independent_deadlines(self):
        monitor = BackgroundMonitor(self.manager, self.config, self.engine,
                                    battery_interval_sec=20, game_interval_sec=8)
        battery, games = [], []
        now = 0

        def wait(delay):
            nonlocal now
            now += delay
            return now > 40

        monitor._wait = wait
        monitor._poll_battery_once = lambda **kw: battery.append(now)
        monitor._poll_games_once = lambda: games.append(now)
        with patch("core.monitor.time.sleep"), patch("core.monitor.time.monotonic", side_effect=lambda: now):
            monitor._loop()
        self.assertEqual(battery, [0, 20, 40])
        self.assertEqual(games, [8, 16, 24, 32, 40])

    def test_quick_mute_reads_only_matched_headsets(self):
        hs = self.headset("steelseries_arctis")
        hs.audio.get_audio_state.return_value = {"mic_matched_endpoint": True, "mic_muted": True, "mic_volume": 60}
        other = self.headset("steelseries_nova")
        self.assertEqual(self.api.headset_mic_status(), {"steelseries_arctis": {"muted": True, "volume": 60}})
        hs._xfer.assert_not_called()
        other._xfer.assert_not_called()

    def test_flyout_avoids_full_mouse_queries(self):
        self.api.get_master_audio = MagicMock(return_value={})
        for i in range(5):
            dev = MagicMock(spec=CompxMouse)
            dev.get_info.return_value = MagicMock(id=str(i), category="mouse", capabilities=["dpi"])
            dev.get_battery.return_value = {"available": True, "percent": 55}
            dev.overview_stats.return_value = {"dpi": 800}
            self.manager._devices[str(i)] = dev
        self.assertEqual(len(self.api.get_overview_state(True)["devices_summary"]), 4)
        self.manager.get("4").get_battery.assert_not_called()
        self.manager.get("0").overview_stats.assert_not_called()
        full = self.api.get_overview_state()["devices_summary"]
        self.assertEqual(full[0]["stats"], [{"label": "DPI", "value": "800"}])
        for dev in self.manager.list_devices().values():
            dev.get_state.assert_not_called()

    def test_live_ui_and_update_scheduler(self):
        subprocess.run(["node", "tests/live_ui.js"], cwd=Path(__file__).resolve().parents[1],
                       check=True, timeout=15)

    def test_benchmark_counts_webview_once(self):
        from scripts import benchmark
        root, child = MagicMock(), MagicMock()
        root.pid, child.pid = 1, 2
        root.children.return_value = [child]
        for proc, name in ((root, "Perixis.exe"), (child, "msedgewebview2.exe")):
            proc.name.return_value = name
            proc.memory_full_info.return_value = MagicMock(rss=4 * 2**20, private=2**20, uss=2**19)
            proc.cpu_times.side_effect = [MagicMock(user=0, system=0), MagicMock(user=0.1, system=0)]
        with patch.object(benchmark.time, "sleep"), patch.object(benchmark.time, "monotonic", side_effect=[0, 1]), \
             patch.object(benchmark.os, "cpu_count", return_value=4):
            result = benchmark.sample(root, 1)
        self.assertEqual(result["unique_ram_mib_avg"], 1)
        self.assertEqual(result["private_commit_mib_avg"], 2)
        self.assertEqual(result["webview_private_commit_mib_avg"], 1)
        self.assertEqual(result["cpu_machine_pct"], 5)

    def test_connection_delta_preserves_handles_and_hidden_preferences(self):
        manager = DeviceManager(self.config)
        kb = dict(vendor_id=0x258A, product_id=0x002A, path=b"kb", usage_page=1, usage=6, interface_number=0)
        pad = dict(vendor_id=0x054C, product_id=0x0CE6, path=b"ps", usage_page=1, usage=5, interface_number=0)
        with patch("hid.enumerate", return_value=[kb]) as scan, patch(
                "devices.protocols.xinput.connected_slots", return_value=[]):
            manager.scan()
            original = manager.get("gamepower-kb")
            self.assertIsNotNone(original)
            scan.return_value = [kb, pad]
            added = manager.refresh_connections()
            self.assertEqual(len(added), 1)
            self.assertIs(manager.get("gamepower-kb"), original)
            scan.return_value = [pad, kb]
            self.assertEqual(manager.refresh_connections(), set())
            scan.return_value = [kb]
            self.assertEqual(manager.refresh_connections(), added)
            self.assertIs(manager.get("gamepower-kb"), original)
            scan.return_value = [dict(kb, path=b"other-port")]
            self.assertEqual(manager.refresh_connections(), {"gamepower-kb"})
            self.assertIsNot(manager.get("gamepower-kb"), original)
            scan.return_value = []
            self.assertEqual(manager.refresh_connections(), {"gamepower-kb"})
            self.config.hide_device_pair(0x258A, 0x002A)
            scan.return_value = [kb]
            self.assertEqual(manager.refresh_connections(), set())
            self.assertEqual(scan.call_count, 7)

    def test_connection_burst_only_refreshes_once_and_resets_reconnected_receiver(self):
        from core.battery_tray import GuidTrayIcon
        manager = MagicMock()
        manager.refresh_connections.return_value = {"logitech-g733"}
        publish = MagicMock()
        monitor = BackgroundMonitor(manager, self.config, self.engine, on_connections=publish)
        icon = GuidTrayIcon("PerixisTest", on_devices_changed=monitor.devices_changed)
        handle = icon._message_handlers[0x0219]
        handle(0x8001, 0)
        self.assertFalse(monitor._wake.is_set())
        for event in [7, 7, 0x8004, 0x8000]:
            handle(event, 0)
        manager.refresh_connections.assert_not_called()
        monitor._was_g733_on = True
        monitor._poll_battery_once = MagicMock()
        clock = [0]
        with patch("core.monitor.time.sleep"), patch("core.monitor.time.monotonic", side_effect=lambda: clock[0]):
            def wait(delay):
                if monitor._wake.is_set():
                    return False
                clock[0] += delay
                return clock[0] >= 2
            monitor._wait = wait
            monitor._loop()
        manager.refresh_connections.assert_called_once()
        publish.assert_called_once_with({"logitech-g733"})
        self.assertFalse(monitor._was_g733_on)
        self.assertEqual(monitor._poll_battery_once.call_count, 2)

    def test_nova_mic_led_persists_only_on_success_and_reconnects(self):
        from core.backup import validate
        key = "steelseries_nova"
        dev = self.headset(key)
        self.assertFailure(self.api.family_headset_set(key, "mic_led", 3))
        self.assertNotIn("mic_led", self.config.get_headset_settings(key))
        dev._xfer.return_value = [1]
        self.assertTrue(self.api.family_headset_set(key, "mic_led", 0)["ok"])
        self.assertEqual(self.config.get_headset_settings(key)["mic_led"], 0)
        dev._last_mic_led = 2
        self.api._hydrate_g733_from_config()
        self.assertEqual(dev._last_mic_led, 0)
        dev.set_mic_led_brightness = MagicMock(return_value={"ok": True})
        monitor = BackgroundMonitor(self.manager, self.config, self.engine)
        self.config.set_app_setting("auto_reapply", True)
        monitor._restore_headset(key)
        dev.set_mic_led_brightness.assert_called_once_with(0)
        data = self.config.get_all()
        validate(data)
        for invalid in (4, True, -1, "0"):
            self.assertFailure(self.api.family_headset_set(key, "mic_led", invalid))
            data["headset_settings"][key]["mic_led"] = invalid
            with self.assertRaises(ValueError):
                validate(data)
        dev.set_mic_led_brightness.assert_called_once()

    def test_wired_sense_uses_audio_without_wireless_probes(self):
        from devices.categories.headset import UniversalHeadset
        row = dict(vendor_id=0x1234, product_id=0x5678, path=b"fake", usage_page=0xff00,
                   manufacturer_string="Wraith Esports", product_string="Sense Pro")
        with patch("hid.device") as opened:
            dev, = UniversalHeadset.detect_all([row])
            self.assertTrue(dev.get_battery()["wired"])
            self.assertEqual(dev.get_info().capabilities, ["audio"])
            opened.assert_not_called()

    def test_bad_headset_reports_never_mean_full_or_status_byte(self):
        for family, packet, valid, expected in (
            ("steelseries_nova", [0, 1, 255, 1], [0, 1, 3, 1], 75),
            ("corsair_void", [100, 0, 255, 0, 0], [100, 0, 170, 0, 0], 42),
            ("hyperx_alpha", [33, 187, 11, 255, 0], [33, 187, 11, 78, 0], 78),
            ("hyperx_flight", [33, 255, 5, 0, 255], [33, 255, 5, 0, 47], 47),
            ("asus_headset", [18, 7, 2, 1, 255], [18, 7, 2, 1, 76], 76),
            ("blk_5565", [8, 4, 0, 0, 0, 0, 255, 1], [85, 101, 64, 3], 64),
        ):
            with self.subTest(family=family):
                dev = self.headset(family)
                dev._xfer.return_value = packet
                self.assertIsNone(dev.get_battery()["percent"])
                dev._xfer.return_value = valid
                self.assertEqual(dev.get_battery()["percent"], expected)

    def test_compx_wrong_block_or_ack_without_change_is_not_success(self):
        pair = (0x373B, 0x1085)
        mouse = CompxMouse(b"", *pair, COMPX_MICE[pair])
        with patch.object(mouse, "_compx_xfer", return_value=[8,8,0,0,4,2,1,84]):
            self.assertIsNone(mouse._read_eeprom_block(10, 2))
        with patch.object(mouse, "_compx_xfer", side_effect=[
            [8,8,0,0,10,2,1,84], [8,7,0,0,10,2]
        ] + [[8,8,0,0,10,2,1,84]] * 3) as xfer:
            self.assertFalse(mouse.set_lod(2)["ok"])
            self.assertEqual(xfer.call_count, 5)
            self.assertEqual(sum(c.args[0] == 7 for c in xfer.call_args_list), 1)
            self.assertFalse(mouse._hw_synced)

    def test_g733_signed_eq_bands_and_verified_write(self):
        from devices.brands.logitech.g733 import LogitechG733
        dev = LogitechG733(b"")
        dev.get_feature_index = lambda _: 6
        header = [17,255,6,42]
        target = [-1] + [0]*8 + [2]
        encoded = [255] + [0]*8 + [2]
        info = [17,255,6,10,10,12]
        dev._hidpp_request = MagicMock(side_effect=[info, header+[0]*16, [17,255,6,58],
                                                  info, header+encoded+[0]*6])
        self.assertEqual(dev.set_eq_bands(target), {"ok":True,"gains":target})
        self.assertEqual(dev._hidpp_request.call_args_list[2].args, (6,3,[2]+encoded))
        dev._hidpp_request.reset_mock()
        self.assertFalse(dev.set_eq_bands([13]*10)["ok"])
        dev._hidpp_request.assert_not_called()
        dev._hidpp_request.side_effect = [info, header+[0]*16, [17,255,6,58]] + [info, header+[0]*16]*3
        self.assertEqual(dev.set_eq_bands(target)["error"], "EQ_NOT_CONFIRMED")

    def test_ultimate_2c_receiver_and_wired_sibling_use_same_pid(self):
        from devices.categories.gamepad import UniversalGamepad
        row = dict(vendor_id=0x2dc8, product_id=0x310a, path=b"gamepad", usage=5,
                   product_string="Controller (8BitDo Ultimate 2C Wireless Controller)")
        for edition in ("Wired", "Wireless"):
            sibling = dict(row, path=b"keyboard", usage=6, product_string=f"8BitDo Ultimate 2C {edition} Controller")
            with patch("devices.protocols.xinput.connected_slots", return_value=[0]), \
                 patch("devices.protocols.xinput.get_battery", return_value={"wired":True,"available":False,"percent":None}):
                pad, = UniversalGamepad.detect_all([row, sibling])
                battery = pad.get_battery()
                self.assertEqual(battery["wired"], edition == "Wired")
                self.assertEqual(bool(battery.get("wireless_receiver")), edition == "Wireless")
                self.assertIsNone(battery["percent"])

    def test_w1_delayed_reply_does_not_replay_command_or_invent_slot(self):
        from devices.brands.wraith.w1 import WraithW1
        with patch.object(WraithW1, "_start_input_listener"):
            dev = WraithW1(b"")
        dev._send_cmd = MagicMock()
        dev.read_polling_rate = MagicMock(side_effect=[{"ok":False}, 1000, 500])
        with patch("time.sleep"):
            self.assertTrue(dev.set_polling_rate(500)["ok"])
        dev._send_cmd.assert_called_once()
        dev._query_cmd = MagicMock(return_value=None)
        with patch("time.monotonic", return_value=100) as clock:
            self.assertIsNone(dev.read_status_report().get("active_dpi_slot"))
            report = dev._parse_input_report([9,96,48,4,32,15,88,21]+[0]*25)
            self.assertEqual((report["active_dpi_slot"],report["active_dpi"]),(3,800))
            clock.return_value += 15
            self.assertEqual(dev.get_battery()["last_percent"],96)
            self.assertIsNone(dev.get_battery()["percent"])
            clock.return_value += 300
            self.assertNotIn("last_percent",dev.get_battery())

    def test_w1_sensor_readback_and_range_limits(self):
        from devices.brands.wraith.w1 import WraithW1
        with patch.object(WraithW1, "_start_input_listener"):
            dev = WraithW1(b"")
        dev._send_cmd = MagicMock()
        dev._query_cmd = MagicMock(return_value=None)
        dev._device_hw["max_dpi"] = 26000
        for slot, dpi in ((0,26050),(1,775),(-1,800),(4,800)):
            self.assertFailure(dev.set_dpi(slot,dpi))
        self.assertFailure(dev.set_debounce(31))
        self.assertFailure(dev.switch_dpi_slot(4))
        dev._send_cmd.assert_not_called()
        self.assertFailure(dev.set_dpi(1,26000))
        dev._query_cmd.return_value = [9,140,1,7,2]
        self.assertTrue(dev.set_dpi(1,26000)["ok"])
        dev._send_cmd.assert_called_with([12,1,7,2,0,0,0,0])
        dev.read_sensor_setting = MagicMock(return_value=0)
        self.assertFalse(dev.set_motion_sync(True)["ok"])
        self.assertTrue(dev.set_motion_sync(False)["ok"])
        dev.read_polling_rate = MagicMock(return_value=500)
        self.assertFalse(dev.set_polling_rate(1000)["ok"])
        self.assertTrue(dev.set_polling_rate(500)["ok"])
        dev.read_profile_setting = MagicMock(return_value=300)
        self.assertTrue(dev.set_sleep_timer(300)["ok"])
        self.assertFalse(dev.set_debounce(2)["ok"])
        dev.prime_status = lambda: dev._parse_input_report([67, 32, 0, 0, 15, 0, 0])
        self.assertTrue(dev.switch_dpi_slot(2)["ok"])
        with patch("time.sleep"):
            self.assertFalse(dev.switch_dpi_slot(1)["ok"])

    def test_w1_invalid_charge_does_not_hide_other_controls(self):
        from devices.brands.wraith.w1 import WraithW1
        with patch.object(WraithW1, "_start_input_listener"):
            dev = WraithW1(b"")
        report = dev._parse_input_report([255, 1, 0, 0, 15, 0, 0])
        self.assertIsNone(report["battery_percent"])
        self.assertFalse(report["charging"])
        self.assertEqual(report["active_dpi"], 800)

    def test_reconnect_only_replays_saved_supported_controls_on_target(self):
        monitor = BackgroundMonitor(self.manager, self.config, self.engine)
        target = self.headset("steelseries_arctis")
        other = self.headset("steelseries_nova")
        target.set_sidetone = MagicMock(return_value={"ok": True})
        target.set_eq = MagicMock()
        other.set_sidetone = MagicMock()
        self.config.set_headset_setting("steelseries_arctis", "sidetone", 21)
        self.config.set_headset_setting("steelseries_arctis", "eq", [1] * 10)
        self.config.set_headset_setting("steelseries_nova", "sidetone", 42)
        self.config.set_app_setting("auto_reapply", False)
        monitor._restore_headset("steelseries_arctis")
        target.set_sidetone.assert_not_called()
        self.config.set_app_setting("auto_reapply", True)
        monitor._restore_headset("steelseries_arctis")
        target.set_sidetone.assert_called_once_with(21)
        target.set_eq.assert_not_called()
        other.set_sidetone.assert_not_called()

    def test_hidden_devices_survive_upgrade_and_restore_individually(self):
        pair = (0x1234, 0x5678)
        self.config.hide_device_pair(*pair, name="Old USB", native=False)
        self.config.hide_device_pair(1, 2)
        self.config.set_app_setting("last_seen_version", "2.5.0")
        cfg = ConfigManager(self.config.path)
        self.api.manager = manager = DeviceManager(config=cfg)
        self.api.config = cfg
        adapter = MagicMock()
        dev = adapter.detect.return_value
        info = dev.get_info.return_value
        info.vendor_id, info.product_id, info.id, info.name = *pair, "new", "Native USB"
        info.to_dict.return_value = {"id": "new"}
        with patch("core.scanner.ADAPTER_CLASSES", [adapter]), patch("hid.enumerate", return_value=[]), \
                patch("core.scanner.UniversalGamepad.detect_all", return_value=[]):
            self.assertEqual(manager.scan(), [])
            self.assertEqual(self.api.scan_devices(True), [])
            legacy, upgraded = self.api.get_hidden_devices()
            self.assertFalse(legacy["new_driver"])
            self.assertTrue(upgraded["new_driver"])
            self.assertEqual(upgraded["name"], "Native USB")
            self.assertEqual(self.api.restore_hidden_device(*pair), [{"id": "new"}])
            self.assertEqual(ConfigManager(cfg.path).get_hidden_device_pairs(), {(1, 2)})
            self.assertTrue(self.api.remove_or_hide_device("new")["ok"])
            self.assertFalse(self.api.get_hidden_devices()[1]["new_driver"])
            self.assertEqual(manager.scan(), [])

    def test_startup_snapshot_skips_hid_even_when_empty(self):
        with patch("hid.enumerate") as scan:
            self.assertEqual(self.api.current_devices(), [])
            self.headset("blk_5565")
            self.assertEqual(self.api.current_devices()[0]["id"], "blk_5565")
            scan.assert_not_called()
        with patch.object(self.manager, "scan", return_value=[]) as scan:
            self.api.scan_devices(True)
            scan.assert_called_once_with()

    def test_macro_hook_dispatch_and_unhook_on_shutdown(self):
        import ctypes
        from core import macro_engine as macros
        self.config.get_macros = MagicMock(return_value=[
            dict(enabled=True, trigger="mouse_x1", block_original=True)])
        engine = macros.MouseMacroEngine(self.config)
        engine._dispatch = MagicMock()
        with patch.object(macros.user32, "SetWindowsHookExW", return_value=42) as install, \
             patch.object(macros.user32, "UnhookWindowsHookEx") as remove:
            engine.start()
            try:
                callback = install.call_args.args[1]
                event = (ctypes.c_uint32 * 6)(0, 0, 1 << 16, 0, 0, 0)
                self.assertEqual(callback(0, 0x20B, ctypes.addressof(event)), 1)
                self.assertEqual(callback(0, 0x20C, ctypes.addressof(event)), 1)
                engine._dispatch.assert_called_once()
            finally:
                engine.stop()
            remove.assert_called_once_with(42)
            self.assertIsNone(engine._thread)

    def test_profile_does_not_persist_failed_headset_operations(self):
        headset = self.headset("steelseries_nova")
        self.config.get_profile = MagicMock(return_value={"g733": {"sidetone": 25, "eq": [3]*10}})
        before = self.config.get_all()
        result = self.engine.apply_profile("failed")
        self.assertFailure(result)
        self.assertEqual(len(result["errors"]), 2)
        self.assertFalse(result["applied"])
        self.assertEqual(before, self.config.get_all())
        self.assertEqual(headset._eq_gains, [0]*10)

    def test_background_stop_joins_workers(self):
        from core.audio_manager import _AudioSTAActor, AudioEndpointWatcher
        from core.macro_engine import MouseMacroEngine
        actor = _AudioSTAActor()
        actor.call(lambda: None)
        actor.stop()
        self.assertFalse(actor._thread.is_alive())
        with self.assertRaises(RuntimeError):
            actor.call(lambda: None)
        watcher = AudioEndpointWatcher(lambda: None)
        monitor = BackgroundMonitor(self.manager, self.config, self.engine)
        for worker, event in [(watcher, watcher._stop), (monitor, monitor._stop_event)]:
            worker._thread = threading.Thread(target=event.wait, args=(2,))
            worker._thread.start()
            worker.stop()
            self.assertFalse(worker._thread.is_alive())
        engine = MouseMacroEngine(self.config)
        engine._dispatch({"steps": [{"type": "delay", "value": 5000}]})
        engine.stop()
        self.assertFalse(engine._worker.is_alive())

    def test_ui_capability_filter_rollback_and_recorder_cleanup(self):
        js = r"""
const vm = require("node:vm"), fs = require("node:fs"), assert = require("node:assert/strict");
const nodes = {}, keys = new Set(), events = {};
const element = () => ({
  children: [], insertBefore(){}, classList: {toggle(){},add(){},remove(){}}, style: {setProperty(){}},
  querySelectorAll(){ return []; }, querySelector(){return null;}, appendChild(){},
  set innerHTML(v) { this.html = v; this.firstElementChild = {}; },
  addEventListener(){}, setAttribute(){}, focus(){}
});
const get = id => nodes[id] ||= element();
let scans = 0;
const api = {get_macros:()=>[], current_devices:()=>[], scan_devices:()=>{scans++;return []},
  family_headset_set:()=>({ok:false,error:"FAILED"}), gamepad_set_lightbar:()=>({ok:false,error:"RGB"})};
const ctx = vm.createContext({document:{getElementById:get,createElement:element,body:element(),documentElement:element()},
  window:{pywebview:{api},addEventListener(k,f){if(k==="keydown") keys.add(f);else events[k]=f;},
    removeEventListener(k,f){if(k==="keydown") keys.delete(f);}},
  t:k=>k,setTimeout(){},clearTimeout(){}});
for (const [,file] of fs.readFileSync("ui/index.html","utf8").matchAll(/<script src="([^"]+)"/g))
  if (file !== "js/i18n.js") vm.runInContext(fs.readFileSync("ui/"+file, "utf8"),ctx);
(async()=>{
  await ctx.loadDevices(); assert.equal(scans,0);
  await ctx.loadDevices(true); assert.equal(scans,1);
  const panel = element(), dev = {id:"x",name:"Test",brand:"Test",category:"headset"};
  ctx.renderFamilyHeadsetPanel(panel,dev,{capabilities:["audio"], family:"blk_5565"});
  assert(!panel.html.includes('id="fh-side"') && !panel.html.includes('fh-sleep-btn'));
  const state = {capabilities:["sidetone","surround_71"],sidetone:20,surround_71:false};
  ctx.renderFamilyHeadsetPanel(panel,dev,state);
  api.family_headset_set=()=>({ok:true,sidetone:32});
  await get("fh-side").onchange({target:{value:32}});
  api.family_headset_set=()=>({ok:false,error:"FAILED"});
  await get("fh-side").onchange({target:{value:90}});
  assert(panel.html.match(/id="fh-side"[^>]+value="32"/));
  assert(get("status-toast").textContent.includes("FAILED"));
  await get("fh-71").onchange({target:{checked:true}});
  assert(!panel.html.match(/id="fh-71"[^>]+checked/));
  ctx.renderGamepadPanel(panel,dev,{capabilities:["lightbar"],lightbar:"#abcdef"});
  assert(!panel.html.includes("gp-test-vib"));
  await get("gp-lightbar-color").onchange({target:{value:"#000000"}});
  assert(panel.html.includes('value="#abcdef"'));
  ctx.renderG733Panel(panel,{capabilities:["sidetone"],sidetone:15});
  assert(!panel.html.includes("btn-sync-zones") && !panel.html.includes("eq-presets"));
  assert(panel.html.includes('data-control="audio"'));
  assert(!panel.html.includes('data-control="rgb"') && !panel.html.includes('data-control="battery"'));
  api.g733_set_sidetone=()=>({ok:false,error:"G733"});
  await get("rng-sidetone").onchange({target:{value:95}});
  assert(panel.html.match(/id="rng-sidetone"[^>]+value="15"/));
  assert(get("status-toast").textContent.includes("G733"));
  dev.category="mouse";
  ctx.renderWraithW1Panel(panel,dev,{capabilities:["motion_sync"],motion_sync:true});
  api.w1_set_motion_sync=()=>({ok:false,error:"W1"});
  await get("chk-w1-motion").onchange({target:{checked:false}});
  assert(panel.html.match(/id="chk-w1-motion"[^>]+checked/));
  assert(!panel.html.includes("chk-w1-ripple"));
  assert(get("status-toast").textContent.includes("W1"));
  ctx.renderFamilyMousePanel(panel,dev,{capabilities:["pointer_speed","enhance_precision"],pointer_speed:9});
  api.family_mouse_set=()=>({ok:false,error:"MOUSE"});
  await get("fm-spd").onchange({target:{value:20}});
  assert(panel.html.match(/id="fm-spd"[^>]+value="9"/));
  assert(get("status-toast").textContent.includes("MOUSE"));
  await ctx.mountMouseMacroStudio("studio");
  get("studio-record").onclick(); assert.equal(keys.size,1);
  vm.runInContext("activeView='__mixer__';renderSidebar()",ctx); assert.equal(keys.size,0);
  get("studio-record").onclick(); assert.equal(keys.size,1);
  events.close(); assert.equal(keys.size,0);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run(["node", "-e", js], cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))

    def test_audio_matches_by_usb_vid_pid_when_windows_name_differs(self):
        from core import audio_manager as audio
        actor = audio._AudioSTAActor()
        self.addCleanup(actor.stop)
        with patch.object(audio, "_AUDIO_STA", actor), patch.object(audio, "AudioUtilities") as util:
            enum = util.GetDeviceEnumerator.return_value
            collection = enum.EnumAudioEndpoints.return_value
            collection.GetCount.return_value = 2
            dev0, dev1 = MagicMock(), MagicMock()
            collection.Item.side_effect = lambda idx: dev0 if idx == 0 else dev1
            w0 = MagicMock(id="id-realtek", FriendlyName="Hoparlör (Realtek(R) Audio)",
                           properties={"{B3F8FA53-0004-438E-9003-51A46E139BFC} 2": "{1}.HDAUDIO\\FUNC_01&VEN_10EC"})
            w1 = MagicMock(id="id-fusion", FriendlyName="Kulaklık İşitme Bölümü (ROG Strix HS)",
                           properties={"{B3F8FA53-0004-438E-9003-51A46E139BFC} 2": "{1}.USB\\VID_0B05&PID_1859&MI_00\\8&25B248BE"})
            util.CreateDevice.side_effect = lambda d: w0 if d is dev0 else w1
            vol = dev1.Activate.return_value.QueryInterface.return_value
            vol.GetMasterVolumeLevelScalar.return_value = 0.64
            vol.GetMute.return_value = 0

            manager = audio.AudioManager("Fusion 300", vendor_id=0x0B05, product_id=0x1859)
            state = manager.get_audio_state()
            self.assertTrue(state["matched_endpoint"])
            self.assertEqual(state["endpoint_id"], "id-fusion")
            self.assertEqual(state["output_volume"], 64)

    def test_compx_vxe_r1_verified_block_read_modify_write(self):
        from devices.protocols.compx import _encode_dpi_block
        pair = (0x373B, 0x1085)
        mouse = CompxMouse(b"", *pair, COMPX_MICE[pair])
        self.assertTrue(mouse.hw_write_verified)
        self.assertEqual(mouse.polling_rates, (125, 250, 500, 1000))
        self.assertIn("dpi", mouse.get_info().capabilities)
        self.assertIn("dpi_slot", mouse.get_info().capabilities)
        self.assertNotIn("sleep", mouse.get_info().capabilities)

        # Build realistic 6-stage VXE R1 EEPROM blocks (active stage = index 4 -> 5th slot = 3200 DPI, 500 Hz)
        blk0 = [0x02, 0x53, 0x06, 0x4F, 0x04, 0x51, 0x00, 0x55, 0x00, 0x55]
        dpis = [400, 800, 1600, 2400, 3200, 13000]
        p0 = _encode_dpi_block(dpis[0])[1] + _encode_dpi_block(dpis[1])[1]
        p1 = _encode_dpi_block(dpis[2])[1] + _encode_dpi_block(dpis[3])[1]
        p2 = _encode_dpi_block(dpis[4])[1] + _encode_dpi_block(dpis[5])[1]
        lod = [0x02, 0x53]
        stab = [0x04, 0x51, 0x01, 0x54, 0x12, 0x43, 0x00, 0x55, 0x01, 0x54]
        mem = {0x0000: blk0, 0x000C: p0, 0x0014: p1, 0x001C: p2, 0x000A: lod, 0x00A9: stab}
        writes = []

        def fake_xfer(cmd, addr=0, payload=None, read_len=None):
            if cmd == 0x04:
                return [0x08, 0x04, 0x00, 0x00, 0x00, 0x02, 78, 0] + [0] * 9
            if cmd == 0x08 and addr in mem:
                data = mem[addr][: (read_len or len(mem[addr]))]
                return [0x08, 0x08, 0x00, (addr >> 8) & 0xFF, addr & 0xFF, len(data)] + data + [0]
            if cmd == 0x07:
                writes.append((addr, list(payload or [])))
                mem[addr] = list(payload or [])
                return [0x08, 0x07, 0x00, (addr >> 8) & 0xFF, addr & 0xFF, len(payload or [])] + [0] * 11
            return None

        with patch.object(mouse, "_compx_xfer", side_effect=fake_xfer):
            st = mouse.get_state()
            self.assertTrue(st["hw_synced"])
            self.assertEqual(len(st["dpi_slots"]), 6)
            self.assertEqual([s["dpi"] for s in st["dpi_slots"]], dpis)
            self.assertEqual(st["active_dpi_slot"], 4)
            self.assertEqual(st["dpi"], 3200)
            self.assertEqual(st["polling_hz"], 500)
            self.assertEqual(st["lod_mm"], 2)
            self.assertEqual(st["debounce_ms"], 4)
            self.assertTrue(st["motion_sync"])
            self.assertTrue(st["ripple"])

            for bad in (-1, 6, 8, True):
                self.assertFalse(mouse.switch_dpi_slot(bad)["ok"])
                self.assertFalse(mouse.set_dpi_slot(bad, 800)["ok"])
            for bad in (0, 875, 26050):
                self.assertFalse(mouse.set_dpi_slot(0, bad)["ok"])
            self.assertFalse(mouse.set_debounce(21)["ok"])
            self.assertFalse(mouse.set_lod(0.7)["ok"])
            self.assertFalse(writes)
            # The other half of this pair changed since opening the panel.
            mem[0x001C][:4] = _encode_dpi_block(3600)[1]
            # Switch to 6th stage (index 5 = 13000 DPI) via 10-byte RMW at 0x0000
            self.assertTrue(mouse.switch_dpi_slot(5)["ok"])
            self.assertEqual(writes[-1][0], 0x0000)
            self.assertEqual(writes[-1][1][4], 5)
            self.assertEqual(writes[-1][1][0], 0x02)  # polling rate preserved!

            # Edit slot 5 (index 5) to 16000 DPI via 8-byte pair RMW at 0x001C
            self.assertTrue(mouse.set_dpi_slot(5, 16000)["ok"])
            self.assertEqual(writes[-1][0], 0x001C)
            self.assertEqual(len(writes[-1][1]), 8)
            self.assertEqual(writes[-1][1][:4], _encode_dpi_block(3600)[1])  # live sibling preserved
            self.assertTrue(mouse.set_debounce(15)["ok"])
            self.assertTrue(mouse.set_motion_sync(False)["ok"])
            self.assertTrue(mouse.set_lod(1)["ok"])
            self.assertTrue(mouse.set_angle_snap(True)["ok"])
            self.assertTrue(mouse.set_ripple(False)["ok"])
            self.assertTrue(mouse.set_polling_rate(1000)["ok"])
            current = mouse.get_state()
            self.assertEqual(current["debounce_ms"], 15)
            self.assertEqual(current["active_dpi_slot"], 5)
            self.assertEqual(current["dpi"], 16000)
            self.assertEqual(current["polling_hz"], 1000)
            self.assertTrue(current["angle_snap"])
            self.assertFalse(current["motion_sync"] or current["ripple"])
            mem.pop(0x00A9)
            mem.pop(0x000A)
            mouse.read_dpi_slots(force=True)
            self.assertFalse(set(mouse.get_state()["capabilities"]) & {"motion_sync", "ripple", "angle_snap", "lod", "debounce"})

            # Reject unsupported 8K polling on 1K dongle and never write sleep to 0x00B5
            self.assertFalse(mouse.set_polling_rate(8000)["ok"])
            self.assertFalse(mouse.set_sleep_timer(300)["ok"])
            self.assertFalse(any(a == 0x00B5 for a, _ in writes))

    def test_colorway_survives_restart_per_controller(self):
        first, second = "sony-dualsense-ab0123456789", "sony-dualsense-bb0123456789"
        self.api.set_device_colorway(first, "black")
        self.api.set_device_colorway(second, "white")
        restored = ConfigManager(self.config.path).get_device_colorways()
        self.assertEqual(restored[first], "black")
        self.assertEqual(restored[second], "white")

    def test_all_colorway_and_model_assets_exist(self):
        assets_dir = Path(__file__).resolve().parents[1] / "ui" / "assets"
        expected = [
            "atk-n9-dark.jpg", "atk-n9-black-light.jpg", "atk-n9-white-dark.jpg", "atk-n9-white-light.jpg",
            "vxe-r1-black-dark.jpg", "vxe-r1-black-light.jpg", "vxe-r1-white-dark.jpg", "vxe-r1-white-light.jpg",
            "atk-f1-dark.jpg", "atk-f1-light.jpg", "scyrox-v8-dark.jpg",
            "wlmouse-beastx-dark.jpg", "wlmouse-beastx-light.jpg",
            "gpx-superlight-black-dark.jpg", "gpx-superlight-white-dark.jpg",
        ]
        expected += [
            "arctis-nova-black-dark.jpg", "arctis-nova-black-light.jpg",
            "arctis-nova-white-dark.jpg", "arctis-nova-white-light.jpg",
            "dualsense-black-light.jpg",
            "wraith-sense-silver-dark.jpg", "wraith-sense-silver-light.jpg",
            "wraith-sense-smokey-dark.jpg", "wraith-sense-smokey-light.jpg",
            "dualsense-white-dark.jpg", "dualsense-white-light.jpg", "dualsense-black-dark.jpg",
            "gpx-superlight-black-light.jpg", "gpx-superlight-white-light.jpg",
            "mchose-v9-dark.jpg", "mchose-v9-light.jpg", "scyrox-v8-light.jpg",
        ]
        for fname in expected:
            self.assertTrue((assets_dir / fname).is_file(), f"Missing asset: {fname}")

        js = r"""
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const ctx = vm.createContext({ window: { currentLang: "tr" } });
ctx.productFiles = Object.fromEntries(fs.readdirSync("ui/assets").map(f => ["assets/" + f,"test"]));
vm.runInContext(fs.readFileSync("ui/js/colorways.js", "utf8"), ctx);
assert.equal(ctx.getColorwaysForDevice({ id: "atk-n9-ultra", name: "ATK Neptune N9 Ultra" }).length, 2);
assert.equal(ctx.getColorwaysForDevice({ id: "vxe-r1-1k", name: "VXE R1" }).length, 2);
assert.equal(ctx.getColorwaysForDevice({ id: "logi-gpx-superlight-2", name: "Logitech G PRO X Superlight 2" }).length, 2);
assert.equal(ctx.getColorwaysForDevice({ id: "wraith-w1", name: "Wraith W1 Freestyle" }).length, 0);
assert.equal(ctx.getColorwaysForDevice({ id: "asus-fusion-300", name: "ASUS ROG Strix Fusion 300" }).length, 0);
assert.equal(ctx.getColorwaysForDevice({ id: "generic-headset", name: "USB Headset" }).length, 0);
ctx.window.deviceColorways["vxe-r1-1k"] = "white";
assert.equal(ctx.getColorwayAssetForDevice({ id: "vxe-r1-1k", name: "VXE R1" }, "dark"), "assets/vxe-r1-white-dark.jpg");
assert.equal(ctx.getColorwayAssetForDevice({ id: "vxe-r1-1k", name: "VXE R1" }, "light"), "assets/vxe-r1-white-light.jpg");
const pad = {id:"sony-dualsense-ab0123456789"};
const second = {id:"sony-dualsense-bb0123456789"};
const photo = (dev,theme) => ctx.getColorwayAssetForDevice(dev,theme);
assert.equal(photo(pad,"dark"),"assets/dualsense-white-dark.jpg");
ctx.window.deviceColorways[pad.id] = "black";
assert.equal(photo(pad,"light"),"assets/dualsense-black-light.jpg");
ctx.window.deviceColorways["hs-1"] = "smokey";
assert.equal(photo({id:"hs-1",brand:"Wraith",name:"Sense Pro"},"light"),"assets/wraith-sense-smokey-light.jpg");
assert.equal(photo({id:"wraith-sense-pro"},"dark"),"assets/wraith-sense-silver-dark.jpg");
assert.equal(photo({id:"hs-2",name:"Wraith Sense"},"dark"),"assets/wraith-sense-silver-dark.jpg");
delete ctx.productFiles["assets/dualsense-black-light.jpg"];
ctx.productFiles = {...ctx.productFiles};
assert.equal(photo(pad,"light"),"assets/dualsense-white-light.jpg");
assert.equal(ctx.getColorwaysForDevice(pad).length,1);
assert.equal(photo(second,"light"),"assets/dualsense-white-light.jpg");
ctx.productFiles = {...ctx.productFiles, "assets/dualsense-black-light.jpg":"next"};
assert.equal(photo(pad,"light"),"assets/dualsense-black-light.jpg");
assert.equal(photo({id:"sony-dualsense-edge-ab0123456789"},"dark"),null);
assert.equal(photo({id:"ss-arctis-7p"},"dark"),null);
assert.equal(photo({id:"ss-nova-5"},"dark"),null);
assert.equal(ctx.productFamily({id:"mchose-v9-turbo"}),"mchose-v9-turbo");
assert.equal(ctx.productFamily({id:"mchose-v9-pro2"}),"mchose-v9-pro2");
assert.equal(ctx.productFamily({id:"mchose-v9-pro"}),"mchose-v9");
assert.equal(photo({id:"ss-nova-7p"},"light"),"assets/arctis-nova-black-light.jpg");
assert.equal(photo({id:"logitech-gpx-superlight"},"light"),"assets/gpx-superlight-black-light.jpg");
const variants = {
  "logitech-g435":["black-neon-yellow","off-white-lilac","blue-raspberry"],
  "hx-cloud2-w":["black-red","gun-metal"],"hx-cloud3-w":["black-red","black"],
  "wraith-sense":["silver","smokey","ice"],"wraith-eva":["mocha"],
  "wraith-w1-se":["white"],"vxe-siren-v1":["black","white"],
  "rz-blackshark-v2p":["black","white"]
};
ctx.productFiles = {};
for (const [stem, colors] of Object.entries(variants)) {
  for (const color of colors) for (const theme of ["light","dark"])
    ctx.productFiles["assets/"+stem+"-"+color+"-"+theme+".jpg"]="preview";
  assert.equal(ctx.getColorwaysForDevice({id:stem}).length,colors.length);
}
assert.equal(ctx.getColorwaysForDevice({id:"hs-0001",name:"Wraith Sense"}).length,3);
assert.equal(photo({id:"hs-0002",name:"Wraith Sense Pro"},"dark"),"assets/wraith-sense-silver-dark.jpg");
assert.equal(photo({id:"wraith-w1"},"light"),null);
assert.equal(ctx.getColorwaysForDevice({id:"hx-cloud2-hp"}).length,2);
assert.equal(ctx.getColorwaysForDevice({id:"rz-blackshark-v2p-23"}).length,2);
assert.equal(photo({id:"hs-0003",name:"Wraith EVA"},"light"),"assets/wraith-eva-mocha-light.jpg");
assert(ctx.renderColorwayPickerHtml({id:"logitech-g435"},"fh").includes("Neon sarı"));
ctx.window.currentLang="en";
assert(ctx.renderColorwayPickerHtml({id:"logitech-g435"},"fh").includes("Neon Yellow"));
ctx.productFiles = {"assets/new-pad-blue-light.jpg":1};
assert.equal(photo({id:"new-pad"},"dark"),"assets/new-pad-blue-light.jpg");
assert.equal(ctx.renderColorwayPickerHtml({id:"new-pad"},"gp"),"");
assert.equal(photo(pad,"light"),null);
"""
        result = subprocess.run(["node", "-e", js], cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))


class TestWebViewMemory(unittest.TestCase):
    def test_lazy_flyout_reuse_release_and_shutdown(self):
        from core.flyout import TrayFlyout
        first, second = MagicMock(), MagicMock()
        for win in (first, second):
            win.events.closed.is_set.return_value = False
            win.events.loaded.is_set.return_value = True
        create = MagicMock(side_effect=[first, second])
        tray = TrayFlyout(create)
        tray.publish("battery")
        tray.hide()
        create.assert_not_called()
        with patch("core.flyout.threading.Timer", side_effect=[MagicMock(), MagicMock()]) as timer:
            tray.toggle()
            tray.publish("battery")
            first.evaluate_js.assert_called_with("battery")
            tray.toggle()
            first.hide.assert_called_once()
            self.assertEqual(timer.call_args.args[0], 60)
            stale = timer.call_args.args[1]
            tray.publish("hidden")
            first.evaluate_js.assert_called_with("battery")
            tray.toggle()
            self.assertEqual(first.show.call_count, 2)
            tray.hide()
            stale()
            first.destroy.assert_not_called()
            timer.call_args.args[1]()
            first.destroy.assert_called_once()
            tray.toggle()
            second.show.assert_called_once()
            tray.stop()
            tray.toggle()
            second.destroy.assert_called_once()
            self.assertEqual(create.call_count, 2)

    def test_flyout_shutdown_without_opening(self):
        from core.flyout import TrayFlyout
        create = MagicMock()
        tray = TrayFlyout(create)
        tray.stop()
        tray.toggle()
        create.assert_not_called()

    def test_visibility_hint_on_start_hide_minimize_and_restore(self):
        from enum import Enum
        from types import SimpleNamespace as NS
        from core.webview_memory import follow_visibility

        class Event:
            def __iadd__(self, callback):
                self.fire = callback
                return self

        level = Enum("Level", "Normal Low")
        state = Enum("State", "Normal Minimized Maximized")
        core = NS(MemoryUsageTargetLevel=level.Normal)
        view = NS(CoreWebView2=None, CoreWebView2InitializationCompleted=Event())
        form = NS(webview=view, Visible=False, WindowState=state.Normal,
                  VisibleChanged=Event(), Resize=Event())
        window = NS(native=form, events=NS(before_show=Event()))
        follow_visibility(window)
        window.events.before_show.fire()
        view.CoreWebView2 = core
        view.CoreWebView2InitializationCompleted.fire()
        self.assertEqual(core.MemoryUsageTargetLevel, level.Low)
        form.Visible = True
        form.VisibleChanged.fire()
        self.assertEqual(core.MemoryUsageTargetLevel, level.Normal)
        form.WindowState = state.Minimized
        form.Resize.fire()
        self.assertEqual(core.MemoryUsageTargetLevel, level.Low)
        form.WindowState = state.Maximized
        form.Resize.fire()
        self.assertEqual(core.MemoryUsageTargetLevel, level.Normal)
        form.Visible = False
        form.VisibleChanged.fire()
        self.assertEqual(core.MemoryUsageTargetLevel, level.Low)
        view.CoreWebView2 = NS()
        form.VisibleChanged.fire()
        self.assertFalse(hasattr(view.CoreWebView2, "MemoryUsageTargetLevel"))


class TestHybridArchitecture(unittest.TestCase):
    def test_feedback_excludes_names_paths_and_device_identifiers(self):
        import subprocess
        from pathlib import Path
        js = """
const fs = require("fs"), assert = require("assert/strict");
eval(fs.readFileSync("ui/js/pages/discovery.js", "utf8"));
const d = {vid:12, pid:34, id:"secret", name:"secret", interfaces:["secret"],
           product:"secret", support:{level:"basic", serial:"secret"}};
const report = JSON.stringify(deviceFeedback("demo", d, "battery"));
assert.deepEqual(JSON.parse(report), {app_version:"demo", issue:"battery",
  device:{vid:12, pid:34, support:{level:"basic"}}});
"""
        subprocess.run(["node", "-e", js], cwd=Path(__file__).resolve().parents[1], check=True)

    def test_diagnostics_includes_devices_beyond_the_flyout_limit(self):
        from core.device_views import DeviceViews
        from devices.brands.gamepower.keyboard import GamepowerKeyboard
        views = DeviceViews()
        views.manager = MagicMock()
        devices = {f"device-{i}": GamepowerKeyboard() for i in range(5)}
        views.manager.list_devices.return_value = devices
        report = views.get_diagnostics_report()
        self.assertEqual([row["id"] for row in report["detected_devices"]], list(devices))

    def test_brand_catalogs_match_release_in_scan_order(self):
        from scripts.build_catalog import BUNDLE, compile_catalog
        self.assertEqual(compile_catalog(), json.loads(BUNDLE.read_bytes()))

    def test_catalog_rejects_conflicts_between_files(self):
        from scripts.build_catalog import BUNDLE, compile_catalog
        first, second = json.loads(BUNDLE.read_bytes())["devices"][:2]
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)
            (source / "version.txt").write_text("1", encoding="utf-8")
            (source / "a.json").write_text(json.dumps([dict(first, order=1)]), encoding="utf-8")
            other = source / "b.json"
            other.write_text(json.dumps([dict(second, order=1)]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate order"):
                compile_catalog(source)
            other.write_text(json.dumps([dict(second, order=2, id=first["id"])]), encoding="utf-8")
            with self.assertRaises(ValueError):
                compile_catalog(source)

    def test_hidpp_filters_unrelated_replies_and_rejects_short_writes(self):
        from devices.protocols.hidpp import exchange, long_report
        packet = long_report(1, 2, 3, 4, [5])
        self.assertEqual(packet, [0x11, 1, 2, 0x34, 5] + [0] * 15)
        dev = MagicMock()
        dev.write.return_value = len(packet)
        dev.read.side_effect = [[], [0x11, 1, 2, 0x35], packet]
        self.assertEqual(exchange(dev, packet, attempts=2, timeout_ms=300), packet)
        dev.write.assert_called_once_with(packet)
        dev.read.assert_called_with(64, timeout_ms=300)
        dev.write.return_value -= 1
        dev.read.side_effect = [[]]
        with self.assertRaisesRegex(OSError, "HID_WRITE_FAILED"):
            exchange(dev, packet, attempts=2, timeout_ms=300)

    def test_layout_combinations_and_extensions(self):
        subprocess.run(["node", "tests/layout.js"], cwd=Path(__file__).resolve().parents[1],
                       check=True, timeout=15)

    def test_panels_defer_model_code_and_macro_studio(self):
        root = Path(__file__).resolve().parents[1] / "ui"
        html = (root / "index.html").read_text(encoding="utf-8")
        deferred = re.findall(r'<template id="module-([^"]+)"><script src="([^"]+)"', html)
        self.assertEqual(len(dict(deferred)), len(deferred))
        paths = dict(deferred)
        self.assertEqual(paths["macro-studio"], "js/components/macro-studio.js")
        self.assertEqual(paths["g733"], "js/brands/logitech/g733.js")
        self.assertEqual(paths["w1"], "js/brands/wraith/w1.js")
        initial = re.sub(r"<template .*?</template>", "", html, flags=re.S)
        self.assertNotIn('src="js/brands/', initial)
        self.assertNotIn('src="js/components/macro-studio.js"', initial)
        self.assertIn('src="js/core/panels.js"', initial)

    def test_frontend_modules_loaded_once(self):
        root = Path(__file__).resolve().parents[1] / "ui"
        html = (root / "index.html").read_text(encoding="utf-8")
        scripts = re.findall(r'<script src="([^"]+)"', html)
        self.assertCountEqual(scripts, [p.relative_to(root).as_posix() for p in root.rglob("*.js")])


if __name__ == "__main__":
    unittest.main()
