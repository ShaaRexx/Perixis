"""HID++ 2.0 capability decoders. No device I/O or fallback assumptions.

Reference layouts: Solaar lib/logitech_receiver/settings_templates.py
(AdjustableDpi, ReportRate, ExtendedReportRate), libratbag src/hidpp20.c.
"""

EXTENDED_RATES = (125, 250, 500, 1000, 2000, 4000, 8000)


def rate_codes(reply, extended):
    """Map advertised Hz to the exact wire value. Legacy flags mean 1–8 ms."""
    if not reply or len(reply) < (6 if extended else 5):
        return {}
    if extended:
        mask = (reply[4] << 8) | reply[5]
        return {hz: i for i, hz in enumerate(EXTENDED_RATES) if mask & (1 << i)}
    return {round(1000 / ms): ms for ms in range(8, 0, -1) if reply[4] & (1 << (ms - 1))}


def dpi_choices(reply):
    """Sensor 0, then big-endian values or start, 0xe000|step, end."""
    if not reply or len(reply) < 7 or reply[4] != 0:
        return ()
    values = []
    step = None
    for i in range(5, min(20, len(reply)) - 1, 2):
        word = (reply[i] << 8) | reply[i + 1]
        if word == 0:
            break
        if word >= 0xe000:
            if not values or step or word == 0xe000:
                return ()
            step = word & 0x1fff
            continue
        if values and word <= values[-1]:
            return ()
        if step:
            distance = word - values[-1]
            if distance % step or len(values) + distance // step > 4096:
                return ()
            values.extend(range(values[-1] + step, word + 1, step))
            step = None
        else:
            values.append(word)
    return () if step else tuple(values)
