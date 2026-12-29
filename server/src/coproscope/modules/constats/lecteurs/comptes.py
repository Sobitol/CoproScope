from __future__ import annotations

from typing import Any

from ..forme import ECART_ENTRE_PIECES, PAS_ENCORE_LUE, Constat, Entree, Fondement
from ..matiere import inapplicable
from ..registre import Controle
from ._fichiers import FACTURES, constats_des_fichiers, factures_lues, tous_les_fichiers

CLE, ENTREE, ETAT = "comptes.controles", "controles_comptables", "etat_des_depenses"
AVEUX = {"AUCUNE_FACTURE_RECONSTITUEE": FACTURES, "ETAT_DEPENSES_A_FOURNIR": ETAT}
FONDEMENTS = (Fondement(ECART_ENTRE_PIECES),)


def _lire(instance: Any, exercice: str | None) -> list[Constat]:
    fichiers = tous_les_fichiers(instance, exercice, "accounting_controls")
    aveux = []
    for annee, lignes in list(fichiers.items()):
        non_lues = sorted({AVEUX[ligne["control"]] for ligne in lignes or () if ligne["control"] in AVEUX})
        if not non_lues:
            continue
        aveux.append(inapplicable(CLE, FONDEMENTS, annee, tuple(Entree(nom, PAS_ENCORE_LUE) for nom in non_lues)))
        autres = [ligne for ligne in lignes if ligne["control"] not in AVEUX]
        if autres:
            fichiers[annee] = autres
        else:
            del fichiers[annee]
    if aveux and not fichiers:
        return aveux
    return aveux + constats_des_fichiers(
        CLE, ENTREE, fichiers, exercice, "control", "comptes.controle", lambda code: FONDEMENTS[0], FONDEMENTS,
        pour_rien=(factures_lues(instance),))


CONTROLES = (Controle(CLE, "B", ("piece",), (ENTREE, FACTURES, ETAT), FONDEMENTS, _lire),)
