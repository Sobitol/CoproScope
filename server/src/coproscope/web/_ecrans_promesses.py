# -*- coding: utf-8 -*-

from __future__ import annotations

from typing import NamedTuple


class PromesseSansChemin(NamedTuple):

    table: str
    titre: str
    corps: str


SANS_CHEMIN_DE_PRODUCTION: tuple[PromesseSansChemin, ...] = (
    PromesseSansChemin(
        table="dossiers_depense",
        titre="Rattacher un acte à un euro",
        corps=(
            "Aucun geste de l'application n'écrit dans « dossiers_depense », et le lien "
            "« AUTORISE » qui relierait un acte à une dépense n'est posé par aucun chemin. "
            "Tant que c'est le cas, « aucune dépense rattachée » est un état de l'outil et "
            "non un constat sur la copropriété."
        ),
    ),
)

PAR_TABLE: dict[str, PromesseSansChemin] = {
    promesse.table: promesse for promesse in SANS_CHEMIN_DE_PRODUCTION
}


def exigences() -> tuple[tuple[str, str], ...]:
    return tuple((promesse.titre, promesse.corps) for promesse in SANS_CHEMIN_DE_PRODUCTION)
