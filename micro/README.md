# E1M1 in a standard QR

The 177 × 177 squares contain a small, playable adaptation of the Hangar. You can throw away the original PNG, redraw the squares at a different size and still get the entire game. The [standard byte limit](https://www.qrcode.com/en/about/standards.html) is 2,953. This build uses every byte.

## Play

1. Scan `standard.png` with a QR reader that lets you copy the full text. The result starts with `data:text/html,`. No site needs to load.
2. Paste the complete text from your own build into a modern browser's address bar and press Enter. Some camera apps treat long text as a search or refuse to launch [data URLs](https://developer.mozilla.org/en-US/docs/Web/URI/Reference/Schemes/data#security_issues).
3. If your camera cannot copy the text, open `inspect.html` offline and click **Play**. It reads the QR from the embedded PNG. **Read QR** shows each step, including the JavaScript that recovers the bytes. You can pause, resume and step through it.

Use **W/S** to walk, **A/D** to turn and **Space** to shoot. The arrow keys also work. On a phone, hold the labelled areas across the screen. The white marker shows your position and heading. The red dots are enemies. Reach the green square to finish. Press **Enter** or tap to restart.

## Build

### Build the website from the existing QR

With Python 3.11+ and Node.js installed, run these commands from the repository root.

```sh
python -m pip install -r requirements.txt
npm run build
npm run preview
```

Open [the local player](http://127.0.0.1:8766/#play) or [the decoder](http://127.0.0.1:8766/#read). For GitHub Pages, publish the four files from `build/pages/` at the root of the `gh-pages` branch, including `.nojekyll`. The player reads the QR embedded in `index.html`. The separate `qr.png` and `payload.txt` downloads are there for inspection.

### Rebuild the QR from the WAD

Use Python 3.11+, Node.js and a local copy of the original DOOM 1.9 shareware installer, `1_doom.zip`, in the project root. From that directory, run

```sh
python -m pip install -r micro/requirements.txt
npm ci
npm run build:micro
```

You can also run `python -B micro/pack.py path/to/DOOM1.WAD` with the matching shareware WAD. Add `--map` to print the collision grid and spawn positions. These commands never fetch game files.

The release image is [standard.png](standard.png). Alongside the optional `inspect.html` viewer, `payload.txt` contains the exact scan text and `standalone.html` contains the decompressed game. Neither file is needed to scan the QR.

## What fits

| Stage | Bytes |
| --- | ---: |
| Minified HTML, game logic and sampled assets | 7,701 |
| After DEFLATE compression with a zlib wrapper | 2,039 |
| After Base64 encoding without padding | 2,719 |
| Inline loader and data URL syntax | 234 |
| **Total QR message** | **2,953** |

[The packer](pack.py) verifies the supplied WAD, projects the level onto a 76 × 48 grid and checks the route to the exit. It samples the original `TROOA1`, `POSSA1` and `PISGA0` pictures at 20 × 20, plus a 12 × 24 panel from `SW19_1`. All six medium-difficulty enemy positions and the player start come from the map. Doors are open and heights are flattened.

[The game](game.html) uses a new raycaster and simplified combat. The original engine, precise geometry, audio, inventory, other maps and full textures do not fit. DOOM and the original artwork belong to id Software.

## Verify

With Chrome and the website build dependencies installed, run `npm ci` and `npx playwright-core install webkit` once, then `npm test`. [The tests](test.mjs) sample one bit per square, redraw the QR, scan the result and open that exact message with networking disabled. The playthrough follows the minimap to test the exit, health, combat and restart controls.

The [optional decoder](reader.html.in) is specific to an undamaged, aligned version 40-L image in byte mode. It uses the standard [alignment positions](https://www.thonky.com/qr-code-tutorial/alignment-pattern-locations) and [block layout](https://www.thonky.com/qr-code-tutorial/error-correction-table). An ordinary QR reader handles camera positioning and error correction.
