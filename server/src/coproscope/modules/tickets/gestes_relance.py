# -*- coding: utf-8 -*-
from __future__ import annotations

from datetime import datetime
from typing import Any

from . import lecture, relance
from .contenu import GesteDejaFait, GesteInformatif, GesteRefuse
from .ecriture import Ecrivain
from .etats import calculer
from .gestes import AUTEUR, Fait, exiger_ticket, geste


RIEN_A_RELANCER = "Rien à relancer : ce ticket n'attend rien du syndic."
DEJA_AU_PANIER = "Une relance attend déjà au panier pour ce ticket : elle partira avec la prochaine demande au syndic."


def ecrire_relance(ecrivain: Ecrivain, ticket_id: str, *, date_fait: str = "") -> Fait:
    courant = lecture.lire_connexion(ecrivain.connexion)
    exiger_ticket(courant, ticket_id)
    etat = calculer(courant, ecrivain.aujourdhui).ticket(ticket_id)
    if etat is None or not etat.ouvert:
        raise GesteRefuse("relance : un ticket clos ne se relance pas")
    if etat.relance_au_panier:
        raise GesteDejaFait(DEJA_AU_PANIER)
    if not etat.attend_le_syndic:
        raise GesteInformatif(RIEN_A_RELANCER)
    ligne_id = ecrivain.ligne("relance_preparee", relance.ce_que_designe_une_relance(etat.attentes, etat.pieces),
                              ticket_id=ticket_id, date_fait=date_fait)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def preparer_relance(
    instance: Any, ticket_id: str, *, maintenant: datetime, auteur: str = AUTEUR, date_fait: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, _):
        return ecrire_relance(ecrivain, ticket_id, date_fait=date_fait)
