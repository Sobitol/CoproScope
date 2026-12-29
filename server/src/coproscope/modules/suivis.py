# -*- coding: utf-8 -*-
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..vault import gouvernance_store
from ..vault.gouvernance_store import GouvernanceStoreIndisponible
from . import _suivis_import, _suivis_regles, _suivis_store
from ._suivis_import import ImportIllisible, Lecture

__all__ = [
    "GouvernanceStoreIndisponible", "ImportIllisible", "compte_rendu", "importer", "tableau",
]


def compte_rendu(lecture: Lecture, *, essai: bool, import_id: str) -> dict[str, Any]:
    return {
        "essai": essai,
        "import_id": import_id,
        "lues": lecture.lues,
        "acceptees": lecture.acceptees,
        "refusees": lecture.refusees,
        "deja_vues": lecture.deja_vues,
        "nouveaux_suivis": len(lecture.nouveaux_suivis),
        "refus": [{"ligne": numero, "raison": raison} for numero, raison in lecture.refus],
    }


def importer(
    instance: Any,
    fichier: Path,
    *,
    essai: bool = False,
    aujourdhui: date | None = None,
    maintenant: datetime | None = None,
) -> dict[str, Any]:
    maintenant = maintenant or datetime.now().astimezone()
    if not essai:
        gouvernance_store.store_path(instance)
    lecture = _suivis_import.lire_fichier(instance, Path(fichier), aujourdhui or maintenant.date())
    import_id = "" if essai else _suivis_store.ecrire(instance, lecture, maintenant=maintenant)
    return compte_rendu(lecture, essai=essai, import_id=import_id)


def tableau(instance: Any, *, aujourdhui: date | None = None) -> dict[str, Any]:
    journal = _suivis_store.lire_journal(instance)
    etats = _suivis_regles.deriver_tout(
        journal.suivis, journal.evenements, aujourdhui or date.today()
    )
    return {
        "magasin": journal.magasin,
        "etats": etats,
        "comptes": _suivis_regles.compter(etats),
        "dernier_import": journal.imports[0] if journal.imports else None,
    }
