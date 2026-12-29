from __future__ import annotations

from ._convocation_extraction import Convocation
from ._convocation_motifs import PRIX_NON_LU, PRIX_QUANTIFIE


def enumeration(convocation: Convocation) -> dict[str, object]:
    annonces = {p.reference for p in convocation.points if p.sous_numero}
    lus = {d.reference for d in convocation.devis}
    return {
        "sous_points_annonces": len(annonces),
        "sous_points_lus": len(lus),
        "annonces_non_lus": sorted(annonces - lus),
        "lus_non_annonces": sorted(lus - annonces),
        "controle_effectif": convocation.projets_delimites,
        "complete": annonces == lus,
    }


def sequence(convocation: Convocation) -> dict[str, object]:
    numeros = sorted({p.numero for p in convocation.points if not p.sous_numero})
    if not numeros:
        return {"premier": 0, "dernier": 0, "trous": [], "complete": False}
    trous = [n for n in range(numeros[0], numeros[-1] + 1) if n not in numeros]
    return {
        "premier": numeros[0],
        "dernier": numeros[-1],
        "trous": trous,
        "complete": not trous,
    }


def quantification(convocation: Convocation) -> dict[str, object]:
    total = len(convocation.devis)
    quantifies = [d for d in convocation.devis if d.etat_prix == PRIX_QUANTIFIE]
    non_lus = [d for d in convocation.devis if d.etat_prix == PRIX_NON_LU]
    return {
        "devis_cites": total,
        "quantifies": len(quantifies),
        "non_quantifies": total - len(quantifies) - len(non_lus),
        "non_lus": len(non_lus),
        "references_non_lues": sorted(d.reference for d in non_lus),
        "discordances_intitule_corps": sorted(
            d.reference for d in convocation.devis if d.discordance_intitule_corps
        ),
        "taux_quantification": round(len(quantifies) / total, 3) if total else 0.0,
    }


def affirmations_sans_piece(convocation: Convocation) -> dict[str, object]:
    lus = [d for d in convocation.devis if d.etat_prix != PRIX_NON_LU]
    return {
        "projets_lus": len(lus),
        "avis_cs_affirme": sum(1 for d in lus if d.avis_cs_affirme),
        "analyse_offres_affirmee": sum(1 for d in lus if d.analyse_offres_affirmee),
        "piece_produite": 0,
    }


def references_a_resoudre(convocation: Convocation) -> dict[str, object]:
    contestees: list[str] = []
    ag_visees: set[str] = set()
    for declaration in convocation.declarations:
        if declaration.ag_visee:
            ag_visees.add(declaration.ag_visee)
        contestees.extend(declaration.questions_visees)
    return {
        "ag_visees": sorted(ag_visees),
        "questions_visees": sorted(dict.fromkeys(contestees)),
        "annexes_citees": list(convocation.annexes_citees),
        "totaux_a_verifier": [
            {"annexe": t.annexe, "montant": t.montant, "page": t.page}
            for t in convocation.totaux_annonces
        ],
    }


def controles(convocation: Convocation) -> dict[str, object]:
    resume = {
        "enumeration": enumeration(convocation),
        "sequence": sequence(convocation),
        "quantification": quantification(convocation),
        "affirmations": affirmations_sans_piece(convocation),
        "references": references_a_resoudre(convocation),
    }
    resume["extraction_complete"] = bool(
        resume["enumeration"]["controle_effectif"]
        and resume["enumeration"]["complete"]
        and resume["sequence"]["complete"]
    )
    return resume
