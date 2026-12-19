"""Lettere che l'OCR di Windows confonde ma che il font del gioco disegna diverse: lo zero ha la barra e la O no, la o
minuscola è più bassa di entrambe; l'uno ha il trattino in alto, la l e la I sono una sola asta."""
from .digits import whiteness

_INK = 130          # più bianco di così è il testo: il nome è bianco sulla fascia della scheda
_ROUND = set("oO0@Øø")
_BARS = set("1lI|")
# Misure in frazioni dell'altezza del riquadro del nome (40 pixel a 1440p), prese su 287 nomi veri: la o minuscola è
# alta 16 pixel, O e 0 22; le lettere tonde sono larghe 13-16 pixel; l e I 2-4, l'uno con il trattino 8.
# Al centro dello zero c'è la barra (11-20 pixel), al centro della O nulla.
_TALL = 0.45
_ROUND_WIDTH = (0.28, 0.45)
_THIN = 0.12
_FLAGGED_WIDTH = (0.15, 0.25)
_SLASH = 0.15       # parte del centro della lettera coperta dalla barra


def exact_lookalikes(name, image):
    """Il nome con o, O, 0, 1, l e I decise dalla loro forma nel ritaglio. Se le lettere trovate non sono tante quante
    quelle del nome (due lettere attaccate, uno sfondo chiaro) non si sa quale forma è di quale lettera: resta com'è."""
    pixels, height = whiteness(image).load(), image.height
    glyphs = _glyphs(pixels, image.width, height)
    positions = [i for i, char in enumerate(name) if not char.isspace()]
    if len(glyphs) != len(positions):
        return name
    chars = list(name)
    for i, (left, right, top, bottom) in zip(positions, glyphs):
        width = (right - left) / height
        if chars[i] in _ROUND and _ROUND_WIDTH[0] <= width <= _ROUND_WIDTH[1]:
            if (bottom - top) / height < _TALL:
                chars[i] = "o"
            else:
                chars[i] = "0" if _has_slash(pixels, left, right, top, bottom) else "O"
        elif chars[i] in _BARS and width <= _THIN:
            if chars[i] in "1|":        # una sola asta: dopo una minuscola è una l
                chars[i] = "l" if i and name[i - 1].islower() else "I"
        elif chars[i] in _BARS and _FLAGGED_WIDTH[0] <= width <= _FLAGGED_WIDTH[1]:
            chars[i] = "1"
    return "".join(chars)


def _glyphs(pixels, width, height):
    """(sinistra, destra, alto, basso) di ogni lettera, da sinistra a destra: le colonne con il testo, separate da
    colonne vuote."""
    columns = [[y for y in range(height) if pixels[x, y] > _INK] for x in range(width)]
    glyphs, start = [], None
    for x, rows in enumerate([*columns, []]):
        if rows and start is None:
            start = x
        elif not rows and start is not None:
            ink = [y for column in columns[start:x] for y in column]
            glyphs.append((start, x, min(ink), max(ink) + 1))
            start = None
    return glyphs


def _has_slash(pixels, left, right, top, bottom):
    margin_x, margin_y = round((right - left) * 0.35), round((bottom - top) * 0.35)
    area = [(x, y) for x in range(left + margin_x, right - margin_x) for y in range(top + margin_y, bottom - margin_y)]
    return bool(area) and sum(pixels[x, y] > _INK for x, y in area) >= _SLASH * len(area)
