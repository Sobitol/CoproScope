# -*- coding: utf-8 -*-

from __future__ import annotations

DOUBLON_POTENTIEL = "DOUBLON_POTENTIEL"

DOUBLON_DATES_DIFFERENTES = "DOUBLON_DATES_DIFFERENTES"


def cle_de_doublon(fournisseur: str, numero: str, ttc: str) -> str:
    return "%s|%s|%s" % (fournisseur, numero, ttc)


def cle_vide(cle: str) -> bool:
    return not cle.strip("|")


def anomalies_de_doublon(
    cle: str,
    date: str,
    vues: int,
    dates_vues: list[str],
) -> list[str]:
    if cle_vide(cle) or vues <= 1:
        return []
    trouve = [DOUBLON_POTENTIEL]
    if date and any(autre and autre != date for autre in dates_vues):
        trouve.append(DOUBLON_DATES_DIFFERENTES)
    return trouve
