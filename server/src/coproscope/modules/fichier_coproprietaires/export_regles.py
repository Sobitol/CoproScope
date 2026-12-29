from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import import_lecture as L

FORMAT = "exclusions-fichier/1"
TAILLE_MAX = 4 * 1024 * 1024
VALEURS_MAX = 100_000
NON_FILTRABLES = ("fiche", "usages", "raisons")
TYPE_DU_GENRE = {"entier": int, "date": str, "identifiant": str, "liste": str, "mot": str, "part": str, "texte": str}


class RegleRefusee(Exception):
    pass


@dataclass(frozen=True)
class Regle:
    numero: int
    sorte: str
    champ: str
    valeurs: frozenset

    def vise(self, champs: dict) -> bool:
        v = champs.get(self.champ)
        return v is not None and not isinstance(v, bool) and v in self.valeurs


def _objet(paires):
    obj = {}
    for cle, valeur in paires:
        if cle in obj:
            raise ValueError("clé répétée")
        obj[cle] = valeur
    return obj


def lire_bytes(contenu: bytes) -> list[Regle]:
    if contenu.startswith(b"\xef\xbb\xbf"):
        contenu = contenu[3:]
    try:
        doc = json.loads(contenu.decode("utf-8"), object_pairs_hook=_objet)
    except (ValueError, RecursionError):
        raise RegleRefusee("fichier de règles illisible (JSON en UTF-8 attendu, sans clé répétée)") from None
    if not isinstance(doc, dict) or set(doc) != {"format", "regles"} or not isinstance(doc["regles"], list):
        raise RegleRefusee(f"fichier de règles : forme inattendue ; attendu un objet à deux clés, « format » et « regles »")
    if doc["format"] != FORMAT:
        raise RegleRefusee(f"fichier de règles : format inconnu ; attendu « {FORMAT} »")
    return [_regle(n, r) for n, r in enumerate(doc["regles"], 1)]


def _regle(n: int, r) -> Regle:
    if not isinstance(r, dict) or set(r) != {"sorte", "champ", "valeurs"}:
        raise RegleRefusee(f"règle {n} : forme inattendue ; attendu « sorte », « champ » et « valeurs »")
    sorte, champ, valeurs = r["sorte"], r["champ"], r["valeurs"]
    if not isinstance(sorte, str) or sorte not in L.SORTES:
        raise RegleRefusee(f"règle {n} : sorte inconnue du format")
    if not isinstance(champ, str) or (sorte, champ) not in L.GENRES:
        nomme = f" « {champ} »" if isinstance(champ, str) and champ in L.CHAMPS_DU_CONTRAT else ""
        raise RegleRefusee(f"règle {n} : champ{nomme} inconnu pour la sorte « {sorte} »")
    genre = L.GENRES[(sorte, champ)][0]
    if genre == "fiche":
        raise RegleRefusee(f"règle {n} : « {champ} » est une valeur d'identité ; une personne s'écarte par son identifiant")
    if genre in NON_FILTRABLES or genre not in TYPE_DU_GENRE:
        raise RegleRefusee(f"règle {n} : « {champ} » ne se filtre pas")
    attendu = TYPE_DU_GENRE[genre]
    if not isinstance(valeurs, list) or not 1 <= len(valeurs) <= VALEURS_MAX or any(type(v) is not attendu for v in valeurs):
        raise RegleRefusee(f"règle {n} : « valeurs » doit être une liste non vide de "
                           f"{'entiers' if attendu is int else 'textes'} pour ce champ")
    return Regle(n, sorte, champ, frozenset(valeurs))


def lire(chemin) -> list[Regle]:
    try:
        with open(chemin, "rb") as f:
            contenu = f.read(TAILLE_MAX + 1)
    except FileNotFoundError:
        raise RegleRefusee("fichier de règles introuvable") from None
    except OSError as erreur:
        raise RegleRefusee(f"fichier de règles illisible ({type(erreur).__name__})") from None
    if len(contenu) > TAILLE_MAX:
        raise RegleRefusee("fichier de règles trop gros")
    return lire_bytes(contenu)
