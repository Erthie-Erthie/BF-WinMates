"""Le partite amatoriali (Casual) importate come Quad, quando il programma non le distingueva: una volta sola rilegge il
titolo dei loro screenshot e ne corregge la modalità.

Temporaneo: quando tutti i PC l'hanno eseguito non serve più (tests/test_old_casual.py, _import in app.py e
casual_checked in storage.py).
"""
from .columns import CASUAL
from .reading.reader import read_mode


def fix(storage, on_progress=lambda done, total: None):
    """Restituisce quante partite ha corretto. Se si interrompe, al prossimo avvio ricomincia."""
    if storage.casual_checked():
        return 0
    quads = {match["id"] for match in storage.matches() if match.get("mode") == "Quad"}
    screenshots = [(path, match_id) for path, match_id in storage.file_matches().items() if match_id in quads]
    fixed = set()
    for done, (path, match_id) in enumerate(screenshots):
        on_progress(done, len(screenshots))
        if match_id not in fixed and _is_casual(path):
            # Riletta ora: nel frattempo l'utente può averla corretta nella pagina
            match = storage.match(match_id)
            if match and match.get("mode") == "Quad":
                storage.save_match({**match, "mode": CASUAL})
                fixed.add(match_id)
    storage.set_casual_checked()
    return len(fixed)


def _is_casual(path):
    try:
        return read_mode(path) == CASUAL
    except OSError:         # spostato, cancellato o rovinato: resta com'è
        return False
