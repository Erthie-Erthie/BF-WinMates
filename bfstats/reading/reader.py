"""Da screenshot della schermata "YOUR SQUAD" a dati della partita."""
import os
import re
from collections import Counter
from difflib import SequenceMatcher, get_close_matches
from functools import lru_cache

from PIL import Image, ImageStat

from ..columns import CASUAL, DEFEAT, MAX_PLAYERS, MULTIPLAYER_MODES, RANKED, SQUAD_SIZE, VICTORY, player_key
from . import layout
from .digits import read_number, whiteness
from .east_asian import is_east_asian
from .glyphs import exact_lookalikes
from .text import PADDING, WIDE_PADDING, read_lines, read_other_script

# Lettere che l'OCR confonde con cifre nel piazzamento ("IST PLACE" = 1ST)
_LETTERS_TO_DIGITS = str.maketrans("ILOSBZ", "110582")

# Specialità viste finora: correggono piccoli errori dell'OCR ("GIJNS" = GUNS).
# Quelle non in elenco restano come sono state lette.
_HIGHLIGHTS = [
    "Kills with assault rifles", "Kills with carbines", "Kills with smgs",
    "Kills with machine guns", "Kills with sniper rifles", "Headshot kills",
    "Teammates revived", "Dog tags taken", "Spot assists", "Missions completed",
    "Safes cracked", "Vehicles destroyed", "Grenades thrown",
    # Multiplayer
    "Kills with pistols", "Kills with marksman rifles", "Melee kills", "Objectives captured & neutralized",
]
# Le stesse con il gioco in italiano: si salvano con il nome inglese, così le statistiche restano unite.
# Solo quelle viste in uno screenshot; le altre restano in italiano finché non se ne vede una.
_ITALIAN_HIGHLIGHTS = {
    "Uccisioni con fucili d'assalto": "Kills with assault rifles",
    "Uccisioni con carabine": "Kills with carbines",
    "Uccisioni con fucili da cecchino": "Kills with sniper rifles",
    "Uccisioni con smg": "Kills with smgs",
    "Uccisioni con colpo alla testa": "Headshot kills",
    "Veicoli distrutti": "Vehicles destroyed",
    "Granate lanciate": "Grenades thrown",
}
# La scritta sopra la scheda di chi ha fatto lo screenshot, in inglese e in italiano
_YOU = re.compile(r"\b(YOU|TU)\b")
# Il titolo delle ranked: supposto, finché non si vede uno screenshot ("Ranked Battle Royale" nelle pagine di EA;
# CLASSIFICATA è un'ipotesi per il gioco in italiano)
_RANKED_TITLE = re.compile(r"\b(RANKED|CLASSIFICAT[AE])\b")
# Le Quad amatoriali: "AMATORIALE BATTLE ROYALE QUAD" e "CASUAL BATTLE ROYALE QUADS", visti negli screenshot
_CASUAL_WORDS = ("AMATORIALE", "CASUAL")


# Le letture da provare per i testi della testata: com'è, poi tenendo solo i pixel più bianchi di così
# (provate sugli screenshot con il cielo o le esplosioni dietro alle scritte)
WHITE_LEVELS = (None, 150, 170, 200, 210)
# Un'immagine più bassa non è uno screenshot del gioco (un'icona, una miniatura): i riquadri di layout sarebbero vuoti
MIN_HEIGHT = 360


class NotAMatchScreenshot(Exception):
    """L'immagine non è una schermata di fine partita con la squadra."""


def read_match(path):
    """Lo stesso file non si legge due volte: lo screenshot del tasto rapido lo controlla capture.py e subito dopo lo
    importa importer.py. Il file è riconosciuto da percorso, dimensione e data: se cambia, si rilegge."""
    info = os.stat(path)
    return dict(_read_once(str(path), info.st_size, info.st_mtime_ns))


