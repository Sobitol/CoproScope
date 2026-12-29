# -*- coding: utf-8 -*-
from __future__ import annotations

import os
from collections.abc import Mapping

from .profil import NOMS_DU_POSTE

NOMS_DU_FILS: tuple[str, ...] = NOMS_DU_POSTE

PREFIXES_INTERDITS: tuple[str, ...] = ("ANTHROPIC_", "CLAUDE_CODE_USE_")
MOTS_D_UNE_CLE: frozenset[str] = frozenset(
    {"KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "CREDENTIALS", "AUTH", "OAUTH", "BEARER"})


class EnvironnementRefuse(RuntimeError):

    def __init__(self, noms: list[str]) -> None:
        super().__init__("variables refusees : " + ", ".join(noms))
        self.noms = noms


def est_interdite(nom: str) -> bool:
    haut = nom.upper()
    if haut.startswith(PREFIXES_INTERDITS):
        return True
    return haut.startswith("CLAUDE") and bool(frozenset(haut.split("_")) & MOTS_D_UNE_CLE)


def variables_interdites(source: Mapping[str, str] | None = None) -> list[str]:
    return sorted(nom for nom in (os.environ if source is None else source) if est_interdite(nom))


def verifier_le_serveur(source: Mapping[str, str] | None = None) -> None:
    noms = variables_interdites(source)
    if noms:
        raise EnvironnementRefuse(noms)


def construire(source: Mapping[str, str] | None = None, supplement: Mapping[str, str] | None = None) -> dict[str, str]:
    lu = os.environ if source is None else source
    if os.name == "nt":
        indexe = {nom.upper(): valeur for nom, valeur in lu.items()}
        environnement = {nom: indexe[nom.upper()] for nom in NOMS_DU_FILS if nom.upper() in indexe}
    else:
        environnement = {nom: lu[nom] for nom in NOMS_DU_FILS if nom in lu}
    if supplement:
        environnement.update(supplement)
    return environnement
