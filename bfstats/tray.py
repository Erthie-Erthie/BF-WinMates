"""Icona del programma nell'area di notifica di Windows, se attivata nelle impostazioni.

Un clic apre la pagina; il tasto destro apre il menu. Il thread dell'icona resta fermo in GetMessageW finché Windows
non gli segnala un clic: a riposo non usa il processore. L'icona c'è finché il programma è attivo (program.py).
"""
import ctypes
import io
import os
import threading
from ctypes import wintypes
from pathlib import Path

from PIL import Image

from . import hotkey, page_window, win32
from .config import NAME, PROJECT_DIR

# I testi del menu, nella lingua scelta nella pagina (come gli avvisi di capture.py)
MESSAGES = {
    "it": {"open": "Apri BF WinMates nel browser", "folder": "Apri la cartella degli screenshot",
           "hotkey": "Tasto rapido per lo screenshot: {key}", "quit": "Chiudi BF WinMates"},
    "en": {"open": "Open BF WinMates in your browser", "folder": "Open the screenshots folder",
           "hotkey": "Screenshot hotkey: {key}", "quit": "Exit BF WinMates"},
}

_user32, _shell32 = win32.user32, ctypes.WinDLL("shell32")

_WM_DESTROY, _WM_CLOSE, _WM_NULL = 0x2, 0x10, 0x0
_WM_LBUTTONUP, _WM_RBUTTONUP = 0x202, 0x205
_WM_CALLBACK = 0x8001                       # WM_APP + 1: i clic sull'icona
_NIM_ADD, _NIM_DELETE = 0, 2
_NIF_MESSAGE, _NIF_ICON, _NIF_TIP = 1, 2, 4
_MF_STRING, _MF_GRAYED, _MF_SEPARATOR = 0x0, 0x1, 0x800
_TPM_FLAGS = 0x2 | 0x80 | 0x100             # tasto destro, nessuna notifica, restituisce la voce scelta
_SM_CXSMICON = 49
_ICON_VERSION = 0x00030000
# Senza, con lo zoom di Windows (125%…) il menu viene ingrandito come un'immagine e risulta sfocato (segnalato
# dall'utente). Vale solo per il thread dell'icona, come in screen.py
_PER_MONITOR_AWARE = ctypes.c_void_p(-4)
_OPEN, _FOLDER, _HOTKEY, _QUIT = 1, 2, 3, 4
_CLASS_NAME = "BFWinMatesTray"


class _NotifyIconData(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD), ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]


_user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
_user32.RegisterWindowMessageW.restype = wintypes.UINT
_user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
_user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
_user32.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, wintypes.UINT]
_user32.CreateIconFromResourceEx.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD,
                                             ctypes.c_int, ctypes.c_int, wintypes.UINT]
_user32.CreateIconFromResourceEx.restype = wintypes.HICON
_user32.DestroyIcon.argtypes = [wintypes.HICON]
_user32.CreatePopupMenu.restype = wintypes.HMENU
_user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
_user32.SetMenuDefaultItem.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
_user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   wintypes.HWND, wintypes.LPVOID]
_user32.DestroyMenu.argtypes = [wintypes.HMENU]
_user32.SetForegroundWindow.argtypes = [wintypes.HWND]
_shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(_NotifyIconData)]


def menu_items(config, hotkey_active):
    """Le voci del menu: (numero, testo, attiva). None è una linea di separazione."""
    texts = MESSAGES.get(config.language, MESSAGES["en"])
    items = [(_OPEN, texts["open"], True), (_FOLDER, texts["folder"], Path(config.screenshots_dir).is_dir())]
    if hotkey_active:       # solo un promemoria: non si può scegliere
        items += [None, (_HOTKEY, texts["hotkey"].format(key=hotkey.label(config.capture_hotkey, config.language)), False)]
    return items + [None, (_QUIT, texts["quit"], True)]


