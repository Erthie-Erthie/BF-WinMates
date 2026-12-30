"""Lettura degli screenshot verificati a mano (saltata se non ci sono)."""
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from bfstats.columns import NAME_KEYS
from bfstats.names import skeleton
from bfstats.reading import layout
from bfstats.reading.digits import GLYPH_HEIGHT, GLYPH_WIDTH, _templates, read_number
from bfstats.reading.glyphs import exact_lookalikes
from bfstats.reading.reader import (
    NotAMatchScreenshot, _battle_royale, _completes, _read_duration, _read_name, read_match)
from bfstats.reading.text import best_other_script
from tests.local_data import load_verified

VERIFIED = load_verified()


def is_21_9(path):
    with Image.open(path) as image:
        return image.width > image.height * 2


ORIGINAL_21_9 = [entry for entry in VERIFIED if is_21_9(entry[0])]


def to_16_9(image, height):
    """Simula altre risoluzioni 16:9: centro invariato, testata e durata spostate verso i bordi."""
    old_width, old_height = image.size
    new_width = old_height * 16 // 9
    cut = (old_width - new_width) // 2
    result = image.crop((cut, 0, cut + new_width, old_height))
    for region, shift in ((layout.HEADER, 0), (layout.MATCH_TIME, new_width - old_width)):
        left, top, right, bottom = region.to_pixels(old_width, old_height)
        result.paste(image.crop((left, top, right, bottom)), (left + shift, top))
    return result.resize((height * 16 // 9, height), Image.LANCZOS)


@unittest.skipUnless(VERIFIED, "nessuno screenshot verificato su questo PC")
class ReadingTest(unittest.TestCase):
    def assert_same(self, got, expected):
        """I nick si confrontano a meno delle lettere che l'OCR non distingue."""
        for key, value in expected.items():
            if key in NAME_KEYS:
                if key != NAME_KEYS[0]:     # il proprio nick è corretto da NameBook
                    self.assertEqual(skeleton(got[key]), skeleton(value), key)
            else:
                self.assertEqual(got[key], value, key)

    def test_original_screenshots(self):
        for path, expected, _ in VERIFIED:
            with self.subTest(path.name):
                self.assert_same(read_match(path), expected)

    def test_simulated_16_9(self):
        for height in (1440, 1080):
            for path, expected, _ in ORIGINAL_21_9:
                with self.subTest(path.name, height=height), tempfile.TemporaryDirectory() as folder:
                    target = Path(folder) / "16-9.bmp"      # senza compressione: si scrive e si rilegge più in fretta
                    with Image.open(path) as image:
                        to_16_9(image.convert("RGB"), height).save(target)
                    got = read_match(target)
                    numbers = {k: v for k, v in expected.items() if isinstance(v, int)}
                    self.assertEqual({k: got.get(k) for k in numbers}, numbers)
                    self.assertEqual(got["mode"], expected["mode"])
                    # Ridotta, la durata sopra un'esplosione può non leggersi (finisce fra i dati da controllare):
                    # l'importante è che non sia letta sbagliata. Alla dimensione originale deve esserci sempre
                    if got["duration"] is not None or height == 1440:
                        self.assertEqual(got["duration"], expected["duration"])

    def test_simulated_duo(self):
        """Due schede centrate, come ci si aspetta nelle partite Duo."""
        path, expected, order = VERIFIED[0]
        with Image.open(path) as source, tempfile.TemporaryDirectory() as folder:
            image = source.convert("RGB")
            card = (layout.REF_WIDTH // 2 - layout.CARD_PITCH // 2, 790,
                    layout.REF_WIDTH // 2 + layout.CARD_PITCH // 2, 1210)
            quad, duo = layout.card_offsets(4), layout.card_offsets(2)
            cards = [image.crop((card[0] + dx, card[1], card[2] + dx, card[3])) for dx in quad[2:]]
            image.paste((10, 14, 16), (0, card[1], image.width, card[3]))
            for content, dx in zip(cards, duo):
                image.paste(content, (card[0] + dx, card[1]))
            target = Path(folder) / "duo.png"
            image.save(target)
            got = read_match(target)
        for slot, original in zip((1, 2), sorted(order[2:])):
            self.assertEqual(got[f"p{slot}_score"], expected[f"p{original}_score"])
        self.assertNotIn("p3_score", got)

    def test_simulated_trio_with_a_crashed_player(self):
        """Uno è crashato: restano due schede centrate, e chi ha fatto lo screenshot resta il primo."""
        trios = [entry for entry in VERIFIED if entry[1]["mode"] == "Trio"]
        if not trios:
            self.skipTest("nessuno screenshot Trio verificato su questo PC")
        path, expected, order = trios[0]
        with Image.open(path) as source, tempfile.TemporaryDirectory() as folder:
            image = source.convert("RGB")

            def box(dx):
                middle = layout.REF_WIDTH // 2 + dx
                return layout.Region(middle - layout.CARD_PITCH // 2, 790,
                                     middle + layout.CARD_PITCH // 2, 1210).to_pixels(*image.size)

            kept = [i for i, player in enumerate(order) if player != 3]
            cards = [image.crop(box(layout.card_offsets(3)[i])) for i in kept]
            image.paste((10, 14, 16), (0, box(0)[1], image.width, box(0)[3]))
            for content, dx in zip(cards, layout.card_offsets(2)):
                image.paste(content, box(dx)[:2])
            target = Path(folder) / "trio.png"
            image.save(target)
            got = read_match(target)
        self.assertEqual(got["mode"], "Trio")
        for slot in (1, 2):
            self.assertEqual(got[f"p{slot}_score"], expected[f"p{slot}_score"])
        self.assertNotIn("p3_score", got)

    def test_other_images_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "altro.png"
            Image.new("RGB", (1920, 1080), (40, 60, 80)).save(target)
            with self.assertRaises(NotAMatchScreenshot):
                read_match(target)


class NumberTest(unittest.TestCase):
    def test_a_light_background_next_to_the_number_is_not_a_digit(self):
        """Lo sfondo chiaro accanto allo stemma del livello, alto quanto il riquadro, faceva leggere "1"."""
        image = Image.new("RGB", (68, 40), "#300000")
        zero = dict(_templates())["0"]
        image.paste(Image.frombytes("L", (GLYPH_WIDTH, GLYPH_HEIGHT), zero).convert("RGB")
                    .resize((18, 24), Image.BICUBIC), (20, 8), Image.frombytes(
                        "L", (GLYPH_WIDTH, GLYPH_HEIGHT), zero).resize((18, 24), Image.BICUBIC))
        self.assertEqual(read_number(image), 0)
        ImageDraw.Draw(image).rectangle((63, 0, 68, 40), fill="white")
        self.assertEqual(read_number(image), 0)


class TitleTest(unittest.TestCase):
    def test_battle_royale_from_the_title(self):
        self.assertEqual(_battle_royale("RAPID ROYALE TRIO"), "Trio")
        self.assertEqual(_battle_royale("BATTLE ROYALE QUAD"), "Quad")
        self.assertEqual(_battle_royale("BATTLE ROYALE QUADS"), "Quad")
        self.assertEqual(_battle_royale("BATTLE ROYALE DUO"), "Duo")
        self.assertIsNone(_battle_royale("SQUAD DEATHMATCH"))

    def test_ranked_comes_before_the_squad_size(self):
        self.assertEqual(_battle_royale("RANKED BATTLE ROYALE QUADS"), "Ranked")
        self.assertEqual(_battle_royale("RANKED BATTLE ROYALE"), "Ranked")
        self.assertEqual(_battle_royale("BATTLE ROYALE CLASSIFICATA"), "Ranked")
        self.assertEqual(_battle_royale("UNRANKED QUAD"), "Quad")

    def test_casual_comes_before_the_squad_size(self):
        for title in ("AMATORIALE BATTLE ROYALE QUAD", "CASUAL BATTLE ROYALE QUADS", "AMAT0RIALE BATTLE ROYALE QUAD"):
            self.assertEqual(_battle_royale(title), "Casual")


class DurationTest(unittest.TestCase):
    def read(self, by_level):
        class Screen:
            def lines(self, region, white_above=None):
                return by_level.get(white_above, ["VICTORY"])

        return _read_duration(Screen())

    def test_with_the_colon(self):
        self.assertEqual(self.read({None: ["VICTORY", "06:29"]}), "06:29")

    def test_without_the_colon_two_levels_must_agree(self):
        # Le letture vere di uno screenshot con il fuoco dietro la durata
        self.assertEqual(self.read({160: ["VICTORY", "0609"], 170: ["V'CTORY", "0629"],
                                    180: ["V'CTORY", "0629"]}), "06:29")
        self.assertIsNone(self.read({160: ["VICTORY", "0609"], 170: ["V'CTORY", "0629"]}))
        self.assertIsNone(self.read({170: ["0699"], 180: ["0699"]}))   # 99 secondi non esistono


class EastAsianTest(unittest.TestCase):
    """Nomi disegnati con i font di Windows come nel riquadro del nome di uno screenshot alto 1440 px: le maiuscole
    latine sono alte 22 px, gli ideogrammi 34 (misurati su screenshot veri)."""
    FONTS = Path("C:/Windows/Fonts")

    def card(self, text, font, reference, height, size=(288, 40), center=18):
        from PIL import ImageDraw, ImageFont
        image = Image.new("RGB", size, (38, 44, 50))
        draw = ImageDraw.Draw(image)
        measure = ImageFont.truetype(str(self.FONTS / font), 40)
        box = draw.textbbox((0, 0), reference, font=measure)
        face = ImageFont.truetype(str(self.FONTS / font), round(40 * height / (box[3] - box[1])))
        box = draw.textbbox((0, 0), reference, font=face)
        draw.text((2, center - (box[1] + box[3]) / 2), text, font=face, fill=(205, 210, 214))
        return image

    def test_shapes(self):
        from bfstats.reading.east_asian import is_east_asian
        latin = [("Erthie", "bahnschrift.ttf"), ("ÇÁÑÉÍÓÚ", "bahnschrift.ttf"), ("Qjgpy|ÅÄÖ", "bahnschrift.ttf"),
                 ("gypsy_jaguar", "bahnschrift.ttf"), ("ДМИТРИЙ", "bahnschrift.ttf")]
        others = [("落雨潇潇", "msyhbd.ttc"), ("龍", "msyhbd.ttc"), ("さくら", "YuGothB.ttc"), ("김철수", "malgunbd.ttf")]
        missing = [font for _, font in latin + others if not (self.FONTS / font).exists()]
        if missing:
            self.skipTest(f"mancano i font {missing}")
        for text, font in latin:
            with self.subTest(text):
                self.assertFalse(is_east_asian(self.card(text, font, "H", 22)))
        for text, font in others:
            for size in ((288, 40), (216, 30)):         # 1440p e 1080p
                with self.subTest(text, size=size):
                    image = self.card(text, font, "國", 34)
                    self.assertTrue(is_east_asian(image.resize(size, Image.LANCZOS)))
        self.assertFalse(is_east_asian(Image.new("RGB", (288, 40), (38, 44, 50))))      # scheda senza nome


class NameTest(unittest.TestCase):
    def test_long_dash_is_a_hyphen(self):
        class Screen:
            def lines(self, region, white_above=None):
                return ["Nome—X"]

            def other_script(self, region):
                return None

            def lookalikes(self, region, name):
                return name

        self.assertEqual(_read_name(Screen(), None), "Nome-X")

    def test_the_reading_that_finds_the_lost_letters(self):
        """Nomi inventati, con gli errori visti su uno stemma chiaro: manca la prima lettera o diverse in mezzo."""
        for usual in ("ilvestro84", "il est o8", "ilv s"):
            self.assertTrue(_completes("Silvestro84", usual), usual)
        # Una lettera diversa, le stesse lettere o qualcuna in meno: resta la lettura normale
        for whiter, usual in (("SilvestroHlJN", "SilvestroHUN"), ("Silvestro84", "Silvestro 84"), ("ilvestro84", "Silvestro84")):
            self.assertFalse(_completes(whiter, usual), usual)

    def test_lookalikes_by_shape(self):
        """Disegnate con le misure del font a 1440p: O alta, o bassa, 0 con la barra, 1 con il trattino, l un'asta."""
        image = Image.new("RGB", (288, 40), (30, 35, 40))
        draw, white = ImageDraw.Draw(image), (230, 230, 230)
        # Da sinistra: O, o, 0, 1, una minuscola qualsiasi, l. Il fondo delle lettere è a 32, le alte iniziano a 11
        draw.ellipse((4, 11, 17, 32), outline=white, width=3)
        draw.ellipse((24, 17, 37, 32), outline=white, width=3)
        draw.ellipse((44, 11, 57, 32), outline=white, width=3)
        draw.line((46, 30, 55, 13), fill=white, width=3)
        draw.rectangle((69, 11, 71, 32), fill=white)
        draw.line((64, 15, 69, 11), fill=white, width=2)
        draw.rectangle((78, 17, 90, 32), fill=white)
        draw.rectangle((97, 11, 99, 32), fill=white)
        self.assertEqual(exact_lookalikes("0OO|a1", image), "Oo01al")
        self.assertEqual(exact_lookalikes("0OO|a1", image.resize((216, 30), Image.LANCZOS)), "Oo01al")    # 1080p
        self.assertEqual(exact_lookalikes("0OO|1", image), "0OO|1")     # una lettera in meno: non si sa quale

    def test_other_scripts(self):
        # Gli ideogrammi senza gli spazi che l'OCR mette fra l'uno e l'altro
        self.assertEqual(best_other_script(["Player1", "龍 之 介"]), "龍之介")
        self.assertEqual(best_other_script(["김 철 수"]), "김철수")
        self.assertEqual(best_other_script(["Дмитрий"]), "Дмитрий")
        # Lettere cirilliche uguali a quelle latine: il nome è latino
        self.assertIsNone(best_other_script(["ВОВ", "Player"]))
        # Una lettera latina scambiata per un ideogramma non basta
        self.assertIsNone(best_other_script(["Player丨"]))
        self.assertIsNone(best_other_script([]))
