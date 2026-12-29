from __future__ import annotations

import json
from dataclasses import dataclass, field

from ...modules.fichier_coproprietaires import cles_feuille
from ._cellules import cellule
from ._colonnes_de_la_feuille import Col, construire, lire_les_bases
from ._flux import lignes_de_la_piece
from ._lexique import est_un_lot_exclu
from ._lots import lire_les_lots
from ._nombres import ILLISIBLE, lire
from ._piece import Piece
from ._registre_en_lecture import Connu
from ._tableaux import Ecart, Rangee, Structure, lire_les_tableaux
from ._totaux import aligner, region

FORMAT = "feuille_tantiemes/1"
LONGUEUR_TEXTE = 1000
MOTIFS_SANS_ENTETE = ("colonne_de_texte", "colonne_vide", "entete_sans_libelle")
REFUS_TOLERES = (("MODIFICATIF_HORS_K2", "piece", "modificatif"), ("FORMAT", "piece", "date_piece"))


@dataclass
class Resultat:
    octets: bytes | None
    rapport: dict
    pertes: list = field(default_factory=list)


class _Comptes:
    def __init__(self):
        self.ecartees: dict[str, int] = {}
        self.totaux_ecartes: dict[str, int] = {}
        self.laissees: dict[str, int] = {}
        self.etats: dict[str, int] = {}
        self.totaux_transcrits = 0
        self.sans_cellule = 0
        self.alignement_non_prouve = 0

    @staticmethod
    def ajouter(table: dict, motif: str, n: int = 1) -> None:
        table[motif] = table.get(motif, 0) + n


def assembler(texte: str, piece: Piece, connu: Connu) -> Resultat:
    tableaux = lire_les_tableaux(lignes_de_la_piece(texte))
    colonnes = construire(tableaux, piece, connu)
    par_table = [[c for c in colonnes if c.table == ti] for ti in range(len(tableaux))]
    comptes = _Comptes()
    lots_de = _lots_des_rangees(tableaux, comptes)
    doublons = _doublons(tableaux, par_table, lots_de)
    _collecter_les_totaux(tableaux, par_table, colonnes, lots_de, doublons, comptes)
    lire_les_bases(colonnes, tableaux)
    lignes = _lignes(tableaux, par_table, lots_de, doublons, comptes)
    totaux = _totaux(colonnes, tableaux, comptes)
    rapport = _rapport(piece, tableaux, colonnes, lignes, totaux, comptes, connu, doublons)
    if not lignes:
        return Resultat(None, rapport, ["aucune_feuille"])
    document = _document(piece, colonnes, lignes, totaux)
    octets = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    lu = cles_feuille.lire(octets)
    inattendus = [] if lu.lisible else [("ILLISIBLE", "feuille", None)]
    inattendus += [(r.code, r.position, r.champ) for r in lu.refus if (r.code, r.position, r.champ) not in REFUS_TOLERES]
    rapport["controle"] = {"refus_tolerees": sorted({r.code for r in lu.refus} & {c for c, _, _ in REFUS_TOLERES}),
                           "refus_inattendus": [list(x) for x in inattendus[:50]]}
    pertes = _pertes(rapport, comptes)
    if inattendus:
        return Resultat(None, rapport, pertes + ["feuille_refusee_par_le_controle"])
    return Resultat(octets, rapport, pertes)


def _lots_des_rangees(tableaux, comptes) -> dict:
    lots_de = {}
    for ti, t in enumerate(tableaux):
        for i, e in enumerate(t.elements):
            if isinstance(e, Ecart):
                comptes.ajouter(comptes.ecartees, e.motif, e.nombre)
            elif isinstance(e, Rangee):
                d = lire_les_lots(e.designation)
                lots_de[(ti, i)] = d.lots or None
                if not d.lots:
                    comptes.ajouter(comptes.ecartees, d.motif or "numero_de_lot_illisible")
    return lots_de


