"""Archivio locale (SQLite)."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .config import DATA_DIR

DB_PATH = DATA_DIR / "bfstats.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS matches (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL,         -- la partita, in JSON (chiavi: columns.py)
    synced TEXT                 -- com'era all'ultima sincronizzazione col foglio
);
CREATE TABLE IF NOT EXISTS files (
    path TEXT PRIMARY KEY,
    stamp TEXT NOT NULL,        -- dimensione e data: se cambiano si rilegge
    match_id TEXT,
    error TEXT                  -- perché il file non è diventato una partita
);
CREATE TABLE IF NOT EXISTS renames (
    old TEXT PRIMARY KEY,       -- nickname letto
    new TEXT NOT NULL,          -- quello giusto: uguale se è stato confermato, vuoto se è da controllare
    changed_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS aliases (
    name TEXT PRIMARY KEY,      -- nickname nel gioco
    alias TEXT NOT NULL,        -- soprannome da mostrare: vuoto se è stato tolto
    changed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS other_matches (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL          -- partite ricavate dai totali ufficiali, in JSON (vedi recorder.py)
);
CREATE TABLE IF NOT EXISTS baseline (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    data TEXT NOT NULL          -- gli ultimi totali letti, di ogni modalità
);
CREATE TABLE IF NOT EXISTS snapshots (taken_at TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS accounts (
    name TEXT PRIMARY KEY,      -- nickname di un compagno
    ea_id TEXT NOT NULL,        -- il nome del suo account EA, se l'utente l'ha scritto perché è diverso
    user_id TEXT NOT NULL,      -- il suo numero EA: vuoto se non è stato trovato
    checked_at TEXT NOT NULL,   -- quando è stato cercato: vuoto se non ancora
    tracked INTEGER NOT NULL DEFAULT 1  -- 0: l'utente ha scelto di non leggere più i suoi totali ufficiali
);
CREATE TABLE IF NOT EXISTS damage_baseline (
    user_id TEXT PRIMARY KEY,
    data TEXT NOT NULL          -- gli ultimi totali letti del giocatore (vedi damage.py)
);
CREATE TABLE IF NOT EXISTS damage_events (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL          -- i danni di una partita, in JSON (vedi damage.py)
);
CREATE TABLE IF NOT EXISTS retakes (
    path TEXT PRIMARY KEY,      -- screenshot unito a una partita perché rifatto entro un minuto (duplicates.is_retake)
    match_id TEXT NOT NULL,     -- la partita a cui è stato unito
    new_id TEXT NOT NULL,       -- l'id della partita che diventa se lo si separa
    before TEXT NOT NULL,       -- la partita prima dell'unione, in JSON
    after TEXT NOT NULL,        -- la partita subito dopo: ciò che cambia poi sono correzioni
    reading TEXT NOT NULL,      -- la lettura dello screenshot, in JSON
    accepted INTEGER NOT NULL DEFAULT 0     -- 1: l'utente ha detto che l'unione è giusta
);
CREATE TABLE IF NOT EXISTS ranked_points (
    at TEXT PRIMARY KEY,        -- quando l'utente li ha letti nel gioco: AAAA-MM-GGTHH:MM
    points INTEGER,             -- gli RP; NULL se l'utente ha tolto la lettura
    changed_at TEXT NOT NULL
);
"""


