"""Screenshot fatti dal programma con un tasto rapido.

Lo screenshot va nella cartella degli screenshot, con la sottocartella e il nome scelti nelle impostazioni, e si legge
subito: mentre si gioca la pagina non si vede, quindi il risultato si sente e compare per qualche secondo in alto sullo
schermo (toast.py), oppure nel post-partita, se attivato (post_match.py). Se i numeri stanno ancora salendo (mancano i totali di squadra) si riprova da solo.
Uno screenshot con gli stessi dati di uno già fatto (il tasto premuto due volte) non si tiene.
"""
import re
import threading
import time
import winsound
from datetime import datetime
from pathlib import Path

from . import checks, screen
from .duplicates import is_identical
from .hotkey import Hotkey, HotkeyError
from .importer import IMAGE_TYPES, played_at
from .names import NameBook
from .post_match import PostMatch
from .reading.reader import NotAMatchScreenshot, read_match
from .toast import Toasts

ATTEMPTS = 3
RETRY_SECONDS = 1.5
RECENT_READINGS = 5
_SQUAD_TOTALS = {"squad_kills", "squad_damage"}
_TOKEN = re.compile(r"\{(\w+)\}")
_NOT_ALLOWED = re.compile(r'[<>:"|?*\x00-\x1f]')        # caratteri che Windows non accetta nei nomi
# Due note acute: a posto (anche con l'avviso blu, che dice qualcosa di insolito). Una nota bassa: da controllare.
# Due note basse: non è la schermata giusta. Una nota acuta breve: già fatto, niente da fare
_GOOD = [(880, 90), (1320, 150)]
_SOUNDS = {"ok": _GOOD, "note": _GOOD, "problem": [(440, 500)], "wrong": [(330, 250), (247, 450)]}
_VERDICT_SOUNDS = {"already": [(880, 120)]}
_KINDS = {"ok": "ok", "small": "note", "foreign": "note", "already": "note", "incomplete": "problem", "problem": "problem", "weapons": "problem", "wrong": "wrong", "error": "wrong"}
# Il testo dell'avviso sullo schermo, nella lingua scelta nella pagina: (titolo, dettaglio)
MESSAGES = {
    "it": {
        "ok": ("Screenshot salvato", "Letto senza problemi"),
        "small": ("Screenshot salvato", "Letto senza problemi: {players} giocatori nella squadra"),
        "foreign": ("Screenshot salvato", "Letto senza problemi, tranne i nickname in alfabeti non latini"),
        "problem": ("Screenshot salvato, da controllare", "Alcuni dati mancano o non tornano: guarda in Controlli"),
        "weapons": ("Screenshot salvato, ma senza numeri", "È la schermata con le armi: premi F e rifallo"),
        "wrong": ("Screenshot non salvato", "Non è la schermata di fine partita"),
        "already": ("Screenshot già fatto", "Uguale a quello di prima: non è stato salvato di nuovo"),
        "error": ("Screenshot non riuscito", "{error}"),
    },
    "en": {
        "ok": ("Screenshot saved", "Read successfully"),
        "small": ("Screenshot saved", "Read successfully: {players} players in the squad"),
        "foreign": ("Screenshot saved", "Read successfully, except nicknames in non-Latin scripts"),
        "problem": ("Screenshot saved, needs checking", "Some data is missing or doesn't add up: see Review"),
        "weapons": ("Screenshot saved, but without numbers", "It's the screen with the weapons: press F and take it again"),
        "wrong": ("Screenshot not saved", "It isn't the end-of-match screen"),
        "already": ("Screenshot already taken", "Same as the previous one: it wasn't saved again"),
        "error": ("Screenshot failed", "{error}"),
    },
}


