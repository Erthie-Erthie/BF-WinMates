"""Post-partita: dati, partite a confronto, disegno e apertura della correzione."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bfstats import capture, page_window, post_match
from bfstats.app import App
from bfstats.config import Config
from bfstats.hotkey import HotkeyError
from bfstats.post_match_picture import TEXTS, difference, picture, place
from bfstats.storage import Storage
from tests.test_logic import make_match

DAMAGE = {"p1_damage": 1500, "p2_damage": 500}         # make_match ha due giocatori


class SummaryTest(unittest.TestCase):
    def test_shares_of_the_squad_total(self):
        found = post_match.summary({**make_match(), **DAMAGE, "squad_damage": 2000})
        for field in ("damage", "kills", "deaths", "assists"):
            shares = [player[f"{field}_share"] for player in found["players"]]
            with self.subTest(field, shares=shares):
                self.assertTrue(shares == [None, None] or abs(sum(shares) - 1) < 1e-9)     # None: totale zero
        self.assertEqual(0.75, found["players"][0]["damage_share"])

    def test_a_total_read_too_low_does_not_exceed_the_whole(self):
        found = post_match.summary({**make_match(), **DAMAGE, "squad_damage": 100})
        self.assertEqual(0.75, found["players"][0]["damage_share"])

    def test_missing_damage_still_gives_the_known_shares(self):
        found = post_match.summary({**make_match(), "p1_damage": 1000, "squad_damage": 4000})
        self.assertEqual([0.25, None], [player["damage_share"] for player in found["players"]][:2])

    def test_no_deaths_count_as_one(self):
        player = post_match.summary({**make_match(), "p1_kills": 5, "p1_assists": 2, "p1_deaths": 0})["players"][0]
        self.assertEqual((5, 7), (player["kill_death"], player["kda"]))

    def test_teammate_damage_turned_off_in_the_settings(self):
        players = post_match.summary({**make_match(), **DAMAGE}, teammate_damage=False)["players"]
        self.assertEqual([1500, None], [player["damage"] for player in players])

    def test_nicknames_shown_with_their_alias(self):
        match = {**make_match(), "p2_name": "Amico"}
        self.assertEqual("Ami", post_match.summary(match, {"Amico": "Ami"})["players"][1]["name"])


class PreviousTest(unittest.TestCase):
    def match(self, number, **values):
        # Partite diverse fra loro: numeri e durata cambiano
        return {**make_match(), "id": f"p-{number}", "date": "2026-12-20", "time": f"{10 + number}:00", "map": f"Mappa {number}",
                "duration": f"{10 + number}:30", "p1_score": 1000 * number, "p1_kills": number, **values}

    def test_the_two_before_in_the_same_mode(self):
        mode = make_match()["mode"]
        matches = [self.match(1), self.match(2), self.match(3, mode="Trio"), self.match(4), self.match(5)]
        self.assertEqual(["p-4", "p-2"], [match["id"] for match in post_match.previous(matches[-1], matches)])
        self.assertEqual({mode}, {match["mode"] for match in post_match.previous(matches[-1], matches)})

    def test_itself_is_not_a_previous_match(self):
        """Durante l'importazione la partita è già salvata, ma la lettura dello screenshot non ha ancora un id."""
        saved = [self.match(1), self.match(2)]
        reading = {key: value for key, value in saved[1].items() if key != "id"}
        self.assertEqual(["p-1"], [match["id"] for match in post_match.previous(reading, saved)])

    def test_later_matches_do_not_count(self):
        matches = [self.match(1), self.match(2), self.match(3)]
        self.assertEqual(["p-1"], [match["id"] for match in post_match.previous(matches[1], matches)])