def read_mode(path):
    """Solo la modalità, dal titolo: molto più veloce di read_match. None se non si legge."""
    image = _open(path)
    return _read_header(_Screen(image))["mode"] if image.height >= MIN_HEIGHT else None


def _open(path):
    with Image.open(path) as source:
        return source.convert("RGB")


@lru_cache(maxsize=2)
def _read_once(path, size, modified):
    image = _open(path)
    if image.height < MIN_HEIGHT:
        raise NotAMatchScreenshot("Non sembra la schermata YOUR SQUAD di fine partita")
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
    foreign = []
    for slot, player in enumerate(players, start=1):
        if player.pop("foreign_name", False):
            foreign.append(str(slot))
        match.update({player_key(slot, field): value for field, value in player.items()})
    if foreign:
        match["foreign_names"] = ", ".join(foreign)
    return match


class _Screen:
    def __init__(self, image):
        self._image = image
        self._numbers = {}      # zona -> numero: le schede dei giocatori si leggono prima per trovarle, poi per i dati

    def lines(self, region, white_above=None, padding=PADDING, threshold=None):
        """white_above: per i testi bianchi su uno sfondo chiaro. Ciò che è meno bianco diventa nero, il resto
        si allunga fino al bianco pieno: una soglia netta assottiglierebbe le lettere. threshold: la soglia netta,
        ma dopo l'ingrandimento (vedi _read_name)."""
        image = self._crop(region)
        if white_above:
            stretch = 255 / (255 - white_above)
            image = whiteness(image).point(lambda value: max(0, round((value - white_above) * stretch)))
        return read_lines(image, padding=padding, threshold=threshold)

    def other_script(self, region):
        return read_other_script(self._crop(region))

    def east_asian(self, region):
        return is_east_asian(self._crop(region))

    def lookalikes(self, region, name):
        return exact_lookalikes(name, self._crop(region))

    def number(self, region):
        if region not in self._numbers:
            self._numbers[region] = read_number(self._crop(region))
        return self._numbers[region]

    def brightness(self, region):
        """Luminosità media, da 0 a 255."""
        return ImageStat.Stat(self._crop(region).convert("L")).mean[0]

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
    # Le battle royale dal numero di giocatori, qualunque sia il resto del titolo ("RAPID ROYALE TRIO")
    mode = _battle_royale(title)
    if not mode:       # le modalità multiplayer note, anche con qualche lettera letta male
        known = {name.upper(): name for name in MULTIPLAYER_MODES}
        found = get_close_matches(title, known, n=1, cutoff=0.8)
        mode = known[found[0]] if found else title.title() or None
    return {"mode": mode, "map": lines[1].title() if len(lines) > 1 else None}


def _battle_royale(title):
    """Parole intere, anche al plurale ("BATTLE ROYALE QUADS"): "SQUAD DEATHMATCH" contiene QUAD.
    Le ranked e le amatoriali prima di tutto, perché il titolo contiene anche QUAD: una lettera letta male nella loro
    parola non deve farle finire fra le Quad."""
    if re.search(_RANKED_TITLE, title):
        return RANKED
    if any(get_close_matches(word, _CASUAL_WORDS, n=1, cutoff=0.8) for word in title.split()):
        return CASUAL
    return next((mode for mode in SQUAD_SIZE if re.search(rf"\b{mode.upper()}S?\b", title)), None)


def _shows_weapons(screen):
    """Sotto le schede c'è "F VIEW STATS" quando mostrano le armi (e "VIEW WEAPONS" quando mostrano i numeri)."""
    return any("VIEW STATS" in " ".join(screen.lines(layout.VIEW_TOGGLE.shifted(0, drop))).upper()
               for drop in (layout.MULTIPLAYER_CARD_DROP, 0))


def _mode_likeness(title):
    """Da 0 a 1, quanto il titolo letto somiglia a una modalità conosciuta."""
    title = title.upper()
    if _battle_royale(title):
        return 1
    return max(SequenceMatcher(None, title, mode.upper()).ratio() for mode in MULTIPLAYER_MODES)


