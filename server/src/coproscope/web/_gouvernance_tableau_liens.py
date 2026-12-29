# -*- coding: utf-8 -*-
from __future__ import annotations

import logging
import sqlite3
from datetime import date
from typing import Any

from ..modules import _actes_vocabulaire as vocabulaire
from ..modules import _operations as operations
from ..modules.tickets import etats as etats_des_tickets
from ..modules.tickets import liens as liens_des_tickets
from ..modules.tickets import lecture as lecture_des_tickets
from ..vault.gouvernance_store import GouvernanceStoreIndisponible

LIEN_DE_CITATION = "decision_de"
GENRE_TICKET, GENRE_ACTE = "ticket", "acte"
BLOC_DES_TRAVAUX = "travaux"
ADRESSE_DES_TICKETS = "/tickets"
FAUTES_DE_LECTURE = (OSError, sqlite3.Error, ValueError, KeyError, GouvernanceStoreIndisponible)


def _journaliser(nom: str, faute: Exception) -> None:
    logging.getLogger(__name__).warning("%s : %s", nom, type(faute).__name__)


def tickets_des_decisions(instance: Any, aujourdhui: date | None = None) -> dict[str, list[dict[str, Any]]] | None:
    try:
        magasin = lecture_des_tickets.lire(instance)
        if magasin.etat == lecture_des_tickets.MAGASIN_ABSENT:
            return None
        couples = liens_des_tickets.en_vigueur(
            liens_des_tickets.resoudre(magasin.liens, liens_des_tickets.derniers_passages(magasin.journal)), relation=LIEN_DE_CITATION)
        etats = {t.ticket_id: t for t in etats_des_tickets.calculer(magasin, aujourdhui or date.today()).tickets}
    except FAUTES_DE_LECTURE as faute:
        _journaliser("tickets_des_decisions_illisibles", faute)
        return None
    sortie: dict[str, list[dict[str, Any]]] = {}
    for couple in couples:
        (genre_source, acte_id, _, genre_cible, ticket_id) = couple.couple
        if genre_source != GENRE_ACTE or genre_cible != GENRE_TICKET or ticket_id not in etats:
            continue
        t = etats[ticket_id]
        sortie.setdefault(acte_id, []).append({"numero": t.numero, "objet": t.objet, "ouvert": bool(t.ouvert),
                                               "href": f"{ADRESSE_DES_TICKETS}?fiche={ticket_id}"})
    for liste in sortie.values():
        liste.sort(key=lambda x: x["numero"])
    return sortie


def operations_des_decisions(instance: Any) -> dict[str, list[dict[str, str]]] | None:
    try:
        lignes = operations.operations(instance)
    except FAUTES_DE_LECTURE as faute:
        _journaliser("operations_des_decisions_illisibles", faute)
        return None
    sortie: dict[str, list[dict[str, str]]] = {}
    for ligne in lignes:
        if ligne["ancre_kind"] != vocabulaire.ANCRE_RESOLUTION or not ligne.get("libelle"):
            continue
        sortie.setdefault(ligne["ancre_id"], []).append(
            {"nom": ligne["libelle"], "href": f"/comptes?exercice={ligne['exercice']}&bloc={BLOC_DES_TRAVAUX}"})
    return sortie


def demande_au_syndic(instance: Any) -> dict[str, Any]:
    from .comptes_controle_modele import _demande

    return _demande(instance)
