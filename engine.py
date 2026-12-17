"""Build-time inputs for QRazy-Doom. No game data is downloaded."""

import hashlib
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from zipfile import ZipFile

CACHE = Path(__file__).resolve().parent / ".cache"
SOURCE = "https://codeload.github.com/chocolate-doom/chocolate-doom/zip/refs/tags/chocolate-doom-3.1.1"
SOURCE_SHA = "74bcc04d2ca4156cfd2ad7c07c5a515ba96cd4714535439b4f6af417b20d7a6e"
ROOT = "chocolate-doom-chocolate-doom-3.1.1"
STOCK = "chocolate-doom-3.1.1-win64.zip"
STOCK_URL = "https://github.com/chocolate-doom/chocolate-doom/releases/download/chocolate-doom-3.1.1/"
STOCK_SHA = "58c34c61ae954493fce5ff01fd553898240a0de25658aa97b43ac9510c49581f"
SDL = {
    "SDL": ("2.32.10", "f15cff5fca62ec9381a016ef1d42a95c638cd72d2f226ba5781c76fe43dbd1ac"),
    "SDL_mixer": ("2.8.1", "bbcf3389327998aca2b18506221391d04e15f740198f019e9dd1fdf3907f9570"),
    "SDL_net": ("2.2.0", "452adc3c02bfb74d3b33784542e49282e18beaee2080433be6e08564d7c4a426"),
}


def fetch(name, url, digest):
    CACHE.mkdir(exist_ok=True)
    dest = CACHE / name
    if dest.is_file():
        if hashlib.sha256(dest.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Bad SHA-256 for cached {name}. Remove the damaged cache file and retry.")
        return dest
    print(f"Fetching {name} ...", flush=True)
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read(64 << 20)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Bad SHA-256 for {name}. Download rejected.")
    dest.write_bytes(data)
    return dest


def toolchain():
    gcc = shutil.which("x86_64-w64-mingw32-gcc") or r"C:\msys64\mingw64\bin\gcc.exe"
    folder = Path(gcc).parent
    if (
        os.name == "nt"
        and Path(gcc).is_file()
        and shutil.which("cmake")
        and (folder / "mingw32-make.exe").is_file()
    ):
        return folder
    return None


def compact_engine(source, files):
    """Use upstream feature switches to keep SDL audio, OPL and networking."""
    tools = toolchain()
    if not tools:
        raise ValueError(
            "Compact build needs 64-bit MinGW GCC, mingw32-make and CMake. Use --engine stock."
        )
    env = os.environ.copy()
    env["PATH"] = str(tools) + os.pathsep + env["PATH"]
    env["SOURCE_DATE_EPOCH"] = "1755129600"
    with tempfile.TemporaryDirectory(dir=CACHE) as temp:
        root = Path(temp)
        source.extractall(root)
        prefixes = []
        for repo, (version, digest) in SDL.items():
            lib = repo.replace("SDL", "SDL2")
            name = f"{lib}-devel-{version}-mingw.zip"
            url = f"https://github.com/libsdl-org/{repo}/releases/download/release-{version}/{name}"
            base = f"{lib}-{version}"
            prefix = f"{base}/x86_64-w64-mingw32"
            with ZipFile(fetch(name, url, digest)) as sdk:
                for item in sdk.namelist():
                    if item.startswith(prefix + "/"):
                        sdk.extract(item, root)
                files[lib + ".dll"] = sdk.read(f"{prefix}/bin/{lib}.dll")
                files[lib + "-LICENSE.txt"] = sdk.read(base + "/LICENSE.txt")
            prefixes.append((root / prefix).as_posix())

        def cmake(*args):
            result = subprocess.run(
                ["cmake", *args],
                cwd=root,
                env=env,
                text=True,
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                errors="replace",
            )
            if result.returncode:
                raise ValueError("CMake build failed. Try --engine stock.\n" + result.stdout[-3000:])

        print("Compiling Chocolate Doom 3.1.1 for Windows x64 ...", flush=True)
        flags = f'-Os -DNDEBUG -ffunction-sections -fno-ident "-ffile-prefix-map={root.as_posix()}=."'
        cmake(
            "-S",
            ROOT,
            "-B",
            "out",
            "-G",
            "MinGW Makefiles",
            "-DCMAKE_PREFIX_PATH=" + ";".join(prefixes),
            "-DCMAKE_BUILD_TYPE=MinSizeRel",
            "-DCMAKE_DISABLE_FIND_PACKAGE_FluidSynth=ON",
            "-DCMAKE_DISABLE_FIND_PACKAGE_PNG=ON",
            "-DCMAKE_DISABLE_FIND_PACKAGE_SampleRate=ON",
            "-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON",
            "-DCMAKE_C_FLAGS_MINSIZEREL=" + flags,
            "-DCMAKE_EXE_LINKER_FLAGS=-s -static-libgcc -Wl,--gc-sections,--no-insert-timestamp",
        )
        cmake("--build", "out", "--target", "chocolate-doom", "--parallel", "6")
        files["chocolate-doom.exe"] = (root / "out/src/chocolate-doom.exe").read_bytes()


def load_engine(profile):
    with ZipFile(fetch("chocolate-doom-src.zip", SOURCE, SOURCE_SHA)) as source:
        files = {name: source.read(f"{ROOT}/{name}") for name in ("COPYING.md", "AUTHORS")}
        if profile == "compact":
            compact_engine(source, files)
        elif profile == "stock":
            with ZipFile(fetch(STOCK, STOCK_URL + STOCK, STOCK_SHA)) as archive:
                for name in archive.namelist():
                    if name == "chocolate-doom.exe" or name.endswith(".dll"):
                        files[name] = archive.read(name)
        else:
            raise ValueError("Unknown engine profile.")
    return files
