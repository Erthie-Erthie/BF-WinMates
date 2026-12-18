"""Un piccolo avviso in alto sullo schermo del gioco, per qualche secondo.

È una finestra di Windows sempre in primo piano che non prende mai il focus (il gioco resta attivo, anche a
schermo intero) e lascia passare i clic. Il disegno lo fa Pillow, Windows lo mostra e basta.
"""
import ctypes
import threading
import time
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import screen

# note: accettato, ma qualcosa era diverso dal solito (il blu dei dati della pagina)
COLORS = {"ok": "#2e9e5b", "note": "#338ced", "problem": "#f5a524", "wrong": "#d9473f"}
# Quanto resta sullo schermo: gli errori più a lungo, perché vanno letti (chiesto dall'utente)
SECONDS = {"ok": 3.5, "note": 3.5, "problem": 6, "wrong": 6}
_BACKGROUND, _TEXT, _DETAIL = "#16191d", "#ffffff", "#c9ced6"
_TRANSPARENT = (255, 0, 255)        # gli angoli fuori dal bordo arrotondato
_FONTS = Path(r"C:\Windows\Fonts")

_user32, _gdi32, _kernel32 = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.kernel32
_LRESULT = ctypes.c_ssize_t
_WNDPROC = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.DefWindowProcW.restype = _LRESULT
_user32.CreateWindowExW.restype = wintypes.HWND
_user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                    wintypes.HINSTANCE, wintypes.LPVOID]
_user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
_user32.BeginPaint.restype = wintypes.HDC
_gdi32.SetDIBitsToDevice.argtypes = [wintypes.HDC] + [ctypes.c_int] * 4 + [ctypes.c_int] * 2 + [wintypes.UINT] * 2 \
    + [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE

_EX_STYLE = 0x8 | 0x80 | 0x80000 | 0x20 | 0x8000000      # in primo piano, senza icona, trasparente, mai attiva
_POPUP, _SHOW_NO_ACTIVATE = 0x80000000, 4
_WM_DESTROY, _WM_PAINT, _WM_TIMER, _WM_CLOSE = 0x2, 0xF, 0x113, 0x10
_CLASS_NAME = "BFWinMatesToast"


class _PaintStruct(ctypes.Structure):
    _fields_ = [("hdc", wintypes.HDC), ("fErase", wintypes.BOOL), ("rcPaint", wintypes.RECT),
                ("fRestore", wintypes.BOOL), ("fIncUpdate", wintypes.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


class _BitmapInfo(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


def picture(title, detail, kind, scale=1.0):
    """L'avviso disegnato: titolo in grassetto, una riga sotto, una barra colorata a sinistra."""
    bold = ImageFont.truetype(str(_FONTS / "segoeuib.ttf"), round(20 * scale))
    regular = ImageFont.truetype(str(_FONTS / "segoeui.ttf"), round(16 * scale))
    pad, bar = round(16 * scale), round(6 * scale)
    width = min(round(640 * scale), max(round(300 * scale), round(max(
        bold.getlength(title), regular.getlength(detail)) + 2 * pad + bar)))
    height = round(76 * scale) if detail else round(52 * scale)
    image = Image.new("RGB", (width, height), _TRANSPARENT)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=round(10 * scale), fill=_BACKGROUND)
    draw.rectangle((0, round(10 * scale), bar - 1, height - round(10 * scale)), fill=COLORS[kind])
    draw.text((bar + pad, round(12 * scale)), title, font=bold, fill=_TEXT)
    if detail:
        while regular.getlength(detail) > width - 2 * pad - bar and len(detail) > 1:
            detail = detail[:-2] + "…"
        draw.text((bar + pad, round(44 * scale)), detail, font=regular, fill=_DETAIL)
    return image


class Toasts:
    """Mostra un avviso per volta: uno nuovo chiude quello di prima."""

    def __init__(self):
        self._lock = threading.Lock()
        self._current = None

    def show(self, title, detail, kind):
        threading.Thread(target=self._run, args=(title, detail, kind), daemon=True).start()

    def hide(self):
        """Toglie l'avviso visibile e aspetta che sparisca (al massimo mezzo secondo)."""
        with self._lock:
            window = self._current
        if not window:
            return
        _user32.PostMessageW(window, _WM_CLOSE, 0, 0)
        deadline = time.monotonic() + 0.5
        while self._current == window and time.monotonic() < deadline:
            time.sleep(0.01)

    def _run(self, title, detail, kind):
        _, (left, top, right, bottom) = screen.foreground_monitor()
        image = picture(title, detail, kind, scale=max(1.0, (bottom - top) / 1080))
        pixels = image.convert("RGBA").tobytes("raw", "BGRA")
        info = _BitmapInfo(ctypes.sizeof(_BitmapInfo), image.width, -image.height, 1, 32, 0)

        def procedure(window, message, wparam, lparam):
            if message == _WM_PAINT:
                paint = _PaintStruct()
                device = _user32.BeginPaint(window, ctypes.byref(paint))
                _gdi32.SetDIBitsToDevice(device, 0, 0, image.width, image.height, 0, 0, 0, image.height,
                                         pixels, ctypes.byref(info), 0)
                _user32.EndPaint(window, ctypes.byref(paint))
                return 0
            if message == _WM_TIMER:
                _user32.DestroyWindow(window)
                return 0
            if message == _WM_DESTROY:
                _user32.PostQuitMessage(0)
                return 0
            return _user32.DefWindowProcW(window, message, wparam, lparam)

        callback = _WNDPROC(procedure)      # va tenuto finché la finestra esiste
        instance = _kernel32.GetModuleHandleW(None)
        _register_class(instance)
        x, y = left + (right - left - image.width) // 2, top + round(40 * (bottom - top) / 1080)
        window = _user32.CreateWindowExW(_EX_STYLE, _CLASS_NAME, None, _POPUP, x, y, image.width, image.height,
                                         None, None, instance, None)
        # La procedura si collega dopo: la classe ne ha una sola, ogni avviso disegna il suo
        _user32.SetWindowLongPtrW(window, -4, ctypes.cast(callback, ctypes.c_void_p))
        _user32.SetLayeredWindowAttributes(window, 0xFF00FF, 240, 0x1 | 0x2)        # colore trasparente e opacità
        with self._lock:
            if self._current:
                _user32.PostMessageW(self._current, _WM_CLOSE, 0, 0)
            self._current = window
        _user32.ShowWindow(window, _SHOW_NO_ACTIVATE)
        _user32.SetTimer(window, 1, round(SECONDS[kind] * 1000), None)
        message = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            _user32.TranslateMessage(ctypes.byref(message))
            _user32.DispatchMessageW(ctypes.byref(message))
        with self._lock:
            if self._current == window:
                self._current = None
        del callback


_registered = threading.Lock()
_class_ready = False


def _register_class(instance):
    global _class_ready
    with _registered:
        if _class_ready:
            return

        class WndClass(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p),
                        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                        ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
                        ("hIconSm", wintypes.HICON)]

        default = ctypes.cast(_user32.DefWindowProcW, ctypes.c_void_p)
        _user32.RegisterClassExW(ctypes.byref(WndClass(ctypes.sizeof(WndClass), 0, default, 0, 0, instance, None, None,
                                                       None, None, _CLASS_NAME, None)))
        _class_ready = True
