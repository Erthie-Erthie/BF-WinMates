"""Post-partita: dopo uno screenshot fatto con il tasto rapido, il riepilogo della partita sopra il gioco, con il
confronto con le due precedenti della stessa modalità. Il disegno è in post_match_picture.py.

Lo screenshot si rimpicciolisce fino al riquadro (shutter.py). Resta finché non si chiude con la X, o finché non si
torna a giocare. "Correggi" apre la partita nella pagina del programma.
Si sposta e si ridimensiona: posto e misura restano salvati. Con il suo tasto si riapre (reopen).
I danni dei singoli giocatori arrivano dai totali ufficiali dopo la partita: finché è aperto, si aggiorna da solo.
"""
import threading
import time
from datetime import datetime

from PIL import Image

from . import config as config_module
from . import screen, shutter
from .checks import find_issues
from .columns import MAX_PLAYERS, PLAYER_NUMBERS, VICTORY, is_multiplayer, player_key
from .duplicates import is_retake, is_same_match
from .overlay import MAX_ZOOM, MIN_ZOOM, Overlay, Place, position, scale_of
from .post_match_picture import picture

COMPARED = 2                # la penultima e la terzultima
REFRESH_SECONDS = 3
# Mentre si gioca il puntatore è nascosto e la X non si può cliccare: dopo un po' sparisce da solo. In ogni caso non resta
# più di MAX_SECONDS, che lasciano arrivare i danni (letti ogni 5 minuti)
SECONDS_WITHOUT_MOUSE = 45
MAX_SECONDS = 6 * 60
SAME_MOMENT_MINUTES = 1
_NUMBERS = (*PLAYER_NUMBERS, "damage")
_SHARED = ("damage", "kills", "deaths", "assists")          # le voci con la percentuale sul totale della squadra


def summary(match, aliases=None, teammate_damage=True):
    """I dati del riepilogo: {"mode", "placement", "outcome", ..., "players": [{"name", "kills", "kills_share", ...}]}.
    Le percentuali sono None quando non si conosce il totale. Zero morti contano come una, come in stats.js."""
    players = []
    for slot in range(1, MAX_PLAYERS + 1):
        name, numbers = match.get(player_key(slot, "name")), {f: match.get(player_key(slot, f)) for f in _NUMBERS}
        if not name and all(numbers[field] is None for field in PLAYER_NUMBERS):
            continue
        if slot > 1 and not teammate_damage:        # spenti nelle Impostazioni: non si mostrano, come nella pagina
            numbers["damage"] = None
        kills, assists, deaths = numbers["kills"], numbers["assists"], numbers["deaths"]
        known = None not in (kills, deaths)
        players.append({
            "name": (aliases or {}).get(name, name) or "", "is_me": slot == 1, **numbers,
            "kill_death": kills / max(1, deaths) if known else None,
            "kda": (kills + assists) / max(1, deaths) if known and assists is not None else None,
        })
    # I totali letti possono essere più bassi del vero (screenshot durante l'animazione): vale il più alto
    read = {"kills": match.get("squad_kills"), "damage": match.get("squad_damage")}
    for field in _SHARED:
        values = [player[field] for player in players]
        complete = sum(values) if values and None not in values else None
        total = max((value for value in (complete, read.get(field)) if value is not None), default=None)
        for player in players:
            player[f"{field}_share"] = player[field] / total if total and player[field] is not None else None
    return {
        **{key: match.get(key) for key in ("mode", "map", "duration", "date", "time", "placement", "squad_kills", "squad_damage")},
        "won": match.get("outcome") == VICTORY if match.get("outcome") else None,
        "multiplayer": is_multiplayer(match), "players": players,
    }


def previous(match, matches, count=COMPARED):
    """Le partite giocate prima nella stessa modalità, dalla più recente. Quad, Duo, Trio e le altre non si mescolano
    mai. matches: dalla più vecchia; può già contenere la partita stessa, anche da uno screenshot rifatto."""
    def is_other(other):
        same = other.get("id") == match.get("id") if match.get("id") else False
        retaken = is_retake(match, other) and _minutes_between(match, other) <= SAME_MOMENT_MINUTES
        return not same and not retaken and not is_same_match(match, other)

    before = [other for other in matches
              if other.get("mode") == match.get("mode") and _moment(other) <= _moment(match) and is_other(other)]
    return before[::-1][:count]


def _moment(match):
    return match.get("date") or "", match.get("time") or ""


def _minutes_between(first, second):
    try:
        a, b = (datetime.strptime(" ".join(_moment(match)), "%Y-%m-%d %H:%M") for match in (first, second))
    except ValueError:
        return float("inf")
    return abs((a - b).total_seconds()) / 60


