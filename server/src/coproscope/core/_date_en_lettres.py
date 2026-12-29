# -*- coding: utf-8 -*-

from __future__ import annotations

import re

__all__ = ["MOIS_EN_LETTRES", "date_en_toutes_lettres", "nombre_en_lettres"]

_UNITES = {
    "zero": 0, "un": 1, "une": 1, "premier": 1, "premiere": 1, "deux": 2, "trois": 3,
    "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
    "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16,
}
_DIZAINES = {"vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50,
             "soixante": 60, "quatre-vingt": 80, "quatre-vingts": 80}

_JOURS_PAR_MOIS = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def _date_existe(jour: int, mois: int, annee: int) -> bool:
    if not 1 <= mois <= 12:
        return False
    if mois == 2 and jour == 29:
        return annee % 4 == 0 and (annee % 100 != 0 or annee % 400 == 0)
    return 1 <= jour <= _JOURS_PAR_MOIS[mois - 1]


MOIS_EN_LETTRES = (
    "janvier", "fevrier", "mars", "avril", "mai", "juin",
    "juillet", "aout", "septembre", "octobre", "novembre", "decembre",
)


def nombre_en_lettres(mots: str) -> int:
    jetons = [j for j in re.split(r"[\s-]+", mots.strip().lower()) if j and j != "et"]
    if not jetons:
        return 0

    if jetons[:2] == ["deux", "mille"]:
        reste = _petit_nombre(jetons[2:])
        if reste is None:
            return 0
        return 2000 + reste
    petit = _petit_nombre(jetons)
    return petit if petit else 0


def _petit_nombre(jetons: list[str]) -> int | None:
    if not jetons:
        return 0
    total = 0
    reste = list(jetons)
    if reste[0] in _DIZAINES:
        total = _DIZAINES[reste.pop(0)]
        if reste and reste[0] == "dix" and total in (60, 80):
            total += 10
            reste.pop(0)
    if reste:
        if reste[0] not in _UNITES:
            return None
        valeur = _UNITES[reste.pop(0)]
        if total in (70, 90) and valeur > 9:
            return None
        total += valeur
    if reste:
        return None
    return total


_MOTIF = re.compile(
    r"\b((?:premier|premiere|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|"
    r"treize|quatorze|quinze|seize|vingt|trente)(?:[\s-]+(?:et[\s-]+)?"
    r"(?:une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix))?)"
    r"[\s-]+(" + "|".join(MOIS_EN_LETTRES) + r")"
    r"[\s-]+(deux[\s-]+mille(?:[\s-]+[a-z-]+){0,3})\b"
)


def date_en_toutes_lettres(texte_normalise: str):
    trouves = []
    for m in _MOTIF.finditer(texte_normalise):
        jour = nombre_en_lettres(m.group(1))
        annee = nombre_en_lettres(m.group(3))
        if not (2000 <= annee <= 2099):
            continue
        mois = MOIS_EN_LETTRES.index(m.group(2)) + 1
        if not _date_existe(jour, mois, annee):
            continue
        trouves.append((m.start(), m.end(), (jour, mois, annee)))
    return trouves
