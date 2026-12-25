"""Un piccolo avviso in alto sullo schermo del gioco, per qualche secondo. Lascia passare i clic (overlay.py)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .overlay import TRANSPARENT, Overlay

# note: accettato, ma qualcosa era diverso dal solito (il blu dei dati della pagina)
COLORS = {"ok": "#2e9e5b", "note": "#338ced", "problem": "#f5a524", "wrong": "#d9473f"}
# Quanto resta sullo schermo: gli errori più a lungo, perché vanno letti (chiesto dall'utente)
SECONDS = {"ok": 3.5, "note": 3.5, "problem": 6, "wrong": 6}
BACKGROUND, TEXT, DETAIL = "#16191d", "#ffffff", "#c9ced6"
FONTS = Path(r"C:\Windows\Fonts")


def picture(title, detail, kind, scale=1.0):
    """L'avviso disegnato: titolo in grassetto, una riga sotto, una barra colorata a sinistra."""
    bold = ImageFont.truetype(str(FONTS / "segoeuib.ttf"), round(20 * scale))
    regular = ImageFont.truetype(str(FONTS / "segoeui.ttf"), round(16 * scale))
    pad, bar = round(16 * scale), round(6 * scale)
    width = min(round(640 * scale), max(round(300 * scale), round(max(
        bold.getlength(title), regular.getlength(detail)) + 2 * pad + bar)))
    height = round(76 * scale) if detail else round(52 * scale)
    image = Image.new("RGB", (width, height), TRANSPARENT)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=round(10 * scale), fill=BACKGROUND)
    draw.rectangle((0, round(10 * scale), bar - 1, height - round(10 * scale)), fill=COLORS[kind])
    draw.text((bar + pad, round(12 * scale)), title, font=bold, fill=TEXT)
    if detail:
        draw.text((bar + pad, round(44 * scale)), shortened(detail, regular, width - 2 * pad - bar), font=regular, fill=DETAIL)
    return image


def shortened(text, font, width):
    """Il testo accorciato con "…" se non sta nella larghezza."""
    while font.getlength(text) > width and len(text) > 1:
        text = text[:-2] + "…"
    return text


class Toasts:
    """Mostra un avviso per volta: uno nuovo chiude quello di prima."""

    def __init__(self):
        self._overlay = Overlay()

    def show(self, title, detail, kind):
        self._overlay.show(lambda scale, hovered: (picture(title, detail, kind, scale), {}), seconds=SECONDS[kind])

    def hide(self):
        self._overlay.hide()
