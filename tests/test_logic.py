import copy
import json
import os
import re
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from bfstats import damage, official, recorder, sheet_client, sheets
from bfstats.app import App
from bfstats.checks import find_issues, small_squad
from bfstats.columns import COLUMNS, CONFIRMED, Column, MULTIPLAYER_MODES, PLAYER_NUMBERS, RANKED, SQUAD_SIZE, parse_value
from bfstats.config import Config
from bfstats.importer import import_folder, played_at
from bfstats.names import NameBook, rename, skeleton
from bfstats.presence import Presence
from bfstats.reading.reader import NotAMatchScreenshot
from bfstats.server import create_server
from bfstats.sheet_backup import OTHER_MATCHES
from bfstats.storage import Storage


def make_match(match_id="p-1", mode="Duo", **changes):
    match = {
        "id": match_id, "date": "2026-01-02", "time": "15:00", "mode": mode, "map": "Fort Lyndon",
        "duration": "20:10", "placement": 1, "squad_kills": 5, "squad_damage": 1000, "file": "a.png",
    }
    for slot, (name, kills) in enumerate((("Io", 3), ("Amico", 2)), start=1):
        match.update({
            f"p{slot}_name": name, f"p{slot}_level": 10, f"p{slot}_score": 100 * slot,
            f"p{slot}_kills": kills, f"p{slot}_deaths": 0, f"p{slot}_assists": 1,
            f"p{slot}_highlight": "Headshot kills", f"p{slot}_highlight_value": 2,
        })
    return {**match, **changes}


def multiplayer_match(match_id="m-1", **changes):
    """Una partita di Rush: quattro giocatori, il risultato e nessun piazzamento né totale di squadra."""
    match = make_match(match_id, mode="Rush", placement=None, squad_kills=None, squad_damage=None, outcome="Vittoria")
    for slot in (3, 4):
        match.update({key.replace("p2_", f"p{slot}_"): value for key, value in match.items() if key.startswith("p2_")})
        match[f"p{slot}_name"] = f"Altro {slot}"
    return {**match, **changes}


def messages(*matches, my_name="Io"):
    return {key: [i["message"] for i in issues] for key, issues in find_issues(matches, my_name).items()}


class ChecksTest(unittest.TestCase):
    def test_complete_match_has_no_issues(self):
        self.assertEqual(messages(make_match()), {})

    def test_a_screenshot_with_the_weapons_gives_one_message(self):
        blank = {f"p{slot}_{field}": None for slot in (1, 2, 3, 4)
                 for field in ("score", "kills", "deaths", "assists", "highlight", "highlight_value")}
        [message] = messages(multiplayer_match(**blank))["m-1"]
        self.assertIn('premi F ("View stats")', message)

    def test_missing_value_wrong_total_and_wrong_player(self):
        self.assertEqual(messages(make_match(p2_deaths=None)), {"p-1": ["Manca: Morti compagno 1"]})
        self.assertIn("fanno 5, il totale è 9", messages(make_match(squad_kills=9))["p-1"][0])
        self.assertIn("non Altro", messages(make_match(), my_name="Altro")["p-1"][0])

    def test_quad_with_two_players_is_incomplete(self):
        """Se le kill dei presenti non fanno il totale di squadra, mancano davvero dei giocatori."""
        found = messages(make_match(mode="Quad", squad_kills=9))["p-1"]
        self.assertIn("Manca il giocatore 3 su 4", found)
        self.assertIn("Manca il giocatore 4 su 4", found)

    def test_smaller_squad_is_fine_when_the_kills_add_up(self):
        """Un compagno uscito o crashato: nella schermata ci sono solo tre schede, e i totali tornano."""
        self.assertEqual(messages(make_match(mode="Quad")), {})

    def test_trio_has_three_players(self):
        self.assertEqual(messages(make_match(mode="Trio")), {})       # il terzo è crashato
        self.assertEqual(messages(make_match(mode="Trio", squad_kills=9))["p-1"][-1], "Manca il giocatore 3 su 3")

    def test_ranked_is_a_known_quad(self):
        self.assertEqual(messages(make_match(mode="Ranked")), {})
        self.assertIn("Manca il giocatore 4 su 4", messages(make_match(mode="Ranked", squad_kills=9))["p-1"])
        self.assertIn("Modalità non riconosciuta", messages(make_match(mode="Ranked Royale"))["p-1"][0])

    def test_confirmed_match_has_no_issues(self):
        self.assertEqual(messages(make_match(squad_kills=9, confirmed="Sì")), {})

    def test_multiplayer_has_a_result_instead_of_placement_and_totals(self):
        self.assertEqual(messages(multiplayer_match()), {})
        self.assertEqual(messages(multiplayer_match(outcome=None)), {"m-1": ["Manca: Risultato"]})

    def test_multiplayer_squad_can_have_fewer_players(self):
        """Senza totale di squadra le schede lette sono tutta la squadra: tre giocatori non sono un errore."""
        empty = {f"p4_{field}": None for field in (
            "name", "level", "score", "kills", "deaths", "assists", "highlight", "highlight_value")}
        three = multiplayer_match(**empty)
        self.assertEqual(messages(three), {})
        self.assertEqual(small_squad(three), 3)
        self.assertEqual(small_squad(multiplayer_match()), 0)
        self.assertEqual(small_squad(make_match(mode="Quad")), 0)      # le battle royale hanno il loro controllo

    def test_a_name_in_another_script_is_not_missing(self):
        """Riconosciuto come cinese, giapponese o coreano ma non leggibile: non c'è nulla da correggere."""
        self.assertEqual(messages(make_match(p2_name=None)), {"p-1": ["Manca: Nickname compagno 1"]})
        self.assertEqual(messages(make_match(p2_name=None, foreign_names="2")), {})
        self.assertEqual(messages(multiplayer_match(p3_name=None, p4_name=None, foreign_names="3, 4")), {})
        # Il resto della scheda serve comunque
        self.assertEqual(messages(make_match(p2_name=None, p2_kills=None, foreign_names="2")),
                         {"p-1": ["Manca: Kill compagno 1"]})


class LevelTest(unittest.TestCase):
    def test_a_level_out_of_the_players_history(self):
        """Il livello di un giocatore può solo salire: si segnala la lettura fuori posto, non le altre."""
        levels = (49, 491, 50, 37, 51)
        games = [make_match(f"p-{day}", date=f"2026-01-0{day}", p2_level=level) for day, level in enumerate(levels, 1)]
        self.assertEqual(messages(*games), {
            "p-2": ["Il livello 491 di Amico non torna con le sue altre partite"],
            "p-4": ["Il livello 37 di Amico non torna con le sue altre partite"],
        })

    def test_level_one_is_always_reported(self):
        self.assertEqual(messages(make_match(p2_level=1)),
                         {"p-1": ["Livello 1 per il giocatore 2: probabilmente è letto male"]})
        self.assertEqual(messages(make_match(p2_level=1, confirmed="Sì")), {})

    def test_old_levels_are_read_again_from_the_screenshot(self):
        """Gli screenshot importati prima della correzione si rileggono una volta: cambiano solo i livelli, anche
        se la partita è stata corretta a mano ed è collegata con un altro id."""
        with tempfile.TemporaryDirectory() as folder:
            shots = Path(folder) / "screen"
            shots.mkdir()
            path = shots / "1.png"
            path.write_bytes(b"mio")
            storage = Storage(Path(folder) / "test.db")
            storage.save_match(make_match("p-altro", p1_level=1, p2_level=1, squad_damage=9999, p2_name="Corretto"))
            storage.save_file(str(path), f"{path.stat().st_size}-{int(path.stat().st_mtime)}", "p-altro")
            with patch("bfstats.importer.read_match",
                       side_effect=lambda path: make_match(p1_level=300, p2_level=45)) as read:
                self.assertEqual(import_folder(shots, storage, "Io"), 0)
                self.assertEqual(import_folder(shots, storage, "Io"), 0)
                self.assertEqual(read.call_count, 1)
            [match] = storage.matches()
        self.assertEqual((match["p1_level"], match["p2_level"]), (300, 45))
        self.assertEqual((match["squad_damage"], match["p2_name"]), (9999, "Corretto"))


