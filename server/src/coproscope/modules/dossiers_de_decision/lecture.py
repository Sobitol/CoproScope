# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any

from ...vault import gouvernance_store
from .. import _ajout_seul as aj
from .._convocation_registre import TYPES_CANDIDATS
from .. import corbeille_lecture as corbeille
from ..ancres import assemblee as asm
from ..ancres import schema as ancres_s
from ..ancres import vocabulaire as ancres_v
from . import declaration as d
from . import etat as etat_choix_mod
from . import schema as s
from . import suggestion as sg
from . import vocabulaire as v

GARDEE = "est_gardee"
A_CHOISIR = "a_choisir"
A_VERIFIER = "a_verifier"
MANQUANTE = "manquante"
NON_ETABLIE = "non_etablie"
A_FAIRE = (A_CHOISIR, A_VERIFIER, MANQUANTE)
ETATS = (GARDEE,) + A_FAIRE + (NON_ETABLIE,)

MOTIF_CORBEILLE = "corbeille"
MOTIF_RETIREE = "retiree"

TABLE_CONVOCATIONS = "convocations"


@dataclass(frozen=True)
class Piece:

    doc_id: str
    type_registre: str = ""
    date: str = ""
    pages: str = ""
    emetteur: str = ""

    @property
    def ligne(self) -> dict[str, str]:
        return {"document_type": self.type_registre, "suspected_date": self.date}


@dataclass(frozen=True)
class Place:

    attendue: d.PieceAttendue
    etat: str
    gardee: Piece | None = None
    gardee_doc_inconnu: str = ""
    passage: str = ""
    presentes: tuple[Piece, ...] = ()
    ecartees: tuple[tuple[Piece, str], ...] = ()
    suggestion: sg.Suggestion | None = None
    gardee_perdue: Piece | None = None
    gardee_perdue_motif: str = ""
    retirees: tuple[Piece, ...] = ()


@dataclass(frozen=True)
class Annulation:

    jugement: str
    cible: str
    tout: bool
    resolutions: tuple[str, ...] = ()
    piece: Piece | None = None
    date: str = ""


@dataclass(frozen=True)
class Dossier:
    ancre: str
    type: str
    nature: str = ""
    titre: str = ""
    date: str = ""
    creee_par_une_personne: bool = False
    places: tuple[Place, ...] = ()

    def compte(self) -> dict[str, int]:
        return {etat: sum(1 for p in self.places if p.etat == etat) for etat in ETATS}


@dataclass(frozen=True)
class ARanger:

    piece: Piece
    retiree_de: str = ""
    raison: str = ""


@dataclass(frozen=True)
class Lecture:
    dossiers: tuple[Dossier, ...] = ()
    a_ranger: tuple[ARanger, ...] = ()
    corbeille: tuple[Piece, ...] = ()
    annulations: tuple[Annulation, ...] = ()
    sans_ancres: bool = False
    sans_registre: bool = False


def _nature_du_type() -> dict[str, str]:
    return {n.type_registre: n.cle for n in d.NATURES_DE_PIECE if n.type_registre}


def _registre(instance: Any) -> tuple[dict[str, Piece], bool]:
    from ...core.common import read_csv

    try:
        chemin = instance.register("documents")
    except KeyError:
        return {}, False
    if not chemin.exists():
        return {}, False
    _, lignes = read_csv(chemin)
    return {l["doc_id"]: Piece(l["doc_id"], l.get("document_type", ""), l.get("suspected_date", ""), l.get("page_count", ""),
                               l.get("emitter", "")) for l in lignes if l.get("doc_id")}, True


def piece_du_registre(instance: Any, doc_id: str) -> Piece | None:
    return _registre(instance)[0].get((doc_id or "").strip())


def _table(cx: sqlite3.Connection, nom: str) -> bool:
    return bool(cx.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nom,)).fetchone())


def _lignes(cx: sqlite3.Connection, table: str, ordre: str = "rowid") -> list[dict[str, str]]:
    return [aj.ligne(r) for r in cx.execute(f'SELECT * FROM "{table}" ORDER BY {ordre}')] if _table(cx, table) else []


def _documents_de_l_assemblee(cx: sqlite3.Connection, assemblees: list[tuple[str, str]]) -> dict[str, list[str]]:
    par_ancre: dict[str, list[str]] = {ancre: [] for ancre, _ in assemblees}
    deja: set[str] = set()
    for ligne in _lignes(cx, ancres_s.TABLE_SOURCES):
        if ligne["genre_source"] == ancres_v.GENRE_SOURCE_DOCUMENT and ligne["ancre"] in par_ancre:
            par_ancre[ligne["ancre"]].append(ligne["source"])
            deja.add(ligne["source"])
    par_date: dict[str, list[str]] = {}
    for ancre, date in assemblees:
        if date:
            par_date.setdefault(date, []).append(ancre)
    for ligne in _lignes(cx, TABLE_CONVOCATIONS, "doc_id"):
        date, _ = asm.date_de_seance(ligne.get("ag_date"))
        if date and len(par_date.get(date, [])) == 1 and ligne["doc_id"] not in deja:
            par_ancre[par_date[date][0]].append(ligne["doc_id"])
    return par_ancre


