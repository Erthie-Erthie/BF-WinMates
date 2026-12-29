"""Tasto rapido di Windows (RegisterHotKey), come quello di ShareX.

Windows avvisa il programma solo quando si preme quella combinazione: il resto della tastiera non passa di qui.
"""
import ctypes
import threading
from ctypes import wintypes

MODIFIERS = {"Ctrl": 0x2, "Alt": 0x1, "Shift": 0x4, "Win": 0x8}
KEYS = {
    **{f"F{n}": 0x6F + n for n in range(1, 25)},
    **{chr(code): code for code in range(ord("A"), ord("Z") + 1)},
    **{str(digit): 0x30 + digit for digit in range(10)},
    **{f"Num{digit}": 0x60 + digit for digit in range(10)},
    "NumMultiply": 0x6A, "NumAdd": 0x6B, "NumSubtract": 0x6D, "NumDecimal": 0x6E, "NumDivide": 0x6F,
    "PrintScreen": 0x2C, "Pause": 0x13, "ScrollLock": 0x91, "Insert": 0x2D, "Delete": 0x2E,
    "Home": 0x24, "End": 0x23, "PageUp": 0x21, "PageDown": 0x22,
}
# Come si leggono sulla tastiera (gli stessi nomi di docs/js/views/capture.js)
_KEY_NAMES = {
    "it": {"Shift": "Maiusc", "PrintScreen": "Stamp", "Pause": "Pausa", "ScrollLock": "Bloc Scorr", "Insert": "Ins",
           "Delete": "Canc", "End": "Fine", "PageUp": "Pag su", "PageDown": "Pag giù"},
    "en": {"PrintScreen": "Print Screen", "ScrollLock": "Scroll Lock", "PageUp": "Page Up", "PageDown": "Page Down"},
}
_NUMPAD = {"NumAdd": "Num +", "NumSubtract": "Num −", "NumMultiply": "Num *", "NumDivide": "Num /", "NumDecimal": "Num ."}
_NO_REPEAT = 0x4000         # tenendo premuto non si ripete
_WM_HOTKEY, _WM_QUIT = 0x0312, 0x0012
_user32, _kernel32 = ctypes.windll.user32, ctypes.windll.kernel32


class HotkeyError(ValueError):
    pass


def parse(text):
    """"Ctrl+Shift+F12" -> (modificatori, codice del tasto) per Windows."""
    parts = [part.strip() for part in text.split("+") if part.strip()]
    if not parts or parts[-1] not in KEYS or any(part not in MODIFIERS for part in parts[:-1]):
        raise HotkeyError(f"Tasto rapido non valido: {text or '(vuoto)'}")
    modifiers = 0
    for part in parts[:-1]:
        modifiers |= MODIFIERS[part]
    return modifiers, KEYS[parts[-1]]


def label(text, language):
    """"Ctrl+Shift+NumAdd" -> "Ctrl + Maiusc + Num +", come nelle Impostazioni."""
    names = _KEY_NAMES.get(language, _KEY_NAMES["en"])

    def part_label(part):
        if part in _NUMPAD:
            return _NUMPAD[part]
        if part.startswith("Num") and part[3:].isdigit():
            return f"Num {part[3:]}"
        return names.get(part, part)

    return " + ".join(part_label(part) for part in text.split("+"))


class Hotkey:
    """Chiama action (nel suo thread) a ogni pressione, finché non si chiama stop()."""

    def __init__(self, text, action):
        self._modifiers, self._key = parse(text)
        self._action = action
        self._registered = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()
        self._ready.wait()
        if not self._registered:
            raise HotkeyError(f"Il tasto rapido {text} è già usato da un altro programma: scegline un altro")

    def stop(self):
        _user32.PostThreadMessageW(self._thread_id, _WM_QUIT, 0, 0)
        self._thread.join(timeout=2)

    def _listen(self):
        # Il tasto appartiene al thread che lo registra: qui arrivano i suoi messaggi
        self._thread_id = _kernel32.GetCurrentThreadId()
        self._registered = _user32.RegisterHotKey(None, 1, self._modifiers | _NO_REPEAT, self._key)
        self._ready.set()
        if not self._registered:
            return
        message = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == _WM_HOTKEY:
                self._action()
        _user32.UnregisterHotKey(None, 1)
