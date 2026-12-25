"""Il disegno del post-partita (post_match.py), con Pillow. Le misure sono quelle a 1080p, moltiplicate per scale."""
from PIL import Image, ImageDraw, ImageFont

from .overlay import TRANSPARENT
from .toast import BACKGROUND, COLORS, DETAIL, FONTS, TEXT, shortened
from .tray import hotkey_label

TEXTS = {
    "it": {
        "squad_kills": "Kill di squadra", "squad_damage": "Danni di squadra", "player": "Giocatore", "damage": "Danni",
        "kills": "Kill", "deaths": "Morti", "assists": "Assist", "score": "Punteggio", "placement": "Posizione",
        "result": "Risultato", "won": "Vinta", "lost": "Persa", "unread": "Nickname non letto",
        "compared": "Tu e la squadra, a confronto con le partite {mode} precedenti",
        "compared_mine": "Le tue statistiche, a confronto con le partite {mode} precedenti",
        "this": "Questa partita", "previous": ["Penultima", "Terzultima"], "none": "Nessuna partita {mode} precedente",
        "legend": "Le frecce dicono quanto questa partita è sopra o sotto quella della riga",
        "damage_later": "I danni dei giocatori arrivano dai totali ufficiali qualche minuto dopo la partita",
        "correct": "Correggi", "close": "Chiudi: {key}", "close_mouse": "Chiudi con la X",
    },
    "en": {
        "squad_kills": "Squad kills", "squad_damage": "Squad damage", "player": "Player", "damage": "Damage",
        "kills": "Kills", "deaths": "Deaths", "assists": "Assists", "score": "Score", "placement": "Placement",
        "result": "Result", "won": "Won", "lost": "Lost", "unread": "Nickname not read",
        "compared": "You and the squad, compared with previous {mode} matches",
        "compared_mine": "Your stats, compared with previous {mode} matches",
        "this": "This match", "previous": ["Previous", "Two matches ago"], "none": "No previous {mode} matches",
        "legend": "Arrows show how far this match is above or below the one in that row",
        "damage_later": "Players’ damage comes from the official totals a few minutes after the match",
        "correct": "Correct", "close": "Close: {key}", "close_mouse": "Close with the X",
    },
}
WIDTH, PAD = 1120, 28
_LINE, _RAISED, _MINE = "#30343a", "#20242a", "#2c211b"
_BRAND, _ON_BRAND, _RED = "#f47230", "#0b0b0b", "#c62f2f"
_BETTER, _WORSE, _GOLD = "#53c556", "#f28183", "#fbb315"
_ROW, _COMPARED_ROW = 42, 50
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


def difference(field, this, other, language):
    """(testo, quanto conta: 1 meglio, -1 peggio, 0 uguale) di questa partita rispetto a un'altra; None se non si sa."""
    if this is None or other is None or field == "won":
        return None
    if field in ("kill_death", "kda"):          # si confrontano i valori come appaiono
        this, other = round(this, 2), round(other, 2)
    change = this - other
    if abs(change) < 1e-9:
        return "=", 0
    text = ratio(abs(change), language) if field in ("kill_death", "kda") else whole(abs(change), language)
    return text, 1 if (change < 0) == (field in _LOWER_IS_BETTER) else -1


