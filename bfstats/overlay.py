"""Una finestra sopra il gioco: sempre in primo piano, non prende mai il focus (il gioco resta attivo, anche a schermo
intero). Mostra un'immagine già disegnata; se ha dei pulsanti riceve i loro clic, altrimenti li lascia passare al gioco.

La usano l'avviso degli screenshot (toast.py) e il post-partita (post_match.py); shutter.py ne condivide la classe di Windows.
"""
import ctypes
import threading
import time
from ctypes import wintypes

from . import screen

TRANSPARENT = (255, 0, 255)        # il colore che non si vede: gli angoli fuori dal bordo arrotondato
_COLOR_KEY, _OPACITY = 0xFF00FF, 250        # quasi opaca: i numeri si leggono anche su uno sfondo chiaro

_user32, _gdi32, _kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")
_LRESULT = ctypes.c_ssize_t
_WNDPROC = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

_TOPMOST, _TOOL_WINDOW, _LAYERED, _CLICK_THROUGH, _NO_ACTIVATE = 0x8, 0x80, 0x80000, 0x20, 0x8000000
_WITH_CLICKS_STYLE = _TOPMOST | _TOOL_WINDOW | _LAYERED | _NO_ACTIVATE
CLICK_THROUGH_STYLE = _WITH_CLICKS_STYLE | _CLICK_THROUGH
POPUP, SHOW_NO_ACTIVATE = 0x80000000, 4
_WM_DESTROY, _WM_PAINT, _WM_CLOSE, _WM_SETCURSOR, _WM_MOUSEACTIVATE = 0x2, 0xF, 0x10, 0x20, 0x21
_WM_TIMER, _WM_LBUTTONUP, _WM_REDRAW = 0x113, 0x202, 0x8001
_MA_NOACTIVATE = 3
_ARROW, _HAND = 32512, 32649
_MOVE_FLAGS = 0x10 | 0x4                # non attivarla, non cambiare l'ordine delle finestre
CLASS_NAME = "BFWinMatesOverlay"


