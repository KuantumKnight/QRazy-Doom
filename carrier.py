"""One ordinary QR message plus a lossless, high-resolution pixel layer."""

import io
import math
import re
import struct
import zlib

import numpy as np
import zxingcpp
from PIL import Image

from bundle import MIB, sha

SIGNATURE = b"\x89PNG\r\n\x1a\n"
HEADER = struct.Struct(">IIBBBBB")
FORMATS = {"dense": (16, 6, 8), "gray": (8, 0, 1)}  # bit depth, PNG color type, bytes/pixel
MAX_FILE = 48 * MIB
MAX_PAYLOAD = 24 * MIB
MESSAGE = re.compile(
    r"QRazy-Doom 1 / (Registered|Ultimate|Shareware|TEST) / (compact|stock) / (dense|gray)\n"
    r".+\nOffline: python extract.py ORIGINAL.png\n([0-9]{1,8}) bytes / SHA256 ([0-9a-f]{64})"
)


def message(edition, profile, mode, data):
    label = (
        "Synthetic test - no game data"
        if edition == "TEST"
        else "DOOM + Win64 engine in original PNG pixels"
    )
    if edition == "Shareware":
        label = "DOOM episode 1 + Win64 engine in PNG pixels"
    return (
        f"QRazy-Doom 1 / {edition} / {profile} / {mode}\n{label}\n"
        f"Offline: python extract.py ORIGINAL.png\n{len(data)} bytes / SHA256 {sha(data)}"
    )


def geometry(size, mode):
    if not 0 < size <= MAX_PAYLOAD:
        raise ValueError("Payload length out of range.")
    pixels = (size + 6) // 7 if mode == "dense" else size * 2
    # Fit the payload to the pixel, distributing fractional module widths by
    # nearest-neighbor sampling. The scanner tests favor ~5.4 px/module or
    # larger, with a cap on symbol density for downscaled previews.
    side = max(6 * 69, math.isqrt(pixels - 1) + 1)
    version = min(22, int((side / 5.4 - 17) / 4))
    modules = 17 + version * 4
    border = math.ceil(4 * side / modules)
    return side, border, version


def describe(path, png_size, size, mode):
    side, border, version = geometry(size, mode)
    width = side + 2 * border
    capacity = side * side * 7 if mode == "dense" else side * side // 2
    return (
        f"{path}: {width} x {width} px, {png_size:,} bytes, QR v{version}-Q ({mode})\n"
        f"Pixel payload: {size:,} of {capacity:,} bytes ({size / capacity:.2%} full)"
    )


def qr_mask(text, side, version):
    qr = zxingcpp.create_barcode(text, zxingcpp.BarcodeFormat.QRCode, ec_level="Q", version=version)
    matrix = np.asarray(qr.to_image(add_quiet_zones=False))
    if matrix.shape != (17 + 4 * version,) * 2:
        raise ValueError("QR module count mismatch.")
    mask = Image.fromarray(matrix).resize((side, side), Image.Resampling.NEAREST)
    return np.asarray(mask)


def encode_pixels(data, mask, mode):
    if mode == "gray":
        # Four data bits below the black/white high nibble.
        pixels = mask & 0xF0
        values = np.frombuffer(data, np.uint8)
        flat = pixels.reshape(-1)
        flat[: 2 * len(data) : 2] |= values >> 4
        flat[1 : 2 * len(data) : 2] |= values & 15
        return pixels

    # RGBA16, network byte order. Hold the two highest bits of RGB at
    # 00/11 for QR contrast and alpha at 11 (at least 75% opaque).
    # Four low bytes + four six-bit fields = seven bytes per pixel.
    rgba = np.zeros((mask.size, 8), np.uint8)
    rgba[:, :6:2] = mask.reshape(-1, 1) & 192
    rgba[:, 6] = 192
    words = np.frombuffer(data + bytes(-len(data) % 7), np.uint8).reshape(-1, 7)
    out = rgba[: len(words)]
    out[:, 1::2] = words[:, :4]
    a, b, c = words[:, 4:].T
    out[:, 0] |= a >> 2
    out[:, 2] |= ((a & 3) << 4) | (b >> 4)
    out[:, 4] |= ((b & 15) << 2) | (c >> 6)
    out[:, 6] |= c & 63
    return rgba.reshape(mask.shape + (8,))


def decode_pixels(pixels, size, mode):
    if mode == "gray":
        flat = pixels.reshape(-1)[: 2 * size]
        return ((flat[::2] << 4) | (flat[1::2] & 15)).tobytes()
    rgba = pixels.reshape(-1, 8)[: (size + 6) // 7]
    out = np.empty((len(rgba), 7), np.uint8)
    out[:, :4] = rgba[:, 1::2]
    a, b, c, d = (rgba[:, ::2] & 63).T
    out[:, 4] = (a << 2) | (b >> 4)
    out[:, 5] = (b << 4) | (c >> 2)
    out[:, 6] = (c << 6) | d
    return out.tobytes()[:size]


def chunk(tag, data):
    return (
        struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(data, zlib.crc32(tag)))
    )


