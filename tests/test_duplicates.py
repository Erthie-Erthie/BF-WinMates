"""La stessa partita non deve mai comparire due volte, qualunque sia il file da cui arriva."""
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from bfstats import sheets
from bfstats.app import App
from bfstats.columns import CONFIRMED
from bfstats.config import Config
from bfstats.duplicates import fill_missing, find_duplicates, is_retake, is_same_match, merge_duplicates
from bfstats.importer import import_folder
from bfstats.storage import Storage
from tests.test_logic import FakeSheet, make_match


def make_quad(match_id="p-1", **changes):
    match = {**make_match(match_id, mode="Quad"), "squad_damage": 4321, "placement": 3}
    for slot, name in enumerate(("Io", "Amico", "Terzo", "Quarto"), start=1):
        match.update({f"p{slot}_name": name, f"p{slot}_score": 5000 + 615 * slot, f"p{slot}_kills": slot})
    return {**match, **changes}


class SameMatchTest(unittest.TestCase):
    def test_one_wrong_value_or_missing_ones_do_not_matter(self):
        match = make_quad()
        self.assertTrue(is_same_match(match, make_quad(p2_score=1)))
        self.assertTrue(is_same_match(match, make_quad(duration="20:11")))
        self.assertTrue(is_same_match(match, make_quad(squad_kills=None, squad_damage=None, placement=None)))
        self.assertTrue(is_same_match(match, make_quad(p1_score=match["p4_score"], p4_score=match["p1_score"])))

    def test_different_matches(self):
        match = make_quad()
        self.assertFalse(is_same_match(match, make_quad(p1_score=1, p2_score=2)))
        self.assertFalse(is_same_match(match, make_quad(mode="Duo")))
        empty = {f"p{slot}_score": None for slot in range(1, 5)}
        self.assertFalse(is_same_match({**match, **empty, "duration": None}, {**match, **empty, "duration": None}))

    def test_two_early_defeats_are_not_the_same_match(self):
        nothing = {"squad_kills": 0, "squad_damage": 0, "p1_score": 0, "p2_score": 0, "placement": 25}
        self.assertFalse(is_same_match(make_match(**nothing), make_match(duration="3:00", **nothing)))

    def test_duplicates_are_reported_once(self):
        matches = [make_quad(), make_quad("p-2", p1_score=9999), make_quad("p-3", duration="1:00", placement=9)]
        self.assertEqual(find_duplicates(matches), {"p-2": "p-1"})

    def test_copy_of_a_copy_points_to_the_first(self):
        matches = [make_quad(), make_quad("p-2", p1_score=1), make_quad("p-3", p1_score=1, p2_score=2)]
        self.assertEqual(find_duplicates(matches), {"p-2": "p-1", "p-3": "p-1"})


class FillMissingTest(unittest.TestCase):
    def test_player_without_name_is_found_by_score(self):
        """Screenshot troppo presto: il nome del compagno non c'era ancora."""
        saved = make_quad(p2_name=None, p2_kills=None)
        fill_missing(saved, make_quad(p3_name="Amico", p2_name="Terzo", p3_score=5000 + 615 * 2,
                                      p2_score=5000 + 615 * 3, p3_kills=2, p2_kills=3))
        self.assertEqual((saved["p2_name"], saved["p2_kills"]), ("Amico", 2))

    def test_empty_card_takes_the_player_left_over(self):
        saved = make_quad(p4_name=None, p4_score=None, p4_kills=None)
        fill_missing(saved, make_quad())
        self.assertEqual((saved["p4_name"], saved["p4_score"]), ("Quarto", 5000 + 615 * 4))

    def test_same_score_twice_is_not_guessed(self):
        saved = make_quad(p2_name=None, p3_name=None, p3_score=5000 + 615 * 2)
        fill_missing(saved, make_quad(p3_score=5000 + 615 * 2))
        self.assertEqual((saved["p2_name"], saved["p3_name"]), (None, None))


class RetakeTest(unittest.TestCase):
    """Screenshot rifatti entro un minuto: i numeri possono essere cambiati, i dati fissi no."""

    def test_numbers_still_growing(self):
        early = make_quad(squad_kills=None, squad_damage=None, p1_score=10, p2_score=20, p3_score=30)
        self.assertFalse(is_same_match(early, make_quad()))
        self.assertTrue(is_retake(early, make_quad()))

    def test_different_matches_are_never_a_retake(self):
        self.assertFalse(is_retake(make_quad(), make_quad(placement=4)))
        self.assertFalse(is_retake(make_quad(), make_quad(duration="9:59")))
        self.assertFalse(is_retake(make_quad(), make_quad(mode="Duo")))
        self.assertFalse(is_retake(make_quad(mode=None), make_quad(mode=None)))
        nothing_fixed = {"placement": None, "duration": None, "map": None}
        self.assertFalse(is_retake(make_quad(**nothing_fixed), make_quad(**nothing_fixed)))


