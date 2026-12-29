# -*- coding: utf-8 -*-
from __future__ import annotations

from datetime import datetime
from typing import Any

from .contenu import GesteInformatif, GesteRefuse
from .etats import calculer
from .ecriture import Ecrivain
from .gestes import AUTEUR, Fait, exiger_interlocuteur, exiger_ligne, exiger_ticket, geste
from .lecture import Magasin
from .liens import ETEINT, EN_VIGUEUR, PROPOSE, couple, derniers_passages, resoudre

__all__ = [
    "ANNULABLES", "CITATIONS", "RELATIONS_PAR_SIGNE", "RELATIONS_ENTRE_TICKETS", "annuler_ligne", "citer", "confirmer", "defaire",
    "ecrire_citation",
    "refuser", "relier", "remettre",
]

ANNULABLES = (
    "note", "echange_note", "echeance", "prochaine_action", "attribution", "constat",
    "etape_franchie", "etape_modifiee", "piece_demandee", "piece_relancee", "piece_abandonnee",
    "ne_pas_prevenir", "nature_message", "ne_regle_pas", "concerne", "objet", "type_ticket",
    "etat_lu_au_registre", "relu", "pas_de_document", "description",
    "relance_preparee",
)

CITATIONS = {"document": "cite", "personne": "concerne", "acte": "decision_de", "lot": "concerne_le_lot",
             "ticket": "lie_a", "interlocuteur": "cite",
             "assemblee": "cite", "operation": "cite"}
RELATIONS_PAR_SIGNE: dict[str, dict[str, str]] = {
    "@": {"personne": "concerne", "lot": "concerne_le_lot"},
    "+": {"personne": "a_dans_la_boucle"},
    "^": {"lot": "concerne_le_lot"},
    "€": {"cle": "depense_supportee_par"},
}
RELATIONS_ENTRE_TICKETS = ("regle_par", "lie_a")


def ecrire_citation(
    ecrivain: Ecrivain, magasin: Magasin, ticket_id: str, genre: str, cible_id: str, *, ligne_id: str = "",
    signe: str = "",
) -> str:
    if signe:
        genres = RELATIONS_PAR_SIGNE.get(signe)
        if genres is None:
            raise GesteRefuse("citation : ce signe n'écrit aucun lien")
        if genre not in genres:
            raise GesteRefuse("citation : ce signe ne relie pas ce genre d'objet (%s)" % ", ".join(genres))
        relation = genres[genre]
    elif genre in CITATIONS:
        relation = CITATIONS[genre]
    else:
        raise GesteRefuse("citation : genre hors liste (%s)" % ", ".join(CITATIONS))
    exiger_ticket(magasin, ticket_id)
    if genre == "ticket":
        if cible_id == ticket_id:
            raise GesteRefuse("citation : un ticket ne se relie pas à lui-même")
        exiger_ticket(magasin, cible_id)
    if genre == "interlocuteur":
        exiger_interlocuteur(magasin, cible_id)
    if genre == "acte":
        return ecrivain.lien(("acte", cible_id), relation, ("ticket", ticket_id), provenance="pose", ligne_id=ligne_id)
    return ecrivain.lien(("ticket", ticket_id), relation, (genre, cible_id), provenance="pose", ligne_id=ligne_id)


def citer(
    instance: Any, ticket_id: str, genre: str, cible_id: str, *, maintenant: datetime, auteur: str = AUTEUR,
) -> Fait:
    if genre not in CITATIONS:
        raise GesteRefuse("citation : genre hors liste (%s)" % ", ".join(CITATIONS))
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        lien_id = ecrire_citation(ecrivain, magasin, ticket_id, genre, cible_id)
    return Fait(lien_id=lien_id, ticket_id=ticket_id)


