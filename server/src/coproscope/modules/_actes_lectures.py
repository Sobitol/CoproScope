# -*- coding: utf-8 -*-

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Callable, Iterator

_ETAT = threading.local()


@contextmanager
def une_lecture_par_table() -> Iterator[None]:
    if getattr(_ETAT, "tables", None) is not None:
        yield
        return
    _ETAT.tables = {}
    try:
        yield
    finally:
        _ETAT.tables = None


def lire(instance: Any, table: str, produire: Callable[[], list[dict[str, str]]]) -> list[dict[str, str]]:
    memoire = getattr(_ETAT, "tables", None)
    if memoire is None:
        return produire()
    cle = (id(instance), table)
    if cle not in memoire:
        memoire[cle] = produire()
    return [dict(ligne) for ligne in memoire[cle]]


def oublier() -> None:
    memoire = getattr(_ETAT, "tables", None)
    if memoire:
        memoire.clear()
