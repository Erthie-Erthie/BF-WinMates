"""Sposta i file nel Cestino di Windows: un errore si può sempre recuperare."""
import ctypes
from ctypes import wintypes
from pathlib import Path

_DELETE = 3
# Cestino, nessuna domanda né finestra di avanzamento o di errore: la pagina ha già chiesto conferma e mostra l'esito
_FLAGS = 0x40 | 0x10 | 0x4 | 0x400


class _FileOperation(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p), ("pTo", ctypes.c_void_p),
                ("fFlags", wintypes.WORD), ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", wintypes.LPCWSTR)]


_shell32 = ctypes.WinDLL("shell32")
_shell32.SHFileOperationW.argtypes = [ctypes.POINTER(_FileOperation)]


def move_to_recycle_bin(paths):
    """Percorsi assoluti, separati da un carattere nullo e chiusi da due, come vuole Windows."""
    if not paths:
        return
    text = "\0".join(str(Path(path).resolve()) for path in paths) + "\0\0"
    names = ctypes.create_unicode_buffer(text, len(text))
    operation = _FileOperation(None, _DELETE, ctypes.addressof(names), None, _FLAGS)
    code = _shell32.SHFileOperationW(ctypes.byref(operation))
    if code or operation.fAnyOperationsAborted:
        raise OSError(f"Windows non ha spostato i file nel Cestino (codice {code})")
