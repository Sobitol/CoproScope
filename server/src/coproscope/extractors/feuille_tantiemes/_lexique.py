from __future__ import annotations

from ._mots import mots_de, ne_porte_que, porte_un_mot
from ._nombres import est_un_tiret

TOTAL = ("total", "totaux")
REPORT = ("report", "reports", "reporter")
GENERAL = ("general", "generale", "generaux")
DE_PAGE = ("page", "pages")
CUMUL = ("cumul", "cumule", "cumules", "cumulee")
LOT = ("lot", "lots")
NUMERO = ("n", "no", "numero", "numeros")
SOUS = ("sous",)
EXCLU = ("neant", "aucun", "aucune", "exclu", "exclue", "exclus")

MOTS_DE_L_ETIQUETTE_MAX = 6


def est_une_etiquette_de_structure(texte: str) -> bool:
    lus = mots_de(texte)
    return 0 < len(lus) <= MOTS_DE_L_ETIQUETTE_MAX and (porte_un_mot(texte, TOTAL) or porte_un_mot(texte, REPORT))


def est_un_titre_de_lot(texte: str) -> bool:
    lus = mots_de(texte)
    if not 0 < len(lus) <= 4:
        return False
    return porte_un_mot(texte, LOT) or ne_porte_que(texte, NUMERO)


def est_un_lot_exclu(texte: str) -> bool:
    return est_un_tiret(texte) or ne_porte_que(texte, EXCLU)
