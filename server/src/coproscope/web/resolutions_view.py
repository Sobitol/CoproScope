from __future__ import annotations

from typing import Any

from ..core.common import InstanceConfig
from ..vault.gouvernance_store import GouvernanceStoreIndisponible, lire, store_path
from ._resolutions_assemblees import (
    attestations_depuis,
    elire,
    formes_par_document,
    motif_ecart,
    regrouper,
)

REGISTRE_ABSENT = "registre_absent"
REGISTRE_VIDE = "registre_vide"
PRET = "pret"

RESULTATS_A_RELIRE = {
    "VOTE_SANS_FORMULE",
    "SANS_ISSUE_TRACEE",
    "ISSUE_NON_RECONNUE",
    "ISSUE_ENONCEE_NON_LUE",
}

LIBELLES_RESULTAT = {
    "ADOPTEE": "Adoptée",
    "REJETEE": "Rejetée",
    "PAS_DE_VOTE": "Pas de vote",
    "VOTE_SANS_FORMULE": "Votée sans adoption énoncée",
    "SANS_ISSUE_TRACEE": "Le procès-verbal ne conclut pas",
    "ISSUE_NON_RECONNUE": "Conclusion écrite en mots inconnus, à relire",
    "ISSUE_ENONCEE_NON_LUE": "Conclusion écrite, non lue par le logiciel, à relire",
    "SANS_OBJET": "Sans objet",
    "REPORTEE": "Reportée",
    "PROJET": "Projet, non voté",
}

LIBELLES_QUALIFICATION = {
    "SEUIL_CONSULTATION_CS": "Seuil de consultation du conseil syndical",
    "SEUIL_MISE_EN_CONCURRENCE": "Seuil de mise en concurrence",
    "MISE_EN_CONCURRENCE_PRODUITE": "Plusieurs devis présentés",
    "DELEGATION_CS": "Délégation au conseil syndical",
    "MANDAT_SYNDIC": "Mandat d'exécution au syndic",
    "APPROBATION_COMPTES": "Approbation des comptes",
    "BUDGET_PREVISIONNEL": "Budget prévisionnel",
    "FONDS_TRAVAUX": "Fonds de travaux",
}


def _etat_vide(etat: str, message: str, action: str) -> dict[str, Any]:
    return {
        "disponible": False,
        "etat": etat,
        "message": message,
        "action": action,
        "assemblees": [],
        "total": 0,
    }


def _ligne(row: dict[str, str]) -> dict[str, Any]:
    resultat = row.get("resultat", "")
    confiance = row.get("confiance", "")
    qualifications = [q for q in (row.get("qualifications") or "").split(";") if q]
    return {
        "numero": row.get("numero", ""),
        "objet": row.get("objet", ""),
        "decision_actee": row.get("decision_actee", ""),
        "majorite": row.get("majorite_appliquee", ""),
        "majorite_annoncee": row.get("majorite_annoncee", ""),
        "passerelle": row.get("passerelle_utilisee") == "oui",
        "resultat": resultat,
        "resultat_libelle": LIBELLES_RESULTAT.get(resultat, resultat or "—"),
        "voix_pour": row.get("voix_pour", ""),
        "voix_contre": row.get("voix_contre", ""),
        "base_voix": row.get("base_voix", ""),
        "etat": row.get("etat", "CONSTATEE"),
        "origine": row.get("origine", "EXTRAIT"),
        "confiance": confiance,
        "numerotation": row.get("numerotation", "lue"),
        "qualifications": [
            LIBELLES_QUALIFICATION.get(q, q) for q in qualifications
        ],
        "duree_mois": row.get("duree_mois", ""),
        "valide_du": row.get("valide_du", ""),
        "valide_au": row.get("valide_au", ""),
        "a_relire": resultat in RESULTATS_A_RELIRE or confiance == "faible",
    }


def build_resolutions_view(instance: InstanceConfig) -> dict[str, Any]:
    try:
        store_path(instance)
    except GouvernanceStoreIndisponible:
        return _etat_vide(
            REGISTRE_ABSENT,
            "Le coffre local n'est pas configuré pour cette copropriété.",
            "Déclarez « settings.vault.local_root » dans instance.yml, "
            "puis redéposez un procès-verbal.",
        )

    rows = lire(instance)
    if not rows:
        return _etat_vide(
            REGISTRE_VIDE,
            "Le registre existe mais ne contient aucune résolution.",
            "Un procès-verbal a peut-être été déposé sans couche texte lisible. "
            "Vérifiez sa qualité d'extraction dans les documents.",
        )

    attestations = attestations_depuis(rows, formes_par_document(instance))
    assemblees = [_assemblee(groupe) for groupe in regrouper(attestations)]
    assemblees.sort(key=lambda ag: (ag["date"] == "", _ordre_inverse(ag["date"])))

    return {
        "disponible": True,
        "etat": PRET,
        "message": "",
        "action": "",
        "assemblees": assemblees,
        "total": sum(ag["total"] for ag in assemblees),
        "total_partage": _conservation(assemblees),
        "lignes_registre": len(rows),
        "versions_ecartees": sum(len(ag["versions_ecartees"]) for ag in assemblees),
    }


def _conservation(assemblees: list[dict[str, Any]]) -> int:
    from ..modules._resolutions_assemblees import NATURE_RESOLUTION
    from ..modules._resolutions_recouvrement import conservation_du_total

    lignes: list[dict[str, Any]] = []
    for rang, assemblee in enumerate(assemblees):
        for ligne in assemblee["resolutions"]:
            lignes.append({
                "nature": NATURE_RESOLUTION,
                "ag_id": "affichee-%d" % rang,
                "numero": ligne.get("numero", ""),
                "sous_numero": ligne.get("sous_numero", ""),
                "objet": ligne.get("objet", ""),
            })
    return conservation_du_total(lignes)["actes_partages"]


def _ordre_inverse(date: str) -> str:
    return "".join(chr(ord("9") - int(car)) if car.isdigit() else car for car in date)


COMPTES = {
    "adoptees": ("ADOPTEE",),
    "rejetees": ("REJETEE",),
    "sans_vote": ("PAS_DE_VOTE", "SANS_OBJET", "REPORTEE"),
}


def _comptages(lignes: list[dict[str, Any]]) -> dict[str, int]:
    comptages = {
        cle: sum(1 for l in lignes if l["resultat"] in valeurs)
        for cle, valeurs in COMPTES.items()
    }
    comptages["hors_comptage"] = len(lignes) - sum(comptages.values())
    return comptages


def _assemblee(groupe: list[Any]) -> dict[str, Any]:
    retenue, ecartees = elire(groupe)
    lignes = [_ligne(row) for row in retenue.lignes]
    comptages = _comptages(lignes)
    date = retenue.date or next((a.date for a in ecartees if a.date), "")
    taille_serie = len({num for attestation in groupe for num in attestation.numeros})

    return {
        "date": date,
        "titre": f"Assemblee du {date}" if date else "Assemblee dont la date n'a pas ete lue",
        "date_lue": bool(date),
        "total": len(lignes),
        **comptages,
        "a_relire": sum(1 for l in lignes if l["a_relire"]),
        "passerelles": sum(1 for l in lignes if l["passerelle"]),
        "numerotation": lignes[0]["numerotation"] if lignes else "lue",
        "resolutions": lignes,
        "versions_ecartees": [
            motif_ecart(
                ecartee,
                retenue,
                taille_serie=taille_serie,
                comptages_retenue=comptages,
                comptages_ecartee=_comptages([_ligne(row) for row in ecartee.lignes]),
            )
            for ecartee in ecartees
        ],
    }
