"""Cerca nuovi screenshot nella cartella scelta e li trasforma in partite."""
import hashlib
import re
from datetime import datetime
from pathlib import Path

from .config import default_screenshots_dir
from .duplicates import fill_missing, find_same
from .names import NameBook, includes
from .reading.reader import NotAMatchScreenshot, read_match

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
# Da aumentare quando il lettore impara schermate nuove: i file scartati prima vengono riletti una volta
READER_VERSION = 5      # 2: multiplayer; 3: durata su sfondo chiaro; 4: schermata con le armi; 5: gioco in italiano


def folder_usage(folder):
    """Quanti screenshot ci sono nella cartella, sottocartelle comprese, e quanto spazio occupa tutto."""
    root = Path(folder) if folder else None
    if root is None or not root.is_dir():
        return None
    screenshots = size = 0
    for path in root.rglob("*"):
        try:
            size += path.stat().st_size if path.is_file() else 0
        except OSError:         # cancellato in questo momento
            continue
        screenshots += path.suffix.lower() in IMAGE_TYPES
    return {"screenshots": screenshots, "bytes": size}


def import_folder(folder, storage, nickname="", on_progress=lambda done, total: None):
    """Legge solo i file nuovi o modificati. Restituisce quante partite ha aggiunto."""
    root = Path(folder)
    if folder and folder == default_screenshots_dir():     # quella predefinita si crea alla prima importazione
        root.mkdir(parents=True, exist_ok=True)
    if not folder or not root.is_dir():
        raise FileNotFoundError(f"Cartella degli screenshot non trovata: {folder or '(non impostata)'}")

    known = storage.file_stamps()
    rejected = {entry["file"] for entry in storage.rejected_files()}

    def expected(path):
        """Un file scartato si rilegge finché non è stato scartato dalla versione attuale del lettore, con il
        nickname attuale (corretto il nickname nelle impostazioni, le partite in cui c'era tornano buone)."""
        return _rejected_stamp(path, nickname) if str(path) in rejected else _stamp(path)

    new_files = [
        path for path in sorted(root.rglob("*"))
        if path.suffix.lower() in IMAGE_TYPES and known.get(str(path)) != expected(path)
    ]
    matches = storage.matches()
    names = NameBook(matches, nickname, storage.renames())
    seen = {match["id"] for match in matches}
    added = 0
    for done, path in enumerate(new_files):
        on_progress(done, len(new_files))
        added += _import_file(path, storage, names, (matches, seen), nickname)
    return added


def _import_file(path, storage, names, saved, nickname):
    """saved: (partite salvate, i loro id), aggiornati qui man mano, per non rileggere tutto a ogni file."""
    matches, seen = saved
    stamp = _stamp(path)
    match_id = _content_id(path)
    if match_id in seen:        # stesso file spostato o copiato
        storage.save_file(str(path), stamp, match_id)
        return False
    try:
        match = read_match(path)
        names.apply(match)
        # Le statistiche sono di chi usa il programma: una partita giocata senza di lui non conta
        if nickname and not includes(match, nickname):
            raise NotAMatchScreenshot(f"Fra i giocatori non c'è {nickname}, il nickname delle impostazioni: "
                                      "lo screenshot non viene usato")
    except (NotAMatchScreenshot, OSError) as error:
        storage.save_file(str(path), _rejected_stamp(path, nickname), error=str(error))
        return False
    original = find_same(match, matches)
    if original:
        fill_missing(original, match)
        storage.save_match(original)
        storage.save_file(str(path), stamp, original["id"])
        return False
    date, time = played_at(path)
    new = {"id": match_id, "date": date, "time": time, "file": path.name, **match}
    storage.save_match(new)
    storage.save_file(str(path), stamp, match_id)
    matches.append(new)
    seen.add(match_id)
    return True


def played_at(path):
    """Data e ora dal nome "N - AAAA-MM-GG - HHh"; i minuti dalla data del file.

    I minuti servono solo a ordinare le partite della stessa ora, e si usano
    solo se la data del file è coerente con il nome. Con data e ora complete nel nome, come negli screenshot
    salvati dal gioco ("Battlefield_6_Screenshot_2026.12.15_-_18.41.16.76"), vale il nome.
    """
    full = re.search(r"(\d{4})[-._](\d{2})[-._](\d{2})\D+(\d{1,2})[-.:_](\d{2})[-.:_]\d{2}", path.stem)
    if full:
        return f"{full[1]}-{full[2]}-{full[3]}", f"{int(full[4]):02d}:{full[5]}"
    modified = datetime.fromtimestamp(path.stat().st_mtime)
    found = re.search(r"(\d{4}-\d{2}-\d{2})\D+(\d{1,2})h", path.stem)
    if not found:
        return modified.strftime("%Y-%m-%d"), modified.strftime("%H:%M")
    date, hour = found[1], int(found[2])
    same_hour = modified.strftime("%Y-%m-%d") == date and modified.hour == hour
    return date, f"{hour:02d}:{modified.minute if same_hour else 0:02d}"


def _stamp(path):
    info = path.stat()
    return f"{info.st_size}-{int(info.st_mtime)}"


def _rejected_stamp(path, nickname):
    return f"{_stamp(path)} lettore {READER_VERSION} {nickname}"


def _content_id(path):
    """Identificativo dal contenuto: resta valido se il file cambia nome o cartella."""
    return "p-" + hashlib.sha1(path.read_bytes()).hexdigest()[:10]
