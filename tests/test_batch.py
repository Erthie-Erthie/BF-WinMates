"""I .bat che si aprono con un doppio clic: cmd li legge bene solo con le righe CRLF e senza lettere accentate."""
import unittest

from bfstats.config import PROJECT_DIR


class BatchFiles(unittest.TestCase):
    def test_cmd_can_read_them(self):
        for name in ("installa.bat", "disinstalla.bat"):
            content = (PROJECT_DIR / name).read_bytes()
            with self.subTest(name):
                self.assertEqual(content.count(b"\n"), content.count(b"\r\n"))
                # disinstalla.bat: dopo :powershell il testo lo legge PowerShell, in UTF-8
                content.split(b"\r\n:powershell\r\n")[0].decode("ascii")


if __name__ == "__main__":
    unittest.main()
