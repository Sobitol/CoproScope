# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence

from . import schema

AUCUN_FAIT_DE_RESOLUTION = "aucun_fait_de_resolution"


@dataclass(frozen=True)
class Condition:

    nature: str
    tenue: bool
    raison: str


@dataclass(frozen=True)
class Proposition:
    proposee: bool
    conditions: tuple[Condition, ...] = ()
    remarques: tuple[str, ...] = ()

    @property
    def fondee_sur(self) -> tuple[str, ...]:
        return tuple(c.nature for c in self.conditions if c.tenue and c.nature != "attentes")

    @property
    def manque(self) -> tuple[str, ...]:
        return tuple(c.raison for c in self.conditions if not c.tenue)


@dataclass(frozen=True)
class Contenu:

    elements: Mapping[str, Sequence[Any]]
    constats: Sequence[str]
    apres_reouverture: frozenset[str]
    attentes_ouvertes: int


def _pieces(contenu: Contenu) -> Condition:
    tenue = all(p.etat in ("recue", "abandonnee") for p in contenu.elements["piece"])
    return Condition("pieces", tenue, "toutes_recues_ou_abandonnees" if tenue else "piece_due")


def _signalements(contenu: Contenu) -> Condition:
    if not contenu.constats:
        return Condition("signalements", False, "constat_de_resolution_absent")
    ouverts = [s for s in contenu.elements["signalement"] if s.ouvert]
    tenue = all(s.prevenu_le or s.dispense for s in ouverts)
    return Condition("signalements", tenue, "prevenus_ou_dispenses" if tenue else "signalement_a_prevenir")


def _etapes_de_resolution_franchies(contenu: Contenu) -> list[Any]:
    return [e for e in contenu.elements["etape"]
            if e.resolution and e.franchie_par_ligne in contenu.apres_reouverture]


def _etapes(contenu: Contenu) -> Condition:
    if not any(e.resolution for e in contenu.elements["etape"]):
        return Condition("etapes", True, "sans_etape_de_resolution")
    tenue = bool(_etapes_de_resolution_franchies(contenu))
    return Condition("etapes", tenue, "etape_de_resolution_franchie" if tenue else "etape_de_resolution_a_franchir")


PREDICATS: dict[str, Callable[[Contenu], Condition]] = {"piece": _pieces, "signalement": _signalements,
                                                        "etape": _etapes}


def proposer(contenu: Contenu) -> Proposition:
    presentes = [nature for nature, elements in contenu.elements.items() if elements]
    conditions = [PREDICATS[n](contenu) if n in PREDICATS else Condition(n, False, "nature_sans_predicat")
                  for n in presentes]
    fait_de_resolution = bool(contenu.constats) or bool(_etapes_de_resolution_franchies(contenu))
    if not {"piece", "signalement"} & set(presentes):
        conditions.append(Condition("resolution", fait_de_resolution,
                                    "fait_de_resolution_note" if fait_de_resolution else "fait_de_resolution_absent"))
    conditions.append(Condition("attentes", contenu.attentes_ouvertes == 0,
                                "aucune_attente_ouverte" if contenu.attentes_ouvertes == 0 else "attente_ouverte"))
    proposee = all(c.tenue for c in conditions)
    remarques = (AUCUN_FAIT_DE_RESOLUTION,) if proposee and not fait_de_resolution else ()
    return Proposition(proposee, tuple(conditions), remarques)
