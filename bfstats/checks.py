"""Controlli sulla completezza e la coerenza delle partite lette."""
from .columns import (
    BATTLE_ROYALE_FIELDS, BY_KEY, CONFIRMED, MAX_PLAYERS, MULTIPLAYER_FIELDS, PLAYER_FIELDS, SQUAD_SIZE, is_multiplayer,
    player_key, slots_used)


def find_issues(matches, my_name=""):
    """Problemi per partita: {id: [{"field": chiave, "message": testo}]}."""
    result = {}
    teammates = {match.get(player_key(slot, "name")) for match in matches for slot in range(2, MAX_PLAYERS + 1)}
    for match in matches:
        if match.get("confirmed") == CONFIRMED:
            continue
        issues = [
            *_missing_values(match), *_unknown_mode(match),
            *_wrong_kill_total(match), *_not_me(match, my_name, teammates),
        ]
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


NUMBERS = ("score", "kills", "deaths", "assists")
WEAPONS_VIEW = ('Screenshot fatto con le armi al posto dei numeri: mancano punteggio, kill, morti, assist e specialità. '
                'I tuoi arrivano dai totali ufficiali, se il programma era aperto mentre giocavi. La prossima volta premi '
                'F ("View stats") prima dello screenshot; se ti va bene così, conferma la partita.')


def weapons_view_slots(match):
    """I giocatori presenti (con nome o livello) ma senza nessun numero. Se sono almeno due lo screenshot mostrava
    le armi: una scheda vuota ha comunque i suoi numeri (100, 0, 2, 0)."""
    slots = [slot for slot in range(1, slots_used(match) + 1)
             if not all(_is_missing(match, player_key(slot, field)) for field in ("name", "level"))
             and all(_is_missing(match, player_key(slot, field)) for field in NUMBERS)]
    return slots if len(slots) >= 2 else []


def _squad_complete(match):
    """La squadra può avere meno giocatori del solito (uno è uscito o il gioco è crashato): se le kill dei presenti
    fanno già le kill di squadra, nella schermata non c'erano altre schede."""
    kills = [match.get(player_key(slot, "kills")) for slot in range(1, slots_used(match) + 1)]
    known = [value for value in kills if value not in (None, "")]
    return bool(known) and match.get("squad_kills") not in (None, "") and sum(known) == match["squad_kills"]


def _missing_values(match):
    required = ["date", *(MULTIPLAYER_FIELDS if is_multiplayer(match) else BATTLE_ROYALE_FIELDS)]
    for key in required:
        if _is_missing(match, key):
            yield _issue(key, f"Manca: {BY_KEY[key].label}")
    weapons = weapons_view_slots(match)
    if weapons:
        yield _issue(player_key(weapons[0], "score"), WEAPONS_VIEW)
    for slot in range(1, slots_used(match) + 1):
        fields = [field.key for field in PLAYER_FIELDS
                  if slot not in weapons or field.key in ("name", "level")]
        keys = [player_key(slot, field) for field in fields]
        missing = [key for key in keys if _is_missing(match, key)]
        if len(missing) == len(keys):
            if not _squad_complete(match):
                yield _issue(keys[0], f"Manca il giocatore {slot} su {slots_used(match)}")
            continue
        for key in missing:
            yield _issue(key, f"Manca: {BY_KEY[key].label}")


def _unknown_mode(match):
    if match.get("mode") and match["mode"] not in SQUAD_SIZE and not is_multiplayer(match):
        yield _issue("mode", f"Modalità non riconosciuta: {match['mode']}")


def _wrong_kill_total(match):
    """Le kill dei giocatori devono sommare al totale di squadra."""
    kills = [match.get(player_key(slot, "kills")) for slot in range(1, slots_used(match) + 1)]
    total = match.get("squad_kills")
    if total is None or None in kills:
        return      # già segnalato come valore mancante
    if sum(kills) != total:
        yield _issue("squad_kills", f"Le kill dei giocatori fanno {sum(kills)}, il totale è {total}")


def _not_me(match, my_name, teammates):
    """Il proprio nick letto male. Un compagno già visto al primo posto invece è normale: la partita è sua,
    giocata senza l'utente, e lo screenshot lo ha fatto lui."""
    name = match.get(player_key(1, "name"))
    if my_name and name and name != my_name and name not in teammates:
        yield _issue(player_key(1, "name"), f"Il primo giocatore è {name}, non {my_name}")
