"""Build a single self-contained QRazy-Doom image. No game files are fetched."""

import argparse
import io
import os
import tempfile
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import bundle
import carrier
import engine


def shareware_fixture(path):
    """Read the supplied DEICE disks as ZIP data. Never run the installer."""
    if path.stat().st_size > 8 * bundle.MIB:
        raise ValueError("Expected the original DOOM 1.9 shareware installer ZIP or DOOM1.WAD.")
    if path.suffix.lower() == ".wad":
        data = path.read_bytes()
    else:
        with ZipFile(path) as installer:
            disks = [installer.getinfo(f"DOOMS_19.{i}") for i in (1, 2)]
            if sum(disk.file_size for disk in disks) != 2_433_820:
                raise ValueError("Unexpected shareware disk lengths.")
            archive = b"".join(installer.read(disk) for disk in disks)
        with ZipFile(io.BytesIO(archive)) as package:
            if package.getinfo("DOOM1.WAD").file_size != 4_196_020:
                raise ValueError("Unexpected shareware WAD length.")
            data = package.read("DOOM1.WAD")
    if bundle.sha(data) != bundle.SHAREWARE_DIGEST:
        raise ValueError("Expected the DOOM 1.9 shareware IWAD.")
    return data


def prepare_engine(profile, rebuild=False):
    cached = engine.CACHE / f"{profile}.xz"
    if cached.is_file() and not rebuild:
        print(f"Using cached {profile} engine.", flush=True)
        packed = cached.read_bytes()
        raw, rest = bundle.decompress(packed, bundle.ENGINE_LIMIT)
        if rest:
            raise ValueError("Unexpected data in engine cache. Use --rebuild.")
        return packed, bundle.decode_engine(raw, profile)

    files = engine.load_engine(profile)
    raw = bundle.encode_files(files)
    print(f"Compressing {profile} engine ...", flush=True)
    packed = bundle.compress(raw, engine=True)
    if bundle.decode_engine(raw, profile, compiled_here=True) != files:
        raise ValueError("Unexpected files in engine release.")
    if profile == "compact":
        bundle.LOCAL_DIGEST.write_bytes(bundle.sha(raw).encode())
    cached.write_bytes(packed)
    return packed, files


def build(args):
    default = "demo.png" if args.demo else "doom.png"
    output = args.output or Path("shareware.png" if args.shareware_test else default)
    if output.suffix.lower() != ".png":
        raise ValueError("Choose a .png output path.")
    if output.exists() and not args.force:
        raise ValueError(f"{output} exists. Use --force to replace this PNG.")
    if args.demo:
        print("TEST ONLY: using synthetic data in place of the original WAD.")
        wad, edition = bundle.synthetic_data(), "TEST"
    elif args.shareware_test:
        wad, edition = shareware_fixture(args.shareware_test), "Shareware"
    else:
        if args.wad.stat().st_size > bundle.WAD_LIMIT:
            raise ValueError("This IWAD exceeds the 16 MiB DOOM 1 limit.")
        wad = args.wad.read_bytes()
        edition = bundle.wad_edition(wad)
        if edition == "Shareware":
            raise ValueError("This is episode 1 only. Use --shareware-test for a separate test image.")

    profile = args.engine
    if profile == "auto":
        profile = "compact" if (engine.CACHE / "compact.xz").is_file() or engine.toolchain() else "stock"
    packed_engine, files = prepare_engine(profile, args.rebuild)
    print("Compressing game data ...", flush=True)
    payload = packed_engine + bundle.compress(wad, fast=args.fast)
    blob = carrier.encode(payload, profile, edition, args.mode)

    # Every build must pass the same offline decoding path used by the player.
    recovered, actual_profile, actual_edition, mode = carrier.decode(blob)
    package = bundle.unpack(recovered, actual_profile, actual_edition)
    if package.files != {**files, package.data_name: wad} or (actual_profile, actual_edition, mode) != (
        profile,
        edition,
        args.mode,
    ):
        raise ValueError("Round-trip comparison failed. No image written.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        tmp.write(blob)
    try:
        if args.force:
            os.replace(temp, output)
        else:
            os.link(temp, output)
    finally:
        temp.unlink(missing_ok=True)
    package.report()
    print(f"Verified all {len(package.files)} files byte for byte.")
    print(carrier.describe(output, len(blob), len(payload), mode))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--wad", type=Path, help="Path to your registered or Ultimate DOOM.WAD")
    source.add_argument("--demo", action="store_true", help="Use synthetic data and write demo.png")
    source.add_argument(
        "--shareware-test", type=Path, help="Test episode 1 from 1_doom.zip or DOOM1.WAD"
    )
    parser.add_argument("-o", "--output", type=Path, help="Output PNG (default: doom.png)")
    parser.add_argument(
        "--engine",
        choices=["auto", "compact", "stock"],
        default="auto",
        help="Prefer a local MinGW build, otherwise use the official Win64 engine",
    )
    parser.add_argument(
        "--mode",
        choices=carrier.FORMATS,
        default="dense",
        help="Dense RGBA16 (default) or gray four-bit carrier",
    )
    parser.add_argument("--fast", action="store_true", help="Single-pass compression for development")
    parser.add_argument("--force", action="store_true", help="Replace an existing output PNG")
    parser.add_argument("--rebuild", action="store_true", help="Regenerate the compressed engine cache")
    try:
        build(parser.parse_args())
    except (OSError, RuntimeError, ValueError, BadZipFile, KeyError) as exc:
        parser.exit(1, f"Build failed: {exc}\n")


if __name__ == "__main__":
    main()
