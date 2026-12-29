# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any

NATURES_PANNE: dict[str, dict[str, str]] = {
    "comptes_contradictoires": {
        "titre": "Cet ecran se contredit. Ne vous fiez a aucun des deux nombres.",
        "explication": (
            "La synthese a annonce {attendu} lignes et le tableau en trouve {trouve}, "
            "pour exactement le meme filtre. Les deux viennent du meme calcul: ils ne "
            "peuvent pas differer si l'instance est coherente."
        ),
        "consigne": (
            "Reconstruisez l'instance, puis rouvrez cet ecran. Si l'ecart persiste, "
            "c'est un defaut du logiciel et non de vos documents."
        ),
    },
}

RESERVE_PANNE = (
    "Une autre cause est possible et cet ecran ne sait pas les distinguer: un lien "
    "ancien ou modifie a la main transporte un nombre perime. Si vous etes arrive "
    "ici par un signet, revenez par la synthese avant de conclure."
)


def panne_instrument(
    attendu: int | None,
    trouve: int,
    nature: str = "comptes_contradictoires",
) -> dict[str, Any] | None:
    if attendu is None or attendu == trouve:
        return None
    modele = NATURES_PANNE.get(nature)
    if modele is None:
        return {
            "nature": nature,
            "titre": "Cet ecran se contredit.",
            "explication": (
                "Deux vues du meme calcul ne rendent pas la meme chose, et cette page "
                "ne sait pas decrire cette contradiction-la."
            ),
            "consigne": "Reconstruisez l'instance, puis rouvrez cet ecran.",
            "reserve": RESERVE_PANNE,
            "attendu": attendu,
            "trouve": trouve,
        }
    return {
        "nature": nature,
        "titre": modele["titre"],
        "explication": modele["explication"].format(attendu=attendu, trouve=trouve),
        "consigne": modele["consigne"],
        "reserve": RESERVE_PANNE,
        "attendu": attendu,
        "trouve": trouve,
    }
