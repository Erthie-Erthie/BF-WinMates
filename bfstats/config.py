"""Impostazioni dell'utente, salvate in data/config.json (mai pubblicate)."""
import json
import secrets
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
CONFIG_PATH = DATA_DIR / "config.json"
PORT = 8626


@dataclass
class Config:
    nickname: str = ""
    screenshots_dir: str = ""
    sheet_id: str = ""              # dal link del foglio Google
    sheet_script_url: str = ""      # indirizzo dell'app web Apps Script
    sheet_token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    persona_id: str = ""            # numero nel link di tracker.gg: serve solo per il link
    nucleus_id: str = ""            # numero utente EA: vedi official.find_user_id
    friends_page_url: str = ""      # pagina pubblica per gli amici, se attivata

    def update(self, values):
        known = {f.name for f in fields(self)} - {"sheet_token"}
        for name, value in values.items():
            if name in known:
                # "Copia come percorso" di Windows aggiunge le virgolette
                setattr(self, name, str(value).strip().strip('"'))


def load(path=CONFIG_PATH):
    if not path.exists():
        config = Config()
        save(config, path)      # il token va conservato fin dal primo avvio
        return config
    stored = json.loads(path.read_text(encoding="utf-8"))
    known = {f.name for f in fields(Config)}
    return Config(**{name: value for name, value in stored.items() if name in known})


def save(config, path=CONFIG_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(config), indent=2, ensure_ascii=False), encoding="utf-8")
