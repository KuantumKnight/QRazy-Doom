"""Build one binary (black/white) QR. Every byte needed at runtime is in its text."""

import argparse
import base64
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from urllib.parse import quote, unquote

import zxingcpp as zx
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from build import shareware_fixture
from bundle import wad_directory

HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT, UNIT = 76, 48, 64
LEFT, TOP = -880, -1904
LIMIT = 2953


def extract(wad):
    entries = wad_directory(wad)[1]
    lumps = {key.rstrip(b"\0"): wad[pos : pos + size] for pos, size, key in entries}
    first = next(i for i, e in enumerate(entries) if e[2].rstrip(b"\0") == b"E1M1")
    level = {
        key.rstrip(b"\0"): wad[pos : pos + size] for pos, size, key in entries[first : first + 11]
    }

    def read(name, fmt):
        return list(struct.iter_unpack("<" + fmt, level[name]))

    vertices = read(b"VERTEXES", "hh")
    lines = read(b"LINEDEFS", "7H")
    sectors = read(b"SECTORS", "hh22x")
    sides = read(b"SIDEDEFS", "28xH")
    things = read(b"THINGS", "hhHHH")

    # Scan-convert E1M1. The first edge to the right identifies the sector
    # containing each sample. Flatten the doors and exclude the lower courtyard.
    grid = []
    for row in range(HEIGHT):
        y = TOP - UNIT * (row + 0.5)
        hits = []
        for a, b, flags, action, tag, right, left in lines:
            x0, y0 = vertices[a]
            x1, y1 = vertices[b]
            if (y0 <= y) != (y1 <= y):
                hits.append((x0 + (x1 - x0) * (y - y0) / (y1 - y0), left if y1 > y0 else right))
        hits.sort()
        for col in range(WIDTH):
            x = LEFT + UNIT * (col + 0.5)
            side = next((s for cut, s in hits if cut > x), 65535)
            open_tile = side != 65535 and sectors[sides[side][0]][0] >= -48
            grid.append("0" if open_tile else "1")

    def tile(x, y, *_):
        return (x - LEFT) // UNIT, (TOP - y) // UNIT

    spawn = tile(*next(t for t in things if t[3] == 1))
    a, b = next((vertices[a], vertices[b]) for a, b, _, action, *_ in lines if action == 11)
    goal = tile(max(a[0], b[0]) + 32, (a[1] + b[1]) // 2)
    monsters = [
        (*tile(*t), int(t[3] == 3001))
        for t in things
        if t[3] in (3001, 3004, 9) and t[4] & 2 and not t[4] & 16
    ]
    return "".join(grid), spawn, goal, monsters, lumps


def sprite(lumps, name, width, height):
    """Decode just the opaque column runs of a supplied DOOM picture."""
    data = lumps[name]
    w, h, _, _ = struct.unpack_from("<hhhh", data)
    palette = lumps[b"PLAYPAL"]
    pixels = [[0] * w for _ in range(h)]
    for x, pos in enumerate(struct.unpack_from(f"<{w}I", data, 8)):
        while data[pos] != 255:
            y, length = data[pos : pos + 2]
            for i, color in enumerate(data[pos + 3 : pos + 3 + length]):
                r, g, b = palette[color * 3 : color * 3 + 3]
                pixels[y + i][x] = 1 + min(4, (r * 3 + g * 5 + b * 2) // 390)
            pos += length + 4
    return "".join(
        str(pixels[int((y + 0.5) * h / height)][int((x + 0.5) * w / width)])
        for y in range(height)
        for x in range(width)
    )


def check_level(grid, spawn, goal, monsters):
    # Unbounded rays in the tiny game rely on this invariant.
    floor = {(i % WIDTH, i // WIDTH) for i, value in enumerate(grid) if value == "0"}
    if any(x in (0, WIDTH - 1) or y in (0, HEIGHT - 1) for x, y in floor):
        raise ValueError("The map needs a closed border")
    todo = [spawn]
    seen = {spawn}
    for x, y in todo:
        for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if p in floor and p not in seen:
                todo.append(p)
                seen.add(p)
    required = {goal, spawn, *(m[:2] for m in monsters)}
    if len(monsters) != 6 or not required <= floor & seen:
        raise ValueError("Expected a reachable exit and six reachable opponents")


def compile_game(grid, spawn, goal, monsters, lumps):
    w = 20
    values = {
        "MAP": grid,
        "WIDTH": WIDTH,
        "HEIGHT": HEIGHT,
        "START_X": spawn[0] + 0.5,
        "START_Y": spawn[1] + 0.5,
        "GOAL_X": goal[0],
        "GOAL_Y": goal[1],
        "SIZE": w,
        "ENEMIES": [[x + 0.5, y + 0.5, t] for x, y, t in monsters],
        "WALL": sprite(lumps, b"SW19_1", 12, 24),
        "IMP": sprite(lumps, b"TROOA1", w, w),
        "GUARD": sprite(lumps, b"POSSA1", w, w),
        "GUN": sprite(lumps, b"PISGA0", w, w),
    }
    game = (HERE / "game.html").read_text("utf-8")
    for key, value in values.items():
        game = game.replace("@" + key + "@", str(value))
    markup, script = game.split("<script>")
    tool = ROOT / "node_modules" / "terser" / "bin" / "terser"
    js = subprocess.check_output(
        ["node", str(tool), "--toplevel", "-mc", "passes=3"],
        input=script.split("</script>")[0].encode(),
    )
    raw = markup.strip().encode() + b"<script>" + js.strip() + b"</script>"
    return raw


def encode(raw):
    from zopfli.zlib import compress

    zipped = compress(raw, numiterations=80)
    code = base64.b64encode(zipped).decode().rstrip("=")
    loader = (
        f"<script>new Response(new Response(Uint8Array.from(atob('{code}'),c=>c.charCodeAt()))"
        ".body.pipeThrough(new DecompressionStream('deflate'))).text()"
        ".then(s=>(document.open().write(s),document.close()))</script>"
    )
    payload = "data:text/html," + quote(loader, safe="!$&'()*+,;=:@/?")
    print(
        f"{len(raw)} B html, {len(zipped)} B compressed, {len(payload)} B encoded, {LIMIT - len(payload)} left"
    )
    if len(payload) > LIMIT:
        raise SystemExit("Over the standard QR byte limit")
    return payload


def read_symbol(png):
    if png.mode != "1" or png.size != (185 * 7, 185 * 7):
        raise ValueError("The inspection page expects a version 40 symbol")
    modules = png.resize((185, 185), Image.Resampling.NEAREST)
    if modules.resize(png.size, Image.Resampling.NEAREST).tobytes() != png.tobytes():
        raise ValueError("Nonuniform QR squares")
    decoded = zx.read_barcode(modules.resize((740, 740), Image.Resampling.NEAREST).convert("L"))
    if not decoded or str(decoded.extra["Version"]) != "40" or decoded.ec_level != "L":
        raise ValueError("Expected a version 40-L QR")
    payload = decoded.bytes.decode("ascii")
    if not payload.startswith("data:text/html,") or len(payload) > LIMIT:
        raise ValueError("Expected a self-contained HTML game")
    restored = unquote(payload).split("atob('")[1].split("'")[0]
    raw = zlib.decompress(base64.b64decode(restored + "=="))
    print(
        f"Verified QR version {decoded.extra['Version']}-{decoded.ec_level}, {png.width} px, 1 bit per pixel"
    )
    return payload, raw


def write_reader(payload, raw, *, publish=False):
    png = (HERE / "standard.png").read_bytes()
    # Keep the reader self-contained. The QR is its only source of game code.
    template = (HERE / "reader.html.in").read_text("utf-8")
    for token, asset in {
        "@PNG@": png,
        "@FONT@": (HERE / "hangar.woff2").read_bytes(),
        "@ROOM@": (HERE / "corridor.png").read_bytes(),
    }.items():
        template = template.replace(token, base64.b64encode(asset).decode("ascii"))
    html = template.encode()
    (HERE / "payload.txt").write_bytes(payload.encode("ascii"))
    (HERE / "standalone.html").write_bytes(raw)
    (HERE / "inspect.html").write_bytes(html)
    if publish:
        site = ROOT / "build" / "pages"
        site.mkdir(parents=True, exist_ok=True)
        (site / ".nojekyll").write_bytes(b"")
        (site / "index.html").write_bytes(html)
        (site / "qr.png").write_bytes(png)
        (site / "payload.txt").write_bytes(payload.encode("ascii"))
        print(f"Built {site} from the {len(payload)}-byte QR message")


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source",
        type=Path,
        nargs="?",
        default=ROOT / "1_doom.zip",
        help="Original shareware 1.9 installer or DOOM1.WAD",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--map", action="store_true", help="Print the collision grid and exit instead of packing"
    )
    mode.add_argument(
        "--pages", action="store_true", help="Build the static site from standard.png alone"
    )
    args = parser.parse_args()
    if args.pages:
        with Image.open(HERE / "standard.png") as png:
            write_reader(*read_symbol(png), publish=True)
        return
    grid, spawn, goal, monsters, lumps = extract(shareware_fixture(args.source))
    check_level(grid, spawn, goal, monsters)
    if args.map:
        markers = {m[:2]: "M" for m in monsters}
        markers.update({spawn: "S", goal: "X"})
        for y in range(HEIGHT):
            print(
                "".join(
                    markers.get((x, y), "." if grid[y * WIDTH + x] == "0" else " ")
                    for x in range(WIDTH)
                )
            )
        return
    raw = compile_game(grid, spawn, goal, monsters, lumps)
    payload = encode(raw)
    symbol = zx.create_barcode(payload, zx.BarcodeFormat.QRCode, ec_level="L")
    img = symbol.to_image(scale=7)
    png = Image.frombytes("L", img.shape, bytes(img)).convert("1")
    if read_symbol(png) != (payload, raw):
        raise ValueError("Scanned source differs from the compiled game")
    png.save(HERE / "standard.png")
    write_reader(payload, raw)


if __name__ == "__main__":
    build()