class MergeTest(unittest.TestCase):
    """Copie già salvate: non devono contare due volte, né qui né nel foglio."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.storage = Storage(self.folder / "test.db")
        self.sheet = FakeSheet()
        self.storage.save_match(make_quad("p-1", p2_deaths=None, p1_score=1, p2_score=2))     # letta male
        self.storage.save_match(make_quad("p-2"))
        self.storage.save_match(make_quad("p-3", duration="1:00", placement=9, squad_damage=5))
        self.storage.save_file("copia.png", "1", "p-2")
        self.sync()

    def sync(self, storage=None, **options):
        return sheets.synchronize(self.sheet, storage or self.storage, "Io", **options)

    def correct(self):
        self.storage.save_match(make_quad("p-1", p2_deaths=None))

    def test_different_matches_are_left_alone(self):
        self.assertEqual(merge_duplicates(self.storage), set())
        self.assertEqual(len(self.sheet.rows), 3)

    def test_copy_revealed_by_a_correction_is_merged_everywhere(self):
        self.correct()
        self.assertEqual(merge_duplicates(self.storage), {"p-2"})
        self.assertEqual([match["id"] for match in self.storage.matches()], ["p-1", "p-3"])
        self.assertEqual(self.storage.match("p-1")["p2_deaths"], 0)        # completata dalla copia
        self.sync()
        self.assertEqual(sorted(self.sheet.rows), ["p-1", "p-3"])
        writes = self.sheet.writes
        self.sync()
        self.assertEqual(self.sheet.writes, writes)

    def test_copy_revealed_by_a_correction_in_the_sheet(self):
        self.sheet.rows["p-1"].update(p1_score="5615", p2_score="6230")
        self.sync()
        self.assertEqual(sorted(self.sheet.rows), ["p-1", "p-3"])
        self.assertEqual(len(self.storage.matches()), 2)

    def test_restore_does_not_bring_copies_back(self):
        self.sheet.rows["p-1"].update(p1_score="5615", p2_score="6230")
        new = Storage(self.folder / "new.db")
        self.assertEqual(self.sync(new, restore=True), 2)
        self.assertEqual([match["id"] for match in new.matches()], ["p-1", "p-3"])
        self.assertEqual(sorted(self.sheet.rows), ["p-1", "p-3"])

    def test_two_computers_agree_and_lose_nothing(self):
        other = Storage(self.folder / "other.db")
        other.save_match(make_quad("p-2"))
        other.save_match(make_quad("p-3", duration="1:00", placement=9, squad_damage=5))
        self.sync(other)
        self.correct()
        for _ in range(3):
            self.sync()
            self.sync(other)
        self.assertEqual(len(self.sheet.rows), 2)
        for storage in (self.storage, other):
            self.assertEqual({match["id"] for match in storage.matches()}, self.sheet.rows.keys())

    def test_the_program_merges_even_without_a_sheet(self):
        self.correct()
        app = App(Config(nickname="Io"), self.storage)
        with patch("threading.Thread") as thread:
            app.updater.start(only_sheet=True)
        thread.call_args.kwargs["target"]()
        self.assertEqual(app.updater.status, {"running": False, "text": "Modifiche salvate, 1 doppia unita", "errors": []})
        self.assertEqual(len(app.state()["matches"]), 2)


class ImportTwiceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.shots = Path(folder.name) / "screen"
        self.shots.mkdir()
        self.storage = Storage(Path(folder.name) / "test.db")
        self.add("1 - 2026-12-13 - 16h.png", b"originale")
        self.run_import(make_quad())

    def add(self, name, content):
        (self.shots / name).write_bytes(content)

    def run_import(self, *read):
        read = [{k: v for k, v in match.items() if k not in ("id", "date", "time", "file")} for match in read]
        with patch("bfstats.importer.read_match", side_effect=read):
            return import_folder(self.shots, self.storage, "Io")

    def test_renamed_moved_and_copied_files_are_not_even_read(self):
        (self.shots / "altra").mkdir()
        shutil.copy(self.shots / "1 - 2026-12-13 - 16h.png", self.shots / "altra" / "copia.png")
        (self.shots / "1 - 2026-12-13 - 16h.png").rename(self.shots / "9 - 2027-01-01 - 01h.png")
        self.assertEqual(self.run_import(), 0)
        [match] = self.storage.matches()
        self.assertEqual((match["date"], match["time"][:2]), ("2026-12-13", "16"))
        self.assertTrue(self.storage.match_path(match["id"]).exists())

    def test_copy_saved_again_after_a_correction(self):
        [match] = self.storage.matches()
        self.storage.save_match({**match, "p2_score": 7777, "p3_deaths": None})
        self.add("copia.jpg", b"stessa immagine, altro formato")
        self.assertEqual(self.run_import(make_quad(p2_name="Terzo", p3_name="Amico", p2_deaths=4)), 0)
        [match] = self.storage.matches()
        self.assertEqual((match["p2_score"], match["p3_deaths"]), (7777, 4))     # abbinati per nickname

    def test_another_match_is_added(self):
        self.add("2.png", b"altra")
        self.assertEqual(self.run_import(make_quad(duration="9:59", p1_score=1, p2_score=2)), 1)


GOOD = {"squad_kills": 10}                      # le kill dei quattro giocatori fanno 10
EARLY = {"squad_kills": None, "squad_damage": None, "p2_name": None, "p1_score": 10, "p2_score": 20, "p3_score": 30}


class RetakeImportTest(unittest.TestCase):
    """Uno screenshot rifatto entro un minuto prende il posto del primo, se è letto meglio."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.shots = Path(folder.name) / "screen"
        self.shots.mkdir()
        self.storage = Storage(Path(folder.name) / "test.db")
        self.now = time.time()

    def add(self, name, seconds_ago):
        path = self.shots / name
        path.write_bytes(name.encode())
        os.utime(path, (self.now - seconds_ago, self.now - seconds_ago))

    def run_import(self, *read):
        read = [{k: v for k, v in match.items() if k not in ("id", "date", "time", "file")} for match in read]
        with patch("bfstats.importer.read_match", side_effect=read):
            return import_folder(self.shots, self.storage, "Io")

    def test_early_screenshot_taken_again(self):
        self.add("1.png", 40)
        self.add("2.png", 10)
        self.assertEqual(self.run_import(make_quad(**EARLY), make_quad(**GOOD)), 1)
        [match] = self.storage.matches()
        self.assertEqual((match["p1_score"], match["p2_name"], match["squad_kills"]), (5615, "Amico", 10))
        self.assertEqual(match["file"], "1.png")

    def test_retake_with_the_hotkey_a_moment_later(self):
        """Il primo è già stato importato (subito, dopo il tasto rapido): il secondo arriva con l'importazione dopo."""
        self.add("1.png", 40)
        self.run_import(make_quad(**EARLY))
        self.add("2.png", 10)
        self.assertEqual(self.run_import(make_quad(**GOOD)), 0)
        [match] = self.storage.matches()
        self.assertEqual((match["p1_score"], match["p2_name"]), (5615, "Amico"))

    def test_a_worse_retake_only_fills_what_is_missing(self):
        self.add("1.png", 40)
        self.add("2.png", 10)
        self.run_import(make_quad(**GOOD, p4_deaths=None), make_quad(**EARLY, p4_deaths=7))
        [match] = self.storage.matches()
        self.assertEqual((match["p1_score"], match["squad_kills"], match["p4_deaths"]), (5615, 10, 7))

    def test_different_matches_close_in_time_stay_apart(self):
        """File copiati tutti insieme: la stessa data di modifica, ma partite diverse."""
        self.add("1.png", 5)
        self.add("2.png", 5)
        other = make_quad(**EARLY, placement=7, duration="11:02")
        self.assertEqual(self.run_import(make_quad(**GOOD), other), 2)

    def test_old_match_keeps_its_corrections(self):
        """Uno screenshot dello stesso minuto che arriva dopo (per esempio di un compagno) non cancella le correzioni
        fatte a mano: completa solo ciò che manca."""
        self.add("1.png", 3600)
        self.run_import(make_quad(**EARLY))
        [match] = self.storage.matches()
        self.storage.save_match({**match, "p1_score": 1234})
        self.add("2.png", 3590)
        self.assertEqual(self.run_import(make_quad(**GOOD)), 0)
        [match] = self.storage.matches()
        self.assertEqual((match["p1_score"], match["p2_name"], match["squad_kills"]), (1234, None, 10))

    def test_merge_by_time_is_reported_and_can_be_split(self):
        self.add("1.png", 40)
        self.add("2.png", 10)
        self.run_import(make_quad(**EARLY), make_quad(**GOOD))
        [retake] = self.storage.retakes()
        self.assertEqual((Path(retake["path"]).name, retake["accepted"]), ("2.png", False))
        [match] = self.storage.matches()
        self.storage.save_match({**match, "map": "Corretta a mano"})
        app = App(Config(nickname="Io"), self.storage)
        self.assertEqual(["2.png"], [entry["file"] for entry in app.state()["retakes"]])
        with patch("threading.Thread"):
            app.split_retake(retake["path"])
        first, second = sorted(self.storage.matches(), key=lambda match: match["file"])
        self.assertEqual((first["p1_score"], first["p2_name"], first["map"]), (10, None, "Corretta a mano"))
        self.assertEqual((second["p1_score"], second["file"], second["id"]), (5615, "2.png", retake["new_id"]))
        self.assertEqual(self.storage.match_path(second["id"]).name, "2.png")
        self.assertEqual([], self.storage.retakes())
        self.assertEqual(0, self.run_import())      # i file non si rileggono: restano separate
        self.assertEqual(2, len(self.storage.matches()))

    def test_accepted_merge_is_no_longer_shown(self):
        self.add("1.png", 40)
        self.add("2.png", 10)
        self.run_import(make_quad(**EARLY), make_quad(**GOOD))
        app = App(Config(nickname="Io"), self.storage)
        app.accept_retake(self.storage.retakes()[0]["path"])
        self.assertEqual([], app.state()["retakes"])

    def test_only_the_last_merge_can_be_split(self):
        """La partita di prima dell'unione non comprende lo screenshot unito dopo: si separa prima quello."""
        self.add("1.png", 50)
        self.add("2.png", 30)
        self.add("3.png", 10)
        self.run_import(make_quad(**EARLY), make_quad(**{**EARLY, "p1_score": 11, "p2_score": 21}), make_quad(**GOOD))
        first, last = self.storage.retakes()
        app = App(Config(nickname="Io"), self.storage)
        with self.assertRaisesRegex(ValueError, "3.png"):
            app.split_retake(first["path"])
        with patch("threading.Thread"):
            app.split_retake(last["path"])
            app.split_retake(first["path"])
        self.assertEqual(3, len(self.storage.matches()))

    def test_merge_by_data_is_not_reported(self):
        self.add("1.png", 40)
        self.add("2.png", 10)
        self.run_import(make_quad(**GOOD), make_quad(**GOOD, p4_deaths=3))
        self.assertEqual([], self.storage.retakes())

    def test_confirmed_match_is_not_replaced(self):
        self.add("1.png", 40)
        self.run_import(make_quad(**EARLY))
        [match] = self.storage.matches()
        self.storage.save_match({**match, "confirmed": CONFIRMED})
        self.add("2.png", 10)
        self.run_import(make_quad(**GOOD))
        self.assertEqual(self.storage.matches()[0]["p1_score"], 10)


