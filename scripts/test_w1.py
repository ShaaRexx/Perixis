"""Quick live hardware test for Wraith W1 Freestyle (PixArt 8K)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from devices.brands.wraith.w1 import WraithW1


def main():
    w1 = WraithW1.detect()
    if not w1:
        print("Wraith W1 (0x093A:0x522C UsagePage 0xFF05) not found!")
        return

    print("Found W1:", w1.get_info().to_dict())
    state = w1.get_state()
    print(json.dumps(state, indent=2, ensure_ascii=False))
    w1.close()


if __name__ == "__main__":
    main()
