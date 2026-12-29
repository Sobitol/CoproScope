# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from ..modules.tickets import schema, vue

ABSENT, ILLISIBLE, VIDE, LU = "absent", "illisible", "vide", "lu"
PAVES = ("conseil", "syndic")
VISIBLES = 5
PAGE_DES_TICKETS = "/tickets"
INCIDENTS, TYPE_INCIDENT = "incidents", "incident"
ADRESSE_INCIDENTS = "%s?t=%s" % (PAGE_DES_TICKETS, TYPE_INCIDENT)
DETAIL_SANS_COMPTE = {ABSENT: "tickets non lus", ILLISIBLE: "tickets illisibles", VIDE: "aucun ticket"}
RAISONS = {
    ABSENT: "Les tickets ne sont pas lus : le coffre local de cette copropriété n'est pas déclaré dans sa configuration.",
    ILLISIBLE: "Les tickets ne se lisent pas : le coffre local de cette copropriété est illisible.",
    VIDE: "Aucun ticket n'est tenu dans CoproScope.",
}
TRI = vue.TRI_TEXTE.removeprefix("Tri : ")


def adresse(pave: str) -> str:
    return "%s?f=%s" % (PAGE_DES_TICKETS, pave)


def depuis_dit(jours: int | None) -> str:
    if jours is None or jours < 0:
        return ""
    if jours == 0:
        return "depuis aujourd'hui"
    return "depuis %d jour%s" % (jours, "s" if jours > 1 else "")


def _pave(cle: str, page: vue.PageTickets) -> dict[str, Any]:
    lignes = [{"libelle": ligne.objet, "numero": ligne.numero,
               "href": "%s?fiche=%s" % (PAGE_DES_TICKETS, ligne.ticket_id),
               "urgent": ligne.urgence.libelle if ligne.urgence is not None and ligne.urgence.cle == "urgent" else "",
               "depuis": depuis_dit(ligne.principale.jours if ligne.principale is not None else None)}
              for ligne in page.lignes[:VISIBLES]]
    return {"compte": page.compte, "href": adresse(cle), "lignes": lignes, "autres": max(0, page.compte - VISIBLES)}


def _incidents(page: vue.PageTickets) -> dict[str, Any]:
    boutons = {bouton.cle: bouton.compte for bouton in page.urgence}
    lignes = []
    for ligne in page.lignes[:VISIBLES]:
        niveau = ligne.urgence
        lignes.append({
            "niveau": "" if niveau is None else "Urgence passée" if niveau.passee_le else niveau.libelle,
            "intensite": "aucune" if niveau is None else niveau.intensite,
            "concerne": ligne.concerne, "objet": ligne.objet, "numero": ligne.numero,
            "href": "%s?fiche=%s" % (PAGE_DES_TICKETS, ligne.ticket_id),
            "date": ligne.dernier_date, "statut": ligne.qui_libelle})
    return {"compte": page.compte, "href": ADRESSE_INCIDENTS, "lignes": lignes,
            "autres": max(0, page.compte - VISIBLES), "urgentes": boutons.get("urgent", 0),
            "sans_niveau": boutons.get(schema.SANS_NIVEAU, 0)}


def lire(instance: Any, aujourdhui: date) -> dict[str, Any]:
    try:
        pages = {cle: vue.page_des_tickets(instance, {"f": cle}, aujourdhui) for cle in PAVES}
        incidents = vue.page_des_tickets(instance, {"t": TYPE_INCIDENT}, aujourdhui)
    except (sqlite3.Error, OSError):
        return {"etat": ILLISIBLE, "raison": RAISONS[ILLISIBLE]}
    etat = pages[PAVES[0]].etat
    if etat == vue.ABSENT:
        return {"etat": ABSENT, "raison": RAISONS[ABSENT]}
    if etat == vue.VIDE:
        return {"etat": VIDE, "raison": RAISONS[VIDE]}
    return {"etat": LU, "raison": "", INCIDENTS: _incidents(incidents),
            **{cle: _pave(cle, page) for cle, page in pages.items()}}
