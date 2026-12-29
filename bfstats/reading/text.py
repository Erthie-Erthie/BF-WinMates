"""Lettura dei testi con l'OCR integrato in Windows 10/11."""
import re
from functools import lru_cache

from PIL import Image, ImageOps
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

TEXT_SCALE = 2
PADDING = 20     # margine attorno al testo: l'OCR sbaglia se tocca il bordo
# A volte con PADDING l'OCR non trova un nome corto e nitido (4 lettere), con più margine sì. Solo come seconda
# prova: per tutti i testi cambierebbe altre letture giuste (una "U" letta come "lJ")
WIDE_PADDING = 40

# Lettere cirilliche (e greche) uguali a quelle latine: da sole non dicono che il nome è scritto in un altro alfabeto
_LATIN_LOOKALIKES = set("АВЕЗКМНОРСТУХаеорсухіјѕІЈЅΑΒΕΗΙΚΜΝΟΡΤΥΧΖοκνρτυχ")
# Cinese, giapponese e coreano: l'OCR separa ogni carattere con uno spazio
_CJK = r"぀-ヿ㐀-鿿가-힯豈-﫿"


def read_lines(image, language=None, padding=PADDING, threshold=None):
    """Righe di testo trovate nel ritaglio, dall'alto in basso. language: una lingua diversa da quella di Windows.
    threshold: da 0 a 255, solo bianco e nero dopo l'ingrandimento (più chiaro di così = testo)."""
    prepared = _prepare(image, padding, threshold)
    return [line.text.strip() for line in _recognize(prepared, language).lines]


def read_other_script(image):
    """Il testo, se è scritto in un altro alfabeto (cirillico, cinese, giapponese, coreano…) e la sua lingua ha il
    riconoscimento del testo installato in Windows; altrimenti None. Senza altre lingue installate non legge nulla."""
    readings = [" ".join(read_lines(image, language)) for language in _other_languages()]
    return best_other_script(readings)


def best_other_script(readings):
    """La lettura con più caratteri di un altro alfabeto, se almeno metà dei suoi caratteri lo sono: il motore di una
    lingua orientale può scambiare qualche lettera latina per un ideogramma."""
    best, best_count = None, 0
    for reading in readings:
        text = re.sub(rf"(?<=[{_CJK}])\s+(?=[{_CJK}])", "", reading).strip()
        letters = [char for char in text if not char.isspace()]
        count = sum(_other_script(char) for char in letters)
        if count > best_count and count * 2 >= len(letters):
            best, best_count = text, count
    return best


def _other_script(char):
    return char.isalpha() and ord(char) > 0x24F and char not in _LATIN_LOOKALIKES


def _prepare(image, padding, threshold):
    gray = image.convert("L")
    gray = ImageOps.autocontrast(gray.resize((gray.width * TEXT_SCALE, gray.height * TEXT_SCALE), Image.LANCZOS))
    if threshold:
        gray = gray.point(lambda value: 255 if value > threshold else 0)
    dark_on_light = ImageOps.invert(gray)
    background = dark_on_light.getpixel((0, 0))
    return ImageOps.expand(dark_on_light, padding, background).convert("RGBA")


def _recognize(image, language):
    writer = DataWriter()
    writer.write_bytes(image.tobytes())
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.RGBA8, image.width, image.height)
    # get() aspetta il risultato senza un ciclo asyncio per ogni testo
    return _engine(language).recognize_async(bitmap).get()


@lru_cache(maxsize=None)
def _engine(language=None):
    """language: il tag di una delle lingue installate ("ja-JP"); senza, la prima lingua del profilo di Windows."""
    if language:
        return OcrEngine.try_create_from_language(_installed()[language])
    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError(
            "OCR di Windows non disponibile: aggiungi una lingua con riconoscimento "
            "del testo in Impostazioni > Data/ora e lingua > Lingua.")
    return engine


@lru_cache(maxsize=1)
def _installed():
    return {language.language_tag: language for language in OcrEngine.available_recognizer_languages}


def _other_languages():
    usual = _engine().recognizer_language.language_tag
    return [tag for tag in _installed() if tag != usual]
