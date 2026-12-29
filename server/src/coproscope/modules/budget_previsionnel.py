from __future__ import annotations

from ._budget_previsionnel_controles import CONTROLES
from ._budget_previsionnel_modele import (
    A_VERIFIER_HUMAIN,
    CONFORME,
    ECART,
    INAPPLICABLE,
    STATUTS,
    Annexes,
    BudgetPrevisionnel,
    Constat,
    Convocation,
    Copropriete,
    Dossier,
    LigneBudget,
    Vote,
)
from ._budget_previsionnel_nomenclature import COMPTES, COMPTES_SUPPRIMES, normaliser, rattacher
from ._budget_previsionnel_sources import SOURCES, Source, source

__all__ = [
    "A_VERIFIER_HUMAIN",
    "CONFORME",
    "COMPTES",
    "COMPTES_SUPPRIMES",
    "CONTROLES",
    "ECART",
    "INAPPLICABLE",
    "STATUTS",
    "SOURCES",
    "Annexes",
    "BudgetPrevisionnel",
    "Constat",
    "Convocation",
    "Copropriete",
    "Dossier",
    "LigneBudget",
    "Source",
    "Vote",
    "evaluer",
    "entrees_manquantes",
    "normaliser",
    "rattacher",
    "repartition",
    "source",
]


def evaluer(dossier: Dossier) -> tuple[Constat, ...]:
    return tuple(controle(dossier) for controle in CONTROLES)


def repartition(constats: tuple[Constat, ...]) -> dict[str, int]:
    compte = {statut: 0 for statut in STATUTS}
    for constat in constats:
        compte[constat.statut] += 1
    return compte


def entrees_manquantes(constats: tuple[Constat, ...]) -> dict[str, tuple[str, ...]]:
    index: dict[str, list[str]] = {}
    for constat in constats:
        for entree in constat.entrees_manquantes:
            index.setdefault(entree, []).append(constat.controle)
    return {entree: tuple(sorted(set(controles))) for entree, controles in sorted(index.items())}
