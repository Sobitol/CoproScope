# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date
from typing import Any

AUCUN_TICKET = "aucun ticket"
TICKETS_NON_LUS = "tickets non lus"
TICKETS_ILLISIBLES = "tickets illisibles"
CELLULE_VIDE = "—"
NOTES = {
    TICKETS_NON_LUS: "« Cité par » : les tickets ne sont pas lus, le coffre local de cette copropriété n'est pas déclaré.",
    TICKETS_ILLISIBLES: "« Cité par » : les tickets ne se relisent pas.",
}


@dataclass(frozen=True)
class Citations:
    vide: str
    par_document: dict[str, list[dict[str, str]]] = field(default_factory=dict)

    def de(self, doc_id: str) -> list[dict[str, str]]:
        return self.par_document.get(doc_id, [])

    @property
    def note(self) -> str:
        return NOTES.get(self.vide, "")


def lire_citations(instance: Any) -> Citations:
    from ..modules.tickets import etats, lecture, liens
    from ..vault.gouvernance_store import SchemaDeGouvernanceDivergent

    try:
        magasin = lecture.lire(instance)
        if magasin.etat == lecture.MAGASIN_ABSENT:
            return Citations(TICKETS_NON_LUS)
        resolus = liens.resoudre(magasin.liens, liens.derniers_passages(magasin.journal))
        cites: dict[str, list[str]] = {}
        for etat in liens.en_vigueur(resolus, relation="cite"):
            (genre_source, ticket_id), (genre_cible, doc_id) = etat.source, etat.cible
            if genre_source == "ticket" and genre_cible == "document":
                cites.setdefault(doc_id, []).append(ticket_id)
        if not cites:
            return Citations(AUCUN_TICKET)
        calcul = etats.calculer(magasin, date.today())
    except (sqlite3.Error, OSError, ValueError, SchemaDeGouvernanceDivergent):
        return Citations(TICKETS_ILLISIBLES)
    par_document = {}
    for doc_id, tickets in cites.items():
        lus = [calcul.ticket(ticket_id) for ticket_id in dict.fromkeys(tickets)]
        par_document[doc_id] = [{"numero": t.numero, "objet": t.objet} for t in lus if t is not None]
    return Citations(AUCUN_TICKET, par_document)
