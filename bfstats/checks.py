"""Controlli sulla completezza e la coerenza delle partite lette."""
from .columns import (
    BY_KEY, CONFIRMED, MATCH_FIELDS, PLAYER_FIELDS, SQUAD_SIZE, player_key, slots_used)
from .duplicates import find_duplicates

_REQUIRED = ["date", *MATCH_FIELDS]


def find_issues(matches, my_name=""):
    """Problemi per partita: {id: [{"field": chiave, "message": testo}]}."""
    duplicates = find_duplicates(matches)
    result = {}
    for match in matches:
        if match.get("confirmed") == CONFIRMED:
            continue
        issues = [
            *_missing_values(match), *_unknown_mode(match),
            *_wrong_kill_total(match), *_not_me(match, my_name),
        ]
        if match["id"] in duplicates:
            issues.append(_issue("id", f"Sembra uguale a {duplicates[match['id']]}"))
        if issues:
            result[match["id"]] = issues
    return result


def summary(issues):
    """Testo per la colonna "Verifica" del foglio."""
    return "; ".join(issue["message"] for issue in issues) or "OK"


def _issue(field, message):
    return {"field": field, "message": message}


def _is_missing(match, key):
    return match.get(key) in (None, "")


def _missing_values(match):
    for key in _REQUIRED:
        if _is_missing(match, key):
            yield _issue(key, f"Manca: {BY_KEY[key].label}")
    for slot in range(1, slots_used(match) + 1):
        keys = [player_key(slot, field.key) for field in PLAYER_FIELDS]
        missing = [key for key in keys if _is_missing(match, key)]
        if len(missing) == len(keys):
            yield _issue(keys[0], f"Manca il giocatore {slot} su {slots_used(match)}")
            continue
        for key in missing:
            yield _issue(key, f"Manca: {BY_KEY[key].label}")


def _unknown_mode(match):
    if match.get("mode") and match["mode"] not in SQUAD_SIZE:
        yield _issue("mode", f"Modalità non riconosciuta: {match['mode']}")


def _wrong_kill_total(match):
    """Le kill dei giocatori devono sommare al totale di squadra."""
    kills = [match.get(player_key(slot, "kills")) for slot in range(1, slots_used(match) + 1)]
    total = match.get("squad_kills")
    if total is None or None in kills:
        return      # già segnalato come valore mancante
    if sum(kills) != total:
        yield _issue("squad_kills", f"Le kill dei giocatori fanno {sum(kills)}, il totale è {total}")


def _not_me(match, my_name):
    name = match.get(player_key(1, "name"))
    if my_name and name and name != my_name:
        yield _issue(player_key(1, "name"), f"Il primo giocatore è {name}, non {my_name}")