class Tray:
    """Mostra o toglie l'icona secondo config.tray_icon. capture_status: lo stato del tasto rapido (Capturer.status).
    page_open: se c'è una pagina del programma aperta. on_quit: chiamata da "Chiudi" (nel thread dell'icona)."""

    def __init__(self, config, capture_status, page_open, on_quit):
        self._config, self._capture_status, self._on_quit = config, capture_status, on_quit
        self._page_open = page_open
        self._lock = threading.Lock()
        self._window = None
        self._thread = None

    def apply(self):
        """Da chiamare all'avvio e dopo ogni modifica delle impostazioni."""
        with self._lock:
            if self._config.tray_icon and not self._thread:
                ready = threading.Event()
                self._thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
                self._thread.start()
                ready.wait(5)
            elif not self._config.tray_icon:
                self._stop()

    def stop(self):
        """Toglie l'icona: va fatto prima di chiudere, altrimenti resta visibile finché non ci passa il mouse."""
        with self._lock:
            self._stop()

    def _stop(self):
        thread, window = self._thread, self._window
        if window:
            _user32.PostMessageW(window, _WM_CLOSE, 0, 0)
        if thread and thread is not threading.current_thread():
            thread.join(timeout=2)
        self._thread = self._window = None

    def _run(self, ready):
        _user32.SetThreadDpiAwarenessContext(_PER_MONITOR_AWARE)
        icon = _make_icon()
        restarted = _user32.RegisterWindowMessageW("TaskbarCreated")       # Esplora risorse riavviato
        data = _NotifyIconData()

        def show():
            _shell32.Shell_NotifyIconW(_NIM_ADD, ctypes.byref(data))

        def procedure(window, message, wparam, lparam):
            if message == _WM_CALLBACK:
                if lparam == _WM_LBUTTONUP:
                    self._choose(window, _OPEN)
                elif lparam == _WM_RBUTTONUP:
                    self._choose(window, self._menu(window))
                return 0
            if restarted and message == restarted:
                show()
                return 0
            if message == _WM_CLOSE:
                _user32.DestroyWindow(window)
                return 0
            if message == _WM_DESTROY:
                _shell32.Shell_NotifyIconW(_NIM_DELETE, ctypes.byref(data))
                _user32.PostQuitMessage(0)
                return 0
            return _user32.DefWindowProcW(window, message, wparam, lparam)

        # Una finestra mai mostrata, che riceve i clic sull'icona. Non "solo messaggi" (HWND_MESSAGE): quelle non
        # ricevono TaskbarCreated
        window = win32.create_window(_CLASS_NAME, 0, 0, title=NAME)
        callback = win32.set_procedure(window, procedure)      # va tenuto finché la finestra esiste
        data.cbSize, data.hWnd, data.uID = ctypes.sizeof(_NotifyIconData), window, 1
        data.uFlags, data.uCallbackMessage, data.hIcon, data.szTip = (
            _NIF_MESSAGE | _NIF_ICON | _NIF_TIP, _WM_CALLBACK, icon, NAME)
        show()
        self._window = window
        ready.set()
        win32.run_messages()
        if icon:
            _user32.DestroyIcon(icon)
        del callback

    def _menu(self, window):
        """Mostra il menu accanto al mouse e restituisce la voce scelta (0: nessuna)."""
        menu = _user32.CreatePopupMenu()
        for item in menu_items(self._config, self._capture_status().get("active")):
            if item is None:
                _user32.AppendMenuW(menu, _MF_SEPARATOR, 0, None)
            else:
                number, text, enabled = item
                _user32.AppendMenuW(menu, _MF_STRING if enabled else _MF_GRAYED, number, text)
        _user32.SetMenuDefaultItem(menu, _OPEN, 0)       # in grassetto: è anche ciò che fa il clic sinistro
        point = wintypes.POINT()
        _user32.GetCursorPos(ctypes.byref(point))
        # Senza, il menu non si chiude cliccando altrove (documentato da Microsoft per TrackPopupMenu)
        _user32.SetForegroundWindow(window)
        chosen = _user32.TrackPopupMenu(menu, _TPM_FLAGS, point.x, point.y, 0, window, None)
        _user32.PostMessageW(window, _WM_NULL, 0, 0)
        _user32.DestroyMenu(menu)
        return chosen

    def _choose(self, window, chosen):
        if chosen == _OPEN:
            # La pagina già aperta, non una nuova (chiesto dall'utente)
            page_window.show_page(self._page_open())
        elif chosen == _FOLDER:
            folder = Path(self._config.screenshots_dir)
            if folder.is_dir():
                os.startfile(folder)
        elif chosen == _QUIT:
            _user32.DestroyWindow(window)       # l'icona sparisce subito; il programma si chiude poco dopo
            self._window = None
            self._on_quit()


def _make_icon():
    """Il disegno del programma (docs/icon.png) ridotto alla misura esatta delle icone piccole con lo zoom di Windows:
    16 px al 100%, 20 al 125%. Un'icona di altra misura Windows la ingrandisce o la riduce, e si sfoca."""
    size = _user32.GetSystemMetricsForDpi(_SM_CXSMICON, _user32.GetDpiForSystem())
    buffer = io.BytesIO()
    Image.open(PROJECT_DIR / "docs" / "icon.png").convert("RGBA").resize((size, size), Image.LANCZOS).save(buffer, "PNG")
    data = buffer.getvalue()
    return _user32.CreateIconFromResourceEx(data, len(data), True, _ICON_VERSION, size, size, 0)

