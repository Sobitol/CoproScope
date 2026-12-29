from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from typing import Any

from .. import acces
from ..declarations import ILLISIBLE, LUE, Etat, Fiche
from ..lecteur import Lecteur


def lire_la_liste(fiches: Callable[[], Sequence[Fiche]]) -> Callable[[Any, Lecteur], tuple[Etat, Sequence[Fiche]]]:
    def lire(instance: Any, lecteur: Lecteur) -> tuple[Etat, Sequence[Fiche]]:
        try:
            acces.exiger_une_regle(lecteur)
        except acces.AucuneRegleDAcces as erreur:
            return Etat(ILLISIBLE, str(erreur)), []
        return Etat(LUE), fiches()

    return lire


def empreinte_de_la_liste(fiches: Callable[[], Sequence[Fiche]]) -> Callable[[Any], str]:
    def empreinte(instance: Any) -> str:
        condense = hashlib.blake2b(digest_size=8)
        for fiche in fiches():
            condense.update(("%s\x1f%s\x1f%s\x1e" % (fiche.cle, fiche.libelle, fiche.detail)).encode("utf-8"))
        return condense.hexdigest()

    return empreinte
