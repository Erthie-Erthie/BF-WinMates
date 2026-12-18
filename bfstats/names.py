"""Nickname: rimedia alle lettere che l'OCR non può distinguere (I, l, 1, O, Q, 0, _)."""
from difflib import SequenceMatcher

from .columns import ALL_PLAYER_FIELDS, MAX_PLAYERS, NAME_KEYS, foreign_name_slots, player_key

# Q: nel font del gioco la coda è piccola e l'OCR la perde, leggendo una O
_LOOKALIKES = str.maketrans({"l": "1", "i": "1", "|": "1", "o": "0", "q": "0", "_": " "})
MIN_SIMILARITY = 0.6


def skeleton(name):
    """Forma ridotta: due letture diverse dello stesso nick danno lo stesso risultato."""
    return " ".join(name.lower().translate(_LOOKALIKES).split())


class NameBook:
    """Riporta ogni nick letto alla grafia già usata nelle partite salvate."""

    def __init__(self, matches, my_name="", renames=None):
        self._my_name = my_name
        self._known = {
            skeleton(match[key]): match[key]
            for match in matches for key in NAME_KEYS if match.get(key)
        }
        self._known.update({skeleton(old): new for old, new in (renames or {}).items()})

    def apply(self, match):
        for key in NAME_KEYS:
            name = match.get(key)
            if name:
                match[key] = self._known.setdefault(skeleton(name), name)
        # La scheda 1 è quella con l'etichetta YOU: basta una forte somiglianza. Non se sono già in un'altra scheda:
        # lo screenshot è di un compagno, che può avere un nick simile (per esempio lo stesso clan).
        read_name = match.get(NAME_KEYS[0]) or ""
        is_elsewhere = self._my_name in [match.get(key) for key in NAME_KEYS[1:]]
        if self._my_name and not is_elsewhere and _similarity(read_name, self._my_name) >= MIN_SIMILARITY:
            match[NAME_KEYS[0]] = self._my_name
        _put_first(match, self._my_name)


def includes(match, my_name):
    """L'utente è fra i giocatori, anche con il nick letto un po' male (poi lo si corregge in Controlli)."""
    return any(_similarity(match[key], my_name) >= MIN_SIMILARITY for key in NAME_KEYS if match.get(key))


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
