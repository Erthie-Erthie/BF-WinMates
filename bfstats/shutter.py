"""L'animazione dello screenshot, come sull'iPhone: un lampo, poi l'immagine di tutto lo schermo si rimpicciolisce fino al
riquadro del post-partita e si dissolve in quello.

Una finestra a parte, sopra a tutto e che lascia passare i clic: i fotogrammi li compone GDI in memoria e
UpdateLayeredWindow li mostra insieme alla nuova posizione, così nessuno si vede a metà.
"""
import ctypes
import time
from ctypes import wintypes

from PIL import Image, ImageChops

from .overlay import CLASS_NAME, CLICK_THROUGH_STYLE, POPUP, SHOW_NO_ACTIVATE, TRANSPARENT, BitmapInfo, register_class

FLASH_SECONDS, SHRINK_SECONDS = 0.18, 0.55
_FLASH = 0.8                    # quanto è bianco il lampo all'inizio
_DISSOLVE_FROM = 0.55           # a che punto del movimento comincia a comparire il riquadro
_BORDER = 6                     # la cornice bianca dell'immagine che si rimpicciolisce, a 1080p
_WHITE = (255, 255, 255)
_SOURCE_COPY, _ALPHA, _COLOR_ON_COLOR = 0xCC0020, 2, 3
_CLIENT_AREA_ANIMATION = 0x1042

_user32, _gdi32, _msimg32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("msimg32")
_kernel32, _dwmapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("dwmapi")


class _Blend(ctypes.Structure):
    _fields_ = [("operation", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("format", ctypes.c_ubyte)]


_area = [ctypes.c_int] * 4
_user32.CreateWindowExW.restype = wintypes.HWND
_user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *_area,
                                    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
_user32.DestroyWindow.argtypes = [wintypes.HWND]
_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE),
                                        wintypes.HDC, ctypes.POINTER(wintypes.POINT), wintypes.COLORREF,
                                        ctypes.POINTER(_Blend), wintypes.DWORD]
_gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
_gdi32.CreateCompatibleDC.restype = wintypes.HDC
_gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                    wintypes.HANDLE, wintypes.DWORD]
_gdi32.CreateDIBSection.restype = wintypes.HBITMAP
_gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
_gdi32.SelectObject.restype = wintypes.HGDIOBJ
_gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
_gdi32.DeleteDC.argtypes = [wintypes.HDC]
_gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
_gdi32.StretchBlt.argtypes = [wintypes.HDC, *_area, wintypes.HDC, *_area, wintypes.DWORD]
_msimg32.AlphaBlend.argtypes = [wintypes.HDC, *_area, wintypes.HDC, *_area, _Blend]
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE


def is_wanted():
    """No se in Windows sono spenti gli effetti di animazione."""
    enabled = wintypes.BOOL(True)
    _user32.SystemParametersInfoW(_CLIENT_AREA_ANIMATION, 0, ctypes.byref(enabled), 0)
    return bool(enabled.value)


def ease(moment):
    """Parte piano, corre e si posa piano."""
    return 4 * moment ** 3 if moment < 0.5 else 1 - (2 - 2 * moment) ** 3 / 2


def frame_at(start, end, moment):
    """Il rettangolo (sinistra, alto, destra, basso) dell'immagine: da start (moment 0) a end (1)."""
    progress = ease(moment)
    return tuple(round(a + (b - a) * progress) for a, b in zip(start, end))


def crop(size, shape):
    """La parte centrale (x, y, larghezza, altezza) di un'immagine con le proporzioni di shape: non si deforma mai."""
    (width, height), (across, down) = size, shape
    kept_width, kept_height = min(width, round(height * across / down)), min(height, round(width * down / across))
    return (width - kept_width) // 2, (height - kept_height) // 2, max(1, kept_width), max(1, kept_height)


