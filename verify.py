"""Check an original QRazy-Doom PNG and verify its entire contents offline."""

import argparse
from pathlib import Path

import bundle
import carrier


def check(path):
    if path.stat().st_size > carrier.MAX_FILE:
        raise ValueError("PNG exceeds the maximum supported size.")
    image = path.read_bytes()
    payload, profile, edition, mode = carrier.decode(image)
    package = bundle.unpack(payload, profile, edition)
    print(carrier.describe(path, len(image), len(payload), mode))
    package.report()
    print(f"OK: scanned QR, checked SHA-256 and decoded {len(package.files)} files.")
    return package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("png", type=Path)
    parser.add_argument("--wad", type=Path, help="Additionally compare with the original WAD")
    args = parser.parse_args()
    try:
        package = check(args.png)
        if args.wad:
            if package.edition == "TEST" or args.wad.read_bytes() != package.files[package.data_name]:
                raise ValueError("Image does not contain this WAD.")
            print(f"{package.data_name} is byte-for-byte identical.")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Verification failed: {exc}\n")


if __name__ == "__main__":
    main()
