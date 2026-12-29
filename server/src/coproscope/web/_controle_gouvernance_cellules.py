from __future__ import annotations

from typing import Any

from ..modules._actes_typologie import CTRL_EXECUTION, motif_hors_controle
from ._controle_gouvernance_cellules_fonde import (
    _L_AVIS,
    _L_RAPPORT,
    _L_RESOLUTION,
    _L_SEUIL_CONCURRENCE,
    _L_SEUIL_CONSULTATION_CS,
    _L_SEUIL_NON_ATTRIBUE,
    _L_SEUIL_RETIRE,
    _PHRASES_PAR_NORME,
    _bulle_seuil,
    _date_de_deliberation,
    _fonde,
    _nombre,
    _numero_acte,
    _phrases,
    _seuil,
    _source_acte,
    _titre_acte,
    _verdict_seuil,
    citation,
    citation_acte,
)
from ._controle_gouvernance_pointage import (
    _L_ANNEXE,
    _L_DEVIS,
    bulle_annexe,
    bulle_devis,
)
from ._controle_gouvernance_vocabulaire import COURT_NON_RELIE, COURT_SANS_OBJET, FORCE_VERS_STATUT, _bulle, euros


def _execution(ligne: dict[str, Any], portee: str) -> list[dict[str, Any]]:
    if FORCE_VERS_STATUT.get(ligne["cel_execution"]) == "non_applicable":
        return [_bulle(
            "non_applicable",
            "Exécution",
            motif_hors_controle(portee, CTRL_EXECUTION) or "Ce contrôle n'a pas d'objet sur ce type.",
            reponse=COURT_SANS_OBJET,
        )]
    rattachees = int(ligne.get("depenses_rattachees") or 0)
    vote = _nombre(ligne.get("montant_autorise"))
    paye = _nombre(ligne.get("montant_paye"))
    if not rattachees:
        bulle = _bulle(
            "non_recherchee",
            "Factures et comptes : pas encore relié",
            "Aucune dépense n'est rattachée à cet acte. Le lien entre un acte et un euro "
            "n'existe pas encore dans l'outil : c'est un état de l'outil, pas un constat "
            "sur la copropriété.",
            reponse=COURT_NON_RELIE,
        )
        bulle["etat_de_l_outil"] = True
        return [bulle]
    detail = f"{rattachees} dépense" + ("s rattachées" if rattachees > 1 else " rattachée")
    if vote is not None and paye is not None and abs(paye - vote) > 0.005:
        return [_bulle(
            "confirmer",
            f"Payé {euros(paye)} pour {euros(vote)} votés",
            detail + ". L'écart n'est pas conclu : il est posé.",
            reponse=f"Payé {euros(paye)} pour {euros(vote)} votés",
        )]
    return [_bulle("disponible", f"Facture rattachée, {euros(paye)}", detail + ".", reponse=f"Facture rattachée, {euros(paye)}")]


def _montant(ligne: dict[str, Any]) -> dict[str, Any]:
    vote = _nombre(ligne.get("montant_autorise"))
    paye = _nombre(ligne.get("montant_paye"))
    rattachees = int(ligne.get("depenses_rattachees") or 0)
    if vote is None:
        return {
            "ton": "gris", "picto": "?", "valeur": "Aucun montant",
            "verdict": "Aucun montant lu sur la pièce",
            "lu_sur": "", "etat": "absent",
        }
    lu = {"CORPS_RESOLUTION": "lu dans le corps de la résolution",
          "ORDRE_DU_JOUR": "lu sur l'ordre du jour",
          "DEVIS_LIE": "lu sur le devis rattaché",
          "ANNEXE": "lu sur une annexe"}.get(str(ligne.get("montant_lu_sur") or ""), "")
    if rattachees and paye is not None and abs(paye - vote) > 0.005:
        return {"ton": "rouge", "picto": "X", "valeur": euros(vote),
                "verdict": f"{euros(paye)} payés pour ce montant voté",
                "lu_sur": lu, "etat": "divergent"}
    if not rattachees and vote > 0 and str(ligne.get("portee") or "") in ("SEUIL", "BUDGET_PREVISIONNEL"):
        return {"ton": "gris", "picto": "i", "valeur": euros(vote),
                "verdict": "Montant de référence, pas une dépense",
                "lu_sur": lu, "etat": "sans_execution"}
    if not rattachees and vote > 0:
        return {"ton": "orange", "picto": "?", "valeur": euros(vote),
                "verdict": "Aucune dépense rattachée par l'outil",
                "lu_sur": lu, "etat": "sans_execution"}
    return {"ton": "vert", "picto": "OK", "valeur": euros(vote),
            "verdict": "Voté et payé pour le même montant",
            "lu_sur": lu, "etat": "execute"}
