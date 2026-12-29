"""Totali ufficiali del giocatore, dall'API (non ufficiale) di gametools.network.

L'API fornisce solo totali per stagione e modalità, non le singole partite.
Salvando una fotografia a ogni aggiornamento si può però confrontare quanto
sono cresciuti i totali con gli screenshot importati nello stesso periodo.
"""
import gzip
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from .config import USER_AGENT

URL = "https://api.gametools.network/bf6/multiple/?raw=true"
PROFILE_URL = "https://www.ea.com/games/battlefield/battlefield-6/player-stats/"
HEADERS = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
COMPRESSED = {**HEADERS, "Accept-Encoding": "gzip"}     # 0,3 MB invece di 5
TIMEOUT = 60
MIN_INTERVAL = timedelta(minutes=4)

MODES = {"GraniteSquad0": "Quad", "GraniteDuo0": "Duo", "GraniteRapidTrio0": "Trio"}     # quelle con lo screenshot
# Qui la fonte conta meno partite del vero (es. più top 3 che partite giocate)
UNRELIABLE_SEASONS = {"Season1", "Season2"}
# Come la fonte chiama ogni totale: l'unico posto in cui stanno questi nomi (li usano anche recorder.py e damage.py)
NAMES = {
    "matches": "played_match_total",
    "wins": "won_match_total",
    "kills": "human_kills_total",
    "deaths": "deaths_total",
    "assists": "assists_gm_official",       # dalla stagione 3
    "score": "score_total",
    "seconds": "tp_level",                  # tempo giocato, c'è in ogni stagione (tp_gm_all solo dalla terza)
    # Solo nelle battle royale: ogni piazzamento comprende i precedenti (chi vince è anche fra i primi 10)
    "top2": "toptwo_gm_all",
    "top3": "top3_br_total",                # dalla stagione 2
    "top5": "topfive_gm_all",
    "top10": "topten_gm_all",
    # Nelle battle royale kill e assist comprendono anche i nemici abbattuti e poi rianimati: la schermata di fine
    # partita conta solo quelli confermati (Quad Season 5: 3536 kill confermate su 3965)
    "confirmed_kills": "killconfirm_human_y_total",
    "confirmed_assists": "assistconfirm_human_y_total",
    "damage": "Dmg_Dealt_Total",    # senza i danni ai veicoli: nella Season 5 coincide con Dmg_Dealt_human_Total
}


def named(*fields):
    """{campo: nome nella fonte} per questi campi, nell'ordine dato."""
    return {field: NAMES[field] for field in fields}


FIELDS = {name: field for field, name in named("matches", "wins", "top3", "kills", "deaths", "assists", "score").items()}


class OfficialError(ValueError):
    pass


class NoAccount(OfficialError):
    """L'account non esiste o non mostra il numero: inutile riprovare subito."""


def find_user_id(ea_id):
    """Il numero utente EA dal nome dell'account: è nei dati della sua pagina su ea.com."""
    ea_id = ea_id.strip()
    if not ea_id:
        raise OfficialError("Scrivi il nome del tuo account EA")
    request = urllib.request.Request(PROFILE_URL + urllib.parse.quote(ea_id, safe=""), headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            page = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise NoAccount(f"Nessun giocatore di Battlefield 6 con account EA {ea_id}") from error
        raise OfficialError(f"Il sito EA non risponde: {error}") from error
    except OSError as error:
        raise OfficialError(f"Il sito EA non risponde: {error}") from error
    found = re.search(r'"playerStatsSummary":\{[^{}]*?"userId":"(\d+)"', page)
    if not found and '"MISSING_STATS"' in page:
        raise NoAccount(f"L'account EA {ea_id} esiste ma non ha statistiche di Battlefield 6: "
                        "potrebbe essere di un'altra persona, oppure il profilo è privato")
    if not found:
        raise NoAccount("La pagina EA non mostra il numero: il profilo potrebbe essere privato")
    return found[1]


def update_snapshot(config, storage, others=()):
    """Salva i totali attuali, al massimo una volta ogni pochi minuti.

    others: numeri EA di altri giocatori, letti nella stessa richiesta.
    Restituisce le risposte di tutti, {numero EA: risposta}, oppure None se è troppo presto per chiederle.
    """
    if not config.nucleus_id:
        return None
    snapshots = storage.snapshots()
    now = datetime.now()
    if snapshots and now - datetime.fromisoformat(snapshots[-1]["taken_at"]) < MIN_INTERVAL:
        return None
    answers = by_player(_fetch([config.nucleus_id, *others]))
    answer = answers.get(str(config.nucleus_id), {})
    if not any(season_stats(answer)):
        raise OfficialError("Nessun dato ricevuto: controlla il numero utente EA nelle impostazioni")
    totals, taken_at = parse_totals(answer), now.isoformat(timespec="seconds")
    last = snapshots[-1] if len(snapshots) > 1 else None        # la prima resta: da lì parte il confronto
    if last and last["totals"] == totals and last["taken_at"][:10] == taken_at[:10]:
        storage.delete_snapshot(last["taken_at"])       # niente di nuovo: basta l'ultima lettura
    if totals:
        storage.save_snapshot(taken_at, totals)
    return answers


def _fetch(user_ids):
    try:
        # player_id è obbligatorio ma ignorato, e "pc" dà gli stessi dati di "steam"
        body = [{"player_id": 0, "user_id": int(user_id), "platform": "pc"} for user_id in user_ids]
        request = urllib.request.Request(
            URL, data=json.dumps(body).encode(), headers=COMPRESSED)
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            content = response.read()
        return json.loads(gzip.decompress(content) if content.startswith(b"\x1f\x8b") else content)
    except (OSError, ValueError) as error:
        raise OfficialError(f"Statistiche ufficiali non disponibili: {error}") from error


def by_player(answer):
    """{numero EA: risposta con i soli dati di quel giocatore}. I giocatori arrivano in un ordine qualsiasi."""
    return {str(player["player"]["nucleusId"]): {"playerStats": [player]} for player in answer.get("playerStats", [])}


def season_stats(answer):
    """I totali per stagione e modalità: (nome, modalità, stagione, valore)."""
    for player in answer.get("playerStats", []):
        for category in player["categories"]:
            for stat in category.get("catFields", []):     # assente se il numero è sbagliato
                scope = {f["name"]: f.get("value") for f in stat.get("fields", [])}
                if scope.keys() == {"GameMode", "Season"}:
                    yield stat["name"], scope["GameMode"], scope["Season"], stat.get("value")


def parse_totals(answer):
    """Solo le modalità di MODES: {"Season5": {"Quad": {"matches": 327, ...}, "Duo": {...}}, ...}"""
    totals = {}
    for name, mode, season, value in season_stats(answer):
        if name in FIELDS and mode in MODES and season not in UNRELIABLE_SEASONS and value is not None:
            totals.setdefault(season, {}).setdefault(MODES[mode], {})[FIELDS[name]] = value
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
