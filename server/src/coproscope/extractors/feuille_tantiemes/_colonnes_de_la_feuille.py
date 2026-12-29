from __future__ import annotations

from dataclasses import dataclass, field

from ._colonnes import POIDS, TEXTE, fraction_par_lot, genre_de_la_colonne, separer_la_base
from ._lexique import est_un_lot_exclu
from ._mots import memes_mots, mots_de, ressemble
from ._nombres import CORRIGEE, LUE, lire
from ._piece import Piece
from ._registre_en_lecture import Connu
from ._tableaux import Tableau

LONGUEUR_ENTETE = 1000


@dataclass
class Col:
    cid: str
    table: int
    rang: int
    entete: str
    genre: str
    libelle: str
    base_entete: int | None
    motif: str | None = None
    cle: str | None = None
    cle_libelle: str | None = None
    cle_connue: bool = False
    base: int | None = None
    base_lue: str | None = None
    totaux: list = field(default_factory=list)

    @property
    def importable(self) -> bool:
        return self.motif is None and self.cle is not None and self.base is not None


def construire(tableaux: list[Tableau], piece: Piece, connu: Connu) -> list[Col]:
    colonnes: list[Col] = []
    for ti, t in enumerate(tableaux):
        rangees = t.rangees
        if not rangees:
            continue
        for r in range(1, t.colonnes + 1):
            cellules = [x.cellules[r - 1] for x in rangees]
            entete = t.en_tete[r - 1][:LONGUEUR_ENTETE]
            libelle, base = separer_la_base(entete)
            genre = genre_de_la_colonne(cellules)
            col = Col(f"c{len(colonnes) + 1}", ti, r, entete, genre, libelle, base)
            if genre != POIDS:
                col.motif = "colonne_de_texte" if genre == TEXTE else "colonne_vide"
            elif fraction_par_lot([lire(c) for c in cellules if not est_un_lot_exclu(c)]):
                col.motif = "fraction_par_lot"
            elif not mots_de(libelle):
                col.motif = "entete_sans_libelle"
            else:
                _rattacher(col, colonnes, piece, connu)
            colonnes.append(col)
    return colonnes


def _rattacher(col: Col, deja: list[Col], piece: Piece, connu: Connu) -> None:
    for cle, libelle in connu.cles:
        if memes_mots(col.libelle, libelle):
            col.cle, col.cle_connue = cle, True
            return
    if any(ressemble(col.libelle, libelle) for _, libelle in connu.cles):
        col.motif = "cle_a_confirmer"
        return
    for autre in deja:
        if autre.cle and not autre.cle_connue and memes_mots(autre.libelle, col.libelle) \
                and autre.base_entete == col.base_entete:
            col.cle, col.cle_libelle = autre.cle, autre.cle_libelle
            return
    col.cle, col.cle_libelle = f"{piece.prefixe_de_cle}-{col.cid}", col.libelle[:200]


def lire_les_bases(colonnes: list[Col], tableaux: list[Tableau]) -> None:
    for col in colonnes:
        if col.motif or col.cle is None:
            continue
        if col.base_entete:
            col.base, col.base_lue = col.base_entete, "entete"
            continue
        for texte, _page, lots in col.totaux:
            if lots is not None or tableaux[col.table].mode != "ligne":
                continue
            n = lire(texte)
            if n and n.etat in (LUE, CORRIGEE) and n.denominateur is None and n.valeur and n.valeur >= 1:
                col.base, col.base_lue = n.valeur, "total"
                break
        else:
            col.motif = "base_non_lue"
    vues: dict[str, int] = {}
    for col in colonnes:
        if col.importable:
            if vues.setdefault(col.cle, col.base) != col.base:
                col.motif = "bases_differentes"
