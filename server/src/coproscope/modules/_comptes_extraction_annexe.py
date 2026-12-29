from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal

from ._comptes_extraction_lexique import detecter_separateur_decimal, lire_montant
from ._comptes_extraction_roles import entetes_de_colonnes, roles_des_entetes
from ._comptes_extraction_modele import (
    SEPARATEUR_INDECIDABLE,
    STRUCTURE_DE_COLONNES_INCONNUE,
    TOTAL_AMBIGU,
    TOTAL_INTROUVABLE,
    AnnexeComptable,
    ColonneAnnexe,
    ConstatExtraction,
    ProfilTableau,
)

_NUMERO = re.compile(r"ANNEXE\s*N\s*[°ºo]?\s*(\d)", re.IGNORECASE)
_PERIODE = re.compile(r"du\s+(\d{2}/\d{2}/\d{4})\s+au\s+(\d{2}/\d{2}/\d{4})", re.IGNORECASE)
_AU = re.compile(r"\bau\s+(\d{2}/\d{2}/\d{4})", re.IGNORECASE)
_EXERCICE_NU = re.compile(r"^(19|20)\d{2}$")

_SANS_BLANC = re.compile(r"\s+")
_FAMILLES_DE_TOTAL = (
    ("TOTALCHARGESNETTES",),
    ("TOTALDESCHARGES",),
    ("TOTALI",),
    ("TOTALCHARGES",),
)
_TOTAUX = tuple(intitule for famille in _FAMILLES_DE_TOTAL for intitule in famille)

_USAGES = {
    "POURAPPROBATIONDESCOMPTES": "approbation des comptes",
    "POURLEVOTEDUBUDGET": "vote du budget",
    "POURLEVOTEDUBUDGETPREVISIONNEL": "vote du budget",
}


def _compacte(brut: str) -> str:
    return _SANS_BLANC.sub("", brut).upper()


def lire_annexe(texte: str) -> AnnexeComptable:
    lignes = texte.splitlines()
    separateur = detecter_separateur_decimal(lignes)
    if separateur is None:
        return AnnexeComptable(
            constats=(
                ConstatExtraction(
                    code=SEPARATEUR_INDECIDABLE,
                    message=(
                        "Le separateur decimal de l'annexe n'a pas pu etre etabli. "
                        "Aucun total n'est lu."
                    ),
                ),
            )
        )

    numero = ""
    intitule = ""
    debut = ""
    fin = ""
    exercices: list[str] = []
    usages: list[str] = []
    for brut in lignes:
        nu = brut.strip()
        if not numero:
            trouve = _NUMERO.search(nu)
            if trouve is not None:
                numero = trouve.group(1)
        if not debut:
            periode = _PERIODE.search(nu)
            if periode is not None:
                debut, fin = periode.group(1), periode.group(2)
                if not intitule:
                    intitule = _PERIODE.sub("", nu).strip(" ()")
            elif not fin:
                arrete = _AU.search(nu)
                if arrete is not None and "/" in arrete.group(1):
                    fin = arrete.group(1)
                    if not intitule:
                        intitule = _AU.sub("", nu).strip(" ()")
        usage = _USAGES.get(_compacte(nu))
        if usage is not None and usage not in usages:
            usages.append(usage)

    exercices = _exercices_compares(lignes)
    totaux, constats = _ligne_de_total(lignes, separateur, len(exercices))
    entetes = entetes_de_colonnes(lignes)
    roles = roles_des_entetes(entetes) if len(entetes) == len(exercices) else []
    colonnes = tuple(
        ColonneAnnexe(
            exercice=exercice,
            intitule=entetes[index] if len(entetes) == len(exercices) else "",
            usage=_usage_de(index, usages, len(exercices)),
            role=roles[index] if roles else None,
        )
        for index, exercice in enumerate(exercices)
    )
    total, constat_structure = _total_elu(totaux, len(colonnes))
    constats = list(constats) + constat_structure
    return AnnexeComptable(
        numero=numero,
        exercice_debut=debut,
        exercice_fin=fin,
        intitule=re.sub(r"\s+", " ", intitule).strip(),
        colonnes=colonnes,
        total_charges=total,
        total_charges_par_colonne=tuple(totaux),
        profil=ProfilTableau(separateur_decimal=separateur),
        constats=tuple(constats),
    )


