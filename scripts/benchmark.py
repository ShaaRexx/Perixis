"""Run Perixis with temporary settings, or pass --pid PID to sample an existing process."""
import argparse
import json
import os
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

import psutil


def snapshot(root):
    processes = {}
    for proc in [root, *root.children(recursive=True)]:
        try:
            with proc.oneshot():
                cpu = proc.cpu_times()
                try:
                    mem = proc.memory_full_info()
                except psutil.AccessDenied:
                    mem = proc.memory_info()
                processes[proc.pid, proc.create_time()] = (
                    cpu.user + cpu.system, mem.rss, getattr(mem, "private", 0),
                    proc.name().lower() == "msedgewebview2.exe", getattr(mem, "uss", None),
                )
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if not any(pid == root.pid for pid, _ in processes):
        raise RuntimeError("Process unavailable")
    return processes


def sample(root, seconds):
    previous = snapshot(root)
    start = time.monotonic()
    cpu = 0.0
    rss, private, webview, unique = [], [], [], []
    for _ in range(seconds):
        time.sleep(1)
        current = snapshot(root)
        for key, values in current.items():
            cpu += max(0, values[0] - previous.get(key, (0,))[0])
        rss.append(sum(p[1] for p in current.values()))
        private.append(sum(p[2] for p in current.values()))
        webview.append(sum(p[2] for p in current.values() if p[3]))
        if all(p[4] is not None for p in current.values()):
            unique.append(sum(p[4] for p in current.values()))
        previous = current
    elapsed = time.monotonic() - start
    return {
        "seconds": round(elapsed, 2),
        "cpu_machine_pct": round(100 * cpu / elapsed / (os.cpu_count() or 1), 3),
        "unique_ram_mib_avg": round(statistics.mean(unique) / 2**20, 1) if len(unique) == seconds else None,
        "private_commit_mib_avg": round(statistics.mean(private) / 2**20, 1),
        "webview_private_commit_mib_avg": round(statistics.mean(webview) / 2**20, 1),
        "working_set_sum_mib_avg": round(statistics.mean(rss) / 2**20, 1),
        "working_set_sum_mib_peak": round(max(rss) / 2**20, 1),
    }


