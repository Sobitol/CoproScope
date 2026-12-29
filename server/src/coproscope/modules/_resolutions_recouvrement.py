# -*- coding: utf-8 -*-

from __future__ import annotations

from typing import Any, Iterable

from ._resolutions_assemblees import NATURE_RESOLUTION, date_lue

__all__ = [
    "assemblees_incluses",
    "conservation_du_total",
    "objet_partage",
    "recouvrements",
]


def _cle_objet(acte: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(acte.get("numero") or "").strip(),
        str(acte.get("sous_numero") or "").strip(),
        str(acte.get("objet") or "").strip(),
    )


def _resolutions(actes: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [a for a in actes if str(a.get("nature") or "") == NATURE_RESOLUTION]


def objet_partage(
    actes: Iterable[dict[str, Any]],
) -> dict[tuple[str, str, str], set[str]]:
    porteurs: dict[tuple[str, str, str], set[str]] = {}
    for acte in _resolutions(actes):
        ag = str(acte.get("ag_id") or "")
        if not ag:
            continue
        cle = _cle_objet(acte)
        if not cle[0] and not cle[2]:
            continue
        porteurs.setdefault(cle, set()).add(ag)
    return porteurs


def _jeux_par_assemblee(
    porteurs: dict[tuple[str, str, str], set[str]],
) -> dict[str, set[tuple[str, str, str]]]:
    jeux: dict[str, set[tuple[str, str, str]]] = {}
    for cle, assemblees in porteurs.items():
        for ag in assemblees:
            jeux.setdefault(ag, set()).add(cle)
    return jeux


def recouvrements(actes: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    porteurs = objet_partage(actes)
    jeux = _jeux_par_assemblee(porteurs)

    trouves: list[dict[str, Any]] = []
    noms = sorted(jeux)
    for rang_gauche, gauche in enumerate(noms):
        for droite in noms[rang_gauche + 1:]:
            commun = jeux[gauche] & jeux[droite]
            if not commun:
                continue
            rangs = sorted(int(c[0]) for c in commun if c[0].isdigit())
            trouves.append({
                "assemblees": [gauche, droite],
                "objets_communs": len(commun),
                "rang_min": rangs[0] if rangs else None,
                "rang_max": rangs[-1] if rangs else None,
                "bloc_contigu": bool(rangs) and len(rangs) == rangs[-1] - rangs[0] + 1,
                "objets_portes_par_plus_de_deux": sum(
                    1 for c in commun if len(porteurs[c]) > 2),
                "dates_lues": [date_lue(gauche), date_lue(droite)],
            })
    trouves.sort(key=lambda r: (-r["objets_communs"], r["assemblees"]))
    return trouves


def assemblees_incluses(actes: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    jeux = _jeux_par_assemblee(objet_partage(actes))
    incluses: list[dict[str, Any]] = []
    for petite, jeu in sorted(jeux.items()):
        if not jeu:
            continue
        contenants = sorted(
            grande for grande, autre in jeux.items()
            if grande != petite and jeu <= autre)
        if contenants:
            incluses.append({
                "assemblee": petite,
                "objets": len(jeu),
                "contenue_dans": contenants,
            })
    return incluses


def conservation_du_total(actes: Iterable[dict[str, Any]]) -> dict[str, Any]:
    resolutions = _resolutions(actes)
    porteurs = objet_partage(actes)
    par_assemblee: dict[str, dict[str, int]] = {}
    partages = 0
    for acte in resolutions:
        ag = str(acte.get("ag_id") or "")
        entree = par_assemblee.setdefault(ag, {"actes": 0, "partages": 0})
        entree["actes"] += 1
        if len(porteurs.get(_cle_objet(acte), ())) > 1:
            entree["partages"] += 1
            partages += 1
    return {
        "actes": len(resolutions),
        "actes_partages": partages,
        "assemblees": len(par_assemblee),
        "assemblees_entierement_partagees": assemblees_incluses(actes),
        "recouvrements": recouvrements(actes),
        "par_assemblee": {ag: v for ag, v in sorted(par_assemblee.items())},
    }
