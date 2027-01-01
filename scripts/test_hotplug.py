"""Windows integration check with a real tray window and simulated HID snapshots."""
import ctypes
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main as app


def run():
    keyboard = dict(vendor_id=0x258A, product_id=0x002A, interface_number=0,
                    usage_page=1, usage=6, path=b"keyboard")
    extra = dict(keyboard, vendor_id=0xFFFA, product_id=0x1234,
                 path=b"second", product_string="Havit Keyboard")
    rows = []
    icons, bridges, failures = [], [], []
    ready = threading.Event()

    class TestIcon(app.GuidTrayIcon):
        def run(self, *args, **kwargs):
            icons.append(self)
            return super().run(*args, **kwargs)

    class TestAPI(app.GearHubAPI):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            bridges.append(self)

        def consume_just_updated(self):
            ready.set()

        def check_app_update(self, repo=None):
            return {"ok": True, "update_available": False}

    def exercise():
        try:
            assert ready.wait(25), "No test window"
            window = app.webview.windows[0]
            def expect(condition):
                for _ in range(80):
                    if window.evaluate_js(condition):
                        return
                    time.sleep(.1)
                raise AssertionError(condition)

            def change(*devices):
                rows[:] = devices
                for _ in range(4):
                    assert ctypes.windll.user32.PostMessageW(
                        ctypes.c_void_p(icons[0]._hwnd), 0x0219, 7, 0)
                expect(f"document.querySelectorAll('.device-item').length === {len(devices)}")

            expect("!!document.querySelector('#btn-empty-rescan')")
            change(keyboard)
            expect("!!document.querySelector('#kb-lock-badge')")
            window.run_js("window.originalBadge = document.querySelector('#kb-lock-badge')")
            change(keyboard, extra)
            expect("window.originalBadge.isConnected")
            change(keyboard)
            expect("window.originalBadge.isConnected")
            change()
            expect("!!document.querySelector('#btn-empty-rescan')")
            change(keyboard)
            expect("!!document.querySelector('#kb-lock-badge') && !window.originalBadge.isConnected")
            print("Tray -> monitor -> HID snapshot -> WebView2: passed", flush=True)
        except Exception as exc:
            failures.append(exc)
        finally:
            if bridges:
                bridges[0].on_quit_app()

    with tempfile.TemporaryDirectory() as tmp:
        cfg = app.ConfigManager(path=Path(tmp) / "config.json")
        cfg.data["app"].update(auto_reapply=False, auto_game_profiles=False,
                               hotkeys_enabled=False, tray_battery_icons=False)
        with (patch.object(app, "ConfigManager", return_value=cfg),
              patch.object(app, "GuidTrayIcon", TestIcon),
              patch.object(app, "GearHubAPI", TestAPI),
              patch("hid.enumerate", side_effect=lambda *args: list(rows)),
              patch("devices.protocols.xinput.connected_slots", return_value=[])):
            threading.Thread(target=exercise, daemon=True).start()
            app.main()
            if failures:
                raise failures[0]
            if not ready.is_set():
                raise RuntimeError("Close the running Perixis instance before testing")


if __name__ == "__main__":
    run()
