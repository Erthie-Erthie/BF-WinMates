"""Il disegno del post-partita (post_match.py), con Pillow. Le misure sono quelle a 1080p, moltiplicate per scale."""
from PIL import Image, ImageDraw, ImageFont

from .overlay import RESIZE, TITLE, TRANSPARENT
from .toast import BACKGROUND, COLORS, DETAIL, FONTS, TEXT, shortened
from .tray import hotkey_label

TEXTS = {
    "it": {
        "title": "Le ultime 3 partite",
        "squad_kills": "Kill di squadra", "squad_damage": "Danni di squadra", "damage": "Danni",
        "kills": "Kill", "deaths": "Morti", "assists": "Assist", "score": "Punteggio", "placement": "Posizione",
        "result": "Risultato", "won": "Vinta", "lost": "Persa", "unread": "Nickname non letto",
        "mine": {"damage": "I tuoi danni", "kills": "Le tue kill", "kill_death": "Il tuo K/D", "deaths": "Le tue morti",
                 "assists": "I tuoi assist", "kda": "La tua KDA", "score": "Il tuo punteggio"},
        "compared": "Confronto fra le ultime partite {mode}", "none": "Nessuna partita {mode} precedente",
        "this": "Questa", "previous": ["Penultima", "Terzultima"], "legend": "In verde il valore migliore",
        "damage_later": "I danni dei giocatori arrivano dai totali ufficiali qualche minuto dopo la partita",
        "correct": "Correggi", "reopen": "Per riaprirlo: {key}",
    },
    "en": {
        "title": "Last 3 matches",
        "squad_kills": "Squad kills", "squad_damage": "Squad damage", "damage": "Damage",
        "kills": "Kills", "deaths": "Deaths", "assists": "Assists", "score": "Score", "placement": "Placement",
        "result": "Result", "won": "Won", "lost": "Lost", "unread": "Nickname not read",
        "mine": {"damage": "Your damage", "kills": "Your kills", "kill_death": "Your K/D", "deaths": "Your deaths",
                 "assists": "Your assists", "kda": "Your KDA", "score": "Your score"},
        "compared": "Your latest {mode} matches compared", "none": "No previous {mode} matches",
        "this": "This one", "previous": ["Previous", "2 ago"], "legend": "Best value in green",
        "damage_later": "Players’ damage comes from the official totals a few minutes after the match",
        "correct": "Correct", "reopen": "Reopen: {key}",
    },
}
WIDTH, PAD, _RADIUS = 1120, 28, 14
_TITLE_BAR, _CLOSE_WIDTH, _TOP = 38, 52, 56        # _TOP: dove comincia il riepilogo, sotto la barra del titolo
_LINE, _RAISED, _MINE, _BAR_COLOR = "#30343a", "#20242a", "#2c211b", "#2a2f37"
_BRAND, _ON_BRAND, _RED = "#f47230", "#0b0b0b", "#c62f2f"
_BEST, _GOLD, _BAR, _TRACK = "#53c556", "#fbb315", "#7d8590", "#2d323a"
# Le schede dei giocatori, affiancate come nella schermata di fine partita del gioco, e i riquadri del confronto
_GAP, _CARD, _CARD_NAME, _CARD_MAX = 12, 208, 38, 340
_TILES, _TILE_GAP, _TILE_LABEL, _TILE_ROW = 5, 10, 34, 24
# Caratteri con gli alfabeti che Segoe UI non ha (cinese, giapponese, coreano), se Windows li ha installati
_OTHER_SCRIPTS = [("가", "힣", "malgunbd.ttf"), ("぀", "ヿ", "YuGothB.ttc"), ("⺀", "鿿", "msyhbd.ttc")]
_LOWER_IS_BETTER = {"placement", "deaths"}


def whole(value, language):
    text = f"{value:,}"
    return text.replace(",", ".") if language == "it" else text


def ratio(value, language):
    text = f"{value:.2f}"
    return text.replace(".", ",") if language == "it" else text


def place(value, language):
    if language == "it":
        return f"{value}°"
    suffix = "th" if value % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


