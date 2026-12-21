"""Controlli sulla completezza e la coerenza delle partite lette."""
from bisect import bisect_right

from .columns import (
    BATTLE_ROYALE_FIELDS, BY_KEY, CONFIRMED, MULTIPLAYER_FIELDS, PLAYER_FIELDS, PLAYER_NUMBERS, RANKED, SQUAD_SIZE,
    foreign_name_slots, is_multiplayer, player_key, slots_used)


def find_issues(matches, my_name=""):
    """Problemi per partita: {id: [{"field": chiave, "message": testo}]}."""
    result = {}
    wrong_levels = _wrong_levels(matches)       # si vedono solo confrontando le partite fra loro
    for match in matches:
        if match.get("confirmed") == CONFIRMED:
            continue
        issues = [
            *_missing_values(match), *_unknown_mode(match),
            *_wrong_kill_total(match), *_not_me(match, my_name), *wrong_levels.get(match["id"], []),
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


WEAPONS_VIEW = ('Screenshot fatto con le armi al posto dei numeri: mancano punteggio, kill, morti, assist e specialità. '
                'I tuoi arrivano dai totali ufficiali, se il programma era aperto mentre giocavi. La prossima volta premi '
                'F ("View stats") prima dello screenshot; se ti va bene così, conferma la partita.')


def weapons_view_slots(match):
    """I giocatori presenti (con nome o livello) ma senza nessun numero. Se sono almeno due lo screenshot mostrava
    le armi: una scheda vuota ha comunque i suoi numeri (100, 0, 2, 0)."""
    slots = [slot for slot in range(1, slots_used(match) + 1)
             if not all(_is_missing(match, player_key(slot, field)) for field in ("name", "level"))
             and all(_is_missing(match, player_key(slot, field)) for field in PLAYER_NUMBERS)]
    return slots if len(slots) >= 2 else []


def players_present(match):
    """Quanti giocatori ha la partita: quelli con almeno un dato."""
    return sum(any(not _is_missing(match, player_key(slot, field.key)) for field in PLAYER_FIELDS)
               for slot in range(1, slots_used(match) + 1))


def small_squad(match):
    """In multiplayer la squadra può avere meno di quattro giocatori, e allora lo screenshot ha solo le loro schede
    (il lettore le conta dalla loro posizione): non è un errore, ma l'avviso dello screenshot lo dice.
    Restituisce quanti sono, o 0 se la squadra è al completo."""
    count = players_present(match)
    return count if is_multiplayer(match) and 0 < count < slots_used(match) else 0


def _squad_complete(match):
    """La squadra può avere meno giocatori del solito (uno è uscito o il gioco è crashato): se le kill dei presenti
    fanno già le kill di squadra, nella schermata non c'erano altre schede. In multiplayer non c'è il totale di
    squadra: le schede lette sono tutti i giocatori."""
    if small_squad(match):
        return True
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
    foreign = foreign_name_slots(match)
    for slot in range(1, slots_used(match) + 1):
        fields = [field.key for field in PLAYER_FIELDS
                  if (slot not in weapons or field.key in ("name", "level"))
                  and (slot not in foreign or field.key != "name")]
        keys = [player_key(slot, field) for field in fields]
        missing = [key for key in keys if _is_missing(match, key)]
        if len(missing) == len(keys):
            if not _squad_complete(match):
                yield _issue(keys[0], f"Manca il giocatore {slot} su {slots_used(match)}")
            continue
        for key in missing:
            yield _issue(key, f"Manca: {BY_KEY[key].label}")


def _unknown_mode(match):
    if match.get("mode") and match["mode"] not in (*SQUAD_SIZE, RANKED) and not is_multiplayer(match):
        yield _issue("mode", f"Modalità non riconosciuta: {match['mode']}")


def _wrong_kill_total(match):
    """Le kill dei giocatori devono sommare al totale di squadra."""
    kills = [match.get(player_key(slot, "kills")) for slot in range(1, slots_used(match) + 1)]
    total = match.get("squad_kills")
    if total is None or None in kills:
        return      # già segnalato come valore mancante
    if sum(kills) != total:
        yield _issue("squad_kills", f"Le kill dei giocatori fanno {sum(kills)}, il totale è {total}")


def _wrong_levels(matches):
    """{id: problemi}. Il livello di un giocatore col tempo può solo salire: si segnalano le letture che restano
    fuori dalla sua più lunga serie crescente. Il livello 1 si segnala sempre, anche per chi si è visto una volta
    sola: è il risultato tipico di una lettura sbagliata, e chi l'ha davvero si conferma."""
    result, readings = {}, {}
    for match in matches:
        for slot in range(1, slots_used(match) + 1):
            name, level = match.get(player_key(slot, "name")), match.get(player_key(slot, "level"))
            if level == 1:
                result.setdefault(match["id"], []).append(_issue(
                    player_key(slot, "level"), f"Livello 1 per il giocatore {slot}: probabilmente è letto male"))
            elif name and isinstance(level, int):
                when = (match.get("date") or "", match.get("time") or "")
                readings.setdefault(name, []).append((when, level, match["id"], slot))
    for name, seen in readings.items():
        seen.sort()     # nella stessa ora e minuto, in ordine di livello: l'ordine vero non si sa
        growing = _longest_growing([level for _, level, _, _ in seen])
        for position, (_, level, match_id, slot) in enumerate(seen):
            if position not in growing:
                result.setdefault(match_id, []).append(_issue(
                    player_key(slot, "level"), f"Il livello {level} di {name} non torna con le sue altre partite"))
    return result


def _longest_growing(values):
    """Le posizioni della più lunga serie mai in calo; a parità di lunghezza quella con i valori più bassi."""
    ends, previous = [], []     # ends[n]: dove finisce la serie lunga n+1 con l'ultimo valore più basso
    for position, value in enumerate(values):
        length = bisect_right(ends, value, key=values.__getitem__)
        previous.append(ends[length - 1] if length else None)
        ends[length:length + 1] = [position]
    found, position = set(), ends[-1] if ends else None
    while position is not None:
        found.add(position)
        position = previous[position]
    return found


def _not_me(match, my_name):
    """Il proprio nick letto male, o una partita importata prima che si scartassero quelle senza l'utente."""
    name = match.get(player_key(1, "name"))
    if my_name and name and name != my_name:
        yield _issue(player_key(1, "name"), f"Il primo giocatore è {name}, non {my_name}")