class PictureTest(unittest.TestCase):
    def test_differences(self):
        self.assertEqual(("3", 1), difference("kills", 8, 5, "it"))
        self.assertEqual(("1", 1), difference("deaths", 1, 2, "it"))        # meno morti è meglio
        self.assertEqual(("2", -1), difference("placement", 3, 1, "it"))
        self.assertEqual(("0,50", -1), difference("kda", 1.5, 2, "it"))
        self.assertEqual(("=", 0), difference("kill_death", 2.001, 2, "en"))
        self.assertIsNone(difference("damage", None, 900, "it"))

    def test_english_ordinals(self):
        self.assertEqual(["1st", "2nd", "3rd", "4th", "11th", "22nd"], [place(n, "en") for n in (1, 2, 3, 4, 11, 22)])

    def test_same_texts_in_every_language(self):
        self.assertEqual(set(TEXTS["it"]), set(TEXTS["en"]))
        self.assertTrue(all(len(texts["previous"]) == post_match.COMPARED for texts in TEXTS.values()))

    def test_drawn_with_missing_data_and_every_status(self):
        full = post_match.summary({**make_match(), **DAMAGE})
        multiplayer = post_match.summary({"mode": "Rush", "outcome": "Vittoria", "p1_name": "Io", "p1_kills": 3})
        empty = post_match.summary({"p1_name": "Io"})
        for match, others in ((full, []), (full, [full, empty]), (empty, [full]), (multiplayer, [multiplayer])):
            for language in ("it", "en", "xx"):
                for status in (("T", "D", "ok"), ("T", "D " * 200, "problem"), None):
                    with self.subTest(match=match["mode"], others=len(others), language=language, status=status and status[2]):
                        image, areas = picture(match, others, status, language, "Ctrl+F11", True)
                        self.assertEqual({"close", "correct"}, set(areas))
                        for left, top, right, bottom in areas.values():
                            self.assertTrue(0 <= left < right <= image.width and 0 <= top < bottom <= image.height)


class FlowTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.storage = Storage(self.root / "test.db")

    def shoot(self, **settings):
        """Uno screenshot riuscito, senza cattura né finestre: (avvisi, post-partita) mostrati."""
        config = Config(nickname="Io", screenshots_dir=str(self.root), language="it", **settings)
        capturer = capture.Capturer(config, self.storage, lambda: None)
        capturer._toasts, capturer._post_match = Mock(), Mock()
        image = Mock()
        image.save.side_effect = lambda path, quality: Path(path).write_bytes(b"jpg")
        capturer._busy.acquire()
        with patch.object(capture.screen, "grab", return_value=image), patch.object(capture.winsound, "Beep"), \
                patch.object(capture, "read_match", side_effect=lambda path: make_match(mode="Duo")):
            capturer._shoot()
        return capturer._toasts.show, capturer._post_match.show

    def test_off_by_default(self):
        toast, shown = self.shoot()
        toast.assert_called_once()
        shown.assert_not_called()

    def test_takes_the_place_of_the_notice(self):
        toast, shown = self.shoot(post_match=True)
        toast.assert_not_called()
        path, match, status = shown.call_args.args
        self.assertTrue(path.exists() and match["date"] and match["time"])
        self.assertEqual("ok", status[2])

    def test_without_its_key_it_closes_by_itself(self):
        config = Config(nickname="Io", language="it")
        shown = post_match.PostMatch(config, self.storage, Mock())
        shown._overlay = Mock()
        with patch.object(post_match, "Hotkey", side_effect=HotkeyError("occupato")), patch.object(shown, "_follow"):
            shown.show(self.root / "a.jpg", make_match(), None)
        self.assertEqual(post_match.SECONDS_WITHOUT_KEY, shown._overlay.show.call_args.args[1])

    def test_correct_opens_the_match_in_the_page(self):
        app, shot = App(Config(), self.storage), self.root / "a.jpg"
        self.assertIsNone(app._correction())
        with patch.object(page_window, "show_page") as show_page:
            app.ask_correction(shot)
        show_page.assert_called_once_with(False)
        self.assertEqual({"id": None}, app.state()["correction"])       # non ancora importata: la pagina aspetta
        self.storage.save_file(str(shot), "1", "p-1")
        self.assertEqual({"id": "p-1"}, app.state()["correction"])
        app.correction_opened()
        self.assertIsNone(app.state()["correction"])


if __name__ == "__main__":
    unittest.main()
