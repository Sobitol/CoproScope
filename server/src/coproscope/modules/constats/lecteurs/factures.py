from __future__ import annotations

from typing import Any

from ..._factures_doublons import DOUBLON_DATES_DIFFERENTES, DOUBLON_POTENTIEL
from ..forme import ECART_DANS_UNE_PIECE, REGLE_DU_PRODUIT, Constat, Fondement
from ..registre import Controle
from ._fichiers import FACTURES, constats_des_fichiers, factures_lues, tous_les_fichiers

CLE, ENTREE = "factures.anomalies", "anomalies_de_facture"
DOUBLONS = (DOUBLON_POTENTIEL, DOUBLON_DATES_DIFFERENTES)
FONDEMENTS = (Fondement(ECART_DANS_UNE_PIECE), Fondement(REGLE_DU_PRODUIT))


def _fondement(code: str) -> Fondement:
    return Fondement(REGLE_DU_PRODUIT if code in DOUBLONS else ECART_DANS_UNE_PIECE)


def _lire(instance: Any, exercice: str | None) -> list[Constat]:
    fichiers = tous_les_fichiers(instance, exercice, "invoice_anomalies")
    return constats_des_fichiers(
        CLE, ENTREE, fichiers, exercice, "anomaly", "factures.anomalie", _fondement, FONDEMENTS,
        pour_rien=(factures_lues(instance),))


CONTROLES = (Controle(CLE, "B", ("piece",), (ENTREE, FACTURES), FONDEMENTS, _lire),)