def relier(
    instance: Any, ticket_id: str, relation: str, autre_ticket: str, *, maintenant: datetime,
    auteur: str = AUTEUR,
) -> Fait:
    if relation not in RELATIONS_ENTRE_TICKETS:
        raise GesteRefuse("relier : relation hors liste (%s)" % ", ".join(RELATIONS_ENTRE_TICKETS))
    if ticket_id == autre_ticket:
        raise GesteRefuse("relier : un ticket ne se relie pas à lui-même")
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        exiger_ticket(magasin, autre_ticket)
        lien_id = ecrivain.lien(("ticket", ticket_id), relation, ("ticket", autre_ticket), provenance="pose")
    return Fait(lien_id=lien_id, ticket_id=ticket_id)


def _repondre(instance: Any, proposition: str, provenance: str, *, maintenant: datetime, auteur: str) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        lien = magasin.lien(proposition)
        if lien is None or lien["provenance"] != "propose":
            raise GesteRefuse("réponse : ce lien n'est pas une proposition")
        etat = resoudre(magasin.liens, derniers_passages(magasin.journal)).get(couple(lien))
        if etat is None or etat.statut != PROPOSE or lien not in etat.propositions:
            raise GesteRefuse("réponse : cette proposition n'est plus à confirmer")
        if provenance == "confirme" and etat.relation == "regroupe_dans":
            etats = calculer(magasin, ecrivain.aujourdhui)
            if not all(etats.ticket(t) is not None and etats.ticket(t).ouvert for t in (etat.source[1], etat.cible[1])):
                raise GesteRefuse("réponse : un regroupement se confirme entre deux tickets ouverts")
        lien_id = ecrivain.lien(
            etat.source, etat.relation, etat.cible, provenance=provenance, repond_a_lien=proposition,
            regle=lien["regle"],
        )
    return Fait(lien_id=lien_id)


def confirmer(instance: Any, proposition: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    return _repondre(instance, proposition, "confirme", maintenant=maintenant, auteur=auteur)


def refuser(instance: Any, proposition: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    return _repondre(instance, proposition, "refuse", maintenant=maintenant, auteur=auteur)


def defaire(instance: Any, lien: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        cible = magasin.lien(lien)
        if cible is None:
            raise GesteRefuse("défaire : lien inconnu")
        etat = resoudre(magasin.liens, derniers_passages(magasin.journal)).get(couple(cible))
        if etat is None or etat.statut != EN_VIGUEUR:
            raise GesteRefuse("défaire : ce lien n'est pas en vigueur")
        lien_id = ecrivain.lien(
            etat.source, etat.relation, etat.cible, provenance="defait",
            repond_a_lien=etat.decisif["lien_id"],
        )
    return Fait(lien_id=lien_id)


def remettre(instance: Any, retrait: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        ligne = magasin.lien(retrait)
        if ligne is None or ligne["provenance"] != "defait":
            raise GesteRefuse("remettre : ce n'est pas un lien retiré")
        etat = resoudre(magasin.liens, derniers_passages(magasin.journal)).get(couple(ligne))
        if etat is None or etat.statut != ETEINT or etat.decisif is None or etat.decisif["lien_id"] != retrait:
            raise GesteInformatif("Ce lien est déjà remis, ou retiré de nouveau depuis.")
        if etat.relation == "regroupe_dans":
            raise GesteRefuse("remettre : un regroupement se refait par « Fondre dans un autre ticket »")
        lien_id = ecrivain.lien(etat.source, etat.relation, etat.cible, provenance="pose")
    return Fait(lien_id=lien_id)


def annuler_ligne(instance: Any, ligne: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        cible = exiger_ligne(magasin, ligne)
        if cible.type not in ANNULABLES:
            raise GesteRefuse("annuler : cette ligne ne s'annule pas (%s) ; elle a son propre retour" % cible.type)
        if any(l.type == "annulation" and l.contenu.get("ligne") == ligne for l in magasin.journal):
            raise GesteRefuse("annuler : cette ligne est déjà annulée")
        ligne_id = ecrivain.ligne(
            "annulation", {"ligne": ligne}, ticket_id=cible.ticket_id, element_id=cible.element_id
        )
    return Fait(ligne_id=ligne_id, ticket_id=cible.ticket_id)
