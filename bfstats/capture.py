"""Screenshot fatti dal programma con un tasto rapido.

Lo screenshot va nella cartella degli screenshot, con la sottocartella e il nome scelti nelle impostazioni, e si legge
subito: mentre si gioca la pagina non si vede, quindi il risultato si sente e compare per qualche secondo in alto sullo
schermo (toast.py). Se i numeri stanno ancora salendo (mancano i totali di squadra) si riprova da solo.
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
from .toast import Toasts

ATTEMPTS = 3
RETRY_SECONDS = 1.5
_SQUAD_TOTALS = {"squad_kills", "squad_damage"}
_TOKEN = re.compile(r"\{(\w+)\}")
_NOT_ALLOWED = re.compile(r'[<>:"|?*\x00-\x1f]')        # caratteri che Windows non accetta nei nomi
# Due note acute: a posto (anche con l'avviso blu, che dice qualcosa di insolito). Una nota bassa: da controllare.
# Due note basse: non è la schermata giusta
_GOOD = [(880, 90), (1320, 150)]
_SOUNDS = {"ok": _GOOD, "note": _GOOD, "problem": [(440, 500)], "wrong": [(330, 250), (247, 450)]}
_KINDS = {"ok": "ok", "small": "note", "foreign": "note", "incomplete": "problem", "problem": "problem", "weapons": "problem", "wrong": "wrong", "error": "wrong"}
# Il testo dell'avviso sullo schermo, nella lingua scelta nella pagina: (titolo, dettaglio)
MESSAGES = {
    "it": {
        "ok": ("Screenshot salvato", "Letto senza problemi"),
        "small": ("Screenshot salvato", "Letto senza problemi: {players} giocatori nella squadra"),
        "foreign": ("Screenshot salvato", "Letto senza problemi, tranne i nickname in alfabeti non latini"),
        "problem": ("Screenshot salvato, da controllare", "Alcuni dati mancano o non tornano: guarda in Controlli"),
        "weapons": ("Screenshot salvato, ma senza numeri", "È la schermata con le armi: premi F e rifallo"),
        "wrong": ("Screenshot non salvato", "Non è la schermata di fine partita"),
        "error": ("Screenshot non riuscito", "{error}"),
    },
    "en": {
        "ok": ("Screenshot saved", "Read successfully"),
        "small": ("Screenshot saved", "Read successfully: {players} players in the squad"),
        "foreign": ("Screenshot saved", "Read successfully, except nicknames in non-Latin scripts"),
        "problem": ("Screenshot saved, needs checking", "Some data is missing or doesn't add up: see Review"),
        "weapons": ("Screenshot saved, but without numbers", "It's the screen with the weapons: press F and take it again"),
        "wrong": ("Screenshot not saved", "It isn't the end-of-match screen"),
        "error": ("Screenshot failed", "{error}"),
    },
    "es": {
        "ok": ("Captura guardada", "Leída sin problemas"),
        "small": ("Captura guardada", "Leída sin problemas: {players} jugadores en el escuadrón"),
        "foreign": ("Captura guardada", "Leída sin problemas, salvo los nicks en alfabetos no latinos"),
        "problem": ("Captura guardada, hay que revisarla", "Faltan datos o no cuadran: mira en Revisión"),
        "weapons": ("Captura guardada, pero sin números", "Es la pantalla con las armas: pulsa F y repítela"),
        "wrong": ("Captura no guardada", "No es la pantalla de final de partida"),
        "error": ("Captura fallida", "{error}"),
    },
}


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
    """("ok" | "small" | "foreign" | "incomplete" | "problem" | "weapons" | "wrong", messaggio). incomplete: i numeri
    stavano ancora salendo. small: a posto, con una squadra multiplayer di meno di quattro giocatori (il messaggio è
    quanti). foreign: a posto, ma dei nickname sono in cinese, giapponese o coreano e sono rimasti vuoti."""
    try:
        match = read_match(path)
    except NotAMatchScreenshot as error:
        return "wrong", str(error)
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
    """Attiva il tasto rapido secondo le impostazioni. on_saved: dopo ogni screenshot salvato (per importarlo)."""

    def __init__(self, config, on_saved):
        self._config, self._on_saved = config, on_saved
        self._hotkey = None
        self._busy = threading.Lock()       # una pressione durante uno screenshot non ne fa un altro
        self._toasts = Toasts()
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
            verdict, message, path = "error", str(error), None
        finally:
            self._busy.release()
        self.status["last"] = {"time": datetime.now().strftime("%H:%M:%S"), "verdict": verdict, "message": message,
                               "file": path.name if path else ""}
        kind = _KINDS[verdict]
        texts = MESSAGES.get(self._config.language, MESSAGES["en"])
        title, detail = texts["problem" if verdict == "incomplete" else verdict]
        try:
            self._toasts.show(title, detail.format(error=message, players=message), kind)
        finally:       # il suono anche se l'avviso non si può mostrare
            for frequency, milliseconds in _SOUNDS[kind]:
                winsound.Beep(frequency, milliseconds)

    def take(self):
        """Scatta, salva e controlla. Uno screenshot che non è la schermata di fine partita non si tiene."""
        config = self._config
        self._toasts.hide()         # l'avviso di prima non deve finire nello screenshot
        image = screen.grab()       # subito: il nome del file conta gli screenshot della cartella, e può richiedere tempo
        path = target_path(config.screenshots_dir, config.capture_folder, config.capture_file_name, datetime.now())
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(ATTEMPTS):
            if attempt:
                time.sleep(RETRY_SECONDS)
                image = screen.grab()
            image.save(path, quality=95)
            verdict, message = judge(path, config.nickname)
            if verdict != "incomplete":
                break
        if verdict == "wrong":
            path.unlink(missing_ok=True)
            return verdict, message, None
        self._on_saved()
        return verdict, message, path
