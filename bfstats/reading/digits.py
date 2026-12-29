"""Lettura dei numeri confrontando ogni cifra con dei modelli salvati.

L'OCR di Windows scambia la virgola delle migliaia per un 1 e ignora le cifre
isolate. Il font del gioco però è sempre lo stesso, quindi basta un confronto
diretto con i modelli in digit_templates.json (creati da tools/build_digits.py).
"""
import json
import operator
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops

TEMPLATES_PATH = Path(__file__).with_name("digit_templates.json")

WORK_HEIGHT = 120            # altezza a cui viene portato ogni ritaglio
GLYPH_WIDTH, GLYPH_HEIGHT = 12, 16
MIN_CONTRAST = 60            # sotto questa differenza di luce il riquadro è vuoto
MAX_DISTANCE = 0.20          # oltre questa differenza media la cifra non è affidabile


def read_number(image):
    """Restituisce il numero contenuto nel ritaglio, o None se non è leggibile."""
    digits = [classify(glyph) for glyph in extract_glyphs(image)]
    if not digits or None in digits:
        return None
    return int("".join(digits))


def classify(glyph):
    label, difference = min(
        ((label, distance(glyph, template)) for label, template in _templates()),
        key=lambda item: item[1],
        default=(None, 1),
    )
    return label if difference <= MAX_DISTANCE else None


def extract_glyphs(image):
    """Isola le cifre, da sinistra a destra, scartando virgole e cornici."""
    gray = whiteness(image)
    gray = gray.resize(
        (round(gray.width * WORK_HEIGHT / gray.height), WORK_HEIGHT), Image.BICUBIC)
    darkest, brightest = _brightness_range(gray)
    if brightest - darkest < MIN_CONTRAST:
        return []
    threshold = darkest + (brightest - darkest) * 0.55
    mask = gray.point(lambda value: 255 if value > threshold else 0)

    # Una cifra sta dentro il riquadro: ciò che tocca il bordo sopra o sotto è lo sfondo chiaro accanto allo stemma
    # del livello, che essendo più alto faceva scartare le cifre vere e si leggeva "1"
    boxes = [box for box in _components(mask)
             if box[3] - box[1] >= WORK_HEIGHT * 0.3 and box[1] > 0 and box[3] < WORK_HEIGHT]
    if not boxes:
        return []
    # Le cifre hanno tutte la stessa altezza: virgole e angoli delle cornici no.
    height = max(box[3] - box[1] for box in boxes)
    boxes = [
        box for box in boxes
        if box[3] - box[1] >= height * 0.85 and box[2] - box[0] <= height
    ]
    return [_normalize(mask.crop(box)) for box in sorted(boxes)]


def whiteness(image):
    """Quanto ogni pixel è bianco: il canale più scuro. Le cifre sono bianche, mentre la cornice arancione
    di un record personale ("migliore di sempre") diventa scura e non si attacca più alle cifre."""
    red, green, blue = image.convert("RGB").split()
    return ImageChops.darker(ImageChops.darker(red, green), blue)


def _brightness_range(gray):
    """Livelli di sfondo e testo, ignorando i pochi pixel estremi."""
    return percentile(gray, 0.30), percentile(gray, 0.995)


def percentile(gray, fraction):
    """Il livello di grigio sotto cui sta questa parte dei pixel."""
    seen, total = 0, gray.width * gray.height
    for value, count in enumerate(gray.histogram()):
        seen += count
        if seen >= total * fraction:
            return value
    return 255


def _components(mask):
    """Riquadri (sinistra, alto, destra, basso) delle macchie di pixel contigui."""
    width, height = mask.size
    pixels = bytearray(mask.tobytes())
    boxes = []
    start = pixels.find(255)
    while start != -1:
        left = right = start % width
        top = bottom = start // width
        stack = [start]
        pixels[start] = 0
        while stack:
            position = stack.pop()
            x, y = position % width, position // width
            left, right = min(left, x), max(right, x)
            top, bottom = min(top, y), max(bottom, y)
            if x > 0 and pixels[position - 1]:
                pixels[position - 1] = 0
                stack.append(position - 1)
            if x < width - 1 and pixels[position + 1]:
                pixels[position + 1] = 0
                stack.append(position + 1)
            if y > 0 and pixels[position - width]:
                pixels[position - width] = 0
                stack.append(position - width)
            if y < height - 1 and pixels[position + width]:
                pixels[position + width] = 0
                stack.append(position + width)
        boxes.append((left, top, right + 1, bottom + 1))
        start = pixels.find(255, start)
    return boxes


def _normalize(glyph):
    """Porta la cifra a dimensione fissa senza deformarla (l'1 resta stretto)."""
    width = min(GLYPH_WIDTH, max(1, round(glyph.width * GLYPH_HEIGHT / glyph.height)))
    canvas = Image.new("L", (GLYPH_WIDTH, GLYPH_HEIGHT))
    canvas.paste(glyph.resize((width, GLYPH_HEIGHT), Image.BOX), ((GLYPH_WIDTH - width) // 2, 0))
    return canvas.tobytes()


def distance(glyph, template):
    return sum(map(abs, map(operator.sub, glyph, template))) / (255 * len(glyph))


@lru_cache(maxsize=1)
def _templates():
    if not TEMPLATES_PATH.exists():
        return []
    stored = json.loads(TEMPLATES_PATH.read_text(encoding="utf-8"))
    return [(label, bytes.fromhex(glyph)) for label, glyphs in stored.items() for glyph in glyphs]
