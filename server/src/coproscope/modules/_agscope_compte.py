# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass, field

from ..vault import gouvernance_store as coffre
from . import _convocation_store as magasin_convocations
from ._convocation_motifs import ORIGINE_CORRIGE
from ._pieces_d_assemblee import ROLE_CONVOCATION, ROLE_DE_SEANCE_ANNONCE_PAR_LE_TYPE, ROLE_PROCES_VERBAL
from ._resolutions_motifs import ETAT_PROJETEE

QUANTITE_DU_COMPTE: dict[str, str] = {
    ROLE_CONVOCATION: "points de l'ordre du jour",
    ROLE_PROCES_VERBAL: "résolutions lues",
}

NOM_DU_ROLE: dict[str, str] = {ROLE_CONVOCATION: "une convocation", ROLE_PROCES_VERBAL: "un procès-verbal"}

SOURCE_DU_COMPTE: dict[str, str] = {
    ROLE_CONVOCATION: f"{QUANTITE_DU_COMPTE[ROLE_CONVOCATION]} (étape des convocations)",
    ROLE_PROCES_VERBAL: f"{QUANTITE_DU_COMPTE[ROLE_PROCES_VERBAL]} (étape des résolutions)",
}

ROLE_ANNONCE_PAR_LE_TYPE: dict[str, str] = ROLE_DE_SEANCE_ANNONCE_PAR_LE_TYPE

ETAT_LU = "lu"
ETAT_NON_LU = "non_lu"
ETAT_CONTRADICTOIRE = "contradictoire"

LIBELLE_SANS_COMPTE: dict[str, str] = {ETAT_NON_LU: "non lu", ETAT_CONTRADICTOIRE: "contradictoire"}
SOURCE_SANS_COMPTE: dict[str, str] = {
    ETAT_NON_LU: "aucune étape n'a lu la pièce",
    ETAT_CONTRADICTOIRE: "deux lectures qui se contredisent",
}


@dataclass(frozen=True)
class LecturesDeCompte:

    coffre_declare: bool
    points: dict[str, int] = field(default_factory=dict)
    resolutions: dict[str, int] = field(default_factory=dict)
    contradictoires: frozenset[str] = frozenset()


@dataclass(frozen=True)
class CompteDuDocument:
    etat: str
    valeur: int | None = None
    role: str = ""


def _entier(valeur: object) -> int | None:
    texte = str(valeur or "").strip()
    return int(texte) if texte.isdigit() else None


def _valeur_unique(humaines: set[int], machine: set[int]) -> tuple[int | None, bool]:
    for candidats in (humaines, machine):
        if len(candidats) == 1:
            return next(iter(candidats)), False
        if len(candidats) > 1:
            return None, True
    return None, False


def _points_lus(instance) -> tuple[dict[str, int], set[str]]:
    humaines: dict[str, set[int]] = {}
    machine: dict[str, set[int]] = {}
    for ligne in magasin_convocations.lire(instance, "convocations"):
        doc_id = (ligne.get("doc_id") or "").strip()
        points = _entier(ligne.get("points_ordre_du_jour"))
        if not doc_id or points is None:
            continue
        cible = humaines if (ligne.get("origine") or "") == ORIGINE_CORRIGE else machine
        cible.setdefault(doc_id, set()).add(points)
    retenus: dict[str, int] = {}
    contradictoires: set[str] = set()
    for doc_id in humaines.keys() | machine.keys():
        valeur, contradiction = _valeur_unique(humaines.get(doc_id, set()), machine.get(doc_id, set()))
        if contradiction:
            contradictoires.add(doc_id)
        elif valeur is not None:
            retenus[doc_id] = valeur
    return retenus, contradictoires


def _resolutions_lues(instance) -> dict[str, int]:
    numeros: dict[str, set[tuple[str, str]]] = {}
    for ligne in coffre.lire(instance, table=coffre.TABLE_RESOLUTIONS):
        doc_id = (ligne.get("doc_id") or "").strip()
        if not doc_id or (ligne.get("etat") or "") == ETAT_PROJETEE:
            continue
        numeros.setdefault(doc_id, set()).add(((ligne.get("numero") or "").strip(), (ligne.get("sous_numero") or "").strip()))
    return {doc_id: len(clefs) for doc_id, clefs in numeros.items()}


def lire_les_comptes(instance) -> LecturesDeCompte:
    try:
        coffre.store_path(instance)
    except coffre.GouvernanceStoreIndisponible:
        return LecturesDeCompte(coffre_declare=False)
    points, contradictoires = _points_lus(instance)
    return LecturesDeCompte(
        coffre_declare=True, points=points, resolutions=_resolutions_lues(instance), contradictoires=frozenset(contradictoires)
    )


def compte_du_document(lectures: LecturesDeCompte, doc_id: str) -> CompteDuDocument:
    points, resolutions = lectures.points.get(doc_id), lectures.resolutions.get(doc_id)
    if doc_id in lectures.contradictoires or (points is not None and resolutions is not None):
        return CompteDuDocument(ETAT_CONTRADICTOIRE)
    if points is not None:
        return CompteDuDocument(ETAT_LU, points, ROLE_CONVOCATION)
    if resolutions is not None:
        return CompteDuDocument(ETAT_LU, resolutions, ROLE_PROCES_VERBAL)
    return CompteDuDocument(ETAT_NON_LU)


def role_lu_contredit_par_le_type(doc_type: str, compte: CompteDuDocument) -> bool:
    annonce = ROLE_ANNONCE_PAR_LE_TYPE.get(doc_type, "")
    return bool(compte.role and annonce and annonce != compte.role)
