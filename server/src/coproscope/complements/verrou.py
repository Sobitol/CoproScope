# -*- coding: utf-8 -*-
from __future__ import annotations

import sys
from pathlib import Path
from typing import BinaryIO

if sys.platform == "win32":
    import msvcrt

    def _verrouiller(flux: BinaryIO) -> None:
        msvcrt.locking(flux.fileno(), msvcrt.LK_NBLCK, 1)

else:
    import fcntl

    def _verrouiller(flux: BinaryIO) -> None:
        fcntl.flock(flux.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def prendre(fichier: Path) -> BinaryIO | None:
    fichier.parent.mkdir(parents=True, exist_ok=True)
    flux = fichier.open("a+b")
    try:
        _verrouiller(flux)
    except OSError:
        flux.close()
        return None
    return flux
