"""Cerca nuovi screenshot nella cartella scelta e li trasforma in partite."""
import copy
import hashlib
import re
import time
from datetime import datetime
from pathlib import Path

from .columns import CONFIRMED, MAX_PLAYERS, PLAYER_NUMBERS, player_key
from .config import default_screenshots_dir
from .duplicates import SAME_MOMENT_SECONDS, fill_missing, find_same, is_better, is_retake, with_better_reading
from .names import NameBook, includes
from .reading.reader import NotAMatchScreenshot, read_match

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
# Entro quanto da uno screenshot la sua partita può ancora essere sostituita da una lettura migliore: dopo, l'utente
# potrebbe averla corretta a mano
RECENT_SECONDS = 600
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
    linked = storage.file_matches()
    saved = _Saved(storage.matches(), linked)
    names = NameBook(saved.matches, nickname, storage.renames())
    added = 0
    for done, path in enumerate(new_files):
        on_progress(done, len(new_files))
        # Un file immutato, da rileggere solo per i livelli, resta della sua partita: cercata di nuovo dai dati, se
        # nel frattempo è stata corretta potrebbe entrare una seconda volta
        unchanged = known.get(str(path)) == _file_stamp(path)
        added += _import_file(path, storage, names, saved, nickname, linked.get(str(path)) if unchanged else None)
    return added


class _Saved:
    """Le partite salvate, aggiornate man mano durante l'importazione per non rileggere tutto a ogni file."""

    def __init__(self, matches, linked):
        self.matches = matches
        self.ids = {match["id"] for match in matches}
        self.new = set()        # le partite create da questa importazione
        self.times = {}         # {id: date di modifica dei suoi screenshot}
        for path, match_id in linked.items():
            self.add_time(match_id, Path(path))

    def add_time(self, match_id, path):
        try:
            self.times.setdefault(match_id, []).append(path.stat().st_mtime)
        except OSError:         # spostato o cancellato
            pass

    def close_in_time(self, match, moment, seconds=SAME_MOMENT_SECONDS):
        return any(abs(moment - other) <= seconds for other in self.times.get(match["id"], ()))

    def retaken(self, reading, moment):
        """La partita di cui lo screenshot è un rifacimento (duplicates.is_retake), se è una sola."""
        found = [match for match in self.matches if self.close_in_time(match, moment) and is_retake(reading, match)]
        return found[0] if len(found) == 1 else None

    def may_replace(self, match, moment):
        """Una lettura migliore può prendere il posto di quella salvata solo se è dello stesso momento e se la
        partita non può essere stata corretta a mano: confermata no, e creata da questa importazione o da uno
        screenshot di pochi minuti fa (quello fatto con il tasto rapido, importato subito)."""
        return (match.get("confirmed") != CONFIRMED and self.close_in_time(match, moment)
                and (match["id"] in self.new or self.close_in_time(match, time.time(), RECENT_SECONDS)))


def _import_file(path, storage, names, saved, nickname, linked=None):
    stamp = _stamp(path)
    match_id = linked if linked in saved.ids else _content_id(path)
    if match_id in saved.ids:        # stesso file spostato o copiato, oppure da rileggere per i livelli
        if linked == match_id:
            _reread_levels(path, next(match for match in saved.matches if match["id"] == match_id), storage, names)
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
    moment = path.stat().st_mtime
    original = find_same(match, saved.matches)
    retaken = None if original else saved.retaken(match, moment)
    original = original or retaken
    if original:
        before = copy.deepcopy(original)
        if saved.may_replace(original, moment) and is_better(match, original, nickname):
            better = with_better_reading(original, match)
            original.clear()        # la stessa partita resta nell'elenco
            original.update(better)
        else:
            fill_missing(original, match)
            _fix_levels(original, match)
        storage.save_match(original)
        storage.save_file(str(path), stamp, original["id"])
        saved.add_time(original["id"], path)
        if retaken:         # unita solo per il tempo: l'utente la vede in Controlli e può separarla
            storage.save_retake(str(path), original["id"], match_id, before, original, match)
        return False
    date, hour = played_at(path)
    new = {"id": match_id, "date": date, "time": hour, "file": path.name, **match}
    storage.save_match(new)
    storage.save_file(str(path), stamp, match_id)
    saved.matches.append(new)
    saved.ids.add(match_id)
    saved.new.add(match_id)
    saved.add_time(match_id, path)
    return True


def _reread_levels(path, saved, storage, names):
    """Corregge i livelli di una partita già salvata rileggendo il suo screenshot."""
    try:
        match = read_match(path)
    except (NotAMatchScreenshot, OSError):
        return
    names.apply(match)
    if _fix_levels(saved, match):
        storage.save_match(saved)


def _fix_levels(saved, read):
    """Mette in saved i livelli appena letti. I giocatori si abbinano per i quattro numeri della scheda, se no per
    nickname: nel foglio o nella finestra di correzione possono aver cambiato posto. Restituisce se è cambiato."""
    def card(match, slot):
        numbers = tuple(match.get(player_key(slot, field)) for field in PLAYER_NUMBERS)
        return numbers if None not in numbers else None

    changed = False
    slots = range(1, MAX_PLAYERS + 1)
    for slot in slots:
        level, name = read.get(player_key(slot, "level")), read.get(player_key(slot, "name"))
        found = [other for other in slots if card(read, slot) and card(saved, other) == card(read, slot)]
        if len(found) != 1:
            found = [other for other in slots if name and saved.get(player_key(other, "name")) == name]
        if level is not None and len(found) == 1 and saved.get(player_key(found[0], "level")) != level:
            saved[player_key(found[0], "level")] = level
            changed = True
    return changed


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


def _file_stamp(path):
    info = path.stat()
    return f"{info.st_size}-{int(info.st_mtime)}"


def _stamp(path):
    """"livelli": gli screenshot importati prima che i livelli si leggessero bene si rileggono una volta."""
    return f"{_file_stamp(path)} livelli"


def _rejected_stamp(path, nickname):
    return f"{_stamp(path)} lettore {READER_VERSION} {nickname}"


def _content_id(path):
    """Identificativo dal contenuto: resta valido se il file cambia nome o cartella."""
    return "p-" + hashlib.sha1(path.read_bytes()).hexdigest()[:10]