class Storage:
    def __init__(self, path=DB_PATH):
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript(_SCHEMA)
            # Colonne aggiunte dopo: gli archivi creati prima non le hanno
            for table, column in (("renames", "changed_at TEXT NOT NULL DEFAULT ''"),
                                  ("accounts", "tracked INTEGER NOT NULL DEFAULT 1")):
                if column.split()[0] not in {row[1] for row in db.execute(f"PRAGMA table_info({table})")}:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
            _forget_removed_data(db)

    def _connect(self):
        return sqlite3.connect(self._path, timeout=10)

    def _query(self, sql, *values):
        with closing(self._connect()) as db:
            return db.execute(sql, values).fetchall()

    def _execute(self, sql, *values):
        with closing(self._connect()) as db, db:
            db.execute(sql, values)

    # Partite
    def matches(self):
        """Tutte le partite, dalla più vecchia alla più recente."""
        rows = [json.loads(data) for data, in self._query("SELECT data FROM matches")]
        return sorted(rows, key=lambda m: (m.get("date") or "", m.get("time") or ""))

    def match(self, match_id):
        rows = self._query("SELECT data FROM matches WHERE id = ?", match_id)
        return json.loads(rows[0][0]) if rows else None

    def save_match(self, match):
        self._execute(
            "INSERT INTO matches (id, data) VALUES (?, ?) "
            "ON CONFLICT (id) DO UPDATE SET data = excluded.data",
            match["id"], json.dumps(match, ensure_ascii=False))

    def merge_copy(self, copy_id, original):
        """Toglie la copia e salva l'originale, a cui passano anche i suoi screenshot."""
        with closing(self._connect()) as db, db:
            db.execute("UPDATE matches SET data = ? WHERE id = ?",
                       (json.dumps(original, ensure_ascii=False), original["id"]))
            db.execute("UPDATE files SET match_id = ? WHERE match_id = ?", (original["id"], copy_id))
            db.execute("UPDATE retakes SET match_id = ? WHERE match_id = ?", (original["id"], copy_id))
            db.execute("DELETE FROM matches WHERE id = ?", (copy_id,))

    def change_id(self, old, new):
        """La partita prende l'id con cui un altro PC l'ha già scritta nel foglio."""
        match = {**self.match(old), "id": new}
        with closing(self._connect()) as db, db:
            db.execute("UPDATE matches SET id = ?, data = ?, synced = NULL WHERE id = ?",
                       (new, json.dumps(match, ensure_ascii=False), old))
            db.execute("UPDATE files SET match_id = ? WHERE match_id = ?", (new, old))
            db.execute("UPDATE retakes SET match_id = ? WHERE match_id = ?", (new, old))

    # Screenshot rifatti entro un minuto e uniti alla partita del primo: l'utente può separarli
    def save_retake(self, path, match_id, new_id, before, after, reading):
        dump = lambda value: json.dumps(value, ensure_ascii=False)
        self._execute("INSERT OR REPLACE INTO retakes VALUES (?, ?, ?, ?, ?, ?, 0)",
                      path, match_id, new_id, dump(before), dump(after), dump(reading))

    def retakes(self):
        """Tutte, dalla prima unita: [{"path", "match_id", "new_id", "before", "after", "reading", "accepted"}]."""
        rows = self._query("SELECT path, match_id, new_id, before, after, reading, accepted FROM retakes ORDER BY rowid")
        return [{"path": path, "match_id": match_id, "new_id": new_id, "before": json.loads(before),
                 "after": json.loads(after), "reading": json.loads(reading), "accepted": bool(accepted)}
                for path, match_id, new_id, before, after, reading, accepted in rows]

    def accept_retake(self, path):
        self._execute("UPDATE retakes SET accepted = 1 WHERE path = ?", path)

    def split_retake(self, path, restored, separated):
        """La partita torna com'era prima dell'unione e lo screenshot diventa una partita sua."""
        with closing(self._connect()) as db, db:
            for match in (restored, separated):
                db.execute("INSERT INTO matches (id, data) VALUES (?, ?) ON CONFLICT (id) DO UPDATE SET data = excluded.data",
                           (match["id"], json.dumps(match, ensure_ascii=False)))
            db.execute("UPDATE files SET match_id = ? WHERE path = ?", (separated["id"], path))
            db.execute("DELETE FROM retakes WHERE path = ?", (path,))

    # Copia dell'ultima sincronizzazione
    def synced(self):
        rows = self._query("SELECT id, synced FROM matches WHERE synced IS NOT NULL")
        return {match_id: json.loads(data) for match_id, data in rows}

    def mark_synced(self, matches):
        with closing(self._connect()) as db, db:
            db.executemany(
                "UPDATE matches SET synced = ? WHERE id = ?",
                [(json.dumps(match, ensure_ascii=False), match["id"]) for match in matches])

    # File già esaminati
    def file_stamps(self):
        return dict(self._query("SELECT path, stamp FROM files"))

    def file_matches(self):
        """{percorso: id della partita} dei file diventati una partita."""
        return dict(self._query("SELECT path, match_id FROM files WHERE match_id IS NOT NULL"))

    def save_file(self, path, stamp, match_id=None, error=None):
        self._execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?)",
                      path, stamp, match_id, error)

    def rejected_files(self):
        rows = self._query("SELECT path, error FROM files WHERE error IS NOT NULL ORDER BY path")
        return [{"file": path, "error": error} for path, error in rows if Path(path).exists()]

    def match_path(self, match_id):
        rows = self._query("SELECT path FROM files WHERE match_id = ?", match_id)
        return next((Path(path) for path, in rows if Path(path).exists()), None)

    # Nickname controllati a mano
    def nicknames(self):
        rows = self._query("SELECT old, new, changed_at FROM renames ORDER BY rowid DESC")
        return [{"id": old, "correct": new, "changed_at": changed_at} for old, new, changed_at in rows]

    def renames(self):
        """{nick letto: nick giusto}, dal più recente. Se sono uguali il nick è confermato."""
        return {entry["id"]: entry["correct"] for entry in self.nicknames() if entry["correct"]}

    def save_nickname(self, read_as, correct, changed_at=None):
        self._execute("INSERT OR REPLACE INTO renames VALUES (?, ?, ?)",
                      read_as, correct, changed_at or _now())

    def save_rename(self, old, new):
        """Corregge il nick e conferma quello nuovo."""
        self._execute("UPDATE renames SET new = ?, changed_at = ? WHERE new = ?", new, _now(), old)
        self.save_nickname(old, new)
        self.save_nickname(new, new)

    # Soprannomi: cambiano solo ciò che si vede, le partite tengono il nickname del gioco
    def alias_entries(self):
        rows = self._query("SELECT name, alias, changed_at FROM aliases ORDER BY name")
        return [{"id": name, "alias": alias, "changed_at": changed_at} for name, alias, changed_at in rows]

    def aliases(self):
        """{nickname: soprannome}"""
        return {entry["id"]: entry["alias"] for entry in self.alias_entries() if entry["alias"]}

    def save_alias(self, name, alias, changed_at=None):
        self._execute("INSERT OR REPLACE INTO aliases VALUES (?, ?, ?)", name, alias, changed_at or _now())

    # RP delle ranked letti nel gioco: come per i soprannomi, una lettura tolta resta senza valore
    def ranked_point_entries(self):
        rows = self._query("SELECT at, points, changed_at FROM ranked_points ORDER BY at")
        return [{"id": at, "points": points, "changed_at": changed_at} for at, points, changed_at in rows]

    def ranked_points(self):
        """[{"at", "points"}], dalla più vecchia."""
        return [{"at": entry["id"], "points": entry["points"]}
                for entry in self.ranked_point_entries() if entry["points"] is not None]

    def save_ranked_points(self, at, points, changed_at=None):
        self._execute("INSERT OR REPLACE INTO ranked_points VALUES (?, ?, ?)", at, points, changed_at or _now())

    # Fotografie dei totali ufficiali
    def snapshots(self):
        rows = self._query("SELECT taken_at, data FROM snapshots ORDER BY taken_at")
        return [{"taken_at": taken_at, "totals": json.loads(data)} for taken_at, data in rows]

    def save_snapshot(self, taken_at, totals):
        self._execute("INSERT OR REPLACE INTO snapshots VALUES (?, ?)", taken_at, json.dumps(totals))

    def delete_snapshot(self, taken_at):
        self._execute("DELETE FROM snapshots WHERE taken_at = ?", taken_at)

    # Partite ricavate dai totali ufficiali
    def other_matches(self):
        """Tutte, dalla più vecchia. Alcune hanno anche lo screenshot: vedi recorder.without_screenshot."""
        rows = [json.loads(data) for data, in self._query("SELECT data FROM other_matches")]
        return sorted(rows, key=lambda row: row["until"])

    def save_other_match(self, row):
        self._execute("INSERT OR REPLACE INTO other_matches VALUES (?, ?)",
                      row["id"], json.dumps(row, ensure_ascii=False))

    def baseline(self):
        rows = self._query("SELECT data FROM baseline")
        return json.loads(rows[0][0]) if rows else None

    def save_baseline(self, baseline):
        self._execute("INSERT OR REPLACE INTO baseline VALUES (1, ?)", json.dumps(baseline))

    # Danni dei singoli giocatori
    def accounts(self):
        """{nickname: {"ea_id", "user_id", "checked_at", "tracked"}}"""
        rows = self._query("SELECT name, ea_id, user_id, checked_at, tracked FROM accounts")
        return {name: {"ea_id": ea_id, "user_id": user_id, "checked_at": checked_at, "tracked": bool(tracked)}
                for name, ea_id, user_id, checked_at, tracked in rows}

    def save_account(self, name, ea_id, user_id, checked_at):
        """L'esito di una ricerca: la scelta di seguirlo resta com'era."""
        self._execute("INSERT INTO accounts (name, ea_id, user_id, checked_at) VALUES (?, ?, ?, ?) "
                      "ON CONFLICT (name) DO UPDATE SET ea_id = excluded.ea_id, user_id = excluded.user_id, "
                      "checked_at = excluded.checked_at", name, ea_id, user_id, checked_at)

    def set_tracked(self, name, tracked):
        self._execute("INSERT INTO accounts VALUES (?, '', '', '', ?) "
                      "ON CONFLICT (name) DO UPDATE SET tracked = excluded.tracked", name, int(tracked))

    def damage_baseline(self, user_id):
        rows = self._query("SELECT data FROM damage_baseline WHERE user_id = ?", user_id)
        return json.loads(rows[0][0]) if rows else None

    def save_damage_baseline(self, user_id, baseline):
        self._execute("INSERT OR REPLACE INTO damage_baseline VALUES (?, ?)", user_id, json.dumps(baseline))

    def damage_events(self):
        rows = [json.loads(data) for data, in self._query("SELECT data FROM damage_events")]
        return sorted(rows, key=lambda row: row["until"])

    def save_damage_event(self, event):
        self._execute("INSERT OR REPLACE INTO damage_events VALUES (?, ?)",
                      event["id"], json.dumps(event, ensure_ascii=False))


def _now():
    return datetime.now().isoformat(timespec="seconds")


# Dati tolti dal programma (chiesto dall'utente il 22/12/2026): i danni ai veicoli dei giocatori
REMOVED_SUFFIX = "vehicle_damage"


def _forget_removed_data(db):
    """Toglie dalle partite e dai danni salvati i dati che il programma non usa più."""
    with db:
        for table in ("matches", "damage_events"):
            rows = db.execute(f"SELECT id, data FROM {table} WHERE data LIKE ?", (f"%{REMOVED_SUFFIX}%",)).fetchall()
            for row_id, data in rows:
                kept = {key: value for key, value in json.loads(data).items() if not key.endswith(REMOVED_SUFFIX)}
                db.execute(f"UPDATE {table} SET data = ? WHERE id = ?", (json.dumps(kept, ensure_ascii=False), row_id))