def tokens(now):
    """I valori che si possono usare nei nomi, fra graffe. La settimana è quella ISO, senza l'anno: W51.
    {number} si conosce solo dopo aver scelto la cartella (target_path)."""
    return {
        "year": f"{now:%Y}", "month": f"{now:%m}", "day": f"{now:%d}", "week": f"W{now:%V}",
        "hour": f"{now:%H}", "minute": f"{now:%M}", "second": f"{now:%S}", "number": "0",
    }


def target_path(root, folder_pattern, name_pattern, now):
    """Dove salvare lo screenshot. Non sovrascrive mai un file che c'è già. {number} conta le immagini della sola
    cartella di destinazione: con una sottocartella a settimana riparte da 1 ogni settimana."""
    root = Path(root)
    values = tokens(now)
    fill = lambda pattern: _NOT_ALLOWED.sub("", _TOKEN.sub(lambda m: values.get(m[1], m[0]), pattern))
    # La sottocartella può averne altre dentro ("{year}/{month}"), ma non uscire dalla cartella scelta
    parts = [part.strip(" .") for part in re.split(r"[\\/]", fill(folder_pattern))]
    folder = root.joinpath(*[part for part in parts if part])
    existing = folder.iterdir() if folder.is_dir() else []
    values["number"] = str(1 + sum(1 for path in existing if path.is_file() and path.suffix.lower() in IMAGE_TYPES))
    name = re.sub(r"[\\/]", "-", fill(name_pattern)).strip(" .") or fill("{year}-{month}-{day} {hour}-{minute}-{second}")
    path, copy = folder / f"{name}.jpg", 2
    while path.exists():
        path, copy = folder / f"{name} ({copy}).jpg", copy + 1
    return path


def judge(path, nickname="", names=None):
    """("ok" | "small" | "foreign" | "incomplete" | "problem" | "weapons" | "wrong", messaggio). incomplete: i numeri
    stavano ancora salendo. small: a posto, con una squadra multiplayer di meno di quattro giocatori (il messaggio è
    quanti). foreign: a posto, ma dei nickname sono in cinese, giapponese o coreano e sono rimasti vuoti.
    names: il NameBook dell'importazione, perché il giudizio sia quello che si vedrà poi in Controlli."""
    try:
        match = read_match(path)
    except NotAMatchScreenshot as error:
        return "wrong", str(error)
    if names:
        names.apply(match)
    if checks.weapons_view_slots(match):
        return "weapons", checks.WEAPONS_VIEW
    found = checks.find_issues([{**match, "id": "", "date": "-"}], nickname).get("", [])
    if any(issue["field"] in _SQUAD_TOTALS for issue in found):
        return "incomplete", found[0]["message"]
    if found:
        return "problem", found[0]["message"]
    players = checks.small_squad(match)
    if players:
        return "small", str(players)
    return ("foreign", "") if match.get("foreign_names") else ("ok", "")


