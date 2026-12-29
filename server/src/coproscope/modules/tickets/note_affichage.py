# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from . import attentes, reperes
from .etats import EtatTicket
from .lecture import Magasin
from .note_listes import NATURES
from .vue import nom_interlocuteur

OBJET_INTROUVABLE = "élément introuvable"
DEMANDE_AU_SYNDIC = " à demander au syndic"
NIVEAU_MAX = 3
_TACHE = re.compile(r"^( *)(\[\[etape:[^\[\]\n]*\]\])(.*)$")
_NATURE_PAR_NOM = {n.nom: n for n in NATURES}


@dataclass(frozen=True)
class Passage:

    texte: str
    genre: str = ""
    lien: str = ""


@dataclass(frozen=True)
class LigneDeNote:
    passages: tuple[Passage, ...]
    tache: bool = False
    faite: bool = False
    niveau: int = 0


@dataclass(frozen=True)
class Lieu:

    ticket: EtatTicket
    magasin: Magasin
    noms_des_tickets: Mapping[str, str]
    documents: Mapping[str, str]
    objets: Mapping[tuple[str, str], str] = field(default_factory=dict)


def _demande(lieu: Lieu, cle: str) -> str:
    pieces = [p for p in lieu.ticket.pieces if p.demande == cle]
    if not pieces:
        return OBJET_INTROUVABLE
    nature = _NATURE_PAR_NOM.get(pieces[0].nature_piece)
    dit = nature.dit(len(pieces)) if nature is not None else "%d %s" % (len(pieces), pieces[0].nature_piece)
    due_au_syndic = any(p.demandee_a_categorie == attentes.SYNDIC for p in pieces)
    return dit + (DEMANDE_AU_SYNDIC if due_au_syndic else "")


def _passage(lieu: Lieu, genre: str, cle: str) -> Passage:
    if genre == "etape":
        etape = next((e for e in lieu.ticket.etapes if e.element_id == cle), None)
        return Passage(etape.libelle if etape else OBJET_INTROUVABLE, genre)
    if genre == "demande":
        return Passage(_demande(lieu, cle), genre)
    if genre == "interlocuteur":
        return Passage(nom_interlocuteur(lieu.magasin, cle), genre)
    if genre == "ticket":
        nom = lieu.noms_des_tickets.get(cle)
        return Passage(nom or OBJET_INTROUVABLE, genre, "/tickets?fiche=%s" % cle if nom else "")
    if genre == "document":
        return Passage(lieu.documents.get(cle) or OBJET_INTROUVABLE, genre)
    if genre in reperes.GENRES_A_SIGNE:
        return Passage(lieu.objets.get((genre, cle)) or (cle if genre == "lot" else OBJET_INTROUVABLE), genre)
    return Passage(OBJET_INTROUVABLE, genre)


def _passages(lieu: Lieu, ligne: str) -> tuple[Passage, ...]:
    sortie: list[Passage] = []
    for morceau, repere in reperes.decouper(ligne):
        if repere is None:
            if morceau:
                sortie.append(Passage(morceau))
        else:
            sortie.append(_passage(lieu, *repere))
    return tuple(sortie)


def lignes_de_la_note(lieu: Lieu, texte: str) -> tuple[LigneDeNote, ...]:
    etapes = {e.element_id: e for e in lieu.ticket.etapes}
    lignes = []
    for ligne in texte.split("\n"):
        trouve = _TACHE.match(ligne)
        lu = next((r for _, r in reperes.decouper(trouve.group(2)) if r is not None), None) if trouve else None
        if trouve is None or lu is None:
            lignes.append(LigneDeNote(_passages(lieu, ligne)))
            continue
        retrait, _, suite = trouve.groups()
        genre, cle = lu
        etape = etapes.get(cle)
        lignes.append(LigneDeNote(
            (_passage(lieu, genre, cle),) + _passages(lieu, suite), tache=True,
            faite=bool(etape and etape.franchie_le), niveau=min(len(retrait) // 2, NIVEAU_MAX - 1)))
    return tuple(lignes)


def documents_cites(texte: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(repere[1] for _, repere in reperes.decouper(texte) if repere and repere[0] == "document"))


def objets_cites(texte: str) -> tuple[tuple[str, str], ...]:
    return tuple(dict.fromkeys(r for _, r in reperes.decouper(texte) if r is not None and r[0] in reperes.GENRES_A_SIGNE))


def libelles_des_objets(instance: Any, cites: tuple[tuple[str, str], ...]) -> dict[tuple[str, str], str]:
    if not cites:
        return {}
    from ...recherche.declarations import ERREURS_DE_LECTURE, LUE
    from ...recherche.lecteur import lecteur_du_serveur
    from ...recherche.sources import toutes_les_sources

    voulus, sortie = set(cites), {}
    for source in toutes_les_sources():
        if source.type not in {genre for genre, _ in voulus}:
            continue
        try:
            etat, fiches = source.lire(instance, lecteur_du_serveur())
        except ERREURS_DE_LECTURE:
            continue
        if etat.code == LUE:
            sortie.update({(source.type, f.cle): f.libelle for f in fiches if (source.type, f.cle) in voulus})
    return sortie


def libelles_des_documents(instance: Any, identifiants: tuple[str, ...]) -> dict[str, str]:
    if not identifiants:
        return {}
    from ...recherche import acces
    from ...recherche.declarations import ERREURS_DE_LECTURE
    from ...recherche.lecteur import lecteur_du_serveur

    try:
        lignes = acces.lignes_publiques_des_pieces(instance, lecteur_du_serveur())
    except (acces.RegistreAbsent, acces.AucuneRegleDAcces, *ERREURS_DE_LECTURE):
        return {}
    voulus = set(identifiants)
    return {str(l.get("doc_id", "")).strip(): str(l.get("display_file_name") or l.get("doc_id"))
            for l in lignes if str(l.get("doc_id", "")).strip() in voulus
            and str(l.get("display_doc_id") or "") == str(l.get("doc_id", "")).strip()}
