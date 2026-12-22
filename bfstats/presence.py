"""Capisce se l'interfaccia è ancora aperta, per chiudere il programma da solo.

Ogni pagina tiene aperta una connessione (vedi /api/presence): quando si chiude
la pagina, si chiude anche la connessione.
"""
import threading
import time

GRACE_SECONDS = 30      # tempo per ricaricare o riaprire la pagina


class Presence:
    def __init__(self, grace=GRACE_SECONDS):
        self._grace = grace
        self._lock = threading.Lock()
        self._open_pages = 0
        self._last_seen = time.monotonic()

    def __enter__(self):
        with self._lock:
            self._open_pages += 1

    def __exit__(self, *error):
        with self._lock:
            self._open_pages -= 1
            self._last_seen = time.monotonic()

    def has_pages(self):
        with self._lock:
            return self._open_pages > 0

    def is_over(self):
        with self._lock:
            return not self._open_pages and time.monotonic() - self._last_seen > self._grace
