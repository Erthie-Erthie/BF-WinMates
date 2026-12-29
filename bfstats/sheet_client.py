"""Lettura e scrittura delle tabelle del foglio Google.

Il foglio è raggiunto tramite un piccolo script (google/Code.gs) che l'utente
incolla nel foglio stesso: nessuna libreria Google e nessuna chiave da gestire.
"""
import functools
import hashlib
import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from .columns import COLUMNS, Column
from .config import PROJECT_DIR

SCRIPT_PATH = PROJECT_DIR / "google" / "Code.gs"
TIMEOUT = 60
# Il token va solo agli script di Google, mai a un altro indirizzo scritto nelle Impostazioni
SCRIPT_ADDRESS = "https://script.google.com/"
# Un testo che comincia così il foglio lo prenderebbe per una formula, che può mandare i dati a un altro sito
FORMULA_START = ("=", "+", "-", "@")


@dataclass(frozen=True)
class Table:
    """Una scheda del foglio. La prima colonna ha chiave "id" e distingue le righe."""
    name: str
    columns: list[Column]
    hide_id: bool = False

    def cells(self, row):
        return [_cell(row.get(column.key)) for column in self.columns]

    def written(self, row):
        """Le celle da scrivere: con l'apostrofo davanti un testo resta testo. Il foglio non lo mostra e
        non lo restituisce, quindi il confronto con le righe lette si fa con cells. L'id resta com'è: lo script
        cerca la riga con quel valore (un nickname può cominciare con un trattino) e la sua colonna è già testo."""
        return [f"'{cell}" if column.kind == "text" and column.key != "id" and cell.startswith(FORMULA_START) else cell
                for column, cell in zip(self.columns, self.cells(row))]

    @property
    def labels(self):
        return [column.label for column in self.columns]


MATCHES = Table("Partite", COLUMNS, hide_id=True)


@functools.cache
def script_version():
    """Ricavata dal contenuto: cambia da sola ogni volta che cambia Code.gs (che cambia solo con un aggiornamento,
    dopo il quale il programma riparte)."""
    return hashlib.sha1(SCRIPT_PATH.read_text(encoding="utf-8").encode()).hexdigest()[:8]


def script_for(token):
    """Lo script da incollare nel foglio."""
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    return source.replace("__TOKEN__", token).replace("__VERSION__", script_version())


class SheetError(Exception):
    pass


class SheetClient:
    def __init__(self, url, token):
        if not url.startswith(SCRIPT_ADDRESS):
            raise SheetError("L'indirizzo dello script deve iniziare con https://script.google.com/: ricontrolla i "
                             "passaggi di \"Come collegarlo\" nelle Impostazioni")
        self._url, self._token = url, token
        self._headers = {}          # (chiavi, intestazioni) trovate in ogni tabella
        self.outdated = False       # si scopre dalla prima risposta dello script

    def read(self, tables):
        """Contenuto delle tabelle come testo: {nome: {id: {chiave: testo}}}. Quelle che non ci sono ancora sono vuote."""
        found = self._call(action="read", sheets=[table.name for table in tables])["tables"]
        result = {}
        for name, values in found.items():
            if values:
                self._headers[name] = values[:2]
            keys = values[0] if values else []
            rows = [dict(zip(keys, row)) for row in values[2:]]
            result[name] = {row["id"]: row for row in rows if row.get("id")}
        return result

    def write_changes(self, table, rows, remote, copies=()):
        """Scrive solo le righe diverse da quelle lette e toglie quelle delle copie (gli id).

        Il foglio scrive per posizione: se il programma ha tolto una colonna, quelle dopo si sono spostate. Allora
        riscrive tutte le righe e svuota le colonne del programma rimaste in più a destra (non quelle aggiunte a mano,
        che non hanno la chiave nella riga 1)."""
        keys, labels = self._headers.get(table.name, ([], None))
        table_keys = [column.key for column in table.columns]
        moved = any(old != new for old, new in zip(keys, table_keys))
        stale = max((i + 1 for i, key in enumerate(keys) if key), default=0) - len(table_keys)
        changed = [row for row in rows if moved or _differs(table, row, remote.get(row["id"]))]
        old_labels = labels is not None and labels[:len(table.labels)] != table.labels
        if changed or copies or old_labels or stale > 0:
            blank = [""] * max(stale, 0)
            self._call(
                action="write",
                sheet=table.name,
                hide_id=table.hide_id,
                columns=[{"key": c.key, "label": c.label, "kind": c.kind} for c in table.columns]
                + [{"key": "", "label": "", "kind": "text"} for _ in blank],
                rows=[table.written(row) + blank for row in changed],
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
            raise SheetError("Risposta non valida dal foglio Google: ricontrolla i passaggi di "
                             "\"Come collegarlo\" nelle Impostazioni") from error
        except urllib.error.HTTPError as error:     # Google risponde ma rifiuta: script non autorizzato o indirizzo sbagliato
            raise SheetError(f"Il foglio Google ha rifiutato la richiesta ({error.code}): ricontrolla i "
                             "passaggi di \"Come collegarlo\" nelle Impostazioni") from error
        except OSError as error:
            raise SheetError(f"Foglio Google non raggiungibile: {error}") from error
        self.outdated = answer.get("version") != script_version()
        if "error" in answer:
            raise SheetError(f"Errore dal foglio Google: {answer['error']}")
        return answer


def _differs(table, row, remote_row):
    if remote_row is None:
        return True
    return table.cells(row) != [remote_row.get(column.key, "") for column in table.columns]


def _cell(value):
    return "" if value is None else str(value)
