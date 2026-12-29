"""Le operazioni disponibili all'interfaccia, senza dettagli HTTP."""
import ctypes
import os
import subprocess
import sys
import threading
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from . import config as config_module
from . import damage, official, old_casual, page_window, recorder, recycle_bin, sheet_client, sheets, updates
from .capture import MESSAGES, Capturer
from .checks import find_issues
from .columns import COLUMNS, EDITABLE, NAME_KEYS, parse_value
from .duplicates import merge_duplicates, separated
from .importer import folder_usage, import_folder, played_at
from .names import rename, similar
from .presence import Presence
from .tray import Tray

WATCH_SECONDS = 5 * 60
THREAD_MODE_BACKGROUND_BEGIN = 0x00010000
# Copia propria di kernel32: senza questi tipi, a 64 bit, l'handle del thread arriva troncato e la chiamata fallisce
_kernel32 = ctypes.WinDLL("kernel32")
_kernel32.GetCurrentThread.restype = wintypes.HANDLE
_kernel32.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
_EXPECTED = {"date": "serve una data, per esempio 2026-12-13", "time": "serve un orario, per esempio 18:30"}

_FOLDER_DIALOG = """
import ctypes, sys, tkinter
from tkinter import filedialog
sys.stdout.reconfigure(encoding="utf-8")
ctypes.windll.shcore.SetProcessDpiAwareness(2)     # altrimenti, con lo schermo ingrandito, Windows la sfoca
root = tkinter.Tk(); root.withdraw(); root.attributes("-topmost", True)
print(filedialog.askdirectory(initialdir=sys.argv[1], title="Cartella degli screenshot"), end="")
"""


