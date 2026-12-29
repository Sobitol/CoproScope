from __future__ import annotations

from collections import Counter

from ._lexique import est_un_lot_exclu
from ._mots import mots_de
from ._nombres import CORRIGEE, LUE, Nombre, est_numerique, lire

POIDS, TEXTE, VIDE = "poids", "texte", "vide"


def separer_la_base(entete: str) -> tuple[str, int | None]:
    texte = (entete or "").strip()
    if "/" in texte:
        gauche, _, droite = texte.rpartition("/")
        n = lire(droite.strip().strip(")").strip())
        if n and n.etat in (LUE, CORRIGEE) and n.denominateur is None and n.valeur and n.valeur >= 1:
            return gauche.strip().rstrip("(").strip(), n.valeur
        return texte, None
    mots = texte.split()
    for i, mot in enumerate(mots):
        if mots_de(mot) == ("sur",) and i + 1 < len(mots):
            n = lire(" ".join(mots[i + 1:]).strip(")"))
            if n and n.etat in (LUE, CORRIGEE) and n.denominateur is None and n.valeur and n.valeur >= 1:
                return " ".join(mots[:i]).rstrip("(").strip(), n.valeur
            break
    return texte, None


def genre_de_la_colonne(cellules: list[str]) -> str:
    gardees = [c for c in cellules if not est_un_lot_exclu(c)]
    if not gardees:
        return VIDE
    nombres = sum(1 for c in gardees if est_numerique(c))
    return POIDS if nombres * 2 >= len(gardees) else TEXTE


def fraction_par_lot(lectures: list[Nombre]) -> bool:
    dens = [n.denominateur for n in lectures if n is not None and n.denominateur is not None]
    if len(set(dens)) < 2:
        return False
    modal = Counter(dens).most_common(1)[0][1]
    return modal * 2 <= len(dens)
