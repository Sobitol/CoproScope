from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Sequence

GRANULARITE_MOT = "mot"
GRANULARITE_LIGNE = "ligne"
GRANULARITES = (GRANULARITE_MOT, GRANULARITE_LIGNE)

PREFIXE_ABSENT = "moyen absent de ce poste : "
PREFIXE_NON_UTILISABLE = "moyen non utilisable sur ce poste : "

ROLE_TITRE = "titre"
ROLE_TEXTE = "texte"
ROLE_LISTE = "liste"
ROLE_TABLEAU = "tableau"
ROLE_EN_TETE_OU_LOGO = "en_tete_ou_logo"
ROLE_PIED_DE_PAGE = "pied_de_page"
ROLE_SIGNATURE = "signature"
ROLE_FIGURE = "figure"
ROLE_LEGENDE = "legende"
ROLE_NOTE_DE_BAS_DE_PAGE = "note_de_bas_de_page"
ROLE_FORMULE = "formule"
ROLES_CONNUS = frozenset({
    ROLE_TITRE, ROLE_TEXTE, ROLE_LISTE, ROLE_TABLEAU, ROLE_EN_TETE_OU_LOGO, ROLE_PIED_DE_PAGE, ROLE_SIGNATURE,
    ROLE_FIGURE, ROLE_LEGENDE, ROLE_NOTE_DE_BAS_DE_PAGE, ROLE_FORMULE,
})
ROLE_NON_ETABLI = "role_non_etabli"

_TOLERANCE = 1e-6


class MoyenAbsent(RuntimeError):
    pass


class MoyenNonLocal(RuntimeError):
    pass


class CadreHorsImage(ValueError):
    pass


@dataclass(frozen=True)
class Rectangle:

    x: float
    y: float
    largeur: float
    hauteur: float

    def __post_init__(self) -> None:
        valeurs = (self.x, self.y, self.largeur, self.hauteur)
        if any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) for v in valeurs):
            raise ValueError("un rectangle porte quatre nombres finis")
        if min(valeurs) < -_TOLERANCE or self.x + self.largeur > 1 + _TOLERANCE or self.y + self.hauteur > 1 + _TOLERANCE:
            raise CadreHorsImage("rectangle hors de la page")

    def en_points(self, largeur_page_pt: float, hauteur_page_pt: float) -> tuple[float, float, float, float]:
        return (
            round(self.x * largeur_page_pt, 6),
            round(self.y * hauteur_page_pt, 6),
            round(self.largeur * largeur_page_pt, 6),
            round(self.hauteur * hauteur_page_pt, 6),
        )


def _r(valeur: float) -> float:
    return round(max(0.0, valeur), 6)


def rectangle_englobant(rectangles: Sequence[Rectangle]) -> Rectangle:
    if not rectangles:
        raise ValueError("un rectangle englobant demande au moins un rectangle")
    x0, y0 = min(r.x for r in rectangles), min(r.y for r in rectangles)
    x1, y1 = max(r.x + r.largeur for r in rectangles), max(r.y + r.hauteur for r in rectangles)
    return Rectangle(_r(x0), _r(y0), _r(min(1.0, x1) - _r(x0)), _r(min(1.0, y1) - _r(y0)))


def pixels_vers_page(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    *,
    largeur_image_px: float,
    hauteur_image_px: float,
    cadre_du_rendu: Rectangle | None = None,
) -> Rectangle:
    if not (largeur_image_px > 0 and hauteur_image_px > 0):
        raise ValueError("la taille de l'image doit etre positive")
    cadre = cadre_du_rendu or Rectangle(0.0, 0.0, 1.0, 1.0)
    bornes = (x0, y0, x1, y1)
    if any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) for v in bornes):
        raise CadreHorsImage("cadre non numerique")
    marge = 1e-6 * (largeur_image_px + hauteur_image_px)
    if not (x1 > x0 and y1 > y0):
        raise CadreHorsImage("cadre vide ou dont un coin est inverse")
    if x0 < -marge or y0 < -marge or x1 > largeur_image_px + marge or y1 > hauteur_image_px + marge:
        raise CadreHorsImage("cadre hors de l'image")
    fx0, fx1 = max(0.0, x0) / largeur_image_px, min(float(largeur_image_px), x1) / largeur_image_px
    fy0, fy1 = max(0.0, y0) / hauteur_image_px, min(float(hauteur_image_px), y1) / hauteur_image_px
    return Rectangle(
        round(cadre.x + fx0 * cadre.largeur, 6),
        round(cadre.y + fy0 * cadre.hauteur, 6),
        round((fx1 - fx0) * cadre.largeur, 6),
        round((fy1 - fy0) * cadre.hauteur, 6),
    )