class NamesTest(unittest.TestCase):
    def test_lookalike_names_become_the_known_one(self):
        book = NameBook([{"p2_name": "TRI_91"}], my_name="Erthie")
        match = {"p1_name": "Frthie", "p2_name": "TRl 9I", "p3_name": "Nuovo"}
        book.apply(match)
        self.assertEqual(match, {"p1_name": "Erthie", "p2_name": "TRI_91", "p3_name": "Nuovo"})
        self.assertEqual(skeleton("AQUA"), skeleton("AOUA"))       # la coda della Q si perde

    def test_someone_else_is_not_renamed_to_me(self):
        match = {"p1_name": "Completamente"}
        NameBook([], my_name="Erthie").apply(match)
        self.assertEqual(match["p1_name"], "Completamente")

    def test_i_am_always_the_first_player(self):
        match = {"p1_name": "Amico", "p1_kills": 2, "p3_name": "Erthie", "p3_kills": 7}
        NameBook([], my_name="Erthie").apply(match)
        self.assertEqual((match["p1_name"], match["p1_kills"]), ("Erthie", 7))
        self.assertEqual((match["p3_name"], match["p3_kills"]), ("Amico", 2))

    def test_a_name_in_another_script_follows_its_player(self):
        """Lo screenshot di un compagno con il nome in cinese: lui va al posto 3, e con lui l'indicazione."""
        match = {"p1_name": None, "p1_kills": 2, "p3_name": "Erthie", "p3_kills": 7, "foreign_names": "1, 4"}
        NameBook([], my_name="Erthie").apply(match)
        self.assertEqual(match["foreign_names"], "3, 4")
        self.assertEqual((match["p3_name"], match["p3_kills"]), (None, 2))

    def test_a_teammate_with_a_similar_name_is_not_me(self):
        """Lo screenshot di un compagno dello stesso clan: il suo nick somiglia al mio, ma io sono in un'altra scheda."""
        match = {"p1_name": "Team_Rossi", "p1_kills": 2, "p2_name": "Team_Bossi", "p2_kills": 7}
        NameBook([], my_name="Team_Bossi").apply(match)
        self.assertEqual(match, {"p1_name": "Team_Bossi", "p1_kills": 7, "p2_name": "Team_Rossi", "p2_kills": 2,
                                 **{key: None for key in match if key not in (
                                     "p1_name", "p1_kills", "p2_name", "p2_kills")}})

    def test_names_corrected_by_hand_are_remembered(self):
        with tempfile.TemporaryDirectory() as folder:
            storage = Storage(Path(folder) / "test.db")
            storage.save_rename("Marco", "Mirco")
            storage.save_rename("Mirco", "Mirko")
            match = {"p1_name": "Erthie", "p2_name": "Marco", "p3_name": "Mirco"}
            NameBook([{"p2_name": "Marco"}], "Erthie", storage.renames()).apply(match)
            self.assertEqual((match["p2_name"], match["p3_name"]), ("Mirko", "Mirko"))
            storage.save_rename("Mirko", "Mirco")       # ci si può ripensare
            self.assertEqual(storage.renames(), {"Mirko": "Mirco", "Marco": "Mirco", "Mirco": "Mirco"})

    def test_taught_names_are_recognised_with_a_few_errors(self):
        taught = {"Silvestr084": "Silvestro84", "Bruno300": "Bruno300", "Nino": "Nino", "Player123": "Player123"}
        match = {"p1_name": "Erthie", "p2_name": "ilvestr084", "p3_name": "Bruno3@O", "p4_name": "Nini"}
        NameBook([], "Erthie", taught).apply(match)
        self.assertEqual(match, {"p1_name": "Erthie", "p2_name": "Silvestro84", "p3_name": "Bruno300",
                                 "p4_name": "Nini"})        # sotto le 5 lettere deve essere letto giusto
        # Un numero diverso è un altro giocatore; e nella stessa partita non ci sono due volte lo stesso
        for read in ({"p2_name": "Player124"}, {"p2_name": "Player123", "p3_name": "Player12"}):
            with self.subTest(read):
                match = dict(read)
                NameBook([], "Erthie", taught).apply(match)
                self.assertEqual(match["p2_name"], read["p2_name"])
                self.assertEqual(match.get("p3_name"), read.get("p3_name"))

    def test_the_same_number_allows_one_more_error(self):
        """Due errori in un nick di 7 lettere: si accettano solo se il numero finale è lo stesso."""
        taught = {"Lupo_29": "Lupo_29", "Lupone": "Lupone"}
        for read, expected in (("Ruo 29", "Lupo_29"), ("Ruo_28", "Ruo_28"), ("Ruone", "Ruone")):
            with self.subTest(read):
                match = {"p1_name": "Erthie", "p2_name": read}
                NameBook([], "Erthie", taught).apply(match)
                self.assertEqual(match["p2_name"], expected)

    def test_rename(self):
        match = {"p2_name": "a", "p3_name": "b"}
        self.assertTrue(rename(match, "a", "c"))
        self.assertFalse(rename(match, "zzz", "c"))
        self.assertEqual(match, {"p2_name": "c", "p3_name": "b"})


class PlayedAtTest(unittest.TestCase):
    def played(self, name, modified):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / name
            path.touch()
            stamp = datetime.fromisoformat(modified).timestamp()
            os.utime(path, (stamp, stamp))
            return played_at(path)

    def test_minutes_come_from_the_file_only_if_coherent(self):
        name = "3 - 2026-12-13 - 16h.png"
        self.assertEqual(self.played(name, "2026-12-13T16:06"), ("2026-12-13", "16:06"))
        self.assertEqual(self.played(name, "2026-12-20T10:30"), ("2026-12-13", "16:00"))
        self.assertEqual(self.played("altro.png", "2026-12-20T10:30"), ("2026-12-20", "10:30"))

    def test_full_time_in_the_name_wins(self):
        """Gli screenshot salvati dal gioco hanno data e ora complete nel nome."""
        name = "Battlefield_6_Screenshot_2026.12.15_-_18.41.16.76.webp"
        self.assertEqual(self.played(name, "2026-12-20T10:30"), ("2026-12-15", "18:41"))


class ImportTest(unittest.TestCase):
    """Due screenshot della stessa partita: il mio, incompleto, e quello di un amico."""

    def test_friend_screenshot_completes_mine(self):
        def blocks(*names):
            return {f"p{slot}_{field}": make_match()[f"p{1 if name == 'Io' else 2}_{field}"]
                    for slot, name in enumerate(names, start=1)
                    for field in ("name", "level", "score", "kills", "deaths", "assists")}

        common = {"mode": "Duo", "map": "Fort Lyndon", "duration": "20:10", "placement": 1}
        mine = {**common, "squad_kills": None, "squad_damage": None, **blocks("Io", "Amico")}
        friend = {**common, "squad_kills": 5, "squad_damage": 1000, **blocks("Amico", "Io")}
        with tempfile.TemporaryDirectory() as folder:
            shots = Path(folder) / "screen"
            shots.mkdir()
            (shots / "1.png").write_bytes(b"mio")
            (shots / "2.png").write_bytes(b"amico")
            storage = Storage(Path(folder) / "test.db")
            with patch("bfstats.importer.read_match", side_effect=[mine, friend]) as read:
                self.assertEqual(import_folder(shots, storage, "Io"), 1)
                self.assertEqual(import_folder(shots, storage, "Io"), 0)
                self.assertEqual(read.call_count, 2)
            [match] = storage.matches()
        self.assertEqual((match["squad_kills"], match["p1_name"], match["file"]), (5, "Io", "1.png"))

    def test_rejected_files_are_read_again_by_a_new_reader(self):
        with tempfile.TemporaryDirectory() as folder:
            shots = Path(folder) / "screen"
            shots.mkdir()
            (shots / "1.png").write_bytes(b"altro")
            (shots / "2.png").write_bytes(b"vecchio")
            storage = Storage(Path(folder) / "test.db")
            # Scartato da una versione che non scriveva la versione del lettore
            old = shots / "2.png"
            storage.save_file(str(old), f"{old.stat().st_size}-{int(old.stat().st_mtime)}", error="no")
            with patch("bfstats.importer.read_match", side_effect=NotAMatchScreenshot("no")) as read:
                import_folder(shots, storage, "Io")
                self.assertEqual(read.call_count, 2)
                import_folder(shots, storage, "Io")
                self.assertEqual(read.call_count, 2)
                with patch("bfstats.importer.READER_VERSION", 99):
                    import_folder(shots, storage, "Io")
                self.assertEqual(read.call_count, 4)

    def test_a_match_without_me_is_not_used(self):
        """Lo screenshot di una partita in cui l'utente non c'era resta fuori, in Controlli con il motivo. Se il
        nickname nelle impostazioni era sbagliato, una volta corretto lo screenshot viene riletto e usato."""
        with tempfile.TemporaryDirectory() as folder:
            shots = Path(folder) / "screen"
            shots.mkdir()
            (shots / "1.png").write_bytes(b"amico")
            storage = Storage(Path(folder) / "test.db")
            with patch("bfstats.importer.read_match", side_effect=lambda path: make_match()):
                self.assertEqual(import_folder(shots, storage, "Nessuno"), 0)
                self.assertEqual(import_folder(shots, storage, "Nessuno"), 0)
                [rejected] = storage.rejected_files()
                self.assertIn("non c'è Nessuno", rejected["error"])
                self.assertEqual(import_folder(shots, storage, "Amico"), 1)
            self.assertEqual(storage.matches()[0]["p1_name"], "Amico")
            self.assertEqual(storage.rejected_files(), [])


