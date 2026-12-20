"""I danni di ogni giocatore nelle singole partite, ricavati dalla crescita dei totali ufficiali.

Gli screenshot hanno solo i danni della squadra. L'API ha anche quelli di ogni account, ma solo come totali
per stagione e modalità: se fra due letture un giocatore ha fatto una sola partita, la crescita è il danno di
quella partita. Poi lo si abbina allo screenshot con lo stesso giocatore e la stessa modalità, fatto in quel
periodo, in cui almeno due fra kill, morti e assist sono uguali.

Si seguono l'utente e, se attivati nelle Impostazioni, i compagni abituali tranne quelli esclusi in Controlli: ogni
compagno costa una risposta in più a ogni lettura (circa 300 KB). Il numero EA di un compagno si
cerca dal suo nickname, che nel gioco è il nome dell'account EA: chi ha il profilo privato o un nome diverso
resta senza danni.

Quando manca un solo giocatore, i suoi danni sono quelli di squadra dello screenshot meno quelli degli altri.
"""
from collections import Counter
from datetime import datetime, timedelta

from .columns import MAX_PLAYERS, MULTIPLAYER_MODES, player_key, slots_used
from .official import MODES, NoAccount, OfficialError, find_user_id, season_stats
from .recorder import CONFIRMED_FIELDS, EARLY, LATE, growth, mode_label

FIELDS = {
    "played_match_total": "matches", "Dmg_Dealt_Total": "damage", "human_kills_total": "kills",
    "deaths_total": "deaths", "assists_gm_official": "assists",
}
# I danni ai veicoli: l'API non dà il campo finché il giocatore non ne ha fatti nella modalità, quindi manca vale 0.
# Dmg_Dealt_Total non li comprende: nella Season 5 coincide con i danni alla fanteria (Dmg_Dealt_human_Total).
OPTIONAL_FIELDS = {"Dmg_Dealt_To_Veh_Total": "vehicle_damage"}
DAMAGES = ("damage", "vehicle_damage")      # i dati che finiscono nella partita (OFFICIAL_PLAYER_FIELDS)
COMPARED = ("kills", "deaths", "assists")
FREQUENT_MATCHES = 5            # come i compagni abituali dell'interfaccia (FREQUENT_MATCHES in stats.js)
RETRY = timedelta(days=7)       # dopo quanto si cerca di nuovo un account non trovato


def players(config, storage, now=None):
    """{numero EA: nickname} dei giocatori da seguire: l'utente e i compagni abituali con un account trovato.

    Dei compagni solo quelli che l'utente non ha escluso in Controlli: chi non gioca più con lui non serve. Con i
    danni dei teammates spenti nelle Impostazioni nessuno, e non si cercano nemmeno gli account.
    """
    now = now or datetime.now()
    known = storage.accounts()
    followed = [name for name in regular_teammates(storage.matches(), config.nickname)
                if config.teammate_damage and known.get(name, {"tracked": True})["tracked"]]
    for name in followed:
        account = known.get(name)
        if account and (account["user_id"] or _recently(account["checked_at"], now)):
            continue
        try:
            find_account(storage, name, account["ea_id"] if account else "", now)
        except OfficialError:       # non trovato, oppure sito EA irraggiungibile: allora si riprova alla lettura dopo
            pass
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
        if not counts:      # nessun dato: resta la lettura precedente col suo orario, da cui si cercano gli screenshot
            continue
        if base:
            since = datetime.fromisoformat(base["taken_at"])
            for key, current in list(counts.items()):
                before = base["counts"].get(key, {})
                played = current["matches"] - before.get("matches", 0)
                # Una risposta incompleta non deve far ricomparire le partite vecchie: resta la lettura precedente,
                # completata con i dati che non aveva (quelle salvate prima dei danni ai veicoli)
                if played <= 0:
                    counts[key] = {**current, **before}
                elif played == 1 and before:
                    storage.save_damage_event(_event(user_id, name, key, before, current, since, now))
                    added += 1
            counts = {**base["counts"], **counts}
        storage.save_damage_baseline(user_id, {"taken_at": now.isoformat(timespec="seconds"), "counts": counts})
    return added


