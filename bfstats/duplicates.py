"""Riconosce la stessa partita dai suoi dati, qualunque sia il nome o il formato del file.

Serve per le copie salvate di nuovo, per gli screenshot dei compagni e per i file già
importati da un altro PC. Nickname, data e nome del file non contano: possono cambiare.
"""
from collections import Counter, defaultdict

from .columns import ALL_PLAYER_FIELDS, MATCH_FIELDS, MAX_PLAYERS, NAME_KEYS, player_key

_FIELDS = ("duration", "placement", "squad_kills", "squad_damage")
MIN_EQUAL = 4           # con meno valori in comune non si può esserne certi
MAX_DIFFERENT = 1       # un valore può essere stato letto male o corretto a mano


def is_same_match(first, second):
    if first.get("mode") and second.get("mode") and first["mode"] != second["mode"]:
        return False
    equal = different = 0
    for field in _FIELDS:
        a, b = first.get(field), second.get(field)
        if a is None or b is None:
            continue
        if a != b:
            different += 1
        elif a:                 # due zeri uguali non provano nulla
            equal += 1
    # I punteggi senza ordine: in quelli dei compagni le schede sono disposte diversamente
    a, b = _scores(first), _scores(second)
    common = a & b
    equal += sum(count for score, count in common.items() if score)
    different += min(a.total(), b.total()) - common.total()
    return equal >= MIN_EQUAL and different <= MAX_DIFFERENT


def find_same(match, matches):
    """La partita uguale a quella data, oppure None."""
    return next((other for other in matches if is_same_match(match, other)), None)


def find_duplicates(matches):
    """Partite presenti due volte: {id della copia: id dell'originale}."""
    by_score = defaultdict(list)        # si confrontano solo quelle con un punteggio in comune
    result = {}
    for match in matches:
        scores = _scores(match)
        original = find_same(match, (other for score in scores for other in by_score[score]))
        if original:
            result[match["id"]] = result.get(original["id"], original["id"])    # anche la copia di una copia
        for score in scores:
            by_score[score].append(match)
    return result


def merge_duplicates(storage):
    """Unisce le partite salvate due volte. Restituisce gli id delle copie tolte."""
    matches = {match["id"]: match for match in storage.matches()}
    copies = find_duplicates(matches.values())
    for copy_id, original_id in copies.items():
        fill_missing(matches[original_id], matches[copy_id])
        storage.merge_copy(copy_id, matches[original_id])
    return set(copies)


def fill_missing(original, other):
    """Completa i dati mancanti; i giocatori si abbinano per nickname, non per posizione."""
    pairs = [(key, key) for key in MATCH_FIELDS]
    slots = {other[key]: key.removesuffix("name") for key in NAME_KEYS if other.get(key)}
    for key in NAME_KEYS:
        if original.get(key) in slots:
            pairs += [(key.removesuffix("name") + field.key, slots[original[key]] + field.key)
                      for field in ALL_PLAYER_FIELDS]
    for mine, theirs in pairs:
        if original.get(mine) is None:
            original[mine] = other.get(theirs)


def _scores(match):
    scores = (match.get(player_key(slot, "score")) for slot in range(1, MAX_PLAYERS + 1))
    return Counter(score for score in scores if score is not None)
