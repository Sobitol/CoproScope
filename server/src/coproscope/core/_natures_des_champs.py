from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from types import MappingProxyType

from ._mots_plies import jour_ou_rien

__all__ = ["Nature", "Permissions", "PERMISSIONS", "permissions_de", "jour_declare", "nombre_declare"]


class Nature(Enum):

    TEXTE = "texte"
    NOMBRE = "nombre"
    REFERENCE = "reference"
    DATE = "date"
    TELEPHONE = "telephone"
    RANG = "rang"


@dataclass(frozen=True)
class Permissions:

    fautes: bool
    debut_de_mot: bool
    pluriel: bool
    valeur_entiere: bool
    ordinaux_irreguliers: bool = False


PERMISSIONS: Mapping[Nature, Permissions] = MappingProxyType({
    Nature.TEXTE: Permissions(fautes=True, debut_de_mot=True, pluriel=True, valeur_entiere=False),
    Nature.NOMBRE: Permissions(fautes=False, debut_de_mot=True, pluriel=False, valeur_entiere=False),
    Nature.REFERENCE: Permissions(fautes=False, debut_de_mot=True, pluriel=False, valeur_entiere=False),
    Nature.DATE: Permissions(fautes=False, debut_de_mot=False, pluriel=False, valeur_entiere=True),
    Nature.TELEPHONE: Permissions(fautes=False, debut_de_mot=False, pluriel=False, valeur_entiere=True),
    Nature.RANG: Permissions(fautes=False, debut_de_mot=True, pluriel=False, valeur_entiere=False, ordinaux_irreguliers=True),
})


def permissions_de(nature: object, champ: str = "") -> Permissions:
    prefixe = f"champ « {champ} » : " if champ else ""
    if not isinstance(nature, Nature):
        raise TypeError(f"{prefixe}nature non déclarée ({type(nature).__name__}) ; R0 ne devine pas la nature")
    if nature not in PERMISSIONS:
        raise LookupError(f"{prefixe}la nature « {nature.value} » n'a pas de ligne dans PERMISSIONS")
    return PERMISSIONS[nature]


def jour_declare(nom: str, valeur: object) -> date:
    if isinstance(valeur, datetime):
        return valeur.date()
    if isinstance(valeur, date):
        return valeur
    if isinstance(valeur, str):
        morceaux = valeur.strip().split("-")
        if [len(morceau) for morceau in morceaux] == [4, 2, 2] and all(m.isascii() and m.isdigit() for m in morceaux):
            jour = jour_ou_rien(*morceaux)
            if jour is not None:
                return jour
    raise ValueError(f"champ « {nom} » : déclaré date, sa valeur ne se lit pas comme une date AAAA-MM-JJ")


def nombre_declare(nom: str, valeur: object) -> str:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, str)):
        raise TypeError(f"champ « {nom} » : déclaré nombre, sa valeur n'est ni un entier ni des chiffres")
    chiffres = str(valeur).strip()
    if not chiffres.isdecimal():
        raise ValueError(f"champ « {nom} » : déclaré nombre, sa valeur n'est pas un entier écrit en chiffres")
    return str(int(chiffres))
