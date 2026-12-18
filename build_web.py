"""Build a static scan-to-play site from a local DOOM archive or private IWAD."""

import argparse
import base64
import gzip
import io
import json
import math
import shutil
import struct
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from PIL import Image

import build
import carrier
import engine
from bundle import SHAREWARE_DIGEST, WAD_LIMIT, sha, wad_edition

PROJECT = Path(__file__).resolve().parent
PUBLIC = "https://kuantumknight.github.io/QRazy-Doom/"
ARCHIVE = "cacf0142b31ca1af00796b4a0339e07992ac5f21bc3f81e7532fe1b5e1b486e6"
RUNTIME = "https://raw.githubusercontent.com/islamMendjel/project-DOOMbr/e892222b66fd943bf196f285292aa15b98d89a5b/docs/engine/"
LOADER_HASH = "5dee50186df63248ddf2cc1ed8ad5f2c1fb04503845d0c4e6b7f608c6be38836"
WASM_HASH = "6366f83a58fe8596ce742a66dbf86871d315862c89c11e65b54935be03c7e6c4"
REVISION = "65e0d3ae2ffa604155eebd96ed40da6567bd08f4"
SOURCE = f"https://codeload.github.com/cloudflare/doom-wasm/zip/{REVISION}"
SOURCE_HASH = "c2d035e230ba78b9350c2f40b8ed9be555662ee5f3b0b56a429a787094be0e5b"


def segment(raw, entry):
    # Compute the three byte ranges at build time. The browser needs no general
    # ZIP parser, DOS installer or access to the player's filesystem.
    start = entry.header_offset
    name, extra = struct.unpack_from("<HH", raw, start + 26)
    return [start + 30 + name + extra, entry.compress_size, entry.compress_type]


def shareware(path):
    if path.stat().st_size != 2_450_688 or sha(raw := path.read_bytes()) != ARCHIVE:
        raise ValueError("Use the original local 1_doom.zip. This public build accepts shareware only.")
    build.shareware_fixture(path)
    with ZipFile(io.BytesIO(raw)) as outer:
        parts = [outer.getinfo(f"DOOMS_19.{i}") for i in (1, 2)]
        joined = b"".join(outer.read(part) for part in parts)
        with ZipFile(io.BytesIO(joined)) as inner:
            wad = segment(joined, inner.getinfo("DOOM1.WAD"))
        return raw, [segment(raw, entry) for entry in parts], wad


def private_game(path):
    if path.stat().st_size > WAD_LIMIT:
        raise ValueError("Expected a DOOM.WAD of at most 16 MiB.")
    data = path.read_bytes()
    edition = wad_edition(data)
    if edition == "Shareware":
        raise ValueError("Use the original 1_doom.zip for shareware.")
    return gzip.compress(data, compresslevel=9, mtime=0), {"edition": edition, "wadHash": sha(data)}


def geometry(length, version):
    # Use the quiet zone as light pixels. Reserve the three finder patterns
    # and their separators for pristine contrast, using only their low bytes.
    modules = 17 + 4 * version
    side = math.isqrt((length - 1) // 7) + 1
    while True:
        border = math.ceil(4 * side / (modules + 8))
        corner = math.ceil(8 * (side - 2 * border) / modules)
        if 7 * side**2 - 9 * corner**2 >= length:
            return side, border, corner
        side += 1


def make_qr(payload, url):
    # The camera reads the URL and the browser reads the pixels of this same file.
    version = 6 if len(url) <= 74 else 9 if len(url) <= 130 else 12
    side, border, corner = geometry(len(payload), version)
    mask = np.pad(carrier.qr_mask(url, side - 2 * border, version), border, constant_values=255)
    near = slice(border, border + corner)
    far = slice(side - border - corner, side - border)
    finders = np.zeros_like(mask, dtype=bool)
    finders[near, near] = finders[far, near] = finders[near, far] = True
    # Seven bytes per normal pixel, four per finder pixel in the same row order.
    used = np.ones((side, side, 7), dtype=bool)
    used[finders, 4:] = False
    words = np.zeros(used.shape, dtype=np.uint8)
    words[used] = np.frombuffer(payload.ljust(int(used.sum()), b"\0"), np.uint8)
    pixels = carrier.encode_pixels(words.tobytes(), mask, "dense")
    pixels[finders, :6:2] = mask[finders, None]
    pixels[finders, 6] = 255
    blob = carrier.png_bytes(pixels, 0, "dense")
    text, mode, recovered = carrier.read_png(blob)
    decoded = carrier.decode_pixels(recovered, side * side * 7, mode)
    original = np.frombuffer(decoded, np.uint8).reshape(used.shape)[used]
    if text != url or original[: len(payload)].tobytes() != payload:
        raise ValueError("Web QR failed verification.")
    with Image.open(io.BytesIO(blob)) as image:
        for size in (384, 192):
            if carrier.scan(image.resize((size, size))) != url:
                raise ValueError("Web QR failed preview scan.")
    return blob, side, border, corner


def site_url(base):
    parsed = urlsplit(base)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or "?" in base
        or "#" in base
        or "\\" in base
        or not base.isascii()
        or any(c.isspace() for c in base)
        or len(base) > 190
    ):
        raise ValueError("Use an HTTPS base URL of up to 190 characters without query or fragment.")
    return base.rstrip("/") + "/"


