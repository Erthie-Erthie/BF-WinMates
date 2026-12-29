"""Lo schema dei dati: una partita è un dizionario con queste chiavi.

È l'unica definizione dei campi: database, controlli, foglio Google e
interfaccia web la usano tutti, quindi per aggiungere un dato basta
aggiungere qui la colonna (e leggerla in reading/reader.py).
"""
from dataclasses import dataclass
from datetime import datetime

SQUAD_SIZE = {"Quad": 4, "Duo": 2, "Trio": 3}      # le battle royale con lo screenshot, come in stats.js
MAX_PLAYERS = 4
RANKED = "Ranked"       # battle royale Quad con rank e RP, come in stats.js
CASUAL = "Casual"       # battle royale Quad amatoriale, con più bot: mai insieme alle altre Quad. Come in stats.js
CONFIRMED = "Sì"
# Le modalità multiplayer, scritte come in recorder.mode_label: così screenshot e totali ufficiali si uniscono
MULTIPLAYER_MODES = [
    "Breakthrough", "Conquest", "Domination", "Escalation", "King of the Hill", "Rush", "Squad Deathmatch",
    "Team Deathmatch", "Strikepoint", "Sabotage", "Obliteration", "Operations", "Carrier Strike",
]
VICTORY, DEFEAT = "Vittoria", "Sconfitta"       # il risultato delle partite multiplayer


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    kind: str                # "text" o "number"
    editable: bool = True
    short: str = ""          # etichetta quando si sa già di quale giocatore si parla


_MATCH_START = [
    Column("id", "ID", "text", editable=False),
    Column("date", "Data", "text"),
    Column("time", "Ora", "text"),
    Column("mode", "Modalità", "text"),
    Column("map", "Mappa", "text"),
    Column("duration", "Durata", "text"),
    Column("placement", "Posizione", "number"),
    Column("squad_kills", "Kill squadra", "number"),
    Column("squad_damage", "Danni squadra", "number"),
]
PLAYER_FIELDS = [
    Column("name", "Nickname", "text"),
    Column("level", "Livello", "number"),
    Column("score", "Punteggio", "number"),
    Column("kills", "Kill", "number"),
    Column("deaths", "Morti", "number"),
    Column("assists", "Assist", "number"),
    Column("highlight", "Specialità", "text"),
    Column("highlight_value", "Valore specialità", "number"),
]
# Dati di ogni giocatore che non sono negli screenshot: vengono dai totali ufficiali (damage.py)
OFFICIAL_PLAYER_FIELDS = [
    Column("damage", "Danni", "number"),
]
ALL_PLAYER_FIELDS = PLAYER_FIELDS + OFFICIAL_PLAYER_FIELDS
PLAYER_NUMBERS = ("score", "kills", "deaths", "assists")      # i quattro numeri in fondo a ogni scheda
_MY_LABELS = {
    "name": "Il mio nickname", "level": "Il mio livello", "score": "Il mio punteggio",
    "kills": "Le mie kill", "deaths": "Le mie morti", "assists": "I miei assist",
    "highlight": "La mia specialità", "highlight_value": "Valore della mia specialità", "damage": "I miei danni",
}
_MATCH_END = [
    Column("confirmed", "Confermata", "text"),
    Column("check", "Verifica", "text", editable=False),
    Column("file", "File", "text", editable=False),
]


def player_key(slot, field):
    """Il giocatore 1 sei tu, dal 2 in poi i compagni."""
    return f"p{slot}_{field}"


def _player_columns(fields):
    return [
        Column(
            player_key(slot, field.key),
            _MY_LABELS[field.key] if slot == 1 else f"{field.label} compagno {slot - 1}",
            field.kind, short=field.label)
        for slot in range(1, MAX_PLAYERS + 1) for field in fields
    ]


# Le colonne nuove vanno sempre in fondo: il foglio scrive le celle per posizione. Una colonna tolta sposta quelle
# dopo: il foglio le riscrive tutte e svuota quelle in più (sheet_client.write_changes)
COLUMNS = (_MATCH_START + _player_columns(PLAYER_FIELDS) + _MATCH_END + _player_columns(OFFICIAL_PLAYER_FIELDS)
           + [Column("outcome", "Risultato", "text"),
              # Nelle ranked: gli RP che il gioco ha dato all'utente, costo d'ingresso compreso, se l'utente li ha
              # scritti perché diversi da quelli calcolati (docs/js/stats.js)
              Column("ranked_points", "RP ricevuti", "number")]
           # I giocatori ("2, 4") con il nome in cinese, giapponese o coreano, che senza la sua lingua installata in
           # Windows non si legge: il nome resta vuoto e non è un errore (reading/east_asian.py)
           + [Column("foreign_names", "Nickname in altri alfabeti", "text", editable=False)])
# Dati della squadra che si leggono dallo screenshot: nelle battle royale, nel multiplayer e in tutte e due
BATTLE_ROYALE_FIELDS = ["mode", "map", "duration", "placement", "squad_kills", "squad_damage"]
MULTIPLAYER_FIELDS = ["mode", "map", "duration", "outcome"]
MATCH_FIELDS = [*BATTLE_ROYALE_FIELDS, "outcome"]
BY_KEY = {column.key: column for column in COLUMNS}
EDITABLE = [column for column in COLUMNS if column.editable]
NAME_KEYS = [player_key(slot, "name") for slot in range(1, MAX_PLAYERS + 1)]


# Come si può scrivere a mano una data o un'ora; si salvano sempre nel primo modo, che si ordina e si confronta
_WRITTEN_AS = {"date": ("%Y-%m-%d", "%d/%m/%Y"), "time": ("%H:%M",)}


def parse_value(key, value):
    """Converte un valore digitato a mano. Vuoto -> None; numero, data o ora errati -> ValueError."""
    text = "" if value is None else str(value).strip()
    if not text:
        return None
    if BY_KEY[key].kind == "number":
        return int(text.replace(".", "").replace(",", ""))
    return _parse_moment(text, _WRITTEN_AS[key]) if key in _WRITTEN_AS else text


def _parse_moment(text, formats):
    for written_as in formats:
        try:
            return datetime.strptime(text, written_as).strftime(formats[0])
        except ValueError:
            pass
    raise ValueError(f"Data o ora non valida: {text}")


def is_empty(value):
    """Un dato non letto, o cancellato a mano nel foglio."""
    return value in (None, "")


def slots_used(match):
    """Quanti giocatori ci si aspetta: dipende dalla modalità."""
    return SQUAD_SIZE.get(match.get("mode"), MAX_PLAYERS)


def foreign_name_slots(match):
    """I giocatori il cui nome è in un alfabeto che non si è potuto leggere (colonna foreign_names)."""
    return {int(slot) for slot in str(match.get("foreign_names") or "").split(",") if slot.strip().isdigit()}


def is_multiplayer(match):
    return match.get("mode") in MULTIPLAYER_MODES
