# -*- coding: utf-8 -*-

from __future__ import annotations

from typing import TYPE_CHECKING

from ._actes_vocabulaire import (
    PORTEE_DESIGNATION_SYNDIC,
    PORTEES,
    REL_SEUIL_CONCURRENCE,
)

if TYPE_CHECKING:
    from ._actes_seuils_normes import NormeSeuil

__all__ = [
    "APPLICABLE",
    "HORS_CHAMP",
    "PORTEE_INCONNUE",
    "PORTEES_EXCLUES",
    "portees_exclues",
    "applicabilite",
    "phrase_d_applicabilite",
]

APPLICABLE = "APPLICABLE"

HORS_CHAMP = "HORS_CHAMP"

PORTEE_INCONNUE = "PORTEE_INCONNUE"

PORTEES_EXCLUES: dict[str, frozenset[str]] = {
    REL_SEUIL_CONCURRENCE: frozenset({PORTEE_DESIGNATION_SYNDIC}),
}


def portees_exclues(relation: str) -> frozenset[str]:
    return PORTEES_EXCLUES.get(relation or "", frozenset())


def applicabilite(norme: "NormeSeuil", portee: str) -> tuple[str, str]:
    nette = (portee or "").strip()
    exclues = portees_exclues(getattr(norme, "relation", "") or "")
    if not exclues:
        return APPLICABLE, ""
    if not nette or nette not in PORTEES:
        return PORTEE_INCONNUE, "la nature de la décision n'est pas établie"
    if nette in exclues:
        return HORS_CHAMP, getattr(norme, "exclut", "") or ""
    return APPLICABLE, ""


def phrase_d_applicabilite(etat: str, motif: str) -> str:
    if etat == HORS_CHAMP:
        return (
            "Cette obligation ne vise pas cette décision : l'alinéa en excepte "
            + (motif or "ce type de décision")
            + "."
        )
    if etat == PORTEE_INCONNUE:
        return (
            "La nature de cette décision n'est pas établie : on ne peut pas "
            "dire si cette obligation la vise."
        )
    return ""
