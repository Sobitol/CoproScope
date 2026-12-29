# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass, field

from . import vocabulaire as v


@dataclass(frozen=True)
class EtatDeLAttendue:

    gardee: dict[str, str] = field(default_factory=dict)
    ecartees: tuple[dict[str, str], ...] = ()
    doublon: dict[str, str] = field(default_factory=dict)
    pile: tuple[dict[str, str], ...] = ()


def rejouer(lignes: list[dict[str, str]]) -> EtatDeLAttendue:
    pile: list[dict[str, str]] = []
    for ligne in lignes:
        if ligne["geste"] == v.GESTE_DEFAIT:
            pile = [l for l in pile if l["choix_id"] != ligne["designe"]]
        else:
            pile.append(ligne)
    derniere_par_piece: dict[tuple[str, str, str, str], tuple[int, dict[str, str]]] = {}
    for rang, ligne in enumerate(pile):
        if ligne["geste"] in (v.GESTE_ECARTE, v.GESTE_GARDE):
            derniere_par_piece[(ligne["doc_id"], ligne["passage_doc"], ligne["page_debut"], ligne["page_fin"])] = (rang, ligne)
    vivantes = sorted(derniere_par_piece.values(), key=lambda couple: couple[0])
    gardees = [ligne for _, ligne in vivantes if ligne["geste"] == v.GESTE_GARDE]
    gardee = gardees[-1] if gardees else {}
    ecartees = tuple(ligne for _, ligne in vivantes if ligne["geste"] == v.GESTE_ECARTE)
    doublons = [l for l in pile if l["geste"] in (v.GESTE_MEME_PIECE, v.GESTE_PIECES_DISTINCTES)]
    return EtatDeLAttendue(gardee=gardee, ecartees=ecartees, doublon=doublons[-1] if doublons else {}, pile=tuple(pile))
