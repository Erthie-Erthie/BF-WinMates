"""Server web locale: serve l'interfaccia e la collega ad App."""
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import feedback, official

WEB_DIR = Path(__file__).resolve().parent.parent / "docs"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".bmp": "image/bmp",
    ".webp": "image/webp", ".json": "application/json",     # i valori delle ranked: il browser li vuole così
}
PRESENCE_SECONDS = 5


def create_server(app, presence, port):
    class Handler(_Handler):
        pass

    Handler.app, Handler.presence = app, presence
    return _Server(("127.0.0.1", port), Handler)


class _Server(ThreadingHTTPServer):
    # Su Windows il valore predefinito permette a due programmi di usare la stessa porta
    allow_reuse_address = False


class _Handler(BaseHTTPRequestHandler):
    app = None
    presence = None

    def do_GET(self):
        if not self._is_local():
            return
        url = urlsplit(self.path)
        if url.path == "/api/state":
            self._answer(self.app.state)
        elif url.path == "/api/presence":
            self._follow_page()
        elif url.path == "/api/sheet-script":
            self._answer(lambda: {"script": self.app.sheet_script()})
        elif url.path == "/api/screenshot":
            match_id = parse_qs(url.query).get("id", [""])[0]
            self._send_file(self.app.storage.match_path(match_id))
        else:
            self._send_static(url.path)

    def do_POST(self):
        if not self._is_local():
            return
        # Un altro sito non può inviare JSON a questo server senza il permesso
        # del browser: basta questo controllo a impedire richieste indesiderate.
        if self.headers.get("Content-Type", "") != "application/json":
            self._send_json({"error": "Richiesta non valida"}, 400)
            return
        actions = {
            "/api/refresh": lambda data: self.app.updater.start(),
            "/api/correction-opened": lambda data: self.app.correction_opened(),
            "/api/match": lambda data: self.app.edit_match(data["id"], data["values"]),
            "/api/rename": lambda data: {"matches": self.app.rename_player(data["old"], data["new"])},
            "/api/nickname/confirm": lambda data: self.app.confirm_player(data["name"], data["confirmed"]),
            "/api/nickname/alias": lambda data: self.app.set_alias(data["name"], data["alias"]),
            "/api/nickname/account": lambda data: self.app.set_account(data["name"], data["ea_id"]),
            "/api/nickname/track": lambda data: self.app.track_account(data["name"], data["tracked"]),
            "/api/config": self.app.save_config,
            "/api/language": lambda data: self.app.set_language(data["language"]),
            "/api/ranked-points": lambda data: self.app.set_ranked_points(data["at"], data["points"]),
            "/api/restore": lambda data: {"restored": self.app.restore_from_sheet()},
            "/api/update": lambda data: {"installed": self.app.update_program()},
            "/api/find-ea-user": lambda data: {"user_id": official.find_user_id(data["ea_id"])},
            "/api/show-file": lambda data: self.app.show_file(data["file"]),
            "/api/delete-unused-files": lambda data: {"deleted": self.app.delete_unused_files()},
            "/api/retake/accept": lambda data: self.app.accept_retake(data["path"]),
            "/api/retake/split": lambda data: self.app.split_retake(data["path"]),
            "/api/choose-folder": lambda data: {"folder": self.app.choose_folder()},
            "/api/feedback": lambda data: feedback.send(data["text"]),
            "/api/open-folder": lambda data: self.app.open_screenshots_dir(),
        }
        action = actions.get(self.path)
        if action is None:
            self._send_json({"error": "Indirizzo sconosciuto"}, 404)
            return
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self._answer(lambda: action(json.loads(body or b"{}")))

    def _answer(self, action):
        """Qualsiasi errore va detto alla pagina: senza una risposta crederebbe che il programma sia chiuso."""
        try:
            data, status = action() or {}, 200
        except Exception as error:
            data, status = {"error": str(error)}, 400
        self._send_json(data, status)

    def _is_local(self):
        """Rifiuta le richieste arrivate tramite un nome di dominio esterno."""
        host = self.headers.get("Host", "").rsplit(":", 1)[0]
        if host in ("127.0.0.1", "localhost"):
            return True
        self.send_error(403)
        return False

    def _follow_page(self):
        """Connessione che dura quanto la pagina: scrivere fallisce quando si chiude. Avvisa la pagina se c'è una
        partita da correggere ("Correggi" nel post-partita)."""
        requested = self.app.correction_requested
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        with self.presence:
            try:
                while True:
                    if requested.is_set():
                        self.wfile.write(b"event: correction\ndata: 1\n\n")
                        time.sleep(PRESENCE_SECONDS)
                    else:
                        self.wfile.write(b":\n\n")
                        requested.wait(PRESENCE_SECONDS)
            except OSError:
                pass

    def _send_static(self, path):
        file = (WEB_DIR / path.lstrip("/")).resolve()
        if file == WEB_DIR:
            file = WEB_DIR / "index.html"
        self._send_file(file if file.is_relative_to(WEB_DIR) else None)

    def _send_file(self, file):
        if file is None or not file.is_file():
            self.send_error(404)
            return
        self._send(file.read_bytes(), CONTENT_TYPES.get(file.suffix.lower(), "application/octet-stream"))

    def _send_json(self, data, status=200):
        self._send(json.dumps(data, ensure_ascii=False).encode(), "application/json", status)

    def _send(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass        # niente rumore nella finestra del programma
