"""Recover a locally built QRazy-Doom image offline. Never launches programs."""

import argparse
from pathlib import Path

from verify import check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("png", type=Path)
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("extracted"),
        help="New folder for the recovered files (default: extracted)",
    )
    args = parser.parse_args()
    try:
        package = check(args.png)
        package.extract(args.output)
    except FileExistsError:
        parser.exit(1, "Output exists. Choose a new folder with --output.\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Extraction failed: {exc}\n")
    print(f"Recovered files in {args.output.resolve()}")
    if package.edition != "TEST":
        print("If this is your own image, open chocolate-doom.exe in that folder to play.")


if __name__ == "__main__":
    main()
