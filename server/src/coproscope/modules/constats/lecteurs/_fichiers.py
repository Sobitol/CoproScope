from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from ....core.common import read_csv
from ..forme import (
    A_REGARDER, PAS_ENCORE_LUE, Appui, Constat, Entree, Fondement, Occurrence, Phrase, Sujet,
)
from ..matiere import Besoin, inapplicable, juger

_ANNEE = re.compile(r"\d{4}")


FACTURES = "factures"


def factures_lues(instance: Any) -> Besoin:
    def lu(exercice: str | None) -> bool:
        lignes = fichiers_d_exercice(instance, exercice, "invoice_evidence")
        return any(lignes.values())

    return Besoin(FACTURES, lu)


class FichierVide(ValueError):
    pass


def lire_lignes(chemin: Any) -> list[dict[str, str]]:
    if chemin.stat().st_size == 0:
        raise FichierVide("fichier de zéro octet")
    return read_csv(chemin)[1]


def fichiers_d_exercice(instance: Any, exercice: str | None, prefixe: str) -> dict[str, list[dict[str, str]] | None]:
    racine = instance.artifact("accounting_dir")
    if exercice:
        annees = [exercice]
    else:
        annees = sorted(d.name for d in racine.iterdir() if d.is_dir() and _ANNEE.fullmatch(d.name)) \
            if racine.is_dir() else []
    rendu: dict[str, list[dict[str, str]] | None] = {}
    for annee in annees:
        chemin = racine / annee / f"{prefixe}_{annee}.csv"
        rendu[annee] = lire_lignes(chemin) if chemin.is_file() else None
    return rendu


def tous_les_fichiers(instance: Any, exercice: str | None, prefixe: str) -> dict[str, list[dict[str, str]] | None]:
    fichiers = fichiers_d_exercice(instance, None, prefixe)
    if exercice and fichiers:
        fichiers.setdefault(exercice, None)
    return fichiers


def montant(texte: str) -> Decimal | None:
    try:
        valeur = Decimal(str(texte).replace(" ", "").replace(",", "."))
    except InvalidOperation:
        return None
    return valeur if valeur.is_finite() else None


def _grouper(fichiers: dict[str, list[dict[str, str]] | None], colonne_du_code: str) -> dict[Sujet, dict[str, dict]]:
    groupes: dict[Sujet, dict[str, dict]] = {}
    for annee, lignes in fichiers.items():
        for ligne in lignes or ():
            piece = (ligne.get("doc_id") or "").strip()
            sujet = Sujet("piece", piece) if piece else Sujet("controle", annee)
            codes = groupes.setdefault(sujet, {})
            vu = codes.setdefault(ligne[colonne_du_code], {"exercices": set(), "montants": [], "gravites": set(), "actions": set()})
            vu["exercices"].add(annee)
            vu["gravites"].add(ligne.get("severity") or "")
            vu["actions"].add(ligne.get("action") or "")
            if (lu := montant(ligne.get("ttc") or "")) is not None:
                vu["montants"].append(lu)
    return groupes


def _la_plus_grave(gravites: set[str]) -> str:
    return min(gravites - {""}, default="")


def _constat_d_un_sujet(
    controle: str, sujet: Sujet, codes: dict[str, dict], modele: str, fondement_de: Callable[[str], Fondement],
) -> Constat:
    occurrences = [
        Occurrence(
            Phrase.de(modele, code=code, gravite=_la_plus_grave(vu["gravites"]), action=min(vu["actions"] - {""}, default="")),
            (), max(vu["montants"]) if vu["montants"] else None)
        for code, vu in codes.items()
    ]
    seule = occurrences[0] if len(occurrences) == 1 else None
    montants = [o.montant_en_jeu for o in occurrences if o.montant_en_jeu is not None]
    return Constat(
        controle, sujet, A_REGARDER,
        seule.phrase if seule else Phrase.de("constats.plusieurs_lignes", nombre=len(occurrences)),
        tuple(fondement_de(code) for code in codes),
        exercices=tuple(a for vu in codes.values() for a in vu["exercices"]),
        appuis=(Appui(sujet.identifiant),) if sujet.genre == "piece" else (),
        montant_en_jeu=max(montants) if montants else None,
        occurrences=() if seule else tuple(occurrences),
    )


def constats_des_fichiers(
    controle: str,
    entree: str,
    fichiers: dict[str, list[dict[str, str]] | None],
    exercice: str | None,
    colonne_du_code: str,
    modele: str,
    fondement_de: Callable[[str], Fondement],
    fondements_declares: tuple[Fondement, ...],
    pour_rien: tuple[Besoin, ...] = (),
) -> list[Constat]:
    manquant = (Entree(entree, PAS_ENCORE_LUE),)
    if not fichiers:
        return [inapplicable(controle, fondements_declares, exercice, manquant)]
    constats: list[Constat] = []
    for annee, lignes in fichiers.items():
        if lignes is None:
            constats.append(inapplicable(controle, fondements_declares, annee, manquant))
        elif not lignes:
            constats += juger(controle, fondements_declares, annee, list, pour_rien=pour_rien)
    groupes = _grouper(fichiers, colonne_du_code)
    return constats + [_constat_d_un_sujet(controle, s, codes, modele, fondement_de) for s, codes in groupes.items()]
