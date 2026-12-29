from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ._mots import mots_de, ne_porte_que, porte_un_mot
from ._nombres import GLYPHES

AVANT_LE_NUMERO = ("lot", "lots", "n", "no", "numero", "numeros")
LIAISON_DE_LISTE = ("et",)
LIAISON_DE_PLAGE = ("a", "au")
PAIRS = ("pair", "pairs")
IMPAIRS = ("impair", "impairs")
TAILLE_MAX = 3000

_ELEMENT = re.compile(r"[^\W_]+|[^\w\s]", re.UNICODE)


@dataclass(frozen=True)
class DesignationDeLots:
    lots: tuple[str, ...]
    motif: str | None = None


def _est_un_trait(c: str) -> bool:
    return unicodedata.category(c) == "Pd" or "MINUS" in unicodedata.name(c, "")


def ressemble_a_un_numero_de_lot(texte: str) -> bool:
    elements = _ELEMENT.findall(texte or "")
    mots_alnum = [e for e in elements if e[0].isalnum()]
    if not mots_alnum:
        return False
    i = 0
    if mots_alnum[0].isalpha() and porte_un_mot(mots_alnum[0], AVANT_LE_NUMERO) and len(mots_alnum) > 1:
        i = 1
    premier = mots_alnum[i]
    return any(c in "0123456789" for c in premier) and len(premier) <= 8


def lire_les_lots(texte: str) -> DesignationDeLots:
    elements = _ELEMENT.findall(texte or "")
    nombres, parite, seps = [], None, []
    for e in elements:
        if e[0].isdigit() and all(c in "0123456789" for c in e):
            nombres.append(("n", e))
        elif e[0].isalnum():
            if any(c in "0123456789" for c in e) or e in GLYPHES:
                return DesignationDeLots((), "numero_de_lot_avec_une_lettre")
            if ne_porte_que(e, AVANT_LE_NUMERO) and not nombres:
                continue
            if porte_un_mot(e, LIAISON_DE_LISTE):
                nombres.append(("sep", "liste"))
            elif porte_un_mot(e, LIAISON_DE_PLAGE):
                nombres.append(("sep", "plage"))
            elif porte_un_mot(e, PAIRS) or porte_un_mot(e, IMPAIRS):
                voulue = "pairs" if porte_un_mot(e, PAIRS) else "impairs"
                if parite not in (None, voulue):
                    return DesignationDeLots((), "regle_de_parite_contradictoire")
                parite = voulue
            else:
                return DesignationDeLots((), "mot_inconnu_dans_le_numero_de_lot")
        elif e in ",;":
            nombres.append(("sep", "liste"))
        elif len(e) == 1 and _est_un_trait(e):
            nombres.append(("sep", "plage"))
        elif e in "()[]°.:":
            continue
        else:
            return DesignationDeLots((), "signe_inconnu_dans_le_numero_de_lot")
    return _etendre(nombres, parite)


def _etendre(suite, parite) -> DesignationDeLots:
    if not any(kind == "n" for kind, _ in suite):
        return DesignationDeLots((), "numero_de_lot_absent")
    if any(a[0] == b[0] for a, b in zip(suite, suite[1:])) or suite[0][0] != "n" or suite[-1][0] != "n":
        return DesignationDeLots((), "numero_de_lot_incomplet")
    nombres = [v for kind, v in suite if kind == "n"]
    liaisons = [v for kind, v in suite if kind == "sep"]
    lots, k, avec_plage = [], 0, False
    while k < len(nombres):
        if k < len(liaisons) and liaisons[k] == "plage":
            debut, fin = nombres[k], nombres[k + 1]
            avec_plage = True
            if (len(debut) > 1 and debut[0] == "0") or (len(fin) > 1 and fin[0] == "0"):
                return DesignationDeLots((), "plage_de_numeros_a_zero_de_tete")
            a, b = int(debut), int(fin)
            if b < a or b - a >= TAILLE_MAX:
                return DesignationDeLots((), "plage_inversee_ou_trop_longue")
            lots.extend(str(x) for x in range(a, b + 1) if _de_parite(x, parite))
            k += 2
        else:
            lots.append(nombres[k])
            k += 1
        if k < len(nombres) and liaisons[k - 1] != "liste":
            return DesignationDeLots((), "plages_enchainees")
    if parite is not None and not avec_plage:
        return DesignationDeLots((), "regle_de_parite_sans_plage")
    if not lots:
        return DesignationDeLots((), "plage_sans_lot")
    if len(set(lots)) != len(lots):
        return DesignationDeLots((), "lot_repete_dans_la_designation")
    return DesignationDeLots(tuple(lots))


def _de_parite(k: int, parite) -> bool:
    return parite is None or (k % 2 == 0) == (parite == "pairs")
