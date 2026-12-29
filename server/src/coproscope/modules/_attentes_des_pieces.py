# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from ..core.classement_etabli import doit_remonter_a_l_humain
from ..vault.gouvernance_store import SchemaDeGouvernanceDivergent
from . import _actes_schema as schema
from . import _actes_store as store
from . import _actes_vocabulaire as vocabulaire
from . import _operations
from .tickets.contenu import ContenuIllisible

TOUJOURS, DECLENCHEE, ILLISIBLE, SANS_OBJET, INCONNU = "TOUJOURS", "DECLENCHEE", "ILLISIBLE", "SANS_OBJET", "INCONNU"
ATTENDUE = frozenset({TOUJOURS, DECLENCHEE, ILLISIBLE})
SOURCES = {"types_de_piece": "pieces", "types_de_ticket": "tickets", "canaux": "tickets", "travaux_votes": "votes"}
ISSUES_LUES = frozenset({vocabulaire.RESULTAT_ADOPTEE, vocabulaire.RESULTAT_REJETEE, vocabulaire.RESULTAT_PAS_DE_VOTE})
PANNES = (sqlite3.Error, SchemaDeGouvernanceDivergent, ContenuIllisible, LookupError)


@dataclass(frozen=True)
class Faits:

    lues: frozenset[str] = frozenset()
    illisibles: frozenset[str] = frozenset()
    types_de_piece: frozenset[str] = frozenset()
    types_de_ticket: frozenset[str] = frozenset()
    canaux: frozenset[str] = frozenset()
    travaux_votes: bool | None = False


@dataclass(frozen=True)
class Attente:
    etat: str
    raison: str = ""

    @property
    def attendue(self) -> bool:
        return self.etat in ATTENDUE


def types_acceptes(type_principal: str, autres: Any) -> tuple[str, ...]:
    suite = autres.split(";") if isinstance(autres, str) else list(autres or ())
    propres = [str(t).strip() for t in (type_principal, *suite)]
    return tuple(dict.fromkeys(t for t in propres if t))


def juger(nom: str, declencheurs: Mapping[str, Mapping[str, Any]], faits: Faits) -> Attente:
    if not nom:
        return Attente(TOUJOURS)
    regle = declencheurs.get(nom)
    if regle is None:
        return Attente(TOUJOURS, f"Declencheur non decrit : {nom}.")
    libelle = str(regle.get("libelle", nom))
    trouves = [
        cle for cle in SOURCES
        if (cle == "travaux_votes" and regle.get(cle) and faits.travaux_votes)
        or (cle != "travaux_votes" and getattr(faits, cle) & set(regle.get(cle) or ()))
    ]
    if trouves:
        return Attente(DECLENCHEE, f"{libelle} : connu par {_dit(trouves)}.")
    regardables = {SOURCES[cle] for cle in SOURCES if regle.get(cle)}
    if regardables & faits.illisibles:
        return Attente(ILLISIBLE, f"{libelle} : une source ne se lit pas ({', '.join(sorted(regardables & faits.illisibles))}).")
    if regle.get("travaux_votes") and faits.travaux_votes is None:
        return Attente(INCONNU, f"{libelle} : une depense mise au vote, dont l'issue n'est pas lue.")
    if not regardables & faits.lues:
        return Attente(INCONNU, f"{libelle} : rien de ce qui a ete lu ne permet de le savoir.")
    return Attente(SANS_OBJET, f"{libelle} : rien de tel dans ce qui a ete lu.")


def _dit(cles: Iterable[str]) -> str:
    mots = {"types_de_piece": "une piece du dossier", "types_de_ticket": "un ticket", "canaux": "un echange note",
            "travaux_votes": "un vote d'assemblee"}
    return ", ".join(mots[cle] for cle in cles)


def lire_les_faits(instance: Any, docs: Iterable[Mapping[str, str]], jour: date) -> Faits:
    types = frozenset(
        d.get("document_type", "") for d in docs
        if d.get("document_type") and not doit_remonter_a_l_humain(d.get("classification_status", "")))
    lues, illisibles = ({"pieces"} if types else set()), set()
    tickets: frozenset[str] = frozenset()
    canaux: frozenset[str] = frozenset()
    votes: bool | None = False
    try:
        tickets, canaux, au_moins_un = _lire_les_tickets(instance, jour)
        lues |= {"tickets"} if au_moins_un else set()
    except PANNES:
        illisibles.add("tickets")
    try:
        votes, au_moins_un_acte = _lire_les_votes(instance)
        lues |= {"votes"} if au_moins_un_acte else set()
    except PANNES:
        illisibles.add("votes")
    return Faits(frozenset(lues), frozenset(illisibles), types, tickets, canaux, votes)


def _lire_les_tickets(instance: Any, jour: date) -> tuple[frozenset[str], frozenset[str], bool]:
    from .tickets import etats, lecture
    from .tickets.etats_elements import retraits_du_journal

    magasin = lecture.lire(instance)
    if not magasin.tickets:
        return frozenset(), frozenset(), False
    retirees = retraits_du_journal(magasin.journal)
    canaux = frozenset(
        str(l.contenu.get("canal", "")) for l in magasin.journal if l.type == "echange_note" and l.ligne_id not in retirees)
    return frozenset(t.type_ticket for t in etats.calculer(magasin, jour).tickets if t.type_ticket), canaux, True


def _lire_les_votes(instance: Any) -> tuple[bool | None, bool]:
    actes: dict[str, dict[str, str]] = {}
    for acte in store.lire_table(instance, schema.TABLE_ACTES):
        if acte["acte_id"] not in actes or acte.get("origine") == vocabulaire.ORIGINE_CORRIGE:
            actes[acte["acte_id"]] = acte
    nees = {o["ancre_id"] for o in _operations.lignes(instance)}
    comptent = {o["ancre_id"] for o in _operations.operations(instance) if o["fondement"] != vocabulaire.FONDEMENT_COURANTE}
    adoptes = {i for i, a in actes.items() if _operations.une_resolution_de_depense_adoptee(a)}
    if comptent or adoptes - nees:
        return True, True
    au_vote = any(a.get("portee") == vocabulaire.PORTEE_ENGAGEMENT_DEPENSE and a.get("resultat", "") not in ISSUES_LUES for a in actes.values())
    return (None if au_vote else False), bool(actes)
