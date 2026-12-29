from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

__all__ = [
    "MontantIllisible",
    "montant_normalise",
    "montant_decimal",
    "montant_lisible",
    "taux_normalise",
    "est_canonique",
    "sql_reel",
    "sql_taux",
]


class MontantIllisible(ValueError):

    def __init__(self, valeur: object, motif: str) -> None:
        self.valeur = valeur
        self.motif = motif
        super().__init__(
            f"montant illisible {valeur!r}: {motif}. Un montant qu'on ne sait "
            "pas lire est un fait a nommer, pas un nombre a inventer."
        )


_BLANCS = " \u00a0\u202f\u2009\u2007\u2008\u2005\t"

_MONNAIES = ("EUROS", "EURO", "EUR", "€")

_GROUPES_BLANCS = re.compile(r"^\d{1,3}(?: \d{3})+(?:[.,]\d+)?$")

_GROUPES = "^\\d{{1,3}}(?:\\{sep}\\d{{3}})+$"

_GROUPES_ET_DECIMALES = "^\\d{{1,3}}(?:\\{mille}\\d{{3}})+\\{dec}\\d+$"

_CANONIQUE = re.compile(r"^-?\d+\.\d\d$")


def _refus(valeur: object, motif: str) -> None:
    raise MontantIllisible(valeur, motif)


def _sans_monnaie(texte: str) -> str:
    reste = texte
    for mot in _MONNAIES:
        reste = re.sub(re.escape(mot), " ", reste, flags=re.IGNORECASE)
    return reste


def _decimal_depuis_chiffres(brut: str, valeur: object) -> Decimal:
    a_point = "." in brut
    a_virgule = "," in brut

    if a_point and a_virgule:
        dec = "." if brut.rfind(".") > brut.rfind(",") else ","
        mille = "," if dec == "." else "."
        if not re.match(_GROUPES_ET_DECIMALES.format(mille=mille, dec=dec), brut):
            _refus(
                valeur,
                "deux separateurs sans groupement regulier des milliers",
            )
        return Decimal(brut.replace(mille, "").replace(dec, "."))

    if not a_point and not a_virgule:
        if not brut.isdigit():
            _refus(valeur, "caractere inattendu dans le nombre")
        return Decimal(brut)

    sep = "." if a_point else ","
    if brut.count(sep) > 1:
        if not re.match(_GROUPES.format(sep=sep), brut):
            _refus(valeur, f"plusieurs '{sep}' sans groupement regulier des milliers")
        return Decimal(brut.replace(sep, ""))

    entier, _, apres = brut.partition(sep)
    if not entier.isdigit() or not apres.isdigit():
        _refus(valeur, "caractere inattendu autour du separateur")
    if len(apres) == 3:
        _refus(
            valeur,
            f"'{sep}' suivi de trois chiffres: separateur decimal ou de "
            "milliers, la chaine ne le dit pas",
        )
    if not apres:
        _refus(valeur, "separateur en fin de chaine")
    return Decimal(f"{entier}.{apres}")


def montant_normalise(valeur: object, *, pourcentage_admis: bool = False) -> str:
    if valeur is None:
        return ""
    if isinstance(valeur, bool):
        _refus(valeur, "un booleen n'est pas un montant")
    if isinstance(valeur, (int, Decimal)):
        return f"{Decimal(valeur):.2f}"
    if isinstance(valeur, float):
        return f"{Decimal(str(valeur)):.2f}"
    if not isinstance(valeur, str):
        _refus(valeur, f"type {type(valeur).__name__} non lisible comme montant")

    origine = valeur
    texte = unicodedata.normalize("NFKC", valeur).strip()
    if not texte:
        return ""

    texte = _sans_monnaie(texte)
    if pourcentage_admis:
        texte = texte.replace("%", " ")
    texte = texte.strip()

    negatif = False
    if texte.startswith("(") and texte.endswith(")"):
        negatif = True
        texte = texte[1:-1].strip()
    if texte.startswith("-"):
        negatif = not negatif
        texte = texte[1:].strip()
    elif texte.startswith("+"):
        texte = texte[1:].strip()

    for blanc in _BLANCS:
        texte = texte.replace(blanc, " ")
    texte = re.sub(r" +", " ", texte).strip()
    if not texte:
        _refus(origine, "aucun chiffre apres retrait du symbole monetaire")

    if re.search(r"[^0-9 .,]", texte):
        _refus(origine, "caractere qui n'appartient pas a un montant")

    if " " in texte:
        if not _GROUPES_BLANCS.match(texte):
            _refus(origine, "des blancs sans groupement regulier des milliers")
        texte = texte.replace(" ", "")

    montant = _decimal_depuis_chiffres(texte, origine)
    if negatif:
        montant = -montant
    return f"{montant:.2f}"


def montant_decimal(valeur: object) -> Decimal | None:
    texte = montant_normalise(valeur)
    return Decimal(texte) if texte else None


def montant_lisible(valeur: object) -> bool:
    try:
        return bool(montant_normalise(valeur))
    except MontantIllisible:
        return False


def taux_normalise(valeur: object) -> str:
    return montant_normalise(valeur, pourcentage_admis=True)


def est_canonique(texte: str) -> bool:
    return bool(_CANONIQUE.match(texte))


def sql_reel(colonne: str) -> str:
    return (
        f"CASE WHEN (({colonne}) GLOB '[0-9]*.[0-9][0-9]' "
        f"OR ({colonne}) GLOB '-[0-9]*.[0-9][0-9]') "
        f"AND ({colonne}) NOT GLOB '*[^0-9.-]*' "
        f"AND ({colonne}) NOT GLOB '*.*.*' "
        f"AND ({colonne}) NOT GLOB '?*-*' "
        f"THEN CAST(({colonne}) AS REAL) END"
    )


def sql_taux(colonne: str) -> str:
    return (
        f"CASE WHEN ({colonne}) GLOB '[0-9]*' "
        f"AND ({colonne}) NOT GLOB '*[^0-9.]*' "
        f"AND ({colonne}) NOT GLOB '*.*.*' "
        f"AND ({colonne}) NOT GLOB '*.' "
        f"THEN CAST(({colonne}) AS REAL) END"
    )
