"""Partite senza screenshot, di ogni modalità, ricavate dalla crescita dei totali ufficiali.

A ogni lettura si confrontano i totali con quelli della lettura prima: la differenza sono le partite
giocate nel frattempo. Se sono più di una restano insieme, perché non si possono separare.
Le partite si registrano tutte; quelle che hanno lo screenshot si tolgono dopo, quando servono,
così il risultato resta giusto anche se lo screenshot viene importato o corretto più tardi.
"""
import re
from datetime import datetime, timedelta

from .columns import CONFIRMED, MULTIPLAYER_MODES, PLAYER_NUMBERS, VICTORY
from .official import season_stats

COUNTS = {
    "matches": "played_match_total", "wins": "won_match_total", "kills": "human_kills_total",
    "deaths": "deaths_total", "assists": "assists_gm_official", "score": "score_total",
    "seconds": "tp_level",      # tempo giocato, c'è in ogni stagione (tp_gm_all solo dalla terza)
}
# Solo nelle battle royale: ognuno comprende i precedenti (chi vince è anche fra i primi 10)
PLACINGS = {"top2": "toptwo_gm_all", "top3": "top3_br_total", "top5": "topfive_gm_all", "top10": "topten_gm_all"}
PLACING_LIMITS = {"wins": 1, "top2": 2, "top3": 3, "top5": 5, "top10": 10}
# Nelle battle royale kill e assist dei totali sopra comprendono anche i nemici abbattuti e poi rianimati: la schermata
# di fine partita conta solo quelli confermati (Quad Season 5: 3536 kill confermate su 3965)
CONFIRMED_FIELDS = {"confirmed_kills": "killconfirm_human_y_total", "confirmed_assists": "assistconfirm_human_y_total"}
BATTLE_ROYALE = {
    "GraniteSquad0": "Quad", "GraniteDuo0": "Duo", "GraniteSolo0": "Solo", "GraniteRapidTrio0": "Trio",
}
OTHER_MODES = {
    "GraniteGauntlet0": "Gauntlet", "MP_KOTH0": "King of the Hill", "MP_SquadDM0": "Squad Deathmatch",
    "MP_TeamDM0": "Team Deathmatch",
}
TIMED = {"timed_kills": "kills", "timed_score": "score"}       # vedi mode_totals
_FIELD_OF = {name: field for field, name in {**COUNTS, **PLACINGS, **CONFIRMED_FIELDS}.items()}

SAME_SESSION = timedelta(hours=12)      # entro questo tempo il giorno della partita è sicuro
SHORTEST_MATCH = timedelta(minutes=3)   # più partite di così non si possono giocare: è una correzione dei totali
# Lo screenshot viene prima dell'aggiornamento dei totali, e a volte se ne conosce solo l'ora
EARLY, LATE = timedelta(minutes=60), timedelta(minutes=5)


def mode_label(name):
    """Il nome da mostrare, anche per le modalità future: "MP_CarrierStrike0" -> "Carrier Strike".
    Alcuni totali ufficiali non sono di una modalità: None."""
    if not name:
        return None
    known = BATTLE_ROYALE.get(name) or OTHER_MODES.get(name)
    return known or re.sub(r"(?<=[a-z])(?=[A-Z])", " ", re.sub(r"^MP_|0$", "", name))


def read_counts(answer):
    """{"Season5 Conquest0": {"matches": 3, "wins": 1, ...}}. Un dato assente vale zero."""
    counts = {}
    for name, mode, season, value in season_stats(answer):
        field = _FIELD_OF.get(name)
        if field and value is not None and (field in COUNTS or mode in BATTLE_ROYALE):
            counts.setdefault(f"{season} {mode}", {})[field] = round(value)
    return counts


def record(answer, user_id, storage, now=None):
    """Registra le partite giocate dalla lettura precedente. Restituisce quante righe ha aggiunto."""
    now = now or datetime.now()
    counts, base = read_counts(answer), storage.baseline()
    added = 0
    if base and base["user_id"] == user_id:
        since = datetime.fromisoformat(base["taken_at"])
        for key, current in list(counts.items()):
            before = base["counts"].get(key, {})
            played = current.get("matches", 0) - before.get("matches", 0)
            if played <= 0:     # una risposta incompleta non deve far ricomparire le partite vecchie
                counts[key] = {**current, **before}     # ma i dati nuovi (es. il tempo) si aggiungono
            elif played <= (now - since) / SHORTEST_MATCH + 1:
                storage.save_other_match(_new_record(key, before, current, since, now))
                added += 1
        counts = {**base["counts"], **counts}
    storage.save_baseline({"user_id": user_id, "taken_at": now.isoformat(timespec="seconds"), "counts": counts})
    return added


