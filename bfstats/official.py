"""Totali ufficiali del giocatore, dall'API (non ufficiale) di gametools.network.

L'API fornisce solo totali per stagione e modalità, non le singole partite.
Salvando una fotografia a ogni aggiornamento si può però confrontare quanto
sono cresciuti i totali con gli screenshot importati nello stesso periodo.
"""
import json
import urllib.request
from datetime import datetime, timedelta

URL = "https://api.gametools.network/bf6/multiple/?raw=true"
# Il servizio rifiuta i programmi che non si presentano con un nome
HEADERS = {"Content-Type": "application/json", "User-Agent": "BattlefieldStats/1.0"}
TIMEOUT = 60
MIN_INTERVAL = timedelta(minutes=5)

MODES = {"GraniteSquad0": "Quad", "GraniteDuo0": "Duo"}
# Qui la fonte conta meno partite del vero (es. più top 3 che partite giocate)
UNRELIABLE_SEASONS = {"Season1", "Season2"}
FIELDS = {
    "played_match_total": "matches",
    "won_match_total": "wins",
    "top3_br_total": "top3",                # dalla stagione 2
    "human_kills_total": "kills",
    "deaths_total": "deaths",
    "assists_gm_official": "assists",       # dalla stagione 3
    "score_total": "score",
}


class OfficialError(Exception):
    pass


def update_snapshot(config, storage):
    """Salva i totali attuali, al massimo una volta ogni pochi minuti."""
    if not (config.persona_id and config.nucleus_id):
        return
    snapshots = storage.snapshots()
    now = datetime.now()
    if snapshots and now - datetime.fromisoformat(snapshots[-1]["taken_at"]) < MIN_INTERVAL:
        return
    totals = parse_totals(_fetch(config.persona_id, config.nucleus_id))
    if not totals:
        raise OfficialError("Nessun dato REDSEC ricevuto: controlla gli ID nelle impostazioni")
    storage.save_snapshot(now.isoformat(timespec="seconds"), totals)


def _fetch(persona_id, nucleus_id):
    try:
        body = [{"player_id": int(persona_id), "user_id": int(nucleus_id), "platform": "pc"}]
        request = urllib.request.Request(
            URL, data=json.dumps(body).encode(), headers=HEADERS)
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read())
    except (OSError, ValueError) as error:
        raise OfficialError(f"Statistiche ufficiali non disponibili: {error}") from error


def parse_totals(answer):
    """{"Season5": {"Quad": {"matches": 327, ...}, "Duo": {...}}, ...}"""
    totals = {}
    for player in answer.get("playerStats", []):
        for category in player["categories"]:
            for stat in category["catFields"]:
                name = FIELDS.get(stat["name"])
                scope = {f["name"]: f.get("value") for f in stat.get("fields", [])}
                if not name or scope.keys() != {"GameMode", "Season"}:
                    continue
                if scope["GameMode"] in MODES and scope["Season"] not in UNRELIABLE_SEASONS:
                    season = totals.setdefault(scope["Season"], {})
                    season.setdefault(MODES[scope["GameMode"]], {})[name] = stat["value"]
    return totals


def compare(snapshots, matches):
    """Partite ufficiali e screenshot nel periodo coperto dalle fotografie.

    Restituisce {"since", "until", "modes": {"Quad": {"official", "screenshots"}}}.
    """
    if len(snapshots) < 2:
        return None
    first, last = snapshots[0], snapshots[-1]
    modes = {}
    for mode in MODES.values():
        official = _all_seasons(last, mode) - _all_seasons(first, mode)
        imported = sum(
            1 for match in matches
            if match.get("mode") == mode
            and first["taken_at"][:16] <= f"{match['date']}T{match['time']}" <= last["taken_at"][:16]
        )
        modes[mode] = {"official": official, "screenshots": imported}
    return {"since": first["taken_at"], "until": last["taken_at"], "modes": modes}


def _all_seasons(snapshot, mode):
    return sum(season.get(mode, {}).get("matches", 0) for season in snapshot["totals"].values())
