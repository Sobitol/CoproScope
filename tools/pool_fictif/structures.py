# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

if __package__ in (None, ""):
    from formats import pourcentage
else:
    from .formats import pourcentage

if TYPE_CHECKING:
    from comptes import AnnexesExercice

ADOPTEE = "ADOPTEE"
REJETEE = "REJETEE"


@dataclass(frozen=True)
class Voix:

    pour: int
    contre: int
    abstention: int

    @property
    def total(self) -> int:
        return self.pour + self.contre + self.abstention


@dataclass(frozen=True)
class Resolution:

    numero: int
    intitule: str
    majorite: str | None
    voix: Voix
    issue: str | None
    montant: int | None = None
    anomalie: str | None = None


@dataclass(frozen=True)
class Assemblee:

    date: date
    heure: int
    resolutions: tuple[Resolution, ...]

    def __post_init__(self) -> None:
        totaux = {resolution.voix.total for resolution in self.resolutions}
        if len(totaux) != 1:
            raise ValueError("AG du %s: les resolutions ne totalisent pas les memes voix %s"
                             % (self.date, sorted(totaux)))

    @property
    def presents(self) -> int:
        return self.resolutions[0].voix.total

    @property
    def ag_id(self) -> str:
        return "AG-" + self.date.isoformat()

    def resolution(self, numero: int) -> Resolution:
        for resolution in self.resolutions:
            if resolution.numero == numero:
                return resolution
        raise KeyError("resolution %d absente de l'AG du %s" % (numero, self.date))


@dataclass(frozen=True)
class PointOrdreDuJour:
    numero: int
    libelle: str
    majorite: str


@dataclass(frozen=True)
class Convocation:
    date: date
    assemblee: Assemblee
    lieu: str
    points: tuple[PointOrdreDuJour, ...]
    pieces_jointes: tuple[str, ...]


@dataclass(frozen=True)
class LigneDevis:
    libelle: str
    ht: int


@dataclass(frozen=True)
class Devis:
    numero: str
    date: date
    entreprise: str
    adresse_entreprise: str
    objet: str
    lignes: tuple[LigneDevis, ...]
    taux_tva: int
    validite: str

    @property
    def total_ht(self) -> int:
        return sum(ligne.ht for ligne in self.lignes)

    @property
    def tva(self) -> int:
        return pourcentage(self.total_ht, self.taux_tva)

    @property
    def ttc(self) -> int:
        return self.total_ht + self.tva


@dataclass(frozen=True)
class OrdreDeService:
    date: date
    destinataire: str
    assemblee: Assemblee
    resolution: int
    devis: Devis
    demarrage: date
    duree: str

    @property
    def montant_ttc(self) -> int:
        return self.devis.ttc


@dataclass(frozen=True)
class Facture:
    numero: str
    date: date
    fournisseur: str
    objet: str
    ht: int
    taux_tva: int

    @property
    def tva(self) -> int:
        return pourcentage(self.ht, self.taux_tva)

    @property
    def ttc(self) -> int:
        return self.ht + self.tva

    @property
    def net_a_payer(self) -> int:
        return self.ttc


@dataclass(frozen=True)
class Contrat:
    date: date
    prestataire: str
    objet: str
    duree: str
    redevance_annuelle_ttc: int


@dataclass(frozen=True)
class Sinistre:
    nature: str
    constate_le: date
    lieu: str
    origine: str
    declare_le: date
    destinataire: str
    bache_le: date


@dataclass(frozen=True)
class Courrier:
    date: date
    expediteur: str
    destinataire: str
    objet: str
    introduction: str
    demandes: tuple[str, ...]
    conclusion: str


@dataclass(frozen=True)
class Attestation:
    date: date
    assureur: str
    contrat: str
    debut: date
    fin: date


@dataclass(frozen=True)
class Budget:

    exercice: int
    montant: int


@dataclass(frozen=True)
class AnnexesComptables2024:

    exercice: int
    debut: date
    fin: date
    etabli_le: date
    total_charges_courantes: int
    total_produits_courants: int
    fonds_travaux: int
    tresorerie: int


@dataclass(frozen=True)
class Operation:

    cle: str
    libelle: str
    assemblee: Assemblee
    resolution: int
    devis: Devis
    ordre_de_service: OrdreDeService
    factures: tuple[Facture, ...]


@dataclass(frozen=True)
class TravauxUrgents:

    cle: str
    libelle: str
    sinistre: Sinistre
    factures: tuple[Facture, ...]
    anomalie: str


@dataclass(frozen=True)
class CasVoulu:

    cle: str
    description: str


@dataclass(frozen=True)
class Piece:

    suffixe: str
    famille: str
    emise_le: date
    exercice: int
    contenu: object

    @property
    def nom_fichier(self) -> str:
        return "%s_%s.pdf" % (self.emise_le.isoformat(), self.suffixe)


@dataclass(frozen=True)
class Pool:

    ag_2024: Assemblee
    convocation_ag_2025: Convocation
    ag_2025: Assemblee
    devis_ravalement: Devis
    ordre_de_service_ravalement: OrdreDeService
    facture_acompte_ravalement: Facture
    contrat_ascenseur: Contrat
    sinistre: Sinistre
    courrier_conseil_syndical: Courrier
    attestation_multirisque: Attestation
    annexes_2024: AnnexesComptables2024
    annexes_2025: AnnexesExercice
    budget_2025: Budget
    budget_2026: Budget
    budget_2027_a_voter: Budget
    seuil_consultation_conseil: int
    operations: tuple[Operation, ...]
    travaux_urgents: tuple[TravauxUrgents, ...]
    cas_voulus: tuple[CasVoulu, ...]
    pieces: tuple[Piece, ...]

    def piece(self, contenu: object) -> Piece:
        for piece in self.pieces:
            if piece.contenu is contenu:
                return piece
        raise KeyError("aucune piece ne rend %r" % (contenu,))
