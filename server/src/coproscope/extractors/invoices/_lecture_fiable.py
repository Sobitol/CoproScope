# -*- coding: utf-8 -*-

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from ...modules import _marqueur_page

TOLERANCE_DE_FERMETURE = Decimal("0.05")

ENTETE_DE_SOURCE = "===== {libelle} ====="
LIBELLES_DES_SOURCES = ("NATIVE_TEXT", "OCR_TEXT", "DOCLING_MARKDOWN", "LAYOUT_JSON", "VISUAL_REVIEW")
LIBELLE_DU_NOM_DE_FICHIER = "FILENAME"

_BLANCS = r"[ \t]*"
_ENTETES_RE = re.compile(
    r"(?m)^=+" + _BLANCS + "(?:" + "|".join((*LIBELLES_DES_SOURCES, LIBELLE_DU_NOM_DE_FICHIER)) + ")" + _BLANCS + r"=+" + _BLANCS + "$"
)
_BLOC_NOM_DE_FICHIER_RE = re.compile(
    r"(?ms)^=+" + _BLANCS + LIBELLE_DU_NOM_DE_FICHIER + _BLANCS + r"=+" + _BLANCS + r"$.*?(?=^=+" + _BLANCS + r"[A-Z_]+(?: \d+)?"
    + _BLANCS + r"=+" + _BLANCS + r"$|\Z)"
)


def texte_a_du_contenu(texte: str) -> bool:
    sans_nom = _BLOC_NOM_DE_FICHIER_RE.sub("", texte or "")
    sans_charpente = _ENTETES_RE.sub("", _marqueur_page.sans_marqueurs(sans_nom))
    return any(caractere.isalnum() for caractere in sans_charpente)


def _decimal(valeur: str | None) -> Decimal | None:
    try:
        return Decimal(str(valeur)) if str(valeur or "").strip() else None
    except InvalidOperation:
        return None


def montants_ht_tva_fiables(ht: str, tva: str, ttc: str) -> bool:
    base, taxe, total = _decimal(ht), _decimal(tva), _decimal(ttc)
    if base is None or taxe is None or total is None or base == 0 or taxe == 0:
        return True
    if abs(taxe) < abs(base):
        return True
    return abs((base + taxe) - total) <= TOLERANCE_DE_FERMETURE