def png_bytes(pixels, border, mode):
    # The small PNG subset keeps all 16 bits per channel. Pillow normalizes
    # RGBA16 to 8 bits when reading, so it is used only for the ordinary QR.
    depth, color, step = FORMATS[mode]
    side = len(pixels)
    width = side + 2 * border
    rows = np.full((width, 1 + width * step), 255, np.uint8)
    rows[:, 0] = 0  # PNG filter None on every row
    start = 1 + border * step
    rows[border : border + side, start : start + side * step] = pixels.reshape(side, -1)
    header = HEADER.pack(width, width, depth, color, 0, 0, 0)
    # Already-compressed payloads have very few useful short matches.
    encoder = zlib.compressobj(level=9, memLevel=9, strategy=zlib.Z_FILTERED)
    packed = encoder.compress(rows) + encoder.flush()
    return SIGNATURE + chunk(b"IHDR", header) + chunk(b"IDAT", packed) + chunk(b"IEND", b"")


def encode(data, profile, edition, mode):
    side, border, version = geometry(len(data), mode)
    text = message(edition, profile, mode, data)
    pixels = encode_pixels(data, qr_mask(text, side, version), mode)
    return png_bytes(pixels, border, mode)


def scan(image):
    """Read the public message using only a rendered view of the PNG."""
    if image.mode == "RGBA":
        background = Image.new("L", image.size, 255)
        background.paste(image.convert("L"), mask=image.getchannel("A"))
        image = background
    image.thumbnail((960, 960), Image.Resampling.BOX)
    result = zxingcpp.read_barcode(image, formats=zxingcpp.BarcodeFormat.QRCode)
    if not result:
        raise ValueError("Could not scan the QR. Use the original full-resolution PNG.")
    return result.bytes.decode("ascii")


def read_png(blob):
    # Read only the non-interlaced, unfiltered PNGs emitted above. Reject
    # changed geometry and cap the inflated length before image allocation.
    if not blob.startswith(SIGNATURE) or not 57 <= len(blob) <= MAX_FILE:
        raise ValueError("Expected the original lossless PNG.")
    if blob[8:16] != b"\0\0\0\rIHDR" or blob[37:41] != b"IDAT":
        raise ValueError("Unexpected PNG layout. Use the original unmodified PNG.")
    (length,) = struct.unpack_from(">I", blob, 33)
    if len(blob) != length + 57 or blob[-12:] != chunk(b"IEND", b""):
        raise ValueError("Truncated or modified PNG.")
    width, height, depth, color, compression, filtering, interlace = HEADER.unpack_from(blob, 16)
    mode = next((key for key, fmt in FORMATS.items() if fmt[:2] == (depth, color)), None)
    if not mode or height != width or compression or filtering or interlace:
        raise ValueError("Changed format. Resaving or converting the PNG can destroy game data.")
    step = FORMATS[mode][2]
    stride = 1 + width * step
    if not width or width * stride > 64 * MIB:
        raise ValueError("Invalid PNG dimensions.")
    with Image.open(io.BytesIO(blob)) as image:
        image.verify()
    inflater = zlib.decompressobj()
    data = inflater.decompress(memoryview(blob)[41 : 41 + length], width * stride + 1)
    if not inflater.eof or inflater.unused_data or len(data) != width * stride:
        raise ValueError("Invalid PNG pixel stream.")
    rows = np.frombuffer(data, np.uint8).reshape(width, stride)
    if rows[:, 0].any():
        raise ValueError("Changed PNG filters. Use the original image.")
    with Image.open(io.BytesIO(blob)) as image:
        text = scan(image)
    return text, mode, rows[:, 1:].reshape(width, width, step)


def decode(blob):
    try:
        text, mode, pixels = read_png(blob)
    except (OSError, SyntaxError, zlib.error, RuntimeError) as exc:
        raise ValueError(f"Damaged or unreadable PNG: {exc}") from exc
    match = MESSAGE.fullmatch(text)
    if not match:
        raise ValueError("This is not a QRazy-Doom v1 image.")
    edition, profile, expected_mode, length, digest = match.groups()
    size = int(length)
    side, border, _ = geometry(size, mode)
    if expected_mode != mode or side + 2 * border != len(pixels):
        raise ValueError("The image has been resized or converted. Supply the original PNG.")
    payload = decode_pixels(pixels[border:-border, border:-border], size, mode)
    if sha(payload) != digest or text != message(edition, profile, mode, payload):
        raise ValueError("QR payload checksum or label mismatch. Supply the original PNG.")
    return payload, profile, edition, mode
