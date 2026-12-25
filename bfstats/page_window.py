"""Porta in primo piano la finestra del browser con la pagina del programma, invece di aprirne un'altra.

Il titolo della finestra di un browser è quello della sua scheda attiva, per esempio "BF WinMates — Mozilla Firefox".
"""
import ctypes
import webbrowser
from ctypes import wintypes
from pathlib import PureWindowsPath

from .config import NAME, PORT

BROWSERS = {"firefox.exe", "chrome.exe", "msedge.exe", "brave.exe", "opera.exe", "vivaldi.exe", "librewolf.exe",
            "waterfox.exe", "floorp.exe", "zen.exe"}
_QUERY_LIMITED_INFORMATION = 0x1000
_RESTORE = 9

_user32 = ctypes.WinDLL("user32")       # una copia propria: i tipi degli argomenti non toccano gli altri moduli
_kernel32 = ctypes.WinDLL("kernel32")
_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_user32.EnumWindows.argtypes = [_ENUM, wintypes.LPARAM]
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
_user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.SetForegroundWindow.argtypes = [wintypes.HWND]
_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                 ctypes.POINTER(wintypes.DWORD)]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def show_page(page_open):
    """Porta davanti la pagina già aperta; se non ce n'è una, la apre. page_open: se c'è una pagina del programma."""
    window = choose(browser_windows(), page_open)
    if window:
        bring_forward(window)
    else:
        webbrowser.open(f"http://127.0.0.1:{PORT}/")


def choose(windows, page_open):
    """La finestra da mostrare fra (finestra, titolo) dei browser, dalla più in alto sullo schermo. Quella con la
    pagina in primo piano; se la pagina è aperta in una scheda nascosta, il browser più in alto. None: va aperta."""
    for window, title in windows:
        if title == NAME or title.startswith(f"{NAME} "):
            return window
    return windows[0][0] if page_open and windows else None


def browser_windows():
    """Le finestre visibili dei browser con un titolo, nell'ordine in cui stanno sullo schermo (EnumWindows)."""
    found = []

    def check(window, _):
        length = _user32.GetWindowTextLengthW(window)
        if length and _user32.IsWindowVisible(window) and _program(window) in BROWSERS:
            title = ctypes.create_unicode_buffer(length + 1)
            _user32.GetWindowTextW(window, title, length + 1)
            found.append((window, title.value))
        return True

    _user32.EnumWindows(_ENUM(check), 0)
    return found


def bring_forward(window):
    if _user32.IsIconic(window):
        _user32.ShowWindow(window, _RESTORE)
    _user32.SetForegroundWindow(window)


def _program(window):
    """Il nome del file del programma della finestra, es. "firefox.exe"."""
    process_id = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(window, ctypes.byref(process_id))
    process = _kernel32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, process_id.value)
    if not process:
        return ""
    try:
        path, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
        if not _kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
            return ""
        return PureWindowsPath(path.value).name.lower()
    finally:
        _kernel32.CloseHandle(process)
