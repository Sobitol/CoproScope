from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ._mots_plies import porte_un_chiffre

__all__ = [
    "LETTRES_MIN_POUR_UN_DEBUT", "CARACTERES_MIN_POUR_UN_DEBUT_AVEC_CHIFFRE", "SeuilDeDebut", "SEUIL_DE_R0",
]

LETTRES_MIN_POUR_UN_DEBUT = 3
CARACTERES_MIN_POUR_UN_DEBUT_AVEC_CHIFFRE = 2


@dataclass(frozen=True)
class SeuilDeDebut:

    lettres: int = LETTRES_MIN_POUR_UN_DEBUT
    avec_chiffre: int = CARACTERES_MIN_POUR_UN_DEBUT_AVEC_CHIFFRE

    def __post_init__(self) -> None:
        for nom, valeur in (("lettres", self.lettres), ("avec_chiffre", self.avec_chiffre)):
            if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 1:
                raise ValueError(f"seuil de début de mot : « {nom} » doit être un entier d'au moins 1")
        if self.avec_chiffre > self.lettres:
            raise ValueError(
                "seuil de début de mot : le seuil d'un mot qui porte un chiffre ne dépasse pas celui d'un texte "
                f"({self.avec_chiffre} contre {self.lettres})"
            )

    def longueur_min(self, terme: str) -> int:
        return self.avec_chiffre if porte_un_chiffre(terme) else self.lettres

    @property
    def plancher(self) -> int:
        return min(self.lettres, self.avec_chiffre)

    def atteint_par(self, termes: Iterable[str]) -> bool:
        return any(len(terme) >= self.longueur_min(terme) for terme in termes)


SEUIL_DE_R0 = SeuilDeDebut()