class FakeSheet(sheet_client.SheetClient):
    """Risponde come google/Code.gs, tenendo le tabelle in memoria."""

    def __init__(self):
        super().__init__("https://script.google.com/macros/s/prova/exec", "")
        self.tables, self.labels, self.writes = {"Partite": {}}, {}, 0

    @property
    def rows(self):
        return self.tables["Partite"]

    def _call(self, action, **request):
        if action == "read":
            return {"tables": {name: self._values(name) for name in request["sheets"]}}
        name = request["sheet"]
        keys = [column["key"] for column in request["columns"]]
        self.writes += 1
        self.labels[name] = [column["label"] for column in request["columns"]]
        table = self.tables.setdefault(name, {})
        table.update({row[0]: dict(zip(keys, row)) for row in request["rows"]})
        for match_id in request["deleted"]:
            del table[match_id]
        return {"ok": True}

    def _values(self, name):
        rows = list(self.tables.get(name, {}).values())
        if name not in self.labels:
            return []
        keys = list(rows[0]) if rows else ["id"]
        return [keys, self.labels[name], *(list(row.values()) for row in rows)]


class SheetSyncTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.storage = Storage(Path(folder.name) / "test.db")
        self.storage.save_match(make_match())
        self.sheet = FakeSheet()
        self.sync()

    def sync(self):
        sheets.synchronize(self.sheet, self.storage, "Io")

    def test_second_sync_writes_nothing(self):
        self.sync()
        self.assertEqual(self.sheet.writes, 2)      # quelle della prima: Partite e Impostazioni

    def test_correction_in_the_sheet_comes_back(self):
        self.sheet.rows["p-1"].update(p2_kills="4", squad_kills="7")
        self.sync()
        self.assertEqual(self.storage.match("p-1")["p2_kills"], 4)
        self.assertEqual(self.sheet.rows["p-1"]["check"], "OK")

    def test_program_wins_when_both_changed(self):
        self.storage.save_match(make_match(map="Programma"))
        self.sheet.rows["p-1"]["map"] = "Foglio"
        self.sync()
        self.assertEqual(self.storage.match("p-1")["map"], "Programma")
        self.assertEqual(self.sheet.rows["p-1"]["map"], "Programma")

    def test_text_in_a_number_cell_is_ignored(self):
        self.sheet.rows["p-1"]["p1_kills"] = "boh"
        self.sync()
        self.assertEqual(self.sheet.rows["p-1"]["p1_kills"], "3")

    def test_row_deleted_from_the_sheet_is_written_again(self):
        self.sheet.rows.clear()
        self.sync()
        self.assertEqual(list(self.sheet.rows), ["p-1"])


class RestoreTest(unittest.TestCase):
    """Un PC nuovo, senza dati, collegato al foglio di quello vecchio."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.old, self.new = (Storage(Path(folder.name) / f"{name}.db") for name in ("old", "new"))
        self.sheet = FakeSheet()
        self.old.save_match(make_match(p2_deaths=None))
        self.old.save_match(make_match("p-2", duration="9:59", placement=7, p1_score=1, p2_score=2))
        sheets.synchronize(self.sheet, self.old, "Io")

    def restore(self):
        return sheets.synchronize(self.sheet, self.new, "Io", restore=True)

    def test_every_value_comes_back(self):
        before = copy.deepcopy(self.sheet.rows)
        self.assertEqual(self.restore(), 2)
        for old, new in zip(self.old.matches(), self.new.matches(), strict=True):
            for column in COLUMNS:
                if column.key != "check":       # calcolata, non salvata
                    self.assertEqual(new.get(column.key), old.get(column.key), column.key)
        self.assertEqual((self.sheet.rows, self.sheet.writes), (before, 2))     # foglio intatto (Partite e Impostazioni)
        self.assertEqual(self.restore(), 0)

    def test_normal_sync_restores_nothing(self):
        sheets.synchronize(self.sheet, self.new, "Io")
        self.assertEqual(self.new.matches(), [])
        self.assertEqual(len(self.sheet.rows), 2)

    def test_local_matches_are_kept_and_not_repeated(self):
        self.new.save_match(make_match("p-9", map="Corretta qui"))      # è p-1, letta da un altro file
        self.assertEqual(self.restore(), 1)
        self.assertEqual(sorted(match["id"] for match in self.new.matches()), ["p-1", "p-2"])

    def test_the_button_explains_what_went_wrong(self):
        app = App(Config(nickname="Io"), self.new)
        with self.assertRaisesRegex(ValueError, "Prima collega"):
            app.restore_from_sheet()
        # Il token non va a indirizzi che non sono di Google
        app.config.sheet_script_url = "https://example.invalid/exec"
        with patch("urllib.request.urlopen") as urlopen:
            with self.assertRaisesRegex(ValueError, "deve iniziare con https://script.google.com/"):
                app.restore_from_sheet()
        urlopen.assert_not_called()
        app.config.sheet_script_url = "https://script.google.com/macros/s/prova/exec"
        with patch("urllib.request.urlopen", side_effect=OSError("rete")):
            with self.assertRaisesRegex(ValueError, "non raggiungibile"):
                app.restore_from_sheet()
        # Google risponde ma rifiuta (script non autorizzato): si rimanda alla guida
        refused = HTTPError(app.config.sheet_script_url, 403, "Forbidden", {}, None)
        with patch("urllib.request.urlopen", side_effect=refused):
            with self.assertRaisesRegex(ValueError, r"rifiutato la richiesta \(403\): ricontrolla i passaggi"):
                app.restore_from_sheet()


class FormulaTest(unittest.TestCase):
    """Un testo che sembra una formula arriva al foglio come testo, e non viene riscritto a ogni sincronizzazione."""

    def test_text_that_looks_like_a_formula_stays_text(self):
        table = sheet_client.Table("Prova", [column for column in COLUMNS if column.key in ("id", "map", "p1_kills")])
        row = {"id": "p-1", "map": '=IMPORTDATA("https://example.invalid")', "p1_kills": -1}
        self.assertEqual(table.written(row), ["p-1", '\'=IMPORTDATA("https://example.invalid")', "-1"])
        client = sheet_client.SheetClient("https://script.google.com/macros/s/prova/exec", "token")
        with patch.object(client, "_call") as call:
            client.write_changes(table, [row], {"p-1": dict(zip(["id", "map", "p1_kills"], table.cells(row)))})
        call.assert_not_called()


class PositionalSheet(sheet_client.SheetClient):
    """Come google/Code.gs: scrive le celle per posizione e non toglie mai colonne."""

    def __init__(self, values):
        super().__init__("https://script.google.com/macros/s/prova/exec", "")
        self.values, self.writes = values, 0       # chiavi, intestazioni, righe

    def _call(self, action, **request):
        if action == "read":
            return {"tables": {name: copy.deepcopy(self.values) for name in request["sheets"]}}
        self.writes += 1
        width = len(request["columns"])
        self.values[0][:width] = [column["key"] for column in request["columns"]]
        self.values[1][:width] = [column["label"] for column in request["columns"]]
        lines = {line[0]: line for line in self.values[2:]}
        for cells in request["rows"]:
            if cells[0] in lines:
                lines[cells[0]][:width] = cells
            else:
                self.values.append(list(cells))
        return {"ok": True}


class RemovedColumnTest(unittest.TestCase):
    """Una colonna tolta dal programma sposta quelle dopo: il foglio si riscrive e la colonna in più si svuota."""

    def test_columns_after_a_removed_one_are_rewritten(self):
        table = sheet_client.Table("Prova", [Column(key, key.upper(), "text") for key in ("id", "a", "b", "c")])
        sheet = PositionalSheet([["id", "a", "tolta", "b", "c", ""], ["ID", "A", "TOLTA", "B", "C", "Note mie"],
                                 ["p-1", "1", "9", "2", "3", "mia"], ["p-2", "4", "9", "5", "6", ""]])
        rows = [{"id": "p-1", "a": "1", "b": "2", "c": "3"}, {"id": "p-2", "a": "4", "b": "5", "c": "6"}]
        remote = sheet.read([table])["Prova"]
        self.assertEqual(remote["p-1"]["c"], "3")
        sheet.write_changes(table, rows, remote)
        self.assertEqual(sheet.values, [["id", "a", "b", "c", "", ""], ["ID", "A", "B", "C", "", "Note mie"],
                                        ["p-1", "1", "2", "3", "", "mia"], ["p-2", "4", "5", "6", "", ""]])
        sheet.write_changes(table, rows, sheet.read([table])["Prova"])
        self.assertEqual(sheet.writes, 1)      # poi non c'è più niente da scrivere


class SheetBackupTest(unittest.TestCase):
    """Nickname controllati e totali ufficiali passano da un PC all'altro tramite il foglio."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.old, self.new = (Storage(Path(folder.name) / f"{name}.db") for name in ("old", "new"))
        self.sheet = FakeSheet()

    def sync(self, *storages):
        for storage in storages:
            sheets.synchronize(self.sheet, storage, "Io")

    def test_checked_nicknames_reach_the_new_computer(self):
        self.old.save_rename("Arnico", "Amico")
        self.new.save_match(make_match("p-9", p2_name="Arnico"))
        self.sync(self.old, self.new)
        self.assertEqual(self.new.renames(), {"Arnico": "Amico", "Amico": "Amico"})
        self.assertEqual(self.new.match("p-9")["p2_name"], "Amico")
        self.assertEqual({key: row["status"] for key, row in self.sheet.tables["Nickname"].items()},
                         {"Arnico": "Corretto", "Amico": "Confermato"})
        writes = self.sheet.writes
        self.sync(self.old, self.new)
        self.assertEqual(self.sheet.writes, writes)

    def test_the_latest_change_wins(self):
        self.old.save_nickname("Amico", "Amico", "2026-01-01T10:00:00")
        self.sync(self.old, self.new)
        self.new.save_nickname("Amico", "", "2026-01-02T10:00:00")
        self.sync(self.new, self.old, self.new)
        self.assertEqual((self.old.renames(), self.new.renames()), ({}, {}))
        self.assertEqual(self.sheet.tables["Nickname"]["Amico"]["status"], "Da controllare")

    def test_aliases_reach_the_other_computer_and_can_be_removed(self):
        self.old.save_alias("Amico", "Ami", "2026-01-01T10:00:00")
        self.sync(self.old, self.new)
        self.assertEqual(self.new.aliases(), {"Amico": "Ami"})
        self.new.save_alias("Amico", "", "2026-01-02T10:00:00")
        self.sync(self.new, self.old)
        self.assertEqual(self.old.aliases(), {})
        writes = self.sheet.writes
        self.sync(self.old, self.new)
        self.assertEqual(self.sheet.writes, writes)

    def test_ranked_points_reach_the_other_computer_and_can_be_removed(self):
        self.old.save_ranked_points("2026-12-16T21:30", 7302, "2026-12-16T21:31:00")
        self.sync(self.old, self.new)
        self.assertEqual(self.new.ranked_points(), [{"at": "2026-12-16T21:30", "points": 7302}])
        self.new.save_ranked_points("2026-12-16T21:30", None, "2026-12-17T10:00:00")
        self.sync(self.new, self.old)
        self.assertEqual(self.old.ranked_points(), [])
        self.assertEqual(self.sheet.tables["RP ranked"]["2026-12-16T21:30"]["points"], "")
        writes = self.sheet.writes
        self.sync(self.old, self.new)
        self.assertEqual(self.sheet.writes, writes)

    def test_official_history_keeps_the_last_reading_of_the_day(self):
        def totals(matches):
            return {"Season5": {"Quad": {"matches": matches, "wins": 2.0}}}
        self.old.save_snapshot("2026-01-01T10:00:00", totals(10))
        self.old.save_snapshot("2026-01-01T20:00:00", totals(12))
        self.old.save_snapshot("2026-01-02T20:00:00", totals(15))
        self.sync(self.old, self.new)
        self.assertEqual(self.new.snapshots(), [
            {"taken_at": "2026-01-01T20:00:00", "totals": totals(12)},
            {"taken_at": "2026-01-02T20:00:00", "totals": totals(15)}])
        writes = self.sheet.writes
        self.sync(self.old, self.new)
        self.assertEqual(self.sheet.writes, writes)

    def test_changed_headings_are_written_again(self):
        self.old.save_match(make_match())
        self.sync(self.old)
        self.sheet.labels["Partite"][9] = "Io"
        self.sync(self.old)
        self.assertEqual(self.sheet.labels["Partite"][9], "Il mio nickname")


