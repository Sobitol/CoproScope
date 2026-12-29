# -*- coding: utf-8 -*-
from __future__ import annotations

import errno

PAS_DE_RESEAU = "pas_de_reseau"
EMPREINTE_DIFFERENTE = "empreinte_differente"
REFUS_DE_WINDOWS = "refus_de_windows"
TROP_LONG = "trop_long"
PLACE_MANQUANTE = "place_manquante"
AUTRE = "autre"
GENRES = (PAS_DE_RESEAU, EMPREINTE_DIFFERENTE, REFUS_DE_WINDOWS, TROP_LONG, PLACE_MANQUANTE, AUTRE)

_DISQUE_PLEIN = (39, 112)
_REFUS = (5, 225, 740, 1223, 4551)


class Echec(Exception):
    def __init__(self, genre: str) -> None:
        super().__init__(genre)
        self.genre = genre


def genre_d_une_erreur(erreur: OSError) -> str:
    code = getattr(erreur, "winerror", None)
    if erreur.errno == errno.ENOSPC or code in _DISQUE_PLEIN:
        return PLACE_MANQUANTE
    if isinstance(erreur, PermissionError) or code in _REFUS:
        return REFUS_DE_WINDOWS
    return AUTRE
