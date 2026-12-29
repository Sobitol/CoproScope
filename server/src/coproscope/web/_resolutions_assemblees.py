from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

FORMES_CONVERTIES = {"md", "markdown", "txt", "html", "htm"}

PIECE_ORIGINE = "origine"
PIECE_CONVERTIE = "convertie"

_DATE_AG_RE = re.compile(r"^AG-(\d{4}-\d{2}-\d{2})$")


def date_de_ag_id(ag_id: str) -> str:
    match = _DATE_AG_RE.match((ag_id or "").strip())
    return match.group(1) if match else ""


def normaliser_objet(objet: str) -> str:
    texte = unicodedata.normalize("NFKD", objet or "")
    texte = "".join(car for car in texte if not unicodedata.combining(car))
    texte = re.sub(r"[^a-z0-9]+", " ", texte.lower()).strip()
    return texte[:80]


@dataclass
class Attestation:

    doc_id: str
    date: str
    forme: str
    objets: dict[int, str]
    lignes: list[dict[str, str]] = field(default_factory=list)

    @property
    def numeros(self) -> set[int]:
        return set(self.objets)


def meme_assemblee(gauche: Attestation, droite: Attestation) -> bool:
    if gauche.date and droite.date:
        return gauche.date == droite.date
    communs = gauche.numeros & droite.numeros
    if not communs:
        return False
    return all(gauche.objets[num] == droite.objets[num] for num in communs)


def regrouper(attestations: list[Attestation]) -> list[list[Attestation]]:
    groupes: list[list[Attestation]] = []
    for attestation in attestations:
        rattaches = [g for g in groupes if any(meme_assemblee(attestation, a) for a in g)]
        fusion = [attestation]
        for groupe in rattaches:
            fusion.extend(groupe)
        groupes = [g for g in groupes if g not in rattaches]
        groupes.append(fusion)
    return groupes


def _a_relire(lignes: Iterable[dict[str, str]]) -> int:
    return sum(
        1
        for ligne in lignes
        if ligne.get("confiance") == "faible"
        or ligne.get("resultat") in ("VOTE_SANS_FORMULE", "SANS_ISSUE_TRACEE")
    )


def elire(groupe: list[Attestation]) -> tuple[Attestation, list[Attestation]]:
    serie = len({num for attestation in groupe for num in attestation.numeros}) or 1

    def rang(attestation: Attestation) -> tuple[float, int, int, str]:
        return (
            -len(attestation.numeros) / serie,
            0 if attestation.forme == PIECE_ORIGINE else 1,
            _a_relire(attestation.lignes),
            attestation.doc_id,
        )

    ordonnees = sorted(groupe, key=rang)
    return ordonnees[0], ordonnees[1:]


def motif_ecart(
    ecartee: Attestation,
    retenue: Attestation,
    *,
    taille_serie: int,
    comptages_retenue: dict[str, int],
    comptages_ecartee: dict[str, int],
) -> str:
    if len(ecartee.numeros) < taille_serie:
        return (
            f"document partiel: {len(ecartee.numeros)} resolutions sur les "
            f"{taille_serie} de la serie"
        )
    if ecartee.forme == PIECE_CONVERTIE and retenue.forme == PIECE_ORIGINE:
        base = "conversion texte du meme proces-verbal"
    else:
        base = "second exemplaire du meme proces-verbal"
    ecarts = [
        f"{cle} {comptages_ecartee[cle]} au lieu de {comptages_retenue[cle]}"
        for cle in ("adoptees", "rejetees", "sans_vote")
        if comptages_ecartee.get(cle) != comptages_retenue.get(cle)
    ]
    if ecarts:
        return f"{base}, en desaccord sur les comptages: {', '.join(ecarts)}"
    return f"{base}, comptages identiques"


def formes_par_document(instance: Any) -> dict[str, str]:
    from ..core.common import read_csv

    try:
        chemin = instance.register("documents")
    except Exception:
        return {}
    try:
        if not chemin or not chemin.exists():
            return {}
        _, lignes = read_csv(chemin)
    except Exception:
        return {}
    formes: dict[str, str] = {}
    for ligne in lignes:
        doc_id = str(ligne.get("doc_id") or "")
        if not doc_id:
            continue
        extension = str(ligne.get("extension") or "").strip().lower().lstrip(".")
        formes[doc_id] = PIECE_CONVERTIE if extension in FORMES_CONVERTIES else PIECE_ORIGINE
    return formes


def attestations_depuis(
    lignes: list[dict[str, str]], formes: dict[str, str]
) -> list[Attestation]:
    par_doc: dict[str, list[dict[str, str]]] = {}
    for ligne in lignes:
        par_doc.setdefault(str(ligne.get("doc_id") or ligne.get("ag_id") or ""), []).append(ligne)

    attestations: list[Attestation] = []
    for doc_id, brutes in par_doc.items():
        ordonnees = sorted(brutes, key=lambda r: int(r.get("position") or 0))
        objets: dict[int, str] = {}
        for ligne in ordonnees:
            try:
                numero = int(ligne.get("numero") or 0)
            except ValueError:
                continue
            objets.setdefault(numero, normaliser_objet(ligne.get("objet", "")))
        dates = {date_de_ag_id(str(l.get("ag_id") or "")) for l in ordonnees}
        dates.discard("")
        attestations.append(
            Attestation(
                doc_id=doc_id,
                date=sorted(dates)[0] if dates else "",
                forme=formes.get(doc_id, PIECE_ORIGINE),
                objets=objets,
                lignes=ordonnees,
            )
        )
    return attestations