class ScriptVersionTest(unittest.TestCase):
    """Lo script nel foglio non si aggiorna da solo: bisogna accorgersi che è vecchio."""

    def outdated_after(self, **answer):
        with tempfile.TemporaryDirectory() as folder:
            app = App(Config(sheet_script_url="https://script.google.com/macros/s/prova/exec"),
                      Storage(Path(folder) / "t.db"))
            with patch("urllib.request.urlopen") as urlopen:
                urlopen.return_value.__enter__.return_value.read.return_value = json.dumps(answer).encode()
                try:
                    app.restore_from_sheet()
                except ValueError:
                    pass
            return app.state()["script_outdated"]

    def test_only_an_old_script_is_reported(self):
        tables = {name: [] for name in ("Partite", "Nickname", "Soprannomi", "RP ranked", "Altre partite",
                                        "Totali ufficiali", "Impostazioni")}
        self.assertFalse(self.outdated_after(tables=tables, version=sheet_client.script_version()))
        self.assertTrue(self.outdated_after(tables=tables, version="vecchia"))
        self.assertTrue(self.outdated_after(error="qualcosa", version="vecchia"))

    def test_the_copied_script_contains_token_and_version(self):
        script = sheet_client.script_for("segreto")
        self.assertIn("'segreto'", script)
        self.assertIn(f"'{sheet_client.script_version()}'", script)
        self.assertNotIn("__", script)


class OfficialTest(unittest.TestCase):
    def test_totals_and_comparison(self):
        def answer(matches):
            scope = [{"name": "GameMode", "value": "GraniteDuo0"}, {"name": "Season", "value": "Season5"}]
            return {"playerStats": [{"categories": [{"catFields": [
                {"name": "played_match_total", "value": matches, "fields": scope},
                {"name": "played_match_total", "value": 999, "fields": scope[:1]},
            ]}]}]}

        snapshots = [
            {"taken_at": "2026-01-02T14:00:00", "totals": official.parse_totals(answer(10))},
            {"taken_at": "2026-01-02T18:00:00", "totals": official.parse_totals(answer(12))},
        ]
        result = official.compare(snapshots, [make_match(), make_match("p-2", date="2026-01-01")])
        self.assertEqual(result["modes"]["Duo"], {"official": 2, "screenshots": 1})
        self.assertIsNone(official.compare(snapshots[:1], []))
        self.assertEqual(official.parse_totals(answer(None)), {})       # un totale senza valore

    def test_wrong_user_gives_no_totals(self):
        self.assertEqual(official.parse_totals({"playerStats": [{"categories": [{"catName": "x"}]}]}), {})

    def find_user(self, page=b"", error=None, ea_id="Io & Co"):
        with patch("urllib.request.urlopen", side_effect=error) as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = page
            return official.find_user_id(ea_id), urlopen.call_args.args[0].full_url

    def test_user_number_from_the_ea_account_name(self):
        page = b'{"userId":"1","playerStatsSummary":{"playerTag":"io","userId":"42","platform":"x"}}'
        number, url = self.find_user(page)
        self.assertEqual(number, "42")
        self.assertTrue(url.endswith("/player-stats/Io%20%26%20Co"))

    def test_user_number_not_found(self):
        missing = HTTPError("", 404, "Not Found", None, None)
        for arguments, text in (
                ({"error": missing}, "Nessun giocatore"), ({"error": OSError("rete")}, "non risponde"),
                ({"page": b"<html>"}, "privato"), ({"ea_id": " "}, "Scrivi")):
            with self.subTest(text), self.assertRaisesRegex(ValueError, text):
                self.find_user(**arguments)


def official_answer(user="42", **modes):
    """La risposta di gametools.network: official_answer(Conquest0={"matches": 3, "kills": 20})."""
    names = {**recorder.COUNTS, **recorder.PLACINGS, **recorder.CONFIRMED_FIELDS, "damage": "Dmg_Dealt_Total",
             "vehicle_damage": "Dmg_Dealt_To_Veh_Total"}
    return {"playerStats": [{"player": {"nucleusId": user, "platformId": 1}, "categories": [{"catFields": [
        {"name": names[field], "value": float(value),
         "fields": [{"name": "GameMode", "value": mode}, {"name": "Season", "value": "Season5"}]}
        for mode, counts in modes.items() for field, value in counts.items()]}]}]}


