# -*- coding: utf-8 -*-

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

__all__ = [
    "BUDGET",
    "entetes_de_colonnes",
    "NATURE_INCONNUE",
    "REALISE",
    "RoleColonne",
    "SOUMIS",
    "STATUT_INCONNU",
    "ARRETE",
    "colonne_du_role",
    "role_de_l_entete",
    "roles_des_entetes",
]

REALISE = "REALISE"
BUDGET = "BUDGET"
NATURE_INCONNUE = "NATURE_INCONNUE"

ARRETE = "ARRETE"
SOUMIS = "SOUMIS"
STATUT_INCONNU = "STATUT_INCONNU"


class RoleColonne:

    __slots__ = ("nature", "statut", "entete")

    def __init__(self, nature: str, statut: str, entete: str) -> None:
        self.nature = nature
        self.statut = statut
        self.entete = entete

    @property
    def complet(self) -> bool:
        return self.nature != NATURE_INCONNUE and self.statut != STATUT_INCONNU

    def __eq__(self, autre: object) -> bool:
        if not isinstance(autre, RoleColonne):
            return NotImplemented
        return (self.nature, self.statut) == (autre.nature, autre.statut)

    def __repr__(self) -> str:
        return "RoleColonne(%s, %s)" % (self.nature, self.statut)


def _sans_accent(brut: str) -> str:
    decompose = unicodedata.normalize("NFD", str(brut or ""))
    return "".join(c for c in decompose if unicodedata.category(c) != "Mn")


def _normalise(brut: str) -> str:
    return re.sub(r"\s+", " ", _sans_accent(brut).lower()).strip()


_MOTS_REALISE = ("realise", "realises", "realisee", "constate", "constates")
_MOTS_BUDGET = ("budget", "previsionnel", "previsionnelle", "prevu", "previsions")

_MARQUES_SOUMIS = ("a approuver", "a voter", "a approbation", "propose",
                   "proposes", "soumis", "pour approbation", "pour le vote")
_MOTS_ARRETE = ("approuve", "approuves", "vote", "votes", "arrete", "arretes")


def role_de_l_entete(entete: str) -> RoleColonne:
    texte = _normalise(entete)
    mots = set(re.findall(r"[a-z0-9+-]+", texte))

    if mots & set(_MOTS_REALISE):
        nature = REALISE
    elif mots & set(_MOTS_BUDGET):
        nature = BUDGET
    else:
        nature = NATURE_INCONNUE

    if any(marque in texte for marque in _MARQUES_SOUMIS):
        statut = SOUMIS
    elif mots & set(_MOTS_ARRETE):
        statut = ARRETE
    else:
        statut = STATUT_INCONNU

    return RoleColonne(nature, statut, re.sub(r"\s+", " ", str(entete or "")).strip())


def roles_des_entetes(entetes: Iterable[str]) -> list[RoleColonne]:
    return [role_de_l_entete(e) for e in entetes]


def colonne_du_role(
    colonnes: Iterable[Any],
    nature: str,
    statut: str,
) -> int | None:
    trouves = [
        i for i, colonne in enumerate(colonnes)
        if getattr(colonne, "role", None) is not None
        and colonne.role.complet
        and colonne.role.nature == nature
        and colonne.role.statut == statut
    ]
    if len(trouves) != 1:
        return None
    return trouves[0]


REPERE_EXERCICE = re.compile(r"^(?:(?:19|20)\d{2}|N(?:\s*[+-]\s*\d)?)$", re.IGNORECASE)
_PORTE_UN_CHIFFRE = re.compile(r"\d")


def entetes_de_colonnes(lignes: Iterable[str]) -> list[str]:
    nus = [re.sub(r"\s+", " ", str(l or "").strip()) for l in lignes]
    for i, ligne in enumerate(nus):
        if not REPERE_EXERCICE.match(ligne):
            continue
        fin = i
        while fin < len(nus) and REPERE_EXERCICE.match(nus[fin]):
            fin += 1
        if fin - i < 2:
            continue
        amont: list[str] = []
        j = i - 1
        while (j >= 0 and nus[j] and not _PORTE_UN_CHIFFRE.search(nus[j])
               and not REPERE_EXERCICE.match(nus[j])):
            amont.append(nus[j])
            j -= 1
        entetes = _recoller(reversed(amont))
        if len(entetes) == fin - i:
            return entetes
    return []


def _recoller(amont: Iterable[str]) -> list[str]:
    entetes: list[str] = []
    for ligne in amont:
        if not ligne:
            continue
        if entetes and ligne[:1].islower():
            entetes[-1] += " " + ligne
        else:
            entetes.append(ligne)
    return entetes