class TwoComputersTest(unittest.TestCase):
    """Due PC con lo stesso foglio e gli stessi screenshot."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.first, self.second = (Storage(Path(folder.name) / f"{n}.db") for n in (1, 2))
        self.sheet = FakeSheet()
        self.first.save_match(make_quad("p-1", p2_name="Corretto"))
        sheets.synchronize(self.sheet, self.first, "Io")

    def test_same_file_keeps_the_corrections_of_the_sheet(self):
        self.second.save_match(make_quad("p-1", map="Solo qui"))
        self.sheet.rows["p-1"]["map"] = ""
        sheets.synchronize(self.sheet, self.second, "Io")
        [match] = self.second.matches()
        self.assertEqual((match["p2_name"], match["map"]), ("Corretto", "Solo qui"))

    def test_same_match_from_another_file_uses_the_same_row(self):
        self.second.save_match(make_quad("p-2"))
        self.second.save_file("x.png", "1", "p-2")
        for _ in range(2):
            sheets.synchronize(self.sheet, self.second, "Io")
            sheets.synchronize(self.sheet, self.first, "Io")
        self.assertEqual(list(self.sheet.rows), ["p-1"])
        self.assertEqual([match["id"] for match in self.second.matches()], ["p-1"])
        self.assertEqual(self.second.matches()[0]["p2_name"], "Corretto")

    def test_different_matches_get_their_own_row(self):
        self.second.save_match(make_quad("p-2", duration="9:59", p1_score=1))
        sheets.synchronize(self.sheet, self.second, "Io")
        self.assertEqual(sorted(self.sheet.rows), ["p-1", "p-2"])
