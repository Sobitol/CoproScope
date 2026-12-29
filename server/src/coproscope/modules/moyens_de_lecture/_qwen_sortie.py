from __future__ import annotations

import ast
import json
import math
import re
from dataclasses import dataclass
from typing import Any

from .contrat import CadreHorsImage, Rectangle, pixels_vers_page

CONVENTION_PIXELS_DE_L_IMAGE_VUE = "pixels_de_l_image_vue"
CONVENTION_RELATIF_1000 = "relatif_1000"
CONVENTIONS = (CONVENTION_PIXELS_DE_L_IMAGE_VUE, CONVENTION_RELATIF_1000)
ECHELLE_RELATIVE = 1000
REPERE_NON_ETABLI = "repère des cadres non établi"

CLE_DU_CADRE = "bbox_2d"
CLES_DU_TEXTE = ("text_content", "text")

FORME_JSON = "json"
FORME_LITTERALE = "litterale_python"
FORME_TEXTE_LIBRE = "texte_libre"
FORME_INCONNUE = "forme_inconnue"

_CLOTURE = re.compile(r"^```[A-Za-z0-9_-]*[ \t]*\r?\n?(?P<corps>.*?)(?:```[ \t]*)?$", re.DOTALL)


@dataclass(frozen=True)
class ElementLu:

    texte: str
    rectangle: Rectangle | None


@dataclass(frozen=True)
class AnalyseDeLaSortie:
    forme: str
    elements: tuple[ElementLu, ...] = ()
    refus: tuple[str, ...] = ()
    tronquee: bool = False
    texte_libre: str = ""


def nettoyer_le_texte(texte: str) -> str:
    return " ".join(str(texte).split())


def _charger(morceau: str) -> tuple[Any, str] | None:
    try:
        return json.loads(morceau), FORME_JSON
    except (ValueError, RecursionError):
        pass
    try:
        return ast.literal_eval(morceau), FORME_LITTERALE
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None


def _lire_la_structure(corps: str) -> tuple[Any, str, bool] | None:
    resultat = _charger(corps)
    if resultat is not None:
        return resultat[0], resultat[1], False
    if corps.startswith("["):
        fin = corps.rfind("}")
        if fin > 0:
            resultat = _charger(corps[: fin + 1] + "]")
            if resultat is not None:
                return resultat[0], resultat[1], True
    return None


def _est_un_nombre(valeur: Any) -> bool:
    return isinstance(valeur, (int, float)) and not isinstance(valeur, bool) and math.isfinite(valeur)


def analyser_la_sortie(
    brut: str,
    *,
    convention: str | None = None,
    taille_vue: tuple[int, int] | None = None,
    cadre_du_rendu: Rectangle | None = None,
) -> AnalyseDeLaSortie:
    if convention is not None and convention not in CONVENTIONS:
        raise ValueError("convention de cadres inconnue : %r" % (convention,))
    texte = (brut or "").strip()
    if not texte:
        return AnalyseDeLaSortie(forme=FORME_TEXTE_LIBRE)
    cloture = _CLOTURE.match(texte) if texte.startswith("```") else None
    corps = (cloture.group("corps") if cloture else texte).strip()
    if not corps.startswith(("[", "{")):
        return AnalyseDeLaSortie(forme=FORME_TEXTE_LIBRE, texte_libre=texte)
    lue = _lire_la_structure(corps)
    if lue is None:
        return AnalyseDeLaSortie(forme=FORME_INCONNUE, refus=("sortie structurée illisible",))
    valeur, forme, tronquee = lue
    if isinstance(valeur, dict) and CLE_DU_CADRE in valeur:
        valeur = [valeur]
    if not isinstance(valeur, list):
        return AnalyseDeLaSortie(forme=FORME_INCONNUE, refus=("la sortie n'est pas une liste d'éléments",))
    elements: list[ElementLu] = []
    refus: list[str] = []
    for rang, item in enumerate(valeur, start=1):
        element, raison = _lire_un_element(item, convention, taille_vue, cadre_du_rendu)
        if element is not None:
            elements.append(element)
        else:
            refus.append("élément %d : %s" % (rang, raison))
    return AnalyseDeLaSortie(forme=forme, elements=tuple(elements), refus=tuple(refus), tronquee=tronquee)


def _lire_un_element(item: Any, convention: str | None, taille_vue: tuple[int, int] | None,
                     cadre_du_rendu: Rectangle | None) -> tuple[ElementLu | None, str]:
    if not isinstance(item, dict):
        return None, "forme non reconnue"
    cadre = item.get(CLE_DU_CADRE)
    if not isinstance(cadre, (list, tuple)) or len(cadre) != 4 or not all(_est_un_nombre(v) for v in cadre):
        return None, "cadre absent ou mal formé"
    brut = next((item[cle] for cle in CLES_DU_TEXTE if isinstance(item.get(cle), str)), None)
    texte = nettoyer_le_texte(brut) if brut is not None else ""
    if not texte:
        return None, "texte absent ou vide"
    if convention is None:
        return ElementLu(texte=texte, rectangle=None), ""
    if convention == CONVENTION_RELATIF_1000:
        largeur, hauteur = ECHELLE_RELATIVE, ECHELLE_RELATIVE
    elif taille_vue is None:
        return None, "taille de l'image vue par le modèle inconnue : le cadre ne peut pas être placé"
    else:
        largeur, hauteur = taille_vue
    try:
        rectangle = pixels_vers_page(*cadre, largeur_image_px=largeur, hauteur_image_px=hauteur,
                                     cadre_du_rendu=cadre_du_rendu)
    except CadreHorsImage as exc:
        return None, str(exc)
    return ElementLu(texte=texte, rectangle=rectangle), ""
