from __future__ import annotations

from typing import Any, Iterable

from ..modules import actes_autorisation as A
from ..modules._actes_recherches import recherche_de
from ..modules._actes_typologie import (
    CTRL_ANNEXE,
    CTRL_AVIS_CS,
    CTRL_DEVIS,
    CTRL_EXECUTION,
    CTRL_RAPPORT_CS,
    CTRL_SEUIL,
    controle_applicable,
    motif_hors_controle,
)


STATUTS_BULLE = {
    "disponible": "Source disponible",
    "confirmer": "À confirmer",
    "manquante": "Source manquante",
    "non_recherchee": "Source non recherchée",
    "non_applicable": "Non exigé ici",
}

DETAIL_NON_RECHERCHEE = (
    "CoproScope ne cherche pas encore cette source. Il ne sait donc pas si "
    "elle existe, ni si elle est au dossier."
)

FORCE_VERS_STATUT = {
    A.FORCE_PIECE: "disponible",
    A.FORCE_AFFIRME: "confirmer",
    A.FORCE_ABSENT: "manquante",
    "NON_APPLICABLE": "non_applicable",
}


def statut_de_force(valeur: str, relation: str = "") -> str:
    statut = FORCE_VERS_STATUT.get(valeur, "manquante")
    if statut == "manquante" and relation and recherche_de(relation) is None:
        return "non_recherchee"
    return statut


NATURES = {
    "RESOLUTION_AG": "Résolution d'assemblée",
    "DECISION_CS_DELEGUEE": "Décision du conseil syndical",
    "URGENCE_SYNDIC": "Dépense engagée en urgence",
}

PORTEES = {
    "ENGAGEMENT_DEPENSE": "Engagement de dépense",
    "APPROBATION_COMPTES": "Approbation des comptes",
    "BUDGET_PREVISIONNEL": "Budget prévisionnel",
    "FONDS_TRAVAUX": "Fonds de travaux",
    "DELEGATION_CS": "Délégation au conseil syndical",
    "SEUIL": "Seuil de l'article 21",
    "DESIGNATION_SYNDIC": "Désignation du syndic",
    "DESIGNATION_ORGANE": "Désignation à une fonction",
    "AUTORISATION_COPROPRIETAIRE": "Autorisation à un copropriétaire",
    "MODALITES": "Modalité d'organisation",
    "ORDINAIRE": "Type non reconnu",
}

RESULTATS = {
    "ADOPTEE": "Adoptée",
    "REJETEE": "Rejetée",
    "PAS_DE_VOTE": "Pas de vote",
    "VOTE_SANS_FORMULE": "Voix comptées, issue du vote non lue dans le procès-verbal",
    "SANS_ISSUE_TRACEE": "Ni voix ni issue lues dans le procès-verbal",
    "ISSUE_NON_LUE": "Issue écrite, non lue par le logiciel, à relire",
}

CONCLUSIONS = {
    "a_instruire": "À instruire",
    "QUESTION_POSEE": "Question posée",
    "CONTROLE_TRACE": "Contrôle tracé",
    "RESERVE": "Réserve posée",
}

LIBELLES_CONSTAT = {
    "ACTE_SANS_FONDEMENT": "Aucune délégation rattachée à cette décision dans CoproScope",
    "OBLIGATION_NON_TENUE": "Obligation née après la décision, sans pièce rattachée dans CoproScope",
    "URGENCE_JAMAIS_PORTEE": "Urgence sans ratification rattachée dans CoproScope",
    "DELEGATION_EXPIREE": "Décision prise après l'expiration de la délégation",
    "PLAFOND_DEPASSE": "Plafond de délégation franchi en cumul",
    "ACTE_SANS_EXECUTION": "Voté, aucune dépense rattachée",
    "MONTANT_DIVERGENT": "Payé autrement que voté",
    "ISSUE_NON_ENONCEE": "Issue du vote non lue dans le procès-verbal",
    "ISSUE_NON_LUE_A_RELIRE": "Conclusion écrite au procès-verbal, non lue par le logiciel",
    "MAJORITE_NON_ENONCEE": "Majorité non lue dans le procès-verbal",
    "PV_SANS_DATE_LUE": "Procès-verbal dont la date d'assemblée n'a pas été lue",
}

CONSTATS_HORS_ECRAN = {
    "EURO_SANS_ACTE": "dépenses hors budget prévisionnel qu'aucun acte ne couvre",
    "IMPUTATION_A_TRANCHER": "dépenses dont l'imputation reste à trancher",
    "TVA_INCOHERENTE": "écarts entre la T.V.A. retenue et celle annoncée",
}

ORDRE_STATUT = ("manquante", "confirmer", "non_recherchee", "disponible", "non_applicable")


def pire_statut(bulles: Iterable[dict[str, Any]]) -> str:
    pire = ""
    for bulle in bulles or ():
        for candidate in [bulle, *(bulle.get("sous") or ())]:
            statut = candidate.get("statut", "")
            if statut == "non_applicable":
                continue
            if not pire or ORDRE_STATUT.index(statut) < ORDRE_STATUT.index(pire):
                pire = statut
    return pire or "non_applicable"


def euros(valeur: Any) -> str:
    try:
        montant = float(valeur)
    except (TypeError, ValueError):
        return ""
    entier, _, decimales = f"{montant:,.2f}".partition(".")
    return entier.replace(",", " ") + "," + decimales + " EUR"


COURT_GENERIQUE = {"disponible": "pièce rattachée", "confirmer": "à confirmer", "manquante": "aucune pièce rattachée"}
COURT_SANS_OBJET, COURT_NON_LU = "—", "non lu"
COURT_NON_RELIE = "pas encore relié"


def reponse_de(statut: str, libelles: dict[str, Any]) -> str:
    if statut == "non_applicable":
        return COURT_SANS_OBJET
    if statut == "non_recherchee":
        return COURT_NON_LU
    return (libelles.get("court") or {}).get(statut) or COURT_GENERIQUE[statut]


def _bulle(
    statut: str,
    texte: str,
    detail: str = "",
    *,
    sous: list[dict[str, Any]] | None = None,
    legifrance: str = "",
    citation: dict[str, Any] | None = None,
    reponse: str = "",
) -> dict[str, Any]:
    return {
        "statut": statut,
        "statut_libelle": STATUTS_BULLE[statut],
        "texte": texte,
        "reponse": reponse,
        "detail": detail,
        "sous": sous or [],
        "legifrance": legifrance,
        "citation": citation,
    }


def _cellule(
    valeur: str,
    portee: str,
    controle: str,
    libelles: dict[str, str],
    *,
    legifrance: str = "",
    citation: dict[str, Any] | None = None,
    relation: str = "",
) -> dict[str, Any]:
    statut = statut_de_force(valeur, relation)
    if statut == "non_applicable":
        motif = motif_hors_controle(portee, controle) if controle else ""
        return _bulle(
            statut,
            libelles["nom"],
            motif or "Ce contrôle n'a pas d'objet sur ce type.",
            legifrance=legifrance,
            reponse=reponse_de(statut, libelles),
        )
    detail = libelles.get(statut, "")
    if statut == "non_recherchee" and not detail:
        detail = DETAIL_NON_RECHERCHEE
    return _bulle(statut, libelles["nom"], detail,
                  legifrance=legifrance, citation=citation, reponse=reponse_de(statut, libelles))
