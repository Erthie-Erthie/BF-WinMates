"""La stessa partita non deve mai comparire due volte, qualunque sia il file da cui arriva."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bfstats import sheets
from bfstats.app import App
from bfstats.config import Config
from bfstats.duplicates import find_duplicates, is_same_match, merge_duplicates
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
