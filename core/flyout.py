"""Lifetime of the optional tray WebView, independent of the main window."""
import logging
import threading
from collections.abc import Callable

log = logging.getLogger(__name__)


class TrayFlyout:
    """Create on first use and retain briefly for quick repeated adjustments."""

    def __init__(self, factory: Callable, idle_seconds: float = 60):
        self._factory = factory
        self._idle_seconds = idle_seconds
        self._lock = threading.RLock()
        self._window = None
        self._timer = None
        self._visible = False
        self._stopped = False

    def _cancel_timer(self):
        if self._timer:
            self._timer.cancel()
            self._timer = None

    def toggle(self):
        # Called from the tray worker. Never create a WebView on the monitor thread.
        with self._lock:
            if self._stopped:
                return
            if self._visible and not self._window.events.closed.is_set():
                self.hide()
                return
            self._cancel_timer()
            try:
                if self._window is None or self._window.events.closed.is_set():
                    self._window = self._factory()
                self._window.show()
                self._visible = True
                self._window.evaluate_js("void window.refreshFlyout?.()")
            except Exception:
                log.exception("Could not open tray flyout")
                self._release()

    def hide(self):
        with self._lock:
            if not self._visible:
                return
            self._visible = False
            if self._window.events.closed.is_set():
                self._window = None
                return
            self._window.hide()
            timer = threading.Timer(self._idle_seconds, lambda: self._expire(timer))
            timer.daemon = True
            self._timer = timer
            timer.start()

    def _expire(self, timer):
        with self._lock:
            # A cancelled timer may have already entered the callback.
            if timer is self._timer and not self._visible:
                self._release()

    def _release(self):
        self._cancel_timer()
        self._visible = False
        window, self._window = self._window, None
        if window and not window.events.closed.is_set():
            try:
                window.destroy()
            except Exception:
                log.exception("Could not dispose tray flyout")

    def publish(self, script: str):
        # Avoid blocking battery collection while a new window is loading.
        window = self._window
        if self._visible and window and window.events.loaded.is_set() and not window.events.closed.is_set():
            window.evaluate_js(script)

    def stop(self):
        with self._lock:
            self._stopped = True
            self._release()