def natures_qu_une_chaine_rattache() -> frozenset[str]:
    return frozenset(n.cle for n in d.NATURES_DE_PIECE if n.cle in asm.ROLES or n.type_registre in TYPES_CANDIDATS)


def etat_de_la_place(attendue: d.PieceAttendue, presentes: int, gardee: bool, cherchee: bool = True) -> str:
    if gardee:
        return GARDEE
    if presentes >= 2:
        return A_CHOISIR
    if presentes == 1:
        return A_VERIFIER
    if cherchee and attendue.quand == d.QUAND_TOUJOURS and not attendue.par_resolution:
        return MANQUANTE
    return NON_ETABLIE


def _places(ancre: str, type_cle: str, nature: str, creee: bool, docs: dict[str, Piece], corbeille_ids: frozenset[str],
            choix: dict[tuple[str, str], list[dict[str, str]]], retraits: dict[tuple[str, str], dict[str, str]],
            proposes: list[str], registre_lu: bool) -> tuple[Place, ...]:
    attendues = d.pieces_attendues(type_cle, nature, creee_par_une_personne=creee)
    nature_du_type = _nature_du_type()
    rattachees = natures_qu_une_chaine_rattache() if registre_lu and not creee else frozenset()
    par_nature = {}
    for a in attendues:
        if a.nature and not a.par_resolution:
            par_nature[a.nature] = par_nature.get(a.nature, 0) + 1
    disponibles = [docs[i] for i in proposes if i in docs and i not in corbeille_ids
                   and retraits.get((i, ancre), {}).get("mouvement") != v.MOUVEMENT_RETIRE]
    places: list[Place] = []
    for a in attendues:
        etat_choix = etat_choix_mod.rejouer(choix.get((ancre, a.cle), []))
        gardee_id = etat_choix.gardee.get("doc_id", "")
        perdue, motif = None, ""
        if gardee_id and gardee_id in corbeille_ids:
            perdue, motif = docs.get(gardee_id) or Piece(gardee_id), MOTIF_CORBEILLE
        elif gardee_id and retraits.get((gardee_id, ancre), {}).get("mouvement") == v.MOUVEMENT_RETIRE:
            perdue, motif = docs.get(gardee_id) or Piece(gardee_id), MOTIF_RETIREE
        if perdue is not None:
            gardee_id = ""
        gardee = docs.get(gardee_id)
        passage = ""
        if gardee_id and etat_choix.gardee.get("passage_doc"):
            debut, fin = etat_choix.gardee.get("page_debut", ""), etat_choix.gardee.get("page_fin", "")
            passage = f"{debut}-{fin}" if fin and fin != debut else debut
        ecartees = tuple((docs[l["doc_id"]], l.get("raison", "")) for l in etat_choix.ecartees if l["doc_id"] in docs
                         and l["doc_id"] not in corbeille_ids and retraits.get((l["doc_id"], ancre), {}).get("mouvement") != v.MOUVEMENT_RETIRE)
        ecartees_ids = {p.doc_id for p, _ in ecartees}
        candidates = [p for p in disponibles if a.nature and not a.par_resolution and par_nature.get(a.nature) == 1
                      and nature_du_type.get(p.type_registre) == a.nature and p.doc_id != gardee_id and p.doc_id not in ecartees_ids]
        suggestion = sg.suggerer(a, [sg.Candidat(p.doc_id, a.nature, None, None, p.date) for p in candidates]) if not gardee_id else None
        retirees = tuple(docs[i] for (i, dossier), l in retraits.items()
                         if dossier == ancre and l.get("mouvement") == v.MOUVEMENT_RETIRE and i in docs and i not in corbeille_ids
                         and a.nature and not a.par_resolution and par_nature.get(a.nature) == 1
                         and nature_du_type.get(docs[i].type_registre) == a.nature)
        places.append(Place(
            a, etat_de_la_place(a, len(candidates), bool(gardee_id), a.nature in rattachees), gardee, gardee_id if gardee_id and gardee is None else "",
            passage, tuple(candidates), ecartees, suggestion, perdue, motif, retirees))
    return tuple(places)


