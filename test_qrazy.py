"""Local tests. No network, compiler, WAD or game installation required."""

import gzip
import io
import json
import random
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

import build
import build_web
import bundle
import carrier
import engine
import verify


def directory_fixture(episodes):
    # Zero-length directory records only. No level or asset contents.
    entries = b"PLAYPAL COLORMAP PNAMES TEXTURE1 D_E1M1 DSPISTOL".split()
    for episode in range(1, episodes + 1):
        for number in range(1, 10):
            entries.append(f"E{episode}M{number}".encode())
            entries.extend(
                b"THINGS LINEDEFS SIDEDEFS VERTEXES SEGS SSECTORS NODES SECTORS REJECT BLOCKMAP".split()
            )
    return struct.pack("<4sII", b"IWAD", len(entries), 12) + b"".join(
        struct.pack("<II8s", 0, 0, name) for name in entries
    )


class ImageTests(unittest.TestCase):
    def test_round_trip(self):
        for mode in carrier.FORMATS:
            for size in [1, 7, 8, 1_283_421]:
                with self.subTest(mode=mode, size=size):
                    payload = random.Random(size).randbytes(size)
                    image = carrier.encode(payload, "compact", "TEST", mode)
                    self.assertEqual(carrier.decode(image), (payload, "compact", "TEST", mode))
                    side, border, version = carrier.geometry(size, mode)
                    self.assertGreaterEqual(border * (17 + 4 * version), 4 * side)
                    with Image.open(io.BytesIO(image)) as decoded:
                        self.assertEqual(decoded.size, (side + 2 * border,) * 2)
                        self.assertNotIn("http", carrier.scan(decoded))

    def test_size_is_minimal(self):
        size = 3_970_528
        for mode, bits in [("dense", 56), ("gray", 4)]:
            side, _, _ = carrier.geometry(size, mode)
            self.assertLess((side - 1) ** 2 * bits, size * 8)
            self.assertGreaterEqual(side**2 * bits, size * 8)

    def test_corrupt_payload_with_valid_png_crc(self):
        image = carrier.encode(b"abc", "compact", "TEST", "dense")
        _, mode, pixels = carrier.read_png(image)
        _, border, _ = carrier.geometry(3, mode)
        inner = pixels[border:-border, border:-border].copy()
        inner[0, 0, 1] ^= 1
        with self.assertRaisesRegex(ValueError, "checksum"):
            carrier.decode(carrier.png_bytes(inner, border, mode))

    def test_invalid_containers(self):
        image = carrier.encode(b"abcd", "stock", "TEST", "dense")
        resized = io.BytesIO()
        with Image.open(io.BytesIO(image)) as decoded:
            decoded.resize((300, 300)).save(resized, "PNG")
        for bad in [
            b"abc",
            image[:-2],
            image + b"extra",
            resized.getvalue(),
            image[:51] + bytes([image[51] ^ 1]) + image[52:],
        ]:
            with self.assertRaises(ValueError):
                carrier.decode(bad)


