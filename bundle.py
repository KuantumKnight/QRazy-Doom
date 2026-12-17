"""Fixed-layout game bundles. No paths, commands or scripts are read from the QR."""

import hashlib
import lzma
import random
import struct
from dataclasses import dataclass
from pathlib import Path

MIB = 1 << 20
WAD_LIMIT = 16 * MIB
ENGINE_LIMIT = 24 * MIB
BASE = ["AUTHORS", "COPYING.md", "SDL2.dll", "SDL2_mixer.dll", "SDL2_net.dll", "chocolate-doom.exe"]
FILES = {
    "compact": sorted(BASE + ["SDL2-LICENSE.txt", "SDL2_mixer-LICENSE.txt", "SDL2_net-LICENSE.txt"]),
    "stock": sorted(
        BASE
        + [
            "SDL3.dll",
            "libFLAC.dll",
            "libfluidsynth-3.dll",
            "libgcc_s_seh-1.dll",
            "libglib-2.0-0.dll",
            "libgmodule-2.0-0.dll",
            "libgomp-1.dll",
            "libiconv-2.dll",
            "libintl-8.dll",
            "libmp3lame-0.dll",
            "libmpg123-0.dll",
            "libogg-0.dll",
            "libopus-0.dll",
            "libopusfile-0.dll",
            "libpcre2-8-0.dll",
            "libpng16-16.dll",
            "libportaudio.dll",
            "libreadline8.dll",
            "libsamplerate-0.dll",
            "libsndfile-1.dll",
            "libstdc++-6.dll",
            "libtermcap-0.dll",
            "libvorbis-0.dll",
            "libvorbisenc-2.dll",
            "libvorbisfile-3.dll",
            "libwavpack-1.dll",
            "libwinpthread-1.dll",
            "libxmp.dll",
            "zlib1.dll",
        ]
    ),
}
STOCK_DIGEST = "f64ee753d47e75d6e463650268606be2f46a7f50a3638c62983bedc04934fdaf"
COMPACT_LIBS = "8b1f5e282f8531c6945aa5d1b5f8160d0afc6b32b4eaff38d600141d624ffa8c"
COMPACT_DIGEST = "d3cf9d541bbf5801a681751011cc931491c7c576610d118f775946880604ff3e"
LOCAL_DIGEST = Path(__file__).resolve().parent / ".cache" / "local-engine.sha256"
SHAREWARE_DIGEST = "1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def wad_directory(data, magic=b"IWAD"):
    if not 12 <= len(data) <= WAD_LIMIT or data[:4] != magic:
        raise ValueError("Expected an original DOOM.WAD (IWAD, maximum 16 MiB).")
    count, offset = struct.unpack_from("<II", data, 4)
    if count > 65535 or offset < 12 or offset + count * 16 > len(data):
        raise ValueError("Invalid IWAD directory.")
    entries = list(struct.iter_unpack("<II8s", data[offset : offset + 16 * count]))
    for pos, size, _ in entries:
        if size and pos + size > len(data):
            raise ValueError("An IWAD entry extends past the file.")
    return offset, entries


def group_resources(data, *, restore=False):
    """Reorder related resources for compression using the original directory.

    Every byte between successive resource starts travels with that resource,
    including alignment padding. Shared offsets are moved only once.
    """
    end, entries = wad_directory(data, b"QRW1" if restore else b"IWAD")
    names = {pos: name for pos, size, name in entries if size and 12 <= pos < end}
    starts = sorted(names)
    if not starts:
        return b"IWAD" + data[4:] if restore else data
    spans = list(zip(starts, starts[1:] + [end], strict=True))
    spans.sort(key=lambda span: (names[span[0]], span[1] - span[0]))
    output = bytearray(data)
    output[:4] = b"IWAD" if restore else b"QRW1"
    cursor = starts[0]
    for start, stop in spans:
        next_cursor = cursor + stop - start
        if restore:
            output[start:stop] = data[cursor:next_cursor]
        else:
            output[cursor:next_cursor] = data[start:stop]
        cursor = next_cursor
    return bytes(output)


def wad_edition(data):
    """Check directory bounds, map structures and campaign completeness."""
    _, entries = wad_directory(data)
    names = [name.rstrip(b"\0").upper() for _, _, name in entries]
    markers = {name: i for i, name in enumerate(names)}
    if b"E2M1" not in markers or b"E3M1" not in markers:
        if sha(data) == SHAREWARE_DIGEST:
            return "Shareware"
        raise ValueError(
            "Full registered or Ultimate DOOM.WAD required. Shareware and DOOM II don't qualify."
        )
    episodes = 4 if any(n.startswith(b"E4M") for n in names) else 3
    structure = b"THINGS LINEDEFS SIDEDEFS VERTEXES SEGS SSECTORS NODES SECTORS REJECT BLOCKMAP".split()
    for episode in range(1, episodes + 1):
        for number in range(1, 10):
            name = f"E{episode}M{number}"
            i = markers.get(name.encode())
            if i is None or names[i + 1 : i + 11] != structure:
                raise ValueError(f"Missing or incomplete DOOM map {name}.")
    if not {b"PLAYPAL", b"COLORMAP", b"PNAMES", b"TEXTURE1", b"D_E1M1", b"DSPISTOL"} <= markers.keys():
        raise ValueError("Missing required original game resources.")
    return "Ultimate" if episodes == 4 else "Registered"


