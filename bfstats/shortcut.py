"""Crea l'icona "BF WinMates" sul desktop: python -m bfstats.shortcut"""
import ctypes
import os
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from .config import DATA_DIR, NAME, PROJECT_DIR

OLD_NAME = "Battlefield Stats"      # il nome del programma fino al 16/12/2026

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
# Solo l'icona di questa installazione: un'altra copia del programma ha la sua
_RENAME_SHORTCUT = """
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:BF_OLD)
if ($link.WorkingDirectory.TrimEnd('\\') -eq $env:BF_FOLDER.TrimEnd('\\')) {
    Rename-Item -LiteralPath $env:BF_OLD -NewName "$env:BF_NAME.lnk"
}
"""


def main():
    icon = DATA_DIR / "icon.ico"
    _draw_icon(icon)
    _powershell(_CREATE_SHORTCUT, BF_TARGET=PROJECT_DIR / ".venv" / "Scripts" / "pythonw.exe",     # senza terminale
                BF_ICON=icon)


def rename_old():
    """L'icona creata prima del cambio di nome prende quello nuovo."""
    desktop = _desktop()
    old = desktop / f"{OLD_NAME}.lnk"
    if old.exists() and not (desktop / f"{NAME}.lnk").exists():
        try:
            # Dal programma, che non ha un terminale: niente finestra e niente messaggi
            _powershell(_RENAME_SHORTCUT, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, BF_OLD=old)
        except (OSError, subprocess.SubprocessError):
            pass        # resta il nome vecchio: l'icona funziona lo stesso


def _powershell(script, capture_output=False, creationflags=0, **paths):
    paths = {"BF_NAME": NAME, "BF_FOLDER": PROJECT_DIR, **paths}
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        env={**os.environ, **{name: str(path) for name, path in paths.items()}}, check=True,
        capture_output=capture_output, creationflags=creationflags)


def _desktop():
    buffer = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buffer)     # 0x10: Desktop
    return Path(buffer.value)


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
