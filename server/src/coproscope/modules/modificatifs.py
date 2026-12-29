from __future__ import annotations

from typing import Any, Iterable, Mapping, Sequence

from ..vault import gouvernance_store
from . import _actes_store as store
from ._actes_schema import TABLE_LIENS, lien_id
from ._actes_vocabulaire import (
    FORCE_PIECE,
    KIND_DOCUMENT,
    ORIGINE_EXTRAIT,
    PROV_CALCUL,
    REL_MODIFIE,
    RELATIONS_DES_MODIFICATIFS,
)
from ._pont_actes_source import registre_documents
from .docuscope import (
    TYPE_MODIFICATIF,
    LectureModificatif,
    lire_un_modificatif,
    taxonomie_de,
    texte_extrait_de,
    types_des_actes_modifiables,
)

__all__ = ["concerne_les_modificatifs", "lier_les_modificatifs", "liens_du_modificatif"]

CAUSE_SANS_CANDIDAT = "sans_candidat"
CAUSE_PLUSIEURS = "plusieurs_candidats"
CAUSE_ACTE_NON_DESIGNE = "acte_non_designe"

NOMMEES_AU_PLUS = 50


def liens_du_modificatif(
    modificatif: Mapping[str, str],
    lecture: LectureModificatif,
    candidats: Mapping[str, Sequence[Mapping[str, str]]],
) -> list[dict[str, str]]:
    doc_id = modificatif.get("doc_id", "")
    dates = dict(lecture.dates)
    lignes: list[dict[str, str]] = []
    for acte in lecture.actes:
        trouves = candidats.get(acte, ())
        if len(trouves) != 1:
            continue
        cible = trouves[0]
        cible_id = cible.get("doc_id", "")
        doutes: list[str] = []
        lues = dates.get(acte, ())
        porte = (cible.get("suspected_date") or "").strip()
        if lues and porte not in lues:
            doutes.append(
                f"le modificatif date l'acte vise ({', '.join(lues)}); le document "
                f"candidat porte {porte or 'aucune date'}: designation non confirmee"
            )
        if acte in lecture.implicites:
            doutes.append(
                "acte vise deduit d'un element nomme dans le titre (un lot, une "
                "limite), non de son nom"
            )
        lignes.append({
            "lien_id": lien_id(KIND_DOCUMENT, doc_id, REL_MODIFIE, KIND_DOCUMENT, cible_id, PROV_CALCUL),
            "source_kind": KIND_DOCUMENT,
            "source_id": doc_id,
            "relation": REL_MODIFIE,
            "target_kind": KIND_DOCUMENT,
            "target_id": cible_id,
            "provenance": PROV_CALCUL,
            "force_probatoire": FORCE_PIECE,
            "motif": (
                f"Le modificatif designe l'acte {acte}; un seul document de type "
                f"{cible.get('document_type', '')} au dossier."
            ),
            "doute": " ; ".join(doutes),
            "montant_impute": "",
            "libelle_cible": cible.get("document_type", ""),
            "echeance": "",
            "constate_le": "",
            "auteur": "",
            "page": "",
            "ancre": "",
            "doc_id": doc_id,
            "origine": ORIGINE_EXTRAIT,
        })
    return lignes


def _candidats_par_acte(
    documents: Mapping[str, Mapping[str, str]], types_vises: Mapping[str, str], propre_id: str
) -> dict[str, list[Mapping[str, str]]]:
    return {
        acte: [
            d for i, d in sorted(documents.items())
            if i != propre_id and d.get("document_type") == type_vise
        ]
        for acte, type_vise in types_vises.items()
    }


def lier_les_modificatifs(instance: Any, run: Any = None) -> dict[str, Any]:
    taxonomie = taxonomie_de(instance)
    types_vises = types_des_actes_modifiables(taxonomie)
    documents, ambigus = registre_documents(instance)
    modificatifs = {
        i: d for i, d in documents.items() if d.get("document_type") == TYPE_MODIFICATIF
    }
    anciens = {
        ligne["doc_id"]
        for ligne in gouvernance_store.lire(instance, table=TABLE_LIENS, ordre="lien_id")
        if ligne.get("relation") == REL_MODIFIE
        and ligne.get("origine") == ORIGINE_EXTRAIT
        and ligne.get("doc_id")
    }

    lignes: list[dict[str, str]] = []
    non_etablies: list[dict[str, Any]] = []
    causes = {CAUSE_SANS_CANDIDAT: 0, CAUSE_PLUSIEURS: 0, CAUSE_ACTE_NON_DESIGNE: 0}
    for doc_id, modificatif in sorted(modificatifs.items()):
        lecture = lire_un_modificatif(texte_extrait_de(instance, modificatif), taxonomie)
        candidats = _candidats_par_acte(documents, types_vises, doc_id)
        lignes.extend(liens_du_modificatif(modificatif, lecture, candidats))
        if not lecture.actes:
            causes[CAUSE_ACTE_NON_DESIGNE] += 1
            non_etablies.append({"doc_id": doc_id, "acte": "", "cause": CAUSE_ACTE_NON_DESIGNE, "candidats": 0})
        for acte in lecture.actes:
            nombre = len(candidats.get(acte, ()))
            if nombre == 1:
                continue
            cause = CAUSE_SANS_CANDIDAT if nombre == 0 else CAUSE_PLUSIEURS
            causes[cause] += 1
            non_etablies.append({"doc_id": doc_id, "acte": acte, "cause": cause, "candidats": nombre})

    doc_ids = sorted(set(modificatifs) | anciens)
    bilan: dict[str, Any] = {
        "modificatifs": len(modificatifs),
        "liens_ecrits": len(lignes),
        "liens_avec_doute": sum(1 for ligne in lignes if ligne["doute"]),
        "cibles_non_etablies": sum(causes.values()),
        "cibles_non_etablies_par_cause": causes,
        "non_etablies": non_etablies[:NOMMEES_AU_PLUS],
        "documents_nettoyes": len(anciens - set(modificatifs)),
        "doc_ids_ambigus": ambigus,
        "motifs_alerte": [],
    }
    if not doc_ids:
        return bilan
    if not lignes and not anciens:
        return bilan
    try:
        store.ecrire(instance, TABLE_LIENS, lignes, doc_ids, relations=RELATIONS_DES_MODIFICATIFS)
    except gouvernance_store.GouvernanceStoreIndisponible as exc:
        return {**bilan, "liens_ecrits": 0, "liens_avec_doute": 0, "coffre_non_declare": str(exc)}
    return bilan


def concerne_les_modificatifs(instance: Any, doc_ids: Iterable[str]) -> bool:
    types = {TYPE_MODIFICATIF, *types_des_actes_modifiables(taxonomie_de(instance)).values()}
    voulus = set(doc_ids)
    documents, _ = registre_documents(instance)
    return any(
        i in voulus and d.get("document_type") in types for i, d in documents.items()
    )