class _PaintStruct(ctypes.Structure):
    _fields_ = [("hdc", wintypes.HDC), ("fErase", wintypes.BOOL), ("rcPaint", wintypes.RECT),
                ("fRestore", wintypes.BOOL), ("fIncUpdate", wintypes.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


class BitmapInfo(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class _WndClass(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]


_user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.DefWindowProcW.restype = _LRESULT
_user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WndClass)]
_user32.CreateWindowExW.restype = wintypes.HWND
_user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                    wintypes.HINSTANCE, wintypes.LPVOID]
_user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
_user32.DestroyWindow.argtypes = [wintypes.HWND]
_user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
_user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UpdateWindow.argtypes = [wintypes.HWND]
_user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
_user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, wintypes.BYTE, wintypes.DWORD]
_user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
_user32.LoadCursorW.restype = wintypes.HANDLE
_user32.SetCursor.argtypes = [wintypes.HANDLE]
_user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
_user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(_PaintStruct)]
_user32.BeginPaint.restype = wintypes.HDC
_user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(_PaintStruct)]
_gdi32.SetDIBitsToDevice.argtypes = [wintypes.HDC] + [ctypes.c_int] * 4 + [ctypes.c_int] * 2 + [wintypes.UINT] * 2 \
    + [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE


def scale_of(box):
    """Quanto ingrandire ciò che è disegnato per uno schermo alto 1080 pixel. box: quello dello schermo."""
    return max(1.0, (box[3] - box[1]) / 1080)


def position(size, box, centered):
    """L'angolo in alto a sinistra di una finestra: al centro dello schermo oppure in alto."""
    (width, height), (left, top, right, bottom) = size, box
    return left + (right - left - width) // 2, top + ((bottom - top - height) // 2 if centered else round(40 * (bottom - top) / 1080))


class Overlay:
    """Mostra una finestra per volta: una nuova chiude quella di prima."""

    def __init__(self):
        self._lock = threading.Lock()
        self._current = None        # la finestra visibile
        self._wanted = None         # la richiesta più recente: una finestra ancora da creare può essere già superata
        self._draw = None

    def show(self, draw, seconds=None, centered=False, on_click=None, on_closed=lambda: None):
        """draw(scale) -> (immagine, {nome: (sinistra, alto, destra, basso)}), con le zone da cliccare. seconds: dopo
        quanto sparisce da sola. on_click(nome) e on_closed() girano nel thread della finestra. Restituisce un Event che
        scatta quando si vede (o quando non si vedrà più)."""
        visible = threading.Event()
        with self._lock:
            self._wanted = request = object()
            self._draw = draw
        threading.Thread(target=self._run, args=(request, seconds, centered, on_click, on_closed, visible), daemon=True).start()
        return visible

    def update(self, draw):
        """Ridisegna la finestra visibile."""
        with self._lock:
            self._draw = draw
            if self._current:
                _user32.PostMessageW(self._current, _WM_REDRAW, 0, 0)

    def hide(self):
        """Toglie la finestra e aspetta che sparisca (al massimo mezzo secondo)."""
        with self._lock:
            window, self._wanted = self._current, None
        if not window:
            return
        _user32.PostMessageW(window, _WM_CLOSE, 0, 0)
        deadline = time.monotonic() + 0.5
        while self._current == window and time.monotonic() < deadline:
            time.sleep(0.01)

    def _run(self, request, seconds, centered, on_click, on_closed, visible):
        try:
            self._show_window(request, seconds, centered, on_click, visible)
        finally:
            visible.set()
            with self._lock:
                if self._wanted is request:
                    self._wanted = None
            on_closed()

    def _show_window(self, request, seconds, centered, on_click, visible):
        _, box = screen.foreground_monitor()
        scale = scale_of(box)
        shown = {}

        def load():
            image, areas = self._draw(scale)
            x, y = position(image.size, box, centered)
            shown.update(
                width=image.width, height=image.height, areas=areas,
                pixels=image.convert("RGBA").tobytes("raw", "BGRA"),
                info=BitmapInfo(ctypes.sizeof(BitmapInfo), image.width, -image.height, 1, 32, 0),
                x=x, y=y)

        def area_at(x, y):
            return next((name for name, (x1, y1, x2, y2) in shown["areas"].items() if x1 <= x < x2 and y1 <= y < y2), None)

        def paint(window):
            paint_info = _PaintStruct()
            device = _user32.BeginPaint(window, ctypes.byref(paint_info))
            _gdi32.SetDIBitsToDevice(device, 0, 0, shown["width"], shown["height"], 0, 0, 0, shown["height"],
                                     shown["pixels"], ctypes.byref(shown["info"]), 0)
            _user32.EndPaint(window, ctypes.byref(paint_info))

        def procedure(window, message, wparam, lparam):
            if message == _WM_PAINT:
                paint(window)
                return 0
            if message == _WM_REDRAW:
                load()
                _user32.SetWindowPos(window, None, shown["x"], shown["y"], shown["width"], shown["height"], _MOVE_FLAGS)
                _user32.InvalidateRect(window, None, False)
                return 0
            if message == _WM_MOUSEACTIVATE:        # un clic non toglie il focus al gioco
                return _MA_NOACTIVATE
            if message == _WM_SETCURSOR:
                point = wintypes.POINT()
                _user32.GetCursorPos(ctypes.byref(point))
                _user32.ScreenToClient(window, ctypes.byref(point))
                _user32.SetCursor(_user32.LoadCursorW(None, _HAND if area_at(point.x, point.y) else _ARROW))
                return 1
            if message == _WM_LBUTTONUP:
                x, y = ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short(lparam >> 16 & 0xFFFF).value
                name = area_at(x, y)
                if name and on_click:
                    on_click(name)
                return 0
            if message in (_WM_TIMER, _WM_CLOSE):
                _user32.DestroyWindow(window)
                return 0
            if message == _WM_DESTROY:
                _user32.PostQuitMessage(0)
                return 0
            return _user32.DefWindowProcW(window, message, wparam, lparam)

        load()
        callback = _WNDPROC(procedure)      # va tenuto finché la finestra esiste
        instance = _kernel32.GetModuleHandleW(None)
        register_class(instance)
        style = _WITH_CLICKS_STYLE if on_click else CLICK_THROUGH_STYLE
        window = _user32.CreateWindowExW(style, CLASS_NAME, None, POPUP, shown["x"], shown["y"], shown["width"],
                                         shown["height"], None, None, instance, None)
        # La procedura si collega dopo: la classe ne ha una sola, ogni finestra disegna la sua immagine
        _user32.SetWindowLongPtrW(window, -4, ctypes.cast(callback, ctypes.c_void_p))
        _user32.SetLayeredWindowAttributes(window, _COLOR_KEY, _OPACITY, 0x1 | 0x2)
        with self._lock:
            if self._wanted is not request:     # nel frattempo è stata chiusa o ne è arrivata un'altra
                _user32.DestroyWindow(window)
                return
            if self._current:
                _user32.PostMessageW(self._current, _WM_CLOSE, 0, 0)
            self._current = window
        _user32.ShowWindow(window, SHOW_NO_ACTIVATE)
        _user32.UpdateWindow(window)        # disegnata subito
        visible.set()
        if seconds:
            _user32.SetTimer(window, 1, round(seconds * 1000), None)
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


def register_class(instance):
    global _class_ready
    with _registered:
        if not _class_ready:
            default = ctypes.cast(_user32.DefWindowProcW, ctypes.c_void_p)
            _user32.RegisterClassExW(ctypes.byref(_WndClass(ctypes.sizeof(_WndClass), 0, default, 0, 0, instance, None,
                                                            None, None, None, CLASS_NAME, None)))
            _class_ready = True
