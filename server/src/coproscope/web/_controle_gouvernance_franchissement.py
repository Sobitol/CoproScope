# -*- coding: utf-8 -*-

from __future__ import annotations

from decimal import Decimal

from ..modules._montants import MontantIllisible, montant_decimal

__all__ = [
    "FRANCHI",
    "NON_COMPARABLE",
    "NON_FRANCHI",
    "franchissement",
    "phrase_de_franchissement",
]

FRANCHI = "FRANCHI"
NON_FRANCHI = "NON_FRANCHI"
NON_COMPARABLE = "NON_COMPARABLE"

MANQUE_ACTE = "montant de la decision"
MANQUE_SEUIL = "montant du seuil"
MANQUE_LES_DEUX = "les deux montants"


def _lu(valeur: object) -> Decimal | None:
    try:
        return montant_decimal(valeur)
    except MontantIllisible:
        return None


def franchissement(montant_acte: object, montant_seuil: object) -> tuple[str, str]:
    acte, seuil = _lu(montant_acte), _lu(montant_seuil)
    if acte is None and seuil is None:
        return NON_COMPARABLE, MANQUE_LES_DEUX
    if acte is None:
        return NON_COMPARABLE, MANQUE_ACTE
    if seuil is None:
        return NON_COMPARABLE, MANQUE_SEUIL
    return (FRANCHI, "") if acte > seuil else (NON_FRANCHI, "")


def phrase_de_franchissement(etat: str, motif: str) -> str:
    if etat == FRANCHI:
        return (" Le montant de cette décision **dépasse** ce seuil : "
                "l'obligation s'applique.")
    if etat == NON_FRANCHI:
        return (" Le montant de cette décision **ne dépasse pas** ce seuil : "
                "l'obligation ne s'applique pas de ce fait.")
    return (" Le franchissement **n'a pas pu être calculé** : il manque "
            f"{motif or 'un montant'}. Ce n'est pas un « non » : "
            "sur cette ligne, on ne sait pas.")
