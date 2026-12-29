# -*- coding: utf-8 -*-

from __future__ import annotations

import re

__all__ = ["EXERCICE_RE", "PERIODE_RE", "periode_close"]


PERIODE_RE = re.compile(r"du\s+(\d{2})/(\d{2})/(\d{4})\s+au\s+(\d{2})/(\d{2})/(\d{4})")
EXERCICE_RE = re.compile(r"(?i)exercice\s+(?:\d{4}/)?(\d{4})")


def periode_close(segment: str, date_ag: str) -> bool | None:
    if not date_ag:
        return None
    intervalle = PERIODE_RE.search(segment)
    if intervalle:
        fin = f"{intervalle.group(6)}-{intervalle.group(5)}-{intervalle.group(4)}"
        return fin < date_ag[:10]
    exercice = EXERCICE_RE.search(segment)
    if exercice:
        return f"{exercice.group(1)}-12-31" < date_ag[:10]
    fin = _fin_de_periode_datee(segment)
    if fin:
        return fin < date_ag[:10]
    return None


def _fin_de_periode_datee(segment: str) -> str:
    from ..core._date_candidats import (
        ROLE_DATE,
        candidats_du_texte,
        normalise,
        role_du_candidat,
    )

    texte = normalise(segment)
    dates: list[str] = []
    for candidat in candidats_du_texte(texte):
        if role_du_candidat(texte, candidat) != ROLE_DATE:
            continue
        quantieme, mois, millesime = candidat.champs
        if not (mois and millesime):
            continue
        jour = quantieme or _JOURS_DU_MOIS[mois - 1]
        dates.append("%04d-%02d-%02d" % (millesime, mois, jour))
    return max(dates) if dates else ""


_JOURS_DU_MOIS = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
