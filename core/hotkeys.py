"""Customizable Win32 RegisterHotKey global shortcut manager."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading
from typing import Any, Callable

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_RELOAD_HOTKEYS = 0x8001  # WM_APP + 1

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Key name -> Win32 Virtual Key Code
VK_MAP: dict[str, int] = {
    **{f"F{i}": 0x6F + i for i in range(1, 25)},
    **{str(i): 0x30 + i for i in range(0, 10)},
    **{chr(c): c for c in range(ord("A"), ord("Z") + 1)},
    "SPACE": 0x20,
    "TAB": 0x09,
    "ENTER": 0x0D,
    "ESC": 0x1B,
    "INSERT": 0x2D,
    "DELETE": 0x2E,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    "UP": 0x26,
    "DOWN": 0x28,
    "LEFT": 0x25,
    "RIGHT": 0x27,
    "NUM0": 0x60, "NUM1": 0x61, "NUM2": 0x62, "NUM3": 0x63, "NUM4": 0x64,
    "NUM5": 0x65, "NUM6": 0x66, "NUM7": 0x67, "NUM8": 0x68, "NUM9": 0x69,
}


def parse_combo(combo: str) -> tuple[int, int] | None:
    """Parse a combo string like 'Ctrl+Alt+Shift+F9' into (modifiers, vk_code)."""
    parts = [p.strip().upper() for p in (combo or "").split("+") if p.strip()]
    if not parts:
        return None
    mods = MOD_NOREPEAT
    vk: int | None = None
    for part in parts:
        if part in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif part == "ALT":
            mods |= MOD_ALT
        elif part == "SHIFT":
            mods |= MOD_SHIFT
        elif part in ("WIN", "META", "SUPER"):
            mods |= MOD_WIN
        elif part in VK_MAP:
            vk = VK_MAP[part]
        else:
            return None
    if vk is None:
        return None
    # Require at least one modifier OR a function key F1..F24 for safety
    has_mod = (mods & (MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_WIN)) != 0
    if not has_mod and not (0x70 <= vk <= 0x87):
        return None
    return mods, vk


class GlobalHotkeyManager:
    """Registers and live-reloads customizable system-wide hotkeys via Win32 RegisterHotKey."""

    def __init__(
        self,
        on_trigger: Callable[[str], None],
        is_enabled: Callable[[], bool],
        get_bindings: Callable[[], list[dict[str, Any]]],
    ):
        self.on_trigger = on_trigger
        self.is_enabled = is_enabled
        self.get_bindings = get_bindings
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self.errors = {}
        self._ready = threading.Event()
        self._reload_lock = threading.Lock()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._ready.clear()
        self._thread = threading.Thread(target=self._loop, name="PerixisHotkeys", daemon=True)
        self._thread.start()

        self._ready.wait(timeout=1.0)

    def reload(self) -> dict:
        # RegisterHotKey and UnregisterHotKey must run on the same message thread.
        with self._reload_lock:
            if not self._thread_id:
                return {"system": "HOTKEY_THREAD_STOPPED"}
            self._ready.clear()
            if not user32.PostThreadMessageW(self._thread_id, WM_RELOAD_HOTKEYS, 0, 0):
                return {"system": "HOTKEY_POST_FAILED"}
            if not self._ready.wait(timeout=1.0):
                return {"system": "HOTKEY_TIMEOUT"}
            return dict(self.errors)

    def stop(self) -> None:
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.0)

    def _register_all(self) -> tuple[list[int], dict[int, str]]:
        registered: list[int] = []
        action_by_id: dict[int, str] = {}
        self.errors = {}
        if not self.is_enabled():
            return registered, action_by_id
        for idx, item in enumerate(self.get_bindings(), start=1):
            if item.get("enabled") is False:
                continue
            parsed = parse_combo(str(item.get("combo", "")))
            if not parsed:
                self.errors[item["action"]] = "INVALID_COMBO"
                continue
            mods, vk = parsed
            if user32.RegisterHotKey(None, idx, mods, vk):
                registered.append(idx)
                action_by_id[idx] = str(item.get("action", ""))
            else:
                code = kernel32.GetLastError()
                self.errors[item["action"]] = f"{item['combo']} (Win32 {code})"
        return registered, action_by_id

    def _unregister_all(self, registered: list[int]) -> None:
        for hk_id in registered:
            user32.UnregisterHotKey(None, hk_id)

    def _loop(self) -> None:
        user32.PeekMessageW(ctypes.byref(wintypes.MSG()), None, 0, 0, 0)
        self._thread_id = kernel32.GetCurrentThreadId()
        registered, action_by_id = self._register_all()
        self._ready.set()

        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_RELOAD_HOTKEYS:
                    self._unregister_all(registered)
                    registered, action_by_id = self._register_all()
                    self._ready.set()
                elif msg.message == WM_HOTKEY and self.is_enabled():
                    action = action_by_id.get(int(msg.wParam))
                    if action:
                        try:
                            self.on_trigger(action)
                        except Exception as exc:
                            print(f"[Hotkeys] Action '{action}' error: {exc}")
        finally:
            self._unregister_all(registered)
            self._thread_id = None