class App:
    def __init__(self, config, storage):
        self.config = config
        self.storage = storage
        self.updater = Updater(config, storage)
        self.capturer = Capturer(config, storage, on_saved=self.updater.start, on_correct=self.ask_correction)
        self._to_correct = None      # (screenshot, id) della partita da correggere, finché la pagina non la apre
        self.correction_requested = threading.Event()       # avvisa le pagine aperte (server.py)
        self.restart_requested = threading.Event()
        self.quit_requested = threading.Event()        # "Chiudi" nel menu dell'icona
        self.presence = Presence()      # le pagine aperte
        self.tray = Tray(config, lambda: self.capturer.status, self.presence.has_pages, on_quit=self.quit_requested.set)

    def state(self):
        """Tutto ciò che serve all'interfaccia per disegnarsi."""
        matches = self.storage.matches()
        records = self.storage.other_matches()
        snapshots = self.storage.snapshots()
        issues = find_issues(matches, self.config.nickname)
        # La colonna Verifica dice solo dei dati letti, non del confronto con i totali ufficiali
        checked = sheets.with_check(matches, issues)
        others, disagreements = recorder.compare(records, matches, self.config.nickname)
        for match_id, found in disagreements.items():
            issues[match_id] = [*issues.get(match_id, []), *found]
        settings = {k: v for k, v in vars(self.config).items() if k != "sheet_token"}
        return {
            "columns": [vars(column) for column in COLUMNS],
            "matches": checked,
            "others": others,
            "issues": issues,
            "rejected": self.storage.rejected_files(),
            "retakes": [{"path": entry["path"], "file": Path(entry["path"]).name, "match_id": entry["match_id"]}
                        for entry in self.storage.retakes() if not entry["accepted"]],
            "renames": self.storage.renames(),
            "aliases": self.storage.aliases(),
            "accounts": self.storage.accounts(),
            "ranked_points": self.storage.ranked_points(),
            "official": {
                "latest": snapshots[-1] if snapshots else None,
                "comparison": official.compare(snapshots, matches),
                "modes": recorder.mode_totals(self.storage.baseline()),
            },
            "config": settings,
            "job": self.updater.status,
            "capture": self.capturer.status,
            "folder": self.updater.folder,
            "correction": self._correction(),
            "script_outdated": self.updater.script_outdated,
            "version": updates.status(),
        }

    def ask_correction(self, path, match_id=None):
        """"Correggi" nel post-partita: porta davanti la pagina, che apre la finestra di correzione."""
        self._to_correct = str(path), match_id
        self.correction_requested.set()
        page_window.show_page(self.presence.has_pages())

    def _correction(self):
        """La partita che la pagina deve aprire: {"id"}, None se nessuna. L'id manca finché non è importata."""
        if not self._to_correct:
            return None
        path, match_id = self._to_correct
        match_id = match_id or self.storage.file_matches().get(path)
        if not match_id and any(entry["file"] == path for entry in self.storage.rejected_files()):
            self.correction_opened()        # screenshot scartato: non diventerà mai una partita
            return None
        return {"id": match_id}

    def correction_opened(self):
        self._to_correct = None
        self.correction_requested.clear()

    def edit_match(self, match_id, values):
        match = self.storage.match(match_id)
        if match is None:
            raise ValueError("Partita non trovata")
        read = {key: match.get(key) for key in NAME_KEYS}
        for column in EDITABLE:
            if column.key in values:
                try:
                    match[column.key] = parse_value(column.key, values[column.key])
                except ValueError:
                    raise ValueError(f"{column.label}: {_EXPECTED.get(column.key, 'serve un numero')}") from None
        self.storage.save_match(match)
        # Un nick letto male e corretto qui vale come una correzione in Controlli: anche nelle altre partite e in
        # quelle future. Non un nome del tutto diverso: è un altro giocatore messo al suo posto, non un errore di lettura.
        for key, old in read.items():
            new = match.get(key)
            if old and new and old != new and similar(old, new):
                self._rename_everywhere(old, new)
        self.updater.start(only_sheet=True)

    def rename_player(self, old, new):
        """Corregge un nick in tutte le partite, anche future. Restituisce quante ne ha cambiate."""
        new = new.strip()
        if not new:
            raise ValueError("Scrivi il nickname corretto")
        if new == old:
            raise ValueError(f"{old} è già scritto così: modifica il nome prima di premere Correggi")
        if not any(old in (match.get(key) for key in NAME_KEYS) for match in self.storage.matches()):
            raise ValueError("Nickname non trovato: ricarica la pagina")
        changed = self._rename_everywhere(old, new)
        self.updater.start(only_sheet=True)
        return changed

    def _rename_everywhere(self, old, new):
        """Corregge il nick nelle partite salvate e lo ricorda per le letture future."""
        changed = [match for match in self.storage.matches() if rename(match, old, new)]
        for match in changed:
            self.storage.save_match(match)
        self.storage.save_rename(old, new)
        self._move_alias(old, new)
        return len(changed)

    def confirm_player(self, name, confirmed):
        """Segna che il nick è scritto giusto, oppure lo rimette fra quelli da controllare."""
        self.storage.save_nickname(name, name if confirmed else "")
        self.updater.start(only_sheet=True)

    def set_alias(self, name, alias):
        """Il soprannome da mostrare al posto del nickname; vuoto per toglierlo."""
        alias = alias.strip()
        taken = {match.get(key): match.get(key) for match in self.storage.matches() for key in NAME_KEYS}
        taken |= {other_alias: other for other, other_alias in self.storage.aliases().items()}
        if alias and taken.get(alias, name) != name:
            raise ValueError(f"{alias} è già il nome di un altro giocatore: scegline uno diverso")
        self.storage.save_alias(name, alias)
        self.updater.start(only_sheet=True)

    def set_account(self, name, ea_id):
        """Il nome dell'account EA di un compagno, se è diverso dal nickname; vuoto: il nickname."""
        try:
            damage.find_account(self.storage, name, ea_id.strip())
        except official.OfficialError as error:
            raise ValueError(str(error)) from error

    def track_account(self, name, tracked):
        """Se leggere i totali ufficiali del compagno, da cui arrivano i suoi danni."""
        self.storage.set_tracked(name, bool(tracked))

    def _move_alias(self, old, new):
        aliases = self.storage.aliases()
        if old in aliases:
            self.storage.save_alias(old, "")
            self.storage.save_alias(new, aliases.get(new, aliases[old]))

    def save_config(self, values):
        self.config.update(values)
        config_module.save(self.config)
        self.capturer.apply()
        self.tray.apply()
        self.updater.start()

    def set_language(self, language):
        """La lingua scelta nella pagina, per gli avvisi che compaiono sullo schermo del gioco."""
        if language in MESSAGES and language != self.config.language:
            self.config.language = language
            config_module.save(self.config)

    def set_ranked_points(self, at, points):
        """Gli RP letti nel gioco in un momento (AAAA-MM-GGTHH:MM): da lì l'interfaccia ricalcola rank e RP.
        Senza valore la lettura si toglie."""
        try:
            datetime.strptime(at, "%Y-%m-%dT%H:%M")
        except (TypeError, ValueError):
            raise ValueError("Scegli il giorno e l'ora in cui hai letto gli RP") from None
        text = str(points).strip().replace(".", "")
        if text and not text.isdigit():
            raise ValueError("Scrivi gli RP che vedi nel gioco, per esempio 3100")
        self.storage.save_ranked_points(at, int(text) if text else None)
        self.updater.start(only_sheet=True)

    def restore_from_sheet(self):
        """Recupera le partite che sono solo nel foglio. Restituisce quante ne ha aggiunte."""
        if not self.config.sheet_script_url:
            raise ValueError("Prima collega il foglio Google e premi Salva e aggiorna")
        try:
            return self.updater.restore()
        except sheet_client.SheetError as error:
            raise ValueError(str(error)) from error

    def update_program(self):
        """Installa la versione nuova e chiede il riavvio. Restituisce False se c'era già l'ultima."""
        installed = self.updater.install_program()
        problem = updates.status()["problem"]
        if problem:
            raise ValueError(f"Aggiornamento non riuscito: {problem}. Riprova, oppure chiudi il programma e riaprilo")
        if installed:
            self.restart_requested.set()
        return installed

    def choose_folder(self):
        """Finestra di Windows per scegliere la cartella (in un processo a parte)."""
        result = subprocess.run(
            [sys.executable, "-c", _FOLDER_DIALOG, self.config.screenshots_dir],
            capture_output=True, encoding="utf-8", check=True)
        return result.stdout

    def open_screenshots_dir(self):
        """Apre in Esplora file la cartella salvata nelle impostazioni, non una scelta dalla pagina."""
        folder = Path(self.config.screenshots_dir)
        if not self.config.screenshots_dir or not folder.is_dir():
            raise ValueError("La cartella non esiste su questo PC")
        os.startfile(folder)

    def show_file(self, file):
        """Apre la cartella con lo screenshot selezionato. file: id della partita o percorso di un file
        non riconosciuto. Solo file già noti: la pagina non può far aprire altro."""
        rejected = {entry["file"] for entry in self.storage.rejected_files()}
        path = file if file in rejected else self.storage.match_path(file)
        if path is None:
            raise ValueError("Il file non è più su questo PC")
        subprocess.run(f'explorer /select,"{path}"')     # Esplora file restituisce sempre 1: non è un errore

    def accept_retake(self, path):
        """L'unione di uno screenshot rifatto è giusta: non compare più in Controlli."""
        self.storage.accept_retake(path)

    def split_retake(self, path):
        """Lo screenshot unito alla partita di un altro diventa una partita sua; l'altra torna com'era."""
        retakes = self.storage.retakes()
        retake = next((entry for entry in retakes if entry["path"] == path), None)
        current = retake and self.storage.match(retake["match_id"])
        if current is None:
            raise ValueError("Partita non trovata: ricarica la pagina")
        later = [entry for entry in retakes[retakes.index(retake) + 1:] if entry["match_id"] == retake["match_id"]]
        if later:       # la partita di prima non comprende quello unito dopo: andrebbe perso
            raise ValueError(f"Dopo questo screenshot alla stessa partita è stato unito {Path(later[-1]['path']).name}: "
                             "separa prima quello")
        if self.storage.match(retake["new_id"]):
            raise ValueError("Questo screenshot è già una partita")
        file = Path(path)
        date, hour = played_at(file) if file.exists() else (current.get("date"), current.get("time"))
        self.storage.split_retake(path, *separated(retake, current, date, hour, file.name))
        self.updater.start(only_sheet=True)

    def delete_unused_files(self):
        """Sposta nel Cestino i file non usati, solo quelli elencati in Controlli. Restituisce quanti."""
        files = [entry["file"] for entry in self.storage.rejected_files()]
        recycle_bin.move_to_recycle_bin(files)
        return len(files)

    def sheet_script(self):
        return sheet_client.script_for(self.config.sheet_token)


