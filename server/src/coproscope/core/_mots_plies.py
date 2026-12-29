from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

LETTRES_SANS_DECOMPOSITION = {"œ": "oe", "æ": "ae", "ø": "o", "ł": "l", "đ": "d"}

MARQUES_DU_PLURIEL = ("s", "x")
LETTRES_MIN_POUR_UN_PLURIEL = 4

_TABLE_DES_LETTRES = str.maketrans(LETTRES_SANS_DECOMPOSITION)
_SIGLE = re.compile(r"(?<![^\W_])[^\W\d_](?:\.[^\W\d_])+\.?(?![^\W_])")


def _est_une_lettre_latine(caractere: str) -> bool:
    if caractere.isascii():
        return caractere.isalpha()
    return unicodedata.name(caractere, "").startswith("LATIN ")


def plier(texte: str) -> str:
    texte = unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", texte).casefold())
    gardes: list[str] = []
    apres_une_latine = False
    for caractere in unicodedata.normalize("NFD", texte):
        if unicodedata.category(caractere) == "Mn":
            if apres_une_latine:
                continue
        else:
            apres_une_latine = _est_une_lettre_latine(caractere)
        gardes.append(caractere)
    pli = unicodedata.normalize("NFC", "".join(gardes).translate(_TABLE_DES_LETTRES))
    return _SIGLE.sub(lambda sigle: sigle.group().replace(".", ""), pli)


def separe(caractere: str) -> bool:
    categorie = unicodedata.category(caractere)
    if categorie[0] not in "LNM":
        return True
    return categorie == "Lm" and "APOSTROPHE" in unicodedata.name(caractere, "")


def mots_d_un_pli(plie: str) -> tuple[str, ...]:
    return tuple("".join(" " if separe(caractere) else caractere for caractere in plie).split())


def mots(texte: str) -> tuple[str, ...]:
    return mots_d_un_pli(plier(texte))


def porte_un_chiffre(mot: str) -> bool:
    return any(caractere.isnumeric() for caractere in mot)


def singulier(mot: str) -> str:
    if len(mot) >= LETTRES_MIN_POUR_UN_PLURIEL and mot.endswith(MARQUES_DU_PLURIEL) and not porte_un_chiffre(mot):
        return mot[:-1]
    return mot


@dataclass(frozen=True)
class Unite:

    mots: tuple[str, ...]
    entiere: str


def decouper(plie: str) -> tuple[Unite, ...]:
    unites: list[Unite] = []
    for morceau in plie.split():
        mots_du_morceau = mots_d_un_pli(morceau)
        if not mots_du_morceau:
            continue
        gardes = [rang for rang, caractere in enumerate(morceau) if not separe(caractere)]
        unites.append(Unite(mots_du_morceau, morceau[gardes[0]:gardes[-1] + 1]))
    return tuple(unites)


def est_entiere(unite: Unite) -> bool:
    return len(unite.mots) > 1 and any(porte_un_chiffre(mot) for mot in unite.mots)


def termes_des_unites(unites: tuple[Unite, ...]) -> list[tuple[str, int]]:
    termes: list[tuple[str, int]] = []
    for rang, unite in enumerate(unites):
        if est_entiere(unite):
            termes.append((unite.entiere, rang))
        else:
            termes.extend((mot, rang) for mot in unite.mots)
    return termes


def formes_des_unites(unites: tuple[Unite, ...]) -> tuple[str, ...]:
    formes: list[str] = []
    for unite in unites:
        formes.extend(unite.mots)
        if est_entiere(unite):
            formes.append(unite.entiere)
    return tuple(formes)


def jour_ou_rien(annee: str, mois: str, jour: str) -> date | None:
    try:
        return date(int(annee), int(mois), int(jour))
    except ValueError:
        return None


def lire_un_jour(a: str, b: str, c: str) -> date | None:
    if not all(nombre.isascii() and nombre.isdigit() and len(nombre) <= 4 for nombre in (a, b, c)):
        return None
    if len(c) == 4 and len(a) <= 2 and len(b) <= 2:
        return jour_ou_rien(c, b, a)
    if len(a) == 4 and len(b) <= 2 and len(c) <= 2:
        return jour_ou_rien(a, b, c)
    return None


def jours_des_unites(unites: tuple[Unite, ...]) -> tuple[tuple[int, int, date], ...]:
    lus: list[tuple[int, int, date]] = []
    for rang, unite in enumerate(unites):
        if len(unite.mots) == 3:
            jour = lire_un_jour(*unite.mots)
            if jour is not None:
                lus.append((rang, rang, jour))
    for rang in range(len(unites) - 2):
        voisines = unites[rang:rang + 3]
        if all(len(unite.mots) == 1 for unite in voisines):
            jour = lire_un_jour(*(unite.mots[0] for unite in voisines))
            if jour is not None:
                lus.append((rang, rang + 2, jour))
    return tuple(lus)


def distance_bornee(a: str, b: str, borne: int) -> int:
    if a == b:
        return 0
    if abs(len(a) - len(b)) > borne:
        return borne + 1
    avant_avant: list[int] = []
    avant = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        ligne = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            ligne[j] = min(avant[j] + 1, ligne[j - 1] + 1, avant[j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                ligne[j] = min(ligne[j], avant_avant[j - 2] + 1)
        if min(ligne) > borne:
            return borne + 1
        avant_avant, avant = avant, ligne
    return min(avant[-1], borne + 1)
