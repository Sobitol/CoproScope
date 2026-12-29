from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .pdftraceops import PdfTextRect

VERSION_DU_SCHEMA = "coproscope.ocr_mots.v1"
VERSION_DE_LA_REGLE = "lot-a.1"
FACTEUR_DE_RENDU = 2
SUFFIXE_DES_MOTS = "ocr.mots.json"

GRANULARITE_MOT = "mot"
GRANULARITE_LIGNE = "ligne"
UNITE_POINTS = "pt"
UNITE_PIXELS = "px"

MOTEUR_TESSERACT = "tesseract_ocr"
MOTEUR_RAPIDOCR = "rapidocr"

IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "tif", "tiff", "bmp"}


@dataclass(frozen=True)
class MotLu(PdfTextRect):

    granularity: str = GRANULARITE_MOT
    confidence: float | None = None


@dataclass(frozen=True)
class PageRendue:

    index: int
    chemin: Path
    largeur: float
    hauteur: float
    unite: str
    rotation: int
    facteur: float


@dataclass(frozen=True)
class LectureDePage:

    id: str
    moteur: str
    version_du_moteur: str
    langues: tuple[str, ...]
    langues_absentes: tuple[str, ...]
    facteur_de_rendu: float
    version_de_la_regle: str
    texte: str
    mots: tuple[MotLu, ...]
    avec_positions: bool
    rectangles_ramenes: int = 0
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class PageLue:
    index: int
    largeur: float
    hauteur: float
    unite: str
    rotation: int
    lectures: tuple[LectureDePage, ...]


@dataclass(frozen=True)
class LectureDeDocument:

    moteur: str = ""
    pages: tuple[PageLue, ...] = ()
    texte_brut: str = ""
    notes: tuple[str, ...] = ()
    a_tourne: bool = True

    @property
    def texte(self) -> str:
        if not self.pages:
            return self.texte_brut
        parties = (lecture_retenue(page).texte.strip() if lecture_retenue(page) else "" for page in self.pages)
        return "\n\n".join(partie for partie in parties if partie)


def lecture_retenue(page: PageLue) -> LectureDePage | None:
    return page.lectures[0] if page.lectures else None


def en_lecture(retour: object) -> LectureDeDocument:
    if isinstance(retour, LectureDeDocument):
        return retour
    return LectureDeDocument(texte_brut=retour if isinstance(retour, str) else "")


def nombre_fini(valeur: object) -> float | None:
    try:
        nombre = float(valeur)
    except (TypeError, ValueError):
        return None
    return nombre if math.isfinite(nombre) else None


def _borne(valeur: float) -> float:
    return min(1.0, max(0.0, valeur))


def pixels_vers_fractions(
    boite: Sequence[float], largeur: float, hauteur: float, facteur: float
) -> tuple[float, float, float, float, bool]:
    plein_x = max(float(largeur) * float(facteur), 1.0)
    plein_y = max(float(hauteur) * float(facteur), 1.0)
    gauche, haut, droite, bas = (float(valeur) for valeur in boite)
    x0, y0, x1, y1 = gauche / plein_x, haut / plein_y, droite / plein_x, bas / plein_y
    marge_x, marge_y = 1.0 / plein_x, 1.0 / plein_y
    ramenee = x0 < -marge_x or y0 < -marge_y or x1 > 1.0 + marge_x or y1 > 1.0 + marge_y
    x0, y0, x1, y1 = _borne(x0), _borne(y0), _borne(x1), _borne(y1)
    x, y = round(x0, 6), round(y0, 6)
    return x, y, round(max(0.0, min(x1 - x0, 1.0 - x)), 6), round(max(0.0, min(y1 - y0, 1.0 - y)), 6), ramenee


def texte_des_mots(mots: Sequence[PdfTextRect]) -> str:
    morceaux: list[str] = []
    precedent: PdfTextRect | None = None
    for mot in mots:
        if precedent is not None:
            if mot.block != precedent.block:
                morceaux.append("\n\n")
            elif mot.line != precedent.line:
                morceaux.append("\n")
            else:
                morceaux.append(" ")
        morceaux.append(mot.text)
        precedent = mot
    return "".join(morceaux).strip()
