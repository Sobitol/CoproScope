# -*- coding: utf-8 -*-

from __future__ import annotations

import unicodedata
from typing import Iterable

__all__ = [
    "FRAGMENTS_DE_FORME",
    "designations_declarees",
    "fragments_de_rejet",
    "normalise_pour_comparaison",
]

FRAGMENTS_DE_FORME: tuple[str, ...] = (
    "designation",
    "quantite",
    "prix uni",
    "montant ht",
    "total ht",
    "total ttc",
    "total tva",
    "net a payer",
    "net à payer",
    "echeance",
    "échéance",
    "reglement",
    "règlement",
    "comptant",
    "date des travaux",
    "bon de commande",
    "logement",
    "payer en ligne",
    "nos references",
    "vos references",
    "numero de contrat",
    "numero de facture",
    "sdc ",
    "syndicat",
    "client",
    "installation de chantier",
    "modes de paiement",
    "conditions de paiement",
    "objet",
    "adresse du chantier",
    "capital",
    "sage",
    "www.",
)


def normalise_pour_comparaison(valeur: str) -> str:
    texte = str(valeur or "").replace(chr(0x00A0), " ").replace(chr(0x202F), " ")
    texte = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", texte).strip()).lower()
    return "".join(c for c in texte if not unicodedata.combining(c)).strip()


LONGUEUR_MINIMALE = 6


def designations_declarees(payload: object) -> tuple[str, ...]:
    valeurs: list[str] = []
    nom = getattr(payload, "display_name", "")
    if isinstance(nom, str):
        valeurs.append(nom)
    brut = getattr(payload, "payload", None)
    if isinstance(brut, dict):
        reglages = brut.get("settings")
        if isinstance(reglages, dict):
            factures = reglages.get("factures")
            if isinstance(factures, dict):
                declarees = factures.get("designations_du_client")
                if isinstance(declarees, (list, tuple)):
                    valeurs.extend(str(v) for v in declarees)
    retenues: list[str] = []
    for valeur in valeurs:
        fragment = normalise_pour_comparaison(valeur)
        if len(fragment) >= LONGUEUR_MINIMALE and fragment not in retenues:
            retenues.append(fragment)
    return tuple(retenues)


def fragments_de_rejet(designations_du_client: Iterable[str] = ()) -> list[str]:
    fragments = list(FRAGMENTS_DE_FORME)
    for valeur in designations_du_client:
        fragment = normalise_pour_comparaison(valeur)
        if len(fragment) >= LONGUEUR_MINIMALE and fragment not in fragments:
            fragments.append(fragment)
    return fragments
