from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_MONTANT_VIRGULE = re.compile(r"^-?\d{1,3}(?:[  '.]\d{3})*,\d{2}$")
_MONTANT_POINT = re.compile(r"^-?\d{1,3}(?:[  ',]\d{3})*\.\d{2}$")
_MONTANT_NU = re.compile(r"^-?\d+$")

_DATE = re.compile(r"^(\d{2})/(\d{2})/(\d{2}|\d{4})$")

_COMPTE = re.compile(r"^(\d{3,8})$")

_MARQUEUR = re.compile(r"^(?P<nombre>.*?)\s+(?P<marqueur>[A-Z]\d{0,3})$")

TAUX_MINIMUM = Decimal("0")
TAUX_MAXIMUM = Decimal("30")

TOLERANCE_TVA = Decimal("0.02")

VIRGULE = ","
POINT = "."


def detecter_separateur_decimal(lignes: list[str]) -> str | None:
    virgules = 0
    points = 0
    for brut in lignes:
        for jeton in brut.split():
            nettoye = _sans_marqueur(jeton)[0]
            if _MONTANT_VIRGULE.match(nettoye):
                virgules += 1
            elif _MONTANT_POINT.match(nettoye):
                points += 1
    if virgules == points:
        return None
    return VIRGULE if virgules > points else POINT


def _sans_marqueur(jeton: str) -> tuple[str, str]:
    trouve = _MARQUEUR.match(jeton.strip())
    if trouve is None:
        return jeton.strip(), ""
    return trouve.group("nombre").strip(), trouve.group("marqueur")


def lire_montant(brut: str, separateur: str) -> Decimal | None:
    nettoye, _ = _sans_marqueur(brut)
    if not nettoye:
        return None
    attendu = _MONTANT_VIRGULE if separateur == VIRGULE else _MONTANT_POINT
    if attendu.match(nettoye):
        sans_milliers = re.sub(r"[  ']", "", nettoye)
        if separateur == VIRGULE:
            sans_milliers = sans_milliers.replace(".", "").replace(",", ".")
        else:
            sans_milliers = sans_milliers.replace(",", "")
        try:
            return Decimal(sans_milliers)
        except InvalidOperation:
            return None
    return None


def marqueur_de(brut: str) -> str:
    return _sans_marqueur(brut)[1]


def est_date(brut: str) -> bool:
    trouve = _DATE.match(brut.strip())
    if trouve is None:
        return False
    jour = int(trouve.group(1))
    mois = int(trouve.group(2))
    return 1 <= jour <= 31 and 1 <= mois <= 12


def est_compte(brut: str) -> bool:
    return _COMPTE.match(brut.strip()) is not None


def normaliser_compte(brut: str) -> str:
    nettoye = brut.strip()
    if not est_compte(nettoye):
        return nettoye
    reduit = nettoye.rstrip("0")
    return reduit if len(reduit) >= 3 else nettoye[:3]


def taxe_incluse(montant: Decimal, taux: Decimal) -> Decimal:
    if taux <= 0:
        return Decimal("0.00")
    brute = montant * taux / (Decimal("100") + taux)
    return brute.quantize(Decimal("0.01"))


def taxe_ajoutee(montant: Decimal, taux: Decimal) -> Decimal:
    if taux <= 0:
        return Decimal("0.00")
    return (montant * taux / Decimal("100")).quantize(Decimal("0.01"))


def est_taux_plausible(valeur: Decimal) -> bool:
    return TAUX_MINIMUM <= valeur <= TAUX_MAXIMUM


def identite_taxe_tient(
    montant: Decimal,
    taux: Decimal,
    taxe: Decimal,
    *,
    incluse: bool = True,
) -> bool:
    attendue = taxe_incluse(montant, taux) if incluse else taxe_ajoutee(montant, taux)
    return abs(attendue - taxe) <= TOLERANCE_TVA