def synthetic_data():
    # Reproducible mixed-entropy fixture with the length of the Ultimate Doom 1.9 IWAD.
    seed = random.Random(1993).randbytes(3_000_000)
    return (seed * 5)[:12_408_292]


def encode_files(files):
    return b"".join(struct.pack("<I", len(data)) + data for _, data in sorted(files.items()))


def decode_engine(raw, profile, *, compiled_here=False):
    files = {}
    offset = 0
    for name in FILES[profile]:
        if offset + 4 > len(raw):
            raise ValueError("Missing engine file.")
        (size,) = struct.unpack_from("<I", raw, offset)
        offset += 4
        if size == 0 or offset + size > len(raw):
            raise ValueError(f"Invalid length for {name}.")
        files[name] = raw[offset : offset + size]
        offset += size
    if offset != len(raw):
        raise ValueError("Trailing data in engine.")
    if profile == "stock":
        if sha(raw) != STOCK_DIGEST:
            raise ValueError("Engine does not match the official Win64 release.")
    else:
        libs = {k: v for k, v in files.items() if k != "chocolate-doom.exe"}
        if sha(encode_files(libs)) != COMPACT_LIBS:
            raise ValueError("Compact dependencies do not match the pinned SDL releases.")
        if not files["chocolate-doom.exe"].startswith(b"MZ"):
            raise ValueError("Invalid compact executable.")
        # A checksum printed on the QR alone would let an altered executable
        # vouch for itself. Only trust our reference build or this PC's build.
        digest = sha(raw)
        if (
            not compiled_here
            and digest != COMPACT_DIGEST
            and (not LOCAL_DIGEST.is_file() or LOCAL_DIGEST.read_bytes() != digest.encode())
        ):
            raise ValueError("Unrecognized engine. Use the PC that compiled it or the stock build.")
    return files


def compress(data, *, engine=False, fast=False):
    """Try LZMA2 models independently for native code and for game resources."""
    choices = [(data, 3, 2)]
    if not fast and not engine and data.startswith(b"IWAD"):
        choices.append((data, 4, 1))
        grouped = group_resources(data)
        if grouped != data:
            choices.append((grouped, 4, 1))
    # A dictionary larger than the entire input only wastes RAM.
    dictionary = 1 << max(16, (len(data) - 1).bit_length())
    best = None
    for source, lc, pb in choices:
        filters = [{"id": lzma.FILTER_X86}] if engine else []
        filters.append(
            {
                "id": lzma.FILTER_LZMA2,
                "lc": lc,
                "pb": pb,
                "preset": 4 if fast else 9 | lzma.PRESET_EXTREME,
                "dict_size": min(dictionary, (4 if fast else 32) * MIB),
            }
        )
        candidate = lzma.compress(source, filters=filters, check=lzma.CHECK_CRC32)
        if best is None or len(candidate) < len(best):
            best = candidate
    return best


def decompress(data, limit):
    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=48 * MIB)
    try:
        raw = decoder.decompress(data, max_length=limit + 1)
    except lzma.LZMAError as exc:
        raise ValueError("Invalid compressed stream.") from exc
    if len(raw) > limit or not decoder.eof:
        raise ValueError("Oversized or truncated compressed stream.")
    return raw, decoder.unused_data


@dataclass
class Bundle:
    profile: str
    edition: str
    files: dict[str, bytes]
    engine_size: int
    packed_size: int

    @property
    def data_name(self):
        if self.edition == "Shareware":
            return "DOOM1.WAD"
        return "SYNTHETIC.bin" if self.edition == "TEST" else "DOOM.WAD"

    def report(self):
        total = sum(map(len, self.files.values()))
        data = self.files[self.data_name]
        print(
            f"Chocolate Doom 3.1.1 ({self.profile}, Windows x64): "
            f"{total - len(data):,} -> {self.engine_size:,} bytes"
        )
        print(f"{self.data_name}: {len(data):,} -> {self.packed_size - self.engine_size:,} bytes")
        print(
            f"Combined: {total:,} -> {self.packed_size:,} bytes ({1 - self.packed_size / total:.1%} smaller)"
        )
        print(f"{self.data_name} SHA-256: {sha(data)}")
        print(f"Engine EXE SHA-256: {sha(self.files['chocolate-doom.exe'])}")
        if self.edition == "TEST":
            print("TEST ONLY: synthetic data. No DOOM campaign is included.")
        elif self.edition == "Shareware":
            print("DOOM 1.9 SHAREWARE: first episode only (9 maps).")
        else:
            print(
                f"{self.edition} DOOM: {36 if self.edition == 'Ultimate' else 27} map structures checked."
            )

    def extract(self, directory: Path):
        # An existing directory could contain a link or an unrelated installation.
        directory.mkdir(parents=True, exist_ok=False)
        for name, data in self.files.items():
            with (directory / name).open("xb") as out:
                out.write(data)


def unpack(payload, profile, edition):
    raw, compressed_wad = decompress(payload, ENGINE_LIMIT)
    files = decode_engine(raw, profile)
    wad, rest = decompress(compressed_wad, WAD_LIMIT)
    if wad.startswith(b"QRW1"):
        wad = group_resources(wad, restore=True)
    if rest:
        raise ValueError("Unexpected data after game bundle.")
    if edition == "TEST":
        if wad != synthetic_data():
            raise ValueError("Unexpected test fixture.")
    elif wad_edition(wad) != edition:
        raise ValueError("The edition and the IWAD do not match.")
    package = Bundle(profile, edition, files, len(payload) - len(compressed_wad), len(payload))
    files[package.data_name] = wad
    return package
