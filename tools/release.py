"""Crea una release: è la versione che il programma installa sui PC degli utenti (bfstats/updates.py).

Uso:  .venv\\Scripts\\python -m tools.release 1.2.3 "Novità della versione"
Il numero lo decide l'utente, ogni volta (CLAUDE.md). La release contiene l'ultimo commit
pubblicato: prima pubblicare tutto con tools.push_github.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from bfstats.config import NAME
from bfstats.updates import ARCHIVE_URL, REPOSITORY, _download
from tools.push_github import api, local_tree, published_commit

# Il file da scaricare, con il nome del programma: "Source code (zip)" GitHub lo aggiunge sempre e non si può
# rinominare. Il nome resta uguale in ogni release: .../releases/latest/download/BF-WinMates.zip scarica l'ultima
ASSET = "BF-WinMates.zip"


def main():
    if len(sys.argv) != 3 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        sys.exit(__doc__)
    version, notes = sys.argv[1], sys.argv[2]
    previous = [_number(release["tag_name"]) for release in api("releases?per_page=100")]
    if previous and _number(version) <= max(previous):
        sys.exit(f"Annullato: l'ultima release è la {'.'.join(map(str, max(previous)))}.")
    commit = published_commit()
    if local_tree() != api(f"git/commits/{commit}")["tree"]["sha"]:
        sys.exit('Annullato: sul PC ci sono modifiche non pubblicate. Prima: python -m tools.push_github "..."')
    release = api("releases", tag_name=f"v{version}", target_commitish=commit, name=f"{NAME} {version}", body=notes)
    attach_archive(release["tag_name"])
    print(f"Creata la release {version}: {release['html_url']}")


def attach_archive(tag):
    """Allega alla release lo stesso zip di "Source code (zip)", con il nome del programma."""
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / ASSET
        archive.write_bytes(_download(ARCHIVE_URL + tag))
        subprocess.run(["gh", "release", "upload", tag, str(archive), "--clobber", "--repo", REPOSITORY], check=True)


def _number(tag):
    return tuple(int(part) for part in tag.removeprefix("v").split("."))


if __name__ == "__main__":
    main()
