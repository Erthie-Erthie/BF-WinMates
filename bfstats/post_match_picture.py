"""Il disegno del post-partita (post_match.py), con Pillow. Le misure sono quelle a 1080p, moltiplicate per scale.

Una partita per volta, scelta con le linguette in basso, in uno di due grafici: RANKS, una linea per giocatore che sale e scende in classifica da una statistica
all'altra; PETALS, un fiore per giocatore con un petalo per statistica.
"""
import math

from PIL import Image, ImageDraw, ImageFont

from .hotkey import label as hotkey_label
from .overlay import HINT, RESIZE, TITLE, TRANSPARENT
from .toast import BACKGROUND, COLORS, DETAIL, FONTS, TEXT, shortened

TEXTS = {
    "it": {
        "title": "Le ultime 3 partite", "damage": "Danni", "kills": "Kill", "assists": "Assist", "kill_death": "K/D",
        "squad_kills": "Kill di squadra", "squad_damage": "Danni di squadra",
        "won": "Vinta", "lost": "Persa", "unread": "Nickname non letto",
        "matches": ["Questa partita", "Penultima", "Terzultima"], "usual": "Media {mode}: {value} ({count} partite)",
        "mine": "La tua media: {value}",
        "few": "Media {mode}: ancora poche partite", "ranks": "Classifica", "petals": "Petali",
        "damage_later": "I danni arrivano fra qualche minuto", "correct": "Correggi",
    },
    "en": {
        "title": "Last 3 matches", "damage": "Damage", "kills": "Kills", "assists": "Assists", "kill_death": "K/D",
        "squad_kills": "Squad kills", "squad_damage": "Squad damage",
        "won": "Won", "lost": "Lost", "unread": "Nickname not read",
        "matches": ["This match", "Previous", "Two matches ago"], "usual": "{mode} average: {value} ({count} matches)",
        "mine": "Your average: {value}",
        "few": "{mode} average: not enough matches yet", "ranks": "Ranking", "petals": "Petals",
        "damage_later": "Damage arrives in a few minutes", "correct": "Correct",
    },
}
WIDTH, PAD, _RADIUS = 760, 28, 14
_TITLE_BAR, _CLOSE_WIDTH, _TOP = 38, 52, 56        # _TOP: dove comincia il riepilogo, sotto la barra del titolo
_LINE, _RAISED, _BAR_COLOR, _HINT_COLOR = "#30343a", "#20242a", "#2a2f37", "#3a414c"
_BRAND, _ON_BRAND, _RED = "#f47230", "#0b0b0b", "#c62f2f"
_ABOVE, _BELOW, _GOLD = "#53c556", "#f28183", "#fbb315"
_MINE, _OTHERS, _DISC = _BRAND, "#5f7690", "#262b32"
RANKS, PETALS = "ranks", "petals"
VIEWS = (RANKS, PETALS)
# Le sole voci volute dall'utente. Nei petali, da in alto a sinistra in senso orario, l'ordine è l'altro (chiesto da lui)
_FIELDS = ("damage", "kills", "assists", "kill_death")
_PETAL_FIELDS = ("damage", "kill_death", "assists", "kills")
_TOTALS = [("squad_kills", 540), ("squad_damage", 706)]
_HEADER, _CHART = 82, 300
_RANK_LEFT, _RANK_STEP, _RANK_TOP, _RANK_ROW = 212, 120, 62, 66       # la classifica: prima colonna, passo, prima riga, passo
_PETAL, _FLOWER_STEP, _FLOWER_MIDDLE = 72, 176, 132                   # i petali: raggio, passo fra i fiori, centro
_SMOOTH = 2                                                           # le curve si disegnano più grandi e si riducono
# Caratteri con gli alfabeti che Segoe UI non ha (cinese, giapponese, coreano), se Windows li ha installati
_OTHER_SCRIPTS = [("가", "힣", "malgunbd.ttf"), ("぀", "ヿ", "YuGothB.ttc"), ("⺀", "鿿", "msyhbd.ttc")]


