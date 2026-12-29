# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping, Sequence

from . import schema
from .contenu import GesteRefuse
from .ecriture import Ecrivain, nouvel_identifiant
from .etats import calculer
from .etats_elements import lire as digerer
from .gestes import AUTEUR, exiger_interlocuteur, exiger_ticket, geste
from .lecture import Magasin, lire_connexion
from .relance import compter_envois, echanges_qui_relancent

__all__ = ["Envoi", "annuler_envoi", "autres_demandes", "compter_envois", "ecrire_envoi", "lignes_de_l_envoi", "noter_envoi"]


@dataclass(frozen=True)
class Envoi:
    envoi: str
    echanges: tuple[str, ...]
    relances: int


def noter_envoi(
    instance: Any, *, de: str, a: str, canal: str, demandes: Mapping[str, Sequence[str]], maintenant: datetime,
    auteur: str = AUTEUR, date_fait: str = "", resume: str = "", relances: Mapping[str, str] | None = None,
) -> Envoi:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        return ecrire_envoi(ecrivain, magasin, de=de, a=a, canal=canal, demandes=demandes, relances=relances,
                            date_fait=date_fait, resume=resume)


def _relance_a_emporter(lecture: Any, magasin: Magasin, etat: Any, relance_id: str) -> Any:
    ticket_id = etat.ticket_id
    ligne = magasin.ligne(relance_id)
    if ligne is None or ligne.type != "relance_preparee" or ligne.ticket_id != ticket_id:
        raise GesteRefuse("envoi : une relance citée n'est pas une relance de ce ticket")
    if lecture.ligne(relance_id) is None:
        raise GesteRefuse("envoi : une relance citée est annulée")
    if relance_id in lecture.relances_portees:
        raise GesteRefuse("envoi : une relance citée est déjà partie")
    if etat.relance_au_panier != relance_id:
        raise GesteRefuse("envoi : une relance citée n'a plus d'objet")
    return ligne


def ecrire_envoi(
    ecrivain: Ecrivain, magasin: Magasin, *, de: str, a: str, canal: str, demandes: Mapping[str, Sequence[str]],
    relances: Mapping[str, str] | None = None, date_fait: str = "", resume: str = "",
) -> Envoi:
    relances = dict(relances or {})
    if not demandes and not relances:
        raise GesteRefuse("envoi : chaque ticket touché porte au moins une pièce ou une relance")
    if any(not pieces and ticket not in relances for ticket, pieces in demandes.items()):
        raise GesteRefuse("envoi : chaque ticket touché porte au moins une pièce ou une relance")
    envoi = nouvel_identifiant("EV")
    echanges: list[str] = []
    a_lire: list[tuple[str, str]] = []
    relances_comptees = 0
    exiger_interlocuteur(magasin, de)
    exiger_interlocuteur(magasin, a)
    etats = calculer(magasin, ecrivain.aujourdhui)
    lecture = digerer(magasin)
    for ticket_id in dict.fromkeys([*demandes, *relances]):
        pieces = list(demandes.get(ticket_id, ()))
        exiger_ticket(magasin, ticket_id)
        etat = etats.ticket(ticket_id)
        dues = {p.element_id: p.etat for p in etat.pieces}
        if any(dues.get(piece) not in schema.PIECES_DUES for piece in pieces):
            raise GesteRefuse("envoi : une pièce n'est pas due dans ce ticket")
        relance = relances.get(ticket_id, "")
        if relance:
            if not etat.ouvert:
                raise GesteRefuse("envoi : un ticket clos ne se relance pas")
            ligne = _relance_a_emporter(lecture, magasin, etat, relance)
            pieces += [p for p in ligne.contenu.get("pieces", ()) if dues.get(p) == "demandee" and p not in pieces]
        rappels = [p for p in pieces if dues[p] == "demandee"]
        ailleurs = [p for p in rappels if {x.debiteur for x in etat.attentes if p in x.pieces} - {lecture.partie(a)}]
        if ailleurs:
            raise GesteRefuse("envoi : une pièce rappelée est due par un autre interlocuteur ; ce n'est pas un "
                              "rappel")
        contenu = {"de": de, "a": a, "canal": canal, "envoi": envoi, "resume": resume,
                   "attendu": "" if rappels or relance else "piece"}
        if relance:
            contenu["relance"] = relance
        echange = ecrivain.ligne("echange_note", contenu, ticket_id=ticket_id, date_fait=date_fait)
        for piece in pieces:
            ecrivain.ligne("piece_relancee" if piece in rappels else "piece_demandee", {"par_ligne": echange},
                           ticket_id=ticket_id, element_id=piece, date_fait=date_fait)
        if any(x.debiteur == lecture.partie(de) and x.creancier == lecture.partie(a) for x in etat.attentes):
            ecrivain.ligne("ne_regle_pas", {"ligne": echange}, ticket_id=ticket_id, date_fait=date_fait)
        echanges.append(echange)
        if rappels:
            relances_comptees += 1
        elif relance:
            a_lire.append((ticket_id, echange))
    if a_lire:
        apres = lire_connexion(ecrivain.connexion)
        etats_apres, lecture_apres = calculer(apres, ecrivain.aujourdhui), digerer(apres)
        for ticket_id, echange in a_lire:
            comptent = echanges_qui_relancent(lecture_apres, ticket_id, etats_apres.ticket(ticket_id).effets)
            relances_comptees += any(l.ligne_id == echange for l in comptent)
    return Envoi(envoi, tuple(echanges), relances_comptees)


def lignes_de_l_envoi(magasin: Magasin, envoi: str) -> list[Any]:
    echanges = {l.ligne_id for l in magasin.journal if l.type == "echange_note" and l.contenu.get("envoi") == envoi}
    return [l for l in magasin.journal
            if l.ligne_id in echanges or (l.type != "annulation"
                                          and (l.contenu.get("par_ligne") in echanges or l.contenu.get("ligne") in echanges))]


def annuler_envoi(instance: Any, envoi: str, *, maintenant: datetime, auteur: str = AUTEUR) -> tuple[str, ...]:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        lignes = lignes_de_l_envoi(magasin, envoi)
        if not lignes:
            raise GesteRefuse("envoi inconnu")
        deja = {l.contenu.get("ligne") for l in magasin.journal if l.type == "annulation"}
        return tuple(ecrivain.ligne("annulation", {"ligne": l.ligne_id}, ticket_id=l.ticket_id, element_id=l.element_id)
                     for l in lignes if l.ligne_id not in deja)


def autres_demandes(magasin: Magasin, echange: str) -> int:
    ligne = next((l for l in magasin.journal if l.ligne_id == echange), None)
    envoi = ligne.contenu.get("envoi") if ligne is not None else ""
    if not envoi:
        return 0
    return sum(1 for l in magasin.journal if l.type == "echange_note" and l.contenu.get("envoi") == envoi) - 1