class WebTests(unittest.TestCase):
    def test_web_address(self):
        self.assertEqual(build_web.site_url("https://example.org/play"), "https://example.org/play/")
        for bad in ("http://example.org", "https://a@b", "https://site/p?q", "https://site/#qr", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                build_web.site_url(bad)

    def test_public_and_private_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            wad = Path(folder) / "DOOM.WAD"
            for episodes, edition in [(3, "Registered"), (4, "Ultimate")]:
                data = directory_fixture(episodes)
                wad.write_bytes(data)
                with self.assertRaisesRegex(ValueError, "shareware only"):
                    build_web.shareware(wad)
                with self.assertRaisesRegex(ValueError, "private HTTPS host"):
                    build_web.prepare(wad, build_web.PUBLIC, private=True)
                packed, meta = build_web.private_game(wad)
                self.assertEqual(gzip.decompress(packed), data)
                self.assertEqual(meta, {"edition": edition, "wadHash": bundle.sha(data)})

    def test_web_pixel_layout(self):
        length = 650_721
        data = random.Random(1993).randbytes(length)
        for suffix in ("", "abc" * 24, "abc" * 50):
            url = build_web.site_url("https://example.org/" + suffix)
            image, side, border, corner = build_web.make_qr(data, url)
            self.assertGreaterEqual(7 * side**2 - 9 * corner**2, length)
            self.assertEqual(carrier.read_png(image)[0], url)
            with Image.open(io.BytesIO(image)) as qr:
                self.assertEqual(qr.getpixel((border, border)), (0, 0, 0, 255))

    @unittest.skipUnless(Path("QRazy-Doom-web.zip").is_file(), "Build the public web player first")
    def test_public_release(self):
        with ZipFile("QRazy-Doom-web.zip") as archive:
            self.assertEqual(archive.read("QRazy-Doom.svg"), Path("offline/QRazy-Doom.svg").read_bytes())
            for name in archive.namelist():
                self.assertNotIn("/", name)
                self.assertFalse(name.lower().endswith((".wad", ".wasm", ".exe")))
                self.assertEqual(archive.read(name), (Path("dist") / name).read_bytes())
            raw = archive.read("release.js").decode("ascii").strip()
            release = json.loads(raw.removeprefix("window.release = ").removesuffix(";"))
            self.assertEqual(release["edition"], "Shareware")
            self.assertEqual(release["wadHash"], bundle.SHAREWARE_DIGEST)
            self.assertEqual(bundle.sha(archive.read("chocolate-doom.js")), build_web.LOADER_HASH)
            self.assertEqual(bundle.sha(archive.read("engine-source.zip")), build_web.SOURCE_HASH)
            self.assertEqual(carrier.read_png(archive.read("qr.png"))[0], release["url"])


class BundleTests(unittest.TestCase):
    @unittest.skipUnless(
        Path("1_doom.zip").is_file() and Path("shareware.png").is_file(),
        "optional local episode 1 image and installer",
    )
    def test_episode_recovery_offline(self):
        with patch("socket.socket", side_effect=AssertionError("network access")):
            payload, profile, edition, _ = carrier.decode(Path("shareware.png").read_bytes())
            self.assertEqual(edition, "Shareware")
            recovered = bundle.unpack(payload, profile, edition)
            self.assertEqual(recovered.files["DOOM1.WAD"], build.shareware_fixture(Path("1_doom.zip")))

    @unittest.skipUnless(Path("1_doom.zip").is_file(), "optional local DOOM 1.9 shareware archive")
    def test_shareware_cannot_be_labeled_full(self):
        data = build.shareware_fixture(Path("1_doom.zip"))
        self.assertEqual(bundle.wad_edition(data), "Shareware")
        with tempfile.TemporaryDirectory() as temp:
            wad = Path(temp) / "DOOM.WAD"
            wad.write_bytes(data)
            with (
                patch("sys.argv", ["build.py", "--wad", str(wad), "-o", str(wad.with_suffix(".png"))]),
                patch("sys.stderr", new_callable=io.StringIO) as stderr,
                self.assertRaises(SystemExit),
            ):
                build.main()
            self.assertIn("episode 1 only", stderr.getvalue())
            self.assertFalse(wad.with_suffix(".png").exists())

    @unittest.skipUnless(Path("DOOM.WAD").is_file(), "optional local full DOOM.WAD")
    def test_local_full_campaign(self):
        data = Path("DOOM.WAD").read_bytes()
        self.assertIn(bundle.wad_edition(data), ("Registered", "Ultimate"))
        compressed = bundle.compress(data, fast=True)
        self.assertEqual(bundle.decompress(compressed, bundle.WAD_LIMIT), (data, b""))

    def test_wad_directory(self):
        self.assertEqual(bundle.wad_edition(directory_fixture(3)), "Registered")
        self.assertEqual(bundle.wad_edition(directory_fixture(4)), "Ultimate")
        valid = directory_fixture(4)
        for invalid in (
            directory_fixture(1),
            valid[:22],
            b"PWAD" + valid[4:],
            valid.replace(b"E4M9", b"xxxx"),
            valid.replace(b"D_E1M1", b"xxxxxx"),
        ):
            with self.assertRaises(ValueError):
                bundle.wad_edition(invalid)

    def test_grouping_preserves_gaps_duplicates_and_directory(self):
        resources = b"\xff\x00one+two+THREE!!"
        entries = [(14, 3, b"Z"), (18, 3, b"A"), (18, 3, b"A"), (22, 5, b"Z"), (0, 0, b"END")]
        wad = struct.pack("<4sII", b"IWAD", len(entries), 12 + len(resources)) + resources
        wad += b"".join(struct.pack("<II8s", *entry) for entry in entries) + b"tail"
        grouped = bundle.group_resources(wad)
        self.assertNotEqual(grouped[12:19], wad[12:19])
        self.assertEqual(bundle.group_resources(grouped, restore=True), wad)

    def test_bounded_lzma_and_truncation(self):
        data = b"wire test" * 1234
        compressed = bundle.compress(data)
        self.assertEqual(bundle.decompress(compressed + b"tail", len(data)), (data, b"tail"))
        with self.assertRaises(ValueError):
            bundle.decompress(compressed, len(data) - 1)
        with self.assertRaises(ValueError):
            bundle.decompress(compressed[:-1], len(data))

    def test_unknown_engine_rejected(self):
        files = dict.fromkeys(bundle.FILES["stock"], b"test")
        with self.assertRaisesRegex(ValueError, "official"):
            bundle.decode_engine(bundle.encode_files(files), "stock")

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "game"
            package = bundle.Bundle("compact", "TEST", {"SYNTHETIC.bin": b"abc"}, 0, 3)
            package.extract(directory)
            self.assertEqual((directory / "SYNTHETIC.bin").read_bytes(), b"abc")
            with self.assertRaises(FileExistsError):
                package.extract(directory)

    def test_software_download_hash(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(engine, "CACHE", Path(temp)):
            (Path(temp) / "bad.zip").write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                engine.fetch("bad.zip", "", "0" * 64)

    def test_end_to_end_fixture(self):
        # Exercise the actual --wad branch without needing to redistribute software.
        files = dict.fromkeys(bundle.FILES["stock"], b"fixture")
        encoded = bundle.encode_files(files)
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(bundle, "STOCK_DIGEST", bundle.sha(encoded)),
            patch.object(engine, "CACHE", Path(temp)),
            patch.object(engine, "load_engine", return_value=files),
        ):
            path = Path(temp)
            wad = path / "DOOM.WAD"
            wad.write_bytes(directory_fixture(4))
            png = path / "result.png"
            with (
                patch("sys.argv", ["build.py", "--wad", str(wad), "-o", str(png), "--engine", "stock"]),
                patch("sys.stdout", new_callable=io.StringIO),
            ):
                build.main()
                package = verify.check(png)
            package.extract(path / "out")
            self.assertEqual((path / "out/DOOM.WAD").read_bytes(), wad.read_bytes())
            self.assertEqual(package.files, {**files, "DOOM.WAD": wad.read_bytes()})


if __name__ == "__main__":
    unittest.main()
