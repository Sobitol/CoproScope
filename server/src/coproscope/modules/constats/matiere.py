from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .forme import (
    INAPPLICABLE, PAS_ENCORE_LUE, RIEN_A_SIGNALER, Constat, Entree, Fondement, FormeRefusee, Phrase, Sujet,
)


@dataclass(frozen=True)
class Besoin:

    entree: str
    lu: Callable[[str | None], bool]
    cause: str = PAS_ENCORE_LUE


def portee(exercice: str | None) -> Sujet:
    return Sujet("exercice", exercice) if exercice else Sujet("copropriete", "copropriete")


def non_lus(besoins: tuple[Besoin, ...], exercice: str | None) -> tuple[Entree, ...]:
    return tuple(Entree(b.entree, b.cause) for b in besoins if not b.lu(exercice))


def inapplicable(
    controle: str, fondement: tuple[Fondement, ...], exercice: str | None, manquantes: tuple[Entree, ...],
) -> Constat:
    return Constat(
        controle, portee(exercice), INAPPLICABLE,
        Phrase.de("constats.entree_manquante", entree=manquantes[0].nom), fondement,
        exercices=(exercice,) if exercice else (), entrees_manquantes=manquantes,
    )


def juger(
    controle: str,
    fondement: tuple[Fondement, ...],
    exercice: str | None,
    constats: Callable[[], list[Constat]],
    bloquants: tuple[Besoin, ...] = (),
    pour_rien: tuple[Besoin, ...] = (),
    sinon: Any = None,
    reserves: tuple[Phrase, ...] = (),
) -> Any:
    if not bloquants and not pour_rien:
        raise FormeRefusee(f"{controle} : aucun besoin déclaré, rien ne peut être dit")
    if manquantes := non_lus(bloquants, exercice):
        return [inapplicable(controle, fondement, exercice, manquantes)]
    if lignes := constats():
        return lignes
    if manquantes := non_lus(pour_rien, exercice):
        return [inapplicable(controle, fondement, exercice, manquantes)]
    if sinon is not None:
        return sinon
    return [Constat(
        controle, portee(exercice), RIEN_A_SIGNALER, Phrase.de("constats.rien_a_signaler"), fondement,
        exercices=(exercice,) if exercice else (), ne_prouve_pas=reserves,
        preuve=tuple(b.entree for b in (*bloquants, *pour_rien)),
    )]
