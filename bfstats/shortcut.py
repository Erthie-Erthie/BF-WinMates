"""Crea l'icona "BF WinMates" sul desktop: python -m bfstats.shortcut"""
import os
import subprocess

from PIL import Image

from .config import DATA_DIR, NAME, PROJECT_DIR

# I percorsi passano dall'ambiente: così spazi e simboli non creano problemi
_CREATE_SHORTCUT = """
$desktop = [Environment]::GetFolderPath('Desktop')
$link = (New-Object -ComObject WScript.Shell).CreateShortcut("$desktop\\$env:BF_NAME.lnk")
$link.TargetPath = $env:BF_TARGET
$link.Arguments = '-m bfstats'
$link.WorkingDirectory = $env:BF_FOLDER
$link.IconLocation = $env:BF_ICON
$link.Save()
"""


ICON = DATA_DIR / "icon.ico"        # anche per l'area di notifica (tray.py)


def make_icon():
    """Lo stesso disegno della scheda del browser (docs/icon.svg), già trasformato in PNG da tools/build_icon.py."""
    ICON.parent.mkdir(parents=True, exist_ok=True)
    Image.open(PROJECT_DIR / "docs" / "icon.png").save(ICON, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    return ICON


def main():
    values = {
        "BF_NAME": NAME,
        "BF_TARGET": PROJECT_DIR / ".venv" / "Scripts" / "pythonw.exe",     # senza terminale
        "BF_FOLDER": PROJECT_DIR,
        "BF_ICON": make_icon(),
    }
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", _CREATE_SHORTCUT],
        env={**os.environ, **{name: str(value) for name, value in values.items()}}, check=True)


if __name__ == "__main__":
    main()