def _doublons(tableaux, par_table, lots_de) -> set:
    vus: dict = {}
    for ti, t in enumerate(tableaux):
        for i, e in enumerate(t.elements):
            if not isinstance(e, Rangee) or lots_de[(ti, i)] is None:
                continue
            for col in par_table[ti]:
                if col.motif is None and col.cle and not est_un_lot_exclu(e.cellules[col.rang - 1]):
                    for lot in lots_de[(ti, i)]:
                        vus[(col.cle, lot)] = vus.get((col.cle, lot), 0) + 1
    return {cle_lot for cle_lot, n in vus.items() if n > 1}


def _zone_ecartee(tableaux, ti, lots_de, debut, fin) -> bool:
    elements = tableaux[ti].elements
    return any(isinstance(elements[i], Ecart) or (isinstance(elements[i], Rangee) and lots_de[(ti, i)] is None)
               for i in range(debut, fin))


def _cle_ecartee(tableaux, tables, lots_de, doublons, cle) -> bool:
    return any(_zone_ecartee(tableaux, ti, lots_de, 0, len(tableaux[ti].elements)) for ti in tables) \
        or any(c == cle for c, _ in doublons)


def _collecter_les_totaux(tableaux, par_table, colonnes, lots_de, doublons, comptes) -> None:
    for ti, t in enumerate(tableaux):
        genres = [c.genre for c in par_table[ti]]
        for k, e in enumerate(t.elements):
            if not isinstance(e, Structure):
                continue
            rangs = aligner(e.cellules, genres)
            if rangs is None:
                comptes.ajouter(comptes.totaux_ecartes, "total_non_aligne")
                continue
            for rang, texte in zip(rangs, e.cellules):
                col = par_table[ti][rang - 1]
                if col.motif or col.cle is None:
                    continue
                tables = sorted({c.table for c in colonnes if c.cle == col.cle and c.motif is None})
                lieu = region(t, k, len(tables), tables.index(ti))
                if isinstance(lieu, str):
                    comptes.ajouter(comptes.totaux_ecartes, lieu)
                    continue
                portee, indices = lieu
                if portee == "cle":
                    if _cle_ecartee(tableaux, tables, lots_de, doublons, col.cle):
                        comptes.ajouter(comptes.totaux_ecartes, "portee_avec_rangee_ecartee")
                    else:
                        col.totaux.append((texte, e.page, None))
                    continue
                lots = [lot for i in indices if not est_un_lot_exclu(t.elements[i].cellules[col.rang - 1])
                        for lot in lots_de[(ti, i)] or ()]
                if _zone_ecartee(tableaux, ti, lots_de, min(indices), k) \
                        or any((col.cle, lot) in doublons for lot in lots):
                    comptes.ajouter(comptes.totaux_ecartes, "portee_avec_rangee_ecartee")
                elif lots:
                    col.totaux.append((texte, e.page, tuple(lots)))
                else:
                    comptes.ajouter(comptes.totaux_ecartes, "portee_vide")


def _lignes(tableaux, par_table, lots_de, doublons, comptes) -> list:
    lignes = []
    for ti, t in enumerate(tableaux):
        for i, e in enumerate(t.elements):
            if not isinstance(e, Rangee) or lots_de[(ti, i)] is None:
                continue
            cellules = {}
            for col in par_table[ti]:
                brut = e.cellules[col.rang - 1]
                if not col.importable:
                    cellules[col.cid] = {}
                    comptes.ajouter(comptes.laissees, col.motif or "base_non_lue")
                elif not est_un_lot_exclu(brut):
                    n = lire(brut)
                    cellules[col.cid] = (n, col)
            for lot in lots_de[(ti, i)]:
                sortie = {cid: (c if c == {} else cellule(c[0], c[1].base, e.alignement_prouve)) for cid, c in cellules.items()
                          if c == {} or (c[1].cle, lot) not in doublons}
                if not any(c != {} for c in sortie.values()):
                    comptes.sans_cellule += 1
                    continue
                comptes.alignement_non_prouve += not e.alignement_prouve
                for c in sortie.values():
                    if c != {}:
                        comptes.ajouter(comptes.etats, c["etat"])
                lignes.append({"lot": lot, "page": e.page, "designation_lue": e.designation[:LONGUEUR_TEXTE],
                               "cellules": sortie})
    return lignes


