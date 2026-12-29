# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any, Mapping

from ..vault.gouvernance_store import GouvernanceStoreIndisponible, store_path
from . import documents_explorateur as explorateur
from ._controle_gouvernance_acces_piece import chemin_de_piece, chemin_pour_sujet, date_lisible

RECEPTION_ABSENTE = "date de réception non établie"
EXPEDITEUR_ABSENT = "expéditeur non établi"
CANAL_ABSENT = "canal non établi"
DATE_DU_DOCUMENT_ABSENTE = "date du document non lue"
NON_RANGE = "rangement non établi : ce document n'est pas au registre"

AUCUNE_DECISION = "Aucune décision ne mentionne ce document"
DECISIONS_NON_LUES = "les décisions ne sont pas encore lues"

TITRE_DE_LA_RUBRIQUE_SERT = "Mentionné par"
LA_DECISION_EST_TIREE_DE_LA = "pièce d'où la décision est tirée"
LA_DECISION_S_APPUIE_SUR_LA = "pièce mentionnée par la décision"


def _date_du_document(ligne: Mapping[str, Any] | None) -> str:
    return date_lisible((ligne or {}).get("suspected_date")) or DATE_DU_DOCUMENT_ABSENTE


def _reception(ligne: Mapping[str, Any] | None) -> str:
    return RECEPTION_ABSENTE


def _expediteur(ligne: Mapping[str, Any] | None) -> str:
    return EXPEDITEUR_ABSENT


def _canal(ligne: Mapping[str, Any] | None) -> str:
    return CANAL_ABSENT


def _recu(ligne: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    valeurs = (
        ("Date du document", _date_du_document(ligne), DATE_DU_DOCUMENT_ABSENTE),
        ("Reçu le", _reception(ligne), RECEPTION_ABSENTE),
        ("De", _expediteur(ligne), EXPEDITEUR_ABSENT),
        ("Par", _canal(ligne), CANAL_ABSENT),
    )
    return [{"libelle": libelle, "valeur": valeur, "absent": valeur == absence} for libelle, valeur, absence in valeurs]


def _famille(ligne: Mapping[str, Any]) -> tuple[str, str]:
    cle = explorateur.famille_de(ligne)
    return cle, explorateur.libelle_famille(cle)


def _exercice(ligne: Mapping[str, Any]) -> tuple[str, str]:
    cle = explorateur.exercice_de(ligne)
    return cle, explorateur.libelle_exercice(cle)


def _range(ligne: Mapping[str, Any] | None, nom: str) -> list[dict[str, str]]:
    if ligne is None:
        return []
    cle_famille, famille = _famille(ligne)
    cle_exercice, exercice = _exercice(ligne)
    return [
        {"libelle": "Documents", "href": explorateur.adresse()},
        {"libelle": famille, "href": explorateur.adresse(cle_famille)},
        {"libelle": exercice, "href": explorateur.adresse(cle_famille, cle_exercice)},
        {"libelle": nom, "href": ""},
    ]


def _coffre_lu(instance: Any) -> bool:
    try:
        return store_path(instance).exists()
    except GouvernanceStoreIndisponible:
        return False


def _lignes_qui_citent(instance: Any, doc_id: str) -> list[dict[str, Any]]:
    from ..modules import actes_autorisation as A
    from ..modules._actes_mentions import actes_qui_mentionnent

    ids = actes_qui_mentionnent(instance, doc_id)
    return A.matrice(instance, [("acte", "in", ids)]) if ids else []


def _titre_de_decision(ligne: Mapping[str, Any]) -> str:
    from ._controle_gouvernance_source import construire_lignes

    decision = construire_lignes([dict(ligne)], [], [])[0]
    return " — ".join(x for x in (str(decision.get("titre") or "Décision"), str(decision.get("objet") or "")) if x)


def _sert_de_preuve(instance: Any, doc_id: str) -> dict[str, Any]:
    if not _coffre_lu(instance):
        return {"etat": "pas_lues", "phrase": DECISIONS_NON_LUES, "decisions": []}
    lignes = _lignes_qui_citent(instance, doc_id)
    if not lignes:
        return {"etat": "aucune", "phrase": AUCUNE_DECISION, "decisions": []}
    return {
        "etat": "lues",
        "phrase": "",
        "decisions": [
            {
                "titre": _titre_de_decision(ligne),
                "role": LA_DECISION_EST_TIREE_DE_LA if str(ligne.get("doc_id") or "") == doc_id
                else LA_DECISION_S_APPUIE_SUR_LA,
                "href": chemin_pour_sujet(chemin_de_piece(doc_id), "acte", str(ligne.get("acte_id") or "")),
            }
            for ligne in lignes
        ],
    }


def construire(instance: Any, doc_id: str, ligne: Mapping[str, Any] | None, nom: str) -> dict[str, Any]:
    return {
        "recu": _recu(ligne),
        "range": _range(ligne, nom),
        "non_range": NON_RANGE,
        "sert": _sert_de_preuve(instance, doc_id),
        "sert_titre": TITRE_DE_LA_RUBRIQUE_SERT,
    }


__all__ = [
    "AUCUNE_DECISION", "CANAL_ABSENT", "DATE_DU_DOCUMENT_ABSENTE", "DECISIONS_NON_LUES", "EXPEDITEUR_ABSENT",
    "NON_RANGE", "RECEPTION_ABSENTE", "construire",
]
