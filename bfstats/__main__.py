"""Avvio: python -m bfstats [--no-browser]

Con l'icona sul desktop parte senza terminale e si chiude da solo quando si
chiude la pagina. Con --no-browser resta attivo finché non lo si interrompe.
Prima di partire installa l'eventuale versione nuova pubblicata su GitHub.
Dopo un aggiornamento chiesto dalla pagina riparte con --resumed: la pagina è già aperta.
"""
import ctypes
import socket
import subprocess
import sys
import traceback

from . import updates
from .config import PORT, PROJECT_DIR


def main():
    if not _is_running() and updates.install_latest():
        _restart(sys.argv[1:])
        return
    from .program import run    # solo ora, per non dipendere da file appena sostituiti
    stay_open = "--no-browser" in sys.argv
    if run(open_browser=not stay_open and "--resumed" not in sys.argv, stay_open=stay_open):
        _restart({*sys.argv[1:], "--resumed"})


def _restart(arguments):
    subprocess.Popen([sys.executable, "-m", "bfstats", *arguments], cwd=PROJECT_DIR)


def _is_running():
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", PORT))
            return False
        except OSError:
            return True


def _show_error():
    """Senza terminale un errore all'avvio passerebbe inosservato."""
    ctypes.windll.user32.MessageBoxW(None, traceback.format_exc(), "Battlefield Stats", 0x10)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        _show_error()
        sys.exit(1)
