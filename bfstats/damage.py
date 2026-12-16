"""I danni di ogni giocatore nelle singole partite, ricavati dalla crescita dei totali ufficiali.

Gli screenshot hanno solo i danni della squadra. L'API ha anche quelli di ogni account, ma solo come totali
per stagione e modalità: se fra due letture un giocatore ha fatto una sola partita, la crescita è il danno di
quella partita. Poi lo si abbina allo screenshot con lo stesso giocatore e la stessa modalità, fatto in quel
periodo, in cui almeno due fra kill, morti e assist sono uguali.

Si seguono l'utente e i compagni abituali, tranne quelli esclusi in Controlli. Il numero EA di un compagno si
cerca dal suo nickname, che nel gioco è il nome dell'account EA: chi ha il profilo privato o un nome diverso
resta senza danni.
"""
from collections import Counter
from datetime import datetime, timedelta

from .columns import MAX_PLAYERS, MULTIPLAYER_MODES, player_key
from .official import MODES, NoAccount, OfficialError, find_user_id, season_stats
from .recorder import EARLY, LATE, mode_label

FIELDS = {
    "played_match_total": "matches", "Dmg_Dealt_Total": "damage", "human_kills_total": "kills",
    "deaths_total": "deaths", "assists_gm_official": "assists",
}
COMPARED = ("kills", "deaths", "assists")
FREQUENT_MATCHES = 5            # come i compagni abituali dell'interfaccia (FREQUENT_MATCHES in stats.js)
RETRY = timedelta(days=7)       # dopo quanto si cerca di nuovo un account non trovato


def players(config, storage, now=None):
    """{numero EA: nickname} dei giocatori da seguire: l'utente e i compagni abituali con un account trovato.

    Dei compagni solo quelli che l'utente non ha escluso in Controlli: chi non gioca più con lui non serve.
    """
    now = now or datetime.now()
    known = storage.accounts()
    followed = [name for name in regular_teammates(storage.matches(), config.nickname)
                if known.get(name, {"tracked": True})["tracked"]]
    for name in followed:
        account = known.get(name)
        if account and (account["user_id"] or _recently(account["checked_at"], now)):
            continue
        try:
            find_account(storage, name, account["ea_id"] if account else "", now)
        except NoAccount:
            pass
        except OfficialError:       # sito EA irraggiungibile: si riprova alla lettura dopo
            continue
    known = storage.accounts()
    found = {known[name]["user_id"]: name for name in followed if name in known and known[name]["user_id"]}
    return {**found, str(config.nucleus_id): config.nickname} if config.nucleus_id else found


def _recently(checked_at, now):
    """Se la ricerca dell'account è troppo recente per riprovarla. Vuoto: non è mai stato cercato."""
    return bool(checked_at) and now - datetime.fromisoformat(checked_at) < RETRY


def find_account(storage, name, ea_id="", now=None):
    """Cerca il numero EA di un compagno dal nome del suo account (vuoto: il nickname) e lo salva.

    Se l'account non c'è salva anche questo, così si riprova solo dopo un po', e solleva NoAccount.
    """
    checked_at = (now or datetime.now()).isoformat(timespec="seconds")
    try:
        user_id = find_user_id(ea_id or name)
    except NoAccount:
        storage.save_account(name, ea_id, "", checked_at)
        raise
    storage.save_account(name, ea_id, user_id, checked_at)
    return user_id


def regular_teammates(matches, nickname):
    """I compagni con almeno FREQUENT_MATCHES partite insieme all'utente."""
    count = Counter(match.get(player_key(slot, "name")) for match in matches if match.get("p1_name") == nickname
                    for slot in range(2, MAX_PLAYERS + 1))
    return sorted(name for name, matches in count.items() if name and name != nickname and matches >= FREQUENT_MATCHES)


def record(answers, players_, storage, now=None):
    """Salva i danni delle partite giocate dalla lettura precedente, se una sola nella modalità. Restituisce quante."""
    now = now or datetime.now()
    added = 0
    for user_id, name in players_.items():
        counts, base = _read(answers.get(user_id, {})), storage.damage_baseline(user_id)
        if base:
            since = datetime.fromisoformat(base["taken_at"])
            for key, current in list(counts.items()):
                before = base["counts"].get(key, {})
                played = current["matches"] - before.get("matches", 0)
                if played <= 0:     # una risposta incompleta non deve far ricomparire le partite vecchie
                    counts[key] = before
                elif played == 1 and before:
                    storage.save_damage_event(_event(user_id, name, key, before, current, since, now))
                    added += 1
            counts = {**base["counts"], **counts}
        storage.save_damage_baseline(user_id, {"taken_at": now.isoformat(timespec="seconds"), "counts": counts})
    return added


def _read(answer):
    """{"Season5 Quad": {"matches": 327, "damage": 813000, ...}}: le modalità che hanno gli screenshot, se complete."""
    counts = {}
    for name, mode, season, value in season_stats(answer):
        label = MODES.get(mode) or mode_label(mode)
        if name in FIELDS and (mode in MODES or label in MULTIPLAYER_MODES) and value is not None:
            counts.setdefault(f"{season} {label}", {})[FIELDS[name]] = round(value)
    return {key: values for key, values in counts.items() if len(values) == len(FIELDS)}


def _event(user_id, name, key, before, current, since, until):
    return {
        "id": f"{user_id} {key} {current['matches']}",
        "name": name,
        "mode": key.split(" ", 1)[1],
        "since": since.isoformat(timespec="minutes"),
        "until": until.isoformat(timespec="minutes"),
        **{field: current[field] - before[field] for field in ("damage", *COMPARED)},
        "match": None,      # la partita a cui è stato assegnato
    }


def fill(storage):
    """Scrive i danni negli screenshot delle stesse partite. Restituisce quante partite ha completato."""
    matches = {match["id"]: match for match in storage.matches()}
    changed = set()
    for event in storage.damage_events():
        if event["match"]:
            continue
        found = _find(event, matches.values())
        if found:
            match, key = found
            match[key] = event["damage"]
            changed.add(match["id"])
            storage.save_damage_event({**event, "match": match["id"]})
    for match_id in changed:
        storage.save_match(matches[match_id])
    return len(changed)


def _find(event, matches):
    """(partita, chiave dei danni) dello screenshot più vicino all'evento, se ce n'è uno compatibile."""
    first = (datetime.fromisoformat(event["since"]) - EARLY).isoformat(timespec="minutes")
    last = (datetime.fromisoformat(event["until"]) + LATE).isoformat(timespec="minutes")
    candidates = []
    for match in matches:
        moment = f"{match.get('date')}T{match.get('time')}"
        if match.get("mode") != event["mode"] or not first <= moment <= last:
            continue
        for slot in range(1, MAX_PLAYERS + 1):
            if match.get(player_key(slot, "name")) == event["name"] and match.get(player_key(slot, "damage")) is None \
                    and sum(match.get(player_key(slot, field)) == event[field] for field in COMPARED) >= 2:
                candidates.append((abs(_minutes(moment) - _minutes(event["until"])), match, player_key(slot, "damage")))
    return min(candidates, key=lambda candidate: candidate[0])[1:] if candidates else None


def _minutes(moment):
    return datetime.fromisoformat(moment).timestamp() / 60
