# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from collections.abc import Mapping
from functools import lru_cache

from .incidentops_view import STATUS_LABELS as STATUTS_DES_INCIDENTS

STATUT_NON_LU = "Statut non lu"

_FORME_DE_CODE = re.compile(r"[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*")

STATUTS_DE_PIECE: dict[str, str] = {
    "PRESENT": "au dossier",
    "ABSENT": "manquante",
    "MISSING": "manquante",
    "A_DEMANDER": "à demander",
    "OBSOLETE": "trop ancienne",
    "A_CLASSER": "à classer",
    "A_VERIFIER_CLASSEMENT": "classement à vérifier",
}

CODES_DE_DECISION = ("PREUVE_A_DEMANDER", "PREUVE_LOCALE_A_VERIFIER", "CANDIDAT_AVANT_AG")


@lru_cache(maxsize=1)
def statuts_de_decision() -> dict[str, str]:
    from .viewmodels._registre_helpers import _decision_status

    return {code: _decision_status(code, False)["label"] for code in CODES_DE_DECISION}


STATUTS_DE_RAPPROCHEMENT: dict[str, str] = {
    "SANS_ETAT_DEPENSES": "état des dépenses absent",
    "MATCH_REFERENCE": "référence de la facture trouvée",
    "MATCH_AMOUNT_SUPPLIER": "montant et fournisseur concordent",
    "MATCH_AMOUNT_ALIAS": "montant et alias du fournisseur concordent",
    "CANDIDAT_SOMME_MULTI_LIGNES": "somme de plusieurs lignes, à confirmer",
    "CANDIDAT_MONTANT_FAMILLE": "montant et famille comptable, à confirmer",
    "CANDIDAT_NOM_SIMILAIRE": "nom du fournisseur similaire, à confirmer",
    "CANDIDAT_DIVISION_EGALE": "facture en plusieurs lignes de même montant, à confirmer",
    "CANDIDAT_REGROUPEMENT_FACTURES": "plusieurs factures pour une seule ligne, à confirmer",
    "CANDIDAT_REFERENCE_AMBIGUE": "référence trouvée plusieurs fois",
    "CANDIDAT_MONTANT_AMBIGU": "montant trouvé plusieurs fois",
    "CANDIDAT_VENTILATION_AMBIGUE": "plusieurs ventilations possibles",
    "CANDIDAT_MONTANT_SANS_NOM": "montant exact, fournisseur non reconnu",
    "CANDIDAT_FOURNISSEUR_SANS_MONTANT": "fournisseur reconnu, montant introuvable",
    "CANDIDAT_FAMILLE_SEULE": "seule la famille comptable concorde",
    "NON_RAPPROCHE": "aucun indice suffisant",
}


def table_de_la_source(source: object) -> Mapping[str, str]:
    if source == "DocOps":
        return STATUTS_DE_PIECE
    if source == "DecisionOps":
        return statuts_de_decision()
    if source == "IncidentOps":
        return STATUTS_DES_INCIDENTS
    return {}


def est_un_code(texte: str) -> bool:
    return bool(_FORME_DE_CODE.fullmatch(texte)) and (texte.isupper() or "_" in texte)


def _majuscule(texte: str) -> str:
    return texte[:1].upper() + texte[1:]


def statut_en_mots(valeur: object, table: Mapping[str, str]) -> str:
    texte = str(valeur or "").strip()
    if not texte:
        return STATUT_NON_LU
    if not est_un_code(texte):
        return texte
    mot = table.get(texte.upper())
    return _majuscule(mot) if mot else STATUT_NON_LU


def libelle_du_statut(code: object) -> str:
    mot = STATUTS_DE_RAPPROCHEMENT.get(str(code or "").strip().upper())
    return _majuscule(mot) if mot else ""


def statut_d_une_source(valeur: object, source: object) -> str:
    return statut_en_mots(valeur, table_de_la_source(source))
