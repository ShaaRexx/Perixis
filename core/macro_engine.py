"""Poll ordinary macros and install a low-level mouse hook only for blocking bindings."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
import time
from typing import Any

from core.config_manager import ConfigManager
from devices.generic.keyboard import HOOKPROC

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


def combo_keys(combo: str) -> list[int]:
    """Never send the valid half of an unrecognized shortcut."""
    if not isinstance(combo, str):
        return []
    tokens = [t.strip().upper() for t in combo.split("+")]
    if len(set(tokens)) != len(tokens) or not all(t in VK_MAP for t in tokens):
        return []
    return [VK_MAP[t] for t in tokens]


def _send_key_combo(combo: str) -> None:
    vks = combo_keys(combo)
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


def play_macro_steps(steps: list[dict[str, Any]], repeat: int = 1, cancel=None) -> None:
    """Execute a list of macro steps safely."""
    loops = max(1, min(20, int(repeat or 1)))
    for _ in range(loops):
        for step in steps[:50]:
            if cancel and cancel.is_set():
                return
            stype = str(step.get("type") or "").lower()
            val = step.get("value")
            if stype == "delay":
                ms = max(0, min(5000, int(50 if val is None else val)))
                if not ms:
                    continue
                if cancel is None:
                    time.sleep(ms / 1000.0)
                elif cancel.wait(ms / 1000.0):
                    return
            elif stype == "key":
                _send_key_combo(str(val or ""))
            elif stype == "click":
                _send_mouse_click(str(val or "left"))


class MouseMacroEngine:
    """Watch enabled bindings and keep injected macro clicks out of the hook."""

    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._playing = threading.Lock()
        self._worker = None
        self._cancel = threading.Event()
        self._hook_mode = False
        self._hook_tid = None
        self._ready = threading.Event()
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
        blocking = any(m.get("block_original") for m in active.values())
        if blocking != self._hook_mode:
            self._stop_thread()
        self._hook_mode = blocking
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
        if not self._dispatch(macro):
            return {"ok": False, "error": "MACRO_BUSY"}
        return {"ok": True}

    def _dispatch(self, macro):
        if self._cancel.is_set() or not self._playing.acquire(blocking=False):
            return False
        try:
            self._worker = threading.Thread(target=self._run_macro_safe, args=(macro,), daemon=True)
            self._worker.start()
        except RuntimeError:
            self._worker = None
            self._playing.release()
            return False
        return True

    def _run_macro_safe(self, macro: dict[str, Any]) -> None:
        try:
            play_macro_steps(macro.get("steps", []), int(macro.get("repeat", 1)), self._cancel)
        finally:
            self._playing.release()

    def start(self) -> None:
        self._cancel.clear()
        self._started = True
        if self._bindings:
            self._ensure_thread()

    def stop(self) -> None:
        self._started = False
        self._cancel.set()
        self._stop_thread()
        if self._worker and self._worker is not threading.current_thread():
            self._worker.join(timeout=0.5)

    def _ensure_thread(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._ready.clear()
        target = self._hook_loop if self._hook_mode else self._poll_loop
        self._thread = threading.Thread(target=target, daemon=True, name="PerixisMacro")
        self._thread.start()
        if self._hook_mode:
            self._ready.wait(timeout=0.5)

    def _stop_thread(self) -> None:
        self._stop.set()
        if self._hook_tid:
            user32.PostThreadMessageW(self._hook_tid, 0x0012, 0, 0)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.0)
            if not self._thread.is_alive():
                self._thread = None

    def _handle_button(self, message, data, flags):
        if flags & 1:  # LLMHF_INJECTED
            return False
        if message in (0x207, 0x208):
            trigger = "mouse_middle"
        elif message in (0x20B, 0x20C):
            trigger = {1: "mouse_x1", 2: "mouse_x2"}.get(data >> 16)
        else:
            return False
        macro = self._bindings.get(trigger)
        if not macro:
            return False
        if message in (0x207, 0x20B):
            self._dispatch(macro)
        return bool(macro.get("block_original"))

    def _hook_loop(self):
        class MouseEvent(ctypes.Structure):
            _fields_ = [("pt", wt.POINT), ("data", wt.DWORD), ("flags", wt.DWORD)]

        @HOOKPROC
        def callback(code, message, address):
            if code == 0 and message in (0x207, 0x208, 0x20B, 0x20C):
                event = MouseEvent.from_address(address)
                if self._handle_button(message, event.data, event.flags):
                    return 1
            return user32.CallNextHookEx(None, code, message, address)

        msg = wt.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self._hook_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        hook = user32.SetWindowsHookExW(14, callback, None, 0)
        self._ready.set()
        try:
            while hook and not self._stop.is_set() and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if hook:
                user32.UnhookWindowsHookEx(hook)
            self._hook_tid = None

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
                    self._dispatch(macro)
                prev_down[trig] = is_down
            time.sleep(0.012)
