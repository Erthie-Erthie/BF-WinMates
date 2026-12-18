"""Nel foglio, oltre alle partite con screenshot: nickname controllati, soprannomi, RP delle ranked letti nel
gioco, storico dei totali ufficiali e partite senza screenshot.

Servono a non rifare il lavoro su un altro PC. Le righe che qui mancano vengono prese dal foglio.
"""
from .columns import Column
from .names import rename
from .official import FIELDS
from .recorder import COUNTS, PLACINGS, without_screenshot
from .sheet_client import Table

NICKNAMES = Table("Nickname", [
    Column("id", "Letto come", "text"),
    Column("correct", "Nickname giusto", "text"),
    Column("status", "Stato", "text"),
    Column("changed_at", "Modificato il", "text"),
])

# La pagina per gli amici riconosce questa tabella dall'intestazione "Soprannome" (docs/js/data.js)
ALIASES = Table("Soprannomi", [
    Column("id", "Nickname", "text"),
    Column("alias", "Soprannome", "text"),
    Column("changed_at", "Modificato il", "text"),
])

# Gli RP delle ranked letti nel gioco. La pagina per gli amici riconosce la tabella da "Letti il" (docs/js/data.js)
RANKED_POINTS = Table("RP ranked", [
    Column("id", "Letti il", "text"),
    Column("points", "RP", "number"),
    Column("changed_at", "Modificato il", "text"),
])

# Le impostazioni che valgono anche per la pagina per gli amici, che riconosce la tabella da "Impostazione"
# (docs/js/data.js). Le decide il programma: una modifica fatta nel foglio viene riscritta.
SETTINGS = Table("Impostazioni", [
    Column("id", "Impostazione", "text"),
    Column("value", "Valore", "text"),
])
TEAMMATE_DAMAGE = "Danni dei teammates"

_TOTAL_LABELS = {
    "matches": "Partite", "wins": "Vittorie", "top3": "Top 3", "kills": "Kill",
    "deaths": "Morti", "assists": "Assist", "score": "Punteggio",
}
OFFICIAL = Table("Totali ufficiali", [
    Column("id", "ID", "text"),
    Column("taken_at", "Rilevato il", "text"),
    Column("season", "Stagione", "text"),
    Column("mode", "Modalità", "text"),
    *(Column(key, _TOTAL_LABELS[key], "number") for key in FIELDS.values()),
], hide_id=True)

# La pagina per gli amici legge queste colonne in base alla posizione: vedi OTHER_KEYS in docs/js/data.js
OTHER_MATCHES = Table("Altre partite", [
    Column("id", "Riferimento", "text"),
    Column("date", "Data", "text"),
    Column("time", "Ora", "text"),
    Column("mode", "Modalità", "text"),
    Column("since", "Giocate dopo", "text"),
    Column("until", "Giocate prima", "text"),
    Column("matches", "Partite", "number"),
    Column("wins", "Vittorie", "number"),
    Column("top2", "Top 2", "number"),
    Column("top3", "Top 3", "number"),
    Column("top5", "Top 5", "number"),
    Column("top10", "Top 10", "number"),
    Column("kills", "Kill", "number"),
    Column("deaths", "Morti", "number"),
    Column("assists", "Assist", "number"),
    Column("score", "Punteggio", "number"),
    Column("screenshots", "Già tolte perché con screenshot", "number"),
    Column("seconds", "Secondi giocati", "number"),
], hide_id=True)


def sync_nicknames(client, storage, remote):
    """Per ogni nick vale la modifica più recente, fatta qui o su un altro PC."""
    local = {entry["id"]: entry for entry in storage.nicknames()}
    for read_as, row in remote.items():
        if read_as in local and row["changed_at"] <= local[read_as]["changed_at"]:
            continue
        storage.save_nickname(read_as, row["correct"], row["changed_at"])
        if row["correct"] not in ("", read_as):
            for match in storage.matches():
                if rename(match, read_as, row["correct"]):
                    storage.save_match(match)
    rows = [{**entry, "status": _status(entry)} for entry in storage.nicknames()]
    client.write_changes(NICKNAMES, rows, remote)


def _status(entry):
    if not entry["correct"]:
        return "Da controllare"
    return "Confermato" if entry["correct"] == entry["id"] else "Corretto"


def sync_aliases(client, storage, remote):
    """Come per i nickname, vale la modifica più recente."""
    local = {entry["id"]: entry["changed_at"] for entry in storage.alias_entries()}
    for name, row in remote.items():
        if row["changed_at"] > local.get(name, ""):
            storage.save_alias(name, row["alias"], row["changed_at"])
    client.write_changes(ALIASES, storage.alias_entries(), remote)


def sync_ranked_points(client, storage, remote):
    """Come per i soprannomi, vale la modifica più recente; una lettura tolta resta con il valore vuoto."""
    local = {entry["id"]: entry["changed_at"] for entry in storage.ranked_point_entries()}
    for at, row in remote.items():
        if row["changed_at"] > local.get(at, ""):
            points = row["points"]
            storage.save_ranked_points(at, int(points) if points.isdigit() else None, row["changed_at"])
    client.write_changes(RANKED_POINTS, storage.ranked_point_entries(), remote)


def sync_settings(client, teammate_damage, remote):
    """Scrive le impostazioni di questo PC: con i danni dei teammates spenti, la pagina per gli amici li nasconde."""
    rows = [{"id": TEAMMATE_DAMAGE, "value": "Sì" if teammate_damage else "No"}]
    client.write_changes(SETTINGS, rows, remote)


def sync_official(client, storage, remote):
    """Una riga al giorno per stagione e modalità: l'ultima lettura di quel giorno."""
    local_days = {snapshot["taken_at"][:10] for snapshot in storage.snapshots()}
    missing = {}
    for row in remote.values():
        if row["taken_at"][:10] not in local_days:
            season = missing.setdefault(row["taken_at"], {}).setdefault(row["season"], {})
            season[row["mode"]] = {key: int(row[key]) for key in FIELDS.values() if row[key].isdigit()}
    for taken_at, totals in missing.items():
        storage.save_snapshot(taken_at, totals)

    rows = {}
    for snapshot in storage.snapshots():        # in ordine di tempo: resta l'ultima del giorno
        for season, modes in snapshot["totals"].items():
            for mode, totals in modes.items():
                row_id = f"{snapshot['taken_at'][:10]} {season} {mode}"
                rows[row_id] = {
                    "id": row_id, "taken_at": snapshot["taken_at"], "season": season, "mode": mode,
                    **{key: round(value) for key, value in totals.items()},
                }
    client.write_changes(OFFICIAL, rows.values(), remote)


def sync_other_matches(client, storage, nickname, remote):
    """Nel foglio ci sono solo quelle senza screenshot: quando lo screenshot arriva, la riga si toglie."""
    known = {row["id"] for row in storage.other_matches()}
    for row_id, row in remote.items():
        if row_id not in known:
            storage.save_other_match(_parse_other_match(row))
    rows = without_screenshot(storage.other_matches(), storage.matches(), nickname)
    client.write_changes(OTHER_MATCHES, rows, remote, remote.keys() - {row["id"] for row in rows})


def _parse_other_match(row):
    values = {column.key: row.get(column.key, "") for column in OTHER_MATCHES.columns}
    for key in (*COUNTS, *PLACINGS, "screenshots"):       # fuori dalle battle royale i piazzamenti sono vuoti
        missing = None if key in PLACINGS or key == "seconds" else 0    # il tempo manca nelle righe più vecchie
        values[key] = int(values[key]) if values[key].isdigit() else missing
    values["date"] = values["date"] or None
    return values
