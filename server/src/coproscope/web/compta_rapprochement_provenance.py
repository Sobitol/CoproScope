from __future__ import annotations

import re
from typing import Any, Mapping

ORIGINE_MONTANT = {
    "ttc": "la facture",
    "montant_depense": "la ligne de depenses",
    "amount": "la ligne de depenses",
    "statement_amount": "l'etat des depenses",
}

_MARQUEURS_VIDES = {"", "vid", "vide", "nan", "none", "null", "na", "nd"}


def est_marqueur_vide(value: Any) -> bool:

    normalized = re.sub(r"[^a-z0-9]+", "", str(value or "").strip().lower())
    return normalized in _MARQUEURS_VIDES


def premiere_valeur_et_source(row: Mapping[str, Any], *fields: str) -> tuple[str, str]:

    for field in fields:
        value = str(row.get(field) or "").strip()
        if value and not est_marqueur_vide(value):
            return value, field
    return "", ""


def premiere_valeur(row: Mapping[str, Any], *fields: str) -> str:

    return premiere_valeur_et_source(row, *fields)[0]


def signal_montant(montant: str, champ: str) -> str:

    if not montant:
        return ""
    origine = ORIGINE_MONTANT.get(champ, "")
    if not origine:
        return f"Montant a retrouver: {montant} EUR"
    return f"Montant a retrouver: {montant} EUR, lu sur {origine}"
