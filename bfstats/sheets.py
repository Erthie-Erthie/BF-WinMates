"""Sincronizzazione con il foglio Google.

Il foglio è raggiunto tramite un piccolo script (google/Code.gs) che l'utente
incolla nel foglio stesso: nessuna libreria Google e nessuna chiave da gestire.
"""
import hashlib
import json
import urllib.request

from .checks import find_issues, summary
from .columns import COLUMNS, EDITABLE, parse_value
from .config import PROJECT_DIR
from .duplicates import fill_missing, find_same, merge_duplicates

SCRIPT_PATH = PROJECT_DIR / "google" / "Code.gs"
TIMEOUT = 60


def script_version():
    """Ricavata dal contenuto: cambia da sola ogni volta che cambia Code.gs."""
    return hashlib.sha1(SCRIPT_PATH.read_text(encoding="utf-8").encode()).hexdigest()[:8]


def script_for(token):
    """Lo script da incollare nel foglio."""
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    return source.replace("__TOKEN__", token).replace("__VERSION__", script_version())


class SheetError(Exception):
    pass


class SheetClient:
    def __init__(self, url, token):
        self._url, self._token = url, token
        self.outdated = False       # si scopre dalla prima risposta dello script

    def read(self):
        """Righe del foglio come testo: {id: {chiave: testo}}."""
        values = self._call(action="read")["rows"]
        if not values:
            return {}
        keys = values[0]
        rows = [dict(zip(keys, row)) for row in values[2:]]     # 0 chiavi, 1 intestazioni
        return {row["id"]: row for row in rows if row.get("id")}

    def write(self, matches, copies):
        """Scrive le partite e toglie le righe delle copie (gli id)."""
        self._call(
            action="write",
            columns=[{"key": c.key, "label": c.label, "kind": c.kind} for c in COLUMNS],
            rows=[[_cell(match.get(c.key)) for c in COLUMNS] for match in matches],
            deleted=sorted(copies),
        )

    def _call(self, **payload):
        body = json.dumps({"token": self._token, **payload}).encode()
        request = urllib.request.Request(
            self._url, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                answer = json.loads(response.read())
        except ValueError as error:
            raise SheetError("Risposta non valida dal foglio Google: controlla l'indirizzo "
                             "dello script e che l'accesso sia impostato su Chiunque") from error
        except OSError as error:
            raise SheetError(f"Foglio Google non raggiungibile: {error}") from error
        self.outdated = answer.get("version") != script_version()
        if "error" in answer:
            raise SheetError(f"Errore dal foglio Google: {answer['error']}")
        return answer


def synchronize(client, storage, nickname, restore=False):
    """Riporta qui le correzioni fatte nel foglio, poi aggiorna il foglio.

    Con restore aggiunge anche le partite che sono solo nel foglio. Restituisce quante.
    """
    remote = client.read()
    _link_same_matches(remote, storage)
    copies = _absorb_copies(remote, storage)
    for match_id in copies:
        del remote[match_id]
    restored = _restore_missing(remote, storage) if restore else set()
    base = storage.synced()
    for match in storage.matches():
        row = remote.get(match["id"])
        if row is None:
            continue
        if match["id"] in base:
            merged = merge(match, base[match["id"]], row)
        else:       # riga scritta da un altro PC: può contenere correzioni che qui mancano
            merged = merge(match, match, {key: text for key, text in row.items() if text != ""})
        if merged != match:
            storage.save_match(merged)

    merged_ids = merge_duplicates(storage)      # una correzione o il ripristino può rivelarne altre
    copies |= merged_ids & remote.keys()

    matches = with_check(storage.matches(), nickname)
    changed = [m for m in matches if m["id"] not in remote or _differs(m, remote[m["id"]])]
    if changed or copies:
        client.write(changed, copies)
    storage.mark_synced(matches)
    return len(restored - merged_ids)


def _link_same_matches(remote, storage):
    """Se il foglio ha già una partita con un altro id, si usa quello invece di ripeterla."""
    local_ids = {match["id"] for match in storage.matches()}
    others = [merge({"id": key}, {}, row) for key, row in remote.items()
              if key not in local_ids]
    for match in storage.matches():
        same = find_same(match, others) if match["id"] not in remote else None
        if same:
            storage.change_id(match["id"], same["id"])
            others.remove(same)


def _absorb_copies(remote, storage):
    """Righe del foglio che ripetono una partita già salvata qui con un altro id.

    Restituisce i loro id, dopo averne preso i dati che qui mancano.
    """
    matches = storage.matches()
    local_ids = {match["id"] for match in matches}
    copies = set()
    for match_id, row in remote.items():
        copy = merge({"id": match_id}, {}, row) if match_id not in local_ids else None
        original = find_same(copy, matches) if copy else None
        if original:
            fill_missing(original, copy)
            storage.save_match(original)
            copies.add(match_id)
    return copies


def _restore_missing(remote, storage):
    """Ricrea le partite presenti solo nel foglio. Restituisce i loro id."""
    known = {match["id"] for match in storage.matches()}
    missing = [row for match_id, row in remote.items() if match_id not in known]
    for row in missing:
        storage.save_match(merge({"id": row["id"], "file": row.get("file")}, {}, row))
    return {row["id"] for row in missing}


def merge(local, base, remote):
    """Vince chi ha modificato il valore; se l'hanno fatto entrambi, vince il programma."""
    merged = dict(local)
    for column in EDITABLE:
        key = column.key
        if key not in remote or local.get(key) != base.get(key):
            continue
        try:
            merged[key] = parse_value(key, remote[key])
        except ValueError:
            pass        # testo in una colonna numerica: si tiene il valore valido
    return merged


def with_check(matches, nickname):
    """Partite con la colonna "Verifica" calcolata."""
    issues = find_issues(matches, nickname)
    return [{**match, "check": summary(issues.get(match["id"], []))} for match in matches]


def _differs(match, remote_row):
    return any(_cell(match.get(c.key)) != remote_row.get(c.key, "") for c in COLUMNS)


def _cell(value):
    return "" if value is None else str(value)
