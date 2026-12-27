<p align="center">
  <a href="https://kuantumknight.github.io/QRazy-Doom/#play"><picture><source media="(max-width: 640px)" srcset="docs/menu/header-mobile.png"><img src="docs/menu/header.png" width="100%" align="top" alt="QRazy Doom — E1M1, Hangar in 2,953 bytes"></picture></a><br>
  <a href="https://kuantumknight.github.io/QRazy-Doom/#play"><picture><source media="(max-width: 640px)" srcset="docs/menu/play-mobile.png"><img src="docs/menu/play.png" width="33.333%" align="top" alt="Play now"></picture></a><a href="https://kuantumknight.github.io/QRazy-Doom/#read"><picture><source media="(max-width: 640px)" srcset="docs/menu/read-mobile.png"><img src="docs/menu/read.png" width="33.333%" align="top" alt="Read QR — watch the decoder"></picture></a><a href="https://kuantumknight.github.io/QRazy-Doom/qr.png"><picture><source media="(max-width: 640px)" srcset="docs/menu/full-mobile.png"><img src="docs/menu/full.png" width="33.333%" align="top" alt="Full QR — open the original PNG"></picture></a>
</p>

<p align="center">
  A playable take on DOOM’s first level, packed into <strong>one standard QR</strong>.<br>
  Six enemies, one exit, zero bytes left.
</p>

<p align="center">
  <a href="https://kuantumknight.github.io/QRazy-Doom/qr.png"><img src="micro/standard.png" width="370" align="middle" alt="Version 40-L QR containing the game. Open the full-size image to scan."></a>
  &nbsp;
  <a href="https://kuantumknight.github.io/QRazy-Doom/#play"><img src="docs/micro-hangar.gif" width="430" align="middle" alt="Actual gameplay from the scanned QR. Turning into the green corridor and clearing the first two guards."></a>
</p>

<p align="center"><sub>Open the QR to scan it. Click the clip to play. <a href="https://kuantumknight.github.io/QRazy-Doom/payload.txt">View the raw scan text</a>.</sub></p>

## <img src="docs/menu/offline.png" width="186" alt="Play offline">

1. Open the [full-size QR](https://kuantumknight.github.io/QRazy-Doom/qr.png) on another screen or print it.
2. Turn off your phone’s internet. Scan with a reader that lets you **copy the full text**.
3. Paste the whole thing, starting with `data:text/html,`, into your browser’s address bar and press Enter.

Some cameras refuse to open [data URLs](https://developer.mozilla.org/en-US/docs/Web/URI/Reference/Schemes/data#security_issues). If yours does, [play here](https://kuantumknight.github.io/QRazy-Doom/#play). The page reads the same black and white squares in your browser. No game files are fetched after it loads.

## <img src="docs/menu/controls.png" width="136" alt="Controls">

**Reach the green square.** The white dot is you. Red dots are enemies. For a perfect run, finish with `6/6` and `HP 100%`.

| Action | Keyboard | Touch |
| --- | --- | --- |
| Move | W / S or ↑ / ↓ | Hold ∧ / ∨ |
| Turn | A / D or ← / → | Hold ‹ / › |
| Fire | Space | Hold FIRE |
| Restart | Enter | Tap after the round |

## <img src="docs/menu/inside.png" width="188" alt="Inside the QR">

The original shareware data weighs **4,196,020 bytes**. I kept the Hangar floor plan, sampled the artwork and wrote a tiny JavaScript engine to run it.

- **The map** comes from the original Hangar walls and sectors, sampled onto a 76 × 48 grid. The start, exit and six enemy positions come from the level data.
- **The art** comes from the original pistol, guard, imp and wall panels. Each sprite gets 20 × 20 pixels. The wall gets 12 × 24.
- **The renderer** casts 240 rays per frame. The minimap, collisions, combat, keyboard and touch controls all live inside the QR.

The original engine, other levels, sound and inventory are gone. Doors stay open and the floors are flat.

```text
7,701 B   HTML + game code + map + artwork
2,039 B   after DEFLATE compression

2,719 B   compressed game encoded as Base64
  234 B   data URL and browser loader
───────
2,953 B   total in the QR
    0 B   free
```

That fills the [standard byte capacity](https://www.qrcode.com/en/about/standards.html) of a version 40-L QR. The PNG file is larger because it draws those 177 × 177 squares at seven pixels per square.

## <img src="docs/menu/verify.png" width="226" alt="Verify the scan">

Choose [Read QR](https://kuantumknight.github.io/QRazy-Doom/#read) to watch the actual decoder. Pause or step through the bits, the mask, the first 16 codewords, the compressed bytes and the raycasting loop.

The [test](micro/test.mjs) goes further. It keeps one bit per square, redraws the QR at a different size, scans it again and launches the result with networking disabled. A bot reads the minimap and plays to the exit. A second run checks what happens if you never fire.

<details>
<summary><strong>Build the player from the QR in this repo</strong></summary>

With Python 3.11+ installed, run these commands from the project root.

```sh
python -m pip install -r requirements.txt
python -B micro/pack.py --pages
```

Open `build/pages/index.html` offline. The only game input is [standard.png](micro/standard.png). To rebuild the QR from your own DOOM 1.9 shareware archive or run the browser tests, see the [build guide](micro/README.md).

</details>

<details>
<summary><strong>What happened to the nine-map version?</strong></summary>

The [earlier experiment](docs/building.md) hid Episode 1 in the color channels of a large PNG. A normal scan picked up a web link. Redrawing its squares lost the game. That became the test this version had to pass.

</details>

---

[Game source](micro/game.html) · [Packer](micro/pack.py) · [Decoder](micro/reader.html.in) · [QRazy Tetris](https://github.com/KuantumKnight/QRazy-Tetris)

Built by [KuantumKnight](https://github.com/KuantumKnight). DOOM and the original game art belong to id Software. This is an independent fan project. The [MIT license](LICENSE) covers the project’s own code.
