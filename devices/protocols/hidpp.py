"""HID++ 2.0 long reports. Caller owns the device lock and error recovery."""
from core.device_base import drain_reports, require_write

LOGITECH_VID = 0x046D
FEAT_UNIFIED_BATTERY = 0x1004


def long_report(index: int, feature: int, function: int, software: int, params=None) -> list[int]:
    command = ((function & 0x0F) << 4) | (software & 0x0F)
    return [0x11, index, feature & 0xFF, command] + (list(params or []) + [0] * 16)[:16]


def exchange(dev, packet: list[int], *, attempts: int, timeout_ms: int) -> list[int] | None:
    drain_reports(dev, 64)
    require_write(dev.write(packet), len(packet))
    for _ in range(attempts):
        reply = dev.read(64, timeout_ms=timeout_ms)
        if not reply:
            return None
        if len(reply) >= 6 and reply[0] == 0x11 and reply[2] == 0xFF:
            return None
        if len(reply) >= 4 and reply[0] == 0x11 and reply[1:4] == packet[1:4]:
            return list(reply)
    return None
