"""Ricrea i modelli delle cifre dagli screenshot verificati a mano.

Uso:  .venv\\Scripts\\python -m tools.build_digits
Legge tests/local/verified.json: serve solo se il gioco cambia font o se si
aggiungono screenshot (altre risoluzioni) che vengono letti male.
"""
import json

from PIL import Image

from bfstats.columns import player_key
from bfstats.reading import digits, layout
from tests.local_data import load_verified

MIN_NOVELTY = 0.04      # modelli più simili di così sono doppioni

CARD_REGIONS = {
    "level": layout.CARD_LEVEL, "score": layout.CARD_SCORE, "kills": layout.CARD_KILLS,
    "deaths": layout.CARD_DEATHS, "assists": layout.CARD_ASSISTS,
    "highlight_value": layout.CARD_HIGHLIGHT_VALUE,
}


def main():
    templates = {str(digit): [] for digit in range(10)}
    for path, match, card_order in load_verified():
        with Image.open(path) as source:
            image = source.convert("RGB")
        for region, value in _numbers(match, card_order):
            glyphs = digits.extract_glyphs(image.crop(region.to_pixels(*image.size)))
            if len(glyphs) != len(str(value)):
                print(f"{path.name}: {value} non isolato correttamente, ignorato")
                continue
            for label, glyph in zip(str(value), glyphs):
                known = templates[label]
                if all(digits.distance(glyph, other) > MIN_NOVELTY for other in known):
                    known.append(glyph)
    stored = {label: [glyph.hex() for glyph in glyphs] for label, glyphs in templates.items()}
    digits.TEMPLATES_PATH.write_text(json.dumps(stored, indent=0), encoding="utf-8")
    print({label: len(glyphs) for label, glyphs in templates.items()})


def _numbers(match, card_order):
    yield layout.SQUAD_KILLS, match["squad_kills"]
    yield layout.SQUAD_DAMAGE, match["squad_damage"]
    for slot, offset in zip(card_order, layout.card_offsets(len(card_order))):
        for field, region in CARD_REGIONS.items():
            yield region.shifted(offset), match[player_key(slot, field)]


if __name__ == "__main__":
    main()
