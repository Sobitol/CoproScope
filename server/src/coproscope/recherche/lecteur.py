from __future__ import annotations

from dataclasses import dataclass
from typing import Any

CONSEIL_SYNDICAL = "conseil_syndical"


@dataclass(frozen=True)
class Lecteur:

    public: str
    identifiant: str


LECTEUR_CONSEIL_SYNDICAL = Lecteur(CONSEIL_SYNDICAL, CONSEIL_SYNDICAL)


def lecteur_du_serveur(requete: Any = None) -> Lecteur:
    return LECTEUR_CONSEIL_SYNDICAL
