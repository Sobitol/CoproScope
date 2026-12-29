# -*- coding: utf-8 -*-

from __future__ import annotations

__all__ = [
    "CHAMP",
    "COMPLETE",
    "INDETERMINEE",
    "PARTIELLE",
    "RIEN_LU",
    "conclut",
    "couverture_lue",
    "la_plus_prudente",
    "lisible",
]

COMPLETE = "COMPLETE"

PARTIELLE = "PARTIELLE"

INDETERMINEE = "INDETERMINEE"

RIEN_LU = "RIEN_LU"

CHAMP = "text_coverage"

_ORDRE = (RIEN_LU, PARTIELLE, INDETERMINEE, COMPLETE)


def couverture_lue(lus: int, disponibles: int | None) -> str:
    if disponibles is None:
        return INDETERMINEE
    if disponibles <= 0:
        return COMPLETE
    if lus <= 0:
        return PARTIELLE
    return COMPLETE if lus >= disponibles else PARTIELLE


def la_plus_prudente(*etats: str) -> str:
    connus = [e for e in etats if e in _ORDRE]
    if not connus:
        return INDETERMINEE
    return min(connus, key=_ORDRE.index)


def conclut(etat: str) -> bool:
    return etat == COMPLETE


def lisible(etat: str) -> str:
    return {
        COMPLETE: "Le document a été lu en entier.",
        RIEN_LU: "CoproScope n'a pu lire aucun texte dans ce document.",
        PARTIELLE: "Seule une partie du document a été lue : "
                   "ce constat ne dit rien du reste.",
        INDETERMINEE: "Ce contrôle ne déclare pas quelle part du document "
                      "il a lue.",
    }.get(etat, "Ce contrôle ne déclare pas quelle part du document il a lue.")
