"""Ricrea docs/icon.png, l'icona del desktop, dal disegno docs/icon.svg.

Uso:  .venv\\Scripts\\python -m tools.build_icon
Serve solo dopo aver cambiato icon.svg. Il disegno lo fa Edge senza finestra: Pillow non sa leggere gli SVG.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from bfstats.config import PROJECT_DIR

SVG = PROJECT_DIR / "docs" / "icon.svg"
PNG = PROJECT_DIR / "docs" / "icon.png"
SIZE = 256
EDGE = [Path(os.environ.get(folder, "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        for folder in ("ProgramFiles(x86)", "ProgramFiles")]


def main():
    edge = next((path for path in EDGE if path.exists()), None)
    if not edge:
        sys.exit("Serve Microsoft Edge.")
    with tempfile.TemporaryDirectory() as folder:
        page, shot = Path(folder) / "icon.html", Path(folder) / "icon.png"
        page.write_text(f'<body style="margin:0"><img src="{SVG.as_uri()}" width="{SIZE}" height="{SIZE}">',
                        encoding="utf-8")
        subprocess.run([edge, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        # La finestra più grande dell'immagine: a misura esatta Edge taglia il bordo destro
                        "--default-background-color=00000000", f"--window-size={SIZE * 2},{SIZE * 2}",
                        f"--user-data-dir={Path(folder) / 'profile'}", f"--screenshot={shot}", page.as_uri()],
                       check=True, timeout=60, capture_output=True)
        Image.open(shot).convert("RGBA").crop((0, 0, SIZE, SIZE)).save(PNG, optimize=True)
    print(f"Creato {PNG.relative_to(PROJECT_DIR)}")


if __name__ == "__main__":
    main()
