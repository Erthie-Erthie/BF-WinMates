import tempfile
import unittest

from bfstats import hotkey, page_window, tray
from bfstats.config import Config


class HotkeyLabelTest(unittest.TestCase):
    def test_reads_like_the_settings_page(self):
        self.assertEqual(tray.hotkey_label("Ctrl+F12", "it"), "Ctrl + F12")
        self.assertEqual(tray.hotkey_label("Ctrl+Shift+NumAdd", "it"), "Ctrl + Maiusc + Num +")
        self.assertEqual(tray.hotkey_label("Alt+Num7", "en"), "Alt + Num 7")
        self.assertEqual(tray.hotkey_label("Shift+PageDown", "en"), "Shift + Page Down")

    def test_every_key_has_a_label(self):
        for key in [*hotkey.KEYS, *hotkey.MODIFIERS]:
            for language in tray.MESSAGES:
                self.assertTrue(tray.hotkey_label(key, language))


class MenuTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(screenshots_dir=self.folder.name, language="it", capture_hotkey="Ctrl+F12")

    def tearDown(self):
        self.folder.cleanup()

    def texts(self, items):
        return [item and (item[1], item[2]) for item in items]

    def test_hotkey_reminder_only_when_active(self):
        self.assertEqual(self.texts(tray.menu_items(self.config, hotkey_active=True)), [
            ("Apri BF WinMates nel browser", True), ("Apri la cartella degli screenshot", True), None,
            ("Tasto rapido per lo screenshot: Ctrl + F12", False), None, ("Chiudi BF WinMates", True)])
        self.assertEqual(len(tray.menu_items(self.config, hotkey_active=False)), 4)

    def test_missing_folder_cannot_be_opened(self):
        self.config.screenshots_dir = f"{self.folder.name}\\manca"
        self.assertFalse(tray.menu_items(self.config, False)[1][2])

    def test_unknown_language_falls_back_to_english(self):
        self.config.language = "xx"
        self.assertEqual(tray.menu_items(self.config, False)[0][1], "Open BF WinMates in your browser")

    def test_same_entries_in_every_language(self):
        self.assertEqual(set(tray.MESSAGES["it"]), set(tray.MESSAGES["en"]))

    def test_off_by_default(self):
        self.assertFalse(Config().tray_icon)


class PageWindowTest(unittest.TestCase):
    WINDOWS = [(1, "YouTube — Mozilla Firefox"), (2, "BF WinMates — Mozilla Firefox"), (3, "Gmail - Google Chrome")]

    def test_the_window_showing_the_page(self):
        self.assertEqual(page_window.choose(self.WINDOWS, page_open=True), 2)

    def test_page_in_a_hidden_tab_brings_the_top_browser(self):
        self.assertEqual(page_window.choose([self.WINDOWS[0], self.WINDOWS[2]], page_open=True), 1)

    def test_no_page_open_means_opening_one(self):
        self.assertIsNone(page_window.choose([self.WINDOWS[0]], page_open=False))
        self.assertIsNone(page_window.choose([], page_open=True))

    def test_other_titles_with_the_name_do_not_count(self):
        self.assertIsNone(page_window.choose([(4, "BF WinMatesX - Google Chrome")], page_open=False))


if __name__ == "__main__":
    unittest.main()
