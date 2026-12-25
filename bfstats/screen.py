"""Cattura dello schermo su cui c'è il gioco, senza toccare il gioco.

Prima il metodo classico di Windows, lo stesso di ShareX: velocissimo, ma con un gioco a schermo intero può dare
un'immagine nera. In quel caso Windows Graphics Capture, lo stesso di Discord e OBS.
"""
import asyncio
import ctypes
import time
from ctypes import wintypes

from PIL import Image, ImageGrab

_user32 = ctypes.windll.user32
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.MonitorFromWindow.restype = wintypes.HMONITOR
_user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
_user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
_user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
_user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
_PER_MONITOR_AWARE = ctypes.c_void_p(-4)       # coordinate in pixel veri anche con lo zoom di Windows
_NEAREST = 2
_FRAME_WAIT_SECONDS = 2


class CaptureError(RuntimeError):
    pass


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


class _CursorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hCursor", wintypes.HANDLE), ("point", wintypes.POINT)]


def grab():
    """L'immagine dello schermo della finestra in primo piano."""
    monitor, box = foreground_monitor()
    image = ImageGrab.grab(bbox=box, all_screens=True)
    if is_black(image):
        image = _graphics_capture(monitor)
    return image.convert("RGB")


def is_black(image):
    return image.convert("L").resize((48, 27)).getextrema()[1] < 24


def foreground_monitor():
    _user32.SetThreadDpiAwarenessContext(_PER_MONITOR_AWARE)
    monitor = _user32.MonitorFromWindow(_user32.GetForegroundWindow(), _NEAREST)
    info = _MonitorInfo(cbSize=ctypes.sizeof(_MonitorInfo))
    if not _user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        raise CaptureError("Schermo non trovato")
    rect = info.rcMonitor
    return monitor, (rect.left, rect.top, rect.right, rect.bottom)


def cursor_visible():
    """No mentre si gioca: il gioco nasconde il puntatore e non si può cliccare niente."""
    info = _CursorInfo(cbSize=ctypes.sizeof(_CursorInfo))
    return not _user32.GetCursorInfo(ctypes.byref(info)) or bool(info.flags & 1)


def _graphics_capture(monitor):
    # Importati qui: servono solo se il metodo classico non basta
    from winrt.windows.graphics.capture import Direct3D11CaptureFramePool
    from winrt.windows.graphics.capture.interop import create_for_monitor
    from winrt.windows.graphics.directx import DirectXPixelFormat
    from winrt.windows.graphics.directx.direct3d11.interop import create_direct3d11_device

    try:
        item = create_for_monitor(monitor)
        pool = Direct3D11CaptureFramePool.create_free_threaded(
            create_direct3d11_device(), DirectXPixelFormat.B8_G8_R8_A8_UINT_NORMALIZED, 1, item.size)
        session = pool.create_capture_session(item)
        session.is_cursor_capture_enabled = False
        session.start_capture()
        try:
            frame = _first_frame(pool)
            return asyncio.run(_to_image(frame.surface))
        finally:
            session.close()
            pool.close()
    except OSError as error:
        raise CaptureError(f"Windows non permette di catturare lo schermo: {error}") from error


def _first_frame(pool):
    deadline = time.monotonic() + _FRAME_WAIT_SECONDS
    while time.monotonic() < deadline:
        frame = pool.try_get_next_frame()
        if frame:
            return frame
        time.sleep(0.02)
    raise CaptureError("Lo schermo non ha mandato nessuna immagine")


async def _to_image(surface):
    from winrt.windows.graphics.imaging import SoftwareBitmap
    from winrt.windows.storage.streams import Buffer

    bitmap = await SoftwareBitmap.create_copy_from_surface_async(surface)
    width, height = bitmap.pixel_width, bitmap.pixel_height
    buffer = Buffer(width * height * 4)
    bitmap.copy_to_buffer(buffer)
    return Image.frombuffer("RGBA", (width, height), bytes(buffer), "raw", "BGRA", 0, 1)
