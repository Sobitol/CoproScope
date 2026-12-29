from __future__ import annotations

import re
from dataclasses import dataclass

from ...modules._marqueur_page import MARQUEUR_RE
from ._lexique import est_une_etiquette_de_structure
from ._nombres import ILLISIBLE, est_numerique, est_un_tiret, lire

_COUPE_LARGE = re.compile(r"\t+| {2,}")
_ENTIERS = re.compile(r"\d+")


@dataclass(frozen=True)
class Ligne:
    page: int
    no: int
    pieces: tuple[str, ...]


def _est_une_cellule_de_nombre(morceau: str) -> bool:
    if morceau.rstrip().endswith((",", ";")):
        return False
    return est_numerique(morceau) or est_un_tiret(morceau)


def eclater(morceau: str) -> list[str]:
    parties = morceau.split(" ")
    if len(parties) < 2:
        return [morceau]
    if all(_est_une_cellule_de_nombre(p) for p in parties):
        return [morceau] if _se_lit_d_un_tenant(parties) else parties
    for i in range(1, len(parties)):
        if all(_est_une_cellule_de_nombre(p) for p in parties[i:]):
            etiquette = " ".join(parties[:i])
            if est_une_etiquette_de_structure(etiquette) and not _se_lit_d_un_tenant(parties[i:]):
                return [etiquette, *parties[i:]]
            break
    return [morceau]


def _se_lit_d_un_tenant(parties: list[str]) -> bool:
    if len(parties) < 2:
        return False
    n = lire(" ".join(parties))
    return n is not None and n.etat != ILLISIBLE


def pieces_d_une_ligne(texte: str) -> tuple[str, ...]:
    morceaux = [m.strip() for m in _COUPE_LARGE.split(texte.strip()) if m.strip()]
    if len(morceaux) == 1:
        return tuple(eclater(morceaux[0]))
    return tuple(morceaux)


def lignes_de_la_piece(texte: str) -> list[Ligne]:
    lignes: list[Ligne] = []
    page, debut = 1, 0
    morceaux: list[tuple[int, str]] = []
    for m in MARQUEUR_RE.finditer(texte or ""):
        morceaux.append((page, texte[debut:m.start()]))
        trouve = _ENTIERS.search(m.group())
        page = int(trouve.group()) if trouve else page
        debut = m.end()
    morceaux.append((page, (texte or "")[debut:]))
    for numero, contenu in morceaux:
        no = 0
        for brut in contenu.splitlines():
            pieces = pieces_d_une_ligne(brut)
            if pieces:
                no += 1
                lignes.append(Ligne(numero, no, pieces))
    return lignes
