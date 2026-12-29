# -*- coding: utf-8 -*-
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Sequence

from . import schema
from .contenu import GesteRefuse
from .ecriture import Ecrivain, nouvel_identifiant
from .etats import EtatTicket, calculer
from .etats_elements import lire as digerer
from .gestes import AUTEUR, Fait, exiger_element, exiger_ligne, exiger_ticket, geste
from .lecture import Magasin, lire

MOTIFS_D_UN_GESTE = tuple(m for m in schema.MOTIFS_CLOTURE if m not in ("regroupe_dans", "clos_au_registre"))


def _etat(magasin: Magasin, ecrivain: Ecrivain, ticket_id: str) -> EtatTicket:
    exiger_ticket(magasin, ticket_id)
    etat = calculer(magasin, ecrivain.aujourdhui).ticket(ticket_id)
    if etat is None:
        raise GesteRefuse("ticket inconnu")
    return etat


def _ecrire_cloture(ecrivain: Ecrivain, etat: EtatTicket, motif: str, *, groupe: str = "", texte: str = "") -> str:
    ligne_ticket = nouvel_identifiant("LG")
    cle = groupe or ligne_ticket
    for signalement in etat.signalements:
        if signalement.ouvert:
            ecrivain.ligne(
                "cloture", {"motif": motif, "groupe": cle, "texte": texte}, ticket_id=etat.ticket_id,
                element_id=signalement.element_id,
            )
    ecrivain.ligne(
        "cloture", {"motif": motif, "groupe": groupe, "texte": texte}, ticket_id=etat.ticket_id,
        ligne_id=ligne_ticket,
    )
    return ligne_ticket


def clore(
    instance: Any, ticket_id: str, motif: str, *, maintenant: datetime, auteur: str = AUTEUR, texte: str = "",
) -> Fait:
    if motif not in MOTIFS_D_UN_GESTE:
        raise GesteRefuse("clôture : motif hors liste (%s)" % ", ".join(MOTIFS_D_UN_GESTE))
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        etat = _etat(magasin, ecrivain, ticket_id)
        if not etat.ouvert:
            raise GesteRefuse("clôture : le ticket est déjà clos")
        ligne_id = _ecrire_cloture(ecrivain, etat, motif, texte=texte)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def _derniere_cloture(magasin: Magasin, ticket_id: str) -> Any:
    lecture = digerer(magasin)
    lignes = [l for l in lecture.lignes_propres(ticket_id) if not l.element_id and l.type in ("cloture", "reouverture")]
    return lignes[-1] if lignes and lignes[-1].type == "cloture" else None


