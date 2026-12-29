from __future__ import annotations

import re
from dataclasses import dataclass

CLOTURE_RE = re.compile(
    r"(?:cette\s+r[ée]solution\s+est"
    r"|est\s+(?:adopt[ée]e|rejet[ée]e|refus[ée]e|approuv[ée]e)\b"
    r"|r[ée]solution\s+(?:adopt[ée]e|rejet[ée]e))",
    re.IGNORECASE,
)

VOIX_RE = re.compile(
    r"(?:ont\s+vot[ée]s?\s+(?:pour|contre)"
    r"|se\s+sont\s+abstenus?"
    r"|voix\s+(?:pour|contre)"
    r"|nombre\s+de\s+voix)",
    re.IGNORECASE,
)

ETAT_CONSTATEE = "CONSTATEE"
ETAT_PROJETEE = "PROJETEE"
ETAT_ILLISIBLE = "ILLISIBLE"
ETAT_INDETERMINE = "INDETERMINE"

SEUIL_COUCHE_TEXTE = 50


@dataclass(frozen=True)
class Nature:

    etat: str
    clotures: int
    decomptes: int
    caracteres: int
    signature_numerotation: str = ""

    @property
    def porte_des_votes(self) -> bool:
        return self.clotures > 0 or self.decomptes > 0

    def __str__(self) -> str:
        return (
            f"{self.etat} (clotures={self.clotures}, voix={self.decomptes}, "
            f"caracteres={self.caracteres})"
        )


def nature_du_document(pages: list[str], signature: object | None = None) -> Nature:
    texte = "\n".join(pages)
    caracteres = len(texte.strip())
    if caracteres < SEUIL_COUCHE_TEXTE:
        return Nature(ETAT_ILLISIBLE, 0, 0, caracteres)
    clotures = len(CLOTURE_RE.findall(texte))
    decomptes = len(VOIX_RE.findall(texte))
    signature_lisible = str(signature) if signature else ""
    if _rapporte_des_votes(clotures, signature):
        return Nature(ETAT_CONSTATEE, clotures, decomptes, caracteres, signature_lisible)
    if signature is not None:
        return Nature(ETAT_PROJETEE, clotures, decomptes, caracteres, signature_lisible)
    return Nature(ETAT_INDETERMINE, clotures, decomptes, caracteres)


PART_MINIMALE = 5
CLOTURES_MINIMALES = 3


def _rapporte_des_votes(clotures: int, signature: object | None) -> bool:
    if clotures < CLOTURES_MINIMALES:
        return False
    portee = getattr(signature, "portee", 0) or 0
    if not portee:
        return True
    return clotures * PART_MINIMALE >= portee
