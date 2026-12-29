# -*- coding: utf-8 -*-
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import lecteur_etat
from .lecteur_etat import ECHELLE_PAR_DEFAUT, ECHELLES, MOTIFS, PieceInconnue, PieceNonAffichable

PIXELS_MAX = 24_000_000


class PageIndisponible(LookupError):
    pass


class EchelleRefusee(ValueError):
    pass


@dataclass(frozen=True)
class Image:
    octets: bytes
    largeur: int
    hauteur: int
    echelle: float


def image_de_page(instance: Any, doc_id: str, numero: int, echelle: float = ECHELLE_PAR_DEFAUT) -> Image:
    if echelle not in ECHELLES:
        raise EchelleRefusee(f"echelle {echelle!r} refusee; attendu l'une de {ECHELLES}")
    try:
        pymupdf, chemin = lecteur_etat._fichier_affichable(instance, doc_id)
    except PieceNonAffichable as refus:
        raise PageIndisponible(str(refus)) from None
    return _rendre(pymupdf, chemin, numero, echelle)


def _rendre(pymupdf: Any, chemin: Path, numero: int, echelle: float) -> Image:
    erreurs = lecteur_etat._erreurs_du_moteur(pymupdf)
    try:
        document = pymupdf.open(str(chemin))
    except erreurs:
        raise PageIndisponible(MOTIFS["abime"]) from None
    try:
        if not 1 <= numero <= document.page_count:
            raise PageIndisponible(f"La page {numero} n'existe pas : cette pièce compte {document.page_count} page(s).")
        page = document.load_page(numero - 1)
        reelle = _echelle_bornee(float(page.rect.width), float(page.rect.height), echelle)
        image = page.get_pixmap(matrix=pymupdf.Matrix(reelle, reelle), alpha=False)
        return Image(image.tobytes("png"), int(image.width), int(image.height), reelle)
    except erreurs:
        raise PageIndisponible(MOTIFS["abime"]) from None
    finally:
        document.close()


def _echelle_bornee(largeur: float, hauteur: float, demandee: float) -> float:
    def pixels(echelle: float) -> int:
        return math.ceil(largeur * echelle) * math.ceil(hauteur * echelle)

    if pixels(demandee) <= PIXELS_MAX:
        return demandee
    reelle = min(demandee, (PIXELS_MAX / max(largeur * hauteur, 1.0)) ** 0.5)
    while reelle > 0.01 and pixels(reelle) > PIXELS_MAX:
        reelle *= 0.98
    return reelle


__all__ = [
    "ECHELLES",
    "ECHELLE_PAR_DEFAUT",
    "EchelleRefusee",
    "Image",
    "PIXELS_MAX",
    "PageIndisponible",
    "PieceInconnue",
    "image_de_page",
]
