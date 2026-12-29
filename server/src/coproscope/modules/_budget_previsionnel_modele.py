from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

CONFORME = "CONFORME"
ECART = "ECART"
INAPPLICABLE = "INAPPLICABLE"
A_VERIFIER_HUMAIN = "A_VERIFIER_HUMAIN"

STATUTS = (CONFORME, ECART, INAPPLICABLE, A_VERIFIER_HUMAIN)


@dataclass(frozen=True)
class LigneBudget:

    compte_brut: str
    libelle: str = ""
    montant: float | None = None


@dataclass(frozen=True)
class BudgetPrevisionnel:

    exercice_debut: date | None = None
    exercice_fin: date | None = None
    lignes: tuple[LigneBudget, ...] = ()
    total_charges: float | None = None
    total_produits: float | None = None


@dataclass(frozen=True)
class Vote:

    date_assemblee: date | None = None
    article_majorite: str | None = None
    adopte: bool | None = None
    budget_precedent_vote: float | None = None
    autorisation_provisions_transitoires: bool | None = None
    provisions_transitoires_appelees: int | None = None
    assiette_provisions_transitoires: float | None = None
    modalites_de_provision_votees: bool | None = None
    montant_provision_periodique: float | None = None


@dataclass(frozen=True)
class Convocation:

    projet_budget_notifie: bool | None = None
    comparatif_dernier_budget_vote_notifie: bool | None = None
    presentation_conforme_annexe2: bool | None = None
    question_suspension_cotisation_inscrite: bool | None = None


@dataclass(frozen=True)
class Annexes:

    total_charges_annexe2_courantes: float | None = None
    total_charges_annexe3_courantes: float | None = None
    solde_fonds_travaux: float | None = None


@dataclass(frozen=True)
class Copropriete:

    destination_habitation: bool | None = None
    date_reception_travaux_construction: date | None = None
    plan_pluriannuel_adopte: bool | None = None
    montant_travaux_plan_adopte: float | None = None
    premier_exercice: bool | None = None
    cloture_exercice_precedent: date | None = None
    avance_reserve_prevue_reglement: float | None = None
    cotisation_fonds_travaux_votee: float | None = None
    concertation_conseil_syndical_tracee: bool | None = None
    annexes_archivees_avec_pv: bool | None = None


@dataclass(frozen=True)
class Dossier:

    budget: BudgetPrevisionnel = field(default_factory=BudgetPrevisionnel)
    vote: Vote = field(default_factory=Vote)
    convocation: Convocation = field(default_factory=Convocation)
    annexes: Annexes = field(default_factory=Annexes)
    copropriete: Copropriete = field(default_factory=Copropriete)
    reference: str = ""


@dataclass(frozen=True)
class Constat:

    controle: str
    statut: str
    enonce: str
    message: str
    sources: tuple[str, ...] = ()
    legiartis: tuple[str, ...] = ()
    entrees_manquantes: tuple[str, ...] = ()
    ne_prouve_pas: str = ""

    def __post_init__(self) -> None:
        if self.statut not in STATUTS:
            raise ValueError(f"statut inconnu: {self.statut!r}")
        if self.statut == INAPPLICABLE and not self.entrees_manquantes:
            raise ValueError(
                f"{self.controle}: un constat INAPPLICABLE doit nommer "
                "l'entree qui manque, sinon il ne sert a rien"
            )


def manquantes(**entrees: object) -> tuple[str, ...]:
    return tuple(nom for nom, valeur in entrees.items() if valeur is None)
