"""Le parti comuni alle finestre del programma (overlay.py, shutter.py, tray.py): classe di Windows, creazione,
procedura e ciclo dei messaggi.

Una copia propria di user32: i tipi degli argomenti dichiarati qui e dai moduli che la usano non toccano
ctypes.windll.user32, usata altrove.
"""
import ctypes
import threading
from ctypes import wintypes

user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_WINDOW_PROCEDURE = -4      # GWLP_WNDPROC


class _WndClass(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]


user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WndClass)]
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

_lock = threading.Lock()
_classes = set()        # quelle già registrate


def create_window(class_name, extended_style, style, box=(0, 0, 0, 0), title=None):
    """Una finestra in box (sinistra, alto, larghezza, altezza). La sua classe si registra alla prima richiesta e non
    ha una procedura propria: ogni finestra collega la sua con set_procedure."""
    instance = kernel32.GetModuleHandleW(None)
    with _lock:
        if class_name not in _classes:
            default = ctypes.cast(user32.DefWindowProcW, ctypes.c_void_p)
            user32.RegisterClassExW(ctypes.byref(_WndClass(ctypes.sizeof(_WndClass), 0, default, 0, 0, instance, None,
                                                           None, None, None, class_name, None)))
            _classes.add(class_name)
    return user32.CreateWindowExW(extended_style, class_name, title, style, *box, None, None, instance, None)


def set_procedure(window, procedure):
    """Collega alla finestra procedure(window, message, wparam, lparam). Ciò che restituisce va tenuto finché la
    finestra esiste, altrimenti Python lo libera e Windows chiamerebbe una funzione che non c'è più."""
    callback = WNDPROC(procedure)
    user32.SetWindowLongPtrW(window, _WINDOW_PROCEDURE, ctypes.cast(callback, ctypes.c_void_p))
    return callback


def run_messages():
    """Serve i messaggi delle finestre di questo thread, finché una non chiama PostQuitMessage."""
    message = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(message))
        user32.DispatchMessageW(ctypes.byref(message))
