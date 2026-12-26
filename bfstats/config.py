"""Impostazioni dell'utente, salvate in data/config.json (mai pubblicate)."""
import ctypes
import json
import secrets
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

NAME = "BF WinMates"
USER_AGENT = "BFWinMates/1.0"     # gametools e GitHub rifiutano le richieste senza un nome
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
CONFIG_PATH = DATA_DIR / "config.json"
PORT = 8626


def default_screenshots_dir():
    """Documenti\\BF WinMates. Documenti si chiede a Windows: può essere spostata, per esempio in OneDrive."""
    buffer = ctypes.create_unicode_buffer(260)
    found = ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buffer) == 0      # 5: Documenti
    documents = Path(buffer.value) if found and buffer.value else Path.home() / "Documents"
    return str(documents / NAME)


@dataclass
class Config:
    nickname: str = ""
    screenshots_dir: str = field(default_factory=default_screenshots_dir)
    sheet_id: str = ""              # dal link del foglio Google
    sheet_script_url: str = ""      # indirizzo dell'app web Apps Script
    sheet_token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    nucleus_id: str = ""            # numero utente EA: vedi official.find_user_id
    language: str = "en"            # quella scelta nella pagina: serve agli avvisi sullo schermo del gioco
    welcome_seen: bool = False      # la guida iniziale (docs/js/views/welcome.js) è stata completata o chiusa
    # I danni dei teammates (damage.py): ogni 5 minuti scaricano i totali ufficiali di ognuno. Quelli dell'utente
    # arrivano comunque, con la lettura che registra le partite senza screenshot
    teammate_damage: bool = False
    # Screenshot fatti dal programma con un tasto rapido (capture.py)
    capture_enabled: bool = False
    capture_hotkey: str = "Ctrl+F12"
    capture_folder: str = "{year} - {week}"                             # sottocartella; vuota: nessuna
    capture_file_name: str = "{number} - {year}-{month}-{day} - {hour}h"     # come lo legge importer.played_at
    # Il riepilogo della partita sopra il gioco, dopo lo screenshot (post_match.py)
    post_match: bool = True
    recap_hotkey: str = "Ctrl+F11"           # per riaprirlo e chiuderlo
    recap_place: list = field(default_factory=list)     # dove l'ha lasciato l'utente: [x, y, zoom] di overlay.Place
    recap_view: str = "ranks"       # il grafico scelto, fra i VIEWS di post_match_picture
    tray_icon: bool = False         # icona nell'area di notifica di Windows (tray.py)

    def update(self, values):
        known = {f.name for f in fields(self)} - {"sheet_token", "recap_place", "recap_view"}
        for name, value in values.items():
            if name not in known:
                continue
            if isinstance(getattr(self, name), bool):
                setattr(self, name, value is True or str(value).lower() in ("true", "on"))
            else:       # "Copia come percorso" di Windows aggiunge le virgolette
                setattr(self, name, str(value).strip().strip('"'))


def load(path=CONFIG_PATH):
    if not path.exists():
        config = Config()
        save(config, path)      # il token va conservato fin dal primo avvio
        return config
    stored = json.loads(path.read_text(encoding="utf-8"))
    known = {f.name for f in fields(Config)}
    config = Config(**{name: value for name, value in stored.items() if name in known})
    if not config.screenshots_dir:
        config.screenshots_dir = default_screenshots_dir()
    if config.capture_folder == "{week}":       # il vecchio predefinito: ora {week} non ha l'anno ("W52")
        config.capture_folder = Config.capture_folder
    if "post_match_hotkey" in stored:         # scritto solo dalla 1.3.0, che lo teneva spento se non lo si attivava
        config.post_match = True
    return config


def save(config, path=CONFIG_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(config), indent=2, ensure_ascii=False), encoding="utf-8")
