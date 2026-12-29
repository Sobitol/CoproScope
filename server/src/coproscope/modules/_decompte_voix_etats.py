from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

ETAT_ADOPTEE_CONFIRMEE = "ADOPTEE_CONFIRMEE"

ETAT_REJET_CONFIRME = "REJET_CONFIRME"

ETAT_PASSERELLE_25_1_REQUISE = "PASSERELLE_25_1_REQUISE"

ETAT_PASSERELLE_25_1_NON_OUVERTE = "PASSERELLE_25_1_NON_OUVERTE"

ETAT_DECOMPTE_INSUFFISANT = "ADOPTEE_MAIS_DECOMPTE_INSUFFISANT"

ETAT_ISSUE_CONTREDITE = "ISSUE_CONTREDITE"

ETAT_DECOMPTE_INCOHERENT = "DECOMPTE_INCOHERENT"

ETAT_DECOMPTE_ILLISIBLE = "DECOMPTE_ILLISIBLE"

ETAT_ASSIETTE_INDETERMINEE = "ASSIETTE_INDETERMINEE"

ETAT_SANS_VOTE = "SANS_VOTE_ENONCE"

ETAT_DECOMPTE_ABSENT = "DECOMPTE_ABSENT"


@dataclass
class Verdict:

    etat: str
    assiette: Optional[str] = None
    base_retenue: Optional[int] = None
    seuil_requis: Optional[int] = None
    voix_pour: Optional[int] = None
    pourcentage: Optional[float] = None
    motif: str = ""
    constats: list = field(default_factory=list)
    sources: tuple = ()
    denominateur_ecrit: Optional[int] = None

    @property
    def affichable(self) -> bool:

        return self.pourcentage is not None