def benchmark(seconds, connected=False):
    start = time.perf_counter()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import main as app

    results = {}
    ready = threading.Event()
    scan = app.DeviceManager.scan
    get_state = app.GearHubAPI.get_device_state

    def timed_scan(manager, *args, **kwargs):
        before = time.perf_counter()
        found = scan(manager, *args, **kwargs)
        results["scan_ms"] = round((time.perf_counter() - before) * 1000, 1)
        results["device_count"] = len(found)
        return found

    def timed_state(api, device_id):
        before = time.perf_counter()
        state = get_state(api, device_id)
        elapsed = round((time.perf_counter() - before) * 1000, 1)
        ok = not state.get("error") and state.get("ok", True)
        results.setdefault("panel_read_ms", elapsed)
        results.setdefault("panel_read_ok", ok)
        if connected and ready.is_set():
            results.setdefault("reads", []).append({"ms": elapsed, "ok": ok})
        return state

    bridge = []

    def mark_ready(api):
        # The UI calls this once after loading the initial panel. Leave real
        # update receipts untouched, even when benchmarking after an install.
        results["ui_initialized_ms"] = round((time.perf_counter() - start) * 1000, 1)
        ready.set()

    def check_connected(window):
        # Exercise normal navigation only. Never click controls or apply a profile.
        window.run_js("""
          window.connectedCheck = null;
          (async () => {
            const reports = [];
            for (const dev of devices.slice()) {
              await selectDevice(dev.id);
              const panel = document.getElementById("device-panel");
              const image = panel.querySelector("img[data-device-img]");
              if (image) await image.decode().catch(() => {});
              reports.push({
                category: dev.category,
                rendered: image?.dataset.deviceImg === dev.id && !!panel.querySelector(".device-grid .card"),
                image: Boolean(image?.naturalWidth),
                overflow: panel.scrollWidth > panel.clientWidth + 1
              });
            }
            await openProfilesView();
            const preview = document.querySelector('.profile-preview[data-id="default"]');
            if (!preview) throw new Error("No default profile");
            preview.open = true;
            for (let i=0; i<100 && !preview.querySelector(".preview-line"); i++) {
              await new Promise(resolve => setTimeout(resolve, 40));
            }
            const count = preview.querySelectorAll(".preview-line").length;
            if (!count || preview.scrollWidth > preview.clientWidth + 1) throw new Error("Profile preview");
            window.connectedCheck = {reports, preview:count};
          })().catch(error => { window.connectedCheck = {error:String(error)}; });
        """)
        for _ in range(450):
            time.sleep(0.1)
            report = window.evaluate_js("window.connectedCheck")
            if report:
                break
        if not report or not report.get("reports"):
            raise RuntimeError(f"Connected panel check incomplete: {report}")
        results["profile_preview_rows"] = report["preview"]
        results["connected_panels"] = panels = report["reports"]
        reads = results.get("reads", [])
        if (len(panels) != len(reads) or not all(row["ok"] for row in reads)
                or not all(p["rendered"] and p["image"] and not p["overflow"] for p in panels)):
            raise RuntimeError("One or more connected panels failed")

    def measure():
        try:
            if not ready.wait(45):
                results["error"] = "UI initialization timeout"
                return
            if connected:
                check_connected(app.webview.windows[0])
            root = psutil.Process()
            time.sleep(3)
            results["window"] = sample(root, seconds)
            app.webview.windows[0].hide()
            time.sleep(3)
            results["tray"] = sample(root, seconds)
        except Exception as exc:
            results["error"] = str(exc)
        finally:
            print(json.dumps(results, indent=2), flush=True)
            if bridge:
                bridge[0].on_quit_app()
            elif app.webview.windows:
                app.webview.windows[0].destroy()

    with tempfile.TemporaryDirectory() as tmp:
        cfg = app.ConfigManager(path=Path(tmp) / "config.json")
        cfg.data["app"].update(auto_reapply=False, auto_game_profiles=False, hotkeys_enabled=False)
        class TimedBridge(app.GearHubAPI):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                bridge.append(self)

        app.GearHubAPI = TimedBridge
        app.ConfigManager = lambda: cfg
        app.DeviceManager.scan = timed_scan
        app.GearHubAPI.get_device_state = timed_state
        app.GearHubAPI.consume_just_updated = mark_ready
        app.GearHubAPI.check_app_update = lambda self, repo=None: {"ok": True}
        worker = threading.Thread(target=measure, daemon=True)
        worker.start()
        app.main()
        if not results or results.get("error"):
            raise SystemExit("Benchmark incomplete. Close running Perixis instances first.")


