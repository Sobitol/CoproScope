# -*- coding: utf-8 -*-
from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from typing import Any, Mapping

from . import note, note_listes, vue_gestes
from .contenu import GesteRefuse
from .gestes import AUTEUR, Fait

OBJETS_MAX = 20_000
TACHES_MAX, DEMANDES_MAX, ENTREPRISES_MAX, MENTIONS_MAX = 50, 20, 10, 50
REFUS = "Note : les éléments de la note ne se lisent pas"


def _liste(objets: Mapping[str, Any], cle: str, maximum: int) -> list[Mapping[str, Any]]:
    valeur = objets.get(cle, [])
    if not isinstance(valeur, list) or len(valeur) > maximum or not all(isinstance(x, dict) for x in valeur):
        raise GesteRefuse(REFUS)
    return valeur


def _texte(entree: Mapping[str, Any], cle: str, requis: bool = False) -> str:
    valeur = entree.get(cle, "")
    if not isinstance(valeur, str) or (requis and not valeur.strip()):
        raise GesteRefuse(REFUS)
    return valeur.strip()


def lire_les_objets(brut: str) -> dict[str, Any]:
    if not brut.strip():
        return {}
    if len(brut) > OBJETS_MAX:
        raise GesteRefuse("Note : trop d'éléments dans une seule note")
    try:
        objets = json.loads(brut)
    except (ValueError, RecursionError):
        raise GesteRefuse(REFUS) from None
    if not isinstance(objets, dict):
        raise GesteRefuse(REFUS)
    return objets


def _taches(objets: Mapping[str, Any]) -> list[note.Tache]:
    return [note.Tache(cle=_texte(e, "cle", True), libelle=_texte(e, "libelle", True), sous_tache_de=_texte(e, "sous_tache_de"))
            for e in _liste(objets, "taches", TACHES_MAX)]


def _demandes(objets: Mapping[str, Any]) -> list[note.Demande]:
    sorties = []
    for e in _liste(objets, "demandes", DEMANDES_MAX):
        nature = note_listes.NATURE_PAR_CODE.get(_texte(e, "nature", True))
        nombre = e.get("nombre", 1)
        if nature is None or isinstance(nombre, bool) or not isinstance(nombre, int):
            raise GesteRefuse("Note : une pièce à demander est inconnue ou son nombre ne se lit pas")
        au_syndic = e.get("au_syndic", True)
        if not isinstance(au_syndic, bool):
            raise GesteRefuse(REFUS)
        sorties.append(note.Demande(cle=_texte(e, "cle", True), nombre=nombre, nature=nature.nom, au_syndic=au_syndic))
    return sorties


def _entreprises(objets: Mapping[str, Any]) -> list[note.Entreprise]:
    return [note.Entreprise(cle=_texte(e, "cle"), libelle=_texte(e, "libelle"), interlocuteur=_texte(e, "interlocuteur"))
            for e in _liste(objets, "entreprises", ENTREPRISES_MAX)]


def _mentions(objets: Mapping[str, Any]) -> list[note.Mention]:
    return [note.Mention(genre=_texte(e, "genre", True), cible=_texte(e, "cible", True), signe=_texte(e, "signe"))
            for e in _liste(objets, "mentions", MENTIONS_MAX)]


def noter(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    ticket = vue_gestes._ticket(formulaire)
    objets = lire_les_objets(str(formulaire.get("objets", "")))
    taches, demandes = _taches(objets), _demandes(objets)
    entreprises, mentions = _entreprises(objets), _mentions(objets)
    relancer = str(formulaire.get("relancer", "")).strip() == "1"
    structuree = bool(taches or demandes or entreprises or mentions or relancer)
    champ_texte, champ_date = vue_gestes.NOTE.champs[0], vue_gestes.NOTE.champs[1]
    texte = vue_gestes.lire(replace(champ_texte, requis=False) if structuree else champ_texte, formulaire)
    date_fait = vue_gestes.lire(champ_date, formulaire)
    fait = note.enregistrer_note(instance, ticket, texte, maintenant=maintenant, auteur=auteur, date_fait=date_fait,
                                 taches=taches, demandes=demandes, entreprises=entreprises, mentions=mentions,
                                 relancer=relancer)
    return Fait(ligne_id=fait.ligne_id or fait.relance, ticket_id=ticket)
