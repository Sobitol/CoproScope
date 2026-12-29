from __future__ import annotations

from typing import Any, Callable, Iterable

from ..modules import actes_autorisation as A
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
from ..modules._actes_vocabulaire import REL_AVIS_CS
from ..modules._resolutions_assemblees import copies_concurrentes
from ._controle_gouvernance_cellules import (
    _execution,
    _nombre,
    _fonde,
    _montant,
    _seuil,
    _source_acte,
    _numero_acte,
    _titre_acte,
)
from ._controle_gouvernance_vocabulaire import (
    CONCLUSIONS,
    CONSTATS_HORS_ECRAN,
    FORCE_VERS_STATUT,
    LIBELLES_CONSTAT,
    NATURES,
    ORDRE_STATUT,
    PORTEES,
    RESULTATS,
    STATUTS_BULLE,
    _bulle,
    _cellule,
    euros,
    pire_statut,
    statut_de_force,
)


ETATS_DE_L_OUTIL = frozenset({
    "ACTE_SANS_FONDEMENT", "URGENCE_JAMAIS_PORTEE", "OBLIGATION_NON_TENUE", "ISSUE_NON_ENONCEE", "MAJORITE_NON_ENONCEE",
    "ACTE_SANS_EXECUTION", "ISSUE_NON_LUE_A_RELIRE", "ISSUE_NON_TRACEE", "PORTEE_NON_LUE", "ECHEANCE_INCALCULABLE",
    "EXECUTION_NON_CONTROLABLE", "DELEGATION_SANS_PERIODE", "REDDITION_NON_VERIFIABLE", "ACTE_REIDENTIFIE_PAR_HUMAIN",
})

GRAVITE = {
    "PLAFOND_DEPASSE": 5,
    "DELEGATION_EXPIREE": 5,
    "MONTANT_DIVERGENT": 4,
    "ACTE_SANS_FONDEMENT": 2,
    "URGENCE_JAMAIS_PORTEE": 2,
    "OBLIGATION_NON_TENUE": 2,
    "ISSUE_NON_ENONCEE": 2,
    "MAJORITE_NON_ENONCEE": 2,
    "ACTE_SANS_EXECUTION": 2,
    "ISSUE_NON_LUE_A_RELIRE": 2,
}


def _rang_de_conclusion(trace: dict[str, Any]) -> tuple[str, str]:
    return (str(trace.get("constate_le") or ""),
            str(trace.get("trace_id") or ""))


def construire_lignes(
    matrice: list[dict[str, Any]],
    constats: list[dict[str, Any]],
    traces: list[dict[str, Any]],
    equivalents: Callable[[str], Iterable[str]] | None = None,
) -> list[dict[str, Any]]:
    copies = copies_concurrentes(matrice)

    par_acte: dict[str, list[dict[str, Any]]] = {}
    for constat in constats:
        if constat.get("sujet_kind") != "acte":
            continue
        par_acte.setdefault(str(constat.get("sujet_id")), []).append(constat)

    conclusions_par_acte: dict[str, list[dict[str, Any]]] = {}
    for trace in traces:
        if trace.get("sujet_kind") == "acte" and not trace.get("statut"):
            conclusions_par_acte.setdefault(
                str(trace.get("sujet_id")), []).append(trace)
    for candidats in conclusions_par_acte.values():
        candidats.sort(key=_rang_de_conclusion)

    lignes: list[dict[str, Any]] = []
    for row in matrice:
        acte_id = str(row.get("acte_id") or "")
        portee = str(row.get("portee") or "ORDINAIRE")
        mes_constats = par_acte.get(acte_id, [])
        codes = {str(c.get("code")) for c in mes_constats}
        fonde = _fonde(row, portee)
        seuil = _seuil(row, portee)
        execution = _execution(row, portee)
        candidats = sorted(
            (c for ident in (tuple(equivalents(acte_id)) if equivalents else (acte_id,))
             for c in conclusions_par_acte.get(ident, [])),
            key=_rang_de_conclusion)
        conclusion = (str(candidats[-1].get("verdict") or "")
                      if candidats else "a_instruire")
        lignes.append({
            "id": acte_id,
            "nature": str(row.get("nature") or ""),
            "portee": portee,
            "resultat": str(row.get("resultat") or ""),
            "exercice": str(row.get("exercice") or ""),
            "objet": str(row.get("objet") or "").strip() or "Objet non lu sur la pièce",
            "titre": _titre_acte(row),
            "numero": _numero_acte(row),
            "source": _source_acte(row),
            "date_effet": str(row.get("date_effet") or ""),
            "doc_id": str(row.get("doc_id") or ""),
            "entreprise": str(row.get("entreprise_effective") or ""),
            "montant": _montant(row),
            "montant_valeur": _nombre(row.get("montant_autorise")) or 0.0,
            "paye": _nombre(row.get("montant_paye")),
            "depenses_rattachees": int(row.get("depenses_rattachees") or 0),
            "fonde": fonde,
            "seuil": seuil,
            "execution": execution,
            "constats": codes,
            "motifs": [str(c.get("motif") or "") for c in mes_constats],
            "conclusion": conclusion if conclusion in CONCLUSIONS else "a_instruire",
            "conclusions_d_avant": candidats[::-1],
            "conclusions_nombre": len(candidats),
            "conclusions_candidates": [str(c.get("verdict") or "")
                                       for c in candidats],
            "statut_avis": statut_de_force(row["cel_avis_cs"], REL_AVIS_CS),
            "exigence_avis": _exigence_avis(row),
            "statut_fonde": pire_statut(fonde),
            "statut_seuil": pire_statut(seuil),
            "statut_execution": pire_statut(execution),
            "gravite": max((GRAVITE.get(c, 1) for c in codes), default=0),
            "rompu": bool(codes - ETATS_DE_L_OUTIL),
            "copies": {
                "rang": _titre_acte(row),
                "total": len(copies[acte_id]) + 1,
                "sans_date": sum(
                    1 for c in copies[acte_id] if not c["date_lue"]
                ) + (0 if row.get("date_effet") else 1),
                "autres": copies[acte_id],
            } if acte_id in copies else None,
        })
    lignes.sort(key=lambda l: (-l["gravite"], -l["montant_valeur"], l["id"]))
    return lignes