def whole(value, language):
    text = f"{value:,}"
    return text.replace(",", ".") if language == "it" else text


def ratio(value, language, decimals=2):
    text = f"{value:.{decimals}f}"
    return text.replace(".", ",") if language == "it" else text


def place(value, language):
    if language == "it":
        return f"{value}°"
    suffix = "th" if value % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


def _curve(stops):
    """Una linea morbida che passa per tutti i punti, orizzontale in ognuno."""
    points = stops[:1]
    for (x1, y1), (x2, y2) in zip(stops, stops[1:]):
        points += [(x1 + (x2 - x1) * step / 24, y1 + (y2 - y1) * (1 - math.cos(math.pi * step / 24)) / 2) for step in range(1, 25)]
    return points


def shown_value(field, value, language):
    if value is None:
        return "–"
    return ratio(value, language) if field == "kill_death" else whole(value, language)


def picture(matches, selected, status, language, key, waits_damage, view=RANKS, scale=1.0, hovered=None):
    """matches: post_match.summary, con le medie (with_usual), della partita e di quelle prima. selected: quale mostrare.
    status: (titolo, dettaglio, tipo) dello screenshot della prima, o None. key: il tasto per riaprirlo, vuoto se non c'è.
    view: quale grafico. hovered: la zona sotto il mouse, di cui mostrare la spiegazione. Restituisce (immagine, zone)."""
    return _Picture(matches, selected, status, language if language in TEXTS else "en", key, waits_damage, view, scale).draw(hovered)


def standings(players, field, order):
    """Gli indici dei giocatori dal migliore al peggiore, in fondo chi non ha il dato. A pari merito resta l'ordine di
    prima (order), così le linee non si incrociano per niente."""
    return sorted(order, key=lambda i: math.inf if players[i][field] is None else -players[i][field])


class _Pen:
    """Disegna le forme del grafico più grandi del vero, per avere poi i bordi lisci."""

    def __init__(self, scale, top, height):
        self._factor, self._top = scale * _SMOOTH, top
        self.image = Image.new("RGB", (round(WIDTH * scale) * _SMOOTH, round(height * scale) * _SMOOTH), BACKGROUND)
        self._canvas = ImageDraw.Draw(self.image)

    def _points(self, points):
        return [(x * self._factor, (y - self._top) * self._factor) for x, y in points]

    def _around(self, x, y, radius):
        return self._points([(x - radius, y - radius), (x + radius, y + radius)])

    def line(self, points, color, width):
        self._canvas.line(self._points(points), fill=color, width=round(width * self._factor), joint="curve")

    def disc(self, x, y, radius, color):
        self._canvas.ellipse(self._around(x, y, radius), fill=color)

    def slice(self, x, y, radius, start, end, color):
        self._canvas.pieslice(self._around(x, y, radius), start, end, fill=color)

    def arc(self, x, y, radius, start, end, color, width=2):
        self._canvas.arc(self._around(x, y, radius), start, end, fill=color, width=round(width * self._factor))

    def pill(self, x, y, width, color):
        for grown, fill in ((2, BACKGROUND), (0, color)):       # il bordo la stacca dalle linee
            half, radius = width / 2 + grown, 12 + grown
            self._canvas.rounded_rectangle(self._points([(x - half, y - radius), (x + half, y + radius)]), radius * self._factor, fill=fill)