def shown_value(field, value, language):
    if value is None:
        return "–"
    if field == "won":
        return TEXTS[language]["won" if value else "lost"]
    write = place if field == "placement" else ratio if field in ("kill_death", "kda") else whole
    return write(value, language)


def best(field, values):
    """Il migliore fra i valori di più partite; None se non c'è niente da distinguere: uno solo, o tutti uguali."""
    # Si confrontano i valori come appaiono, con due decimali
    known = [round(value, 2) for value in values if value is not None]
    if len(set(known)) < 2:
        return None
    return min(known) if field in _LOWER_IS_BETTER else max(known)


def picture(match, others, status, language, key, waits_damage, scale=1.0):
    """match e others: post_match.summary della partita e delle precedenti. status: (titolo, dettaglio, tipo) dello
    screenshot, o None. key: il tasto per riaprirlo, vuoto se non c'è. Restituisce (immagine, zone da cliccare)."""
    return _Picture(match, others, status, language if language in TEXTS else "en", key, waits_damage, scale).draw()


class _Picture:
    def __init__(self, match, others, status, language, key, waits_damage, scale):
        self.match, self.others, self.status, self.language = match, others, status, language
        self.key, self.waits_damage, self.scale = key, waits_damage, scale
        self.texts = TEXTS[language]
        self.areas = {}
        self.fonts = {}

    def draw(self):
        height = self._height()
        self.image = Image.new("RGB", (self._px(WIDTH), self._px(height)), TRANSPARENT)
        self.canvas = ImageDraw.Draw(self.image)
        self._box(0, 0, WIDTH, height, BACKGROUND, radius=_RADIUS)
        self._title_bar()
        y = self._header(_TOP)
        y = self._status(y)
        y = self._players(y + 6)
        y = self._comparison(y + 22)
        self._footer(y + 14)
        self._resize_corner(height)
        return self.image, self.areas

    def _height(self):
        rows = -(-len(self._compared_fields()) // _TILES)
        compared = 32 + rows * (self._tile_height() + _TILE_GAP) - _TILE_GAP if self.others else 24
        return _TOP + 66 + (34 if self._has_problem() else 0) + 6 + _CARD + 22 + compared + 14 + 52

    def _has_problem(self):
        return bool(self.status) and self.status[2] != "ok"

    def _title_bar(self):
        """Come quella delle finestre di Windows: si trascina da qui, e a destra c'è la X."""
        close = WIDTH - _CLOSE_WIDTH
        self._box(0, 0, WIDTH, _TITLE_BAR, _BAR_COLOR, radius=_RADIUS, corners=(True, True, False, False))
        self._text(PAD, _TITLE_BAR / 2, self.texts["title"], 15, bold=True, anchor="lm")
        self._area(TITLE, 0, 0, close, _TITLE_BAR)
        self._box(close, 0, WIDTH, _TITLE_BAR, _RED, radius=_RADIUS, corners=(False, True, False, False))
        x, y, arm = close + _CLOSE_WIDTH / 2, _TITLE_BAR / 2, 6
        for slope in (1, -1):
            self.canvas.line([self._px(x - arm), self._px(y - arm * slope), self._px(x + arm), self._px(y + arm * slope)],
                             fill=TEXT, width=max(2, self._px(2.5)))
        self._area("close", close, 0, WIDTH, _TITLE_BAR)

    # Le parti, dall'alto. Ognuna restituisce dove finisce
    def _header(self, y):
        match = self.match
        x = PAD
        if match["multiplayer"]:
            label, first = shown_value("won", match["won"], self.language), match["won"]
        else:
            label, first = shown_value("placement", match["placement"], self.language), match["placement"] == 1
        width = max(64, self._width(label, 28, True) + 28)
        self._box(x, y, x + width, y + 48, _GOLD if first else _RAISED, radius=8)
        self._text(x + width / 2, y + 24, label, 28, "#0b0b0b" if first else TEXT, bold=True, anchor="mm")
        x += width + 18
        self._text(x, y - 3, match["mode"] or "–", 26, bold=True)
        details = [match["map"], match["duration"], self._when(match)]
        self._text(x, y + 30, " · ".join(text for text in details if text), 15, DETAIL)
        x = WIDTH - PAD
        if not match["multiplayer"]:
            for field in ("squad_damage", "squad_kills"):
                self._text(x, y - 5, shown_value(field, match[field], self.language), 28, bold=True, anchor="ra")
                self._text(x, y + 32, self.texts[field], 14, DETAIL, anchor="ra")
                x -= 170
        return y + 66

    def _status(self, y):
        """Dopo un problema di lettura (o qualcosa di insolito), l'esito dello screenshot."""
        if not self._has_problem():
            return y
        title, detail, kind = self.status
        self._box(PAD, y, PAD + 4, y + 24, COLORS[kind])
        self._text(PAD + 14, y + 1, self._short(f"{title}. {detail}", 15, True, WIDTH - 2 * PAD - 14), 15, COLORS[kind], bold=True)
        return y + 34

    def _players(self, y):
        """Una scheda per giocatore: in alto kill e danni, più grandi, sotto il resto."""
        players = self.match["players"]
        if players:
            width = min(_CARD_MAX, (WIDTH - 2 * PAD - _GAP * (len(players) - 1)) / len(players))
            x = (WIDTH - width * len(players) - _GAP * (len(players) - 1)) / 2
            for player in players:
                self._card(player, x, y, width)
                x += width + _GAP
        return y + _CARD

    def _card(self, player, x, y, width):
        self._box(x, y, x + width, y + _CARD, _MINE if player["is_me"] else _RAISED, radius=8)
        name = self._short(player["name"] or self.texts["unread"], 17, True, width - 28)
        self._text(x + 14, y + _CARD_NAME / 2 + 1, name, 17, TEXT if player["name"] else DETAIL, bold=True, anchor="lm")
        line = _BRAND if player["is_me"] else _LINE
        self._box(x, y + _CARD_NAME, x + width, y + _CARD_NAME + 2, line)
        top = y + _CARD_NAME + 8
        for fields, size, height in ((("kills", "damage"), 27, 58), (("deaths", "assists"), 18, 51), (("kill_death", "kda", "score"), 18, 46)):
            room = (width - 16) / len(fields)
            for i, field in enumerate(fields):
                self._figure(player, field, x + 8 + room * (i + 0.5), top, size)
            top += height

    def _figure(self, player, field, middle, y, size):
        """Il valore, con la percentuale sul totale della squadra se c'è, e sotto la sua etichetta."""
        value, share = shown_value(field, player[field], self.language), player.get(f"{field}_share")
        percent = f" ({round(share * 100)}%)" if share is not None else ""
        value_width = self._width(value, size, True)
        x, baseline = middle - (value_width + self._width(percent, 13)) / 2, y + size
        self._text(x, baseline, value, size, bold=True, anchor="ls")
        self._text(x + value_width, baseline, percent, 13, DETAIL, anchor="ls")
        self._text(middle, baseline + 5, self._label(field), 13, DETAIL, anchor="ma")

    def _compared_fields(self):
        squad = ["won"] if self.match["multiplayer"] else ["placement", "squad_kills", "squad_damage"]
        return squad + list(self.texts["mine"])

    def _tile_height(self):
        return _TILE_LABEL + _TILE_ROW * (1 + len(self.others)) + 6

    def _comparison(self, y):
        """Un riquadro per ogni voce, con il valore di ogni partita uno sotto l'altro."""
        mode = self.match["mode"] or ""
        if not self.others:
            self._text(PAD, y, self.texts["none"].format(mode=mode), 15, DETAIL)
            return y + 24
        self._text(PAD, y - 2, self.texts["compared"].format(mode=mode), 17, bold=True)
        days = [f"{label}: {self._when(other)}" for label, other in zip(self.texts["previous"], self.others) if self._when(other)]
        self._text(WIDTH - PAD, y + 2, "  ·  ".join(days), 14, DETAIL, anchor="ra")
        y += 32
        figures = [self._figures(match) for match in (self.match, *self.others)]
        width = (WIDTH - 2 * PAD - _TILE_GAP * (_TILES - 1)) / _TILES
        fields = self._compared_fields()
        for i, field in enumerate(fields):
            row, column = divmod(i, _TILES)
            self._tile(field, [figure[field] for figure in figures], PAD + column * (width + _TILE_GAP),
                       y + row * (self._tile_height() + _TILE_GAP), width)
        return y + -(-len(fields) // _TILES) * (self._tile_height() + _TILE_GAP) - _TILE_GAP

    def _tile(self, field, values, x, y, width):
        self._box(x, y, x + width, y + self._tile_height(), _RAISED, radius=8)
        self._text(x + 12, y + 8, self.texts["mine"].get(field) or self._label(field), 14, bold=True)
        winner = best(field, values)
        # Posizione e risultato non sono quantità: senza barra
        highest = 0 if field in ("placement", "won") else max((value for value in values if value is not None), default=0)
        left, right = x + 82, x + width - 66
        for i, (label, value) in enumerate(zip((self.texts["this"], *self.texts["previous"]), values)):
            middle = y + _TILE_LABEL + _TILE_ROW * (i + 0.5)
            self._text(x + 12, middle, label, 13, TEXT if i == 0 else DETAIL, bold=i == 0, anchor="lm")
            if highest and value is not None:
                self._box(left, middle - 4, right, middle + 4, _TRACK, radius=4)
                if value:
                    self._box(left, middle - 4, left + max(8, (right - left) * value / highest), middle + 4,
                              _BRAND if i == 0 else _BAR, radius=4)
            is_best = winner is not None and value is not None and round(value, 2) == winner
            self._text(x + width - 12, middle, shown_value(field, value, self.language), 16, _BEST if is_best else TEXT, bold=True, anchor="rm")

    def _figures(self, match):
        """I dati della squadra e quelli dell'utente, sempre il primo giocatore."""
        mine = match["players"][0] if match["players"] else {}
        return {**{key: match[key] for key in ("won", "placement", "squad_kills", "squad_damage")},
                **{field: mine.get(field) for field in self.texts["mine"]}}

    def _footer(self, y):
        self._line(y)
        y += 10
        label = self.texts["correct"]
        width = self._width(label, 15, True) + 32
        left = WIDTH - PAD - width
        is_problem = bool(self.status) and self.status[2] == "problem"
        self._box(left, y, left + width, y + 32, _BRAND if is_problem else _RAISED, radius=6)
        self._text(left + width / 2, y + 16, label, 15, _ON_BRAND if is_problem else TEXT, bold=True, anchor="mm")
        self._area("correct", left, y, left + width, y + 32)
        room = left - 24 - PAD - 12
        if self.key:
            reopen = self.texts["reopen"].format(key=hotkey_label(self.key, self.language))
            self._text(left - 20, y + 16, reopen, 14, DETAIL, anchor="rm")
            room -= self._width(reopen, 14) + 20
        notes = [self.texts["damage_later"]] if self.waits_damage else []
        notes += [self.texts["legend"]] if self.others else []
        for i, note in enumerate(notes):
            middle = y + 16 + (i - (len(notes) - 1) / 2) * 17
            self._text(PAD + 12, middle, self._short(note, 13, False, room), 13, DETAIL, anchor="lm")

    def _resize_corner(self, height):
        """Le tre lineette dell'angolo in basso a destra, da cui si ridimensiona."""
        for length in (6, 11, 16):
            self.canvas.line([self._px(WIDTH - 5 - length), self._px(height - 6), self._px(WIDTH - 6), self._px(height - 5 - length)],
                             fill=DETAIL, width=max(1, self._px(1.5)))
        self._area(RESIZE, WIDTH - 27, height - 27, WIDTH, height)

    # Strumenti
    def _when(self, match):
        if not match["date"]:
            return ""
        day = "/".join(match["date"].split("-")[:0:-1])
        return f"{day}, {match['time'].split(':')[0]}h" if match["time"] else day

    def _label(self, field):
        return {"kill_death": "K/D", "kda": "KDA", "won": self.texts["result"]}.get(field) or self.texts[field]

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
