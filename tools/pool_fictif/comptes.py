# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

INTITULES: dict[str, str] = {
    "1031": "Avances de tresorerie",
    "105": "Fonds de travaux",
    "12": "Solde en attente sur travaux et opérations exceptionnelles",
    "40": "Fournisseurs",
    "45": "Collectivite des coproprietaires",
    "51": "Banques",
    "601": "Eau",
    "602": "Electricite",
    "611": "Nettoyage des locaux",
    "614": "Contrats de maintenance",
    "615": "Entretien et petites reparations",
    "616": "Primes d'assurances",
    "621": "Remunerations du syndic sur gestion copropriete",
    "671": "Travaux decides par l'assemblee generale",
    "672": "Travaux urgents",
    "701": "Provisions sur opérations courantes",
    "702": "Provisions sur travaux du I de l'article 14-2 et opérations exceptionnelles",
}


def _somme(colonnes: list[tuple[int | None, ...]], largeur: int) -> tuple[int | None, ...]:
    totaux: list[int | None] = []
    for rang in range(largeur):
        valeurs = [ligne[rang] for ligne in colonnes if ligne[rang] is not None]
        totaux.append(sum(valeurs) if valeurs else None)
    return tuple(totaux)


def _difference(gauche: tuple[int | None, ...], droite: tuple[int | None, ...]) -> tuple[int | None, ...]:
    return tuple(None if a is None and b is None else (a or 0) - (b or 0) for a, b in zip(gauche, droite))


@dataclass(frozen=True)
class Ligne:

    compte: str
    valeurs: tuple[int | None, ...]
    precision: str = ""

    @property
    def intitule(self) -> str:
        return INTITULES[self.compte]

    @property
    def libelle(self) -> str:
        return "%s %s%s" % (self.compte, self.intitule, " - " + self.precision if self.precision else "")


@dataclass(frozen=True)
class Bloc:
    titre: str
    libelle_total: str
    lignes: tuple[Ligne, ...]
    largeur: int

    @property
    def total(self) -> tuple[int | None, ...]:
        return _somme([ligne.valeurs for ligne in self.lignes], self.largeur)

    def ligne(self, compte: str, precision: str = "") -> Ligne:
        for ligne in self.lignes:
            if ligne.compte == compte and ligne.precision == precision:
                return ligne
        raise KeyError("compte %s absent du bloc %s" % (compte, self.titre))


@dataclass(frozen=True)
class Annexe1:

    colonnes: tuple[str, ...]
    tresorerie: Bloc
    provisions_et_avances: Bloc
    creances: Bloc
    dettes: Bloc
    emprunts_restant_du: tuple[int, ...]

    @property
    def total_general_tresorerie_et_creances(self) -> tuple[int | None, ...]:
        return _somme([self.tresorerie.total, self.creances.total], len(self.colonnes))

    @property
    def total_general_provisions_et_dettes(self) -> tuple[int | None, ...]:
        return _somme([self.provisions_et_avances.total, self.dettes.total], len(self.colonnes))


@dataclass(frozen=True)
class Annexe2:

    colonnes: tuple[str, ...]
    charges_courantes: Bloc
    produits_courants: Bloc
    charges_travaux: Bloc
    produits_travaux: Bloc

    @property
    def solde_courantes(self) -> tuple[int | None, ...]:
        return _difference(self.produits_courants.total, self.charges_courantes.total)

    @property
    def solde_travaux(self) -> tuple[int | None, ...]:
        return _difference(self.produits_travaux.total, self.charges_travaux.total)


@dataclass(frozen=True)
class Categorie:

    libelle: str
    comptes: tuple[str, ...]
    charges: tuple[int | None, ...]
    produits_affectes: tuple[int | None, ...]

    @property
    def net(self) -> tuple[int | None, ...]:
        return _difference(self.charges, self.produits_affectes)


@dataclass(frozen=True)
class Annexe3:

    colonnes: tuple[str, ...]
    categories: tuple[Categorie, ...]
    provisions_coproprietaires: tuple[int | None, ...]

    @property
    def total_charges_nettes(self) -> tuple[int | None, ...]:
        return _somme([categorie.net for categorie in self.categories], len(self.colonnes))

    @property
    def solde(self) -> tuple[int | None, ...]:
        return _difference(self.provisions_coproprietaires, self.total_charges_nettes)


@dataclass(frozen=True)
class OperationAnnexe4:
    libelle: str
    depenses_votees: int
    depenses_realisees: int
    provisions_appelees: int

    @property
    def solde(self) -> int:
        return self.provisions_appelees - self.depenses_realisees


@dataclass(frozen=True)
class Annexe4:

    colonnes: tuple[str, ...]
    travaux_14_2: tuple[OperationAnnexe4, ...]
    operations_exceptionnelles: tuple[OperationAnnexe4, ...]

    @staticmethod
    def _total(operations: tuple[OperationAnnexe4, ...]) -> tuple[int, int, int, int]:
        return (sum(o.depenses_votees for o in operations), sum(o.depenses_realisees for o in operations),
                sum(o.provisions_appelees for o in operations), sum(o.solde for o in operations))

    @property
    def total_travaux_14_2(self) -> tuple[int, int, int, int]:
        return self._total(self.travaux_14_2)

    @property
    def total_operations_exceptionnelles(self) -> tuple[int, int, int, int]:
        return self._total(self.operations_exceptionnelles)

    @property
    def total(self) -> tuple[int, int, int, int]:
        return self._total(self.travaux_14_2 + self.operations_exceptionnelles)


@dataclass(frozen=True)
class MontantDate:
    montant: int
    date: date | None


@dataclass(frozen=True)
class TravauxVotes:

    libelle: str
    a_votes: MontantDate
    b_payes: MontantDate
    c_realises: MontantDate
    d_recus: MontantDate
    f_a_recevoir: MontantDate

    @property
    def e_solde_en_attente(self) -> int:
        return self.d_recus.montant - self.c_realises.montant


@dataclass(frozen=True)
class Annexe5:
    lignes: tuple[TravauxVotes, ...]

    def total(self, colonne: str) -> int:
        if colonne == "E":
            return sum(ligne.e_solde_en_attente for ligne in self.lignes)
        attribut = {"A": "a_votes", "B": "b_payes", "C": "c_realises", "D": "d_recus", "F": "f_a_recevoir"}[colonne]
        return sum(getattr(ligne, attribut).montant for ligne in self.lignes)


@dataclass(frozen=True)
class AnnexesExercice:

    exercice: int
    debut: date
    fin: date
    etablies_le: date
    annexe1: Annexe1
    annexe2: Annexe2
    annexe3: Annexe3
    annexe4: Annexe4
    annexe5: Annexe5
