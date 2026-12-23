"""Riconosce la stessa partita dai suoi dati, qualunque sia il nome o il formato del file.

Serve per le copie salvate di nuovo, per gli screenshot dei compagni e per i file già
importati da un altro PC. Nickname, data e nome del file non contano: possono cambiare.

Uno screenshot rifatto subito (il primo era troppo presto, o il tasto è stato premuto due volte) ha una regola sua,
is_retake: in un minuto non si gioca un'altra partita, quindi bastano modalità e dati fissi uguali, anche se i numeri
stavano ancora salendo. Chi la usa deve aver già controllato il tempo fra i due screenshot (SAME_MOMENT_SECONDS).
"""
from collections import Counter, defaultdict

from .checks import find_issues
from .columns import ALL_PLAYER_FIELDS, MATCH_FIELDS, MAX_PLAYERS, PLAYER_FIELDS, player_key

_FIELDS = ("duration", "placement", "squad_kills", "squad_damage")
MIN_EQUAL = 4           # con meno valori in comune non si può esserne certi
MAX_DIFFERENT = 1       # un valore può essere stato letto male o corretto a mano
SAME_MOMENT_SECONDS = 60
# Dati che non cambiano mentre i numeri della schermata salgono: in uno screenshot rifatto devono coincidere
_FIXED_FIELDS = ("placement", "duration", "map", "outcome")
_SLOTS = range(1, MAX_PLAYERS + 1)
_PLAYER_KEYS = {player_key(slot, field.key) for slot in _SLOTS for field in ALL_PLAYER_FIELDS}
_READ_KEYS = [*MATCH_FIELDS, *(player_key(slot, field.key) for slot in _SLOTS for field in PLAYER_FIELDS)]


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


def is_retake(first, second):
    """Lo stesso screenshot rifatto entro SAME_MOMENT_SECONDS (il tempo lo controlla chi chiama): stessa modalità,
    nessun dato fisso diverso e almeno uno uguale. Due partite diverse con la stessa posizione e la stessa durata al
    secondo, in un minuto, non esistono."""
    if not first.get("mode") or first["mode"] != second.get("mode"):
        return False
    agree = False
    for field in _FIXED_FIELDS:
        a, b = first.get(field), second.get(field)
        if _is_empty(a) or _is_empty(b):
            continue
        if a != b:
            return False
        agree = True
    return agree


def is_better(reading, saved, nickname=""):
    """La nuova lettura è migliore: meno problemi nei controlli, a parità più dati letti."""
    return _quality(reading, nickname) > _quality(saved, nickname)


def with_better_reading(saved, reading):
    """La partita con la lettura migliore al posto di quella salvata, che completa solo ciò che manca. Della partita
    salvata restano id, data, ora, file e gli altri dati che non vengono dallo screenshot."""
    kept = {key: value for key, value in saved.items()
            if key not in reading and key not in _PLAYER_KEYS and key != "foreign_names"}
    result = {**kept, **reading, **{key: saved[key] for key in ("id", "date", "time", "file") if key in saved}}
    fill_missing(result, saved)
    return result


def separated(retake, current, date, hour, file):
    """Annulla l'unione di uno screenshot rifatto (storage.retakes): (la partita com'era prima, con le correzioni
    fatte dopo l'unione; la partita nuova dello screenshot)."""
    corrections = {key: value for key, value in current.items() if retake["after"].get(key) != value}
    restored = {**retake["before"], **corrections, "id": current["id"]}
    return restored, {"id": retake["new_id"], "date": date, "time": hour, "file": file, **retake["reading"]}


def is_identical(first, second):
    """Gli stessi dati dello screenshot, posto per posto: lo stesso screenshot fatto due volte."""
    return all(first.get(key) == second.get(key) for key in _READ_KEYS)


def fill_missing(original, other):
    """Completa i dati mancanti; i giocatori si abbinano come in _pair_players, non per posizione."""
    pairs = [(key, key) for key in MATCH_FIELDS]
    for mine, theirs in _pair_players(original, other).items():
        pairs += [(player_key(mine, field.key), player_key(theirs, field.key)) for field in ALL_PLAYER_FIELDS]
    for mine, theirs in pairs:
        if original.get(mine) is None:
            original[mine] = other.get(theirs)


def _pair_players(original, other):
    """{posto in original: posto in other}. Prima per nickname; poi per punteggio, se è uno solo (un nickname
    non letto, perché lo screenshot era troppo presto, o letto in un altro modo); infine una scheda vuota prende,
    in ordine, i giocatori rimasti. Negli screenshot dei compagni le schede sono disposte in un altro modo."""
    def value(match, slot, field):
        return match.get(player_key(slot, field))

    def empty(match, slot):
        return all(_is_empty(value(match, slot, field.key)) for field in PLAYER_FIELDS)

    theirs = [slot for slot in _SLOTS if not empty(other, slot)]
    pairs = {}

    def pair_by(field):
        for mine in _SLOTS:
            wanted = value(original, mine, field)
            if mine in pairs or _is_empty(wanted):
                continue
            found = [slot for slot in theirs if slot not in pairs.values() and value(other, slot, field) == wanted]
            if len(found) == 1:
                pairs[mine] = found[0]

    pair_by("name")
    pair_by("score")
    rest = [slot for slot in theirs if slot not in pairs.values()]
    for mine in _SLOTS:
        if rest and mine not in pairs and empty(original, mine):
            pairs[mine] = rest.pop(0)
    return pairs


def _quality(match, nickname):
    issues = find_issues([{**match, "id": "", "date": match.get("date") or "-", "confirmed": ""}], nickname)
    return -len(issues.get("", [])), sum(not _is_empty(match.get(key)) for key in _READ_KEYS)


def _is_empty(value):
    return value in (None, "")


def _scores(match):
    scores = (match.get(player_key(slot, "score")) for slot in _SLOTS)
    return Counter(score for score in scores if score is not None)
