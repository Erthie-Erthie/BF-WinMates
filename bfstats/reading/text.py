"""Lettura dei testi con l'OCR integrato in Windows 10/11."""
import asyncio
from functools import lru_cache

from PIL import Image, ImageOps
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

TEXT_SCALE = 2
PADDING = 20     # margine attorno al testo: l'OCR sbaglia se tocca il bordo


def read_lines(image):
    """Righe di testo trovate nel ritaglio, dall'alto in basso."""
    return [line.text.strip() for line in asyncio.run(_recognize(_prepare(image))).lines]


def _prepare(image):
    gray = image.convert("L")
    gray = gray.resize((gray.width * TEXT_SCALE, gray.height * TEXT_SCALE), Image.LANCZOS)
    dark_on_light = ImageOps.invert(ImageOps.autocontrast(gray))
    background = dark_on_light.getpixel((0, 0))
    return ImageOps.expand(dark_on_light, PADDING, background).convert("RGBA")


async def _recognize(image):
    writer = DataWriter()
    writer.write_bytes(image.tobytes())
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.RGBA8, image.width, image.height)
    return await _engine().recognize_async(bitmap)


@lru_cache(maxsize=1)
def _engine():
    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError(
            "OCR di Windows non disponibile: aggiungi una lingua con riconoscimento "
            "del testo in Impostazioni > Data/ora e lingua > Lingua.")
    return engine
