"""Invia i feedback degli utenti, anonimi, al modulo Google di chi sviluppa il programma.

L'indirizzo del modulo permette solo di inviare risposte, non di leggerle: può stare nel codice pubblicato.
"""
import urllib.error
import urllib.parse
import urllib.request

from . import updates
from .config import USER_AGENT

# Dal link per chi risponde (…/forms/d/e/FORM_ID/viewform) e dal nome della sua unica domanda.
# Finché mancano, la pagina non mostra il pulsante
FORM_ID = "1FAIpQLSc85SzUF9RSECAEMPouxLU2xt6zYr5capMLZvETcIeuMveExA"
FIELD = "entry.537364448"
MAX_LENGTH = 3000         # come in docs/js/views/feedback.js
TIMEOUT = 15


class FeedbackError(ValueError):
    pass


def is_available():
    return bool(FORM_ID and FIELD)


def send(text):
    text = text.strip()[:MAX_LENGTH]
    if not text:
        raise FeedbackError("Scrivi il tuo feedback")
    if not is_available():
        raise FeedbackError("Invio dei feedback non disponibile")
    version = updates.status()["installed"].get("version", "?")
    request = urllib.request.Request(
        _address(), data=urllib.parse.urlencode({FIELD: f"{text}\n\n[{version}]"}).encode(),
        headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            # Un modulo chiuso o che chiede l'accesso risponde con un'altra pagina, senza errori
            accepted = urllib.parse.urlsplit(response.url).path.endswith("/formResponse")
    except urllib.error.HTTPError:
        accepted = False
    except OSError as error:
        raise FeedbackError("Feedback non inviato: controlla la connessione e riprova") from error
    if not accepted:
        raise FeedbackError("Feedback non inviato: il modulo non lo ha accettato")


def _address():
    return f"https://docs.google.com/forms/d/e/{FORM_ID}/formResponse"
