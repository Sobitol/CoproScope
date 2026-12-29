from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

SOUS_POSTE = "SOUS_POSTE"
COMPTE = "COMPTE"
CLE = "CLE"
COURANTES = "COURANTES"
TRAVAUX = "TRAVAUX"
GENERAL = "GENERAL"

PORTEES = (SOUS_POSTE, COMPTE, CLE, COURANTES, TRAVAUX, GENERAL)

SYNTHESE = "SYNTHESE"
DETAILLE = "DETAILLE"
GRANULARITES = (SYNTHESE, DETAILLE)

TTC_TAXE_INCLUSE = "TTC_TAXE_INCLUSE"
HT_TAXE_AJOUTEE = "HT_TAXE_AJOUTEE"
CONVENTION_INCONNUE = "CONVENTION_INCONNUE"
CONVENTIONS = (TTC_TAXE_INCLUSE, HT_TAXE_AJOUTEE, CONVENTION_INCONNUE)

TOTAL_LIGNE = "LIGNE"
TOTAL_PIED = "PIED_DE_TABLEAU"
TOTAL_ABSENT = "ABSENT"

TAXE_DISCORDANTE = "TAXE_DISCORDANTE"
COLONNES_NON_LIABLES = "COLONNES_NON_LIABLES"
TOTAL_NON_RECONCILIE = "TOTAL_NON_RECONCILIE"
SEPARATEUR_INDECIDABLE = "SEPARATEUR_INDECIDABLE"
CONVENTION_NON_ETABLIE = "CONVENTION_NON_ETABLIE"
EXERCICE_ABSENT = "EXERCICE_ABSENT"
STRUCTURE_DE_COLONNES_INCONNUE = "STRUCTURE_DE_COLONNES_INCONNUE"
TOTAL_GENERAL_ABSENT = "TOTAL_GENERAL_ABSENT"
GRANULARITE_MELANGEE = "GRANULARITE_MELANGEE"
TOTAL_AMBIGU = "TOTAL_AMBIGU"
TOTAL_INTROUVABLE = "TOTAL_INTROUVABLE"


@dataclass(frozen=True)
class ConstatExtraction:

    code: str
    message: str
    reference_piece: str = ""
    compte: str = ""
    valeur_document: str = ""
    valeur_calculee: str = ""


@dataclass(frozen=True)
class ProfilTableau:

    separateur_decimal: str | None = None
    colonnes: tuple[str, ...] = ()
    convention_montant: str = CONVENTION_INCONNUE
    granularite: str = SYNTHESE
    reference_piece_presente: bool = False
    emplacement_total_general: str = TOTAL_ABSENT
    colonne_charges_locatives: bool = False
    colonne_taux: bool = False
    marqueurs_de_cle_observes: tuple[str, ...] = ()


@dataclass(frozen=True)
class LigneEtat:

    cle_repartition: str = ""
    compte: str = ""
    compte_libelle: str = ""
    sous_poste: str = ""
    date: str = ""
    reference_piece: str = ""
    libelle: str = ""
    montant_a_repartir: Decimal | None = None
    charges_locatives: Decimal | None = None
    taux_taxe: Decimal | None = None
    montant_taxe: Decimal | None = None
    marqueur_cle: str = ""


@dataclass(frozen=True)
class TotalEtat:

    portee: str
    libelle: str
    montant_a_repartir: Decimal | None = None
    charges_locatives: Decimal | None = None
    montant_taxe: Decimal | None = None
    parts: str = ""


@dataclass(frozen=True)
class EtatDepenses:

    exercice_debut: str = ""
    exercice_fin: str = ""
    profil: ProfilTableau = field(default_factory=ProfilTableau)
    lignes: tuple[LigneEtat, ...] = ()
    totaux: tuple[TotalEtat, ...] = ()
    constats: tuple[ConstatExtraction, ...] = ()

    def total(self, portee: str) -> TotalEtat | None:
        for element in self.totaux:
            if element.portee == portee:
                return element
        return None

    @property
    def total_general(self) -> Decimal | None:
        trouve = self.total(GENERAL)
        return None if trouve is None else trouve.montant_a_repartir


@dataclass(frozen=True)
class ColonneAnnexe:

    exercice: str = ""
    intitule: str = ""
    usage: str = ""
    role: Any = None


@dataclass(frozen=True)
class AnnexeComptable:

    numero: str = ""
    exercice_debut: str = ""
    exercice_fin: str = ""
    intitule: str = ""
    colonnes: tuple[ColonneAnnexe, ...] = ()
    total_charges: Decimal | None = None
    total_charges_par_colonne: tuple[Decimal | None, ...] = ()
    profil: ProfilTableau = field(default_factory=ProfilTableau)
    constats: tuple[ConstatExtraction, ...] = ()
