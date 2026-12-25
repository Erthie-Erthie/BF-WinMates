"""Il disegno del post-partita (post_match.py), con Pillow. Le misure sono quelle a 1080p, moltiplicate per scale."""
from PIL import Image, ImageDraw, ImageFont

from .overlay import RESIZE, TITLE, TRANSPARENT
from .toast import BACKGROUND, COLORS, DETAIL, FONTS, TEXT, shortened
from .tray import hotkey_label

TEXTS = {
    "it": {
        "title": "Le ultime 3 partite", "damage": "Danni", "kills": "Kill", "assists": "Assist", "kill_death": "K/D",
        "matches": ["Questa partita", "Penultima", "Terzultima"], "teammates": "Compagni in questa partita",
        "won": "Vinta", "lost": "Persa", "unread": "Nickname non letto",
        "damage_later": "I danni arrivano fra qualche minuto", "correct": "Correggi", "reopen": "Per riaprirlo: {key}",
    },
    "en": {
        "title": "Last 3 matches", "damage": "Damage", "kills": "Kills", "assists": "Assists", "kill_death": "K/D",
        "matches": ["This match", "Previous", "Two matches ago"], "teammates": "Teammates in this match",
        "won": "Won", "lost": "Lost", "unread": "Nickname not read",
        "damage_later": "Damage arrives in a few minutes", "correct": "Correct", "reopen": "Reopen: {key}",
    },
}
WIDTH, PAD, _RADIUS = 700, 28, 14
_TITLE_BAR, _CLOSE_WIDTH, _TOP = 38, 52, 56        # _TOP: dove comincia il riepilogo, sotto la barra del titolo
_LINE, _RAISED, _BAR_COLOR = "#30343a", "#20242a", "#2a2f37"
_BRAND, _ON_BRAND, _RED = "#f47230", "#0b0b0b", "#c62f2f"
_BEST, _GOLD = "#53c556", "#fbb315"
# La tabella: le sole voci volute dall'utente, con il bordo destro della loro colonna
_COLUMNS = [("damage", 390), ("kills", 480), ("assists", 575), ("kill_death", 660)]
_HEADINGS, _ROW, _SECTION = 30, 44, 44
# Caratteri con gli alfabeti che Segoe UI non ha (cinese, giapponese, coreano), se Windows li ha installati
_OTHER_SCRIPTS = [("가", "힣", "malgunbd.ttf"), ("぀", "ヿ", "YuGothB.ttc"), ("⺀", "鿿", "msyhbd.ttc")]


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
    return ratio(value, language) if field == "kill_death" else whole(value, language)


def best(values):
    """Il più alto fra i valori di più partite; None se non c'è niente da distinguere: uno solo, o tutti uguali."""
    known = [round(value, 2) for value in values if value is not None]      # come appaiono, con due decimali
    return max(known) if len(set(known)) > 1 else None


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
        y = self._table(y)
        self._footer(y + 14)
        self._resize_corner(height)
        return self.image, self.areas

    def _height(self):
        teammates = self._teammates()
        rows = 1 + len(self.others) + len(teammates)
        return _TOP + 62 + (34 if self._has_problem() else 0) + _HEADINGS + _ROW * rows + (_SECTION if teammates else 0) + 14 + 52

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
        if match["multiplayer"]:
            result, first = match["won"], match["won"]
            label = "–" if result is None else self.texts["won" if result else "lost"]
        else:
            result, first = match["placement"], match["placement"] == 1
            label = "–" if result is None else place(result, self.language)
        width = max(60, self._width(label, 24, True) + 28)
        self._box(PAD, y, PAD + width, y + 42, _GOLD if first else _RAISED, radius=8)
        self._text(PAD + width / 2, y + 21, label, 24, "#0b0b0b" if first else TEXT, bold=True, anchor="mm")
        self._text(PAD + width + 16, y + 21, match["mode"] or "–", 24, bold=True, anchor="lm")
        return y + 62

    def _status(self, y):
        """Dopo un problema di lettura (o qualcosa di insolito), l'esito dello screenshot."""
        if not self._has_problem():
            return y
        title, detail, kind = self.status
        self._box(PAD, y, PAD + 4, y + 24, COLORS[kind])
        self._text(PAD + 14, y + 1, self._short(f"{title}. {detail}", 15, True, WIDTH - 2 * PAD - 14), 15, COLORS[kind], bold=True)
        return y + 34

    def _table(self, y):
        """Una sola tabella: le partite dell'utente una sotto l'altra, poi i compagni in questa partita."""
        for field, right in _COLUMNS:
            self._text(right, y + 6, self.texts[field], 14, DETAIL, anchor="ra")
        y += _HEADINGS
        mine = [match["players"][0] if match["players"] else {} for match in (self.match, *self.others)]
        winners = {field: best([figures.get(field) for figures in mine]) for field, _ in _COLUMNS}
        for i, (label, figures) in enumerate(zip(self.texts["matches"], mine)):
            if i == 0:
                self._box(PAD - 12, y, WIDTH - PAD + 12, y + _ROW, _RAISED, radius=6)
            self._row(y, label, figures, winners)
            y += _ROW
        teammates = self._teammates()
        if teammates:
            self._line(y + 10)
            self._text(PAD, y + _SECTION - 8, self.texts["teammates"], 14, DETAIL, anchor="ls")
            y += _SECTION
        for player in teammates:
            self._row(y, player["name"] or self.texts["unread"], player, {})
            y += _ROW
        return y

    def _row(self, y, label, figures, winners):
        """winners: per ogni voce, il valore da mettere in verde."""
        middle = y + _ROW / 2
        self._text(PAD, middle, self._short(label, 17, False, 260), 17, anchor="lm")
        for field, right in _COLUMNS:
            value, winner = figures.get(field), winners.get(field)
            is_best = None not in (value, winner) and round(value, 2) == winner
            self._text(right, middle, shown_value(field, value, self.language), 21, _BEST if is_best else TEXT, bold=True, anchor="rm")

    def _teammates(self):
        return self.match["players"][1:]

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
        # Un solo promemoria: prima i danni, se mancano, poi il tasto
        reopen = self.texts["reopen"].format(key=hotkey_label(self.key, self.language)) if self.key else ""
        note = self.texts["damage_later"] if self.waits_damage else reopen
        self._text(PAD, y + 16, self._short(note, 14, False, left - PAD - 16), 14, DETAIL, anchor="lm")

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
