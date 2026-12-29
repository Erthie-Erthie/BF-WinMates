"""Nickname: rimedia alle lettere che l'OCR non può distinguere (I, l, 1, O, Q, 0, _)."""
import re
from difflib import SequenceMatcher

from .columns import ALL_PLAYER_FIELDS, MAX_PLAYERS, NAME_KEYS, foreign_name_slots, player_key

# Q: nel font del gioco la coda è piccola e l'OCR la perde, leggendo una O
_LOOKALIKES = str.maketrans({"l": "1", "i": "1", "|": "1", "o": "0", "q": "0", "_": " "})
MIN_SIMILARITY = 0.6


def skeleton(name):
    """Forma ridotta: due letture diverse dello stesso nick danno lo stesso risultato."""
    return " ".join(name.lower().translate(_LOOKALIKES).split())


class NameBook:
    """Riporta ogni nick letto alla grafia già usata nelle partite salvate. I nick corretti o confermati a mano
    (renames) si riconoscono anche letti con qualche lettera diversa o mancante (vedi _close)."""

    def __init__(self, matches, my_name="", renames=None):
        self._my_name = my_name
        self._known = {
            skeleton(match[key]): match[key]
            for match in matches for key in NAME_KEYS if match.get(key)
        }
        self._known.update({skeleton(old): new for old, new in (renames or {}).items()})
        if my_name:     # anche prima che una partita salvata lo contenga: serve a riconoscerlo in una scheda non sua
            self._known[skeleton(my_name)] = my_name
        self._taught = set((renames or {}).values())

    def apply(self, match):
        for key in NAME_KEYS:
            name = match.get(key)
            if name:
                others = [match.get(other) for other in NAME_KEYS if other != key]
                found = self._known.get(skeleton(name)) or self._closest_taught(name, others) or name
                match[key] = self._known.setdefault(skeleton(name), found)
        # La scheda 1 è quella con l'etichetta YOU: basta una forte somiglianza. Non se sono già in un'altra scheda:
        # lo screenshot è di un compagno, che può avere un nick simile (per esempio lo stesso clan).
        read_name = match.get(NAME_KEYS[0]) or ""
        is_elsewhere = self._my_name in [match.get(key) for key in NAME_KEYS[1:]]
        if self._my_name and not is_elsewhere and similar(read_name, self._my_name):
            match[NAME_KEYS[0]] = self._my_name
        _put_first(match, self._my_name)

    def _closest_taught(self, name, others):
        """Il nick insegnato più vicino al nome letto, se è uno solo e non è già un altro giocatore della partita."""
        distances = {}
        for taught in self._taught - set(others):
            distance = _distance(skeleton(name), skeleton(taught))
            if distance <= max(len(name), len(taught)) // _LETTERS_PER_ERROR + _same_number(name, taught):
                distances.setdefault(distance, []).append(taught)
        closest = distances[min(distances)] if distances else []
        return closest[0] if len(closest) == 1 else None


# Una lettera sbagliata o mancante ogni tanti caratteri: un nick di meno di 5 lettere deve essere letto giusto,
# uno di 5-9 può avere un errore ("Bruno3@O" è Bruno300), uno di 10-14 due ("ilvestr0084" è Silvestro84)
_LETTERS_PER_ERROR = 5


def _same_number(first, second):
    """1 se i due nomi finiscono con lo stesso numero di almeno due cifre: l'OCR legge bene le cifre, quindi è un
    indizio forte e vale un errore in più nelle lettere ("Ruo 29", con L e p perse, è Lupo_29)."""
    numbers = [re.search(r"\d{2,}$", name) for name in (first, second)]
    return int(all(numbers) and numbers[0][0] == numbers[1][0])


def _distance(first, second):
    """Quante lettere aggiungere, togliere o cambiare per passare da un nome all'altro. Una cifra al posto di un'altra
    non si accetta mai: l'OCR non le confonde, mentre due giocatori possono avere lo stesso nome con numeri diversi."""
    previous = list(range(len(second) + 1))
    for i, a in enumerate(first, start=1):
        current = [i]
        for j, b in enumerate(second, start=1):
            change = 0 if a == b else len(first) + len(second) if a.isdigit() and b.isdigit() else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + change))
        previous = current
    return previous[-1]


def includes(match, my_name):
    """L'utente è fra i giocatori, anche con il nick letto un po' male (poi lo si corregge in Controlli)."""
    return any(similar(match[key], my_name) for key in NAME_KEYS if match.get(key))


def similar(first, second):
    """Abbastanza simili da poter essere due letture dello stesso nick."""
    return _similarity(first, second) >= MIN_SIMILARITY


def _put_first(match, my_name):
    """Negli screenshot fatti dai compagni il giocatore 1 è un altro: li scambia."""
    slot = next((s for s in range(2, MAX_PLAYERS + 1)
                 if my_name and match.get(player_key(s, "name")) == my_name), None)
    if slot and match.get(NAME_KEYS[0]) != my_name:
        for field in ALL_PLAYER_FIELDS:
            mine, other = player_key(slot, field.key), player_key(1, field.key)
            match[mine], match[other] = match.get(other), match.get(mine)
        foreign = foreign_name_slots(match)
        if foreign:
            match["foreign_names"] = ", ".join(str({1: slot, slot: 1}.get(s, s)) for s in sorted(foreign))


def _similarity(first, second):
    return SequenceMatcher(None, skeleton(first), skeleton(second)).ratio()


def rename(match, old, new):
    """Corregge un nick nella partita. Restituisce True se è cambiato qualcosa."""
    keys = [key for key in NAME_KEYS if match.get(key) == old]
    for key in keys:
        match[key] = new
    return bool(keys)
