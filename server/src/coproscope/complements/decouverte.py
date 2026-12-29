# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib
import pkgutil

from .fiche import Fiche

PAQUET_DES_FICHES = "coproscope.complements.fiches"


def toutes_les_fiches(paquet: str = PAQUET_DES_FICHES) -> dict[str, Fiche]:
    racine = importlib.import_module(paquet)
    fiches: dict[str, Fiche] = {}
    for nom in sorted(m.name for m in pkgutil.iter_modules(racine.__path__) if not m.name.startswith("_")):
        fiche = getattr(importlib.import_module(f"{paquet}.{nom}"), "FICHE", None)
        if not isinstance(fiche, Fiche):
            raise ValueError(f"module de fiche « {nom} » : il n'expose pas FICHE, une Fiche")
        if fiche.identifiant in fiches:
            raise ValueError(f"module de fiche « {nom} » : identifiant déjà pris")
        fiches[fiche.identifiant] = fiche
    return fiches