def lire(instance: Any) -> Lecture:
    docs, registre_lu = _registre(instance)
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return Lecture(sans_ancres=True, sans_registre=not registre_lu)
    if not chemin.exists():
        return Lecture(sans_ancres=True, sans_registre=not registre_lu)
    corbeille_ids = corbeille.pieces_a_la_corbeille(instance)
    with gouvernance_store.connexion(instance) as cx:
        ancres = _lignes(cx, ancres_s.TABLE_ANCRES, "ancre")
        assemblees = [(a["ancre"], asm.date_de_seance(a["attribut"])[0]) for a in ancres if a["genre_objet"] == ancres_v.GENRE_ASSEMBLEE]
        dossiers_crees = {l["dossier"]: l for l in _lignes(cx, s.TABLE_DOSSIERS, "dossier")}
        creees = [a["ancre"] for a in ancres if a["genre_objet"] == ancres_v.GENRE_DOSSIER and a["ancre"] in dossiers_crees]
        presentes = _documents_de_l_assemblee(cx, assemblees) if assemblees else {}
        choix: dict[tuple[str, str], list[dict[str, str]]] = {}
        for ligne in _lignes(cx, s.TABLE_CHOIX):
            choix.setdefault((ligne["dossier"], ligne["attendue"]), []).append(ligne)
        retraits = {(l["doc_id"], l["dossier"]): l for l in _lignes(cx, s.TABLE_RETRAITS)}
    dossiers: list[Dossier] = []
    a_ranger: list[ARanger] = []
    for ancre, date in assemblees:
        dossiers.append(Dossier(ancre, d.TYPE_AG, "", "", date, False,
                                _places(ancre, d.TYPE_AG, "", False, docs, corbeille_ids, choix, retraits, presentes.get(ancre, []), registre_lu)))
    for ancre in creees:
        ligne = dossiers_crees[ancre]
        dossiers.append(Dossier(ancre, ligne["type"], ligne["nature"], ligne["titre"], "", True,
                                _places(ancre, ligne["type"], ligne["nature"], True, docs, corbeille_ids, choix, retraits, [], registre_lu)))
    nature_du_type = _nature_du_type()
    tenues = {p.doc_id for dos in dossiers for pl in dos.places for p in (*pl.presentes, *(x for x, _ in pl.ecartees), *([pl.gardee] if pl.gardee else []))}
    connus = {dos.ancre for dos in dossiers}
    a_ranger += [ARanger(docs[doc], dossier, l.get("raison", "")) for (doc, dossier), l in retraits.items()
                 if l.get("mouvement") == v.MOUVEMENT_RETIRE and doc in docs and dossier in connus and doc not in corbeille_ids]
    tenues |= {r.piece.doc_id for r in a_ranger}
    a_ranger += [ARanger(p) for p in docs.values()
                 if p.type_registre in nature_du_type and p.doc_id not in tenues and p.doc_id not in corbeille_ids]
    return Lecture(tuple(dossiers), tuple(a_ranger), tuple(docs[i] if i in docs else Piece(i) for i in sorted(corbeille_ids)),
                   _annulations(instance, ancres, dossiers), not ancres, not registre_lu)


def _annulations(instance: Any, ancres: list[dict[str, str]], dossiers: list[Dossier]) -> tuple[Annulation, ...]:
    from .. import _actes_vocabulaire as av
    from .. import _controle_liens as liens

    resolutions = {a["ancre"]: (a["cle"].partition("|")[0], a["attribut"]) for a in ancres if a["genre_objet"] == ancres_v.GENRE_RESOLUTION}
    assemblees = {a["ancre"] for a in ancres if a["genre_objet"] == ancres_v.GENRE_ASSEMBLEE}
    par_jugement: dict[tuple[str, str], tuple[bool, list[str]]] = {}
    for lien in sorted(liens.liens_en_vigueur(instance, av.REL_ANNULE), key=lambda l: (l.get("ecrit_a", ""), l.get("lien_id", ""))):
        cible, jugement = lien["target_id"], lien["source_id"]
        if cible in assemblees:
            par_jugement[(jugement, cible)] = (True, par_jugement.get((jugement, cible), (True, []))[1])
        elif cible in resolutions and resolutions[cible][0] in assemblees:
            tout, numeros = par_jugement.get((jugement, resolutions[cible][0]), (False, []))
            par_jugement[(jugement, resolutions[cible][0])] = (tout, [*numeros, resolutions[cible][1]])
    parmi = {dos.ancre: dos for dos in dossiers}
    sortie = []
    for (jugement, cible), (tout, numeros) in par_jugement.items():
        gardee = next((pl.gardee for pl in parmi[jugement].places if pl.gardee is not None), None) if jugement in parmi else None
        sortie.append(Annulation(jugement, cible, tout, tuple(sorted(dict.fromkeys(numeros), key=lambda n: [int(x) if x.isdigit() else 0 for x in n.split(".")])),
                                 gardee, gardee.date if gardee else ""))
    return tuple(sortie)