EXIGENCE_SEUIL_RATTACHE = "SEUIL_RATTACHE"
EXIGENCE_AUCUN_SEUIL = "AUCUN_SEUIL"
EXIGENCE_SANS_OBJET = "SANS_OBJET"

EXIGENCES_AVIS = {
    EXIGENCE_SEUIL_RATTACHE: "Un seuil de consultation est rattaché",
    EXIGENCE_AUCUN_SEUIL: "Aucun seuil de consultation rattaché",
    EXIGENCE_SANS_OBJET: "Consultation sans objet sur ce type",
}


def _exigence_avis(row: dict[str, Any]) -> str:
    if str(row.get("cel_avis_cs") or "") == "NON_APPLICABLE":
        return EXIGENCE_SANS_OBJET
    try:
        rattaches = int(row.get("nb_seuil_consultation_cs") or 0)
    except (TypeError, ValueError):
        rattaches = 0
    return EXIGENCE_SEUIL_RATTACHE if rattaches >= 1 else EXIGENCE_AUCUN_SEUIL


CHAMPS_FILTRABLES: tuple[dict[str, Any], ...] = (
    {"cle": "nature", "label": "Nature de la décision", "options": NATURES,
     "lire": lambda l: l["nature"]},
    {"cle": "type", "label": "Type de résolution", "options": PORTEES,
     "lire": lambda l: l["portee"]},
    {"cle": "issue", "label": "Issue du vote", "options": RESULTATS,
     "lire": lambda l: l["resultat"]},
    {"cle": "seuil", "label": "Seuils franchis", "options": STATUTS_BULLE,
     "lire": lambda l: l["statut_seuil"]},
    {"cle": "fonde", "label": "Ce qui la fonde", "options": STATUTS_BULLE,
     "lire": lambda l: l["statut_fonde"]},
    {"cle": "execution", "label": "Exécution", "options": STATUTS_BULLE,
     "lire": lambda l: l["statut_execution"]},
    {"cle": "conclusion", "label": "Ma conclusion", "options": CONCLUSIONS,
     "lire": lambda l: l["conclusion"]},
    {"cle": "avis", "label": "Avis du conseil syndical", "options": STATUTS_BULLE,
     "lire": lambda l: l["statut_avis"]},
    {"cle": "exigence_avis", "label": "Exigence de consultation",
     "options": EXIGENCES_AVIS, "lire": lambda l: l["exigence_avis"]},
    {"cle": "constat", "label": "Constat", "options": LIBELLES_CONSTAT,
     "lire": lambda l: l["constats"]},
)

CHAMP_PAR_CLE = {champ["cle"]: champ for champ in CHAMPS_FILTRABLES}

HORS_BARRE = ("constat", "avis", "exigence_avis")
CHAMPS_BARRE = tuple(c for c in CHAMPS_FILTRABLES if c["cle"] not in HORS_BARRE)


def appliquer_filtres(
    lignes: list[dict[str, Any]], filtres: dict[str, str]
) -> list[dict[str, Any]]:
    actifs = [
        cle for cle, valeur in (filtres or {}).items()
        if valeur and valeur != "toutes" and cle in CHAMP_PAR_CLE
    ]
    if not actifs:
        return list(lignes)
    resultat = []
    for ligne in lignes:
        garde = True
        for cle in actifs:
            lu = CHAMP_PAR_CLE[cle]["lire"](ligne)
            attendu = filtres[cle]
            if isinstance(lu, (set, frozenset)):
                if attendu not in lu:
                    garde = False
                    break
            elif lu != attendu:
                garde = False
                break
        if garde:
            resultat.append(ligne)
    return resultat


def libelle_filtres(filtres: dict[str, str]) -> list[dict[str, str]]:
    puces = []
    for cle, valeur in (filtres or {}).items():
        if not valeur or valeur == "toutes" or cle not in CHAMP_PAR_CLE:
            continue
        champ = CHAMP_PAR_CLE[cle]
        puces.append({
            "cle": cle,
            "label": champ["label"],
            "valeur": champ["options"].get(valeur, valeur),
        })
    return puces
