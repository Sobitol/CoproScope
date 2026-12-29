from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import Any

from ..core.reconnaissance_des_mots import Mode, Nature, RequeteLue, SeuilDeDebut, lire_la_requete, reconnaitre_un_mot
from ..core.vocabulaire_des_mots import mots_admis
from .declarations import LUE

JOUR = "jour"
_BLOC = re.compile(r"\S+")
_MOT = re.compile("(?:[^\\W_]|[̀-ͯ])+")
_MODES_SURLIGNES = (Mode.EXACT, Mode.PLURIEL, Mode.DEBUT_DE_MOT)


def unites_js(texte: str, indice: int) -> int:
    return len(texte[:indice].encode("utf-16-le", "surrogatepass")) // 2


def places_des_termes(texte: str, lue: RequeteLue) -> list[tuple[int, int]] | None:
    places: list[tuple[int, int]] = []
    for bloc in _BLOC.finditer(texte):
        places.extend([(bloc.start(), bloc.end())] * len(lire_la_requete(bloc.group(0)).termes))
    if lue.tronquee:
        places = places[: len(lue.termes)]
    return places if len(places) == len(lue.termes) else None


def mots_sans_reponse(texte: str, lue: RequeteLue, en_cours_de_frappe: bool, index_lus: Iterable[Any],
                      original: str | None = None) -> tuple[tuple[int, int], ...]:
    original = texte if original is None else original
    index_lus = [index for index in index_lus if index.etat.code == LUE]
    places = places_des_termes(texte, lue)
    if not index_lus or places is None:
        return ()
    sans: set[int] = set()
    for rang, terme, debut_permis in lue.termes_a_comparer(en_cours_de_frappe):
        if not any(_admet(index, terme, debut_permis, lue.seuil) for index in index_lus):
            sans.add(rang)
    for index in index_lus:
        sans -= set(index.numeros_des_valeurs(lue))
    for rangs, jour in lue.dates:
        if not any(index.numero(JOUR, jour.isoformat()) is not None for index in index_lus):
            sans |= set(rangs)
    trouvees = sorted({places[rang] for rang in sans})
    return tuple((unites_js(original, debut), unites_js(original, fin)) for debut, fin in trouvees)


def _admet(index: Any, terme: str, debut_permis: bool, seuil: SeuilDeDebut) -> bool:
    for nature in index.natures:
        vocabulaire = index.vocabulaires.get(nature)
        if vocabulaire is not None and mots_admis(terme, vocabulaire, nature, debut_permis=debut_permis, approche_permise=True, seuil=seuil):
            return True
    return False


def surlignage(libelle: str, lue: RequeteLue, en_cours_de_frappe: bool) -> tuple[tuple[int, int], ...]:
    if not libelle or not lue.termes:
        return ()
    termes = lue.termes_a_comparer(en_cours_de_frappe)
    places: list[tuple[int, int]] = []
    for mot in _MOT.finditer(libelle):
        for _rang, terme, debut_permis in termes:
            reconnu = reconnaitre_un_mot(terme, mot.group(0), Nature.TEXTE, debut_permis=debut_permis, seuil=lue.seuil)
            if reconnu is not None and reconnu.mode in _MODES_SURLIGNES:
                places.append((unites_js(libelle, mot.start()), unites_js(libelle, mot.end())))
                break
    return tuple(places)