def _totaux(colonnes: list[Col], tableaux, comptes) -> list:
    totaux = []
    for col in colonnes:
        if not col.importable:
            continue
        for texte, page, lots in col.totaux:
            n = lire(texte)
            if n is None or n.etat == ILLISIBLE:
                comptes.ajouter(comptes.totaux_ecartes, "total_non_lu")
                continue
            totaux.append({"colonne": col.cid, "portee": "cle" if lots is None else {"lots": sorted(set(lots), key=lots.index)},
                           **cellule(n, col.base, tableaux[col.table].mode == "ligne"), "page": page})
            comptes.totaux_transcrits += 1
    return totaux


def _document(piece: Piece, colonnes: list[Col], lignes: list, totaux: list) -> dict:
    declarees: set = set()
    sortie = []
    for col in colonnes:
        if col.importable:
            d = {"colonne": col.cid, "entete_lu": col.entete, "cle": col.cle, "base": col.base, "base_lue": col.base_lue}
            if not col.cle_connue and col.cle not in declarees:
                d["creer_cle"] = {"libelle": col.cle_libelle}
                declarees.add(col.cle)
        else:
            d = {"colonne": col.cid, "cle": None, "motif_non_importee": col.motif or "base_non_lue"}
            if col.motif not in MOTIFS_SANS_ENTETE:
                d["entete_lu"] = col.entete
        sortie.append(d)
    lots = list(dict.fromkeys(ligne["lot"] for ligne in lignes))
    document = {
        "format": FORMAT,
        "piece": {"source_id": piece.source_id, "creer_source": piece.creer_source, "nature": piece.nature,
                  "date_piece": piece.date_piece, "valent_depuis": None, "empreinte_piece": piece.empreinte,
                  "modificatif": piece.modificatif, "intitule": "piece " + piece.doc_id},
        "colonnes": sortie,
        "lots_a_creer": [{"lot": lot} for lot in lots],
        "lignes": lignes,
    }
    if totaux:
        document["totaux"] = totaux
    return document


def _rapport(piece, tableaux, colonnes, lignes, totaux, comptes, connu, doublons) -> dict:
    motifs: dict[str, int] = {}
    for col in colonnes:
        if not col.importable:
            comptes.ajouter(motifs, col.motif or "base_non_lue")
    return {
        "doc_id": piece.doc_id, "nature": piece.nature, "modificatif": piece.modificatif,
        "modificatif_motif": piece.motif_modificatif,
        "registre_lu": connu.lu, "registre_non_lu": connu.raison,
        "tableaux": len(tableaux),
        "colonnes": {"importees": sum(1 for c in colonnes if c.importable), "non_importees": motifs},
        "lignes": {"ecrites": len(lignes), "ecartees": comptes.ecartees, "sans_cellule": comptes.sans_cellule,
                   "alignement_non_prouve": comptes.alignement_non_prouve},
        "cellules": {"par_etat": comptes.etats, "laissees_par_motif": comptes.laissees},
        "totaux": {"transcrits": comptes.totaux_transcrits, "non_transcrits": comptes.totaux_ecartes},
        "lots_en_double": len({lot for _, lot in doublons}),
    }


def _pertes(rapport: dict, comptes: _Comptes) -> list:
    pertes = []
    if comptes.ecartees:
        pertes.append("lignes_ecartees: %d" % sum(comptes.ecartees.values()))
    if comptes.totaux_ecartes:
        pertes.append("totaux_non_transcrits: %d" % sum(comptes.totaux_ecartes.values()))
    poids = {m: n for m, n in rapport["colonnes"]["non_importees"].items() if m not in ("colonne_de_texte", "colonne_vide")}
    if poids:
        pertes.append("colonnes_de_poids_laissees: %d" % sum(poids.values()))
    if rapport["lots_en_double"]:
        pertes.append("lots_en_double: %d" % rapport["lots_en_double"])
    if rapport["lignes"]["alignement_non_prouve"]:
        pertes.append("lignes_a_confirmer: %d" % rapport["lignes"]["alignement_non_prouve"])
    return pertes
