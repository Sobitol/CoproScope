from __future__ import annotations

from typing import Any

from .lecteur import CONSEIL_SYNDICAL, Lecteur


class AucuneRegleDAcces(LookupError):
    pass


class RegistreAbsent(LookupError):
    pass


def exiger_une_regle(lecteur: Lecteur) -> None:
    if lecteur.public != CONSEIL_SYNDICAL:
        raise AucuneRegleDAcces("aucune règle d'accès pour ce public (RM-2026-0193, L20:A7 ouvertes)")


def peut_comparer_les_noms_de_fichier(lecteur: Lecteur) -> bool:
    return lecteur.public == CONSEIL_SYNDICAL


def lignes_publiques_des_pieces(instance: Any, lecteur: Lecteur) -> list[dict[str, str]]:
    exiger_une_regle(lecteur)
    from ..core.common import read_csv
    from ..web.viewmodels._base import DataTable
    from ..web.viewmodels._source_models import _safe_document_rows

    try:
        chemin = instance.register("documents")
    except KeyError as erreur:
        raise RegistreAbsent("le registre des documents n'est pas déclaré") from erreur
    if not chemin.exists():
        raise RegistreAbsent("le fichier du registre des documents n'existe pas")
    champs, lignes = read_csv(chemin)
    table = _safe_document_rows(DataTable(path=chemin, fields=champs, rows=lignes))
    publiques = []
    for brute, sure in zip(lignes, table.rows):
        for nom in ("file_name", "filename"):
            if brute.get(nom):
                sure.setdefault(nom, brute[nom])
        if str(sure.get("doc_id") or "").strip():
            publiques.append(sure)
    return publiques
