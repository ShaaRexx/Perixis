"""Shared WinKey hook and media controls for Windows keyboards."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading

# Win32 constants for low-level keyboard hook & media keys
WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
WM_QUIT = 0x0012
VK_LWIN = 0x5B
VK_RWIN = 0x5C

MEDIA_VK_MAP = {
    "play_pause": 0xB3,   # VK_MEDIA_PLAY_PAUSE
    "next": 0xB0,         # VK_MEDIA_NEXT_TRACK
    "prev": 0xB1,         # VK_MEDIA_PREV_TRACK
    "stop": 0xB2,         # VK_MEDIA_STOP
    "mute": 0xAD,         # VK_VOLUME_MUTE
}

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32
LRESULT = ctypes.c_ssize_t


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


class WinKeyBlocker:
    """Thread-safe Win32 WH_KEYBOARD_LL hook that blocks Left/Right Windows keys when enabled."""

    def __init__(self) -> None:
        self._enabled = False
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._hook_id = None
        self._proc = None

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> bool:
        with self._lock:
            target = bool(enabled)
            if target == self._enabled:
                return self._enabled
            if target:
                self._start_hook()
                if not self._hook_id:
                    return False
            else:
                self._stop_hook()
            self._enabled = target
            return self._enabled

    def _start_hook(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        ready = threading.Event()

        def _hook_thread():
            self._thread_id = kernel32.GetCurrentThreadId()

            def _low_level_proc(nCode, wParam, lParam):
                if nCode >= 0 and self._enabled:
                    kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if kb.vkCode in (VK_LWIN, VK_RWIN):
                        return 1  # Swallow Windows key
                return user32.CallNextHookEx(self._hook_id, nCode, wParam, lParam)

            self._proc = HOOKPROC(_low_level_proc)
            self._hook_id = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, None, 0)
            user32.PeekMessageW(ctypes.byref(wintypes.MSG()), None, 0, 0, 0)
            ready.set()
            msg = wintypes.MSG()
            try:
                while self._hook_id and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
            finally:
                if self._hook_id:
                    user32.UnhookWindowsHookEx(self._hook_id)
                self._hook_id = None
                self._thread_id = None
                self._enabled = False

        self._thread = threading.Thread(target=_hook_thread, name="WinKeyBlocker", daemon=True)
        self._thread.start()
        ready.wait(timeout=1.0)

    def _stop_hook(self) -> None:
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
            if self._thread.is_alive():
                return
        self._thread = None
        self._thread_id = None

    def close(self) -> None:
        self.set_enabled(False)


GLOBAL_WIN_BLOCKER = WinKeyBlocker()


def send_media_key(action: str) -> bool:
    vk = MEDIA_VK_MAP.get(action)
    if vk is None:
        return False
    user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY, 0)
    user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
    return True