class Capturer:
    """Attiva i tasti rapidi secondo le impostazioni: lo screenshot e la riapertura del post-partita. on_saved: dopo ogni screenshot salvato (per importarlo).
    storage: le partite salvate e i nick corretti, per leggere i nomi come li legge l'importazione.
    on_correct: "Correggi" nel post-partita, con il percorso dello screenshot o l'id."""

    def __init__(self, config, storage, on_saved, on_correct=lambda path, match_id: None):
        self._config, self._storage, self._on_saved = config, storage, on_saved
        self._hotkeys = []
        self._busy = threading.Lock()       # una pressione durante uno screenshot non ne fa un altro
        self._toasts = Toasts()
        self._post_match = PostMatch(config, storage, on_correct)
        self._recent = []       # le ultime partite lette e salvate, (percorso, partita), dalla più recente
        self._shown = None      # la partita dell'ultimo screenshot, per il post-partita
        self.status = {"active": False, "error": "", "recap_error": "", "last": None}

    def apply(self):
        """Da chiamare all'avvio e dopo ogni modifica delle impostazioni."""
        while self._hotkeys:
            self._hotkeys.pop().stop()
        self.status = {**self.status, "active": False, "error": "", "recap_error": ""}
        if self._config.capture_enabled:
            self.status["error"] = self._listen(self._config.capture_hotkey, self._pressed)
            self.status["active"] = not self.status["error"]
        if self._config.post_match:
            self.status["recap_error"] = self._listen(self._config.recap_hotkey, self._post_match.toggle)
        self._post_match.hotkey_active = self._config.post_match and not self.status["recap_error"]

    def _listen(self, combination, action):
        """Attiva un tasto rapido. Restituisce il problema, vuoto se funziona."""
        try:
            self._hotkeys.append(Hotkey(combination, action))
            return ""
        except HotkeyError as error:
            return str(error)

    def _pressed(self):
        if self._busy.acquire(blocking=False):
            threading.Thread(target=self._shoot, daemon=True).start()

    def _shoot(self):
        try:
            verdict, message, path = self.take()
        except Exception as error:      # mentre si gioca nessuno vede un errore: si sente e resta nello stato
            verdict, message, path = "error", str(error), None
        finally:
            self._busy.release()
        self.status["last"] = {"time": datetime.now().strftime("%H:%M:%S"), "verdict": verdict, "message": message,
                               "file": path.name if path else ""}
        kind = _KINDS[verdict]
        texts = MESSAGES.get(self._config.language, MESSAGES["en"])
        title, detail = texts["problem" if verdict == "incomplete" else verdict]
        try:
            detail = detail.format(error=message, players=message)
            if path and self._config.post_match:        # solo di una partita salvata; l'esito è scritto lì
                self._post_match.show(path, self._shown, (title, detail, kind))
            else:
                self._toasts.show(title, detail, kind)
        finally:       # il suono anche se l'avviso non si può mostrare
            for frequency, milliseconds in _VERDICT_SOUNDS.get(verdict, _SOUNDS[kind]):
                winsound.Beep(frequency, milliseconds)

    def take(self):
        """Scatta, salva e controlla: (verdetto, messaggio, file della partita). Uno screenshot che non è la schermata di
        fine partita non si tiene. Di uno già fatto non si tiene la copia, e il file è quello di prima."""
        config = self._config
        self._toasts.hide()         # l'avviso e il post-partita di prima non devono finire nello screenshot
        self._post_match.hide()
        image = screen.grab()       # subito: il nome del file conta gli screenshot della cartella, e può richiedere tempo
        path = target_path(config.screenshots_dir, config.capture_folder, config.capture_file_name, datetime.now())
        path.parent.mkdir(parents=True, exist_ok=True)
        names = NameBook(self._storage.matches(), config.nickname, self._storage.renames())
        for attempt in range(ATTEMPTS):
            if attempt:
                time.sleep(RETRY_SECONDS)
                image = screen.grab()
            image.save(path, quality=95)
            verdict, message = judge(path, config.nickname, names)
            if verdict != "incomplete":
                break
        if verdict == "wrong":
            path.unlink(missing_ok=True)
            return verdict, message, None
        reading = read_match(path)      # già letto da judge: la lettura è ancora in memoria
        names.apply(reading)
        same = self._already_saved(reading)
        if same:
            path.unlink(missing_ok=True)
            known, self._shown = same
            return "already", "", known
        # Anche le letture non ancora importate: con il tasto premuto due volte l'importazione può essere in corso
        date, hour = played_at(path)
        self._shown = {**reading, "date": date, "time": hour}
        self._recent = [(path, self._shown), *self._recent][:RECENT_READINGS]
        self._on_saved()
        return verdict, message, path

    def _already_saved(self, reading):
        """(percorso, partita) di uno screenshot con gli stessi dati; il percorso è None se il file non c'è più."""
        for match in self._storage.matches():
            if is_identical(reading, match):
                return self._storage.match_path(match["id"]), match
        return next(((path, match) for path, match in self._recent if is_identical(reading, match)), None)