def _total_elu(totaux: list[Decimal], nombre_de_colonnes: int):
    if not totaux:
        return None, []
    if nombre_de_colonnes and len(totaux) == nombre_de_colonnes:
        return totaux[-1], []
    return None, [
        ConstatExtraction(
            code=STRUCTURE_DE_COLONNES_INCONNUE,
            message=(
                "La ligne de total porte %d nombre(s) et l'entete annonce %d "
                "colonne(s). Aucun total n'est elu: designer une colonne par sa "
                "position dans une liste dont la structure n'est pas etablie "
                "rendrait un chiffre d'apparence normale."
                % (len(totaux), nombre_de_colonnes)
            ),
        )
    ]


def _exercices_compares(lignes: list[str]) -> list[str]:
    suites: list[list[str]] = []
    courante: list[str] = []
    for brut in lignes:
        nu = brut.strip()
        if _EXERCICE_NU.match(nu):
            courante.append(nu)
            continue
        if len(courante) >= 2:
            suites.append(courante)
        courante = []
    if len(courante) >= 2:
        suites.append(courante)
    if not suites:
        return []
    longueurs = Counter(len(suite) for suite in suites)
    retenue = longueurs.most_common(1)[0][0]
    for suite in suites:
        if len(suite) == retenue:
            return suite
    return []


def _usage_de(index: int, usages: list[str], nombre: int) -> str:
    if len(usages) != nombre:
        return ""
    return usages[index]


def _ligne_de_total(
    lignes: list[str],
    separateur: str,
    nombre_de_colonnes: int,
) -> tuple[list[Decimal], list[ConstatExtraction]]:
    for famille in _FAMILLES_DE_TOTAL:
        retenus, constats = _total_de_famille(lignes, separateur, nombre_de_colonnes, famille)
        if retenus or constats:
            return retenus, constats
    return [], []


def _total_de_famille(
    lignes: list[str],
    separateur: str,
    nombre_de_colonnes: int,
    famille: tuple[str, ...],
) -> tuple[list[Decimal], list[ConstatExtraction]]:
    for index in range(len(lignes) - 1, -1, -1):
        if _compacte(lignes[index]) not in famille:
            continue
        avant = _nombres_contigus(lignes, index - 1, -1, separateur)
        apres = _nombres_contigus(lignes, index + 1, 1, separateur)
        if nombre_de_colonnes > 0:
            avant_possible = avant[-nombre_de_colonnes:] if len(avant) >= nombre_de_colonnes else []
            apres_possible = apres[:nombre_de_colonnes] if len(apres) >= nombre_de_colonnes else []
            if avant_possible and apres_possible:
                return apres_possible, [
                    ConstatExtraction(
                        code=TOTAL_AMBIGU,
                        message=(
                            "Les deux cotes de l'intitule de total portent autant "
                            "de nombres que l'entete annonce de colonnes. Le cote "
                            "qui suit l'intitule est retenu."
                        ),
                    )
                ]
            if avant_possible or apres_possible:
                return avant_possible or apres_possible, []
        retenus = apres or avant
        if retenus:
            return retenus, []
        return [], [
            ConstatExtraction(
                code=TOTAL_INTROUVABLE,
                message=(
                    "Un intitule de total a ete trouve, mais aucun nombre ne le "
                    "borde. Le total n'est pas lu."
                ),
            )
        ]
    return [], []


def _nombres_contigus(
    lignes: list[str],
    depart: int,
    pas: int,
    separateur: str,
) -> list[Decimal]:
    trouves: list[Decimal] = []
    index = depart
    while 0 <= index < len(lignes):
        valeur = lire_montant(lignes[index].strip(), separateur)
        if valeur is None:
            break
        trouves.append(valeur)
        index += pas
    return list(reversed(trouves)) if pas < 0 else trouves


__all__ = ["lire_annexe"]