class DamageTest(unittest.TestCase):
    """I danni di ogni giocatore, dalla crescita dei suoi totali fra due letture."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.storage = Storage(Path(folder.name) / "test.db")
        self.config = Config(nickname="Io", nucleus_id="42", teammate_damage=True)

    def read(self, time, **players):
        """read("15:30", **{"42": quad, "7": quad}): una lettura dei totali Quad di più giocatori. None: seguito, ma
        senza risposta."""
        answers = {user: official_answer(user, GraniteSquad0=counts) for user, counts in players.items() if counts}
        names = {"42": "Io", "7": "Amico"}
        return damage.record(answers, {user: names[user] for user in players}, self.storage,
                             datetime.fromisoformat(f"2026-01-02T{time}:00"))

    def test_one_match_between_readings_gives_its_damage(self):
        before = {"matches": 10, "damage": 20000, "kills": 30, "deaths": 10, "assists": 5}
        self.assertEqual(self.read("15:00", **{"42": before, "7": before}), 0)     # la prima è il punto di partenza
        mine = {**before, "matches": 11, "damage": 22500, "kills": 33, "assists": 6}
        his = {**before, "matches": 11, "damage": 21200, "kills": 32, "assists": 6}
        self.assertEqual(self.read("15:30", **{"42": mine, "7": his}), 2)
        self.assertEqual(self.read("15:35", **{"42": mine, "7": his}), 0)
        self.storage.save_match(make_match(mode="Quad", time="15:25"))
        self.storage.save_match(make_match("p-2", mode="Quad", time="15:10", p1_kills=9, p1_deaths=5, p2_kills=9, p2_deaths=5))   # un'altra

        self.storage.save_match(make_match("p-3", mode="Quad", time=None))      # senza orario non si abbina

        self.assertEqual(damage.fill(self.storage), 1)
        match = self.storage.match("p-1")
        self.assertEqual((match["p1_damage"], match["p2_damage"]), (2500, 1200))
        self.assertEqual(damage.fill(self.storage), 0)      # ogni partita una volta sola

    def test_battle_royale_damage_is_matched_with_confirmed_kills(self):
        before = {"matches": 10, "damage": 20000, "kills": 30, "confirmed_kills": 27, "deaths": 10, "assists": 5,
                  "confirmed_assists": 4}
        self.read("15:00", **{"42": before})
        self.read("15:30", **{"42": {**before, "matches": 11, "damage": 22500, "kills": 35, "confirmed_kills": 31,
                                     "deaths": 11, "assists": 7, "confirmed_assists": 5}})
        self.storage.save_match(make_match(mode="Quad", time="15:25", p1_kills=4, p1_deaths=1, p1_assists=1))
        self.assertEqual(damage.fill(self.storage), 1)
        self.assertEqual(self.storage.match("p-1")["p1_damage"], 2500)

    def test_vehicle_damage_is_not_kept(self):
        """I danni ai veicoli dei totali ufficiali non si usano, e quelli salvati prima si tolgono all'apertura."""
        before = {"matches": 10, "damage": 20000, "vehicle_damage": 500, "kills": 30, "deaths": 10, "assists": 5}
        self.read("15:00", **{"42": before})
        self.read("15:30", **{"42": {**before, "matches": 11, "damage": 22500, "vehicle_damage": 800, "kills": 33}})
        self.storage.save_match(make_match(mode="Quad", time="15:25"))
        self.storage.save_match(make_match("p-2", p2_vehicle_damage=300, p2_damage=1000))
        damage.fill(self.storage)
        self.assertEqual(self.storage.match("p-1")["p1_damage"], 2500)
        self.assertTrue(all("vehicle_damage" not in event for event in self.storage.damage_events()))
        self.storage.save_damage_event({"id": "vecchio", "until": "2026-01-01T10:00", "vehicle_damage": 300})
        reopened = Storage(self.storage._path)
        self.assertTrue(all("vehicle_damage" not in key for match in reopened.matches() for key in match))
        self.assertTrue(all("vehicle_damage" not in event for event in reopened.damage_events()))
        self.assertEqual(reopened.match("p-2")["p2_damage"], 1000)

    def test_two_matches_between_readings_are_not_split(self):
        before = {"matches": 10, "damage": 20000, "kills": 30, "deaths": 10, "assists": 5}
        self.read("15:00", **{"42": before})
        self.assertEqual(self.read("16:00", **{"42": {**before, "matches": 12, "damage": 25000}}), 0)

    def test_reading_without_data_keeps_the_previous_time(self):
        """Senza risposta per un giocatore resta la lettura precedente: la partita dopo si cerca da lì."""
        before = {"matches": 10, "damage": 20000, "kills": 30, "deaths": 10, "assists": 5}
        self.read("15:00", **{"42": before, "7": before})
        self.read("17:00", **{"42": before, "7": None})        # gametools non ha risposto per Amico
        self.read("17:05", **{"42": before, "7": {**before, "matches": 11, "damage": 21200, "kills": 32}})
        self.storage.save_match(make_match(mode="Quad", time="15:30", p2_kills=2, p2_deaths=0, p2_assists=0))
        self.assertEqual(damage.fill(self.storage), 1)
        self.assertEqual(self.storage.match("p-1")["p2_damage"], 1200)

    def test_the_last_damage_is_the_squad_total_minus_the_others(self):
        """Il danno di squadra è la somma di quelli dei giocatori: l'unico che manca si ricava per sottrazione."""
        players = {f"p{slot}_{field}": value for slot in (3, 4) for field, value in
                   (("name", f"Altro {slot}"), ("kills", 0), ("deaths", 1), ("assists", 0))}
        known = {"p1_damage": 400, "p2_damage": 300, "p3_damage": 100}
        self.storage.save_match(make_match(mode="Quad", **players, **known))
        self.storage.save_match(make_match("p-2", mode="Quad", **players, p1_damage=400, p2_damage=300))  # due mancano
        self.storage.save_match(make_match("p-3", mode="Quad", **players, **known, squad_damage=700))   # letto male
        self.storage.save_match(make_match("p-4", mode="Trio", **{**players, **known, "p4_damage": 5}))  # Trio: 3 posti
        self.assertEqual(damage.fill(self.storage), 1)
        self.assertEqual(self.storage.match("p-1")["p4_damage"], 200)
        self.assertEqual(damage.fill(self.storage), 0)
        incomplete = make_match("p-5", mode="Quad", p3_name="Altro", p3_kills=0, p1_damage=400, p2_damage=300)
        self.assertIsNone(damage._by_subtraction(incomplete))      # il quarto è uscito: il totale può avere i suoi

    def test_teammates_accounts_are_looked_up_once(self):
        for i in range(5):
            self.storage.save_match(make_match(f"p-{i}"))
        self.storage.save_match(make_match("p-9", p2_name="Raro"))
        found = {"Amico": "7"}

        def find(name):
            if name not in found:
                raise official.NoAccount(name)
            return found[name]

        with patch("bfstats.damage.find_user_id", side_effect=find) as lookup:
            self.assertEqual(damage.players(self.config, self.storage), {"7": "Amico", "42": "Io"})
            damage.players(self.config, self.storage)
        lookup.assert_called_once_with("Amico")      # "Raro" ha solo una partita insieme

    def test_a_missing_account_is_looked_up_again_after_a_while(self):
        for i in range(5):
            self.storage.save_match(make_match(f"p-{i}"))
        with patch("bfstats.damage.find_user_id", side_effect=official.NoAccount("privato")) as lookup:
            self.assertEqual(damage.players(self.config, self.storage, now=datetime(2026, 1, 2)), {"42": "Io"})
            damage.players(self.config, self.storage, now=datetime(2026, 1, 5))
            damage.players(self.config, self.storage, now=datetime(2026, 1, 10))
        self.assertEqual(lookup.call_count, 2)
        with patch("bfstats.damage.find_user_id", side_effect=official.OfficialError("rete")):
            damage.players(self.config, self.storage, now=datetime(2026, 1, 20))
        self.assertEqual(self.storage.accounts()["Amico"]["checked_at"][:10], "2026-01-10")

    def test_an_account_with_another_name_can_be_written(self):
        for i in range(5):
            self.storage.save_match(make_match(f"p-{i}"))
        with patch("bfstats.damage.find_user_id", side_effect=lambda ea_id: {"Amico_EA": "7"}[ea_id]) as lookup:
            damage.find_account(self.storage, "Amico", "Amico_EA")
            self.assertEqual(damage.players(self.config, self.storage), {"7": "Amico", "42": "Io"})
        lookup.assert_called_once_with("Amico_EA")

    def test_an_excluded_teammate_is_not_followed(self):
        for i in range(5):
            self.storage.save_match(make_match(f"p-{i}"))
        with patch("bfstats.damage.find_user_id", return_value="7") as lookup:
            self.storage.set_tracked("Amico", False)        # escluso prima ancora di cercarlo
            self.assertEqual(damage.players(self.config, self.storage), {"42": "Io"})
            lookup.assert_not_called()
            self.storage.set_tracked("Amico", True)
            self.assertEqual(damage.players(self.config, self.storage), {"7": "Amico", "42": "Io"})
            self.storage.set_tracked("Amico", False)
            damage.find_account(self.storage, "Amico", "Amico_EA")     # una ricerca non cambia la scelta
            self.assertEqual(damage.players(self.config, self.storage), {"42": "Io"})
        self.assertFalse(self.storage.accounts()["Amico"]["tracked"])

    def test_accounts_saved_before_the_choice_are_followed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.db"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE accounts (name TEXT PRIMARY KEY, ea_id TEXT NOT NULL, "
                           "user_id TEXT NOT NULL, checked_at TEXT NOT NULL)")
                db.execute("INSERT INTO accounts VALUES ('Amico', '', '7', '2026-01-01T00:00:00')")
            self.assertTrue(Storage(path).accounts()["Amico"]["tracked"])

    def test_an_account_is_followed_only_while_he_is_a_regular_teammate(self):
        self.storage.save_account("Vecchio", "", "8", "2026-01-01T00:00:00")
        self.assertEqual(damage.players(self.config, self.storage), {"42": "Io"})

    def test_without_teammate_damage_only_the_user_is_followed(self):
        for i in range(5):
            self.storage.save_match(make_match(f"p-{i}"))
        self.config.teammate_damage = False
        self.assertFalse(Config().teammate_damage)      # spenti finché l'utente non li attiva
        with patch("bfstats.damage.find_user_id", return_value="7") as lookup:
            self.assertEqual(damage.players(self.config, self.storage), {"42": "Io"})
        lookup.assert_not_called()      # nemmeno la ricerca dell'account

    def test_the_damage_reaches_the_sheet(self):
        self.storage.save_match(make_match(p2_damage=1200))
        sheet = FakeSheet()
        sheets.synchronize(sheet, self.storage, "Io")
        self.assertEqual(sheet.tables["Partite"]["p-1"]["p2_damage"], "1200")

    def test_the_teammate_damage_choice_reaches_the_sheet(self):
        """La pagina per gli amici la legge dalla scheda Impostazioni."""
        sheet = FakeSheet()
        sheets.synchronize(sheet, self.storage, "Io")
        self.assertEqual(sheet.tables["Impostazioni"]["Danni dei teammates"]["value"], "No")
        sheets.synchronize(sheet, self.storage, "Io", teammate_damage=True)
        self.assertEqual(sheet.tables["Impostazioni"]["Danni dei teammates"]["value"], "Sì")