def picture(match, others, status, language, key, waits_damage, scale=1.0):
    """match e others: post_match.summary della partita e delle precedenti. status: (titolo, dettaglio, tipo) dello
    screenshot, o None. key: il tasto per chiudere, vuoto se non c'è. Restituisce (immagine, zone da cliccare)."""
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
        self._box(0, 0, WIDTH, height, BACKGROUND, radius=14)
        kind = self.status[2] if self.status else "ok"
        self._box(0, 14, 6, height - 14, COLORS[kind])
        y = self._header(20)
        y = self._status(y)
        y = self._players(y + 6)
        y = self._comparison(y + 20)
        self._footer(y + 14)
        return self.image, self.areas

    def _height(self):
        compared = 30 + 30 + _ROW + _COMPARED_ROW * len(self.others) if self.others else 34
        return 20 + 66 + (34 if self._has_problem() else 0) + 6 + 32 + _ROW * len(self.match["players"]) + 20 + compared + 14 + 52

    def _has_problem(self):
        return bool(self.status) and self.status[2] != "ok"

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
        right = WIDTH - PAD
        self._close_button(right - 34, y)
        x = right - 34 - 40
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
        # Voce, bordo destro della colonna, se ha la percentuale
        columns = [("damage", 420, True), ("kills", 545, True), ("kill_death", 625, False), ("deaths", 745, True),
                   ("assists", 865, True), ("kda", 945, False), ("score", 1080, False)]
        self._text(PAD + 12, y + 6, self.texts["player"], 14, DETAIL)
        for field, right, _ in columns:
            self._text(right, y + 6, self._label(field), 14, DETAIL, anchor="ra")
        y += 32
        for player in self.match["players"]:
            if player["is_me"]:
                self._box(PAD, y, WIDTH - PAD, y + _ROW, _MINE, radius=6)
            self._line(y)
            name = player["name"] or self.texts["unread"]
            color = TEXT if player["name"] else DETAIL
            self._text(PAD + 12, y + _ROW / 2, self._short(name, 18, True, 250), 18, color, bold=True, anchor="lm")
            for field, right, has_share in columns:
                share = player.get(f"{field}_share") if has_share else None
                if share is not None:
                    text = f" ({round(share * 100)}%)"
                    self._text(right, y + _ROW / 2 + 1, text, 14, DETAIL, anchor="rm")
                    right -= self._width(text, 14)
                self._text(right, y + _ROW / 2, shown_value(field, player[field], self.language), 18, bold=True, anchor="rm")
            y += _ROW
        return y

    def _comparison(self, y):
        mode = self.match["mode"] or ""
        if not self.others:
            self._text(PAD + 12, y + 4, self.texts["none"].format(mode=mode), 15, DETAIL)
            return y + 34
        title = self.texts["compared_mine" if self.match["multiplayer"] else "compared"]
        self._text(PAD + 12, y, title.format(mode=mode), 16, bold=True)
        y += 30
        squad = ["won"] if self.match["multiplayer"] else ["placement", "squad_kills", "squad_damage"]
        fields = squad + ["damage", "kills", "kill_death", "deaths", "assists", "kda", "score"]
        first, last = 300, 1080
        rights = [first + (last - first) * i / (len(fields) - 1) for i in range(len(fields))]
        for field, right in zip(fields, rights):
            # Kill e danni di squadra accanto ai propri: qui l'etichetta va su due righe
            words = self._label(field).split(" di ") if self.language == "it" else self._label(field).split(" ", 1)
            if field.startswith("squad_") and len(words) == 2:
                words = [words[0], f"di {words[1]}"] if self.language == "it" else words
                self._text(right, y - 6, words[0], 13, DETAIL, anchor="ra")
                self._text(right, y + 8, words[1], 13, DETAIL, anchor="ra")
            else:
                self._text(right, y + 6, self._label(field), 14, DETAIL, anchor="ra")
        y += 30
        this = self._figures(self.match)
        self._line(y)
        self._box(PAD, y, WIDTH - PAD, y + _ROW, _MINE, radius=6)
        self._text(PAD + 12, y + _ROW / 2, self.texts["this"], 16, bold=True, anchor="lm")
        for field, right in zip(fields, rights):
            self._text(right, y + _ROW / 2, shown_value(field, this[field], self.language), 18, bold=True, anchor="rm")
        y += _ROW
        for label, other in zip(self.texts["previous"], self.others):
            self._line(y)
            self._text(PAD + 12, y + 5, label, 16, bold=True)
            self._text(PAD + 12, y + 27, self._when(other), 13, DETAIL)
            figures = self._figures(other)
            for field, right in zip(fields, rights):
                self._text(right, y + 4, shown_value(field, figures[field], self.language), 17, anchor="ra")
                self._difference(right, y + 28, difference(field, this[field], figures[field], self.language), field)
            y += _COMPARED_ROW
        return y

    def _figures(self, match):
        """I dati della squadra e quelli dell'utente, sempre il primo giocatore."""
        mine = match["players"][0] if match["players"] else {}
        fields = ("damage", "kills", "kill_death", "deaths", "assists", "kda", "score")
        return {**{key: match[key] for key in ("won", "placement", "squad_kills", "squad_damage")}, **{f: mine.get(f) for f in fields}}

    def _difference(self, right, y, found, field):
        if not found:
            return
        text, better = found
        color = {1: _BETTER, -1: _WORSE, 0: DETAIL}[better]
        self._text(right, y, text, 13, color, bold=True, anchor="ra")
        if better:
            # Il triangolo si disegna: il grassetto di Segoe UI non ha tutti i simboli. In su se il valore è
            # più alto; per la posizione, se è migliore: il 3° posto sta sotto il 1°
            higher = better > 0 if field == "placement" else (better > 0) != (field in _LOWER_IS_BETTER)
            x, top = right - self._width(text, 13, True) - 14, y + 5
            points = [(x, top + 9), (x + 10, top + 9), (x + 5, top)] if higher else [(x, top), (x + 10, top), (x + 5, top + 9)]
            self.canvas.polygon([(self._px(a), self._px(b)) for a, b in points], fill=color)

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
        close = self.texts["close"].format(key=hotkey_label(self.key, self.language)) if self.key else self.texts["close_mouse"]
        self._text(left - 20, y + 16, close, 15, TEXT, anchor="rm")
        room = left - 20 - self._width(close, 15) - 24 - PAD - 12
        notes = [self.texts["damage_later"]] if self.waits_damage else []
        notes += [self.texts["legend"]] if self.others else []
        for i, note in enumerate(notes):
            middle = y + 16 + (i - (len(notes) - 1) / 2) * 17
            self._text(PAD + 12, middle, self._short(note, 13, False, room), 13, DETAIL, anchor="lm")

    def _close_button(self, x, y):
        self._box(x, y, x + 34, y + 34, _RED, radius=6)
        for start, end in (((11, 11), (23, 23)), ((23, 11), (11, 23))):
            self.canvas.line([self._px(x + start[0]), self._px(y + start[1]), self._px(x + end[0]), self._px(y + end[1])],
                             fill=TEXT, width=max(2, self._px(2.5)))
        self._area("close", x, y, x + 34, y + 34)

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

    def _box(self, x1, y1, x2, y2, color, radius=0):
        self.canvas.rounded_rectangle((self._px(x1), self._px(y1), self._px(x2) - 1, self._px(y2) - 1), self._px(radius), fill=color)

    def _line(self, y):
        self.canvas.line((self._px(PAD), self._px(y), self._px(WIDTH - PAD), self._px(y)), fill=_LINE, width=max(1, self._px(1)))

    def _area(self, name, x1, y1, x2, y2):
        self.areas[name] = tuple(self._px(value) for value in (x1, y1, x2, y2))
