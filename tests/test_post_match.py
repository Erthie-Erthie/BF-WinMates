"""Post-partita: dati, partite a confronto, disegno e apertura della correzione."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from bfstats import config as config_module
from bfstats import capture, overlay, page_window, post_match, screen, shutter
from bfstats.app import App
from bfstats.config import Config
from bfstats.hotkey import HotkeyError
from bfstats.post_match_picture import TEXTS, best, picture, place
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
    def test_best_value(self):
        self.assertEqual(8, best("kills", [5, 8, None]))
        self.assertEqual(1, best("deaths", [2, 1, 3]))          # meno morti è meglio
        self.assertEqual(1, best("placement", [3, 1, 1]))
        self.assertTrue(best("won", [False, True]))
        self.assertIsNone(best("kill_death", [2.001, 2, 2]))    # uguali come appaiono
        self.assertIsNone(best("damage", [None, 900]))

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
                        self.assertEqual({"title", "close", "correct", "resize"}, set(areas))
                        for left, top, right, bottom in areas.values():
                            self.assertTrue(0 <= left < right <= image.width and 0 <= top < bottom <= image.height)


class ShutterTest(unittest.TestCase):
    def test_from_the_whole_screen_to_the_panel(self):
        start, end = (0, 0, 3440, 1440), (1000, 300, 2440, 1100)
        self.assertEqual((start, end), (shutter.frame_at(start, end, 0), shutter.frame_at(start, end, 1)))
        widths = [right - left for left, _, right, _ in (shutter.frame_at(start, end, i / 20) for i in range(21))]
        self.assertEqual(widths, sorted(widths, reverse=True))

    def test_the_screenshot_is_cropped_and_not_stretched(self):
        self.assertEqual((0, 0, 1920, 1080), shutter.crop((1920, 1080), (960, 540)))
        self.assertEqual((420, 0, 1080, 1080), shutter.crop((1920, 1080), (500, 500)))
        self.assertEqual((0, 60, 1920, 960), shutter.crop((1920, 1080), (1000, 500)))


class PlaceTest(unittest.TestCase):
    SCREEN = (1920, 0, 3840, 1080)          # il secondo schermo

    def test_centered_until_moved(self):
        self.assertEqual((2320, 250), overlay.position((1120, 580), self.SCREEN, overlay.Place()))

    def test_always_inside_the_screen(self):
        for x, y, expected in ((0, 0, (1920, 0)), (1, 1, (2720, 500)), (9, -9, (2720, 0))):
            self.assertEqual(expected, overlay.position((1120, 580), self.SCREEN, overlay.Place(x, y)))

    def test_the_title_bar_stays_put_when_the_height_changes(self):
        place = overlay.Place(0.1, 0.2)
        self.assertEqual(*(overlay.position((1120, height), self.SCREEN, place) for height in (400, 700)))

    def test_place_and_size_survive_a_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path, save = Path(folder) / "config.json", config_module.save
            with patch.object(config_module, "save", side_effect=lambda config: save(config, path)):
                post_match.PostMatch(Config(screenshots_dir=folder), Mock(), Mock())._remember_place(overlay.Place(0.1, 0.25, 0.8))
            config = config_module.load(path)
            config.update({"recap_place": "", "language": "it"})          # salvare le Impostazioni non lo tocca
            self.assertEqual(overlay.Place(0.1, 0.25, 0.8), post_match.PostMatch(config, Mock(), Mock())._place())

    def test_saved_place(self):
        config = Config(recap_place=[0.2, 0.8, 0.75])
        recap = post_match.PostMatch(config, Mock(), Mock())
        self.assertEqual(overlay.Place(0.2, 0.8, 0.75), recap._place())
        with patch.object(config_module, "save") as save:
            recap._remember_place(overlay.Place(0.3, 0.4, 1.2))
        save.assert_called_once_with(config)
        self.assertEqual([0.3, 0.4, 1.2], config.recap_place)
        for broken in ([], ["a", 1, 1], None):
            config.recap_place = broken
            self.assertEqual(overlay.Place(), recap._place())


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

    def test_can_be_turned_off(self):
        toast, shown = self.shoot(post_match=False)
        toast.assert_called_once()
        shown.assert_not_called()

    def test_on_even_if_the_first_version_saved_it_off(self):
        """La 1.3.0 lo teneva spento se non lo si attivava; dopo, vale la scelta dell'utente."""
        path = self.root / "config.json"
        for stored, expected in (({}, True), ({"post_match": False, "post_match_hotkey": "Ctrl+F11"}, True), ({"post_match": False}, False)):
            path.write_text(json.dumps(stored), encoding="utf-8")
            self.assertEqual(expected, config_module.load(path).post_match)

    def test_opens_again_for_a_screenshot_already_taken(self):
        self.storage.save_match({**make_match(mode="Duo"), "id": "p-1", "date": "2026-12-20", "time": "21:00"})
        shot = self.root / "prima.jpg"
        shot.write_bytes(b"jpg")
        self.storage.save_file(str(shot), "1", "p-1")
        toast, shown = self.shoot()
        toast.assert_not_called()
        path, match, status = shown.call_args.args
        self.assertEqual((shot, "p-1", "note"), (Path(path), match["id"], status[2]))
        self.assertTrue(shot.exists())

    def test_takes_the_place_of_the_notice(self):
        toast, shown = self.shoot()
        toast.assert_not_called()
        path, match, status = shown.call_args.args
        self.assertTrue(path.exists() and match["date"] and match["time"])
        self.assertEqual("ok", status[2])

    def presented(self, **patches):
        """Il post-partita mostrato, con finestra e animazione finte: (oggetto, animazione)."""
        shown = post_match.PostMatch(Config(nickname="Io", language="it"), self.storage, Mock())
        shown._overlay = Mock()
        shot = self.root / "a.png"
        Image.new("RGB", (192, 108)).save(shot)
        with patch.object(shutter, "Shutter", **patches) as animation, patch.object(shown, "_follow"), \
                patch.object(shutter, "is_wanted", return_value=True), \
                patch.object(screen, "foreground_monitor", return_value=(1, (0, 0, 1920, 1080))):
            shown.show(shot, make_match(), None)
            self.assertTrue(shown._presented.wait(5))
        return shown, animation

    def test_the_animation_ends_on_the_panel(self):
        shown, animation = self.presented()
        _, box, panel, (left, top, right, bottom) = animation.call_args.args
        self.assertEqual(((0, 0, 1920, 1080), panel.size), (box, (right - left, bottom - top)))
        self.assertEqual((1920, 1080), (left + right, top + bottom) if panel.width % 2 == panel.height % 2 == 0 else (1920, 1080))
        shown._overlay.show.assert_called_once()

    def test_shown_even_without_the_animation(self):
        shown, _ = self.presented(side_effect=OSError("niente memoria"))
        shown._overlay.show.assert_called_once()

    def test_reopens_the_last_one_or_the_latest_match(self):
        recap = post_match.PostMatch(Config(), self.storage, Mock())
        recap._overlay = Mock(visible=False)
        with patch.object(recap, "_open") as opened:
            recap.reopen()
            opened.assert_not_called()          # ancora nessuna partita
            for day in (20, 21, 22):
                self.storage.save_match({**make_match(mode="Duo"), "id": f"p-{day}", "date": f"2026-12-{day}", "time": "21:00"})
            self.storage.save_file("a.jpg", "1", "p-21")        # la 22 viene dal foglio: senza screenshot
            recap.reopen()
            self.assertEqual(("a.jpg", "p-21"), (opened.call_args.args[0], opened.call_args.args[1]["id"]))
            self.assertFalse(opened.call_args.kwargs["animated"])
            recap._last = "b.jpg", {"mode": "Quad"}, None
            recap.reopen()
            self.assertEqual("b.jpg", opened.call_args.args[0])
            recap._overlay.visible = True
            recap.reopen()
            self.assertEqual(2, opened.call_count)

    def test_hotkeys_follow_the_settings(self):
        config = Config(capture_enabled=False)
        capturer = capture.Capturer(config, self.storage, lambda: None)
        with patch.object(capture, "Hotkey") as hotkey:
            capturer.apply()
            self.assertEqual(["Ctrl+F11"], [call.args[0] for call in hotkey.call_args_list])
            hotkey.side_effect = HotkeyError("occupato")
            capturer.apply()
        self.assertEqual(("occupato", False), (capturer.status["recap_error"], capturer._post_match.hotkey_active))

    def test_closes_when_the_mouse_stays_hidden(self):
        shown = post_match.PostMatch(Config(), self.storage, Mock())
        shown._overlay = Mock()
        with patch.object(screen, "cursor_visible", return_value=False), patch.object(post_match, "REFRESH_SECONDS", 0), \
                patch.object(post_match, "SECONDS_WITHOUT_MOUSE", 0.05):
            shown._follow(self.root / "a.jpg", {}, None, threading.Event())
        shown._overlay.hide.assert_called_once()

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