class RecorderTest(unittest.TestCase):
    """Le partite senza screenshot, ricavate da due letture dei totali."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.storage = Storage(self.folder / "test.db")

    def read(self, time, user="42", **modes):
        return recorder.record(official_answer(**modes), user, self.storage, datetime.fromisoformat(time))

    def without_screenshot(self, *matches):
        return recorder.without_screenshot(self.storage.other_matches(), matches, "Io")

    def test_growth_becomes_a_match_in_every_mode(self):
        duo = {"matches": 10, "wins": 4, "top2": 5, "top3": 6, "top5": 7, "top10": 8, "kills": 50, "score": 9000,
               "seconds": 12000}
        self.assertEqual(self.read("2026-01-02T15:00:00", GraniteDuo0=duo), 0)       # la prima è il punto di partenza
        grown = {**duo, "matches": 11, "top2": 6, "top3": 7, "top5": 8, "top10": 9, "kills": 53, "deaths": 1, "score": 9100,
                 "seconds": 13200}
        conquest = {"matches": 1, "wins": 1, "kills": 20, "deaths": 9, "assists": 4, "score": 15000}
        self.assertEqual(self.read("2026-01-02T15:30:00", GraniteDuo0=grown, Conquest0=conquest), 2)
        rows = {row["mode"]: row for row in self.storage.other_matches()}
        self.assertEqual(rows["Duo"], {
            "id": "Season5 GraniteDuo0 11", "date": "2026-01-02", "time": "15:30", "mode": "Duo",
            "since": "2026-01-02T15:00", "until": "2026-01-02T15:30", "matches": 1, "wins": 0, "top2": 1,
            "top3": 1, "top5": 1, "top10": 1, "kills": 3, "deaths": 1, "assists": 0, "score": 100, "seconds": 1200})
        self.assertEqual((rows["Conquest"]["wins"], rows["Conquest"]["kills"]), (1, 20))
        self.assertNotIn("top3", rows["Conquest"])
        self.assertEqual(self.read("2026-01-02T15:35:00", GraniteDuo0=grown, Conquest0=conquest), 0)

    def test_strange_answers_add_nothing(self):
        self.read("2026-01-02T15:00:00", Conquest0={"matches": 300}, Rush0={"matches": 7})
        self.assertEqual(self.read("2026-01-02T15:05:00", Conquest0={"matches": 300}), 0)     # risposta incompleta
        self.assertEqual(self.read("2026-01-02T15:10:00", Conquest0={"matches": 300}, Rush0={"matches": 7}), 0)
        self.assertEqual(self.read("2026-01-02T15:15:00", Conquest0={"matches": 350}), 0)     # totali corretti dalla fonte
        self.assertEqual(self.read("2026-01-02T15:20:00", Conquest0={"matches": 351}), 1)
        self.assertEqual(self.read("2026-01-02T15:25:00", user="7", Conquest0={"matches": 352}), 0)     # altro account

    def test_the_day_is_written_only_when_certain(self):
        self.read("2026-01-02T23:50:00", Conquest0={"matches": 1})
        self.read("2026-01-03T00:10:00", Conquest0={"matches": 2})
        self.read("2026-01-06T20:00:00", Conquest0={"matches": 4})
        self.assertEqual([row["date"] for row in self.storage.other_matches()], ["2026-01-03", None])

    def test_names_of_the_modes(self):
        self.assertEqual([recorder.mode_label(name) for name in ("GraniteSolo0", "MP_CarrierStrike0", "Conquest0", None)],
                         ["Solo", "Carrier Strike", "Conquest", None])     # None: totali che non sono di una modalità

    def test_battle_royale_counts_only_confirmed_kills_and_assists(self):
        """Come la schermata di fine partita: i nemici abbattuti e poi rianimati non contano."""
        quad = {"matches": 10, "kills": 50, "confirmed_kills": 45, "assists": 20, "confirmed_assists": 18}
        rush = {"matches": 10, "kills": 50, "confirmed_kills": 45}
        self.read("2026-01-02T14:30:00", GraniteSquad0=quad, Rush0=rush)
        self.read("2026-01-02T15:00:00", Rush0={**rush, "matches": 11, "kills": 66, "confirmed_kills": 58},
                  GraniteSquad0={**quad, "matches": 11, "kills": 66, "confirmed_kills": 58, "assists": 23,
                                 "confirmed_assists": 20})
        rows = {row["mode"]: row for row in self.storage.other_matches()}
        self.assertEqual((rows["Quad"]["kills"], rows["Quad"]["assists"]), (13, 2))
        self.assertEqual(rows["Rush"]["kills"], 16)     # nel multiplayer restano i totali di sempre

    def test_readings_without_confirmed_kills_use_the_usual_totals_once(self):
        self.read("2026-01-02T14:30:00", GraniteSquad0={"matches": 10, "kills": 50})     # salvata dalla versione prima
        self.read("2026-01-02T15:00:00", GraniteSquad0={"matches": 11, "kills": 66, "confirmed_kills": 58})
        self.read("2026-01-02T15:30:00", GraniteSquad0={"matches": 12, "kills": 70, "confirmed_kills": 61})
        self.read("2026-01-02T16:00:00", GraniteDuo0={"matches": 1, "kills": 5, "confirmed_kills": 4})    # modalità nuova
        self.assertEqual(sorted(row["kills"] for row in self.storage.other_matches()), [3, 4, 16])

    def test_a_screenshot_with_the_weapons_takes_my_numbers_from_the_recorded_match(self):
        self.read("2026-01-02T14:30:00", Rush0={"matches": 10})
        self.read("2026-01-02T15:05:00", Rush0={"matches": 11, "wins": 1, "kills": 3, "deaths": 2, "assists": 1,
                                                "score": 999})
        blank = {f"p{slot}_{field}": None for slot in (1, 2, 3, 4) for field in PLAYER_NUMBERS}
        self.storage.save_match(multiplayer_match(time="15:00", **blank))
        self.assertEqual(recorder.complete_screenshots(self.storage, "Io"), 1)
        [match] = self.storage.matches()
        self.assertEqual([match[f"p1_{field}"] for field in PLAYER_NUMBERS], [999, 3, 2, 1])
        self.assertEqual(self.without_screenshot(match), [])     # ora la partita si conta una volta sola
        self.assertEqual(recorder.complete_screenshots(self.storage, "Io"), 0)

    def play_two_duos(self):
        """Due partite fra una lettura e l'altra: 3+4 kill."""
        self.read("2026-01-02T14:30:00", GraniteDuo0={"matches": 10})
        self.read("2026-01-02T15:30:00", GraniteDuo0={
            "matches": 12, "wins": 1, "top2": 1, "top3": 1, "top5": 2, "top10": 2, "kills": 7, "deaths": 2, "assists": 3,
            "score": 350})

    def test_a_screenshot_replaces_the_recorded_match(self):
        self.read("2026-01-02T14:30:00", GraniteDuo0={"matches": 10})
        self.read("2026-01-02T15:05:00", GraniteDuo0={
            "matches": 11, "wins": 1, "kills": 3, "assists": 1, "score": 100})
        self.assertEqual(len(self.without_screenshot()), 1)
        self.assertEqual(self.without_screenshot(make_match()), [])
        self.assertEqual(self.without_screenshot(make_match(p1_score=999)), [])      # punteggio letto male
        self.assertEqual(self.without_screenshot(make_match(date="2025-01-01")), [])    # data del file sbagliata
        self.assertEqual(len(self.without_screenshot(make_match(p1_name="Altro"))), 1)
        self.assertEqual(len(self.without_screenshot(make_match(time="16:00", p1_kills=9, p1_score=1))), 1)    # giocata dopo

    def test_a_screenshot_that_disagrees_with_the_official_totals_is_reported(self):
        self.read("2026-01-02T14:30:00", GraniteDuo0={"matches": 10})
        self.read("2026-01-02T15:05:00", GraniteDuo0={"matches": 11, "wins": 1, "kills": 3, "assists": 1, "score": 1100})
        wrong = make_match(p1_kills=8, p1_score=1001)       # numeri letti male, ma è la sola partita di quel momento
        self.assertEqual(self.without_screenshot(wrong), [])        # contata una volta sola
        [issue] = recorder.compare(self.storage.other_matches(), [wrong], "Io")[1]["p-1"]
        self.assertEqual(issue["field"], "p1_score")
        self.assertIn("punteggio 1.100 invece di 1.001, kill 3 invece di 8", issue["message"])
        self.assertEqual(recorder.compare(self.storage.other_matches(), [{**wrong, "confirmed": CONFIRMED}], "Io")[1], {})
        right = make_match(p1_score=1100)
        self.assertEqual(recorder.compare(self.storage.other_matches(), [right], "Io")[1], {})

    def test_a_match_without_anything_played_is_not_a_match(self):
        """Il contatore cresce, ma nient'altro: né tempo, né punteggio, né kill, morti o assist."""
        quad = {"matches": 10, "kills": 50, "deaths": 20, "score": 9000, "seconds": 12000}
        self.read("2026-01-02T14:30:00", GraniteSquad0=quad)
        self.read("2026-01-02T15:05:00", GraniteSquad0={**quad, "matches": 11})
        self.assertEqual(len(self.storage.other_matches()), 1)        # registrata come le altre
        self.assertEqual(self.without_screenshot(), [])               # ma non si mostra né va nel foglio
        sheet = FakeSheet()
        sheets.synchronize(sheet, self.storage, "Io")
        self.assertEqual(sheet.tables.get("Altre partite", {}), {})

    def test_a_multiplayer_screenshot_replaces_the_recorded_match(self):
        self.read("2026-01-02T14:30:00", Rush0={"matches": 10})
        self.read("2026-01-02T15:05:00", Rush0={"matches": 11, "wins": 1, "kills": 3, "assists": 1, "score": 999})
        self.assertEqual(len(self.without_screenshot()), 1)
        self.assertEqual(self.without_screenshot(multiplayer_match(time="15:00")), [])

    def test_totals_of_every_multiplayer_mode(self):
        self.read("2026-01-02T14:30:00", Rush0={"matches": 10, "wins": 6, "kills": 200, "seconds": 6000},
                  MP_KOTH0={"matches": 4}, GraniteSquad0={"matches": 50})
        zero = {"wins": 0, "kills": 0, "deaths": 0, "assists": 0, "score": 0, "seconds": 0, "timed_kills": 0, "timed_score": 0}
        self.assertEqual(recorder.mode_totals(self.storage.baseline()), {
            "Rush": {**zero, "matches": 10, "wins": 6, "kills": 200, "seconds": 6000, "timed_kills": 200},
            "King of the Hill": {**zero, "matches": 4}})

    def test_per_minute_values_use_only_the_seasons_with_time(self):
        recorder.record({"playerStats": [{"player": {"nucleusId": "42"}, "categories": [{"catFields": [
            {"name": name, "value": value, "fields": [{"name": "GameMode", "value": "MP_Strikepoint0"},
                                                      {"name": "Season", "value": season}]}
            for season, values in (("Season1", {"played_match_total": 10, "human_kills_total": 100, "tp_level": 6000}),
                                   ("Season3", {"played_match_total": 1, "human_kills_total": 5}))
            for name, value in values.items()]}]}]}, "42", self.storage, datetime(2026, 1, 2))
        totals = recorder.mode_totals(self.storage.baseline())["Strikepoint"]
        self.assertEqual((totals["matches"], totals["kills"], totals["seconds"], totals["timed_kills"]), (11, 105, 6000, 100))

    def test_the_time_played_starts_with_the_first_reading_that_has_it(self):
        self.read("2026-01-02T14:30:00", Rush0={"matches": 10})          # lettura salvata dalla versione precedente
        self.read("2026-01-02T14:40:00", Rush0={"matches": 10, "seconds": 9000})   # nessuna partita: il tempo si aggiunge
        self.read("2026-01-02T15:00:00", Rush0={"matches": 11, "seconds": 9600})
        self.read("2026-01-02T15:10:00", Conquest0={"matches": 1, "seconds": 900})    # modalità nuova: da zero
        rows = {row["id"]: row["seconds"] for row in self.storage.other_matches()}
        self.assertEqual(rows, {"Season5 Rush0 11": 600, "Season5 Conquest0 1": 900})

    def test_old_readings_without_time_give_no_time(self):
        self.read("2026-01-02T14:30:00", Rush0={"matches": 10})          # lettura salvata dalla versione precedente
        self.read("2026-01-02T15:00:00", Rush0={"matches": 11, "seconds": 9600})
        [row] = self.storage.other_matches()
        self.assertIsNone(row["seconds"])       # 9600 sarebbe il tempo di sempre, non di una partita
        self.assertEqual(recorder.duration_seconds("12:34"), 754)
        self.assertIsNone(recorder.duration_seconds(None))

    def test_the_interface_knows_the_same_multiplayer_modes(self):
        script = (Path(__file__).parent.parent / "docs/js/stats.js").read_text(encoding="utf-8")
        modes = re.findall(r"'([^']+)'", re.search(r"MULTIPLAYER_MODES = \[(.*?)\]", script, re.DOTALL)[1])
        self.assertEqual(modes, MULTIPLAYER_MODES)
        self.assertTrue(all(recorder.mode_label(name) in MULTIPLAYER_MODES for name in ("Breakthrough0", "MP_KOTH0", "MP_TeamDM0")))

    def test_the_interface_knows_the_same_battle_royale_modes(self):
        """Quad, Duo e Trio, in quest'ordine: schede dell'interfaccia, giocatori attesi, totali ufficiali e partite
        registrate."""
        script = (Path(__file__).parent.parent / "docs/js/stats.js").read_text(encoding="utf-8")
        sizes = re.search(r"SQUAD_SIZE = \{(.*?)\}", script)[1]
        self.assertEqual([(mode, int(size)) for mode, size in re.findall(r"(\w+): (\d+)", sizes)],
                         list(SQUAD_SIZE.items()))
        self.assertEqual(list(official.MODES.values()), list(SQUAD_SIZE))
        self.assertTrue(all(recorder.mode_label(name) == mode for name, mode in official.MODES.items()))

    def test_the_interface_knows_the_ranked_mode(self):
        script = (Path(__file__).parent.parent / "docs/js/stats.js").read_text(encoding="utf-8")
        self.assertEqual(re.search(r"export const RANKED = '([^']+)'", script)[1], RANKED)

    def test_a_screenshot_is_taken_out_of_the_sum(self):
        self.play_two_duos()
        [left] = self.without_screenshot(make_match())
        self.assertEqual([left[key] for key in ("matches", "wins", "top5", "kills", "deaths", "assists", "score")],
                         [1, 0, 1, 4, 2, 2, 250])

    def test_the_sheet_carries_the_matches_to_another_computer(self):
        self.play_two_duos()
        sheet, new = FakeSheet(), Storage(self.folder / "new.db")
        sheets.synchronize(sheet, self.storage, "Io")
        self.assertEqual(sheet.tables["Altre partite"]["Season5 GraniteDuo0 12"]["kills"], "7")

        self.storage.save_match(make_match())
        sheets.synchronize(sheet, self.storage, "Io")
        self.assertEqual(sheet.tables["Altre partite"]["Season5 GraniteDuo0 12"]["kills"], "4")
        writes = sheet.writes
        sheets.synchronize(sheet, new, "Io", restore=True)
        sheets.synchronize(sheet, self.storage, "Io")
        self.assertEqual(sheet.writes, writes)
        self.assertEqual(recorder.without_screenshot(new.other_matches(), new.matches(), "Io"), self.without_screenshot(make_match()))

        self.storage.save_match(make_match("p-2", time="15:20", placement=5, p1_kills=4, p1_deaths=2, p1_assists=2, p1_score=250))
        sheets.synchronize(sheet, self.storage, "Io")
        self.assertEqual(sheet.tables["Altre partite"], {})

    def test_the_friends_page_reads_the_same_columns(self):
        script = (Path(__file__).parent.parent / "docs/js/data.js").read_text(encoding="utf-8")
        keys = re.findall(r"'(\w+)'", re.search(r"OTHER_KEYS = \[(.*?)\]", script, re.DOTALL)[1])
        self.assertEqual(keys, [column.key for column in OTHER_MATCHES.columns])

    def test_identical_readings_are_kept_once(self):
        config = Config(nucleus_id="42")
        for minute, matches in ((0, 10), (5, 10), (10, 10), (15, 11)):
            with patch("bfstats.official._fetch", return_value=official_answer(GraniteDuo0={"matches": matches})), \
                    patch("bfstats.official.datetime", wraps=datetime) as clock:
                clock.now.return_value = datetime(2026, 1, 2, 15, minute)
                official.update_snapshot(config, self.storage)
        self.assertEqual([snapshot["taken_at"][14:16] for snapshot in self.storage.snapshots()], ["00", "10", "15"])


