# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from . import disposition_store

CROISSANT, DECROISSANT, SANS_TRI = "croissant", "decroissant", ""

TRI_NON_GARDE = ("Le tri choisi n'est pas gardé : le coffre local de cette copropriété n'est pas déclaré dans sa "
                 "configuration, ou refuse l'écriture.")


@dataclass(frozen=True)
class Tri:
    colonne: str = ""
    sens: str = SANS_TRI

    @property
    def actif(self) -> bool:
        return bool(self.colonne) and self.sens in (CROISSANT, DECROISSANT)


def tri_suivant(courant: Tri, colonne: str) -> Tri:
    if courant.colonne != colonne or not courant.actif:
        return Tri(colonne, CROISSANT)
    if courant.sens == CROISSANT:
        return Tri(colonne, DECROISSANT)
    return Tri("", SANS_TRI)


def lire_tri(instance: Any, ecran: str, colonnes: Iterable[str], defaut: Tri) -> Tri:
    garde = disposition_store.lire_tri(instance, ecran).tri
    if garde is None:
        return defaut
    tri = Tri(garde["colonne"], garde["sens"])
    if not tri.colonne and tri.sens == SANS_TRI:
        return tri
    return tri if tri.colonne in set(colonnes) and tri.actif else defaut


def garder_tri(instance: Any, ecran: str, tri: Tri) -> bool:
    try:
        disposition_store.garder_tri(instance, ecran, tri.colonne, tri.sens)
    except disposition_store.DispositionNonGardee:
        return False
    return True
