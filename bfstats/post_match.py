"""Post-partita: dopo uno screenshot fatto con il tasto rapido, il riepilogo della partita sopra il gioco, con il
le medie dei giocatori; con le linguette in basso si passa alle due partite precedenti della stessa modalità. Il disegno è in post_match_picture.py.

Lo screenshot si rimpicciolisce fino al riquadro (shutter.py). Resta finché non si chiude con la X o con il suo tasto, o finché non si
torna a giocare. "Correggi" apre la partita nella pagina del programma.
Si sposta e si ridimensiona: posto e misura restano salvati. Il suo tasto lo riapre e lo chiude (toggle).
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

SHOWN = 3                   # questa partita, la penultima e la terzultima
USUAL_MATCHES = 3           # con meno partite la media di un giocatore non dice niente
REFRESH_SECONDS = 3
# Mentre si gioca il puntatore è nascosto e la X non si può cliccare: dopo un po' sparisce da solo. In ogni caso non resta
# più di MAX_SECONDS, che lasciano arrivare i danni (letti ogni 5 minuti)
SECONDS_WITHOUT_MOUSE = 45
MAX_SECONDS = 6 * 60
SAME_MOMENT_MINUTES = 1
DAMAGE_WITHIN_MINUTES = 30          # dopo, i danni che mancano non arrivano più
_NUMBERS = (*PLAYER_NUMBERS, "damage")


def summary(match, aliases=None, teammate_damage=True):
    """I dati del riepilogo: {"mode", "placement", "won", "multiplayer", "players": [{"name", "kills", "kill_death", ...}]}.
    Il primo giocatore è l'utente. Zero morti contano come una, come in stats.js."""
    players = []
    for slot in range(1, MAX_PLAYERS + 1):
        name, numbers = match.get(player_key(slot, "name")), {f: match.get(player_key(slot, f)) for f in _NUMBERS}
        if not name and all(numbers[field] is None for field in PLAYER_NUMBERS):
            continue
        if slot > 1 and not teammate_damage:        # spenti nelle Impostazioni: non si mostrano, come nella pagina
            numbers["damage"] = None
        kills, deaths = numbers["kills"], numbers["deaths"]
        players.append({
            "name": (aliases or {}).get(name, name) or "", **numbers,
            "kill_death": kills / max(1, deaths) if None not in (kills, deaths) else None,
        })
    return {
        **{key: match.get(key) for key in ("mode", "duration", "date", "time", "placement", "squad_kills", "squad_damage")},
        "won": match.get("outcome") == VICTORY if match.get("outcome") else None,
        "multiplayer": is_multiplayer(match), "players": players,
    }


def usual(name, matches):
    """Le medie di un giocatore in queste partite: {voce: (media, partite)}. K/D come in stats.js: kill totali
    diviso morti totali. matches: i loro summary."""
    games = [player for match in matches for player in match["players"] if name and player["name"] == name]
    found = {}
    for field in ("damage", "kills", "assists"):
        values = [game[field] for game in games if game[field] is not None]
        if len(values) >= USUAL_MATCHES:
            found[field] = sum(values) / len(values), len(values)
    fought = [game for game in games if game["kill_death"] is not None]
    if len(fought) >= USUAL_MATCHES:
        found["kill_death"] = sum(game["kills"] for game in fought) / max(1, sum(game["deaths"] for game in fought)), len(fought)
    return found


def with_usual(index, matches):
    """La partita con, per ogni giocatore, le sue medie ("usual") in tutte le altre. matches: i summary."""
    match, others = matches[index], matches[:index] + matches[index + 1:]
    return {**match, "players": [{**player, "usual": usual(player["name"], others)} for player in match["players"]]}


def same_order(match, first):
    """I compagni nello stesso ordine della partita first: passando dall'una all'altra restano allo stesso posto."""
    names = [player["name"] for player in first["players"]]
    rank = lambda player: names.index(player["name"]) if player["name"] in names else len(names)
    return {**match, "players": match["players"][:1] + sorted(match["players"][1:], key=rank)}


