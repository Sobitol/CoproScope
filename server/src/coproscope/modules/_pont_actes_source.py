from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..vault import gouvernance_store
from ._actes_schema import montant_texte
from ._montants import MontantIllisible
from ._actes_vocabulaire import (
    ETAT_CONSTATEE,
    ETAT_PROJETEE,
    MAJORITE_NON_ENONCEE,
    PORTEE_ORDINAIRE,
    RESULTAT_ADOPTEE,
    RESULTAT_ISSUE_NON_LUE,
    RESULTAT_PAS_DE_VOTE,
    RESULTAT_REJETEE,
    RESULTAT_SANS_ISSUE,
    RESULTAT_VOTE_SANS_FORMULE,
)
from ._resolutions_calibrage import _marqueurs
from ._resolutions_qualification import portee_resolution
from .lisibilite import texte_utile


ISSUES: dict[str, str] = {
    "ADOPTEE": RESULTAT_ADOPTEE,
    "REJETEE": RESULTAT_REJETEE,
    "PAS_DE_VOTE": RESULTAT_PAS_DE_VOTE,
    "SANS_OBJET": RESULTAT_PAS_DE_VOTE,
    "REPORTEE": RESULTAT_PAS_DE_VOTE,
    "VOTE_SANS_FORMULE": RESULTAT_VOTE_SANS_FORMULE,
    "SANS_ISSUE_TRACEE": RESULTAT_SANS_ISSUE,
    "PROJET": RESULTAT_SANS_ISSUE,
    "ISSUE_NON_RECONNUE": RESULTAT_ISSUE_NON_LUE,
    "ISSUE_ENONCEE_NON_LUE": RESULTAT_ISSUE_NON_LUE,
}


def issue_acte(brute: str) -> str:
    if not brute:
        return RESULTAT_SANS_ISSUE
    return ISSUES.get(brute, RESULTAT_ISSUE_NON_LUE)


_ANNEE_ISO = re.compile(r"^(\d{4})-\d{2}-\d{2}")

_EXERCICE_VISE = re.compile(
    r"(?i)exercice\s+(?:comptable\s+)?(?:\d{4}\s*/\s*)?(\d{4})"
)

_PERIODE_VISEE = re.compile(r"du\s+\d{2}/\d{2}/(\d{4})\s+au\s+\d{2}/\d{2}/(\d{4})")


def _lu(valeur: object) -> tuple[str, bool]:
    try:
        return montant_texte(valeur), False
    except MontantIllisible:
        return "", True


def exercice_de(date_iso: str) -> str:
    trouve = _ANNEE_ISO.match((date_iso or "").strip())
    return trouve.group(1) if trouve else ""


def exercice_vise(segment: str) -> str:
    periode = _PERIODE_VISEE.search(segment or "")
    if periode:
        return periode.group(2)
    trouve = _EXERCICE_VISE.search(segment or "")
    return trouve.group(1) if trouve else ""


def majorite_lue(valeur: str) -> str:
    return (valeur or "").strip() or MAJORITE_NON_ENONCEE


@dataclass
class Candidat:

    ligne: dict[str, str]
    source: str
    date_ag: str = ""
    segment: str = ""
    portee: str = PORTEE_ORDINAIRE
    portee_indices: list[str] = field(default_factory=list)


def _texte_du_document(instance: Any, ligne_doc: dict[str, str]) -> str:
    chemin_relatif = ligne_doc.get("text_path")
    if not chemin_relatif:
        return ""
    chemin = instance.root("workspace") / chemin_relatif
    if not chemin.exists():
        return ""
    return texte_utile(chemin.read_text(encoding="utf-8", errors="ignore"))


def segments_par_position(texte: str) -> dict[str, str]:
    marques = _marqueurs(texte)
    segments: dict[str, str] = {}
    for index, (_, debut) in enumerate(marques):
        fin = marques[index + 1][1] if index + 1 < len(marques) else len(texte)
        segments[str(index + 1)] = texte[debut:fin]
    return segments


CHAMPS_DECISIFS = ("text_path", "suspected_date")


