"""Dove si trovano le informazioni nella schermata "YOUR SQUAD".

Le misure sono prese su uno screenshot 3440x1440. Il gioco scala l'interfaccia
in base all'altezza e ancora gli elementi a sinistra, al centro o a destra:
per questo le stesse misure valgono per 21:9 e 16:9, a qualsiasi risoluzione.
"""
from dataclasses import dataclass

REF_WIDTH, REF_HEIGHT = 3440, 1440

CARD_PITCH = 522        # distanza fra i centri di due schede giocatore
MAX_CARDS = 4


@dataclass(frozen=True)
class Region:
    left: int
    top: int
    right: int
    bottom: int
    anchor: str = "center"   # "left", "center" o "right"

    def shifted(self, dx, dy=0):
        return Region(self.left + dx, self.top + dy, self.right + dx, self.bottom + dy, self.anchor)

    def to_pixels(self, width, height):
        scale = height / REF_HEIGHT
        offset = {
            "left": 0,
            "center": (width - REF_WIDTH * scale) / 2,
            "right": width - REF_WIDTH * scale,
        }[self.anchor]
        return (
            round(self.left * scale + offset), round(self.top * scale),
            round(self.right * scale + offset), round(self.bottom * scale),
        )


# Testata
HEADER = Region(170, 40, 700, 125, "left")
MATCH_TIME = Region(3000, 40, 3265, 125, "right")      # nel multiplayer c'è anche VICTORY o DEFEAT
PLACEMENT = Region(1300, 180, 2140, 290)
SQUAD_KILLS = Region(1330, 485, 1560, 575)
SQUAD_DAMAGE = Region(1840, 485, 2150, 575)

# Scheda giocatore: coordinate come se la scheda fosse centrata sullo schermo
CARD_NAME = Region(1560, 850, 1848, 890)
CARD_LEVEL = Region(1892, 868, 1960, 908)
CARD_YOU = Region(1680, 795, 1760, 836)
# Ogni cifra occupa circa 36 pixel: c'è posto fino a 8 cifre (i danni possono averne 4 o più)
CARD_HIGHLIGHT_VALUE = Region(1570, 970, 1870, 1030)
CARD_HIGHLIGHT_LABEL = Region(1490, 1035, 1950, 1080)
CARD_SCORE = Region(1545, 1140, 1637, 1180)
CARD_KILLS = Region(1645, 1140, 1710, 1180)
CARD_DEATHS = Region(1730, 1140, 1795, 1180)
CARD_ASSISTS = Region(1815, 1140, 1882, 1180)
VIEW_TOGGLE = Region(1560, 1210, 1900, 1270)     # "F VIEW STATS" o "F VIEW WEAPONS", sotto le schede


# Nel multiplayer mancano piazzamento e totali di squadra, e le schede sono più in basso
MULTIPLAYER_CARD_DROP = 79       # con meno il nome prende anche il bordo dello sfondo, e su un cielo chiaro non si legge


def card_offsets(count):
    """Spostamento orizzontale di ogni scheda: il gruppo è centrato."""
    return [round((i - (count - 1) / 2) * CARD_PITCH) for i in range(count)]
