"""Cerca nuovi screenshot nella cartella scelta e li trasforma in partite."""
import hashlib
import re
from datetime import datetime
from pathlib import Path

from .columns import MATCH_FIELDS, NAME_KEYS, PLAYER_FIELDS
from .duplicates import find_same
from .names import NameBook
from .reading.reader import NotAMatchScreenshot, read_match

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".bmp"}


def import_folder(folder, storage, nickname="", on_progress=lambda done, total: None):
    """Legge solo i file nuovi o modificati. Restituisce quante partite ha aggiunto."""
    root = Path(folder)
    if not folder or not root.is_dir():
        raise FileNotFoundError(f"Cartella degli screenshot non trovata: {folder or '(non impostata)'}")

    known = storage.file_stamps()
    new_files = [
        path for path in sorted(root.rglob("*"))
        if path.suffix.lower() in IMAGE_TYPES and known.get(str(path)) != _stamp(path)
    ]
    matches = storage.matches()
    names = NameBook(matches, nickname, storage.renames())
    seen = {match["id"] for match in matches} | storage.deleted_ids()
    added = 0
    for done, path in enumerate(new_files):
        on_progress(done, len(new_files))
        added += _import_file(path, storage, names, seen)
    return added


def _import_file(path, storage, names, seen):
    stamp = _stamp(path)
    match_id = _content_id(path)
    if match_id in seen:        # stesso file spostato, copiato o già eliminato
        storage.save_file(str(path), stamp, match_id)
        return False
    try:
        match = read_match(path)
    except (NotAMatchScreenshot, OSError) as error:
        storage.save_file(str(path), stamp, error=str(error))
        return False
    names.apply(match)
    original = find_same(match, storage.matches())
    if original:
        _fill_missing(original, match)
        storage.save_match(original)
        storage.save_file(str(path), stamp, original["id"])
        return False
    date, time = played_at(path)
    storage.save_match({"id": match_id, "date": date, "time": time, "file": path.name, **match})
    storage.save_file(str(path), stamp, match_id)
    seen.add(match_id)
    return True


def _fill_missing(original, other):
    """Completa i dati mancanti; i giocatori si abbinano per nickname, non per posizione."""
    pairs = [(key, key) for key in MATCH_FIELDS]
    slots = {other[key]: key.removesuffix("name") for key in NAME_KEYS if other.get(key)}
    for key in NAME_KEYS:
        if original.get(key) in slots:
            pairs += [(key.removesuffix("name") + field.key, slots[original[key]] + field.key)
                      for field in PLAYER_FIELDS]
    for mine, theirs in pairs:
        if original.get(mine) is None:
            original[mine] = other.get(theirs)


def played_at(path):
    """Data e ora dal nome "N - AAAA-MM-GG - HHh"; i minuti dalla data del file.

    I minuti servono solo a ordinare le partite della stessa ora, e si usano
    solo se la data del file è coerente con il nome.
    """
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


def _content_id(path):
    """Identificativo dal contenuto: resta valido se il file cambia nome o cartella."""
    return "p-" + hashlib.sha1(path.read_bytes()).hexdigest()[:10]
