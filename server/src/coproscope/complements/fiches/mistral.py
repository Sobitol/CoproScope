# -*- coding: utf-8 -*-
from __future__ import annotations

from ..fiche import ABSENT, AVenir, Contexte, Etat, Fiche


def reconnaitre(contexte: Contexte) -> Etat:
    return Etat(ABSENT)


FICHE = Fiche(
    identifiant="mistral",
    nom="Assistant Mistral",
    phrase="Poser vos questions à un assistant.",
    editeur="non relu",
    licence="non relue",
    source="",
    poids="non mesuré",
    reconnaitre=reconnaitre,
    voie=AVenir("Nous n'avons pas encore vérifié qu'il ne peut pas lire vos fichiers."),
)
