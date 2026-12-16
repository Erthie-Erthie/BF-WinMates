import io
import json
import platform
import tempfile
import unittest
import zipfile
from http.client import IncompleteRead
from pathlib import Path
from unittest.mock import patch

from bfstats import updates
from bfstats.app import App
from bfstats.config import Config


def make_archive(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, text in files.items():
            archive.writestr(f"bf-winmates-abc/{path}", text)
    return buffer.getvalue()


class UpdatesTest(unittest.TestCase):
    """Una cartella finta del programma e un GitHub finto."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        self.write("bfstats/app.py", "vecchio")
        self.write("requirements.txt", "pillow")
        self.write("data/config.json", "mio")
        self.published = {"bfstats/app.py": "nuovo", "docs/js/extra.js": "aggiunto", "requirements.txt": "pillow"}
        self.tag, self.requests = "v1.0.0", []
        for name, value in {
            "PROJECT_DIR": self.project, "DATA_DIR": self.project / "data",
            "INSTALLED_PATH": self.project / "data" / "version.json",
            "DEVELOPMENT_PATH": self.project / ".dev", "_problem": None, "_download": self.download,
        }.items():
            patcher = patch.object(updates, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write(self, path, text):
        (self.project / path).parent.mkdir(parents=True, exist_ok=True)
        (self.project / path).write_text(text, encoding="utf-8")

    def read(self, path):
        return (self.project / path).read_text(encoding="utf-8")

    def download(self, url):
        self.requests.append(url)
        if url == updates.LATEST_URL:
            return json.dumps({"tag_name": self.tag, "published_at": "2026-01-02T10:00:00Z",
                               "html_url": f"https://github.com/x/y/releases/tag/{self.tag}"}).encode()
        self.assertEqual(url, updates.ARCHIVE_URL + self.tag)      # la release, non l'ultimo commit
        return make_archive(self.published)

    def test_new_version_replaces_the_program_but_not_the_data(self):
        self.assertTrue(updates.install_latest())
        self.assertEqual(self.read("bfstats/app.py"), "nuovo")
        self.assertEqual(self.read("docs/js/extra.js"), "aggiunto")
        self.assertEqual(self.read("data/config.json"), "mio")
        self.assertEqual(updates.status()["installed"]["version"], "1.0.0")
        self.assertEqual({path.name for path in (self.project / "data").iterdir()}, {"config.json", "version.json"})

    def test_same_version_is_not_downloaded_again(self):
        updates.install_latest()
        self.requests.clear()
        self.assertFalse(updates.install_latest())
        self.assertEqual(self.requests, [updates.LATEST_URL])
        self.tag = "v1.1.0"
        self.assertTrue(updates.install_latest())
        self.assertEqual(updates.status()["installed"]["version"], "1.1.0")

    def test_development_pc_is_never_updated(self):
        self.write(".dev", platform.node())
        self.assertFalse(updates.install_latest())
        self.assertEqual(self.requests, [])
        self.write(".dev", "un-altro-pc")       # cartella copiata altrove
        self.assertTrue(updates.install_latest())

    def test_without_network_the_current_version_stays(self):
        with patch.object(updates, "_download", side_effect=OSError("senza rete")):
            self.assertFalse(updates.install_latest())
        self.assertEqual(self.read("bfstats/app.py"), "vecchio")
        self.assertEqual(updates.status()["problem"], "senza rete")

    def test_a_download_interrupted_halfway_does_not_stop_the_program(self):
        with patch.object(updates, "_download", side_effect=IncompleteRead(b"")):
            self.assertFalse(updates.install_latest())

    def test_update_from_the_page_asks_for_a_restart_only_when_something_changed(self):
        app = App(Config(), storage=None)
        self.assertTrue(app.update_program())
        self.assertTrue(app.restart_requested.is_set())

        app = App(Config(), storage=None)
        self.assertFalse(app.update_program())
        with patch.object(updates, "_download", side_effect=OSError("senza rete")):
            self.assertRaisesRegex(ValueError, "senza rete", app.update_program)
        self.assertFalse(app.update_program())      # il problema di prima non resta
        self.assertFalse(app.restart_requested.is_set())

    def test_damaged_archive_changes_nothing(self):
        latest = self.download(updates.LATEST_URL)
        with patch.object(updates, "_download", side_effect=[latest, b"non uno zip"]):
            self.assertFalse(updates.install_latest())
        self.assertEqual(self.read("bfstats/app.py"), "vecchio")
        self.assertEqual(updates.status()["installed"], {})

    def test_new_requirements_are_installed_before_the_files(self):
        self.published["requirements.txt"] = "pillow\naltro"
        with patch.object(updates.subprocess, "run", side_effect=updates.subprocess.SubprocessError("pip")) as run:
            self.assertFalse(updates.install_latest())
        self.assertIn("pip", run.call_args.args[0])
        self.assertEqual(self.read("bfstats/app.py"), "vecchio")
        self.assertEqual(self.read("requirements.txt"), "pillow")
