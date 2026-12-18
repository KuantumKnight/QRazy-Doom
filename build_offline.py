"""Package the Episode 1 web QR and its local player as one interactive SVG."""

import base64
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import carrier
from bundle import SHAREWARE_DIGEST, sha

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
SITE = ROOT / "dist"
OUTPUT = ROOT / "offline" / "QRazy-Doom.svg"


def uri(mime, data):
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def replace_once(text, marker, value):
    if text.count(marker) != 1:
        raise ValueError(f"Unexpected template, expected one {marker!r}.")
    return text.replace(marker, value, 1)


def player(release, mark, loader_hash, source_hash):
    loader = (SITE / "chocolate-doom.js").read_bytes()
    source = (SITE / "engine-source.zip").read_bytes()
    if sha(loader) != loader_hash or sha(source) != source_hash:
        raise ValueError("Unexpected runtime or engine source. Rebuild the web player.")

    # Leave the PNG in the visible SVG image. On click the local player gets
    # its data URL, so the level data is only stored once in the entire file.
    release = {**release, "image": "@IMAGE_DATA@", "loader": uri("text/javascript", loader)}
    config = json.dumps(release).replace("<", r"\u003c")
    controls = uri("text/javascript", (WEB / "controls.js").read_bytes())
    script = replace_once((WEB / "player.js").read_text("utf-8"), "./controls.js", controls)
    style = (WEB / "player.css").read_text("utf-8")
    credits = (WEB / "credits.txt").read_text("utf-8").replace(
        "Download the corresponding source from engine-source.zip alongside this file.\n"
        "Read the license in COPYING.txt.",
        "The source archive is available in the QR panel. The license follows below.",
    )
    credits += "\n\n" + (SITE / "COPYING.txt").read_text("utf-8")
    credits += "\n\n" + (ROOT / "LICENSE").read_text("utf-8")
    credit_uri = uri("text/plain", credits.encode())
    source_uri = uri("application/zip", source)
    html = (WEB / "index.html").read_text("utf-8").replace('="mark.svg"', f'="{mark}"')
    replacements = {
        'src="masthead.svg"': 'src="' + uri("image/svg+xml", (WEB / "masthead.svg").read_bytes()) + '"',
        '<link rel="stylesheet" href="player.css">': f'<style>{style}</style>',
        '<script src="release.js"></script>': f"<script>window.release = {config}</script>",
        '<script type="module" src="player.js"></script>': f'<script type="module">{script}</script>',
        '<meta name="theme-color"': (
            '<meta http-equiv="Content-Security-Policy" content="connect-src data:; '
            'img-src data: blob:; object-src \'none\'; base-uri \'none\'">\n'
            '  <meta name="theme-color"'
        ),
        "Scan to play": "Scan to play online",
        'href="qr.png"': 'href="#"',
        "Save QR image": "Save online QR (PNG)",
        '<a href="credits.txt" target="_blank" rel="noopener">Credits &amp; engine source</a>': (
            f'<a href="{credit_uri}" download="credits.txt">Credits and licenses</a>'
            f'<a href="{source_uri}" download="engine-source.zip">Engine source</a>'
        ),
    }
    for before, after in replacements.items():
        html = replace_once(html, before, after)
    return html


def build(loader_hash, source_hash):
    raw = (SITE / "release.js").read_text("ascii").strip()
    release = json.loads(raw.removeprefix("window.release = ").removesuffix(";"))
    if release["edition"] != "Shareware" or release["wadHash"] != SHAREWARE_DIGEST:
        raise ValueError("This offline image expects the verified shareware release.")
    png = (SITE / "qr.png").read_bytes()
    if len(png) != release["pngBytes"] or carrier.read_png(png)[0] != release["url"]:
        raise ValueError("QR and release do not match. Rebuild the web player.")
    mark = uri("image/svg+xml", (WEB / "mark.svg").read_bytes())
    svg = (ROOT / "offline-player.svg").read_text("utf-8")
    svg = replace_once(svg, "@MARK@", mark)
    svg = replace_once(svg, "@EDITION@", "EP. 01 / 9 MAPS")
    svg = replace_once(svg, "@PNG@", uri("image/png", png))
    svg = replace_once(svg, "@PLAYER@", player(release, mark, loader_hash, source_hash))
    ET.fromstring(svg)
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_bytes(svg.encode("utf-8"))
    print(f"Offline Episode 1 image: {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")
    return OUTPUT


if __name__ == "__main__":
    from build_web import LOADER_HASH, SOURCE_HASH

    try:
        build(LOADER_HASH, SOURCE_HASH)
    except (ValueError, OSError, ET.ParseError) as exc:
        raise SystemExit(f"Offline build failed: {exc}") from exc
