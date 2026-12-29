# -*- coding: utf-8 -*-
from __future__ import annotations

import json
from typing import Any

from .. import _suivis_schema, _suivis_store
from .migration import MIGREE, REFUSEE, Contexte, Forme
from .migration_incidents import citer_documents, ouvrir, tronquer

TABLES = (_suivis_schema.TABLE_SUIVIS, _suivis_schema.TABLE_EVENEMENTS)
SCHEMA_DES_TABLES = _suivis_schema.__name__

TYPES = {"probleme": "incident", "intervention": "incident", "demande": "demande", "question": "demande",
         "fichier": "demande"}
CATEGORIES = {
    "vous": "conseil_syndical", "syndic": "syndic", "copropriétaire": "coproprietaire", "occupant": "occupant",
    "gardien": "gardien", "prestataire": "prestataire", "assureur": "assureur", "expert": "expert",
    "notaire": "notaire", "autre": "autre",
}
CANAUX = {"courriel": "courriel", "lettre recommandée": "recommande", "appel": "appel", "visite": "visite",
          "extranet": "extranet", "réunion": "reunion", "autre": "autre"}
DEMANDEURS = ("copropriétaire", "occupant")


def lignes_des_suivis(connection: Any) -> list[dict[str, str]]:
    tables = {nom for (nom,) in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not set(TABLES) <= tables:
        return []
    noms = lambda curseur: [c[0] for c in curseur.description]
    curseur = connection.execute(f'SELECT * FROM "{_suivis_schema.TABLE_EVENEMENTS}" '
                                 "ORDER BY date, ecrit_le, CAST(ligne AS INTEGER), evenement_id")
    colonnes = noms(curseur)
    evenements: dict[str, list[dict[str, str]]] = {}
    for row in curseur:
        ev = {c: (v or "") for c, v in zip(colonnes, row)}
        evenements.setdefault(ev["suivi_id"], []).append(ev)
    curseur = connection.execute(f'SELECT * FROM "{_suivis_schema.TABLE_SUIVIS}" ORDER BY suivi_id')
    colonnes = noms(curseur)
    lignes = []
    for row in curseur:
        suivi = {c: (v or "") for c, v in zip(colonnes, row)}
        suivi["evenements"] = json.dumps(evenements.get(suivi["suivi_id"], []), ensure_ascii=False, sort_keys=True)
        lignes.append(suivi)
    return lignes


def migrer_suivi(contexte: Contexte, ligne: dict[str, str], numero: int) -> tuple[str, str]:
    evenements = json.loads(ligne["evenements"])
    type_ticket = TYPES.get(ligne.get("famille", ""))
    if type_ticket is None:
        return REFUSEE, "famille : hors de la table déclarée"
    if not evenements or evenements[0]["type"] != "ouverture":
        return REFUSEE, "evenements : pas d'ouverture en premier"
    if any(ev.get("acteur") not in CATEGORIES for ev in evenements):
        return REFUSEE, "acteur : hors de la table déclarée"
    conseil = contexte.interlocuteur("conseil_syndical")
    ouverture = evenements[0]
    ticket = ouvrir(contexte, ligne.get("titre", "") or ligne["suivi_id"], type_ticket, ouverture["date"], ligne["suivi_id"])
    if ligne.get("lieu", "").strip():
        contexte.ligne("concerne", {"parties_communes": [tronquer(ligne["lieu"], 80)[0]]}, ticket, ouverture["date"])
    signalements: list[tuple[str, str, str]] = []
    for ev in evenements:
        type_ev, acteur, jour = ev["type"], ev["acteur"], ev["date"]
        repris = True
        role = contexte.interlocuteur(CATEGORIES[acteur])
        resume = tronquer(ev.get("resume", ""), 280)[0]
        canal = CANAUX.get(ev.get("canal", ""), "inconnu")
        if type_ev in ("ouverture", "signalement") and acteur in DEMANDEURS:
            element, _ = contexte.ecrivain.creer_element(
                "signalement", "signalement_ouvert", {"qui": "occupant" if acteur == "occupant" else "non_reconnu"},
                ticket_id=ticket, date_fait=jour, source="registre", import_id=contexte.import_id,
            )
            signalements.append((element, jour, role))
            contexte.remarquer("signalement sans personne : le lien vers le fichier est à poser")
            echange = contexte.ligne("echange_note", {"de": role, "a": conseil, "canal": canal, "resume": resume}, ticket, jour)
            contexte.ecrivain.lien(("ligne", echange), "signale", ("signalement", element), provenance="migration")
        elif type_ev in ("transmission",) or (type_ev == "relance" and acteur == "vous"):
            contexte.ligne("echange_note", {"de": conseil, "a": contexte.interlocuteur("syndic"), "canal": canal,
                                            "resume": resume}, ticket, jour)
        elif type_ev == "reponse_demandeur":
            destinataires = sorted({r for _, depuis, r in signalements if depuis <= jour})
            if not destinataires:
                contexte.remarquer("dont réponse au demandeur sans demandeur identifié, reprise en note")
                contexte.ligne("note", {"texte": tronquer("Réponse au demandeur, %s : %s" % (canal, resume), 280)[0]},
                               ticket, jour)
            for destinataire in destinataires:
                echange = contexte.ligne("echange_note", {"de": conseil, "a": destinataire, "canal": canal,
                                                          "resume": resume}, ticket, jour)
                for element, depuis, role_du_signalement in signalements:
                    if depuis <= jour and role_du_signalement == destinataire:
                        contexte.ecrivain.lien(("ligne", echange), "informe", ("signalement", element),
                                               provenance="migration")
        elif type_ev == "constat":
            contexte.ligne("constat", {"texte": resume or "Constat repris du suivi."}, ticket, jour)
        elif type_ev == "cloture":
            contexte.cloturer(ticket, [element for element, _, _ in signalements], jour, texte=resume)
        elif type_ev == "reouverture":
            for element, _, _ in signalements:
                contexte.ligne("reouverture", {"raison": resume or "Réouverture reprise du suivi."}, ticket, jour,
                               element_id=element)
            contexte.ligne("reouverture", {"raison": resume or "Réouverture reprise du suivi."}, ticket, jour)
        elif type_ev == "note" or acteur == "vous":
            if resume:
                contexte.ligne("note", {"texte": resume}, ticket, jour)
            elif type_ev != "ouverture":
                repris = False
        elif type_ev == "ouverture":
            contexte.remarquer("dont ouverture par un tiers, reprise en note")
            contexte.ligne("note", {"texte": tronquer("Ouverture par %s : %s" % (acteur, resume), 280)[0]},
                           ticket, jour)
        else:
            contexte.ligne("echange_note", {"de": role, "a": conseil, "canal": canal, "resume": resume}, ticket, jour)
        source = ev.get("source_doc_id", "")
        if source and source != "saisie":
            citer_documents(contexte, ticket, source)
        contexte.remarquer("événements repris" if repris else "événement sans texte, rien à écrire")
    valeurs = {"famille": ligne.get("famille", ""), "nature": tronquer(ligne.get("nature", ""), 80)[0]}
    if ligne.get("urgent") == "1":
        valeurs["urgent"] = "oui"
    contexte.ligne("etat_lu_au_registre", {"registre": "suivis", "statut_lu": "repris du lot 1", "valeurs": valeurs},
                   ticket)
    return MIGREE, ""


FORME = Forme("suivis", ("suivis",), lambda ligne: ligne["suivi_id"], migrer_suivi, ecrivains=(_suivis_store.ecrire,))
