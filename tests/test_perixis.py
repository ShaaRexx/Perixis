"""Automated test suite for Perixis core, security, macros, and device catalogs."""
from __future__ import annotations

import json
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
from devices.asus_mouse import ASUS_INTERNAL_EXCLUDED_PIDS, ASUS_MICE
from devices.compx_mouse import COMPX_MICE, CompxMouse
from devices.gamepad_family import GAMEPAD_BRAND_VIDS, GAMEPAD_MODELS
from devices.generic_usb import classify_hid_category
from devices.headset_family import HEADSET_MODELS
from devices.logitech_mouse import LOGITECH_MICE


class TestPerixisSecurity(unittest.TestCase):
    def test_trusted_github_urls(self):
        self.assertTrue(_is_trusted_github_url("https://github.com/ShaaRexx/Perixis/releases/download/v1.6.0/Perixis-Windows.zip"))
        self.assertTrue(_is_trusted_github_url("https://objects.githubusercontent.com/abc/Perixis.zip"))
        self.assertTrue(_is_trusted_github_url("https://release-assets.githubusercontent.com/xyz/Perixis.zip"))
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
        # Ensure _worker references expected_sha256 (regression test for typo bug)
        import inspect
        src = inspect.getsource(HybridUpdateSession._worker)
        self.assertNotIn("expected_sha.", src)
        self.assertIn("expected_sha256.lower()", src)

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

            # 3. Version upgrade triggers automatic self-heal (clears hidden devices & updates last_seen_version)
            cfg.set_app_setting("last_seen_version", "2.2.1")
            dm = DeviceManager(config=cfg)
            self.assertEqual(cfg.get_hidden_device_pairs(), set())
            self.assertEqual(cfg.get_all()["app"]["last_seen_version"], APP_VERSION)
            dm.close_all()

            # 4. Catalog version precedence: newer bundled catalog beats older live cache
            old_live = td_path / "live_catalog.json"
            new_bundled = td_path / "bundled_catalog.json"
            old_live.write_text(json.dumps({"version": 1, "devices": [{"id": "old"}]}), encoding="utf-8")
            new_bundled.write_text(json.dumps({"version": 2, "devices": [{"id": "new1"}, {"id": "new2"}]}), encoding="utf-8")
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
        from devices.headset_family import UniversalHeadset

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
            dm.devices["vxe-r1-1k"] = mock_mouse

            mock_blocker = MagicMock()
            eng = ProfileEngine(manager=dm, config=cfg, global_win_blocker=mock_blocker)
            res = eng.apply_profile("fps")
            self.assertTrue(res["ok"])
            mock_mouse.set_polling_rate.assert_called()
            mock_blocker.set_enabled.assert_called_with(True)


if __name__ == "__main__":
    unittest.main()
