"""Da screenshot della schermata "YOUR SQUAD" a dati della partita."""
import re
from difflib import SequenceMatcher, get_close_matches

from PIL import Image

from ..columns import DEFEAT, MAX_PLAYERS, MULTIPLAYER_MODES, VICTORY, player_key
from . import layout
from .digits import read_number, whiteness
from .text import read_lines

# Lettere che l'OCR confonde con cifre nel piazzamento ("IST PLACE" = 1ST)
_LETTERS_TO_DIGITS = str.maketrans("IlLOoSBZ", "11100582")

# Specialità viste finora: correggono piccoli errori dell'OCR ("GIJNS" = GUNS).
# Quelle non in elenco restano come sono state lette.
_HIGHLIGHTS = [
    "Kills with assault rifles", "Kills with carbines", "Kills with smgs",
    "Kills with machine guns", "Kills with sniper rifles", "Headshot kills",
    "Teammates revived", "Dog tags taken", "Spot assists", "Missions completed",
    "Safes cracked",
    # Multiplayer
    "Kills with pistols", "Kills with marksman rifles", "Melee kills", "Objectives captured & neutralized",
]


# Le letture da provare per i testi della testata: com'è, poi tenendo solo i pixel più bianchi di così
# (provate sugli screenshot con il cielo o le esplosioni dietro alle scritte)
WHITE_LEVELS = (None, 150, 170, 200, 210)


class NotAMatchScreenshot(Exception):
    """L'immagine non è una schermata di fine partita con la squadra."""


def read_match(path):
    with Image.open(path) as source:
        image = source.convert("RGB")
    screen = _Screen(image)

    match = {**_read_header(screen), "duration": _read_duration(screen)}
    if match["mode"] in MULTIPLAYER_MODES:
        match["outcome"] = _read_outcome(screen)
        drop = layout.MULTIPLAYER_CARD_DROP
    else:
        match.update({
            "placement": _read_placement(screen),
            "squad_kills": screen.number(layout.SQUAD_KILLS),
            "squad_damage": screen.number(layout.SQUAD_DAMAGE),
        })
        drop = 0
    players = _read_players(screen, drop)
    # Con le armi al posto dei numeri restano utili il resto della schermata, i nomi e i livelli
    weapons = not players and _shows_weapons(screen)
    if weapons and match["mode"]:
        players = _read_players(screen, drop, with_numbers=False)
    if not players or (match["mode"] is None and match.get("placement") is None):
        if weapons:
            raise NotAMatchScreenshot('È la schermata YOUR SQUAD con le armi, senza i numeri dei giocatori: '
                                      'nel gioco premi F ("View stats") prima di fare lo screenshot')
        raise NotAMatchScreenshot("Non sembra la schermata YOUR SQUAD di fine partita")
    for slot, player in enumerate(players, start=1):
        match.update({player_key(slot, field): value for field, value in player.items()})
    return match


class _Screen:
    def __init__(self, image):
        self._image = image

    def lines(self, region, white_above=None):
        """white_above: per i testi bianchi su uno sfondo chiaro. Ciò che è meno bianco diventa nero, il resto
        si allunga fino al bianco pieno: una soglia netta assottiglierebbe le lettere."""
        image = self._crop(region)
        if white_above:
            stretch = 255 / (255 - white_above)
            image = whiteness(image).point(lambda value: max(0, round((value - white_above) * stretch))).convert("RGB")
        return read_lines(image)

    def number(self, region):
        return read_number(self._crop(region))

    def _crop(self, region):
        return self._image.crop(region.to_pixels(*self._image.size))


def _first_read(screen, region, parse):
    """Su uno sfondo chiaro l'OCR perde lettere e cifre ("20: 9" invece di 20:19): se la lettura normale non dà
    nulla si riprova tenendo solo il bianco del testo. Non sempre, perché sugli sfondi scuri assottiglia le lettere."""
    for white_above in WHITE_LEVELS:
        value = parse(screen.lines(region, white_above))
        if value:
            return value
    return None


def _read_header(screen):
    # Si tiene la lettura il cui titolo somiglia di più a una modalità: "BREAKTHFOIJGH" su uno sfondo chiaro
    # viene riconosciuto, ma insieme alla mappa tagliata ("SIEGE OF" invece di SIEGE OF CAIRO)
    best_likeness, lines = -1, []
    for white_above in WHITE_LEVELS:
        read = screen.lines(layout.HEADER, white_above)
        likeness = _mode_likeness(read[0] if read else "")
        if likeness > best_likeness:
            best_likeness, lines = likeness, read
        if likeness == 1:
            break
    title = lines[0].upper() if lines else ""
    if "QUAD" in title:
        mode = "Quad"
    elif "DUO" in title:
        mode = "Duo"
    else:       # le modalità multiplayer note, anche con qualche lettera letta male
        known = {name.upper(): name for name in MULTIPLAYER_MODES}
        found = get_close_matches(title, known, n=1, cutoff=0.8)
        mode = known[found[0]] if found else title.title() or None
    return {"mode": mode, "map": lines[1].title() if len(lines) > 1 else None}