def _read(answer):
    """{"Season5 Quad": {"matches": 327, "damage": 813000, ...}}: le modalità che hanno gli screenshot, se complete."""
    counts, fields = {}, {**FIELDS, **OPTIONAL_FIELDS}
    confirmed = {name: field for field, name in CONFIRMED_FIELDS.items()}      # solo nelle battle royale
    for name, mode, season, value in season_stats(answer):
        label = mode_label(mode)
        field = fields.get(name) or (mode in MODES and confirmed.get(name))
        if field and (mode in MODES or label in MULTIPLAYER_MODES) and value is not None:
            counts.setdefault(f"{season} {label}", {})[field] = round(value)
    optional = {field: 0 for field in OPTIONAL_FIELDS.values()}
    return {key: {**optional, **values} for key, values in counts.items()
            if all(field in values for field in FIELDS.values())}


def _event(user_id, name, key, before, current, since, until):
    return {
        "id": f"{user_id} {key} {current['matches']}",
        "name": name,
        "mode": key.split(" ", 1)[1],
        "since": since.isoformat(timespec="minutes"),
        "until": until.isoformat(timespec="minutes"),
        **{field: growth(before, current, field) for field in ("damage", *COMPARED)},
        # Le letture salvate prima che si leggessero i danni ai veicoli non li hanno: allora non si sanno
        **{field: _growth(before, current, field) for field in OPTIONAL_FIELDS.values()},
        "match": None,      # la partita a cui è stato assegnato
    }


def _growth(before, current, field):
    if field not in before or field not in current or current[field] < before[field]:
        return None
    return current[field] - before[field]


def fill(storage):
    """Scrive i danni negli screenshot delle stesse partite. Restituisce quante partite ha completato."""
    matches = {match["id"]: match for match in storage.matches()}
    by_mode = {}        # modalità -> [(momento, partita)], calcolati una volta per tutti gli eventi
    for match in matches.values():
        try:
            moment = datetime.fromisoformat(f"{match.get('date')}T{match.get('time')}")
        except ValueError:      # manca la data o l'ora
            continue
        by_mode.setdefault(match.get("mode"), []).append((moment, match))
    changed = set()
    for event in storage.damage_events():
        if event["match"]:
            continue
        found = _find(event, by_mode.get(event["mode"], ()))
        if found:
            match, slot = found
            for field in DAMAGES:
                if event.get(field) is not None:     # gli eventi salvati prima non hanno i danni ai veicoli
                    match[player_key(slot, field)] = event[field]
            changed.add(match["id"])
            storage.save_damage_event({**event, "match": match["id"]})
    for match in matches.values():
        found = _by_subtraction(match)
        if found:
            match[player_key(found[0], "damage")] = found[1]
            changed.add(match["id"])
    for match_id in changed:
        storage.save_match(matches[match_id])
    return len(changed)


def _by_subtraction(match):
    """(posto, danni) dell'unico giocatore senza danni: il danno di squadra dello screenshot è la somma dei danni dei
    giocatori senza quelli ai veicoli, come Dmg_Dealt_Total (verificato il 20/12 su 15 partite, anche con danni ai
    veicoli). Solo con tutte le schede: in una squadra incompleta il totale può avere i danni di chi è uscito."""
    total, slots = match.get("squad_damage"), range(1, slots_used(match) + 1)
    if total is None or any(match.get(player_key(slot, "kills")) is None for slot in slots):
        return None
    missing = [slot for slot in slots if match.get(player_key(slot, "damage")) is None]
    if len(missing) != 1:
        return None
    rest = total - sum(match[player_key(slot, "damage")] for slot in slots if slot != missing[0])
    return (missing[0], rest) if rest >= 0 else None       # sotto zero: un totale letto male o ancora in crescita


def _find(event, timed):
    """(partita, posto del giocatore) dello screenshot più vicino all'evento, se ce n'è uno compatibile.
    timed: [(momento, partita)] della modalità dell'evento."""
    since, until = datetime.fromisoformat(event["since"]), datetime.fromisoformat(event["until"])
    candidates = []
    for moment, match in timed:
        if not since - EARLY <= moment <= until + LATE:
            continue
        for slot in range(1, MAX_PLAYERS + 1):
            if match.get(player_key(slot, "name")) == event["name"] and match.get(player_key(slot, "damage")) is None \
                    and sum(match.get(player_key(slot, field)) == event[field] for field in COMPARED) >= 2:
                candidates.append((abs(moment - until), match, slot))
    return min(candidates, key=lambda candidate: candidate[0])[1:] if candidates else None
