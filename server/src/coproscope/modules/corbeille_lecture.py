# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from ..vault import gouvernance_store
from . import _ajout_seul as aj

TABLE = "corbeille_pieces"
MOUVEMENT_MISE = "mise"


@contextmanager
def _ouvrir_en_lecture(instance: Any) -> Iterator[sqlite3.Connection | None]:
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        yield None
        return
    if not chemin.exists():
        yield None
        return
    with gouvernance_store.connexion(instance) as cx:
        if not cx.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (TABLE,)).fetchone():
            yield None
            return
        yield cx


def etat_en_vigueur(cx: sqlite3.Connection) -> dict[str, dict[str, str]]:
    derniere: dict[str, dict[str, str]] = {}
    for row in cx.execute(f'SELECT * FROM "{TABLE}" ORDER BY rowid'):
        ligne = aj.ligne(row)
        derniere[ligne["doc_id"]] = ligne
    return derniere


def pieces_a_la_corbeille(instance: Any) -> frozenset[str]:
    with _ouvrir_en_lecture(instance) as cx:
        if cx is None:
            return frozenset()
        return frozenset(doc for doc, ligne in etat_en_vigueur(cx).items() if ligne["mouvement"] == MOUVEMENT_MISE)
