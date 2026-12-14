"""Windows-only per-user storage for the local Python server."""
import ctypes
from ctypes import wintypes
from getpass import getpass
from pathlib import Path


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def transform(raw, decrypt=False):
    buf = ctypes.create_string_buffer(raw)
    src = Blob(len(raw), ctypes.addressof(buf))
    dest = Blob()
    lib = ctypes.windll.crypt32
    fn = lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dest)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(dest.data, dest.size)
    finally:
        ctypes.memset(dest.data, 0, dest.size)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dest.data))


def load_key(path):
    return transform(path.read_bytes(), decrypt=True).decode("ascii")


if __name__ == "__main__":
    import os
    if os.name != "nt":
        raise SystemExit("Use the DEEPSEEK_API_KEY environment variable on this platform.")
    folder = Path(os.environ.get("VOCAL_DATA", Path(__file__).resolve().parent / "data"))
    folder.mkdir(exist_ok=True)
    path = folder / "deepseek.dpapi"
    secret = getpass("DeepSeek API key: ").strip()
    if not secret.startswith("sk-") or not secret.isascii() or any(c.isspace() for c in secret):
        raise SystemExit("Invalid key format")
    encrypted = transform(secret.encode("ascii"))
    if transform(encrypted, decrypt=True).decode("ascii") != secret:
        raise SystemExit("Encryption check failed")
    tmp = path.with_suffix(".dpapi.tmp")
    tmp.write_bytes(encrypted)
    tmp.replace(path)
    print("Saved with Windows DPAPI.")
