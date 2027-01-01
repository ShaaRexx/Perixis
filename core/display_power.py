"""Windows display notifications. The callback only signals the existing worker."""
import ctypes as c
import logging
import uuid

DISPLAY = uuid.UUID("6fe69556-704a-47a0-8f24-c28d936fda47").bytes_le


class PowerEvent(c.Structure):
    _fields_ = [("guid", c.c_ubyte * 16), ("size", c.c_uint32), ("state", c.c_uint32)]


class DisplayPower:
    def __init__(self, changed):
        self.changed = changed
        self.handle = c.c_void_p()
        self.off = False

    def _receive(self, context, kind, data):
        if kind == 0x8013 and data:  # PBT_POWERSETTINGCHANGE
            event = data.contents
            if bytes(event.guid) == DISPLAY and event.size == 4 and event.state <= 2:
                off = event.state == 0
                if off != self.off:
                    self.off = off
                    self.changed()
        return 0

    def start(self):
        try:
            callback = c.WINFUNCTYPE(c.c_uint32, c.c_void_p, c.c_uint32, c.POINTER(PowerEvent))

            class Subscription(c.Structure):
                _fields_ = [("callback", callback), ("context", c.c_void_p)]

            self.subscription = Subscription(callback(self._receive), None)
            power = c.WinDLL("PowrProf")
            register = power.PowerSettingRegisterNotification
            register.argtypes = [c.c_void_p, c.c_uint32, c.c_void_p, c.POINTER(c.c_void_p)]
            register.restype = c.c_uint32
            self.unregister = power.PowerSettingUnregisterNotification
            self.unregister.argtypes = [c.c_void_p]
            self.unregister.restype = c.c_uint32
            result = register(DISPLAY, 2, c.byref(self.subscription), c.byref(self.handle))
            if result:
                logging.warning("Display notification registration returned %s", result)
        except (AttributeError, OSError):
            logging.warning("Display notifications unavailable")

    def stop(self):
        if self.handle.value and not self.unregister(self.handle):
            self.handle.value = None
