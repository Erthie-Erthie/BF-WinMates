"""Screenshot fatti dal programma con un tasto rapido.

Lo screenshot va nella cartella degli screenshot, con la sottocartella e il nome scelti nelle impostazioni, e si legge
subito: mentre si gioca la pagina non si vede, quindi il risultato si sente. Se i numeri stanno ancora salendo
(mancano i totali di squadra) si riprova da solo.
"""
import re
import threading
import time
import winsound
from datetime import datetime
from pathlib import Path

from . import checks, screen
from .hotkey import Hotkey, HotkeyError
from .importer import IMAGE_TYPES
from .reading.reader import NotAMatchScreenshot, read_match

ATTEMPTS = 3
RETRY_SECONDS = 1.5
_SQUAD_TOTALS = {"squad_kills", "squad_damage"}
_TOKEN = re.compile(r"\{(\w+)\}")
_NOT_ALLOWED = re.compile(r'[<>:"|?*\x00-\x1f]')        # caratteri che Windows non accetta nei nomi
# Due note acute: a posto. Una nota bassa: da controllare. Due note basse: non è la schermata giusta
_SOUNDS = {"ok": [(880, 90), (1320, 150)], "problem": [(440, 500)], "wrong": [(330, 250), (247, 450)]}


def tokens(now, number):
    """I valori che si possono usare nei nomi, fra graffe. La settimana è quella ISO, con il suo anno: 2026-W51."""
    return {
        "year": f"{now:%Y}", "month": f"{now:%m}", "day": f"{now:%d}", "week": f"{now:%G}-W{now:%V}",
        "hour": f"{now:%H}", "minute": f"{now:%M}", "second": f"{now:%S}", "number": str(number),
    }


def target_path(root, folder_pattern, name_pattern, now):
    """Dove salvare lo screenshot. Non sovrascrive mai un file che c'è già."""
    root = Path(root)
    values = tokens(now, 1 + sum(1 for path in root.rglob("*") if path.suffix.lower() in IMAGE_TYPES))
    fill = lambda pattern: _NOT_ALLOWED.sub("", _TOKEN.sub(lambda m: values.get(m[1], m[0]), pattern))
    # La sottocartella può averne altre dentro ("{year}/{month}"), ma non uscire dalla cartella scelta
    parts = [part.strip(" .") for part in re.split(r"[\\/]", fill(folder_pattern))]
    folder = root.joinpath(*[part for part in parts if part])
    name = re.sub(r"[\\/]", "-", fill(name_pattern)).strip(" .") or fill("{year}-{month}-{day} {hour}-{minute}-{second}")
    path, copy = folder / f"{name}.jpg", 2
    while path.exists():
        path, copy = folder / f"{name} ({copy}).jpg", copy + 1
    return path


def judge(path, nickname=""):
    """("ok" | "incomplete" | "problem" | "wrong", messaggio). incomplete: i numeri stavano ancora salendo."""
    try:
        match = read_match(path)
    except NotAMatchScreenshot as error:
        return "wrong", str(error)
    if checks.weapons_view_slots(match):
        return "problem", checks.WEAPONS_VIEW
    found = checks.find_issues([{**match, "id": "", "date": "-"}], nickname).get("", [])
    if any(issue["field"] in _SQUAD_TOTALS for issue in found):
        return "incomplete", found[0]["message"]
    return ("problem", found[0]["message"]) if found else ("ok", "")


class Capturer:
    """Attiva il tasto rapido secondo le impostazioni. on_saved: dopo ogni screenshot salvato (per importarlo)."""

    def __init__(self, config, on_saved):
        self._config, self._on_saved = config, on_saved
        self._hotkey = None
        self._busy = threading.Lock()       # una pressione durante uno screenshot non ne fa un altro
        self.status = {"active": False, "error": "", "last": None}

    def apply(self):
        """Da chiamare all'avvio e dopo ogni modifica delle impostazioni."""
        if self._hotkey:
            self._hotkey.stop()
            self._hotkey = None
        self.status = {**self.status, "active": False, "error": ""}
        if not self._config.capture_enabled:
            return
        try:
            self._hotkey = Hotkey(self._config.capture_hotkey, self._pressed)
            self.status["active"] = True
        except HotkeyError as error:
            self.status["error"] = str(error)

    def _pressed(self):
        if self._busy.acquire(blocking=False):
            threading.Thread(target=self._shoot, daemon=True).start()

    def _shoot(self):
        try:
            verdict, message, path = self.take()
        except Exception as error:      # mentre si gioca nessuno vede un errore: si sente e resta nello stato
            verdict, message, path = "wrong", str(error), None
        finally:
            self._busy.release()
        self.status["last"] = {"time": datetime.now().strftime("%H:%M:%S"), "verdict": verdict, "message": message,
                               "file": path.name if path else ""}
        for frequency, milliseconds in _SOUNDS["problem" if verdict == "incomplete" else verdict]:
            winsound.Beep(frequency, milliseconds)

    def take(self):
        """Scatta, salva e controlla. Uno screenshot che non è la schermata di fine partita non si tiene."""
        config = self._config
        path = target_path(config.screenshots_dir, config.capture_folder, config.capture_file_name, datetime.now())
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(ATTEMPTS):
            if attempt:
                time.sleep(RETRY_SECONDS)
            screen.grab().save(path, quality=95)
            verdict, message = judge(path, config.nickname)
            if verdict != "incomplete":
                break
        if verdict == "wrong":
            path.unlink(missing_ok=True)
            return verdict, message, None
        self._on_saved()
        return verdict, message, path