def previous(match, matches):
    """Le partite giocate prima nella stessa modalità, dalla più recente. Quad, Duo, Trio e le altre non si mescolano
    mai. matches: dalla più vecchia; può già contenere la partita stessa, anche da uno screenshot rifatto."""
    def is_other(other):
        same = other.get("id") == match.get("id") if match.get("id") else False
        retaken = is_retake(match, other) and _minutes_between(match, other) <= SAME_MOMENT_MINUTES
        return not same and not retaken and not is_same_match(match, other)

    before = [other for other in matches
              if other.get("mode") == match.get("mode") and _moment(other) <= _moment(match) and is_other(other)]
    return before[::-1]


def _moment(match):
    return match.get("date") or "", match.get("time") or ""


def _minutes_between(first, second):
    try:
        a, b = (datetime.strptime(" ".join(_moment(match)), "%Y-%m-%d %H:%M") for match in (first, second))
    except ValueError:
        return float("inf")
    return abs((a - b).total_seconds()) / 60


def _is_recent(match):
    now = datetime.now()
    return _minutes_between(match, {"date": f"{now:%Y-%m-%d}", "time": f"{now:%H:%M}"}) <= DAMAGE_WITHIN_MINUTES


class PostMatch:
    """on_correct(percorso dello screenshot, id): l'utente vuole correggere la partita. L'id manca se è quella appena
    fotografata, forse non ancora importata; il percorso se è una delle precedenti."""

    def __init__(self, config, storage, on_correct):
        self._config, self._storage, self._on_correct = config, storage, on_correct
        self._overlay = Overlay()
        self._cancelled = threading.Event()     # interrompe l'animazione in corso
        self._presented = threading.Event()     # l'animazione è finita
        self._presented.set()
        self._last = None       # l'ultimo mostrato: (percorso dello screenshot, partita, esito)
        self._selected = 0      # la partita mostrata: 0 questa, 1 la penultima...
        self._earlier = []      # gli id delle precedenti
        self.hotkey_active = False      # il tasto per riaprirlo e chiuderlo funziona: si ricorda nel riquadro

    def hide(self):
        self._cancelled.set()
        self._presented.wait(2)
        self._overlay.hide()

    def show(self, path, match, status):
        """match: la lettura dello screenshot con data e ora, forse non ancora importata. status: (titolo, dettaglio,
        tipo di avviso) dello screenshot, come nell'avviso che questo riquadro sostituisce."""
        self._last = path, match, status
        self._open(path, match, status, animated=True)

    def toggle(self):
        """Lo chiude se è aperto; altrimenti riapre l'ultimo mostrato o, se da quando il programma è aperto non ce n'è,
        l'ultima partita con lo screenshot."""
        if not self._presented.is_set():
            return
        if self._overlay.visible:
            self.hide()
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
        self._selected = 0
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
        kind, _, choice = name.partition(":")
        if kind == "match":
            self._selected = int(choice)
            self._overlay.redraw()
        elif kind == "view":        # il grafico resta scelto anche per le prossime partite
            self._config.recap_view = choice
            config_module.save(self._config)
            self._overlay.redraw()
        else:
            self._overlay.hide()
            if name == "correct" and self._selected:
                self._on_correct(None, self._earlier[self._selected - 1])
            elif name == "correct":
                self._on_correct(path, None)

    def _drawing(self, match, status):
        config, aliases = self._config, self._storage.aliases()
        earlier = previous(match, self._storage.matches())
        every = [summary(each, aliases, config.teammate_damage) for each in (match, *earlier)]
        shown = [same_order(with_usual(i, every), every[0]) for i in range(min(SHOWN, len(every)))]
        self._earlier = [each["id"] for each in earlier[:SHOWN - 1]]
        mine = shown[0]["players"][:1]
        waits_damage = bool(config.nucleus_id) and _is_recent(match) and bool(mine) and mine[0]["damage"] is None
        key = config.recap_hotkey if self.hotkey_active else ""
        return lambda scale, hovered=None: picture(shown, self._selected, status, config.language, key, waits_damage,
                                                  config.recap_view, scale, hovered)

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
