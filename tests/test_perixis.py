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
from devices.compx_mouse import COMPX_MICE
from devices.gamepad_family import GAMEPAD_BRAND_VIDS, GAMEPAD_MODELS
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


if __name__ == "__main__":
    unittest.main()
