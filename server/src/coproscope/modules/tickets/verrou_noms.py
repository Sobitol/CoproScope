# -*- coding: utf-8 -*-
from __future__ import annotations

import ast
import json
from functools import lru_cache
from pathlib import Path
from typing import Iterable

PAQUET = Path(__file__).resolve().parents[2]
EXEMPLES = PAQUET.parents[2] / "examples"


@lru_cache(maxsize=None)
def _paires_du_paquet() -> tuple[tuple[str, str], ...]:
    paires = []
    for fichier in sorted(PAQUET.rglob("*.py")):
        try:
            arbre = ast.parse(fichier.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError, OSError):
            continue
        for noeud in ast.walk(arbre):
            if isinstance(noeud, ast.Dict):
                paires.extend(
                    (k.value, v.value) for k, v in zip(noeud.keys, noeud.values)
                    if isinstance(k, ast.Constant) and isinstance(k.value, str)
                    and isinstance(v, ast.Constant) and isinstance(v.value, str)
                )
    return tuple(paires)


@lru_cache(maxsize=None)
def _paires_des_exemples() -> tuple[tuple[str, str], ...]:
    paires: list[tuple[str, str]] = []
    if not EXEMPLES.is_dir():
        return ()
    for fichier in sorted(EXEMPLES.rglob("instance.yml")):
        try:
            registres = json.loads(fichier.read_text(encoding="utf-8")).get("registers") or {}
        except (ValueError, OSError, AttributeError):
            continue
        paires.extend((str(k), v) for k, v in dict(registres).items() if isinstance(v, str))
    return tuple(paires)


def noms_declares(cles: Iterable[str]) -> frozenset[str]:
    cles = frozenset(cles)
    return frozenset(Path(v).name for k, v in _paires_du_paquet() + _paires_des_exemples()
                     if k in cles and Path(v).suffix)
