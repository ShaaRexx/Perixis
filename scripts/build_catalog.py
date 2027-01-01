"""Compile per-brand source files into the existing release/live catalog format."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from core.catalog_updater import _parse_catalog

SOURCE = ROOT / "devices" / "catalog"
BUNDLE = SOURCE.with_suffix(".json")


def compile_catalog(source: Path = SOURCE) -> dict:
    version = int((source / "version.txt").read_text(encoding="utf-8"))
    ordered = {}
    for path in sorted(source.glob("*.json")):
        entries = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"Expected an array of devices in {path.name}")
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError(f"Invalid device in {path.name}")
            order = entry.pop("order", None)
            if type(order) is not int or order <= 0 or order in ordered:
                raise ValueError(f"Invalid or duplicate order {order!r} in {path.name}")
            ordered[order] = entry
    data = {"version": version, "devices": [ordered[key] for key in sorted(ordered)]}
    return _parse_catalog(serialize(data))


def serialize(data: dict) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the bundled catalog without writing")
    args = parser.parse_args()
    data = compile_catalog()
    previous = json.loads(BUNDLE.read_bytes()) if BUNDLE.exists() else None
    if previous == data:
        return
    if args.check:
        parser.error("Stale devices/catalog.json. Run python scripts/build_catalog.py")
    if previous and data["version"] <= previous["version"]:
        parser.error("Increment devices/catalog/version.txt before publishing changed entries")
    BUNDLE.write_bytes(serialize(data))


if __name__ == "__main__":
    main()
