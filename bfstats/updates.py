"""Aggiorna il programma all'ultima release pubblicata su GitHub, senza bisogno di Git.

Le pubblicazioni fra una release e l'altra non arrivano agli utenti: la versione la decide chi crea la release.

Dipende solo da config e dalla libreria standard: se una versione pubblicata ha un
errore altrove, quella corretta deve comunque poter arrivare.
"""
import io
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from http.client import HTTPException
from pathlib import Path

from .config import DATA_DIR, PROJECT_DIR, USER_AGENT

REPOSITORY = "Erthie-Erthie/BF-WinMates"
BRANCH = "main"
LATEST_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
ARCHIVE_URL = f"https://codeload.github.com/{REPOSITORY}/zip/refs/tags/"
HEADERS = {"User-Agent": USER_AGENT}
TIMEOUT = 10

INSTALLED_PATH = DATA_DIR / "version.json"
# Contiene il nome del PC su cui si modifica il programma: lì un aggiornamento cancellerebbe
# il lavoro non ancora pubblicato. Se la cartella viene copiata altrove, non ha effetto.
DEVELOPMENT_PATH = PROJECT_DIR / ".dev"

_STARTED = time.time()      # l'interfaccia lo confronta per capire quando il programma è ripartito
_problem = None     # perché l'ultimo controllo non è riuscito


def status():
    return {"installed": _installed(), "development": _is_development(), "problem": _problem, "started": _STARTED}


def install_latest():
    """Installa la versione pubblicata, se è nuova. Restituisce True se bisogna riavviare."""
    global _problem
    _problem = None
    if _is_development():
        return False
    try:
        latest = _latest()
        if latest["version"] == _installed().get("version"):
            return False
        _install(_download(ARCHIVE_URL + latest["tag"]))
        # Per ultimo: se qualcosa si interrompe prima, al prossimo avvio si riprova
        INSTALLED_PATH.write_text(json.dumps(latest, ensure_ascii=False), encoding="utf-8")
        return True
    except (OSError, HTTPException, ValueError, LookupError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        _problem = str(error)       # senza rete, o se cade a metà, si usa la versione che c'è
        return False


def _is_development():
    return DEVELOPMENT_PATH.exists() and DEVELOPMENT_PATH.read_text().strip() == platform.node()


def _installed():
    try:
        return json.loads(INSTALLED_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _latest():
    answer = json.loads(_download(LATEST_URL))
    return {"version": answer["tag_name"].removeprefix("v"), "tag": answer["tag_name"],
            "date": answer["published_at"], "url": answer["html_url"]}


def _download(url):
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read()


def _install(archive):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    # Nella stessa unità del programma: così ogni file viene sostituito in un colpo solo
    with tempfile.TemporaryDirectory(dir=DATA_DIR) as folder:
        with zipfile.ZipFile(io.BytesIO(archive)) as content:
            content.extractall(folder)
        [root] = Path(folder).iterdir()     # GitHub mette tutto in una sola cartella
        _install_requirements(root / "requirements.txt")
        for file in [path for path in root.rglob("*") if path.is_file()]:
            target = PROJECT_DIR / file.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(file, target)


def _install_requirements(new):
    current = PROJECT_DIR / "requirements.txt"
    if current.exists() and current.read_bytes() == new.read_bytes():
        return
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(new)],
        capture_output=True, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