def rouvrir(instance: Any, ticket_id: str, raison: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        etat = _etat(magasin, ecrivain, ticket_id)
        if etat.ouvert:
            raise GesteRefuse("réouverture : le ticket est ouvert")
        if etat.regroupe_dans:
            raise GesteRefuse("réouverture : ce ticket est regroupé dans un autre ticket ; il se lit dans celui-ci "
                              "et ne se rouvre pas seul")
        cloture = _derniere_cloture(magasin, ticket_id)
        groupe = (cloture.contenu.get("groupe") or cloture.ligne_id) if cloture is not None else ""
        lecture = digerer(magasin)
        for signalement in etat.signalements:
            derniere = [l for l in lecture.lignes_de_l_element(signalement.element_id)
                        if l.type in ("cloture", "reouverture")]
            if derniere and derniere[-1].type == "cloture" and derniere[-1].contenu.get("groupe") == groupe:
                ecrivain.ligne("reouverture", {"raison": raison}, ticket_id=ticket_id,
                               element_id=signalement.element_id)
        ligne_id = ecrivain.ligne("reouverture", {"raison": raison}, ticket_id=ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def rouvrir_signalement(
    instance: Any, signalement: str, raison: str, *, maintenant: datetime, auteur: str = AUTEUR,
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_element(magasin, signalement, "signalement")
        etats = calculer(magasin, ecrivain.aujourdhui)
        etat = next((s for s in etats.signalements if s.element_id == signalement), None)
        if etat is None or etat.ouvert:
            raise GesteRefuse("réouverture : ce signalement n'est pas clos")
        ticket = etats.ticket(etat.ticket_id)
        ligne_id = ecrivain.ligne("reouverture", {"raison": raison}, ticket_id=etat.ticket_id, element_id=signalement)
        if ticket is not None and not ticket.ouvert and not ticket.regroupe_dans:
            ecrivain.ligne("reouverture", {"raison": raison}, ticket_id=etat.ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=etat.ticket_id, element_id=signalement)


def regrouper(instance: Any, ticket_id: str, dans: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    if ticket_id == dans:
        raise GesteRefuse("regrouper : un ticket ne se regroupe pas dans lui-même")
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        source = _etat(magasin, ecrivain, ticket_id)
        cible = _etat(magasin, ecrivain, dans)
        if not source.ouvert or not cible.ouvert:
            raise GesteRefuse("regrouper : les deux tickets doivent être ouverts")
        lien_id = ecrivain.lien(("ticket", ticket_id), "regroupe_dans", ("ticket", dans), provenance="pose")
    return Fait(lien_id=lien_id, ticket_id=ticket_id)


def separer(instance: Any, ticket_id: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        lecture = digerer(magasin)
        dans = lecture.regroupe_dans(ticket_id)
        if not dans:
            raise GesteRefuse("séparer : ce ticket n'est pas regroupé")
        etat = next(
            e for e in lecture.liens_en_vigueur("regroupe_dans") if e.source == ("ticket", ticket_id)
        )
        lien_id = ecrivain.lien(
            ("ticket", ticket_id), "regroupe_dans", ("ticket", dans), provenance="defait",
            repond_a_lien=etat.decisif["lien_id"],
        )
    return Fait(lien_id=lien_id, ticket_id=ticket_id)


def clore_groupe(
    instance: Any, par_ticket: str, tickets: Sequence[str], *, maintenant: datetime, auteur: str = AUTEUR,
    motif: str = "regle_par",
) -> Fait:
    if motif not in MOTIFS_D_UN_GESTE:
        raise GesteRefuse("clôture groupée : motif hors liste")
    if not tickets or len(set(tickets)) != len(tickets) or par_ticket in tickets:
        raise GesteRefuse("clôture groupée : des tickets distincts, autres que celui qui règle, sont attendus")
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, par_ticket)
        etats = [_etat(magasin, ecrivain, ticket_id) for ticket_id in tickets]
        if any(not etat.ouvert for etat in etats):
            raise GesteRefuse("clôture groupée : un des tickets est déjà clos")
        groupe = ecrivain.ligne(
            "cloture_groupee", {"par_ticket": par_ticket, "tickets": list(tickets)}, ticket_id=par_ticket
        )
        for etat in etats:
            _ecrire_cloture(ecrivain, etat, motif, groupe=groupe)
    return Fait(ligne_id=groupe, ticket_id=par_ticket)


def defaire_cloture_groupee(instance: Any, ligne: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        groupe = exiger_ligne(magasin, ligne, "cloture_groupee")
        if any(l.type == "cloture_groupee_defaite" and l.contenu.get("ligne") == ligne for l in digerer(magasin).lignes):
            raise GesteRefuse("défaire : cette clôture groupée est déjà défaite")
        ligne_id = ecrivain.ligne("cloture_groupee_defaite", {"ligne": ligne}, ticket_id=groupe.ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=groupe.ticket_id)


def ce_qui_reste(instance: Any, ticket_id: str, aujourdhui: date, motif: str = "resolu") -> dict[str, list[Any]]:
    etat = calculer(lire(instance), aujourdhui).ticket(ticket_id)
    if etat is None:
        raise GesteRefuse("ticket inconnu")
    informee = (lambda s: s.repondu_le) if motif == "sans_suite" else (lambda s: s.prevenu_le)
    return {
        "personnes_a_prevenir": [
            s.element_id for s in etat.signalements if s.ouvert and not informee(s) and not s.dispense
        ],
        "pieces_attendues": [p.element_id for p in etat.pieces if p.etat in schema.PIECES_DUES],
        "attentes_ouvertes": [a.couple for a in etat.attentes],
    }
