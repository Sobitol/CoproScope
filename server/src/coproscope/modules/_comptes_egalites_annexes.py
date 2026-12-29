# -*- coding: utf-8 -*-

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ._budget_previsionnel_sources import source

CONFORME = "CONFORME"
ECART = "ECART"
INDETERMINE = "INDETERMINE"

APPROBATION_DES_COMPTES = "APPROBATION_DES_COMPTES"
VOTE_DU_BUDGET = "VOTE_DU_BUDGET"

BLOC_COURANTES = "OPERATIONS_COURANTES"
BLOC_TRAVAUX_EXCEPTIONNELLES = "TRAVAUX_14_2_ET_EXCEPTIONNELLES"

TOLERANCE = Decimal("0.01")


@dataclass(frozen=True)
class Egalite:

    controle: str
    etat: str
    moment: str
    motif: str
    attendu: Decimal | None = None
    constate: Decimal | None = None
    source_cle: str = "d05.10"

    def citation(self) -> str:
        return source(self.source_cle).citation()

    def conclut(self) -> bool:
        return self.etat == CONFORME


def _compare(controle: str, moment: str, gauche: Decimal | None,
             droite: Decimal | None, manquant: str,
             source_cle: str = "d05.10") -> Egalite:
    if gauche is None or droite is None:
        return Egalite(controle, INDETERMINE, moment, manquant,
                       source_cle=source_cle)
    ecart = abs(gauche - droite)
    if ecart <= TOLERANCE:
        return Egalite(controle, CONFORME, moment,
                       "les deux totaux coincident", droite, gauche,
                       source_cle)
    return Egalite(
        controle, ECART, moment,
        "les deux presentations du meme total different de %s" % ecart,
        droite, gauche, source_cle)


def egalite_courantes(total_annexe3: Decimal | None,
                      total_annexe2_bloc: Decimal | None,
                      bloc_annexe2: str,
                      moment: str) -> Egalite:
    controle = ("CTRL-A10-1" if moment == APPROBATION_DES_COMPTES
                else "CTRL-A10-3")
    if bloc_annexe2 != BLOC_COURANTES:
        return Egalite(
            controle, INDETERMINE, moment,
            "le total d'annexe 2 fourni n'est pas designe comme le bloc des "
            "operations courantes: l'annexe 2 en porte deux, et le texte ne "
            "dit pas lequel il vise - comparer au hasard produirait un ecart "
            "faux")
    return _compare(controle, moment, total_annexe3, total_annexe2_bloc,
                    "un des deux totaux d'operations courantes n'a pas ete lu")


def egalite_travaux_et_exceptionnelles(
        total_annexe4: Decimal | None,
        total_annexe2_bloc: Decimal | None,
        bloc_annexe2: str) -> Egalite:
    if bloc_annexe2 != BLOC_TRAVAUX_EXCEPTIONNELLES:
        return Egalite(
            "CTRL-A10-2", INDETERMINE, APPROBATION_DES_COMPTES,
            "le total d'annexe 2 fourni n'est pas designe comme le bloc des "
            "travaux de l'article 14-2 et operations exceptionnelles")
    return _compare(
        "CTRL-A10-2", APPROBATION_DES_COMPTES, total_annexe4,
        total_annexe2_bloc,
        "un des deux totaux de travaux et operations exceptionnelles n'a pas "
        "ete lu")


def egalite_solde_en_attente(total_colonne_e_annexe5: Decimal | None,
                             solde_compte_12_annexe1: Decimal | None) -> Egalite:
    return _compare(
        "CTRL-A5-1", APPROBATION_DES_COMPTES, total_colonne_e_annexe5,
        solde_compte_12_annexe1,
        "le solde en attente sur travaux n'a pas ete lu dans l'une des deux "
        "annexes",
        source_cle="d05.annexe2")


def toutes_les_egalites(
        *,
        total_annexe3_courantes: Decimal | None = None,
        total_annexe2_courantes: Decimal | None = None,
        total_annexe4_travaux: Decimal | None = None,
        total_annexe2_travaux: Decimal | None = None,
        total_colonne_e_annexe5: Decimal | None = None,
        solde_compte_12_annexe1: Decimal | None = None,
        moment: str = APPROBATION_DES_COMPTES) -> tuple[Egalite, ...]:
    courantes = egalite_courantes(
        total_annexe3_courantes, total_annexe2_courantes, BLOC_COURANTES,
        moment)
    if moment == VOTE_DU_BUDGET:
        return (courantes,)
    return (
        courantes,
        egalite_travaux_et_exceptionnelles(
            total_annexe4_travaux, total_annexe2_travaux,
            BLOC_TRAVAUX_EXCEPTIONNELLES),
        egalite_solde_en_attente(
            total_colonne_e_annexe5, solde_compte_12_annexe1),
    )


def la_plus_prudente(*egalites: Egalite) -> str:
    etats = {egalite.etat for egalite in egalites}
    if not etats:
        return INDETERMINE
    for pire in (ECART, INDETERMINE, CONFORME):
        if pire in etats:
            return pire
    return INDETERMINE
