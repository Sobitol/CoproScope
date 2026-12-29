# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from . import attentes
from .attentes import SYNDIC, Effet
from .contenu import CLE_ATTENTES
from .etats_elements import Lecture
from .lecture import Ligne


def pieces_demandees_au_syndic(pieces: Iterable[Any]) -> list[str]:
    return [p.element_id for p in pieces if p.etat == "demandee" and p.demandee_a_categorie == SYNDIC]


def attentes_du_syndic(attentes_du_ticket: Iterable[Any]) -> list[Any]:
    return [a for a in attentes_du_ticket if a.categorie == SYNDIC]


def attend_le_syndic(attentes_ouvertes: Iterable[Any], pieces: Iterable[Any]) -> bool:
    return bool(attentes_du_syndic(attentes_ouvertes)) or bool(pieces_demandees_au_syndic(pieces))


def ce_que_designe_une_relance(attentes_ouvertes: Iterable[Any], pieces: Iterable[Any]) -> dict[str, list[str]]:
    return {"pieces": pieces_demandees_au_syndic(pieces),
            CLE_ATTENTES: [a.ouverte_par for a in attentes_du_syndic(attentes_ouvertes)]}


def compter_envois(echanges: Iterable[Ligne]) -> int:
    return len({l.contenu.get("envoi") or l.ligne_id for l in echanges})


def echanges_qui_relancent(lecture: Lecture, ticket_id: str, effets: Mapping[str, Effet]) -> list[Ligne]:
    lues_par_les_attentes = {ligne_id for ligne_id, effet in effets.items() if effet.relance > 0}
    return [
        l for l in lecture.lignes_du_ticket(ticket_id)
        if l.type == "echange_note" and (l.ligne_id in lecture.rappels or l.ligne_id in lues_par_les_attentes)
    ]


def relances_parties(lecture: Lecture, ticket_id: str, effets: Mapping[str, Effet]) -> int:
    return compter_envois(echanges_qui_relancent(lecture, ticket_id, effets))


@dataclass(frozen=True)
class Cause:

    sorte: str
    etat: str
    le: str


@dataclass(frozen=True)
class SansObjet:

    ligne_id: str
    remplacee: bool
    depuis_le_dernier_envoi: bool
    causes: tuple[Cause, ...]

    @property
    def cause(self) -> Cause | None:
        return self.causes[-1] if self.causes else None


@dataclass(frozen=True)
class Relances:

    au_panier: Ligne | None = None
    sans_objet: tuple[SansObjet, ...] = ()


AUCUNE = Relances()


def a_encore_un_objet(ligne: Ligne, pieces: Iterable[Any], attentes_ouvertes: Iterable[Any]) -> bool:
    dues = set(pieces_demandees_au_syndic(pieces)) & set(ligne.contenu.get("pieces", ()))
    designees = set(ligne.contenu.get(CLE_ATTENTES, ()))
    return bool(dues) or any(a.ouverte_par in designees for a in attentes_du_syndic(attentes_ouvertes))


def _cause_d_une_attente(attente: Any, pieces: Iterable[Any]) -> Cause:
    if attente.fermee_par == attentes.FERMEE_PAR_LES_ELEMENTS:
        dernier = max(attente.elements, key=lambda e: e["satisfait_le"])
        if dernier["sorte"] == attentes.PIECE:
            piece = next((p for p in pieces if p.element_id == dernier["ref"]), None)
            return Cause(attentes.PIECE, piece.etat if piece is not None else "", attente.fermee_le)
        return Cause(dernier["sorte"], "", attente.fermee_le)
    return Cause(attentes.REPONSE, "", attente.fermee_le)


def causes_de_fin(ligne: Ligne, pieces: Iterable[Any], attentes_fermees: Iterable[Any]) -> tuple[Cause, ...]:
    pieces = list(pieces)
    designees = set(ligne.contenu.get("pieces", ()))
    causes = [Cause(attentes.PIECE, p.etat, p.terminee_le) for p in pieces if p.element_id in designees and p.terminee_le]
    designees_attentes = set(ligne.contenu.get(CLE_ATTENTES, ()))
    causes += [_cause_d_une_attente(a, pieces) for a in attentes_du_syndic(attentes_fermees)
               if a.ouverte_par in designees_attentes and a.fermee_le]
    return tuple(sorted(dict.fromkeys(causes), key=lambda c: c.le))


def relances_du_ticket(
    lecture: Lecture, ticket_id: str, pieces: Iterable[Any], attentes_ouvertes: Iterable[Any],
    attentes_fermees: Iterable[Any],
) -> Relances:
    pieces, ouvertes = list(pieces), list(attentes_ouvertes)
    vivantes = [l for l in lecture.lignes_du_ticket(ticket_id) if l.type == "relance_preparee"]
    if not vivantes:
        return AUCUNE
    derniere = vivantes[-1].ligne_id
    au_panier: Ligne | None = None
    sans_objet: list[SansObjet] = []
    for ligne in vivantes:
        if ligne.ligne_id in lecture.relances_portees:
            continue
        remplacee = ligne.ligne_id != derniere
        if not remplacee and a_encore_un_objet(ligne, pieces, ouvertes):
            au_panier = ligne
        else:
            sans_objet.append(SansObjet(
                ligne.ligne_id, remplacee, ligne.ligne_id in lecture.relances_depuis_l_envoi,
                causes_de_fin(ligne, pieces, attentes_fermees),
            ))
    return Relances(au_panier, tuple(sans_objet))
