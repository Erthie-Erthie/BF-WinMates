"""Ogni testo dell'interfaccia passato a t() deve avere la traduzione inglese e spagnola."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "docs" / "js"
LANGUAGES = ("en", "es")
# t('testo') o tParts('testo', ...): la chiave deve essere un solo testo fra apici, senza ${} né +
CALL = re.compile(r"\b(?:t|tParts)\(\s*'((?:[^'\\\n]|\\.)*)'(\s*\+)?")
WRONG_CALL = re.compile(r"\b(?:t|tParts)\(\s*[`\"]")
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def load_dictionary(language):
    text = (SCRIPTS / "locales" / f"{language}.js").read_text(encoding="utf-8-sig")
    body = text[text.index("export default") + len("export default"):]
    return json.loads(body[:body.rindex("}") + 1])


def used_keys(paths):
    """{chiave: file} e i problemi di scrittura delle chiamate."""
    keys, problems = {}, []
    for path in paths:
        source = path.read_text(encoding="utf-8")
        for found in CALL.finditer(source):
            key = re.sub(r"\\(.)", r"\1", found.group(1))
            keys.setdefault(key, path.name)
            if found.group(2):
                problems.append(f"{path.name}: chiave spezzata con +: {key}")
        problems += [f"{path.name}: chiave non fra apici semplici vicino a: {source[m.start():m.start() + 40]}"
                     for m in WRONG_CALL.finditer(source)]
    return keys, problems


def missing_translations(keys, dictionaries):
    problems = []
    for key, file in keys.items():
        for language, dictionary in dictionaries.items():
            if key not in dictionary:
                problems.append(f"{file}: manca {language}: {key}")
            elif set(PLACEHOLDER.findall(dictionary[key])) != set(PLACEHOLDER.findall(key)):
                problems.append(f"{file}: graffe diverse in {language}: {key}")
    return problems


class Translations(unittest.TestCase):
    def test_every_text_is_translated(self):
        keys, problems = used_keys(sorted(SCRIPTS.rglob("*.js")))
        dictionaries = {language: load_dictionary(language) for language in LANGUAGES}
        problems += missing_translations(keys, dictionaries)
        self.assertEqual([], problems)

    def test_translations_keep_placeholders(self):
        for language in LANGUAGES:
            for key, value in load_dictionary(language).items():
                with self.subTest(language=language, key=key):
                    self.assertEqual(set(PLACEHOLDER.findall(key)), set(PLACEHOLDER.findall(value)))


if __name__ == "__main__":
    unittest.main()