def _new_record(key, before, current, since, until):
    _, mode = key.split(" ", 1)
    fields = [*COUNTS, *(PLACINGS if mode in BATTLE_ROYALE else ())]
    is_dated = since.date() == until.date() or until - since <= SAME_SESSION
    return {
        "id": f"{key} {current['matches']}",        # uguale su ogni PC
        "date": until.date().isoformat() if is_dated else None,
        "time": until.strftime("%H:%M"),
        "mode": mode_label(mode),
        "since": since.isoformat(timespec="minutes"),
        "until": until.isoformat(timespec="minutes"),
        **{field: max(0, growth(before, current, field)) for field in fields},
        # Le letture salvate prima del 15/12/2026 non hanno il tempo: la differenza sarebbe il totale di sempre.
        # Gli altri dati invece mancano quando valgono zero
        **({"seconds": None} if before and "seconds" not in before else {}),
    }


def growth(before, current, field):
    """Quanto è cresciuto un totale fra due letture. Kill e assist confermati quando ci sono in tutte e due: le letture
    salvate prima non li hanno, e confrontarli con i totali normali darebbe numeri sbagliati."""
    confirmed = f"confirmed_{field}"
    if confirmed in current and (confirmed in before or field not in before):     # niente prima: valevano zero
        field = confirmed
    return current.get(field, 0) - before.get(field, 0)


def without_screenshot(records, matches, nickname):
    """Le partite registrate, tolte quelle che sono già fra gli screenshot."""
    return _pair(records, matches, nickname)[0]


def compare(records, matches, nickname):
    """In un solo abbinamento, le partite registrate senza screenshot (come without_screenshot) e gli screenshot che
    i totali ufficiali contraddicono: {id: [{"field", "message"}]}, per Controlli. Una partita confermata a mano non
    si segnala più."""
    remaining, differences = _pair(records, matches, nickname)
    numbers = {match["id"]: match for match in matches}
    return remaining, {match_id: [{"field": f"p1_{found[0][0]}", "message": _disagreement_text(found)}]
                       for match_id, found in differences.items() if numbers[match_id].get("confirmed") != CONFIRMED}


_NUMBER_NAMES = {"kills": "kill", "deaths": "morti", "assists": "assist", "score": "punteggio"}


def _disagreement_text(differences):
    shown = ", ".join(f"{_NUMBER_NAMES[field]} {official:,} invece di {read:,}".replace(",", ".")
                      for field, official, read in differences)
    return (f"Non coincide con i totali ufficiali: {shown}. Controlla lo screenshot e correggi i numeri letti male; "
            "se lo screenshot è giusto, conferma la partita.")


def _pair(records, matches, nickname):
    """Abbina partite registrate e screenshot. Restituisce le registrate rimaste senza screenshot e le differenze
    degli screenshot abbinati che non coincidono: {id: [(campo, ufficiale, letto)]}."""
    records = [record_ for record_ in records if _was_played(record_)]
    free = {match["id"]: match for match in matches if match.get("p1_name") == nickname}
    by_score = {}
    for match in free.values():
        by_score.setdefault(match.get("p1_score"), []).append(match)

    unknown = []
    for record_ in records:         # prima quelle riconoscibili con certezza
        same = next((match for match in by_score.get(record_["score"], ())
                     if match["id"] in free and _is_same(record_, match)), None)
        if same:
            del free[same["id"]]
        else:
            unknown.append(record_)
    remaining = [_subtract_screenshots(record_, free) for record_ in unknown]
    remaining = [record_ for record_ in remaining if record_["matches"]]
    # Rimane una sola partita registrata e un solo screenshot giocato in quel momento: sono la stessa partita anche se
    # i numeri non coincidono (letti male). Contarle tutte e due la raddoppierebbe: si tiene lo screenshot e si segnala
    differences = {}
    for record_ in list(remaining):
        if record_["matches"] != 1 or record_.get("screenshots"):
            continue
        # Lo screenshot è stato fatto fra le due letture dei totali (con qualche minuto di margine dopo)
        first, last = _window(record_, early=timedelta(0))
        same = [match for match in free.values() if match.get("mode") == record_["mode"]
                and first <= _moment(match) <= last
                and any(match.get(f"p1_{field}") is not None for field in PLAYER_NUMBERS)]
        if len(same) == 1:
            match = same[0]
            del free[match["id"]]
            remaining.remove(record_)
            differences[match["id"]] = [
                (field, record_[field], match[f"p1_{field}"]) for field in PLAYER_NUMBERS
                if match.get(f"p1_{field}") is not None and match[f"p1_{field}"] != record_[field]]
    return remaining, {match_id: found for match_id, found in differences.items() if found}


def _was_played(record_):
    """A volte cresce solo il numero di partite, senza tempo, punteggio, kill, morti o assist (per esempio una partita
    lasciata durante il caricamento): non è una partita giocata."""
    return any(record_.get(field) for field in ("seconds", "score", "kills", "deaths", "assists"))