class ConfigTest(unittest.TestCase):
    def test_quotes_around_the_folder_are_removed(self):
        config = Config()
        config.update({"screenshots_dir": ' "C:\\Giochi\\Screenshot" ', "sheet_token": "altro"})
        self.assertEqual(config.screenshots_dir, "C:\\Giochi\\Screenshot")
        self.assertNotEqual(config.sheet_token, "altro")



class RankedTest(unittest.TestCase):
    SEASONS = Path(__file__).parent.parent / "docs/ranked-seasons.json"

    def test_ranked_points_read_in_the_game(self):
        with tempfile.TemporaryDirectory() as folder:
            app = App(Config(), Storage(Path(folder) / "t.db"))
            with patch.object(app.updater, "start") as start:
                app.set_ranked_points("2026-12-16T21:30", " 7.302 ")
                start.assert_called_once_with(only_sheet=True)
                self.assertEqual(app.state()["ranked_points"], [{"at": "2026-12-16T21:30", "points": 7302}])
                for at, points in (("2026-12-16T21:30", "tanti"), ("2026-12-16T21:30", "-5"), ("ieri", "100"), ("", "1")):
                    with self.subTest(at=at, points=points), self.assertRaises(ValueError):
                        app.set_ranked_points(at, points)
                app.set_ranked_points("2026-12-16T21:30", "")      # vuoto: la lettura si toglie
                self.assertEqual(app.state()["ranked_points"], [])

    def test_the_season_values_are_complete(self):
        """Il file lo si modifica a mano a ogni stagione: un errore lì sbaglierebbe gli RP di tutti."""
        seasons = json.loads(self.SEASONS.read_text(encoding="utf-8"))["seasons"]
        starts = [season["start"] for season in seasons]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(len({season["name"] for season in seasons}), len(seasons))
        for season in seasons:
            with self.subTest(season["name"]):
                datetime.strptime(season["start"], "%Y-%m-%d")
                thresholds = [value for rank in season["ranks"] for value in rank["thresholds"]]
                self.assertTrue(all(len(rank["thresholds"]) == 5 for rank in season["ranks"]))
                self.assertEqual(thresholds[0], 0)
                self.assertEqual(thresholds, sorted(set(thresholds)))
                self.assertTrue(all(isinstance(rank[key], int) and rank[key] >= 0
                                    for rank in season["ranks"] for key in ("shields", "entryCost")))
                self.assertEqual([row["place"] for row in season["placements"]],
                                 list(range(1, len(season["placements"]) + 1)))
                self.assertTrue(all(isinstance(row[key], int) and row[key] >= 0 for row in season["placements"]
                                    for key in ("points", "kill", "killAfterCap", "assist", "assistAfterCap")))
                self.assertGreater(season["fullValueUpTo"], 0)


