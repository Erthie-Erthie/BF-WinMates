"""Avvio: python -m bfstats [--no-browser]

Con l'icona sul desktop parte senza terminale e si chiude da solo quando si
chiude la pagina. Con --no-browser resta attivo finché non lo si interrompe.
Prima di partire installa l'eventuale versione nuova pubblicata su GitHub.
Dopo un aggiornamento chiesto dalla pagina riparte con --resumed: la pagina è già aperta.
"""
import ctypes
import json
import socket
import subprocess
import sys
import time
import traceback
import urllib.request

from . import updates
from .config import PORT, PROJECT_DIR

RUNNING_TIMEOUT = 20    # secondi concessi al programma già attivo per aggiornarsi


def main():
    if _is_running():
        _update_running_program()
    elif updates.install_latest():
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


def _update_running_program():
    """Il programma resta attivo per un po' dopo la chiusura della pagina, o se ne è rimasta aperta
    una: chi preme l'icona si aspetta comunque l'ultima versione. Se si aggiorna, aspetta che
    liberi la porta; poi riparte questo programma o quello nuovo, il primo che arriva."""
    request = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/api/update", data=b"{}", headers={"Content-Type": "application/json"})
    deadline = time.monotonic() + RUNNING_TIMEOUT
    try:
        with urllib.request.urlopen(request, timeout=RUNNING_TIMEOUT) as response:
            installed = json.loads(response.read())["installed"]
    except (OSError, ValueError, LookupError):
        return      # senza rete o già in chiusura: si apre la versione che c'è
    while installed and _is_running() and time.monotonic() < deadline:
        time.sleep(0.1)


def _show_error():
    """Senza terminale un errore all'avvio passerebbe inosservato."""
    ctypes.windll.user32.MessageBoxW(None, traceback.format_exc(), "Battlefield Stats", 0x10)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        _show_error()
        sys.exit(1)
