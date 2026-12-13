"""Screenshot verificati a mano, presenti solo su questo PC (contengono nickname).

tests/local/verified.json è una lista di:
  {"path": "percorso dello screenshot", "card_order": [2, 1, 3, 4], "match": {...}}
"card_order" dice, da sinistra a destra, quale giocatore c'è su ogni scheda
(1 = YOU); "match" usa le chiavi di bfstats/columns.py.
"""
import json
from pathlib import Path

VERIFIED_PATH = Path(__file__).with_name("local") / "verified.json"


def load_verified():
    if not VERIFIED_PATH.exists():
        return []
    entries = json.loads(VERIFIED_PATH.read_text(encoding="utf-8"))
    # L'utente può aver cancellato qualche screenshot già importato
    return [(Path(e["path"]), e["match"], e["card_order"]) for e in entries if Path(e["path"]).exists()]