def _read_outcome(screen):
    def parse(lines):
        text = " ".join(lines).upper()
        if "VICTORY" in text or "VITTORIA" in text:     # l'italiano non è ancora stato visto in uno screenshot
            return VICTORY
        return DEFEAT if "DEFEAT" in text or "SCONFITTA" in text else None

    return _first_read(screen, layout.MATCH_TIME, parse)


def _read_duration(screen):
    def parse(lines, pattern=r"(\d{1,2})\s*[:.]\s*(\d{2})\b"):
        found = re.search(pattern, " ".join(lines).replace("O", "0"))
        return f"{found[1]}:{found[2]}" if found else None

    duration = _first_read(screen, layout.MATCH_TIME, parse)
    if duration:
        return duration
    # Sul fuoco l'OCR perde i due punti ("0629" per 06:29) e a qualche livello sbaglia una cifra ("0609"):
    # senza due punti la lettura vale solo se almeno due livelli danno la stessa
    readings = [parse(screen.lines(layout.MATCH_TIME, white_above), r"\b(\d{2})([0-5]\d)\b")
                for white_above in _DURATION_LEVELS]
    votes = Counter(filter(None, readings)).most_common(2)
    if votes and votes[0][1] >= 2 and (len(votes) == 1 or votes[1][1] < votes[0][1]):
        return votes[0][0]
    return None


# Più fitti di WHITE_LEVELS: le letture senza due punti devono coincidere fra livelli vicini
_DURATION_LEVELS = (150, 160, 170, 180, 190)


def _read_placement(screen):
    text = " ".join(screen.lines(layout.PLACEMENT)).upper()
    found = re.search(r"([\dILOSBZ]+?)\s*(?:ST|ND|RD|TH)\s*PLACE", text)
    if not found:
        # In italiano "2° POSTO": l'OCR legge il ° come uno 0 ("20 POSTO"), quindi l'ultimo carattere si toglie
        found = re.search(r"([\dILOSBZ]+?)\s*[0O°º]\s*POSTO", text)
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
    yours = [_is_you(screen, offset, drop) for offset in offsets]
    if not any(yours):
        yours = _brightest_badge(screen, offsets, drop)
    cards = [(you, _read_card(screen, offset, drop, with_numbers)) for you, offset in zip(yours, offsets)]
    cards.sort(key=lambda card: not card[0])
    return [player for _, player in cards]


def _has_card(screen, offset, drop):
    """Una scheda esiste se almeno tre dei suoi quattro numeri sono leggibili."""
    regions = (layout.CARD_SCORE, layout.CARD_KILLS, layout.CARD_DEATHS, layout.CARD_ASSISTS)
    return sum(screen.number(r.shifted(offset, drop)) is not None for r in regions) >= 3


def _has_name(screen, offset, drop):
    return screen.number(layout.CARD_LEVEL.shifted(offset, drop)) is not None


def _is_you(screen, offset, drop):
    return bool(_YOU.search(" ".join(screen.lines(layout.CARD_YOU.shifted(offset, drop))).upper()))


def _brightest_badge(screen, offsets, drop):
    """Quando l'OCR non legge YOU o TU (due lettere sfocate si perdono): la scritta sta in un riquadro chiaro, quindi
    è sopra la scheda in cui quel punto è molto più chiaro che nelle altre (sugli screenshot provati 126-157 contro
    al massimo 52)."""
    light = [screen.brightness(layout.CARD_YOU.shifted(offset, drop)) for offset in offsets]
    ranked = sorted(light, reverse=True)
    found = len(ranked) > 1 and ranked[0] >= 90 and ranked[0] >= 2 * ranked[1]
    return [found and value == ranked[0] for value in light]


