"""Riconosce dalla forma un nome scritto in cinese, giapponese o coreano, senza OCR: serve quando la sua lingua non ha
il riconoscimento del testo installato in Windows, e quindi il nome non si può leggere.

Nel riquadro del nome le lettere latine occupano una fascia piena alta quanto le maiuscole; accenti, ascendenti e
discendenti hanno poco inchiostro. Gli ideogrammi, l'hiragana e l'hangul sono più alti e pieni dall'alto in basso.
Misurato il 18/12 sul riquadro alto 40 px: nomi latini veri al massimo 24 righe piene (207 nomi), nomi latini fatti
solo di maiuscole accentate 26, il nome cinese vero 31, nomi disegnati con i font di Windows 29-34. Restano sotto
i nomi giapponesi con i segni più semplici (ハヤテ, 23) e qualche nome coreano (아이유, 26): per quelli resta l'avviso del nome mancante.
Il cirillico ha la forma del latino: l'OCR lo legge con lettere latine simili.
"""
from PIL import Image

from .digits import whiteness

HEIGHT = 40             # il riquadro del nome di uno screenshot alto 1440 px; gli altri si portano a questa altezza
MIN_CONTRAST = 60       # sotto, nel riquadro non c'è scritto nulla (la scheda di chi è uscito dalla partita)
FULL_ROW = 0.25         # una riga è piena se ha almeno questa parte dell'inchiostro della riga più piena
MIN_FULL_ROWS = 28


def is_east_asian(image):
    gray = whiteness(image)
    gray = gray.resize((max(1, round(gray.width * HEIGHT / gray.height)), HEIGHT), Image.BICUBIC)
    background, text = _percentile(gray, 0.5), _percentile(gray, 0.99)
    if text - background < MIN_CONTRAST:
        return False
    threshold = (background + text) / 2
    pixels = gray.load()
    ink = [sum(pixels[x, y] > threshold for x in range(gray.width)) for y in range(HEIGHT)]
    return sum(count >= max(ink) * FULL_ROW for count in ink) >= MIN_FULL_ROWS


def _percentile(gray, fraction):
    seen, total = 0, gray.width * gray.height
    for value, count in enumerate(gray.histogram()):
        seen += count
        if seen > total * fraction:
            return value
    return 255
