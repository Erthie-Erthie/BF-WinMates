"""Una finestra sopra il gioco: sempre in primo piano, non prende mai il focus (il gioco resta attivo, anche a schermo
intero). Mostra un'immagine già disegnata; se ha dei pulsanti riceve i loro clic, si sposta trascinandola e si
ridimensiona dalla zona RESIZE, altrimenti lascia passare i clic al gioco.

La usano l'avviso degli screenshot (toast.py) e il post-partita (post_match.py); shutter.py ne condivide la classe di Windows.
"""
import ctypes
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass, replace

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
_WM_TIMER, _WM_REDRAW, _WM_LBUTTONDOWN, _WM_LBUTTONUP = 0x113, 0x8001, 0x201, 0x202
_CLOSE_TIMER, _DRAG_TIMER, _HOVER_TIMER = 1, 2, 3
_DRAG_MILLISECONDS, _HOVER_MILLISECONDS = 10, 80
_LEFT_BUTTON, _RIGHT_BUTTON, _SWAPPED_BUTTONS = 1, 2, 23
_MA_NOACTIVATE = 3
_ARROW, _HAND, _DIAGONAL = 32512, 32649, 32642
_SOURCE_COPY, _COLOR_ON_COLOR = 0xCC0020, 3
_MOVE_FLAGS = 0x10 | 0x4                # non attivarla, non cambiare l'ordine delle finestre
CLASS_NAME = "BFWinMatesOverlay"
TITLE, RESIZE = "title", "resize"       # i nomi delle zone da cui si sposta e si ridimensiona
HINT = "hint:"                           # così cominciano le zone con una spiegazione, che si vede passandoci sopra
MIN_ZOOM, MAX_ZOOM = 0.6, 1.8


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
_gdi32.StretchDIBits.argtypes = [wintypes.HDC] + [ctypes.c_int] * 8 + [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, wintypes.DWORD]
_gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
_user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE


def scale_of(box):
    """Quanto ingrandire ciò che è disegnato per uno schermo alto 1080 pixel. box: quello dello schermo."""
    return max(1.0, (box[3] - box[1]) / 1080)


@dataclass(frozen=True)
class Place:
    """Dove sta una finestra che si può spostare: il suo angolo in alto a sinistra, in parti dello schermo (None: al
    centro), e quanto è ingrandita. Non il suo centro: cambiando altezza, la barra del titolo si sposterebbe."""
    x: float | None = None
    y: float | None = None
    zoom: float = 1.0


def position(size, box, place):
    """L'angolo in alto a sinistra di una finestra, sempre tutta dentro lo schermo. Senza place: in alto, al centro."""
    (width, height), (left, top, right, bottom) = size, box
    if place is None:
        return left + (right - left - width) // 2, top + round(40 * (bottom - top) / 1080)
    x, y = ((start + end - length) // 2 if part is None else start + round(part * (end - start))
            for part, length, start, end in ((place.x, width, left, right), (place.y, height, top, bottom)))
    return _within(x, left, right - width), _within(y, top, bottom - height)


def growth(size, moved):
    """Di quanto si ingrandisce una finestra trascinandone l'angolo: conta lo spostamento lungo la sua diagonale, così
    basta muovere il mouse anche solo in orizzontale o in verticale."""
    (width, height), (across, down) = size, moved
    return 1 + (across * width + down * height) / (width ** 2 + height ** 2)


def _within(value, lowest, highest):
    return max(lowest, min(value, highest))