class PostMatch:
    """on_correct(percorso dello screenshot): l'utente vuole correggere la partita."""

    def __init__(self, config, storage, on_correct):
        self._config, self._storage, self._on_correct = config, storage, on_correct
        self._overlay = Overlay()
        self._cancelled = threading.Event()     # interrompe l'animazione in corso
        self._presented = threading.Event()     # l'animazione è finita
        self._presented.set()
        self._last = None       # l'ultimo mostrato: (percorso dello screenshot, partita, esito)
        self.hotkey_active = False      # il tasto per riaprirlo funziona: si ricorda nel riquadro

    def hide(self):
        self._cancelled.set()
        self._presented.wait(2)
        self._overlay.hide()

    def show(self, path, match, status):
        """match: la lettura dello screenshot con data e ora, forse non ancora importata. status: (titolo, dettaglio,
        tipo di avviso) dello screenshot, come nell'avviso che questo riquadro sostituisce."""
        self._last = path, match, status
        self._open(path, match, status, animated=True)

    def reopen(self):
        """L'ultimo mostrato; se da quando il programma è aperto non ce n'è, l'ultima partita con lo screenshot."""
        if self._overlay.visible or not self._presented.is_set():
            return
        path, match, status = self._last or self._latest()
        if match:
            saved = self._saved(path)
            if saved:       # con i danni arrivati e le correzioni fatte nel frattempo
                match, status = saved, None if self._is_fine(saved) else status
            self._open(path, match, status, animated=False)

    def _latest(self):
        paths = {match_id: path for path, match_id in self._storage.file_matches().items()}
        match = next((match for match in reversed(self._storage.matches()) if match["id"] in paths), None)
        return match and paths[match["id"]], match, None

    def _saved(self, path):
        return self._storage.match(self._storage.file_matches().get(str(path), ""))

    def _open(self, path, match, status, animated):
        self._cancelled, self._presented = threading.Event(), threading.Event()
        threading.Thread(target=self._present, args=(path, match, status, animated, self._cancelled, self._presented), daemon=True).start()

    def _present(self, path, match, status, animated, cancelled, presented):
        closed = threading.Event()

        def on_click(name):
            threading.Thread(target=self._clicked, args=(name, path), daemon=True).start()

        def reveal():
            return self._overlay.show(draw, MAX_SECONDS, self._place(), on_click, closed.set, self._remember_place)

        try:
            draw = self._drawing(match, status)
            if animated and shutter.is_wanted():
                self._animate(path, draw, cancelled, reveal)
            elif not cancelled.is_set():
                reveal()
        finally:
            presented.set()
        if not cancelled.is_set():
            self._follow(path, match, status, closed)

    def _animate(self, path, draw, cancelled, reveal):
        """L'animazione, poi il riquadro al suo posto. Se non riesce, il riquadro compare e basta."""
        shown = False
        try:
            place = self._place()
            _, box = screen.foreground_monitor()
            panel, _ = draw(scale_of(box) * place.zoom)
            x, y = position(panel.size, box, place)
            with Image.open(path) as shot, \
                    shutter.Shutter(shot.convert("RGB"), box, panel, (x, y, x + panel.width, y + panel.height)) as animation:
                animation.play(cancelled)
                if not cancelled.is_set():
                    shown = True
                    reveal().wait(1)        # l'ultimo fotogramma resta sotto finché il riquadro non si vede
        except OSError:
            pass
        if not shown and not cancelled.is_set():
            reveal()

    def _place(self):
        try:
            x, y, zoom = (float(value) for value in self._config.recap_place)
        except (TypeError, ValueError):
            return Place()
        return Place(x, y, max(MIN_ZOOM, min(zoom, MAX_ZOOM)))

    def _remember_place(self, place):
        self._config.recap_place = [round(value, 4) for value in (place.x, place.y, place.zoom)]
        config_module.save(self._config)

    def _clicked(self, name, path):
        self._overlay.hide()
        if name == "correct":
            self._on_correct(path)

    def _drawing(self, match, status):
        config, aliases = self._config, self._storage.aliases()
        shown = [summary(each, aliases, config.teammate_damage)
                 for each in (match, *previous(match, self._storage.matches()))]
        waits_damage = bool(config.nucleus_id) and shown[0]["players"] and shown[0]["players"][0]["damage"] is None
        key = config.recap_hotkey if self.hotkey_active else ""
        return lambda scale: picture(shown[0], shown[1:], status, config.language, key, waits_damage, scale)

    def _follow(self, path, match, status, closed):
        """Finché è aperto, ridisegna quando la partita salvata cambia: danni arrivati o dati corretti. Lo chiude quando si
        è tornati a giocare."""
        clickable = time.monotonic()
        while not closed.wait(REFRESH_SECONDS):
            if screen.cursor_visible():
                clickable = time.monotonic()
            elif time.monotonic() - clickable > SECONDS_WITHOUT_MOUSE:
                self._overlay.hide()
                return
            saved = self._saved(path)
            if saved is None or saved == match:
                continue
            match = saved
            self._overlay.update(self._drawing(match, None if self._is_fine(match) else status))

    def _is_fine(self, match):
        return match["id"] not in find_issues(self._storage.matches(), self._config.nickname)
