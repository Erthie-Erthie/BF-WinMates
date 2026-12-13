"""Il programma vero e proprio: server locale, pagina nel browser, chiusura automatica."""
import threading
import time
import webbrowser

from . import config
from .app import App
from .presence import Presence
from .server import create_server
from .storage import Storage

CHECK_SECONDS = 5


def run(open_browser):
    address = f"http://127.0.0.1:{config.PORT}/"
    app, presence = App(config.load(), Storage()), Presence()
    try:
        server = create_server(app, presence, config.PORT)
    except OSError:     # è già aperto: basta mostrare la pagina
        if open_browser:
            webbrowser.open(address)
        return
    app.updater.start()
    print(f"Battlefield Stats è attivo su {address}")
    if open_browser:
        webbrowser.open(address)
        threading.Thread(target=_stop_when_unused, args=(server, app, presence), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def _stop_when_unused(server, app, presence):
    while app.updater.status["running"] or not presence.is_over():
        time.sleep(CHECK_SECONDS)
    server.shutdown()
