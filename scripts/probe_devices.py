"""Diagnostic script to inspect connected HID interfaces for target peripherals."""
import hid

TARGET_VIDS = {
    0x046D: "Logitech (G733)",
    0x093A: "PixArt / Wraith W1",
    0x258A: "Sino Wealth / Gamepower Keyboard",
}


def main():
    devices = hid.enumerate()
    print(f"Total HID interfaces found: {len(devices)}\n")

    for vid, label in TARGET_VIDS.items():
        matches = [d for d in devices if d["vendor_id"] == vid]
        print(f"=== {label} (VID: 0x{vid:04X}) — {len(matches)} interface(s) ===")
        for d in matches:
            print(
                f"  PID=0x{d['product_id']:04X} | "
                f"IF={d['interface_number']} | "
                f"UsagePage=0x{d['usage_page']:04X} | "
                f"Usage=0x{d['usage']:04X} | "
                f"Product={d['product_string']!r} | "
                f"Manuf={d['manufacturer_string']!r}"
            )
            print(f"    Path: {d['path']}")
        print()


if __name__ == "__main__":
    main()
