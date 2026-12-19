"""Pubblica il progetto su GitHub senza bisogno di Git: basta GitHub CLI (gh).

Uso:  .venv\\Scripts\\python -m tools.push_github "Descrizione della modifica"
Carica solo ciò che è elencato in PUBLISHED, in un unico commit. Agli utenti arriva solo con la
release successiva (tools.release).
"""
import base64
import json
import subprocess
import sys

from bfstats import config
from bfstats.columns import NAME_KEYS
from bfstats.config import PROJECT_DIR
from bfstats.storage import Storage
from bfstats.updates import REPOSITORY

BRANCH = "main"
AUTHOR = {"name": "Erthie-Erthie", "email": "Erthie-Erthie@users.noreply.github.com"}

PUBLISHED = [
    # CLAUDE.md no: sono note di lavoro, restano solo su questo PC (deciso dall'utente)
    ".gitignore", "LICENSE", "README.md", "installa.bat", "disinstalla.bat", "requirements.txt",
    "bfstats", "docs", "google", "tests", "tools",
]
EXCLUDED_DIRS = {"__pycache__", "local"}
PRIVATE_SETTINGS = ("sheet_id", "sheet_script_url", "sheet_token", "nucleus_id")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    tree, parent = local_tree(), published_commit()
    if tree == api(f"git/commits/{parent}")["tree"]["sha"]:
        print("Nessuna modifica da pubblicare.")
        return
    commit = api("git/commits", message=sys.argv[1], tree=tree, parents=[parent], author=AUTHOR)
    api(f"git/refs/heads/{BRANCH}", "PATCH", sha=commit["sha"])
    print(f"Pubblicato: https://github.com/{REPOSITORY}/commit/{commit['sha']}")


def published_commit():
    return api(f"git/ref/heads/{BRANCH}")["object"]["sha"]


def local_tree():
    """Carica i file su GitHub, ancora fuori da ogni commit, e restituisce l'albero che li contiene.
    Se coincide con quello dell'ultimo commit, sul PC non c'è niente di non pubblicato."""
    files = {path: (PROJECT_DIR / path).read_bytes() for path in _published_files()}
    texts = {path: _text(content) for path, content in files.items()}
    _refuse_private_data({path: text for path, text in texts.items() if text is not None})
    return api("git/trees", tree=[
        {"path": path, "mode": "100644", "type": "blob", **_blob(files[path], text)}
        for path, text in texts.items()])["sha"]


def _published_files():
    for name in PUBLISHED:
        path = PROJECT_DIR / name
        for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
            relative = file.relative_to(PROJECT_DIR)
            if file.is_file() and not EXCLUDED_DIRS & set(relative.parts):
                yield relative.as_posix()


def _text(content):
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return None     # un'immagine


def _blob(content, text):
    """Il testo va direttamente nell'albero; un file binario si carica prima a parte, in base64."""
    if text is not None:
        return {"content": text}
    return {"sha": api("git/blobs", content=base64.b64encode(content).decode("ascii"), encoding="base64")["sha"]}


def _refuse_private_data(files):
    settings = config.load()
    private = {getattr(settings, name): name for name in PRIVATE_SETTINGS}
    private |= {match[key]: "nickname di un compagno"
                for match in Storage().matches() for key in NAME_KEYS[1:] if match.get(key)}
    for value, what in private.items():
        for path, content in files.items():
            if value and value.lower() in content.lower():
                sys.exit(f"Annullato: {path} contiene un dato privato ({what}).")


def api(path, method=None, **body):
    command = ["gh", "api", f"repos/{REPOSITORY}/{path}", "--method", method or ("POST" if body else "GET")]
    if body:
        command += ["--input", "-"]
    result = subprocess.run(command, input=json.dumps(body), capture_output=True, encoding="utf-8")
    if result.returncode:
        sys.exit(f"Errore da GitHub: {result.stderr.strip()}")
    return json.loads(result.stdout)


if __name__ == "__main__":
    main()