def _shows_weapons(screen):
    """Sotto le schede c'è "F VIEW STATS" quando mostrano le armi (e "VIEW WEAPONS" quando mostrano i numeri)."""
    return any("VIEW STATS" in " ".join(screen.lines(layout.VIEW_TOGGLE.shifted(0, drop))).upper()
               for drop in (layout.MULTIPLAYER_CARD_DROP, 0))


def _mode_likeness(title):
    """Da 0 a 1, quanto il titolo letto somiglia a una modalità conosciuta."""
    title = title.upper()
    if "QUAD" in title or "DUO" in title:
        return 1
    return max(SequenceMatcher(None, title, mode.upper()).ratio() for mode in MULTIPLAYER_MODES)


def _read_outcome(screen):
    def parse(lines):
        text = " ".join(lines).upper()
        if "VICTORY" in text:
            return VICTORY
        return DEFEAT if "DEFEAT" in text else None

    return _first_read(screen, layout.MATCH_TIME, parse)


def _read_duration(screen):
    def parse(lines):
        found = re.search(r"(\d{1,2})\s*[:.]\s*(\d{2})\b", " ".join(lines).replace("O", "0"))
        return f"{found[1]}:{found[2]}" if found else None

    return _first_read(screen, layout.MATCH_TIME, parse)


def _read_placement(screen):
    text = " ".join(screen.lines(layout.PLACEMENT)).upper()
    found = re.search(r"([\dILOSBZ]+?)\s*(?:ST|ND|RD|TH)\s*PLACE", text)
    if not found:
        return None
    digits = found[1].translate(_LETTERS_TO_DIGITS)
    return int(digits) if digits.isdigit() else None


def _read_players(screen, drop=0, with_numbers=True):
    """Legge le schede, con il proprietario dello screenshot al primo posto. drop: quanto sono più in basso.
    with_numbers=False: le schede mostrano le armi, quindi si leggono solo nome e livello."""
    has_card = _has_card if with_numbers else _has_name
    # Il gruppo è centrato: con un numero di schede sbagliato i riquadri cadono
    # a cavallo fra due schede e non si legge nulla di sensato.
    for count in range(MAX_PLAYERS, 0, -1):
        offsets = layout.card_offsets(count)
        if all(has_card(screen, offset, drop) for offset in offsets):
            break
    else:
        return []
    cards = [(_is_you(screen, offset, drop), _read_card(screen, offset, drop, with_numbers)) for offset in offsets]
    cards.sort(key=lambda card: not card[0])
    return [player for _, player in cards]


def _has_card(screen, offset, drop):
    """Una scheda esiste se almeno tre dei suoi quattro numeri sono leggibili."""
    regions = (layout.CARD_SCORE, layout.CARD_KILLS, layout.CARD_DEATHS, layout.CARD_ASSISTS)
    return sum(screen.number(r.shifted(offset, drop)) is not None for r in regions) >= 3


def _has_name(screen, offset, drop):
    return screen.number(layout.CARD_LEVEL.shifted(offset, drop)) is not None


def _is_you(screen, offset, drop):
    return "YOU" in " ".join(screen.lines(layout.CARD_YOU.shifted(offset, drop))).upper()


def _read_card(screen, offset, drop, with_numbers=True):
    def text(region):
        return " ".join(screen.lines(region.shifted(offset, drop))) or None

    def number(region):
        return screen.number(region.shifted(offset, drop))

    if not with_numbers:
        return {"name": text(layout.CARD_NAME), "level": number(layout.CARD_LEVEL)}
    return {
        "name": text(layout.CARD_NAME),
        "level": number(layout.CARD_LEVEL),
        "score": number(layout.CARD_SCORE),
        "kills": number(layout.CARD_KILLS),
        "deaths": number(layout.CARD_DEATHS),
        "assists": number(layout.CARD_ASSISTS),
        "highlight": _known_highlight(text(layout.CARD_HIGHLIGHT_LABEL)),
        "highlight_value": number(layout.CARD_HIGHLIGHT_VALUE),
    }


def _known_highlight(text):
    if not text:
        return None
    label = text.capitalize()
    return next(iter(get_close_matches(label, _HIGHLIGHTS, n=1, cutoff=0.9)), label)