class _Picture:
    def __init__(self, matches, selected, status, language, key, waits_damage, view, scale):
        self.matches, self.selected, self.status, self.language = matches, selected, status, language
        self.match = matches[selected]
        self.key, self.waits_damage, self.scale = key, waits_damage, scale
        self.texts = TEXTS[language]
        self.view = view if view in VIEWS else RANKS
        self.areas = {}
        self.hints = {}         # le righe della spiegazione di ogni zona che ne ha una
        self.fonts = {}

    def draw(self, hovered):
        height = self._height()
        self.image = Image.new("RGB", (self._px(WIDTH), self._px(height)), TRANSPARENT)
        self.canvas = ImageDraw.Draw(self.image)
        self._box(0, 0, WIDTH, height, BACKGROUND, radius=_RADIUS)
        self._title_bar()
        y = self._header(_TOP)
        y = self._status(y)
        (self._petals if self.view == PETALS else self._ranks)(y)
        self._footer(y + _CHART + 14)
        self._resize_corner(height)
        if hovered in self.hints:
            self._hint(hovered, height)
        return self.image, self.areas

    def _height(self):
        return _TOP + _HEADER + (34 if self._has_problem() else 0) + _CHART + 14 + 52

    def _has_problem(self):
        return bool(self.status) and self.status[2] != "ok"

    def _title_bar(self):
        """Come quella delle finestre di Windows: si trascina da qui, e a destra c'è la X."""
        close = WIDTH - _CLOSE_WIDTH
        self._box(0, 0, WIDTH, _TITLE_BAR, _BAR_COLOR, radius=_RADIUS, corners=(True, True, False, False))
        # Il tasto per riaprirlo sta nel titolo (chiesto dall'utente)
        key = f" ({hotkey_label(self.key, self.language).upper()})" if self.key else ""
        self._text(PAD, _TITLE_BAR / 2, self.texts["title"] + key, 15, bold=True, anchor="lm")
        self._area(TITLE, 0, 0, close, _TITLE_BAR)
        self._box(close, 0, WIDTH, _TITLE_BAR, _RED, radius=_RADIUS, corners=(False, True, False, False))
        x, y, arm = close + _CLOSE_WIDTH / 2, _TITLE_BAR / 2, 6
        for slope in (1, -1):
            self.canvas.line([self._px(x - arm), self._px(y - arm * slope), self._px(x + arm), self._px(y + arm * slope)],
                             fill=TEXT, width=max(2, self._px(2.5)))
        self._area("close", close, 0, WIDTH, _TITLE_BAR)

    def _view_icon(self, view, x, y, color):
        if view == PETALS:
            for across, down in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                corners = sorted((x + across, x + across * 9)), sorted((y + down, y + down * 9))
                self._box(corners[0][0], corners[1][0], corners[0][1], corners[1][1], color, radius=8,
                          corners=(across < 0 and down < 0, across > 0 and down < 0, across > 0 and down > 0, across < 0 and down > 0))
            return
        for side in (-1, 1):
            points = [(x - 11, y + 6 * side), (x - 4, y + 6 * side), (x + 4, y - 6 * side), (x + 11, y - 6 * side)]
            self.canvas.line([(self._px(a), self._px(b)) for a, b in points], fill=color, width=max(2, self._px(2.5)), joint="curve")

    # Le parti, dall'alto. Ognuna restituisce dove finisce
    def _header(self, y):
        match = self.match
        if match["multiplayer"]:
            result, first = match["won"], match["won"]
            label = "–" if result is None else self.texts["won" if result else "lost"]
        else:
            result, first = match["placement"], match["placement"] == 1
            label = "–" if result is None else place(result, self.language)
        width = max(60, self._width(label, 24, True) + 28)
        self._box(PAD, y, PAD + width, y + 42, _GOLD if first else _RAISED, radius=8)
        self._text(PAD + width / 2, y + 21, label, 24, _ON_BRAND if first else TEXT, bold=True, anchor="mm")
        x, mode = PAD + width + 16, match["mode"] or "–"
        self._text(x, y + 21, mode, 24, bold=True, anchor="lm")
        if match["duration"]:
            self._text(x + self._width(mode, 24, True) + 12, y + 22, match["duration"], 18, DETAIL, anchor="lm")
        if not match["multiplayer"]:
            for field, right in _TOTALS:
                self._text(right, y - 6, self.texts[field], 14, DETAIL, anchor="ra")
                self._text(right, y + 12, shown_value(field, match[field], self.language), 24, bold=True, anchor="ra")
        if self.waits_damage and self.selected == 0:
            self._text(PAD, y + 52, self.texts["damage_later"], 13, DETAIL)
        return y + _HEADER

    def _status(self, y):
        """Dopo un problema di lettura (o qualcosa di insolito), l'esito dello screenshot."""
        if not self._has_problem():
            return y
        if self.selected:       # riguarda la prima partita; il posto resta, così la finestra non cambia altezza
            return y + 34
        title, detail, kind = self.status
        self._box(PAD, y, PAD + 4, y + 24, COLORS[kind])
        self._text(PAD + 14, y + 1, self._short(f"{title}. {detail}", 15, True, WIDTH - 2 * PAD - 14), 15, COLORS[kind], bold=True)
        return y + 34

    def _ranks(self, y):
        """Una riga per posizione, in alto il migliore: ogni giocatore è una linea, con il valore in ogni statistica."""
        players = self.match["players"]
        # Finché non arrivano i danni la loro colonna non c'è: sarebbe una classifica a caso
        fields = [field for field in _FIELDS if any(player[field] is not None for player in players)]
        columns = {field: _RANK_LEFT + _RANK_STEP * (i + (len(_FIELDS) - len(fields)) / 2) for i, field in enumerate(fields)}
        rows = [y + _RANK_TOP + _RANK_ROW * i for i in range(len(players))]
        order, heights = range(len(players)), {}
        for field in fields:
            order = standings(players, field, order)
            heights[field] = {player: rows[rank] for rank, player in enumerate(order)}
            self._text(columns[field], y + 8, self.texts[field], 15, bold=True, anchor="ma")
        if not fields:
            return
        pen = _Pen(self.scale, y + 34, _CHART - 34)
        values = {(i, field): shown_value(field, player[field], self.language) for i, player in enumerate(players) for field in fields}
        for i in reversed(range(len(players))):         # la linea dell'utente sopra le altre
            stops = [(columns[field], heights[field][i]) for field in fields]
            pen.line(_curve(stops), _MINE if i == 0 else _OTHERS, 6 if i == 0 else 3.5)
        for (i, field), value in values.items():
            pen.pill(columns[field], heights[field][i], max(28, self._width(value, 16, True) + 16), _MINE if i == 0 else _OTHERS)
        self._paste(pen, y + 34)
        for rank, row in enumerate(rows):
            self._text(PAD, row, place(rank + 1, self.language), 15, DETAIL, bold=True, anchor="lm")
        for (i, field), value in values.items():
            x, row = columns[field], heights[field][i]
            self._text(x, row, value, 16, _ON_BRAND if i == 0 else TEXT, bold=True, anchor="mm")
            self._arrow(x - 5.5, row + 17, players[i][field], players[i]["usual"].get(field))
            self._explain(i, field, (x - 40, row - 18, x + 40, row + 30))
        for field, x, anchor in ((fields[0], columns[fields[0]] - 42, "rm"), (fields[-1], columns[fields[-1]] + 42, "lm")):
            for i in range(len(players)):
                self._name(i, x, heights[field][i], 118, anchor)

    def _petals(self, y):
        """Un fiore per giocatore: l'area del petalo è il valore, l'arco bianco la media del giocatore, quello arancione, sui
        teammates, la media dell'utente. La scala di ogni statistica è la stessa per tutti."""
        players = self.match["players"]
        mine = players[0]["usual"] if players else {}
        largest = {field: max([value for player in players for value in (player[field], player["usual"].get(field, (None,))[0])
                               if value is not None], default=0) for field in _PETAL_FIELDS}
        middle = y + _FLOWER_MIDDLE
        centers = [WIDTH / 2 + _FLOWER_STEP * (i - (len(players) - 1) / 2) for i in range(len(players))]
        sides = ((-1, -1), (1, -1), (1, 1), (-1, 1))        # in senso orario, da in alto a sinistra
        pen = _Pen(self.scale, y, _CHART)
        for i, (player, x) in enumerate(zip(players, centers)):
            pen.disc(x, middle, _PETAL, _DISC)
            for quarter, field in enumerate(_PETAL_FIELDS):
                start = 180 + 90 * quarter
                radius = lambda value: _PETAL * math.sqrt(value / largest[field])
                if player[field]:
                    pen.slice(x, middle, radius(player[field]), start + 1.5, start + 88.5, _MINE if i == 0 else _OTHERS)
                # Più largo di quello bianco e sotto: se le due medie coincidono si vedono tutti e due
                if i and mine.get(field, (0,))[0]:
                    pen.arc(x, middle, radius(mine[field][0]) + 1, start + 2, start + 88, _MINE, width=4)
                if player["usual"].get(field, (0,))[0]:
                    pen.arc(x, middle, radius(player["usual"][field][0]), start + 4, start + 86, TEXT)
        self._paste(pen, y)
        for i, (player, x) in enumerate(zip(players, centers)):
            for field, (across, down) in zip(_PETAL_FIELDS, sides):
                self._text(x + across * 29, middle + down * 27, shown_value(field, player[field], self.language), 15, bold=True, anchor="mm")
                self._text(x + across * 80, middle + down * 84, self.texts[field], 12, DETAIL, anchor="rm" if across > 0 else "lm")
                corners = sorted((x, x + across * _PETAL)), sorted((middle, middle + down * _PETAL))
                self._explain(i, field, (corners[0][0], corners[1][0], corners[0][1], corners[1][1]), mine if i else None)
            self._name(i, x, middle + 118, _FLOWER_STEP - 16, "mm")

    def _paste(self, pen, y):
        self.image.paste(pen.image.reduce(_SMOOTH), (0, self._px(y)))

    def _name(self, i, x, y, width, anchor):
        name = self.match["players"][i]["name"]
        self._text(x, y, self._short(name or self.texts["unread"], 14, i == 0, width), 14, TEXT if name and i == 0 else DETAIL, bold=i == 0, anchor=anchor)

    def _arrow(self, x, y, value, usual):
        """usual: (media, partite) del giocatore, o None."""
        if value is None or usual is None or round(value, 2) == round(usual[0], 2):
            return
        above = value > usual[0]
        points = [(x, y + 9), (x + 11, y + 9), (x + 5.5, y)] if above else [(x, y), (x + 11, y), (x + 5.5, y + 9)]
        self.canvas.polygon([(self._px(a), self._px(b)) for a, b in points], fill=_ABOVE if above else _BELOW)

    # Le spiegazioni che escono passando con il mouse
    def _explain(self, i, field, area, mine=None):
        """mine: le medie dell'utente, da aggiungere a quella del teammate."""
        name = f"{HINT}{i}-{field}"
        self.hints[name] = [self._usual(field, self.match["players"][i]["usual"].get(field))]
        if mine and field in mine:
            self.hints[name].append(self.texts["mine"].format(value=self._average(field, mine[field][0])))
        self._area(name, *area)

    def _usual(self, field, usual):
        mode = self.match["mode"] or ""
        if usual is None:
            return self.texts["few"].format(mode=mode)
        average, count = usual
        return self.texts["usual"].format(mode=mode, value=self._average(field, average), count=count)

    def _average(self, field, average):
        """Kill e assist con un decimale, come nella pagina."""
        if field == "damage":
            return whole(round(average), self.language)
        return ratio(average, self.language, 2 if field == "kill_death" else 1)

    def _hint(self, name, height):
        left, top, right, bottom = (value / self.scale for value in self.areas[name])
        lines = self.hints[name]
        width, tall = max(self._width(line, 14) for line in lines) + 24, 20 * len(lines) + 14
        x = max(8, min((left + right - width) / 2, WIDTH - 8 - width))
        y = bottom + 2 if bottom + 2 + tall < height - 8 else top - 2 - tall
        self._box(x - 1, y - 1, x + width + 1, y + tall + 1, DETAIL, radius=7)
        self._box(x, y, x + width, y + tall, _HINT_COLOR, radius=6)
        for i, line in enumerate(lines):
            self._text(x + 12, y + 7 + 20 * i, line, 14)

    def _footer(self, y):
        """Le linguette delle partite, la scelta del grafico e "Correggi", che vale per la partita mostrata."""
        self._line(y)
        y += 10
        x = PAD
        for i, label in enumerate(self.texts["matches"][:len(self.matches)]):
            width = self._width(label, 14, True) + 26
            self._choice(f"match:{i}", x, y, width, i == self.selected, self._when(self.matches[i]))
            self._text(x + width / 2, y + 16, label, 14, TEXT if i == self.selected else DETAIL, bold=True, anchor="mm")
            x += width + 6
        label = self.texts["correct"]
        width = self._width(label, 15, True) + 32
        left = WIDTH - PAD - width
        is_problem = self._has_problem() and self.status[2] == "problem" and self.selected == 0
        self._box(left, y, left + width, y + 32, _BRAND if is_problem else _RAISED, radius=6)
        self._text(left + width / 2, y + 16, label, 15, _ON_BRAND if is_problem else TEXT, bold=True, anchor="mm")
        self._area("correct", left, y, left + width, y + 32)
        x = left - 20 - 46 * len(VIEWS)
        for view in VIEWS:
            self._choice(f"view:{view}", x, y, 42, view == self.view, self.texts[view])
            self._view_icon(view, x + 21, y + 15, TEXT if view == self.view else DETAIL)
            x += 46

    def _choice(self, name, x, y, width, is_chosen, hint):
        """Una linguetta: quella scelta è più chiara, con una riga arancione sotto."""
        self._box(x, y, x + width, y + 32, _HINT_COLOR if is_chosen else _RAISED, radius=6)
        if is_chosen:
            self._box(x + 8, y + 29, x + width - 8, y + 32, _BRAND)
        self.hints[name] = [hint]
        self._area(name, x, y, x + width, y + 32)

    def _when(self, match):
        day = "/".join(reversed((match["date"] or "").split("-")[1:])) or "–"
        return f"{day}, {match['time'].split(':')[0]}h" if match["time"] else day

    def _resize_corner(self, height):
        """Le tre lineette dell'angolo in basso a destra, da cui si ridimensiona."""
        for length in (6, 11, 16):
            self.canvas.line([self._px(WIDTH - 5 - length), self._px(height - 6), self._px(WIDTH - 6), self._px(height - 5 - length)],
                             fill=DETAIL, width=max(1, self._px(1.5)))
        self._area(RESIZE, WIDTH - 27, height - 27, WIDTH, height)

    # Strumenti
    def _px(self, value):
        return round(value * self.scale)

    def _font(self, text, size, bold):
        file = "segoeuib.ttf" if bold else "segoeui.ttf"
        for first, last, other in _OTHER_SCRIPTS:
            if any(first <= letter <= last for letter in text) and (FONTS / other).exists():
                file = other
                break
        if (file, size) not in self.fonts:
            self.fonts[file, size] = ImageFont.truetype(str(FONTS / file), self._px(size))
        return self.fonts[file, size]

    def _width(self, text, size, bold=False):
        return self._font(text, size, bold).getlength(text) / self.scale

    def _short(self, text, size, bold, width):
        return shortened(text, self._font(text, size, bold), self._px(width))

    def _text(self, x, y, text, size, color=TEXT, bold=False, anchor="la"):
        self.canvas.text((self._px(x), self._px(y)), text, font=self._font(text, size, bold), fill=color, anchor=anchor)

    def _box(self, x1, y1, x2, y2, color, radius=0, corners=None):
        self.canvas.rounded_rectangle((self._px(x1), self._px(y1), self._px(x2) - 1, self._px(y2) - 1), self._px(radius),
                                      fill=color, corners=corners)

    def _line(self, y):
        self.canvas.line((self._px(PAD), self._px(y), self._px(WIDTH - PAD), self._px(y)), fill=_LINE, width=max(1, self._px(1)))

    def _area(self, name, x1, y1, x2, y2):
        self.areas[name] = tuple(self._px(value) for value in (x1, y1, x2, y2))
