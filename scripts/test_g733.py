"""Quick live hardware test for Logitech G733 HID++ 2.0 & AudioManager."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from devices.brands.logitech.g733 import LogitechG733


def main():
    g733 = LogitechG733.detect()
    if not g733:
        print("Logitech G733 HID++ interface not found!")
        return

    print("Found G733:", g733.get_info().to_dict())
    print("\nDiscovering HID++ 2.0 features...")
    feats = g733.discover_features()
    print(f"Found {len(feats)} feature(s):")
    for f in feats:
        print(" ", f)

    print("\nReading live state (battery, sidetone, audio)...")
    state = g733.get_state()
    print(json.dumps(state, indent=2, ensure_ascii=False))
    g733.close()


if __name__ == "__main__":
    main()