def _yield_to_game():
    """Il lavoro in sottofondo cede processore, disco e memoria al gioco: priorità bassa, solo per questo thread
    (il tasto rapido e lo screenshot restano pronti)."""
    _kernel32.SetThreadPriority(_kernel32.GetCurrentThread(), THREAD_MODE_BACKGROUND_BEGIN)


class Updater:
    """Esegue importazione e sincronizzazione in sottofondo, una alla volta."""

    def __init__(self, config, storage):
        self._config, self._storage = config, storage
        self._lock = threading.Lock()           # protegge richieste e stato
        self._working = threading.Lock()        # un solo lavoro alla volta sui dati
        self._requested = None      # None, "sheet" oppure "all"
        self.status = {"running": False, "text": "", "errors": []}
        self.script_outdated = False        # lo script nel foglio va sostituito
        # Screenshot nella cartella e spazio occupato: si contano a ogni importazione, non a ogni richiesta della pagina
        self.folder = None

    def start(self, only_sheet=False):
        with self._lock:
            if self._requested != "all":
                self._requested = "sheet" if only_sheet else "all"
            if self.status["running"]:
                return          # il lavoro in corso ripartirà con la nuova richiesta
            self.status = {"running": True, "text": "Avvio…", "errors": []}
        threading.Thread(target=self._run, daemon=True).start()

    def restore(self):
        """Aspetta il lavoro in corso, poi recupera dal foglio le partite mancanti."""
        with self._working:
            return self._sync_sheet(restore=True)

    def install_program(self):
        """Aspetta il lavoro in corso: il riavvio lo interromperebbe."""
        with self._working:
            return updates.install_latest()

    def watch(self, stopped):
        """Legge i totali ufficiali a intervalli, per registrare le partite una per volta mentre si gioca."""
        _yield_to_game()
        while not stopped.wait(WATCH_SECONDS):
            try:
                with self._working:
                    if self._official():
                        self._sync_sheet()
            except Exception:       # senza rete si riprova al giro dopo; gli errori li mostra "Aggiorna"
                pass

    def _run(self):
        _yield_to_game()
        while True:
            with self._lock:
                requested, self._requested = self._requested, None
                if requested is None:
                    self.status = {**self.status, "running": False}
                    return
                self.status = {**self.status, "errors": []}
            with self._working:
                if requested == "all":
                    self._step(self._import)
                    self._step(self._official)
                else:
                    self.status["text"] = "Modifiche salvate"
                self._step(self._merge_duplicates)
                self._step(self._sync_sheet)

    def _step(self, action):
        try:
            action()
        except Exception as error:      # un passo fallito non deve bloccare gli altri
            self.status["errors"].append(str(error))

    def _import(self):
        def progress(done, total):
            self.status["text"] = f"Lettura screenshot {done + 1} di {total}…"

        def retakes():
            return len(self._storage.retakes())

        self.status["text"] = "Ricerca di nuovi screenshot…"
        before = retakes()
        try:
            added = import_folder(
                self._config.screenshots_dir, self._storage, self._config.nickname, progress)
        finally:
            self.folder = folder_usage(self._config.screenshots_dir)
        self.status["text"] = {0: "Nessuna nuova partita", 1: "1 nuova partita"}.get(added, f"{added} nuove partite")
        joined = retakes() - before
        if joined:
            self.status["text"] += (", 1 screenshot unito a un'altra partita: controlla in Controlli" if joined == 1
                                    else f", {joined} screenshot uniti ad altre partite: controlla in Controlli")
        self._fix_old_casual()

    def _fix_old_casual(self):
        text = self.status["text"]

        def progress(done, total):
            self.status["text"] = f"Ricerca delle partite Casual fra le Quad: {done + 1} di {total}…"

        try:
            fixed = old_casual.fix(self._storage, progress)
        finally:
            self.status["text"] = text
        if fixed:
            self.status["text"] += (", 1 partita Quad riconosciuta come Casual" if fixed == 1
                                    else f", {fixed} partite Quad riconosciute come Casual")

    def _merge_duplicates(self):
        merged = len(merge_duplicates(self._storage))
        if merged:
            self.status["text"] += f", {merged} {'doppia unita' if merged == 1 else 'doppie unite'}"

    def _sync_sheet(self, restore=False):
        if not self._config.sheet_script_url:
            self.script_outdated = False
            return 0
        client = sheet_client.SheetClient(self._config.sheet_script_url, self._config.sheet_token)
        try:
            return sheets.synchronize(
                client, self._storage, self._config.nickname, restore, self._config.teammate_damage)
        finally:
            self.script_outdated = client.outdated

    def _official(self):
        """Restituisce quante partite nuove o completate con i danni ha registrato."""
        me = str(self._config.nucleus_id)
        players = damage.players(self._config, self._storage) if me else {}
        answers = official.update_snapshot(self._config, self._storage, sorted(set(players) - {me}))
        added = 0
        if answers:
            added += recorder.record(answers[me], self._config.nucleus_id, self._storage)
            damage.record(answers, players, self._storage)
        # Anche senza una lettura nuova: lo screenshot di una partita può arrivare dopo i suoi totali
        added += recorder.complete_screenshots(self._storage, self._config.nickname)
        return added + damage.fill(self._storage)