def _read_card(screen, offset, drop, with_numbers=True):
    def text(region):
        return " ".join(screen.lines(region.shifted(offset, drop))) or None

    def number(region):
        return screen.number(region.shifted(offset, drop))

    # Un nome in cirillico, cinese, giapponese o coreano si legge solo con la sua lingua installata in Windows. Senza,
    # quelli in cinese, giapponese e coreano si riconoscono dalla forma: il nome resta vuoto e non è un errore
    region = layout.CARD_NAME.shifted(offset, drop)
    name = screen.other_script(region)
    foreign = not name and screen.east_asian(region)
    card = {"name": name or (None if foreign else _read_name(screen, region)), "level": number(layout.CARD_LEVEL)}
    if with_numbers:
        card.update({
            "score": number(layout.CARD_SCORE),
            "kills": number(layout.CARD_KILLS),
            "deaths": number(layout.CARD_DEATHS),
            "assists": number(layout.CARD_ASSISTS),
            "highlight": _known_highlight(text(layout.CARD_HIGHLIGHT_LABEL)),
            "highlight_value": number(layout.CARD_HIGHLIGHT_VALUE),
        })
    if foreign:
        card["foreign_name"] = True
    return card


def _read_name(screen, region):
    """Il nome in lettere latine, su una riga sola. Sullo sfondo chiaro di alcuni stemmi l'OCR lo spezza (un nick con
    il trattino basso diventava due pezzi): allora si riprova tenendo solo il bianco del testo, come per la testata, e
    poi con più margine (WIDE_PADDING) e infine con una soglia netta (_NAME_THRESHOLDS).
    Sullo stemma chiaro l'OCR perde anche la prima lettera ("ilvestro84" per Silvestro84) o diverse in mezzo, che la
    lettura del solo bianco trova: se questa completa la lettura normale (_completes), si tiene.
    Infine o, O, 0, 1, l e I si decidono dalla forma (glyphs.py): l'OCR le scambia, il font del gioco no."""
    lines = screen.lines(region)
    if len(lines) != 1:
        attempts = ([{"white_above": white_above} for white_above in WHITE_LEVELS[1:]] + [{"padding": WIDE_PADDING}]
                    + [{"threshold": threshold} for threshold in _NAME_THRESHOLDS])
        lines = next((read for options in attempts if len(read := screen.lines(region, **options)) == 1), lines)
    elif len(whiter := screen.lines(region, WHITE_LEVELS[1])) == 1 and _completes(whiter[0], lines[0]):
        lines = whiter
    name = " ".join(lines).translate(_DASHES)
    return screen.lookalikes(region, name) if name else None


def _completes(whiter, usual):
    """Se whiter ha tutte le lettere di usual, nello stesso ordine, e almeno una in più. Gli spazi non contano: stanno
    al posto delle lettere perse ("il est o8" per Silvestro84)."""
    letters, found = usual.replace(" ", ""), whiter.replace(" ", "")
    rest = iter(found)
    return len(found) > len(letters) and all(letter in rest for letter in letters)


# L'OCR allunga il trattino dei nick ("Nome—X"): nei nomi dei giocatori c'è sempre quello normale
_DASHES = str.maketrans({"—": "-", "–": "-"})
# Un nick lungo e fitto, con cifre e trattini bassi, l'OCR non lo legge con nessun livello di bianco né margine:
# lo legge solo in bianco e nero netto dopo l'ingrandimento, con queste soglie (provate da 120 a 240 su due screenshot)
_NAME_THRESHOLDS = (180, 190)


def _known_highlight(text):
    if not text:
        return None
    label = text.capitalize()
    italian = get_close_matches(label, _ITALIAN_HIGHLIGHTS, n=1, cutoff=0.9)
    if italian:
        return _ITALIAN_HIGHLIGHTS[italian[0]]
    return next(iter(get_close_matches(label, _HIGHLIGHTS, n=1, cutoff=0.9)), label)
