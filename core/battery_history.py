"""Bounded local discharge history from the existing battery monitor. No HID I/O."""
from __future__ import annotations

import copy
import json
import logging
import threading
import time
from pathlib import Path

from core.config_manager import write_json_atomic


class BatteryHistory:
    """Only count intervals bracketed by consecutive valid readings."""

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        self.rows = {}
        self.previous = {}
        self.dirty = False
        self.last_save = 0
        if path.is_file():
            try:
                if path.stat().st_size > 2_000_000:
                    raise ValueError("History too large")
                rows = json.loads(path.read_text(encoding="utf-8"))
                for key, row in rows.items():
                    if (isinstance(row.get("name"), str) and type(row.get("seconds")) is int
                            and isinstance(row.get("points"), list) and row["points"]
                            and all(type(t) is int and type(p) is int and 0 <= p <= 100
                                    and type(c) is bool for t, p, c in row["points"])
                            and all(type(s) is int and 0 <= s <= 86400 and type(d) is int
                                    and 1 <= d <= 100 for s, d in row["rates"])):
                        self.rows[key] = row
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                logging.warning("Ignoring invalid battery history")

    @staticmethod
    def estimate(row, percent):
        if not row or percent is None:
            return None
        duration = sum(seconds for seconds, _ in row["rates"])
        drop = sum(delta for _, delta in row["rates"])
        if duration < 1800 or drop < 5:
            return None
        return round(duration * percent / (60 * drop))

    def record(self, batteries, now=None):
        now = int(time.time() if now is None else now)
        completed = []
        with self.lock:
            active = {}
            for bat in batteries:
                pct = bat.get("percent")
                if not bat.get("available") or type(pct) not in (float, int) or not 0 <= pct <= 100:
                    continue
                key, pct, charging = bat["id"], round(pct), bool(bat.get("charging"))
                row = self.rows.setdefault(key, {"seconds": 0, "points": [], "rates": []})
                row["name"] = bat["name"]
                points = row["points"]
                prev = self.previous.get(key)
                anchor = (now, pct)
                if prev and 0 < now - prev[0] <= 65:
                    last, level, was_charging, start, high = prev
                    if (was_charging or charging) and level < 100 and pct == 100:
                        completed.append(key)
                    if not charging and not was_charging and pct <= level:
                        row["seconds"] += now - last
                        if pct == high:
                            anchor = (start, high)
                        elif 0 < high - pct <= 10 and 60 <= now - start <= 86400:
                            row["rates"] = (row["rates"] + [[now - start, high - pct]])[-40:]
                elif prev and prev[0] == now and prev[1:3] == (pct, charging):
                    anchor = prev[3:]
                if charging or (points and pct > points[-1][1] + 5):
                    row["seconds"] = 0
                active[key] = (now, pct, charging, *anchor)
                if not points or points[-1][1:] != [pct, charging] or now - points[-1][0] >= 900:
                    points.append([now, pct, charging])
                    del points[:-128]
                bat["remaining_min"] = None if charging else self.estimate(row, pct)
                self.dirty = True
            self.previous = active
            while len(self.rows) > 32:
                del self.rows[min(self.rows, key=lambda k: self.rows[k]["points"][-1][0])]
        if now - self.last_save >= 300:
            self.flush(now)
        return completed

    def flush(self, now=None):
        with self.lock:
            if self.dirty:
                self.last_save = int(time.time() if now is None else now)
                try:
                    write_json_atomic(self.path, self.rows)
                    self.dirty = False
                except OSError:
                    logging.warning("Could not save battery history")

    def remaining(self, key, battery):
        if not battery.get("available") or battery.get("charging"):
            return None
        with self.lock:
            return self.estimate(self.rows.get(key), battery.get("percent"))

    def summary(self):
        with self.lock:
            return [dict(id=key, name=row["name"], seconds=row["seconds"],
                         points=copy.deepcopy(row["points"][-32:]), available=key in self.previous,
                         remaining_min=self.estimate(row, row["points"][-1][1])
                         if key in self.previous and not row["points"][-1][2] else None)
                    for key, row in self.rows.items()]
