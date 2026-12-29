from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from ._flux import Ligne
from ._lexique import est_une_etiquette_de_structure, est_un_titre_de_lot
from ._lots import ressemble_a_un_numero_de_lot
from ._mots import memes_mots
from ._nombres import est_numerique, est_un_tiret

LIGNES_REGARDEES = 40
INTITULES_MAX, INTITULE_LONGUEUR_MAX, INTITULE_MOTS_MAX = 12, 80, 8
_CHIFFRE = re.compile(r"\d")


@dataclass(frozen=True)
class Rangee:
    page: int
    no: int
    designation: str
    cellules: tuple[str, ...]
    alignement_prouve: bool = True


@dataclass(frozen=True)
class Structure:
    page: int
    no: int
    etiquette: str
    cellules: tuple[str, ...]


@dataclass(frozen=True)
class Ecart:
    page: int
    no: int
    motif: str
    nombre: int = 1


@dataclass
class Tableau:
    page: int
    en_tete: tuple[str, ...]
    mode: str
    elements: list = field(default_factory=list)

    @property
    def colonnes(self) -> int:
        return len(self.en_tete)

    @property
    def rangees(self):
        return [e for e in self.elements if isinstance(e, Rangee)]

    @property
    def ecarts(self):
        return [e for e in self.elements if isinstance(e, Ecart)]


def _est_un_intitule(texte: str) -> bool:
    return not est_numerique(texte) and not est_un_tiret(texte) and not est_une_etiquette_de_structure(texte)


def _est_un_intitule_court(texte: str) -> bool:
    return _est_un_intitule(texte) and len(texte) <= INTITULE_LONGUEUR_MAX and len(texte.split()) <= INTITULE_MOTS_MAX


def _titre(piece: str) -> bool:
    return est_un_titre_de_lot(piece) and not _CHIFFRE.search(piece)


def _lire_en_tete(lignes: list[Ligne], i: int):
    pieces = lignes[i].pieces
    if not _titre(pieces[0]):
        return None
    if len(pieces) >= 2:
        reste = pieces[1:]
        return (tuple(reste), 1) if all(_est_un_intitule(p) for p in reste) else None
    intitules, j = [], i + 1
    while j < len(lignes) and len(lignes[j].pieces) == 1 and lignes[j].page == lignes[i].page \
            and len(intitules) < INTITULES_MAX and _est_un_intitule_court(lignes[j].pieces[0]) \
            and not _titre(lignes[j].pieces[0]):
        intitules.append(lignes[j].pieces[0])
        j += 1
    return (tuple(intitules), j - i) if intitules else None


def _memes_en_tetes(a, b) -> bool:
    return len(a) == len(b) and all(memes_mots(x, y) for x, y in zip(a, b))


def _mode(lignes: list[Ligne], debut: int) -> str:
    for k in range(debut, min(len(lignes), debut + LIGNES_REGARDEES)):
        pieces = lignes[k].pieces
        if _lire_en_tete(lignes, k):
            break
        if len(pieces) >= 2 and ressemble_a_un_numero_de_lot(pieces[0]) and not est_une_etiquette_de_structure(pieces[0]):
            return "ligne"
    return "cellule"


def lire_les_tableaux(lignes: list[Ligne]) -> list[Tableau]:
    tableaux: list[Tableau] = []
    courant: Tableau | None = None
    serie: list = []

    def vider():
        if courant is not None:
            _vider_la_serie(courant, serie)
        serie.clear()

    i = 0
    while i < len(lignes):
        entete = _lire_en_tete(lignes, i)
        if entete:
            vider()
            intitules, prises = entete
            if courant is not None and _memes_en_tetes(courant.en_tete, intitules):
                pass
            else:
                courant = Tableau(lignes[i].page, intitules, _mode(lignes, i + prises))
                tableaux.append(courant)
            i += prises
            continue
        if courant is None:
            i += 1
            continue
        ligne = lignes[i]
        if courant.mode == "ligne":
            _ligne_de_tableau(courant, ligne)
        else:
            i = _cellules_de_tableau(courant, lignes, i, serie)
            continue
        i += 1
    vider()
    for t in tableaux:
        if t.mode == "cellule":
            _prouver_les_alignements(t)
    return tableaux


def _ligne_de_tableau(t: Tableau, ligne: Ligne) -> None:
    p = ligne.pieces
    if est_une_etiquette_de_structure(p[0]):
        t.elements.append(Structure(ligne.page, ligne.no, p[0], tuple(p[1:])))
    elif len(p) >= 2 and ressemble_a_un_numero_de_lot(p[0]):
        if len(p) == t.colonnes + 1:
            t.elements.append(Rangee(ligne.page, ligne.no, p[0], tuple(p[1:])))
        else:
            t.elements.append(Ecart(ligne.page, ligne.no, "cellules_en_nombre_inattendu"))
    elif len(p) == 1 and _ne_porte_que_des_nombres_a_blancs_simples(p[0]):
        t.elements.append(Ecart(ligne.page, ligne.no, "ligne_d_un_seul_morceau"))


def _ne_porte_que_des_nombres_a_blancs_simples(texte: str) -> bool:
    parties = texte.split(" ")
    return len(parties) >= 2 and all(est_numerique(x) or est_un_tiret(x) for x in parties)


def _cellules_de_tableau(t: Tableau, lignes: list[Ligne], i: int, serie: list) -> int:
    ligne = lignes[i]
    p = ligne.pieces
    if serie and serie[0][1] != ligne.page:
        _vider_la_serie(t, serie)
        serie.clear()
    if est_une_etiquette_de_structure(p[0]):
        _vider_la_serie(t, serie)
        serie.clear()
        cellules, j = list(p[1:]), i + 1
        while len(cellules) < t.colonnes and j < len(lignes) and lignes[j].page == ligne.page \
                and len(lignes[j].pieces) == 1 and (est_numerique(lignes[j].pieces[0]) or est_un_tiret(lignes[j].pieces[0])):
            cellules.append(lignes[j].pieces[0])
            j += 1
        t.elements.append(Structure(ligne.page, ligne.no, p[0], tuple(cellules)))
        return j
    for piece in p:
        serie.append((piece, ligne.page, ligne.no))
    return i + 1


def _vider_la_serie(t: Tableau, serie: list) -> None:
    if not serie:
        return
    largeur = t.colonnes + 1
    page, no = serie[0][1], serie[0][2]
    if len(serie) % largeur:
        t.elements.append(Ecart(page, no, "cellules_en_nombre_inattendu", max(1, round(len(serie) / largeur))))
        return
    for k in range(0, len(serie), largeur):
        morceau = serie[k:k + largeur]
        if ressemble_a_un_numero_de_lot(morceau[0][0]):
            t.elements.append(Rangee(morceau[0][1], morceau[0][2], morceau[0][0], tuple(m[0] for m in morceau[1:]), False))
        else:
            t.elements.append(Ecart(morceau[0][1], morceau[0][2], "rangee_sans_numero_de_lot"))


def _suit(numero: str, suivant: str | None) -> bool:
    return suivant is not None and numero.isdigit() and suivant.isdigit() and int(suivant) == int(numero) + 1


def _prouver_les_alignements(t: Tableau) -> None:
    indices = [i for i, e in enumerate(t.elements) if isinstance(e, Rangee)]
    for k, i in enumerate(indices):
        suivant = t.elements[indices[k + 1]].designation if k + 1 < len(indices) else None
        t.elements[i] = replace(t.elements[i], alignement_prouve=_suit(t.elements[i].designation, suivant))
