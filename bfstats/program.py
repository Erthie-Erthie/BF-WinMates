"""Il programma vero e proprio: server locale, pagina nel browser, chiusura automatica."""
import threading
import webbrowser

from . import config
from .app import App
from .presence import Presence
from .server import create_server
from .storage import Storage

CHECK_SECONDS = 5


def run(open_browser, stay_open):
    """Resta attivo finché serve. Restituisce True se il programma va riavviato."""
    address = f"http://127.0.0.1:{config.PORT}/"
    app, presence = App(config.load(), Storage()), Presence()
    try:
        server = create_server(app, presence, config.PORT)
    except OSError:     # è già aperto: basta mostrare la pagina
        if open_browser:
            webbrowser.open(address)
        return False
    app.updater.start()
    app.capturer.apply()
    app.tray.apply()
    threading.Thread(target=app.updater.watch, args=(app.restart_requested,), daemon=True).start()
    print(f"{config.NAME} è attivo su {address}")
    if open_browser:
        webbrowser.open(address)
    threading.Thread(target=_stop_when_needed, args=(server, app, presence, stay_open), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.server_close()       # libera la porta per il programma che riparte
    app.tray.stop()
    return app.restart_requested.is_set()


def _stop_when_needed(server, app, presence, stay_open):
    while not app.restart_requested.wait(CHECK_SECONDS):
        unused = app.quit_requested.is_set() or (not stay_open and presence.is_over())
        if unused and not app.updater.status["running"]:
            break
    server.shutdown()
