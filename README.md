<p align="center">
  <a href="https://kuantumknight.github.io/QRazy-Doom/"><img src="web/masthead.svg" width="100%" alt="QRazy Doom"></a>
</p>

<h3 align="center">One QR image holds all nine maps of DOOM Episode 1 and the engine that runs them.</h3>

<p align="center">
  <a href="https://kuantumknight.github.io/QRazy-Doom/"><img src="https://kuantumknight.github.io/QRazy-Doom/qr.png" width="288" alt="Scan with your phone or click to play DOOM"></a>
  &nbsp;
  <a href="https://kuantumknight.github.io/QRazy-Doom/"><img src="docs/hangar.gif" width="384" alt="Gameplay recorded in the browser on E1M1, Hangar"></a>
</p>

<p align="center">
  <strong>Point your phone camera at the QR → tap the link → enter the Hangar.</strong><br>
  On the same device? Click either image to play.
</p>

<p align="center">
  <a href="https://kuantumknight.github.io/QRazy-Doom/"><strong>▶ Play now</strong></a>
  &nbsp; · &nbsp;
  <a href="https://kuantumknight.github.io/QRazy-Doom/QRazy-Doom.svg">Open offline SVG</a>
  &nbsp; · &nbsp;
  <a href="https://kuantumknight.github.io/QRazy-Doom/qr.png">Original PNG</a>
  &nbsp; · &nbsp;
  <a href="docs/building.md">Build your own</a>
</p>

## How do you fit DOOM in a QR code?

Zoom in on the [original image](https://kuantumknight.github.io/QRazy-Doom/qr.png). See that colored grain? **Those pixels are storing the game.**

A [standard QR code](https://www.qrcode.com/en/about/standards.html) can hold at most 2,953 binary bytes. Your camera reads a **43-byte URL**. The browser opens that address, fetches the original 16-bit PNG, and reads **3,133,499 bytes** from the very same image.

| Boot step | What happens |
| :--- | :--- |
| `01`  **Read QR image** | The player opens the 682 × 682 PNG. The big squares in three corners help your camera find the code. |
| `02`  **Decode pixels** | Most pixels carry seven bytes across red, green, blue and alpha. The three corner regions carry four each to keep their edges crisp. |
| `03`  **Verify game data** | The player checks the SHA-256 digest, unpacks the engine and the original shareware archive in memory, then checks the game file again. |
| `04`  **Enter the Hangar** | Chocolate Doom runs in WebAssembly and drops you into `E1M1`. There’s no separate game download or installer. |

<details>
<summary><strong>Show me the byte count</strong></summary>

```text
  682,811 B  WebAssembly engine, compressed
2,450,688 B  Original 1_doom.zip
───────────
3,133,499 B  Stored in the pixels
3,142,972 B  Available in this layout
    9,473 B  Spare
```

The three protected corners each measure 112 × 112 pixels. That gives `682² × 7 − 3 × 112² × 3 = 3,142,972` usable bytes. The game uses **99.70% of the pixel capacity**.

Want to see the decode happen? Open your browser’s Network panel and reload the player. The request for `qr.png` brings in both the WebAssembly binary and the game data. Follow the bytes in [the encoder](build_web.py) and [the browser reader](web/player.js).

</details>

## Take it offline

1. Open the [player](https://kuantumknight.github.io/QRazy-Doom/) and tap the QR icon.
2. Select **Download offline game (SVG)**. Keep that one file.
3. Open the SVG directly in Chrome or Edge and tap the QR. Try it in airplane mode.

The SVG contains the original PNG and the player that reads it. A camera scan needs internet. A screenshot or printout can still open the link, but it loses the game bytes.

## Controls

| Action | Keyboard | Phone |
| --- | --- | --- |
| Move and turn | **W S** to walk, **← →** to turn | Drag the pad |
| Strafe | **A D** | Tap the arrows |
| Fire | **Space** | Hold **Fire** |
| Open a door or flip a switch | **E** | **Use** |
| Change weapon | **1–5** | Number buttons |
| Menu | **Esc**, arrows, **Enter** | Menu icon, pad, **Enter** |

Sound effects depend on browser support. Music is disabled in this port. Saves last until the tab closes or reloads.

## Build it yourself

With Python 3.11+ and the original DOOM 1.9 shareware installer `1_doom.zip` in the project folder, run these commands.

```sh
python -m pip install -r requirements.txt
python build_web.py
python -m http.server 8766 --bind 127.0.0.1 --directory dist
```

Open [localhost](http://127.0.0.1:8766/) or take `offline/QRazy-Doom.svg` with you. The [build guide](docs/building.md) covers custom URLs, private IWADs, tests, the Windows packer and byte-for-byte recovery.

---

Built by [KuantumKnight](https://github.com/KuantumKnight) after [QRazy Tetris](https://github.com/KuantumKnight/QRazy-Tetris). The public build plays **Knee-Deep in the Dead**, the shareware episode of DOOM by id Software.

[Project license](LICENSE) · [Engine credits](web/credits.txt) · [Engine source](https://kuantumknight.github.io/QRazy-Doom/engine-source.zip) · [GPL](https://kuantumknight.github.io/QRazy-Doom/COPYING.txt)