def registre_documents(instance: Any) -> tuple[dict[str, dict[str, str]], list[str]]:
    from ..core.common import read_csv

    try:
        _, docs = read_csv(instance.register("documents"))
    except (KeyError, FileNotFoundError):
        return {}, []
    par_id: dict[str, list[dict[str, str]]] = {}
    for doc in docs:
        doc_id = doc.get("doc_id", "")
        if doc_id:
            par_id.setdefault(doc_id, []).append(doc)

    retenus: dict[str, dict[str, str]] = {}
    ambigus: list[str] = []
    for doc_id, lignes in par_id.items():
        retenus[doc_id] = next(
            (d for d in lignes if (d.get("text_path") or "").strip()), lignes[0]
        )
        if len(lignes) > 1 and any(
            len({(d.get(champ) or "").strip() for d in lignes}) > 1
            for champ in CHAMPS_DECISIFS
        ):
            ambigus.append(doc_id)
    return retenus, sorted(ambigus)


def _documents_par_id(instance: Any) -> dict[str, dict[str, str]]:
    return registre_documents(instance)[0]


def _date_ag(ligne: dict[str, str], doc: dict[str, str] | None) -> str:
    ag_id = (ligne.get("ag_id") or "").strip()
    if _ANNEE_ISO.match(ag_id[3:]) and ag_id.startswith("AG-"):
        return ag_id[3:13]
    if doc:
        return (doc.get("suspected_date") or "")[:10]
    return ""


def candidats_resolutions(instance: Any) -> list[Candidat]:
    lignes = gouvernance_store.lire(
        instance,
        table=gouvernance_store.TABLE_RESOLUTIONS,
        ordre="ag_id, doc_id, CAST(position AS INTEGER)",
    )
    if not lignes:
        return []
    documents = _documents_par_id(instance)
    segments_du_doc: dict[str, dict[str, str]] = {}
    candidats: list[Candidat] = []
    for ligne in lignes:
        doc_id = ligne.get("doc_id", "")
        if doc_id not in segments_du_doc:
            texte = _texte_du_document(instance, documents.get(doc_id, {}))
            segments_du_doc[doc_id] = segments_par_position(texte) if texte else {}
        segment = segments_du_doc[doc_id].get(ligne.get("position", ""), "")
        date_ag = _date_ag(ligne, documents.get(doc_id))
        portee, indices = (
            portee_resolution(segment, date_ag)
            if segment
            else (
                PORTEE_ORDINAIRE,
                [
                    "le corps de la resolution n'a pas pu etre relu: aucun type "
                    "n'est reconnu, et tous les controles restent appliques"
                ],
            )
        )
        candidats.append(
            Candidat(
                ligne=ligne,
                source="RESOLUTION",
                date_ag=date_ag,
                segment=segment,
                portee=portee,
                portee_indices=list(indices),
            )
        )
    return candidats


def enonce_du_devis(ligne: dict[str, str]) -> str:
    morceaux = [
        ligne.get("objet", ""),
        ligne.get("entreprise", ""),
        f"{ligne.get('montant_ttc', '')} EUR" if ligne.get("montant_ttc") else "",
        ligne.get("cle_repartition", ""),
    ]
    return " ".join(m for m in morceaux if m)


def candidats_devis(instance: Any) -> list[Candidat]:
    lignes = gouvernance_store.lire(
        instance,
        table="devis_cites",
        ordre="convocation_id, CAST(numero AS INTEGER), CAST(sous_numero AS INTEGER)",
    )
    if not lignes:
        return []
    candidats: list[Candidat] = []
    for ligne in lignes:
        date_ag = (ligne.get("ag_date", "") or "")[:10]
        if not _ANNEE_ISO.match(date_ag):
            date_ag = ""
        enonce = enonce_du_devis(ligne)
        portee, indices = portee_resolution(enonce, date_ag)
        candidats.append(
            Candidat(
                ligne=ligne,
                source="DEVIS_CITE",
                date_ag=date_ag,
                segment=enonce,
                portee=portee,
                portee_indices=list(indices),
            )
        )
    return candidats


def etat_du_candidat(candidat: Candidat) -> str:
    if candidat.source == "DEVIS_CITE":
        return ETAT_PROJETEE
    etat = (candidat.ligne.get("etat") or "").strip()
    return ETAT_PROJETEE if etat == ETAT_PROJETEE else ETAT_CONSTATEE