def taille_attendue_du_rendu(largeur_page_pt: float, hauteur_page_pt: float, resolution_dpi: float) -> tuple[int, int]:
    return round(largeur_page_pt * resolution_dpi / 72.0), round(hauteur_page_pt * resolution_dpi / 72.0)


def rendu_coherent(taille_image_px: tuple[int, int], taille_page_pt: tuple[float, float], resolution_dpi: float,
                   tolerance_px: int = 2) -> bool:
    attendue = taille_attendue_du_rendu(taille_page_pt[0], taille_page_pt[1], resolution_dpi)
    return all(abs(a - b) <= tolerance_px for a, b in zip(attendue, taille_image_px))


def taille_de_l_image_png(chemin: Any) -> tuple[int, int]:
    with open(chemin, "rb") as fichier:
        debut = fichier.read(24)
    if len(debut) < 24 or debut[:8] != b"\x89PNG\r\n\x1a\n" or debut[12:16] != b"IHDR":
        raise ValueError("ce fichier n'est pas une image PNG lisible")
    largeur, hauteur = int.from_bytes(debut[16:20], "big"), int.from_bytes(debut[20:24], "big")
    if largeur <= 0 or hauteur <= 0:
        raise ValueError("image PNG sans taille")
    return largeur, hauteur


@dataclass(frozen=True)
class MotLu:

    texte: str
    rectangle: Rectangle
    bloc: int = 0
    ligne: int = 0
    rang: int = 0
    granularite: str = GRANULARITE_MOT
    confiance: float | None = None

    def __post_init__(self) -> None:
        if self.granularite not in GRANULARITES:
            raise ValueError("granularite inconnue : %r" % (self.granularite,))
        if not self.texte.strip():
            raise ValueError("un mot lu porte du texte")
        if self.confiance is not None and not (0.0 <= self.confiance <= 1.0):
            raise ValueError("une confiance est un nombre entre 0 et 1, ou rien")


def texte_depuis_mots(mots: Sequence[MotLu]) -> str:
    sortie: list[str] = []
    precedent: MotLu | None = None
    for mot in mots:
        if precedent is not None:
            sortie.append("\n\n" if mot.bloc != precedent.bloc else "\n" if mot.ligne != precedent.ligne else " ")
        sortie.append(mot.texte)
        precedent = mot
    return "".join(sortie)


@dataclass(frozen=True)
class Lecture:

    moyen: str
    version_outil: str
    version_regle: str
    page_index: int
    texte: str
    mots: tuple[MotLu, ...] = ()
    langues: tuple[str, ...] = ()
    resolution_dpi: float | None = None
    notes: tuple[str, ...] = ()
    tronquee: bool = False
    local: bool = True
    reglages: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if self.mots and self.texte != texte_depuis_mots(self.mots):
            raise ValueError("le texte et les positions ne peuvent pas diverger")
        if self.page_index < 0:
            raise ValueError("un index de page est positif")
        if self.tronquee and not self.notes:
            raise ValueError("une lecture tronquee le dit dans ses notes")
        if not isinstance(self.reglages, tuple) or not all(
                isinstance(couple, tuple) and len(couple) == 2 and all(isinstance(t, str) for t in couple) and couple[0]
                for couple in self.reglages):
            raise ValueError("les reglages sont un tuple de couples (nom, valeur) de textes, le nom n'est pas vide")
        if len({nom for nom, _ in self.reglages}) != len(self.reglages):
            raise ValueError("un reglage ne se dit qu'une fois")


@dataclass(frozen=True)
class Zone:

    role: str
    page_index: int
    rectangle: Rectangle
    score: float
    etiquette_brute: str = ""
    score_minimal: float = 0.0
    nb_mots: int = 0
    premier_mot: int = 0
    dernier_mot: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.role, str) or (self.role not in ROLES_CONNUS and self.role != ROLE_NON_ETABLI):
            raise ValueError("un role de zone est de la liste fermee ou %r : %r" % (ROLE_NON_ETABLI, self.role))


class MoyenDeLecture(ABC):

    nom: str = ""
    local: bool = True
    version_regle: str = ""

    @abstractmethod
    def disponible(self) -> tuple[bool, str]:
        pass

    def version_outil(self) -> str:
        return ""

    def identite(self) -> dict[str, Any]:
        return {"nom": self.nom, "version": self.version_outil(), "local": self.local is True}


def exiger_local(moyen: Any) -> None:
    if getattr(moyen, "local", False) is not True:
        raise MoyenNonLocal("le moyen « %s » ne se declare pas local : aucune image ne quitte le poste"
                            % (getattr(moyen, "nom", "") or type(moyen).__name__))
