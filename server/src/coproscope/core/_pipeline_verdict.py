# -*- coding: utf-8 -*-

from __future__ import annotations

from typing import Any, Iterable

__all__ = [
    "EMPECHEMENTS_HERITES",
    "STATUT_INCOMPLET",
    "STATUT_OK",
    "STATUT_PERTES",
    "verdict_du_passage",
]

STATUT_OK = "ok"
STATUT_INCOMPLET = "incomplet"
STATUT_PERTES = "pertes_declarees"

EMPECHEMENTS_HERITES: tuple[str, ...] = ("coffre_non_declare", "registre_vide")


def _motifs(resultat: dict[str, Any]) -> list[str]:
    valeur = resultat.get("motifs_alerte")
    if isinstance(valeur, str):
        return [valeur]
    if isinstance(valeur, (list, tuple)):
        return [str(v) for v in valeur if str(v).strip()]
    return []


def verdict_du_passage(gouvernance: Iterable[dict[str, Any]]) -> dict[str, Any]:
    empechements: list[str] = []
    pertes: list[str] = []
    sans_bilan: list[str] = []

    for etape in gouvernance:
        nom = str(etape.get("etape") or "?")
        resultat = etape.get("resultat")
        if not isinstance(resultat, dict):
            resultat = {}
        bloquee = [cle for cle in EMPECHEMENTS_HERITES if resultat.get(cle)]
        if bloquee:
            empechements.append("%s: %s" % (nom, ", ".join(bloquee)))
            continue
        motifs = _motifs(resultat)
        if motifs:
            pertes.extend("%s: %s" % (nom, m) for m in motifs)
        elif "motifs_alerte" not in resultat:
            sans_bilan.append(nom)

    if empechements:
        statut = STATUT_INCOMPLET
    elif pertes:
        statut = STATUT_PERTES
    else:
        statut = STATUT_OK
    return {
        "statut": statut,
        "empechements": empechements,
        "pertes_declarees": pertes,
        "etapes_sans_bilan": sans_bilan,
    }
