from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from ._mots_plies import Unite, jour_ou_rien

__all__ = [
    "ANNEE_MIN", "ANNEE_MAX", "CHIFFRES_MIN_D_UN_TELEPHONE", "CHIFFRES_MAX_D_UN_TELEPHONE", "MARQUES_D_ORDINAL", "Lecture",
    "FORME_ORDINAL", "FORME_RANG",
    "formes_d_un_jour", "lectures_de_la_requete", "formes_d_un_champ", "formes_d_un_telephone", "rang_lu", "telephone_canonique",
]

ANNEE_MIN, ANNEE_MAX = 1900, 2100
CHIFFRES_MIN_D_UN_TELEPHONE, CHIFFRES_MAX_D_UN_TELEPHONE = 8, 15
UNITES_MAX_D_UN_TELEPHONE = 8
MOTS_MAX_D_UN_RANG = 5
RANG_MAX = 99
FORME_ORDINAL, FORME_RANG = "ordinal", "rang"

MARQUES_D_ORDINAL = frozenset(
    marque + pluriel
    for marque in ("e", "er", "ere", "re", "eme", "ieme", "em", "nd", "nde")
    for pluriel in ("", "s")
)

_PREMIERS = {"premier": 1, "premiere": 1, "premiers": 1, "premieres": 1, "second": 2, "seconde": 2, "seconds": 2, "secondes": 2}
_RANGS_SANS_NOMBRE = {("rdc",): 0, ("rez", "de", "chaussee"): 0, ("sous", "sol"): -1, ("soussol",): -1}
_UNITES = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9}
_ONZE_A_SEIZE = {"onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16}
_DIZAINES = {"vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60}
_RADICAUX = {"cinqu": "cinq", "neuv": "neuf"}


@dataclass(frozen=True)
class Lecture:

    premiere: int
    derniere: int
    forme: str


def _chiffres(texte: str) -> bool:
    return bool(texte) and texte.isascii() and texte.isdigit()


def formes_d_un_jour(jour: date) -> tuple[str, str]:
    return f"{jour.year:04d}-{jour.month:02d}", f"{jour.year:04d}"


def _mois_ecrits(unites: tuple[Unite, ...]) -> list[Lecture]:
    lus = []
    for rang, unite in enumerate(unites):
        if len(unite.mots) != 2 or not all(_chiffres(mot) for mot in unite.mots):
            continue
        a, b = unite.mots
        if len(b) == 4 and len(a) <= 2:
            annee, mois = b, a
        elif len(a) == 4 and len(b) <= 2:
            annee, mois = a, b
        else:
            continue
        if ANNEE_MIN <= int(annee) <= ANNEE_MAX and jour_ou_rien(annee, mois, "1") is not None:
            lus.append(Lecture(rang, rang, f"{int(annee):04d}-{int(mois):02d}"))
    return lus


def _annees_tapees(unites: tuple[Unite, ...]) -> list[Lecture]:
    return [Lecture(rang, rang, f"{int(unite.mots[0]):04d}") for rang, unite in enumerate(unites)
            if len(unite.mots) == 1 and len(unite.mots[0]) == 4 and _chiffres(unite.mots[0])
            and ANNEE_MIN <= int(unite.mots[0]) <= ANNEE_MAX]


def _cardinal(mots: list[str]) -> int | None:
    mots = [mot for mot in mots if mot != "et"]
    if not mots:
        return None
    mots = [mot[:-1] if mot == "vingts" else mot for mot in mots]
    total, i = 0, 0
    if mots[:2] == ["quatre", "vingt"]:
        total, i = 80, 2
    elif mots[0] in _DIZAINES:
        total, i = _DIZAINES[mots[0]], 1
    reste = mots[i:]
    if not reste:
        return total or None
    if total == 0:
        if len(reste) == 1:
            valeur = _UNITES.get(reste[0]) or _ONZE_A_SEIZE.get(reste[0]) or (10 if reste[0] == "dix" else None)
            return valeur
        if len(reste) == 2 and reste[0] == "dix" and reste[1] in ("sept", "huit", "neuf"):
            return 10 + _UNITES[reste[1]]
        return None
    if len(reste) == 1 and reste[0] in _UNITES:
        return total + _UNITES[reste[0]]
    if total in (60, 80):
        if len(reste) == 1 and (reste[0] == "dix" or reste[0] in _ONZE_A_SEIZE):
            return total + (10 if reste[0] == "dix" else _ONZE_A_SEIZE[reste[0]])
        if len(reste) == 2 and reste[0] == "dix" and reste[1] in ("sept", "huit", "neuf"):
            return total + 10 + _UNITES[reste[1]]
    return None


def _ordinal_en_lettres(mots: tuple[str, ...]) -> tuple[int, bool] | None:
    if mots in _RANGS_SANS_NOMBRE:
        return _RANGS_SANS_NOMBRE[mots], False
    if len(mots) == 1 and mots[0] in _PREMIERS:
        return _PREMIERS[mots[0]], True
    dernier = mots[-1]
    for fin in ("iemes", "ieme"):
        if dernier.endswith(fin) and len(dernier) > len(fin):
            radical = dernier[: -len(fin)]
            radical = _RADICAUX.get(radical, radical)
            for cardinal in (radical, radical + "e"):
                valeur = _cardinal(list(mots[:-1]) + [cardinal])
                if valeur is not None and valeur <= RANG_MAX:
                    return valeur, False
            return None
    return None


def _rang_en_chiffres(mot: str) -> int | None:
    fin = 0
    while fin < len(mot) and mot[fin].isascii() and mot[fin].isdigit():
        fin += 1
    chiffres, marque = mot[:fin], mot[fin:]
    if chiffres and marque in MARQUES_D_ORDINAL and 1 <= int(chiffres) <= RANG_MAX:
        return int(chiffres)
    return None


def _ordinaux_ecrits(unites: tuple[Unite, ...]) -> list[tuple[int, int, int, bool]]:
    lus: list[tuple[int, int, int, bool]] = []
    rang = 0
    while rang < len(unites):
        lecture = None
        for fin in range(min(len(unites), rang + MOTS_MAX_D_UN_RANG) - 1, rang - 1, -1):
            mots = tuple(mot for unite in unites[rang:fin + 1] for mot in unite.mots)
            if len(mots) > MOTS_MAX_D_UN_RANG:
                continue
            chiffres = _rang_en_chiffres(mots[0]) if len(mots) == 1 else None
            lu = (chiffres, False) if chiffres is not None else _ordinal_en_lettres(mots)
            if lu is not None:
                lecture = (rang, fin, *lu)
                break
        if lecture is None:
            rang += 1
        else:
            lus.append(lecture)
            rang = lecture[1] + 1
    return lus


def _ordinaux_de_la_requete(unites: tuple[Unite, ...]) -> list[Lecture]:
    lus: list[Lecture] = []
    for premiere, derniere, valeur, irregulier in _ordinaux_ecrits(unites):
        if not irregulier:
            lus.append(Lecture(premiere, derniere, f"{FORME_ORDINAL}:{valeur}"))
        lus.append(Lecture(premiere, derniere, f"{FORME_RANG}:{valeur}"))
    return lus


def _ordinaux_d_un_champ(unites: tuple[Unite, ...], irreguliers: bool) -> set[str]:
    formes: set[str] = set()
    for _, _, valeur, irregulier in _ordinaux_ecrits(unites):
        if not irregulier:
            formes.add(f"{FORME_ORDINAL}:{valeur}")
        if irreguliers:
            formes.add(f"{FORME_RANG}:{valeur}")
    return formes


def rang_lu(texte: str) -> int | None:
    from ._mots_plies import decouper, plier

    rangs = {valeur for _, _, valeur, _ in _ordinaux_ecrits(decouper(plier(str(texte))))}
    return next(iter(rangs)) if len(rangs) == 1 else None


def telephone_canonique(chiffres: str) -> str | None:
    if not _chiffres(chiffres):
        return None
    if chiffres.startswith("00"):
        chiffres = chiffres[2:]
    elif chiffres.startswith("0") and len(chiffres) == 10:
        chiffres = "33" + chiffres[1:]
    if chiffres.startswith("330") and len(chiffres) == 12:
        chiffres = "33" + chiffres[3:]
    if CHIFFRES_MIN_D_UN_TELEPHONE <= len(chiffres) <= CHIFFRES_MAX_D_UN_TELEPHONE:
        return chiffres
    return None


def _est_francais(canonique: str) -> bool:
    return canonique.startswith("33") and len(canonique) == 11


def _telephones_ecrits(unites: tuple[Unite, ...]) -> list[Lecture]:
    lus: list[Lecture] = []
    rang = 0
    while rang < len(unites):
        francais = autre = None
        for fin in range(rang, min(len(unites), rang + UNITES_MAX_D_UN_TELEPHONE)):
            mots = [mot for unite in unites[rang:fin + 1] for mot in unite.mots]
            if not all(_chiffres(mot) for mot in mots):
                break
            canonique = telephone_canonique("".join(mots))
            if canonique is None:
                continue
            if _est_francais(canonique):
                francais = Lecture(rang, fin, f"tel:{canonique}")
                break
            autre = Lecture(rang, fin, f"tel:{canonique}")
        lecture = francais or autre
        if lecture is None:
            rang += 1
        else:
            lus.append(lecture)
            rang = lecture.derniere + 1
    return lus


def formes_d_un_telephone(unites: tuple[Unite, ...]) -> tuple[str, ...]:
    return tuple(sorted({lecture.forme for lecture in _telephones_ecrits(unites)}))


def lectures_de_la_requete(unites: tuple[Unite, ...]) -> tuple[Lecture, ...]:
    return tuple(_mois_ecrits(unites) + _annees_tapees(unites) + _ordinaux_de_la_requete(unites) + _telephones_ecrits(unites))


def formes_d_un_champ(unites: tuple[Unite, ...], jours: Iterable[date], *, ordinaux_irreguliers: bool = False) -> tuple[str, ...]:
    formes = {forme for jour in jours for forme in formes_d_un_jour(jour)}
    formes.update(lecture.forme for lecture in _mois_ecrits(unites))
    formes |= _ordinaux_d_un_champ(unites, ordinaux_irreguliers)
    return tuple(sorted(formes))
