"""Crea l'icona "BF WinMates" sul desktop: python -m bfstats.shortcut"""
import os
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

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


def main():
    icon = DATA_DIR / "icon.ico"
    _draw_icon(icon)
    values = {
        "BF_NAME": NAME,
        "BF_TARGET": PROJECT_DIR / ".venv" / "Scripts" / "pythonw.exe",     # senza terminale
        "BF_FOLDER": PROJECT_DIR,
        "BF_ICON": icon,
    }
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", _CREATE_SHORTCUT],
        env={**os.environ, **{name: str(value) for name, value in values.items()}}, check=True)


def _draw_icon(path: Path):
    """Tre colonne di un grafico su fondo scuro."""
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, 255, 255), 48, fill="#191919")
    for left, top, color in ((48, 136, "#9c9c9c"), (106, 92, "#338ced"), (164, 48, "#fbb315")):
        draw.rounded_rectangle((left, top, left + 44, 208), 8, fill=color)
    image.save(path, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])


if __name__ == "__main__":
    main()
