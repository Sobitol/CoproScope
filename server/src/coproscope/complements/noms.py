# -*- coding: utf-8 -*-
from __future__ import annotations

_RESERVES = frozenset(
    ["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"]
    + [f"{genre}{rang}" for genre in ("COM", "LPT") for rang in "0123456789¹²³"])
_INTERDITS = frozenset('<>:"|?*\\') | frozenset(chr(c) for c in range(32))


def chemin_sur(nom: str) -> bool:
    if not isinstance(nom, str) or not nom:
        return False
    for morceau in nom.split("/"):
        if not morceau or morceau in (".", "..") or morceau[-1] in ". ":
            return False
        if _INTERDITS.intersection(morceau):
            return False
        if morceau.split(".", 1)[0].rstrip().upper() in _RESERVES:
            return False
    return True
