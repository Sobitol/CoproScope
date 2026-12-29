from __future__ import annotations

from ._nombres import CORRIGEE, ILLISIBLE, INCERTAINE, LUE, Nombre

TEXTE_MAX = 200


def cellule(n: Nombre | None, base: int | None, alignement_prouve: bool = True) -> dict:
    if n is None or n.etat == ILLISIBLE or n.valeur is None or n.texte is None or len(n.texte) > TEXTE_MAX:
        return {"etat": ILLISIBLE}
    c = {"etat": n.etat, "texte_lu": n.texte, "valeur": n.valeur}
    if n.normalisation:
        c["normalisation"] = [list(p) for p in n.normalisation]
    if n.denominateur is not None:
        c["denominateur"] = n.denominateur
        if n.etat in (LUE, CORRIGEE) and n.denominateur != base:
            c["etat"] = INCERTAINE
    if not alignement_prouve and c["etat"] in (LUE, CORRIGEE):
        c["etat"] = INCERTAINE
    return c