class Overlay:
    """Mostra una finestra per volta: una nuova chiude quella di prima."""

    def __init__(self):
        self._lock = threading.Lock()
        self._current = None        # la finestra visibile
        self._wanted = None         # la richiesta più recente: una finestra ancora da creare può essere già superata
        self._draw = None

    @property
    def visible(self):
        return self._current is not None

    def show(self, draw, seconds=None, place=None, on_click=None, on_closed=lambda: None, on_placed=lambda place: None):
        """draw(scale, hovered) -> (immagine, {nome: (sinistra, alto, destra, basso)}), con le zone da cliccare o, se il
        nome comincia con HINT, solo da spiegare: hovered è quella sotto il mouse. seconds: dopo
        quanto sparisce da sola. place: dove metterla; si sposta dalla zona TITLE e si ridimensiona da RESIZE, e on_placed(place)
        dice dove è stata lasciata. on_* girano nel thread della finestra. Restituisce un Event che scatta quando si vede
        (o quando non si vedrà più)."""
        visible = threading.Event()
        with self._lock:
            self._wanted = request = object()
            self._draw = draw
        threading.Thread(target=self._run, args=(request, visible, seconds, place, on_click, on_closed, on_placed), daemon=True).start()
        return visible

    def update(self, draw):
        """Ridisegna la finestra visibile."""
        with self._lock:
            self._draw = draw
        self.redraw()

    def redraw(self):
        with self._lock:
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

    def _run(self, request, visible, seconds, place, on_click, on_closed, on_placed):
        try:
            self._show_window(request, visible, seconds, place, on_click, on_placed)
        finally:
            visible.set()
            with self._lock:
                if self._wanted is request:
                    self._wanted = None
            on_closed()

    def _show_window(self, request, visible, seconds, place, on_click, on_placed):
        _, box = screen.foreground_monitor()
        shown = {"place": place}
        drag = {}           # mentre si trascina: {"zone", "cursor", "window": (x, y, larghezza, altezza) all'inizio}

        def load():
            image, areas = self._draw(scale_of(box) * (shown["place"].zoom if place else 1), shown.get("hovered"))
            x, y = position(image.size, box, shown["place"])
            shown.update(
                width=image.width, height=image.height, areas=areas,
                pixels=image.convert("RGBA").tobytes("raw", "BGRA"),
                info=BitmapInfo(ctypes.sizeof(BitmapInfo), image.width, -image.height, 1, 32, 0),
                window=(x, y, image.width, image.height))

        def area_at(x, y):
            return next((name for name, (x1, y1, x2, y2) in shown["areas"].items() if x1 <= x < x2 and y1 <= y < y2), None)

        def look(window):
            """Mostra o toglie la spiegazione di ciò che c'è sotto il mouse; giocando il puntatore è nascosto."""
            x, y = (now - corner for now, corner in zip(_cursor(), shown["window"]))
            hovered = area_at(x, y) if screen.cursor_visible() else None
            if hovered != shown.get("hovered"):
                shown["hovered"] = hovered
                load()
                _user32.InvalidateRect(window, None, False)

        def paint(window):
            paint_info = _PaintStruct()
            device = _user32.BeginPaint(window, ctypes.byref(paint_info))
            # Mentre si ridimensiona l'immagine si allarga o si stringe; alla fine si ridisegna nitida
            _gdi32.SetStretchBltMode(device, _COLOR_ON_COLOR)
            _gdi32.StretchDIBits(device, 0, 0, *shown["window"][2:], 0, 0, shown["width"], shown["height"], shown["pixels"],
                                 ctypes.byref(shown["info"]), 0, _SOURCE_COPY)
            _user32.EndPaint(window, ctypes.byref(paint_info))

        def place_window(window):
            _user32.SetWindowPos(window, None, *shown["window"], _MOVE_FLAGS)
            _user32.InvalidateRect(window, None, False)

        def follow(window):
            """Trascinando: la finestra segue il mouse, o si ridimensiona tenendo fermo l'angolo in alto a sinistra."""
            left, top, right, bottom = box
            x, y, width, height = drag["window"]
            across, down = (now - before for now, before in zip(_cursor(), drag["cursor"]))
            if drag["zone"] == RESIZE:
                zoom = shown["place"].zoom
                largest = min(MAX_ZOOM / zoom, (right - x) / width, (bottom - y) / height)
                factor = _within(growth((width, height), (across, down)), min(MIN_ZOOM / zoom, largest), largest)
                drag["zoom"] = zoom * factor
                shown["window"] = (x, y, round(width * factor), round(height * factor))
            else:
                shown["window"] = (_within(x + across, left, right - width), _within(y + down, top, bottom - height), width, height)
            place_window(window)

        def drop(window):
            _user32.KillTimer(window, _DRAG_TIMER)
            follow(window)
            left, top, right, bottom = box
            x, y = shown["window"][:2]
            shown["place"] = replace(shown["place"], x=(x - left) / (right - left), y=(y - top) / (bottom - top),
                                     zoom=drag.get("zoom", shown["place"].zoom))
            drag.clear()
            load()
            place_window(window)
            on_placed(shown["place"])

        def procedure(window, message, wparam, lparam):
            if message == _WM_PAINT:
                paint(window)
                return 0
            if message == _WM_REDRAW:
                if not drag:            # altrimenti si ridisegna al rilascio
                    load()
                    place_window(window)
                return 0
            if message == _WM_MOUSEACTIVATE:        # un clic non toglie il focus al gioco
                return _MA_NOACTIVATE
            if message == _WM_SETCURSOR:
                point = wintypes.POINT(*_cursor())
                _user32.ScreenToClient(window, ctypes.byref(point))
                name = drag.get("zone") if drag else area_at(point.x, point.y)
                shape = _DIAGONAL if name == RESIZE else _ARROW if name in (TITLE, None) or name.startswith(HINT) else _HAND
                _user32.SetCursor(_user32.LoadCursorW(None, shape))
                return 1
            x, y = ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short(lparam >> 16 & 0xFFFF).value
            if message == _WM_LBUTTONDOWN:
                shown["pressed"] = area_at(x, y)
                if place and shown["pressed"] in (TITLE, RESIZE):
                    left, top = shown["window"][:2]         # il punto del clic: ora il mouse può essere già più in là
                    drag.update(zone=shown["pressed"], cursor=(left + x, top + y), window=shown["window"])
                    # Windows non fa seguire il mouse fuori da una finestra non attiva: si guarda a intervalli dov'è
                    _user32.SetTimer(window, _DRAG_TIMER, _DRAG_MILLISECONDS, None)
                return 0
            if message == _WM_TIMER and wparam == _DRAG_TIMER:
                if drag:
                    (follow if _button_down() else drop)(window)
                return 0
            if message == _WM_TIMER and wparam == _HOVER_TIMER:
                if not drag:
                    look(window)
                return 0
            if message == _WM_LBUTTONUP:
                name = area_at(x, y)
                if drag:
                    drop(window)
                elif on_click and name and name == shown.get("pressed") and not name.startswith(HINT):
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
        window = _user32.CreateWindowExW(style, CLASS_NAME, None, POPUP, *shown["window"], None, None, instance, None)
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
        if on_click:
            _user32.SetTimer(window, _HOVER_TIMER, _HOVER_MILLISECONDS, None)
        if seconds:
            _user32.SetTimer(window, _CLOSE_TIMER, round(seconds * 1000), None)
        message = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            _user32.TranslateMessage(ctypes.byref(message))
            _user32.DispatchMessageW(ctypes.byref(message))
        with self._lock:
            if self._current == window:
                self._current = None
        del callback


def _button_down():
    """Il pulsante principale del mouse, anche con i pulsanti scambiati."""
    button = _RIGHT_BUTTON if _user32.GetSystemMetrics(_SWAPPED_BUTTONS) else _LEFT_BUTTON
    return bool(_user32.GetAsyncKeyState(button) & 0x8000)


def _cursor():
    point = wintypes.POINT()
    _user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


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