def _moment(match):
    return f"{match.get('date')}T{match.get('time')}"


def _window(record_, early=EARLY):
    """Fra quali momenti può essere stato fatto lo screenshot di una partita registrata, scritti come _moment."""
    return ((datetime.fromisoformat(record_["since"]) - early).isoformat(timespec="minutes"),
            (datetime.fromisoformat(record_["until"]) + LATE).isoformat(timespec="minutes"))


def complete_screenshots(storage, nickname):
    """Uno screenshot fatto con le armi non ha i numeri: i propri si prendono dalla partita registrata nello stesso
    periodo, se è una sola. Così poi la partita registrata riconosce il suo screenshot e non si conta due volte.
    Restituisce quante partite ha completato."""
    matches = storage.matches()
    free = without_screenshot(storage.other_matches(), matches, nickname)     # non quelle già abbinate
    windows = {record_["id"]: _window(record_) for record_ in free if record_["matches"] == 1}
    records = [record_ for record_ in free if record_["id"] in windows]
    used = set()
    completed = 0
    for match in matches:
        if match.get("p1_name") != nickname or any(match.get(f"p1_{field}") is not None for field in PLAYER_NUMBERS):
            continue
        same = [record_ for record_ in records if record_["id"] not in used and record_["mode"] == match.get("mode")
                and windows[record_["id"]][0] <= _moment(match) <= windows[record_["id"]][1]]
        if len(same) == 1:          # con più candidate non si sa quale sia
            used.add(same[0]["id"])
            storage.save_match({**match, **{f"p1_{field}": same[0][field] for field in PLAYER_NUMBERS}})
            completed += 1
    return completed


def _is_same(record_, match):
    if record_["matches"] != 1:
        return False
    return sum(match.get(f"p1_{field}") == record_[field] for field in ("kills", "deaths", "assists")) >= 2


def _subtract_screenshots(record_, free):
    """Toglie gli screenshot della stessa modalità fatti in quel periodo, senza usarli due volte."""
    first, last = _window(record_)
    nearby = sorted((match for match in free.values() if match.get("mode") == record_["mode"]
                     and first <= _moment(match) <= last), key=_moment)
    # Una riga presa dal foglio è già senza gli screenshot importati sull'altro PC: non vanno tolti di nuovo
    already = record_.get("screenshots") or 0
    for match in nearby[:already]:
        del free[match["id"]]
    left = {**record_, "screenshots": already}
    for match in nearby[already:]:
        values = _values(match)
        if record_["matches"] == 1:     # una sola: il punteggio è diverso, gli altri dati devono coincidere
            fits = all(values[field] == left[field] for field in ("kills", "deaths", "assists"))
        else:
            fits = all(values[field] <= left[field] for field in ("kills", "deaths", "assists", "score"))
        if left["matches"] and fits:
            del free[match["id"]]
            left.update({field: max(0, left[field] - value) for field, value in values.items()
                         if left.get(field) is not None})
            left["screenshots"] += 1
    return left


def _values(match):
    place = match.get("placement")
    return {
        "matches": 1,
        **{field: match.get(f"p1_{field}") or 0 for field in ("kills", "deaths", "assists", "score")},
        **{field: int(bool(place) and place <= limit) for field, limit in PLACING_LIMITS.items()},
        "wins": int(place == 1 or match.get("outcome") == VICTORY),     # nel multiplayer c'è solo il risultato
        "seconds": duration_seconds(match.get("duration")) or 0,
    }


def duration_seconds(duration):
    """"12:34" -> 754; None se la durata non è stata letta."""
    found = re.fullmatch(r"(\d+):(\d{2})", duration or "")
    return int(found[1]) * 60 + int(found[2]) if found else None


def mode_totals(baseline):
    """I totali di ogni modalità multiplayer, sommando le stagioni: {"Breakthrough": {"matches": 403, ...}}.
    Il tempo a volte manca in una stagione: per le medie al minuto ci sono kill e punteggio delle sole stagioni
    di cui si conosce il tempo ("timed_kills", "timed_score")."""
    totals = {}
    for key, counts in (baseline or {}).get("counts", {}).items():
        season, mode = key.split(" ", 1)
        if season.startswith("Season") and mode_label(mode) in MULTIPLAYER_MODES:
            mode_total = totals.setdefault(mode_label(mode), dict.fromkeys([*COUNTS, *TIMED], 0))
            for field in COUNTS:
                mode_total[field] += counts.get(field, 0)
            if counts.get("seconds"):
                for timed, field in TIMED.items():
                    mode_total[timed] += counts.get(field, 0)
    return {mode: total for mode, total in totals.items() if total["matches"]}
