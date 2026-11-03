"""Build the portable distribution: a folder with a signed, embeddable Python, the app and its
libraries, and a double-click launcher. No custom .exe is created.

    .venv\\Scripts\\python.exe build\\build_portable.py

Output: dist\\portable\\BB_ethos_v<version>\\  and  dist\\portable\\BB_ethos_v<version>.zip
The embeddable Python must match the interpreter running this script (the compiled libraries are
built for that exact minor version). It is downloaded from python.org once and cached.
"""

import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bb_ethos import __version__  # noqa: E402

VERSION = "{}.{}.{}".format(*sys.version_info[:3])
TAG = "{}{}".format(*sys.version_info[:2])                       # e.g. 314
EMBED_NAME = f"python-{VERSION}-embed-amd64.zip"
EMBED_URL = f"https://www.python.org/ftp/python/{VERSION}/{EMBED_NAME}"
CACHE = ROOT / "build" / "cache"
OUT = ROOT / "dist" / "portable" / f"BB_ethos_v{__version__}"
REQUIREMENTS = ["numpy", "pandas", "openpyxl", "h5py", "PySide6-Essentials"]

LAUNCHER = '@echo off\r\nstart "" "%~dp0python\\pythonw.exe" -m bb_ethos\r\n'
DEBUG_LAUNCHER = (
    '@echo off\r\n"%~dp0python\\python.exe" -m bb_ethos\r\n'
    'echo.\r\necho BB ethos closed. Press any key to close this window.\r\npause >nul\r\n')

README = """BB ethos v{version}

HOW TO START
  1. Copy this whole folder to your own computer (Desktop or Documents is fine).
     Do not run it from the network drive; it is slow there.
  2. Double-click  "Start BB ethos.bat".

  If nothing appears, double-click "Start BB ethos (shows errors).bat" instead and
  send a screenshot of what it says.

USING IT
  - Choose the folder that holds your animal folders (each with an "ethos" folder inside),
    or drag the folder onto the window.
  - Check the groups. Tick variables under "Group by", or type in a Group cell to override.
  - Click Run. Three Excel files are written to your data folder (change this under Settings).

Units are seconds, minutes and bouts. Settings are saved in %APPDATA%\\BB_ethos.
Full instructions: README.md in the project folder.
"""


def step(message: str):
    print(f"\n== {message}")


def download_embeddable() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / EMBED_NAME
    if target.exists() and target.stat().st_size > 1_000_000:
        print(f"using cached {target.name} ({target.stat().st_size / 1e6:.1f} MB)")
        return target
    print(f"downloading {EMBED_URL}")
    urllib.request.urlretrieve(EMBED_URL, target)
    print(f"saved {target.name} ({target.stat().st_size / 1e6:.1f} MB)")
    return target


def main():
    step(f"Python {VERSION} embeddable package")
    embed = download_embeddable()

    step("Creating the folder")
    if OUT.exists():
        shutil.rmtree(OUT)
    py_dir = OUT / "python"
    py_dir.mkdir(parents=True)
    with zipfile.ZipFile(embed) as z:
        z.extractall(py_dir)

    # let the embedded Python see installed libraries
    (py_dir / f"python{TAG}._pth").write_text(
        f"python{TAG}.zip\n.\nLib\\site-packages\nimport site\n", encoding="utf-8")
    site = py_dir / "Lib" / "site-packages"
    site.mkdir(parents=True)

    step("Installing libraries: " + ", ".join(REQUIREMENTS))
    subprocess.run([sys.executable, "-m", "pip", "install", "--target", str(site), "--upgrade",
                    "--no-warn-script-location", "--disable-pip-version-check", *REQUIREMENTS], check=True)

    step("Copying the app")
    shutil.copytree(ROOT / "bb_ethos", site / "bb_ethos",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    step("Removing unneeded files")
    removed = 0
    for pattern in ("PySide6/*.exe", "bin", "Scripts", "PySide6/examples", "PySide6/include",
                    "PySide6/glue", "PySide6/typesystems", "PySide6/translations", "PySide6/scripts",
                    "PySide6/**/*.pyi"):
        for path in site.glob(pattern):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
            removed += 1
    print(f"removed {removed} items (Qt designer/linguist tools, examples, translations, stubs)")

    step("Launchers and README")
    (OUT / "Start BB ethos.bat").write_bytes(LAUNCHER.encode("ascii"))
    (OUT / "Start BB ethos (shows errors).bat").write_bytes(DEBUG_LAUNCHER.encode("ascii"))
    (OUT / "README.txt").write_text(README.format(version=__version__), encoding="utf-8")

    step("Zipping")
    archive = shutil.make_archive(str(OUT), "zip", OUT.parent, OUT.name)
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    files = sum(1 for p in OUT.rglob("*") if p.is_file())
    print(f"folder: {OUT}  ({size / 1e6:.0f} MB, {files} files)")
    print(f"zip:    {archive}  ({Path(archive).stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