def prepare(path, base, *, private=False):
    url = site_url(base)
    if private:
        if url.lower() == PUBLIC.lower():
            raise ValueError(
                "Specify --base-url for your private HTTPS host. Keep the full game private."
            )
        archive, game = private_game(path)
    else:
        archive, disks, wad = shareware(path)
        game = {"edition": "Shareware", "disks": disks, "wad": wad, "wadHash": SHAREWARE_DIGEST}
    loader = engine.fetch("chocolate-doom.js", RUNTIME + "chocolate-doom.js", LOADER_HASH)
    wasm = engine.fetch("chocolate-doom.wasm", RUNTIME + "chocolate-doom.wasm", WASM_HASH)
    source = engine.fetch("doom-wasm-src.zip", SOURCE, SOURCE_HASH)
    compressed = gzip.compress(wasm.read_bytes(), compresslevel=9, mtime=0)
    payload = compressed + archive
    blob, side, border, corner = make_qr(payload, url)
    metadata = {
        "url": url,
        "digest": sha(payload),
        "side": side,
        "border": border,
        "corner": corner,
        "bytes": len(payload),
        "pngBytes": len(blob),
        "wasmBytes": len(compressed),
        **game,
        "integrity": "sha256-" + base64.b64encode(bytes.fromhex(LOADER_HASH)).decode(),
    }
    output = PROJECT / ("private-web" if private else "dist")
    output.mkdir(exist_ok=True)
    files = ["index.html", "player.js", "player.css", "controls.js", "credits.txt", "mark.svg", "masthead.svg"]
    for name in files:
        shutil.copyfile(PROJECT / "web" / name, output / name)
    shutil.copyfile(loader, output / "chocolate-doom.js")
    shutil.copyfile(source, output / "engine-source.zip")
    with ZipFile(source) as sources:
        (output / "COPYING.txt").write_bytes(sources.read(f"doom-wasm-{REVISION}/COPYING.md"))
    (output / "qr.png").write_bytes(blob)
    (output / ".nojekyll").write_bytes(b"")
    (output / "release.js").write_text(
        "window.release = " + json.dumps(metadata) + ";\n", encoding="ascii"
    )
    files += [
        "chocolate-doom.js",
        "engine-source.zip",
        "COPYING.txt",
        "qr.png",
        ".nojekyll",
        "release.js",
    ]
    if private:
        print(f"Private {game['edition']} build in private-web/ for {url}. Do not publish these files.")
    else:
        from build_offline import build as build_svg

        offline = build_svg(LOADER_HASH, SOURCE_HASH)
        shutil.copyfile(offline, output / offline.name)
        files.append(offline.name)
        with ZipFile(PROJECT / "QRazy-Doom-web.zip", "w", compression=ZIP_DEFLATED) as site:
            for name in files:
                site.write(output / name, name)
        print(f"Prepared dist/ and QRazy-Doom-web.zip for {url}")
    print(f"Web QR: {side} px square, {len(blob):,} bytes, game data and WebAssembly verified.")
    print("Local files only. The QR will lead to the game once the site is hosted.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--shareware", type=Path, default=Path("1_doom.zip"))
    source.add_argument(
        "--private-wad", type=Path, help="Full DOOM.WAD for a separate private site only"
    )
    parser.add_argument("--base-url", default=PUBLIC)
    args = parser.parse_args()
    try:
        prepare(args.private_wad or args.shareware, args.base_url, private=bool(args.private_wad))
    except (ValueError, RuntimeError, OSError) as exc:
        parser.exit(1, f"Web build failed: {exc}\n")