def demo(seconds, eager=False, low=True, exercise=False, panels=False, packaged=False):
    """Real WebView2 and local frontend, no hardware, tray services or settings."""
    start = time.perf_counter()
    import webview

    ready = threading.Event()
    results = {"mode": "ui_only"}
    root = Path(__file__).resolve().parents[1]
    assets = root / "dist/Perixis/_internal" if packaged else root
    results["packaged_ui"] = packaged
    devices = [d for d in json.loads((assets / "devices/catalog.json").read_text(encoding="utf8"))["devices"]
               if d["id"] in {"logitech-g733", "wraith-w1"}]

    requested = threading.Event()

    class Preview:
        def get_overview_state(self, compact=False):
            requested.set()
            return {"devices_summary": devices, "lighting": {"power": True, "targets": [
                dict(id="h", name="G733", modes=["fixed", "off", "cycle", "breathing"]),
                dict(id="p", name="DualSense", modes=["fixed", "off"])]}}

        def discover_unknown_devices(self):
            return []

        def get_hidden_devices(self):
            return []

        def get_support_catalog(self):
            from core.support_catalog import inventory
            return inventory(json.loads((assets / "devices/catalog.json").read_text(encoding="utf8"))["devices"])

        def g733_set_eq(self, gains):
            return {"ok": len(gains) == 10, "gains": gains}

        def save_eq_slot(self, device_id, slot, gains):
            return {"ok": device_id in ("logitech-g733", "other-headset") and len(gains) == 10, "slots": {slot:gains}}

        def family_headset_set(self, device_id, kind, values):
            return {"ok": kind == "eq" and values[0] == 5, "eq": values}

        def family_mouse_set(self, device_id, kind, value):
            return {"ok": device_id == "hidpp-mouse" and kind == "dpi" and value == 3150, "dpi": value}

        def gamepad_inputs(self, device_id):
            return dict(ok=True, packet=0, buttons=4098, lx=-32768, ry=32767, lt=255)

        def apply_lighting(self, scene):
            return {"ok": scene["ids"] == ["h", "p"] and scene["mode"] == "fixed" and scene["sleep"]}

        def get_settings(self):
            return {"app": {"language": "tr"}, "product_files": {
                "assets/" + p.name: "test" for p in (assets / "ui/assets").glob("*.jpg")}}

        def set_device_colorway(self, device_id, colorway):
            return {"ok": colorway in ("black", "white", "silver", "smokey", "ice")}

        def get_hotkeys_info(self):
            return []

        def get_catalog_info(self):
            return {"app_version": "preview"}

        def battery_history(self):
            return [dict(id="logitech-g733", name="G733", seconds=5400,
                         points=[[1000, 90, True], [6400, 78, False]], available=True, remaining_min=585)]

        def set_battery_rule(self, device_id, threshold, full):
            return {"ok": True}

        def current_devices(self):
            return devices

        def get_all_batteries(self):
            return {d["id"]: {"available": True, "percent": 72} for d in devices}

        def get_macros(self):
            return [dict(id="test-edit", name="Example", trigger="mouse_middle", repeat=6,
                         enabled=False, block_original=False, steps=[{"type": "delay", "value": 30}])]

        def save_macro(self, data):
            expected = dict(self.get_macros()[0], name="Changed")
            return dict(ok=data == expected, macro=expected, macros=[expected])

        def preview_profile(self, profile_id):
            return {"ok": profile_id == "match", "rows": [
                dict(name="W1", control="polling_rate", status="planned", value=1000),
                dict(name="<img data-invalid>", control="lighting", status="skip"),
                dict(name="Chat.exe", control="output", status="pending", value=0),
            ]}

        def get_profiles_state(self):
            return {"profiles": [{"id":"match", "name":"Match", "exe_triggers":["game.exe"]}],
                    "trigger_conflicts":{"game.exe":"match"}}

        def get_diagnostics_report(self):
            return {"app_version": "demo", "detected_devices": [
                {"name": "<img data-injected>", "id": "private", "vid": "0xAAAA", "pid": "0x0001"}],
                "unknown_devices": [{"product": "private", "vid": 11, "pid": 12}]}

        def get_device_state(self, device_id):
            return {"id": device_id, "battery": self.get_all_batteries()[device_id],
                    "capabilities": ["battery", "rgb", "eq", "sidetone"]}

        def check_app_update(self, repo=None):
            return {"ok": True}

        def consume_just_updated(self):
            results["ui_initialized_ms"] = round((time.perf_counter() - start) * 1000, 1)
            ready.set()

    api = Preview()
    window = webview.create_window("Perixis — UI benchmark", (assets / "ui/index.html").as_uri(),
                                   js_api=api, width=1160, height=760)
    sys.path.insert(0, str(root))
    if low:
        from core.webview_memory import follow_visibility
        levels = []
        follow_visibility(window, levels.append)
    results["eager_flyout"] = eager
    def new_flyout():
        return webview.create_window("Perixis — Flyout benchmark", (assets / "ui/flyout.html").as_uri(),
                                     js_api=api, width=340, height=440, resizable=False, frameless=True,
                                     on_top=True, background_color="#06070a", hidden=True)

    flyout = new_flyout() if eager else None

    def check_lifecycle():
        from core.flyout import TrayFlyout

        # Shorten the idle timeout only in this smoke test.
        tray = TrayFlyout(new_flyout, idle_seconds=1)
        try:
            for phase in ("cold", "warm", "recreated"):
                requested.clear()
                before = time.perf_counter()
                tray.toggle()
                if not requested.wait(5):
                    raise RuntimeError("Missing flyout overview request")
                results[phase + "_request_ms"] = round((time.perf_counter() - before) * 1000, 1)
                if len(webview.windows) != 2:
                    raise RuntimeError("Expected a single flyout")
                # The API entry event precedes pywebview delivering its response.
                # Never dispose the WebView until this open has actually rendered.
                popup = webview.windows[-1]
                deadline = time.monotonic() + 5
                while not popup.evaluate_js("window.flyoutReady === true && !!document.querySelector('#fly-devices .fly-bat-card')"):
                    if time.monotonic() > deadline:
                        raise RuntimeError("Flyout did not render the overview")
                    time.sleep(.025)
                results[phase + "_render_ms"] = round((time.perf_counter() - before) * 1000, 1)
                if phase == "cold":
                    tray.hide()
                elif phase == "warm":
                    closed = webview.windows[-1].events.closed
                    tray.hide()
                    if not closed.wait(5) or len(webview.windows) != 1:
                        raise RuntimeError("Hidden flyout was not released")
        finally:
            tray.stop()
        results["flyout_ok"] = True

    def check_panels():
        js = (root / "tests/panels_webview.js").read_text(encoding="utf-8")
        reports = []
        for width, height in [(1160, 760), (940, 640), (1720, 1000)]:
            window.resize(width, height)
            time.sleep(0.25)
            window.run_js("window.panelCheck = null; " + js)
            for _ in range(200):
                time.sleep(0.1)
                report = window.evaluate_js("window.panelCheck")
                if report:
                    break
            if not report or report.get("error"):
                raise RuntimeError(f"Panel checks failed: {report}")
            reports.append(report)
        results["panel_checks"] = reports

    def measure():
        try:
            if not ready.wait(30):
                raise RuntimeError("UI initialization timeout")
            proc = psutil.Process()
            time.sleep(2)
            results["window"] = sample(proc, seconds)
            window.hide()
            time.sleep(2)
            results["hidden"] = sample(proc, seconds)
            if low:
                window.show()
                results["levels"] = list(levels)
            if exercise:
                check_lifecycle()
            if panels:
                check_panels()
        finally:
            if flyout:
                flyout.destroy()
            window.destroy()

    webview.start(measure)
    if panels and "panel_checks" not in results:
        raise SystemExit("Incomplete panel checks")
    if "hidden" not in results or (exercise and not results.get("flyout_ok")):
        raise SystemExit("Incomplete UI benchmark")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=30, help="seconds per phase")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="UI only, simulated devices")
    mode.add_argument("--pid", type=int, help="sample a running process tree without controlling it")
    parser.add_argument("--eager-flyout", action="store_true", help="demo with the legacy hidden window")
    parser.add_argument("--normal-memory", action="store_true", help="demo without WebView2 memory hints")
    parser.add_argument("--exercise-flyout", action="store_true", help="demo open/reuse/release smoke test")
    parser.add_argument("--exercise-panels", action="store_true", help="demo panel layout and loading checks")
    parser.add_argument("--packaged-ui", action="store_true", help="demo using dist/Perixis UI and catalog")
    parser.add_argument("--exercise-connected", action="store_true", help="open each connected panel without changing controls")
    args = parser.parse_args()
    if args.exercise_connected and (args.demo or args.pid):
        parser.error("--exercise-connected requires a local application benchmark")
    if args.packaged_ui and not args.demo:
        parser.error("--packaged-ui requires --demo")
    if args.exercise_panels and not args.demo:
        parser.error("--exercise-panels requires --demo")
    if args.seconds < 1:
        parser.error("--seconds must be positive")
    if args.demo:
        if args.eager_flyout and args.exercise_flyout:
            parser.error("--exercise-flyout requires lazy creation")
        demo(args.seconds, args.eager_flyout, not args.normal_memory, args.exercise_flyout, args.exercise_panels, args.packaged_ui)
    elif args.pid:
        print(json.dumps(sample(psutil.Process(args.pid), args.seconds), indent=2))
    else:
        benchmark(args.seconds, args.exercise_connected)
