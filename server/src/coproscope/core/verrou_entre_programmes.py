from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

_PAS = 0.05

_tenus = threading.local()


class Occupe(RuntimeError):
    pass


def nom_de(cle: str) -> str:
    return "coproscope-" + hashlib.sha256(os.path.normcase(os.path.abspath(cle)).encode("utf-8")).hexdigest()[:32]


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _noyau = ctypes.WinDLL("kernel32", use_last_error=True)
    _noyau.CreateMutexW.restype = wintypes.HANDLE
    _noyau.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _noyau.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _noyau.ReleaseMutex.argtypes = [wintypes.HANDLE]
    _noyau.CloseHandle.argtypes = [wintypes.HANDLE]
    _ACQUIS = (0x0, 0x80)

    def _essayer(nom: str):
        objet = _noyau.CreateMutexW(None, False, "Local\\" + nom)
        if not objet:
            raise OSError(ctypes.get_last_error(), "verrou impossible à créer")
        if _noyau.WaitForSingleObject(objet, 0) in _ACQUIS:
            return objet
        _noyau.CloseHandle(objet)
        return None

    def _rendre(objet) -> None:
        _noyau.ReleaseMutex(objet)
        _noyau.CloseHandle(objet)

else:
    import fcntl

    def _essayer(nom: str):
        fichier = open(Path(tempfile.gettempdir()) / f"{nom}.verrou", "a+b")
        try:
            fcntl.flock(fichier.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fichier.close()
            return None
        return fichier

    def _rendre(fichier) -> None:
        fichier.close()


@contextmanager
def tenir(cle: str, attente: float, abandonner: Callable[[], bool] | None = None) -> Iterator[None]:
    nom = nom_de(cle)
    pris = getattr(_tenus, "noms", None)
    if pris is None:
        pris = _tenus.noms = set()
    if nom in pris:
        yield
        return
    limite = time.monotonic() + attente
    while (objet := _essayer(nom)) is None:
        if time.monotonic() >= limite or (abandonner is not None and abandonner()):
            raise Occupe(f"occupé par un autre programme : {Path(cle).name}")
        time.sleep(_PAS)
    pris.add(nom)
    try:
        yield
    finally:
        pris.discard(nom)
        _rendre(objet)
