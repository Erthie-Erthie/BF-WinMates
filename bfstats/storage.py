"""Archivio locale (SQLite)."""
import json
import sqlite3
from contextlib import closing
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
CREATE TABLE IF NOT EXISTS renames (old TEXT PRIMARY KEY, new TEXT NOT NULL);     -- nick corretti a mano
CREATE TABLE IF NOT EXISTS snapshots (taken_at TEXT PRIMARY KEY, data TEXT NOT NULL);
"""


class Storage:
    def __init__(self, path=DB_PATH):
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript(_SCHEMA)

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
            db.execute("DELETE FROM matches WHERE id = ?", (copy_id,))

    def change_id(self, old, new):
        """La partita prende l'id con cui un altro PC l'ha già scritta nel foglio."""
        match = {**self.match(old), "id": new}
        with closing(self._connect()) as db, db:
            db.execute("UPDATE matches SET id = ?, data = ?, synced = NULL WHERE id = ?",
                       (new, json.dumps(match, ensure_ascii=False), old))
            db.execute("UPDATE files SET match_id = ? WHERE match_id = ?", (new, old))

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

    def save_file(self, path, stamp, match_id=None, error=None):
        self._execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?)",
                      path, stamp, match_id, error)

    def rejected_files(self):
        rows = self._query("SELECT path, error FROM files WHERE error IS NOT NULL ORDER BY path")
        return [{"file": path, "error": error} for path, error in rows]

    def match_path(self, match_id):
        rows = self._query("SELECT path FROM files WHERE match_id = ?", match_id)
        return next((Path(path) for path, in rows if Path(path).exists()), None)

    # Nickname corretti a mano
    def renames(self):
        """{nick letto: nick corretto}, dalla correzione più recente."""
        return dict(self._query("SELECT old, new FROM renames ORDER BY rowid DESC"))

    def save_rename(self, old, new):
        with closing(self._connect()) as db, db:
            db.execute("UPDATE renames SET new = ? WHERE new = ?", (new, old))
            db.execute("INSERT OR REPLACE INTO renames VALUES (?, ?)", (old, new))
            db.execute("DELETE FROM renames WHERE old = new")       # correzione annullata

    # Fotografie dei totali ufficiali
    def snapshots(self):
        rows = self._query("SELECT taken_at, data FROM snapshots ORDER BY taken_at")
        return [{"taken_at": taken_at, "totals": json.loads(data)} for taken_at, data in rows]

    def save_snapshot(self, taken_at, totals):
        self._execute("INSERT OR REPLACE INTO snapshots VALUES (?, ?)", taken_at, json.dumps(totals))
