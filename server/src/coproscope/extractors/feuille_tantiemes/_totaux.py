from __future__ import annotations

from ._lexique import CUMUL, DE_PAGE, GENERAL, REPORT, SOUS
from ._mots import porte_un_mot
from ._tableaux import Rangee, Structure, Tableau

NON_DITE = "portee_non_dite"


def aligner(cellules: tuple[str, ...], genres: list[str], poids: str = "poids") -> list[int] | None:
    if len(cellules) == len(genres):
        return list(range(1, len(genres) + 1))
    rangs = [i + 1 for i, g in enumerate(genres) if g == poids]
    return rangs if rangs and len(cellules) == len(rangs) else None


def region(t: Tableau, k: int, nombre_de_tableaux: int, place: int):
    s = t.elements[k]
    assert isinstance(s, Structure)
    avant = [i for i in range(k) if isinstance(t.elements[i], Rangee)]
    if porte_un_mot(s.etiquette, REPORT) or porte_un_mot(s.etiquette, CUMUL):
        return ("tableau", avant) if place == 0 and avant else NON_DITE
    if porte_un_mot(s.etiquette, DE_PAGE):
        rangees = [i for i in avant if t.elements[i].page == s.page]
        return ("tableau", rangees) if rangees else NON_DITE
    if porte_un_mot(s.etiquette, SOUS):
        derniere = max([i for i in range(k) if isinstance(t.elements[i], Structure)], default=-1)
        rangees = [i for i in avant if i > derniere]
        return ("tableau", rangees) if rangees else NON_DITE
    en_fin = not any(isinstance(e, Rangee) for e in t.elements[k + 1:])
    if not en_fin or not avant:
        return NON_DITE
    if nombre_de_tableaux == 1:
        return "cle", avant
    if place == nombre_de_tableaux - 1 and porte_un_mot(s.etiquette, GENERAL):
        return "cle", avant
    return "tableau", avant
