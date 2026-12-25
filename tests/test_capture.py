"""Nomi degli screenshot fatti dal programma e tasto rapido."""
import json
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from bfstats import capture, config, hotkey, toast
from bfstats.capture import target_path
from bfstats.config import Config
from bfstats.importer import played_at
from bfstats.names import NameBook
from bfstats.storage import Storage
from tests.test_logic import make_match

NIGHT = datetime(2026, 12, 31, 21, 5, 9)


class Names(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def relative(self, folder, name):
        return target_path(self.root, folder, name, NIGHT).relative_to(self.root).as_posix()

    def test_tokens(self):
        self.assertEqual("2026 - W53/1 - 2026-12-31 - 21h.jpg",
                         self.relative(Config.capture_folder, Config.capture_file_name))
        self.assertEqual("2026/12/BF6 21-05-09.jpg", self.relative("{year}/{month}", "BF6 {hour}-{minute}-{second}"))
        self.assertEqual("{nope}.jpg", self.relative("", "{nope}"))

    def test_a_week_across_new_year_is_split(self):
        """L'1/1/2027 è nella W53 ISO, ma l'anno è quello del calendario: la settimana si divide (deciso dall'utente)."""
        path = target_path(self.root, Config.capture_folder, Config.capture_file_name, datetime(2027, 1, 1, 22))
        self.assertEqual("2027 - W53/1 - 2027-01-01 - 22h.jpg", path.relative_to(self.root).as_posix())

    def test_number_counts_only_the_screenshots_in_the_destination(self):
        """Con una sottocartella a settimana il numero riparte da 1 ogni settimana."""
        (self.root / "2026 - W52").mkdir()
        (self.root / "2026 - W52" / "1.png").write_bytes(b"")
        (self.root / "2026 - W53").mkdir()
        (self.root / "2026 - W53" / "1.jpg").write_bytes(b"")
        (self.root / "2026 - W53" / "notes.txt").write_bytes(b"")
        self.assertEqual("2026 - W53/2.jpg", self.relative("{year} - {week}", "{number}"))
        self.assertEqual("1.jpg", self.relative("", "{number}"))

    def test_old_default_folder_becomes_the_new_one(self):
        """Il vecchio predefinito "{week}" conteneva l'anno: ora darebbe solo "W53"."""
        path = self.root / "config.json"
        path.write_text(json.dumps({"capture_folder": "{week}"}), encoding="utf-8")
        self.assertEqual("{year} - {week}", config.load(path).capture_folder)
        path.write_text(json.dumps({"capture_folder": "BF6/{week}"}), encoding="utf-8")
        self.assertEqual("BF6/{week}", config.load(path).capture_folder)

    def test_never_overwrites(self):
        (self.root / "shot.jpg").write_bytes(b"")
        self.assertEqual("shot (2).jpg", self.relative("", "shot"))

    def test_stays_inside_the_folder(self):
        self.assertEqual("2026/abc.jpg", self.relative("../{year}", "a:b*c"))
        self.assertEqual("x-y.jpg", self.relative("", "x/y"))
        self.assertEqual("2026-12-31 21-05-09.jpg", self.relative("", " . "))

    def test_default_name_keeps_date_and_hour(self):
        path = target_path(self.root, "", "{number} - {year}-{month}-{day} - {hour}h", NIGHT)
        path.write_bytes(b"")
        self.assertEqual(("2026-12-31", "21"), (played_at(path)[0], played_at(path)[1][:2]))


class Verdicts(unittest.TestCase):
    def test_multiplayer_squad_of_three_is_accepted_with_a_note(self):
        """Tre schede in multiplayer: avviso blu con il numero di giocatori, non "da controllare"."""
        match = {"mode": "Rush", "date": "2026-12-17", "map": "Cairo", "duration": "20:10", "outcome": "Vittoria"}
        for slot in (1, 2, 3):
            match.update({f"p{slot}_name": f"Nome {slot}", f"p{slot}_level": 10, f"p{slot}_score": 100,
                          f"p{slot}_kills": 1, f"p{slot}_deaths": 1, f"p{slot}_assists": 1,
                          f"p{slot}_highlight": "Headshot kills", f"p{slot}_highlight_value": 1})
        with patch.object(capture, "read_match", return_value=match):
            self.assertEqual(("small", "3"), capture.judge("x.jpg", "Nome 1"))
        self.assertEqual("note", capture._KINDS["small"])
        title, detail = capture.MESSAGES["it"]["small"]
        self.assertEqual("Letto senza problemi: 3 giocatori nella squadra", detail.format(error="3", players="3"))
        toast.picture(title, detail, "note")

    def test_a_name_in_another_script_is_accepted_with_a_note(self):
        """Un nickname cinese rimasto vuoto: avviso blu, non "da controllare"."""
        match = {"mode": "Rush", "date": "2026-12-17", "map": "Cairo", "duration": "20:10", "outcome": "Vittoria",
                 "foreign_names": "4"}
        for slot in (1, 2, 3, 4):
            match.update({f"p{slot}_name": f"Nome {slot}" if slot < 4 else None, f"p{slot}_level": 10,
                          f"p{slot}_score": 100, f"p{slot}_kills": 1, f"p{slot}_deaths": 1, f"p{slot}_assists": 1,
                          f"p{slot}_highlight": "Headshot kills", f"p{slot}_highlight_value": 1})
        with patch.object(capture, "read_match", return_value=match):
            self.assertEqual(("foreign", ""), capture.judge("x.jpg", "Nome 1"))
        unknown = {key: value for key, value in match.items() if key != "foreign_names"}
        with patch.object(capture, "read_match", return_value=unknown):
            self.assertEqual("problem", capture.judge("x.jpg", "Nome 1")[0])      # nome mancante e basta
        self.assertEqual("note", capture._KINDS["foreign"])
        for language in capture.MESSAGES.values():
            title, detail = language["foreign"]
            toast.picture(title, detail, "note")        # si disegna in ogni lingua

    def test_names_are_read_as_the_import_reads_them(self):
        """Il proprio nick letto con una lettera diversa: l'importazione lo corregge, quindi l'avviso non lo segnala."""
        match = {"mode": "Rush", "date": "2026-12-17", "map": "Cairo", "duration": "20:10", "outcome": "Vittoria"}
        for slot in (1, 2, 3, 4):
            match.update({f"p{slot}_name": "Nome I" if slot == 1 else f"Nome {slot}", f"p{slot}_level": 10,
                          f"p{slot}_score": 100, f"p{slot}_kills": 1, f"p{slot}_deaths": 1, f"p{slot}_assists": 1,
                          f"p{slot}_highlight": "Headshot kills", f"p{slot}_highlight_value": 1})
        with patch.object(capture, "read_match", side_effect=lambda path: dict(match)):
            self.assertEqual("problem", capture.judge("x.jpg", "Nome 1")[0])
            self.assertEqual(("ok", ""), capture.judge("x.jpg", "Nome 1", NameBook([], "Nome 1")))

    def test_errors_stay_longer_on_screen(self):
        """Ogni avviso ha la sua durata; quelli da controllare e gli errori 6 secondi."""
        for verdict, kind in capture._KINDS.items():
            with self.subTest(verdict):
                self.assertEqual(6 if kind in ("problem", "wrong") else 3.5, toast.SECONDS[kind])


class Repeated(unittest.TestCase):
    """Il tasto premuto due volte sulla stessa schermata: il secondo screenshot non si tiene."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.saved = []
        settings = Config(nickname="Io", screenshots_dir=str(self.root), capture_folder="", capture_file_name="shot")
        self.capturer = capture.Capturer(settings, Storage(self.root / "test.db"), lambda: self.saved.append(1))

    def take(self, match):
        image = Mock()
        image.save.side_effect = lambda path, quality: Path(path).write_bytes(b"jpg")
        with patch.object(capture.screen, "grab", return_value=image), \
                patch.object(capture, "read_match", side_effect=lambda path: dict(match)):
            return self.capturer.take()

    def test_same_screen_twice(self):
        match = make_match(mode="Duo")
        self.assertEqual("ok", self.take(match)[0])
        verdict, _, path = self.take(match)
        self.assertEqual(("already", self.root / "shot.jpg"), (verdict, path))      # il post-partita si riapre su quello
        self.assertEqual(["shot.jpg"], [file.name for file in self.root.glob("*.jpg")])
        self.assertEqual(1, len(self.saved))        # importato una volta sola

    def test_a_different_reading_is_kept(self):
        """Anche solo un numero diverso: lo screenshot resta, e l'importazione sceglie la lettura migliore."""
        self.assertEqual("ok", self.take(make_match(mode="Duo"))[0])
        self.assertNotEqual("already", self.take(make_match(mode="Duo", p2_deaths=1))[0])
        self.assertEqual(2, len(list(self.root.glob("*.jpg"))))

    def test_message_in_every_language(self):
        for language in capture.MESSAGES.values():
            title, detail = language["already"]
            toast.picture(title, detail, capture._KINDS["already"])


class Hotkeys(unittest.TestCase):
    def test_parse(self):
        self.assertEqual((0x2 | 0x4, 0x7B), hotkey.parse("Ctrl+Shift+F12"))
        self.assertEqual((0, 0x2C), hotkey.parse("PrintScreen"))
        self.assertEqual((0x1, ord("S")), hotkey.parse("Alt+S"))
        self.assertEqual((0x1, 0x6B), hotkey.parse("Alt+NumAdd"))      # + del tastierino

    def test_page_offers_only_known_keys(self):
        """I tasti dell'elenco nella pagina devono essere fra quelli che il programma sa registrare."""
        page = (Path(__file__).parent.parent / "docs/js/views/capture.js").read_text(encoding="utf-8")
        named = set(re.findall(r"\['(\w+)', ", page)) - set(hotkey.MODIFIERS)
        self.assertTrue({"NumAdd", "PrintScreen", "PageDown"} <= named)
        self.assertEqual(set(), named - set(hotkey.KEYS))

    def test_invalid(self):
        for text in ("", "Ctrl+", "Ctrl+Shift", "Hyper+F1", "F25"):
            with self.subTest(text=text), self.assertRaises(hotkey.HotkeyError):
                hotkey.parse(text)


if __name__ == "__main__":
    unittest.main()
