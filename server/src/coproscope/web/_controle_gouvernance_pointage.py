from __future__ import annotations

from typing import Any, Callable

from ..modules._actes_typologie import CTRL_ANNEXE, CTRL_DEVIS
from ..modules._actes_vocabulaire import REL_ANNEXE_VISEE, REL_DEVIS_RETENU
from ._controle_gouvernance_vocabulaire import _cellule

Citer = Callable[[dict[str, Any], str], "dict[str, Any] | None"]

_L_ANNEXE = {
    "nom": "Annexe visée",
    "court": {"disponible": "annexe au dossier", "confirmer": "annexe à confirmer", "manquante": "annexe absente"},
    "disponible": "L'annexe visée par la résolution est au dossier.",
    "confirmer": "Annexe citée, correspondance à confirmer.",
    "manquante": "CoproScope a cherché l'annexe de cette résolution dans les pièces lues et ne l'a pas trouvée.",
    "non_recherchee": "CoproScope ne cherche pas encore les annexes. Il ne sait donc pas si la résolution en a une, ni si elle est au dossier.",
}

ARTICLE_DEVIS = "Loi 65-557, article 21 alinéa 2"

_L_DEVIS = {
    "nom": "Devis associé",
    "court": {"disponible": "devis rattaché", "confirmer": "devis à confirmer", "manquante": "aucun devis rattaché"},
    "disponible": "Un devis est rattaché à cette décision.",
    "confirmer": "Devis cité, rattachement à confirmer.",
    "manquante": "Aucun devis n'est rattaché. Le devis n'est pas obligatoire : "
                 "son absence n'est pas un manquement.",
}


def bulle_annexe(
    ligne: dict[str, Any], portee: str, citation: Citer
) -> dict[str, Any]:
    return _cellule(
        ligne["cel_annexe"], portee, CTRL_ANNEXE, _L_ANNEXE,
        citation=citation(ligne, "annexe"), relation=REL_ANNEXE_VISEE,
    )


def bulle_devis(
    ligne: dict[str, Any], portee: str, citation: Citer
) -> dict[str, Any]:
    return _cellule(
        ligne["cel_devis"], portee, CTRL_DEVIS, _L_DEVIS,
        legifrance=ARTICLE_DEVIS, citation=citation(ligne, "devis"),
        relation=REL_DEVIS_RETENU,
    )
