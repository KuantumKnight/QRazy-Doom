# QRazy-Doom

[Play Episode 1](https://kuantumknight.github.io/QRazy-Doom/) · [Open the offline SVG](https://kuantumknight.github.io/QRazy-Doom/QRazy-Doom.svg) · [View the QR code](https://kuantumknight.github.io/QRazy-Doom/qr.png)

## One image that plays offline

In the web player, open the QR button and choose **Download offline game (SVG)**. Save the original file once.

Open **`offline/QRazy-Doom.svg`** directly in a browser and tap the QR or press **Enter**. The file contains all nine maps of Episode 1, the engine and the player. You can move just this one file to another computer. No installation, server, internet or extraction is needed for play. Image previews usually disable scripts, so open the original file in Chrome or Edge.

The visible QR is the exact PNG used by the online player. The SVG reads the game bytes from that image. A phone camera scanning the pattern still gets the online URL. A printout, screenshot or saved PNG lacks the SVG player.

To generate the SVG from an existing public build, run `python build_offline.py`. Use `npm run test:offline` to check it in Chrome and WebKit with networking disabled. To create the public build first, follow the instructions below.

## Online QR

**Scan the QR, tap the camera link, and play DOOM in a browser.** The web build starts in the Hangar. Players need an internet connection to open the site. There is no installer, file picker or manual extraction.

A [standard QR symbol holds up to 2,953 binary bytes](https://www.qrcode.com/en/about/standards.html). As in [QRazy Tetris](https://github.com/KuantumKnight/QRazy-Tetris), the camera opens a static player. Here, the QR message is just the site URL. The player fetches the original `qr.png` from that site and reads the game data and WebAssembly engine from its 16-bit pixels. The page and JavaScript loader are separate files. A print or screenshot can open the site as long as the symbol still scans.

## Scan-to-play website

The public build uses the original `1_doom.zip` shareware 1.9 installer. It contains **Episode 1 only, with nine maps**. The builder checks the archive and IWAD, fetches a pinned [Chocolate Doom WebAssembly runtime](https://github.com/islamMendjel/project-DOOMbr/tree/e892222b66fd943bf196f285292aa15b98d89a5b/docs/engine) and [engine source](https://github.com/cloudflare/doom-wasm/tree/65e0d3ae2ffa604155eebd96ed40da6567bd08f4), and verifies the generated PNG. It does not download any game data.

With Python 3.11 or newer and `1_doom.zip` in the project folder, run the following commands.

```powershell
python -m pip install -r requirements.txt
python build_web.py
python -m http.server 8766 --bind 127.0.0.1 --directory dist
```

Open [the local preview](http://127.0.0.1:8766/) on this computer. The build creates the following outputs.

| Output | Use |
| --- | --- |
| `dist/qr.png` | Show or print this QR once the site is live. The reference image is 682 × 682 pixels and 3,550,008 bytes. |
| `dist/QRazy-Doom.svg` | Downloadable offline player, identical to `offline/QRazy-Doom.svg`. |
| `dist/` | Static website, including engine source and license. |
| `QRazy-Doom-web.zip` | Same site with `index.html` at the root, packaged for hosting. |

### Hosting

The default QR points to `https://kuantumknight.github.io/QRazy-Doom/`. The builder only prepares local files. The scan link becomes playable when you serve the contents of the ZIP at that address over HTTPS. For a different host or path, rebuild before printing the QR.

```powershell
python build_web.py --base-url https://example.org/doom/
```

Serve the files unchanged. Disable image resizing, format conversion and script rewriting. An optimized copy of `qr.png` can look identical while losing the embedded game. The browser verifies the payload, WAD and runtime script before launch. A current browser with WebAssembly, Web Crypto, WebGL and `DecompressionStream` is required. Use HTTPS or localhost for the player.

### Controls

On a phone, drag the pad to walk and turn. The two arrows strafe. Tap or hold **Fire**, tap **Use** to open doors, and select a weapon with its number. The menu button opens the DOOM menu. Navigate with the pad and select with **Enter**. The QR button displays the scan image for another player.

On a keyboard, use **WASD** to walk and strafe, **← →** to turn, **Space** to fire, **E** to use, number keys to change weapons and **Esc** for the menu. The browser build disables music because the port stalled during music initialization. Sound effects depend on browser audio support. Saves live in memory for this session.

### Full campaign on a private website

For your own registered or Ultimate `DOOM.WAD`, use a separate access-controlled HTTPS host. The full build requires an explicit private URL and writes only to `private-web/`. It never goes into the public ZIP. The QR image itself contains the commercial data, so keep the image and site private. The builder supplies static files, and access control is up to your host.

```powershell
python build_web.py --private-wad "C:\Games\DOOM\DOOM.WAD" --base-url https://private.example.org/doom/
```

### Check the web build

After building the public site, use Node.js 20 or later, installed Chrome and the Playwright WebKit browser for the browser tests.

```powershell
npm ci
npx playwright-core install webkit
npm test
```

Tests decode the link from the PNG and intercept every browser request locally against `dist/`. They exercise touch and keyboard input, the QR dialog, small phone screens, orientation changes, a damaged image and retry. A real phone scan against a live site still requires hosting.

## Offline Windows build

The separate desktop packer puts a Windows x64 build of Chocolate Doom and your game into **one PNG**. Its scanner message contains recovery instructions, the edition, payload length and SHA-256 checksum. It has no URL. The offline reader needs the original PNG. A print, photo, preview or re-encoded copy loses the game data. Keep these images private.

### Build the full game

Use Python 3.11 or newer. From the project folder on Windows, run the following commands. The first build downloads and verifies engine components. Supply your own registered or Ultimate `DOOM.WAD`.

```powershell
python -m pip install -r requirements.txt
python build.py --wad "C:\Games\DOOM\DOOM.WAD"
python verify.py doom.png --wad "C:\Games\DOOM\DOOM.WAD"
```

The packer checks for all 27 registered or 36 Ultimate map structures and essential resources. It keeps the complete original WAD, including sound and music. These checks verify the structure of the file. Use the WAD from your own classic installation. The shareware episode and DOOM II are rejected by this command.

### Recover and play offline

With the Python dependencies installed, the reader needs only the original PNG and the local scripts. It never downloads, installs or runs the extracted game. Use a new output directory.

```powershell
python verify.py doom.png
python extract.py doom.png -o extracted\full
.\extracted\full\chocolate-doom.exe -iwad .\extracted\full\DOOM.WAD
```

The last command starts the game on Windows x64. You can also open `chocolate-doom.exe` directly in the recovered folder. Press a key on the exit screen to close it.

### Try a test image

| Input | Build command | Output |
| --- | --- | --- |
| Local DOOM 1.9 shareware installer | `python build.py --shareware-test 1_doom.zip` | `shareware.png`, first episode only |
| Extracted 1.9 shareware WAD | `python build.py --shareware-test DOOM1.WAD` | `shareware.png`, first episode only |
| No game data | `python build.py --demo` | `demo.png`, engine and a synthetic test file |

The installer reader opens the two disk segments as ZIP data and verifies the WAD digest. It never runs installer programs. To play the recovered episode, use a fresh folder.

```powershell
python extract.py shareware.png -o extracted\episode1
.\extracted\episode1\chocolate-doom.exe -iwad .\extracted\episode1\DOOM1.WAD
```

### Measured results

These are local measurements for the compact engine, using the default pixel format. The size of a full campaign depends on the supplied WAD.

| Test | Engine and data | Compressed payload | PNG size | Dimensions |
| --- | ---: | ---: | ---: | ---: |
| DOOM 1.9 shareware, 9 maps | 7,231,496 B | 2,314,132 B | 2,590,608 B | 619 × 619 |
| Synthetic data, 12,408,292 B | 15,443,768 B | 3,970,588 B | 4,443,641 B | 812 × 812 |

The shareware image uses 2,314,132 of 2,314,375 available pixel bytes. ZXing, ZBar and OpenCV read the shareware QR message at its original dimensions and at 512 × 512 in software tests. Scanning varies by reader and scale. If a full-size scan fails, try displaying a 512-pixel preview while keeping the original file for extraction. Physical phone scanning is untested.

The recovered episode completed normal playback of the first built-in demo and timed playback of all three demos with headless SDL drivers. The full campaign still needs a local full WAD for an equivalent gameplay test.

### How the desktop build stays small

1. **Engine.** On Windows with CMake and 64-bit MinGW GCC plus `mingw32-make`, the packer compiles the pinned [Chocolate Doom 3.1.1 release](https://github.com/chocolate-doom/chocolate-doom/releases/tag/chocolate-doom-3.1.1) using size optimization and link-time optimization. It keeps SDL audio, OPL music and networking. Omitting optional FluidSynth, libsamplerate and PNG screenshot support leaves three SDL runtime DLLs. The reference build uses 968,504 compressed bytes. Other machines default to the [official Win64 binaries](https://www.chocolate-doom.org/Downloads.html), which use 6,809,156 compressed bytes here.
2. **Compression.** The engine uses LZMA2 with the x86 filter. The WAD uses the smallest of several LZMA2 trials, including a reversible ordering of related resources. The original directory defines where to put every byte back, including padding and shared offsets. Every build decodes its output and compares every recovered file with the input before saving.
3. **Pixels.** Each 16-bit red, green, blue and alpha sample carries 14 data bits. The other two bits preserve QR contrast and opacity. That gives 56 bits per pixel. The encoder fits the smallest square for those bytes, subject to a minimum scanning size, then adds a white border at least four modules wide. A level-Q QR protects its text. Damage in the separate pixel data is detected by checksums and cannot be repaired by QR error correction.

Use `--engine compact` to require the smaller build or `--engine stock` to avoid compiling. Downloaded inputs and compressed engines are cached under `.cache/`. Use `--rebuild` to regenerate the compressed engine. The reader recognizes the stock build, the reference compact build and the most recent compact engine compiled locally. A different compiler can change the binary. Keep that machine's local engine fingerprint with its trusted reader.

`--mode gray` uses four bits per grayscale pixel for comparison. `--fast` uses one faster WAD compression pass. `--output name.png` selects the destination and `--force` replaces an existing output PNG.

## Tests and files

Run `python -m unittest -v`. The tests use synthetic directory fixtures plus optional local checks for `1_doom.zip` and `DOOM.WAD`. They cover byte recovery, bounds, image corruption, invalid WADs, engine integrity and overwrite protection.

The repository contains the packing tools. Game archives, generated PNGs, cached dependencies and the default extracted files are ignored by Git. The MIT license applies to the project code. Chocolate Doom, its dependencies and the game data retain their respective licenses.
