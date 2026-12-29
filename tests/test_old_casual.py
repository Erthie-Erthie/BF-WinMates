"""Le partite amatoriali importate come Quad dalle versioni che non le distinguevano (bfstats/old_casual.py)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bfstats import old_casual
from bfstats.app import App
from bfstats.config import Config
from bfstats.storage import Storage
from tests.test_logic import make_match


class OldCasualTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.storage = Storage(self.folder / "t.db")
        for name, mode in (("casual", "Quad"), ("quad", "Quad"), ("gone", "Quad"), ("duo", "Duo")):
            self.storage.save_match(make_match(name, mode=mode))
            self.storage.save_file(f"{name}.png", "x", name)
        self.storage.save_match(make_match("without-file", mode="Quad"))

    def read(self, path):
        self.opened.append(path)
        if path == "gone.png":
            raise FileNotFoundError(path)
        return "Casual" if path == "casual.png" else "Quad"

    def fix(self, read=None):
        self.opened = []
        with patch.object(old_casual, "read_mode", side_effect=read or self.read):
            return old_casual.fix(self.storage)

    def modes(self):
        return {match["id"]: match["mode"] for match in self.storage.matches()}

    def test_only_the_casual_ones_change_and_only_once(self):
        self.assertEqual(1, self.fix())
        self.assertEqual({"casual": "Casual", "quad": "Quad", "gone": "Quad", "duo": "Duo", "without-file": "Quad"}, self.modes())
        self.assertCountEqual(["casual.png", "quad.png", "gone.png"], self.opened)
        self.assertEqual((0, []), (self.fix(), self.opened))

    def test_starts_again_if_interrupted(self):
        with self.assertRaises(RuntimeError):
            self.fix(read=RuntimeError("interrotto"))
        self.assertEqual(1, self.fix())

    def test_a_correction_made_meanwhile_is_kept(self):
        def corrected(path):
            self.storage.save_match(make_match("casual", mode="Ranked"))
            return self.read(path)

        self.assertEqual(0, self.fix(read=corrected))
        self.assertEqual("Ranked", self.modes()["casual"])

    def test_done_by_the_program_at_the_first_import(self):
        app = App(Config(nickname="Io", screenshots_dir=str(self.folder)), self.storage)
        self.opened = []
        with patch.object(old_casual, "read_mode", side_effect=self.read):
            app.updater._import()
            self.assertEqual("Nessuna nuova partita, 1 partita Quad riconosciuta come Casual", app.updater.status["text"])
            app.updater._import()
        self.assertEqual("Nessuna nuova partita", app.updater.status["text"])


if __name__ == "__main__":
    unittest.main()
