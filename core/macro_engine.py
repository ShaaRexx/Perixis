"""Mouse Macro Engine for Perixis (Zero-Hook / Zero-Latency Design).

Uses lightweight rising-edge polling via Win32 GetAsyncKeyState ONLY when at
least one mouse macro is enabled — NEVER installs WH_MOUSE_LL, so 1000Hz–8000Hz
gaming mice experience 0% input lag and zero game/Windows stutter.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
import time
from typing import Any

from core.config_manager import ConfigManager

user32 = ctypes.windll.user32

VK_MBUTTON = 0x04
VK_XBUTTON1 = 0x05
VK_XBUTTON2 = 0x06

TRIGGER_TO_VK = {
    "mouse_middle": VK_MBUTTON,
    "mouse_x1": VK_XBUTTON1,
    "mouse_x2": VK_XBUTTON2,
}

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wt.LONG),
        ("dy", wt.LONG),
        ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wt.WORD),
        ("wScan", wt.WORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("union", _INPUT_UNION)]


VK_MAP: dict[str, int] = {
    "BACKSPACE": 0x08, "TAB": 0x09, "ENTER": 0x0D, "SHIFT": 0x10, "CTRL": 0x11,
    "ALT": 0x12, "ESC": 0x1B, "SPACE": 0x20, "LEFT": 0x25, "UP": 0x26,
    "RIGHT": 0x27, "DOWN": 0x28, "DELETE": 0x2E, "HOME": 0x24, "END": 0x23,
    "PGUP": 0x21, "PGDN": 0x22,
}
for _i in range(1, 13):
    VK_MAP[f"F{_i}"] = 0x6F + _i
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    VK_MAP[_c] = ord(_c)
for _d in "0123456789":
    VK_MAP[_d] = ord(_d)


def _send_inputs(items: list[INPUT]) -> None:
    if not items:
        return
    arr = (INPUT * len(items))(*items)
    user32.SendInput(len(items), arr, ctypes.sizeof(INPUT))


def _send_key_combo(combo: str) -> None:
    tokens = [t.strip().upper() for t in (combo or "").split("+") if t.strip()]
    vks = [VK_MAP[t] for t in tokens if t in VK_MAP]
    if not vks:
        return
    downs = [INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk, dwFlags=0))) for vk in vks]
    ups = [INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk, dwFlags=KEYEVENTF_KEYUP))) for vk in reversed(vks)]
    _send_inputs(downs)
    time.sleep(0.015)
    _send_inputs(ups)


def _send_mouse_click(button: str) -> None:
    btn = (button or "left").lower()
    if btn == "right":
        down, up = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
    elif btn == "middle":
        down, up = MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP
    else:
        down, up = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
    _send_inputs([
        INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=MOUSEINPUT(dwFlags=down))),
        INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=MOUSEINPUT(dwFlags=up))),
    ])


def play_macro_steps(steps: list[dict[str, Any]], repeat: int = 1) -> None:
    """Execute a list of macro steps safely."""
    loops = max(1, min(20, int(repeat or 1)))
    for _ in range(loops):
        for step in steps[:50]:
            stype = str(step.get("type") or "").lower()
            val = step.get("value")
            if stype == "delay":
                ms = max(5, min(5000, int(val or 50)))
                time.sleep(ms / 1000.0)
            elif stype == "key":
                _send_key_combo(str(val or ""))
            elif stype == "click":
                _send_mouse_click(str(val or "left"))


class MouseMacroEngine:
    """Zero-hook mouse macro listener (active ONLY when at least one macro is enabled)."""

    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._playing = threading.Lock()
        self._bindings: dict[str, dict[str, Any]] = {}
        self._started = False
        self.reload()

    def reload(self) -> None:
        """Refresh enabled mouse-button macro bindings and start/stop watcher on demand."""
        macros = self.config.get_macros()
        active: dict[str, dict[str, Any]] = {}
        for m in macros:
            if m.get("enabled") and m.get("trigger") in TRIGGER_TO_VK:
                active[m["trigger"]] = m
        self._bindings = active
        if self._started:
            if self._bindings:
                self._ensure_thread()
            else:
                self._stop_thread()

    def test_macro(self, macro_id: str) -> dict[str, Any]:
        macro = next((m for m in self.config.get_macros() if m.get("id") == macro_id), None)
        if not macro:
            return {"ok": False, "error": "Makro bulunamadı"}
        threading.Thread(
            target=self._run_macro_safe,
            args=(macro,),
            daemon=True,
        ).start()
        return {"ok": True}

    def _run_macro_safe(self, macro: dict[str, Any]) -> None:
        if not self._playing.acquire(blocking=False):
            return
        try:
            play_macro_steps(macro.get("steps", []), int(macro.get("repeat", 1)))
        finally:
            self._playing.release()

    def start(self) -> None:
        self._started = True
        if self._bindings:
            self._ensure_thread()

    def stop(self) -> None:
        self._started = False
        self._stop_thread()

    def _ensure_thread(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._poll_loop, daemon=True, name="Perixis-MacroPoll")
        self._thread.start()

    def _stop_thread(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None

    def _poll_loop(self) -> None:
        prev_down: dict[str, bool] = {k: False for k in TRIGGER_TO_VK}
        while not self._stop.is_set():
            bindings = self._bindings
            if not bindings:
                break
            for trig, macro in list(bindings.items()):
                vk = TRIGGER_TO_VK[trig]
                is_down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
                if is_down and not prev_down[trig] and not self._playing.locked():
                    threading.Thread(
                        target=self._run_macro_safe,
                        args=(macro,),
                        daemon=True,
                    ).start()
                prev_down[trig] = is_down
            time.sleep(0.012)
