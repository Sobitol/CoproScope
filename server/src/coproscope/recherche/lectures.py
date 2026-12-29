from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any
from weakref import WeakKeyDictionary

from ..core.reconnaissance_des_mots import Mode, Nature, RequeteLue, mots, reconnaitre_un_mot
from .declarations import LUE, Source
from .filtres import TYPE, VALEURS_AU_PLUS, Filtre, MotCle, types_demandes
from .positions import unites_js
from .reponse import Lecture

TYPE_EN_MOT, PROPOSITION_TYPE, PROPOSITION_VALEUR, PROPOSITION_MOT = "type_en_mot", "proposition_type", "proposition_valeur", "proposition_mot"
_DEBUTS = (Mode.EXACT, Mode.PLURIEL, Mode.DEBUT_DE_MOT)
_VALEURS_PAR_INDEX: "WeakKeyDictionary[Any, dict[str, frozenset[str] | None]]" = WeakKeyDictionary()


@dataclass(frozen=True)
class Lu:

    texte: str
    filtres: tuple[Filtre, ...] = ()
    lectures: tuple[Lecture, ...] = ()
    propositions: tuple[Lecture, ...] = ()
    retire: bool = field(default=False)


def _mots_des_valeurs(index: Any, champ: str) -> frozenset[str] | None:
    memoire = _VALEURS_PAR_INDEX.setdefault(index, {})
    if champ not in memoire:
        distinctes: set[str] = set()
        for fiche in index.fiches:
            valeur = str(fiche.valeurs.get(champ) or "").strip()
            if valeur:
                distinctes.add(valeur)
                if len(distinctes) > VALEURS_AU_PLUS:
                    break
        memoire[champ] = None if len(distinctes) > VALEURS_AU_PLUS else frozenset(m for v in distinctes for m in mots(v))
    return memoire[champ]


def _pose_une_question(index: Any, nom: str) -> bool:
    champ = next((c for c in index.source.champs_filtrables() if c.nom == nom), None)
    return champ is None or bool(champ.valeur_du_signe)


def _lectures_de_l_instance(terme: str, index_lus: Sequence[Any], connus: Mapping[str, MotCle]) -> list[str]:
    trouves: list[str] = []
    for nom, mot_cle in connus.items():
        if mot_cle.champ is None or nom in trouves:
            continue
        for index in index_lus:
            if _pose_une_question(index, mot_cle.champ):
                continue
            valeurs = _mots_des_valeurs(index, mot_cle.champ)
            if valeurs and any((r := reconnaitre_un_mot(terme, m, Nature.TEXTE, debut_permis=True)) is not None
                               and r.mode in _DEBUTS for m in valeurs):
                trouves.append(nom)
                break
    return trouves


def champ_de_la_valeur(terme: str, index_lus: Sequence[Any], connus: Mapping[str, MotCle]) -> str | None:
    trouves: list[str] = []
    for mot_cle in connus.values():
        if mot_cle.champ is None or mot_cle.champ in trouves:
            continue
        for index in index_lus:
            if _pose_une_question(index, mot_cle.champ):
                continue
            valeurs = _mots_des_valeurs(index, mot_cle.champ)
            if valeurs and any((r := reconnaitre_un_mot(terme, m, Nature.TEXTE)) is not None and r.mode in (Mode.EXACT, Mode.PLURIEL)
                               for m in valeurs):
                trouves.append(mot_cle.champ)
                break
    return trouves[0] if len(trouves) == 1 else None


def _debuts_de_types(terme: str, sources: Sequence[Source]) -> list[str]:
    debuts: list[str] = []
    for source in sources:
        premiers = {m[0] for m in (mots(source.nom_du_type), mots(source.type)) if m}
        if any((r := reconnaitre_un_mot(terme, m, Nature.TEXTE, debut_permis=True)) is not None and r.mode is Mode.DEBUT_DE_MOT
               for m in premiers):
            debuts.append(source.type)
    return debuts


def lire_le_mot_de_tete(
    texte: str, original: str, lue: RequeteLue, places: Sequence[tuple[int, int]] | None, sources: Sequence[Source],
    lire_les_index: Callable[[], Sequence[Any]], connus: Mapping[str, MotCle], *, a_un_type: bool, en_clair: bool,
    seul_fini: bool = False,
) -> Lu:
    if en_clair or places is None or len(lue.termes) < (1 if seul_fini else 2) or (len(places) > 1 and places[0] == places[1]):
        return Lu(texte)
    terme = lue.termes[0]
    index_lus = [index for index in lire_les_index() if index.etat.code == LUE]
    de_produit = sorted(types_demandes(terme, sources))
    instance = _lectures_de_l_instance(terme, index_lus, connus)
    debuts = [] if de_produit else _debuts_de_types(terme, sources)
    debut, fin = (unites_js(original, bord) for bord in places[0])

    def une(sorte: str, cibles: Sequence[str]) -> Lecture:
        return Lecture(sorte, debut, fin, tuple(cibles))

    if len(de_produit) == 1 and not instance:
        if a_un_type:
            return Lu(texte)
        blanc = " " * (places[0][1] - places[0][0])
        retire = texte[: places[0][0]] + blanc + texte[places[0][1]:]
        return Lu(retire, (Filtre(TYPE, de_produit[0]),), (une(TYPE_EN_MOT, de_produit),), (une(PROPOSITION_MOT, ()),), True)
    propositions: list[Lecture] = []
    lectures_du_produit = de_produit or debuts
    if lectures_du_produit and (instance or len(lectures_du_produit) > 1 or debuts):
        propositions.append(une(PROPOSITION_TYPE, lectures_du_produit))
    if instance and (lectures_du_produit or len(instance) > 1):
        propositions.extend(une(PROPOSITION_VALEUR, [nom]) for nom in instance)
    return Lu(texte, propositions=tuple(propositions))
