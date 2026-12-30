"""Mouse Macro Engine for Perixis (Win32 SendInput playback + WH_MOUSE_LL side-button trigger hook).

Supports:
- Binding macros to Mouse Side Buttons (XButton1 / Back, XButton2 / Forward) or Middle Click
- Step types: key / combo press ("CTRL+C", "SPACE", "F5"), mouse click ("left", "right", "middle"), delay (ms)
- Safe non-recursive playback (ignores LLMHF_INJECTED events) and clean automatic unhook on exit
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
import time
from typing import Any

from core.config_manager import ConfigManager

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WH_MOUSE_LL = 14
WM_MBUTTONDOWN = 0x0207
WM_XBUTTONDOWN = 0x020B
WM_QUIT = 0x0012
LLMHF_INJECTED = 0x00000001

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


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wt.POINT),
        ("mouseData", wt.DWORD),
        ("flags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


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


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)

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
    """Listens for bound mouse buttons (XButton1 / XButton2 / Middle) and plays macros."""

    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._hook_id: int | None = None
        self._proc_ref = None
        self._stop = threading.Event()
        self._playing = threading.Lock()
        self._bindings: dict[str, dict[str, Any]] = {}
        self.reload()

    def reload(self) -> None:
        """Refresh enabled mouse-button macro bindings from config."""
        macros = self.config.get_macros()
        active: dict[str, dict[str, Any]] = {}
        for m in macros:
            if m.get("enabled") and m.get("trigger") in ("mouse_x1", "mouse_x2", "mouse_middle"):
                active[m["trigger"]] = m
        self._bindings = active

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
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._hook_loop, daemon=True, name="Perixis-MacroHook")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread_id:
            try:
                user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread:
            self._thread.join(timeout=1.5)
            self._thread = None

    def _hook_loop(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()

        def _callback(nCode: int, wParam: int, lParam: int) -> int:
            if nCode >= 0 and self._bindings:
                info = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                if not (info.flags & LLMHF_INJECTED):
                    trigger = None
                    if wParam == WM_XBUTTONDOWN:
                        xbtn = (info.mouseData >> 16) & 0xFFFF
                        if xbtn == 1:
                            trigger = "mouse_x1"
                        elif xbtn == 2:
                            trigger = "mouse_x2"
                    elif wParam == WM_MBUTTONDOWN:
                        trigger = "mouse_middle"

                    if trigger and trigger in self._bindings:
                        macro = self._bindings[trigger]
                        threading.Thread(
                            target=self._run_macro_safe,
                            args=(macro,),
                            daemon=True,
                        ).start()
                        if macro.get("block_original", True):
                            return 1
            return user32.CallNextHookEx(self._hook_id, nCode, wParam, lParam)

        self._proc_ref = HOOKPROC(_callback)
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
        user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
        user32.CallNextHookEx.restype = ctypes.c_ssize_t

        self._hook_id = user32.SetWindowsHookExW(WH_MOUSE_LL, self._proc_ref, None, 0)
        if not self._hook_id:
            return

        msg = wt.MSG()
        while not self._stop.is_set() and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        user32.UnhookWindowsHookEx(self._hook_id)
        self._hook_id = None
