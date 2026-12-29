# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Modele:
    cle: str
    libelle: str
    identifiant: str
    rang: int


@dataclass(frozen=True)
class Effort:
    cle: str
    libelle: str
    argument: str
    rang: int


@dataclass(frozen=True)
class Choix:
    modele: Modele
    effort: Effort

    @property
    def au_dessus_du_defaut(self) -> bool:
        return self.modele.rang > MODELE_PAR_DEFAUT.rang or self.effort.rang > EFFORT_PAR_DEFAUT.rang


class HorsListe(ValueError):

    def __init__(self, quoi: str) -> None:
        super().__init__(quoi)
        self.quoi = quoi


MODELES: tuple[Modele, ...] = (
    Modele("haiku", "Haiku 5.5", "claude-haiku-5-5", 1),
    Modele("sonnet", "Sonnet 5.5", "claude-sonnet-5-5", 2),
    Modele("opus", "Opus 5.5", "claude-opus-5-5", 3),
)
EFFORTS: tuple[Effort, ...] = (
    Effort("faible", "Faible", "low", 1),
    Effort("moyen", "Moyen", "medium", 2),
    Effort("eleve", "Élevé", "high", 3),
)

MODELE_PAR_DEFAUT: Modele = MODELES[0]
EFFORT_PAR_DEFAUT: Effort = EFFORTS[0]


def choix_par_defaut() -> Choix:
    return Choix(MODELE_PAR_DEFAUT, EFFORT_PAR_DEFAUT)


def choisir(cle_du_modele: object, cle_de_l_effort: object) -> Choix:
    modele = next((m for m in MODELES if isinstance(cle_du_modele, str) and m.cle == cle_du_modele), None)
    if modele is None:
        raise HorsListe("modele")
    effort = next((e for e in EFFORTS if isinstance(cle_de_l_effort, str) and e.cle == cle_de_l_effort), None)
    if effort is None:
        raise HorsListe("effort")
    return Choix(modele, effort)


def catalogue() -> dict[str, object]:
    return {
        "modeles": [{"cle": m.cle, "libelle": m.libelle, "au_dessus_du_defaut": m.rang > MODELE_PAR_DEFAUT.rang}
                    for m in MODELES],
        "efforts": [{"cle": e.cle, "libelle": e.libelle, "au_dessus_du_defaut": e.rang > EFFORT_PAR_DEFAUT.rang}
                    for e in EFFORTS],
        "defaut": {"modele": MODELE_PAR_DEFAUT.cle, "effort": EFFORT_PAR_DEFAUT.cle},
    }