class Shutter:
    """shot: lo screenshot; screen_box: il suo schermo; panel, panel_box: il riquadro su cui finisce. Va creata, usata e
    chiusa nello stesso thread; alla fine di play resta visibile l'ultimo fotogramma, finché non si chiude."""

    def __init__(self, shot, screen_box, panel, panel_box):
        self._screen_box, self._panel_box = screen_box, panel_box
        left, top, right, bottom = screen_box
        self._border = _BORDER * (bottom - top) / 1080
        self._window = None
        self._bitmaps = []
        try:
            self._frame = _Bitmap(Image.new("RGB", (right - left, bottom - top)), self._bitmaps)
            # Rimpicciolire molto un'immagine grande la sgrana: sotto la metà si parte da una già ridotta bene
            self._shots = [_Bitmap(shot, self._bitmaps), _Bitmap(shot.reduce(2), self._bitmaps)]
            self._panel = _Bitmap(_without_corners(panel), self._bitmaps)
            self._white = _Bitmap(Image.new("RGB", (1, 1), _WHITE), self._bitmaps)
            _gdi32.SetStretchBltMode(self._frame.device, _COLOR_ON_COLOR)
            instance = _kernel32.GetModuleHandleW(None)
            register_class(instance)
            self._window = _user32.CreateWindowExW(CLICK_THROUGH_STYLE, CLASS_NAME, None, POPUP, left, top, right - left,
                                                   bottom - top, None, None, instance, None)
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.close()

    def play(self, cancelled):
        """cancelled: un threading.Event che la interrompe."""
        started = time.perf_counter()
        self._draw(0)
        _user32.ShowWindow(self._window, SHOW_NO_ACTIVATE)
        total = FLASH_SECONDS + SHRINK_SECONDS
        while not cancelled.is_set():
            elapsed = min(total, time.perf_counter() - started)
            self._draw(elapsed)
            _dwmapi.DwmFlush()          # al fotogramma successivo dello schermo
            if elapsed == total:
                break

    def close(self):
        if self._window:
            _user32.DestroyWindow(self._window)
            self._window = None
        while self._bitmaps:
            self._bitmaps.pop().delete()

    def _draw(self, elapsed):
        moment = max(0, (elapsed - FLASH_SECONDS) / SHRINK_SECONDS)
        left, top, right, bottom = frame_at(self._screen_box, self._panel_box, moment)
        width, height = right - left, bottom - top
        shot = self._shots[width <= self._shots[1].size[0]]
        _gdi32.StretchBlt(self._frame.device, 0, 0, width, height, shot.device, *crop(shot.size, (width, height)), _SOURCE_COPY)
        border = round(self._border * min(1, moment * 6))
        if border:
            for area in ((0, 0, width, border), (0, height - border, width, border), (0, 0, border, height),
                         (width - border, 0, border, height)):
                self._blend(self._white, area, 1)
        self._blend(self._white, (0, 0, width, height), _FLASH * max(0, 1 - elapsed / FLASH_SECONDS))
        self._blend(self._panel, (0, 0, width, height), (moment - _DISSOLVE_FROM) / (1 - _DISSOLVE_FROM))
        _user32.UpdateLayeredWindow(self._window, None, wintypes.POINT(left, top), wintypes.SIZE(width, height),
                                    self._frame.device, wintypes.POINT(0, 0), 0, _Blend(0, 0, 255, 0), _ALPHA)

    def _blend(self, bitmap, area, opacity):
        if opacity > 0:
            _msimg32.AlphaBlend(self._frame.device, *area, bitmap.device, 0, 0, *bitmap.size, _Blend(0, 0, round(255 * min(1, opacity)), 0))


class _Bitmap:
    """Un'immagine in memoria su cui GDI può disegnare. Si aggiunge da sola a quelle da liberare."""

    def __init__(self, image, created):
        self.size = image.size
        pixels = image.convert("RGBA").tobytes("raw", "BGRA")
        info = BitmapInfo(ctypes.sizeof(BitmapInfo), image.width, -image.height, 1, 32, 0)
        address = ctypes.c_void_p()
        self.device = _gdi32.CreateCompatibleDC(None)
        self._bitmap = _gdi32.CreateDIBSection(None, ctypes.byref(info), 0, ctypes.byref(address), None, 0)
        created.append(self)
        if not self._bitmap:
            raise OSError("Memoria grafica non disponibile")
        ctypes.memmove(address, pixels, len(pixels))
        self._previous = _gdi32.SelectObject(self.device, self._bitmap)

    def delete(self):
        if self._bitmap:
            _gdi32.SelectObject(self.device, self._previous)
            _gdi32.DeleteObject(self._bitmap)
        _gdi32.DeleteDC(self.device)


def _without_corners(panel):
    """Gli angoli trasparenti prendono il colore dello sfondo: nella dissolvenza il magenta si vedrebbe."""
    difference = ImageChops.difference(panel, Image.new("RGB", panel.size, TRANSPARENT)).convert("L")
    corners = difference.point(lambda value: 0 if value else 255)
    filled = panel.copy()
    filled.paste(panel.getpixel((panel.width // 2, 2)), mask=corners)
    return filled