class PresenceTest(unittest.TestCase):
    def test_over_only_when_no_page_is_open(self):
        presence = Presence(grace=-1)
        self.assertTrue(presence.is_over())
        with presence:
            self.assertFalse(presence.is_over())
        self.assertTrue(presence.is_over())
        self.assertFalse(Presence(grace=60).is_over())


class RenamePlayerTest(unittest.TestCase):
    def test_every_correction_says_what_happened(self):
        with tempfile.TemporaryDirectory() as folder:
            storage = Storage(Path(folder) / "test.db")
            storage.save_match(make_match())
            storage.save_match(make_match("p-2"))
            app = App(Config(nickname="Io"), storage)
            with patch.object(app.updater, "start"):
                self.assertEqual(app.rename_player("Amico", " Amica "), 2)
                for old, new in (("Amica", "Amica"), ("Amica", " "), ("Nessuno", "Altro")):
                    with self.subTest(old), self.assertRaises(ValueError):
                        app.rename_player(old, new)
            self.assertEqual(storage.match("p-1")["p2_name"], "Amica")
            self.assertEqual(storage.renames(), {"Amico": "Amica", "Amica": "Amica"})

    def test_a_name_fixed_in_one_match_is_learnt(self):
        """Corretto nella finestra di una partita: cambia anche nelle altre e vale per le letture future. Un nome del
        tutto diverso è un altro giocatore, non un errore di lettura: non si impara."""
        with tempfile.TemporaryDirectory() as folder:
            storage = Storage(Path(folder) / "test.db")
            storage.save_match(make_match(p2_name="ilvestr084", p3_name="Nino"))
            storage.save_match(make_match("p-2", p2_name="ilvestr084"))
            app = App(Config(nickname="Io"), storage)
            with patch.object(app.updater, "start"):
                app.edit_match("p-1", {"p2_name": "Silvestro84", "p3_name": "Bruno300"})
            self.assertEqual(storage.match("p-2")["p2_name"], "Silvestro84")
            self.assertEqual(storage.renames(), {"ilvestr084": "Silvestro84", "Silvestro84": "Silvestro84"})


class AliasTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.storage = Storage(Path(folder.name) / "test.db")
        self.storage.save_match(make_match())
        self.storage.save_match(make_match("p-2", p2_name="Altro"))
        self.app = App(Config(nickname="Io"), self.storage)
        starter = patch.object(self.app.updater, "start")
        starter.start()
        self.addCleanup(starter.stop)

    def test_the_alias_never_changes_the_match(self):
        self.app.set_alias("Amico", " Ami ")
        self.assertEqual(self.app.state()["aliases"], {"Amico": "Ami"})
        self.assertEqual(self.storage.match("p-1")["p2_name"], "Amico")
        self.app.set_alias("Amico", " ")
        self.assertEqual(self.storage.aliases(), {})

    def test_two_players_cannot_look_the_same(self):
        self.app.set_alias("Amico", "Ami")
        self.app.set_alias("Amico", "Ami")      # risalvare il proprio va bene
        self.app.set_alias("Amico", "Amico")
        self.app.set_alias("Amico", "Ami")
        for alias in ("Ami", "Amico", "Io"):
            with self.subTest(alias), self.assertRaisesRegex(ValueError, "altro giocatore"):
                self.app.set_alias("Altro", alias)

    def test_a_corrected_nickname_keeps_its_alias(self):
        self.app.set_alias("Amico", "Ami")
        self.app.rename_player("Amico", "Amica")
        self.assertEqual(self.storage.aliases(), {"Amica": "Ami"})


class ShowFileTest(unittest.TestCase):
    def test_only_known_files_are_shown(self):
        with tempfile.TemporaryDirectory() as folder:
            storage, shot, wrong = Storage(Path(folder) / "t.db"), Path(folder) / "a b.png", Path(folder) / "no.png"
            shot.touch()
            wrong.touch()
            storage.save_file(str(shot), "1", "p-1")
            storage.save_file(str(wrong), "1", error="non è una partita")
            app = App(Config(), storage)
            with patch("subprocess.run") as run:
                for file, path in (("p-1", shot), (str(wrong), wrong)):
                    app.show_file(file)
                    run.assert_called_with(f'explorer /select,"{path}"')
                run.reset_mock()
                wrong.unlink()      # cancellato: sparisce anche dall'elenco
                self.assertEqual(storage.rejected_files(), [])
                for file in (str(wrong), str(shot), "p-9"):
                    with self.subTest(file), self.assertRaisesRegex(ValueError, "non è più"):
                        app.show_file(file)
                run.assert_not_called()

    def test_only_unused_files_go_to_the_recycle_bin(self):
        with tempfile.TemporaryDirectory() as folder:
            storage = Storage(Path(folder) / "t.db")
            shot, wrong, other, gone = (Path(folder) / name for name in ("a.png", "no.png", "x.jpg", "via.png"))
            for path in (shot, wrong, other):
                path.touch()
            storage.save_file(str(shot), "1", "p-1")
            for path in (wrong, other, gone):      # gone: non è più nella cartella
                storage.save_file(str(path), "1", error="non è una partita")
            with patch("bfstats.recycle_bin.move_to_recycle_bin") as move:
                self.assertEqual(App(Config(), storage).delete_unused_files(), 2)
            move.assert_called_once_with([str(wrong), str(other)])


class ParseValueTest(unittest.TestCase):
    def test_values_typed_by_hand(self):
        self.assertEqual(parse_value("p1_score", "10,070"), 10070)
        self.assertEqual(parse_value("p1_score", "10.070"), 10070)
        self.assertIsNone(parse_value("map", "  "))
        with self.assertRaises(ValueError):
            parse_value("placement", "primo")

    def test_dates_and_times_are_always_saved_the_same_way(self):
        """Filtri e abbinamenti le confrontano come testo: "15/12/2026" o "9:05" li farebbero sbagliare."""
        self.assertEqual(parse_value("date", "15/12/2026"), "2026-12-15")
        self.assertEqual(parse_value("date", "2026-12-15"), "2026-12-15")
        self.assertEqual(parse_value("time", "9:05"), "09:05")
        for key, text in (("date", "ieri"), ("date", "2026-13-40"), ("time", "25:99")):
            with self.subTest(text), self.assertRaises(ValueError):
                parse_value(key, text)


class ServerTest(unittest.TestCase):
    def test_every_error_reaches_the_page(self):
        """Senza una risposta la pagina direbbe che il programma è chiuso."""
        class BrokenApp:
            def state(self):
                raise RuntimeError("guasto")

        server = create_server(BrokenApp(), Presence(), 0)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        with self.assertRaises(HTTPError) as caught:
            urlopen(f"http://127.0.0.1:{server.server_port}/api/state", timeout=5)
        self.assertEqual(json.loads(caught.exception.read()), {"error": "guasto"})
        caught.exception.close()
