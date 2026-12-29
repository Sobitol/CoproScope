from __future__ import annotations

from typing import Any

from ... import docuscope
from ....core.common import read_csv
from ..forme import (
    A_REGARDER, REGLE_DU_PRODUIT, Appui, Constat, Fondement, Occurrence, Phrase, Sujet,
)
from ..matiere import Besoin, juger
from ..registre import Controle
from ._fichiers import lire_lignes

CLE, MATRICE, REFERENTIEL = "completude.pieces_attendues", "completude", "referentiel"
FICHIER = "matrice_completude_documentaire.csv"
FONDEMENTS = (Fondement(REGLE_DU_PRODUIT),)
A_LIRE = ("PENDING", "OCR_REQUIRED", "EXTRACTION_ERROR", "SOURCE_MISSING", "UNSUPPORTED")


def _identifiants_declares(instance: Any) -> dict[tuple[str, str], str]:
    declares = {}
    for exigence in docuscope._load_proofs(instance)[0]:
        identifiant = docuscope._proof_value(exigence, "proof_id")
        if identifiant:
            libelle = docuscope._proof_value(exigence, "expected_label") or identifiant
            declares[(libelle, docuscope._proof_value(exigence, "document_type"))] = identifiant
    return declares


def _reserves(instance: Any) -> tuple[Phrase, ...]:
    registre = instance.register("documents")
    pieces = read_csv(registre)[1] if registre.is_file() else []
    reserves = []
    if any((p.get("status_ocr") or "").upper() in A_LIRE for p in pieces):
        reserves.append(Phrase.de("completude.pieces_en_attente_de_lecture"))
    if any((p.get("document_type") or "A_CLASSER") == "A_CLASSER" for p in pieces):
        reserves.append(Phrase.de("completude.pieces_en_attente_de_classement"))
    return tuple(reserves)


def _constats_ouverts(instance: Any, lignes: list[dict[str, str]]) -> list[Constat]:
    ouvertes = [ligne for ligne in lignes if ligne.get("status") != "PRESENT"]
    if not ouvertes:
        return []
    declares, reserves = _identifiants_declares(instance), _reserves(instance)
    groupes: dict[str, list[dict[str, str]]] = {}
    for ligne in ouvertes:
        libelle, genre = ligne.get("expected_label") or "", ligne.get("document_type") or ""
        groupes.setdefault(declares.get((libelle, genre)) or genre or libelle, []).append(ligne)
    return [_constat_d_une_exigence(identifiant, du_sujet, reserves) for identifiant, du_sujet in groupes.items()]


def _constat_d_une_exigence(identifiant: str, du_sujet: list[dict[str, str]], reserves: tuple[Phrase, ...]) -> Constat:
    occurrences = [
        Occurrence(
            Phrase.de("completude.piece", statut=ligne.get("status") or "", libelle=ligne.get("expected_label") or "",
                      gravite=ligne.get("criticality") or "", action=ligne.get("action") or ""),
            tuple(Appui(p.strip()) for p in (ligne.get("matched_doc_ids") or "").split(";") if p.strip()))
        for ligne in du_sujet
    ]
    seule = occurrences[0] if len(occurrences) == 1 else None
    return Constat(
        CLE, Sujet("piece_attendue", identifiant), A_REGARDER,
        seule.phrase if seule else Phrase.de("constats.plusieurs_lignes", nombre=len(occurrences)),
        FONDEMENTS, appuis=seule.appuis if seule else (), ne_prouve_pas=reserves,
        occurrences=() if seule else tuple(occurrences),
    )


def _lire(instance: Any, exercice: str | None) -> list[Constat]:
    chemin = instance.artifact("reports_dir") / FICHIER
    lignes = lire_lignes(chemin) if chemin.is_file() else []
    besoins = (
        Besoin(MATRICE, lambda _: chemin.is_file()),
        Besoin(REFERENTIEL, lambda _: bool(lignes) or not chemin.is_file()),
    )
    return juger(CLE, FONDEMENTS, None, lambda: _constats_ouverts(instance, lignes), besoins,
                 reserves=_reserves(instance))


CONTROLES = (Controle(CLE, "D", ("piece_attendue",), (MATRICE, REFERENTIEL), FONDEMENTS, _lire),)
