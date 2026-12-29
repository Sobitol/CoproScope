# -*- coding: utf-8 -*-
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..vault.public_read_models import (
    PublicReadModelUnavailable,
    public_reconstruction_db_path,
    read_public_missing_pieces_v1,
)
from .etat_des_ecrans import ABSENTE, ILLISIBLE, PRESENTE, VIDE, Source

A_RECONSTRUIRE = "a_reconstruire"
REPLI = "repli"


def lire_source(instance: Any | None) -> Source:
    if instance is None:
        return Source(ABSENTE)
    try:
        base = public_reconstruction_db_path(instance)
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        return Source(ABSENTE)
    if base is None:
        return Source(REPLI)
    if Path(base).is_file():
        try:
            lignes = read_public_missing_pieces_v1(base, limit=1)
        except PublicReadModelUnavailable:
            return Source(ILLISIBLE)
        return Source(PRESENTE, tuple(lignes)) if lignes else Source(VIDE)
    return Source(A_RECONSTRUIRE) if _journal_present(instance) else Source(ABSENTE)


def _journal_present(instance: Any) -> bool:
    try:
        reglages = instance.settings()
        coffre = reglages.get("vault") or reglages.get("coffre") or {}
        valeur = coffre.get("sync_root") if isinstance(coffre, dict) else None
        return bool(valeur) and Path(instance.resolve_path(str(valeur))).is_dir()
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        return False
