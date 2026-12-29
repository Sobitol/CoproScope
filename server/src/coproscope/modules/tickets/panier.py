# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Sequence

from . import attentes, relance
from .contenu import GesteRefuse
from .etats import calculer
from .gestes import AUTEUR, geste_avec_roles
from .gestes_envoi import Envoi, ecrire_envoi
from .lecture import Magasin

SOURCE = "tickets"


@dataclass(frozen=True)
class PieceAEnvoyer:
    ticket_id: str
    numero: str
    objet: str
    piece_id: str
    libelle: str
    demande: str
    au_panier_depuis: str = ""


@dataclass(frozen=True)
class RelanceAuPanier:
    ligne_id: str
    ticket_id: str
    numero: str
    objet: str
    pieces: tuple[tuple[str, str], ...]
    au_panier_depuis: str = ""

    @property
    def attend_une_intervention(self) -> bool:
        return not self.pieces


@dataclass(frozen=True)
class RelanceRetiree:

    ligne_id: str
    ticket_id: str
    numero: str
    objet: str
    cause: relance.Cause | None


@dataclass(frozen=True)
class Panier:
    pieces: tuple[PieceAEnvoyer, ...]
    relances: tuple[RelanceAuPanier, ...]
    source: str = SOURCE
    retirees: tuple[RelanceRetiree, ...] = ()

    @property
    def vide(self) -> bool:
        return not self.pieces and not self.relances


def _jour_de_creation(magasin: Magasin, element_id: str) -> str:
    element = magasin.element(element_id)
    creation = magasin.ligne(element["cree_par_ligne"]) if element is not None else None
    return creation.date_fait[:10] if creation is not None else ""


def lire_le_panier(magasin: Magasin, aujourdhui: date) -> Panier:
    pieces: list[PieceAEnvoyer] = []
    relances: list[RelanceAuPanier] = []
    retirees: list[RelanceRetiree] = []
    for ticket in calculer(magasin, aujourdhui).tickets:
        if not ticket.ouvert:
            continue
        pieces += [
            PieceAEnvoyer(ticket.ticket_id, ticket.numero, ticket.objet, p.element_id, p.libelle, p.demande,
                          _jour_de_creation(magasin, p.element_id))
            for p in ticket.pieces if p.etat == "a_demander" and p.demandee_a_categorie == attentes.SYNDIC
        ]
        ligne = magasin.ligne(ticket.relance_au_panier) if ticket.relance_au_panier else None
        if ligne is not None:
            portees = set(ligne.contenu.get("pieces", ()))
            relances.append(RelanceAuPanier(
                ligne.ligne_id, ticket.ticket_id, ticket.numero, ticket.objet,
                tuple((p.element_id, p.libelle) for p in ticket.pieces if p.element_id in portees and p.etat == "demandee"),
                ligne.date_fait[:10],
            ))
        retirees += [
            RelanceRetiree(s.ligne_id, ticket.ticket_id, ticket.numero, ticket.objet, s.cause)
            for s in ticket.relances_sans_objet if s.depuis_le_dernier_envoi and not s.remplacee
        ]
    return Panier(tuple(pieces), tuple(relances), retirees=tuple(retirees))


def partir(
    instance: Any, *, pieces: Sequence[str], relances: Sequence[str], canal: str, maintenant: datetime,
    auteur: str = AUTEUR, date_fait: str = "", resume: str = "",
) -> Envoi:
    if not pieces and not relances:
        raise GesteRefuse("c'est parti : rien n'est choisi dans le panier")
    with geste_avec_roles(instance, maintenant, auteur) as (ecrivain, magasin, roles):
        panier = lire_le_panier(magasin, ecrivain.aujourdhui)
        de_la_piece = {p.piece_id: p for p in panier.pieces}
        de_la_relance = {r.ligne_id: r for r in panier.relances}
        if any(p not in de_la_piece for p in pieces) or any(r not in de_la_relance for r in relances):
            raise GesteRefuse("c'est parti : une ligne choisie n'est pas (ou plus) au panier")
        demandes: dict[str, list[str]] = {}
        for piece in dict.fromkeys(pieces):
            demandes.setdefault(de_la_piece[piece].ticket_id, []).append(piece)
        par_ticket = {de_la_relance[r].ticket_id: r for r in dict.fromkeys(relances)}
        if len(par_ticket) != len(set(relances)):
            raise GesteRefuse("c'est parti : une seule relance par ticket")
        return ecrire_envoi(
            ecrivain, magasin, de=roles[attentes.CONSEIL], a=roles[attentes.SYNDIC], canal=canal,
            demandes=demandes, relances=par_ticket, date_fait=date_fait, resume=resume,
        )
