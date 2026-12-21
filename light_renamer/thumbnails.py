"""Local, bounded thumbnail decoding for the visible part of the file list."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path

from PIL import Image, ImageOps, ImageTk

if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    import msvcrt

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel.CreateFileW.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    _kernel.CreateFileW.restype = wintypes.HANDLE
    _kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    _kernel.CloseHandle.restype = wintypes.BOOL


IMAGE_SUFFIXES = {
    ".jpg", ".jpeg", ".jfif", ".png", ".webp", ".gif", ".bmp",
    ".tif", ".tiff", ".avif", ".ico",
}
FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF", "AVIF", "ICO")
MAX_PIXELS = 50_000_000
MAX_BYTES = 100 * 1024 * 1024


def _open_shared(path: Path):
    if os.name != "nt":
        return path.open("rb")
    # A normal Python open on Windows blocks renames until decoding finishes.
    generic_read = 0x80000000
    share_read_write_delete = 1 | 2 | 4
    open_existing = 3
    handle = _kernel.CreateFileW(str(path), generic_read, share_read_write_delete,
                                 None, open_existing, 0, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        _kernel.CloseHandle(handle)
        raise
    return os.fdopen(fd, "rb")


def read_thumbnail(path: Path, side: int) -> Image.Image | None:
    """Decode the first frame, preserving aspect ratio, transparency and orientation."""
    if path.suffix.lower() not in IMAGE_SUFFIXES:
        return None
    try:
        with _open_shared(path) as stream:
            if os.fstat(stream.fileno()).st_size > MAX_BYTES:
                return None
            with Image.open(stream, formats=FORMATS) as image:
                if image.width * image.height > MAX_PIXELS:
                    return None
                image.thumbnail((side, side), Image.Resampling.LANCZOS)
                return ImageOps.exif_transpose(image).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


class ThumbnailCache:
    """Workers only decode pixels. Tk image creation and eviction stay on the UI thread."""

    def __init__(self, owner, redraw):
        self.owner = owner
        self.redraw = redraw
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="thumbnail")
        self.cache = OrderedDict()
        self.pending = {}
        self.poll_id = None

    def get(self, path, side):
        key = path, side
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        # Repaint requests the next visible files. Never queue an entire folder.
        if key not in self.pending and len(self.pending) < 4:
            self.pending[key] = self.pool.submit(read_thumbnail, path, side)
            if self.poll_id is None:
                self.poll_id = self.owner.after(25, self._poll)
        return None

    def _poll(self):
        self.poll_id = None
        completed = [key for key, job in self.pending.items() if job.done()]
        for key in completed:
            job = self.pending.pop(key)
            # A broken decoder or malformed file must never interrupt a batch.
            image = job.result() if job.exception() is None else None
            self.cache[key] = ImageTk.PhotoImage(image, master=self.owner) if image else None
            if len(self.cache) > 192:
                self.cache.popitem(last=False)
        if self.pending:
            self.poll_id = self.owner.after(25, self._poll)
        if completed:
            self.redraw()

    def clear(self):
        if self.poll_id is not None:
            self.owner.after_cancel(self.poll_id)
            self.poll_id = None
        for job in self.pending.values():
            job.cancel()
        self.pending.clear()
        self.cache.clear()

    def close(self):
        self.clear()
        self.pool.shutdown(wait=False, cancel_futures=True)
