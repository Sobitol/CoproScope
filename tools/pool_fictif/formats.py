# -*- coding: utf-8 -*-
from __future__ import annotations

from datetime import date

MOIS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet",
        "aout", "septembre", "octobre", "novembre", "decembre")


def milliers(nombre: int) -> str:
    signe = "-" if nombre < 0 else ""
    chiffres = str(abs(int(nombre)))
    groupes = []
    while len(chiffres) > 3:
        groupes.insert(0, chiffres[-3:])
        chiffres = chiffres[:-3]
    groupes.insert(0, chiffres)
    return signe + " ".join(groupes)


def euros(centimes: int) -> str:
    signe = "-" if centimes < 0 else ""
    entiers, reste = divmod(abs(int(centimes)), 100)
    return "%s%s,%02d" % (signe, milliers(entiers), reste)


def euros_entiers(centimes: int) -> str:
    entiers, reste = divmod(int(centimes), 100)
    if reste:
        raise ValueError("montant non entier en euros: %d centimes" % centimes)
    return milliers(entiers)


def date_longue(jour: date) -> str:
    quantieme = "1er" if jour.day == 1 else str(jour.day)
    return "%s %s %d" % (quantieme, MOIS[jour.month - 1], jour.year)


def pourcentage(centimes: int, taux: int) -> int:
    valeur, reste = divmod(int(centimes) * int(taux), 100)
    if reste:
        raise ValueError("%d %% de %d centimes demande un arrondi" % (taux, centimes))
    return valeur
