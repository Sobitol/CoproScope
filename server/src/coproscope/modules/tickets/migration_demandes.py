# -*- coding: utf-8 -*-
from __future__ import annotations

import re
import unicodedata
from datetime import date

from .. import requestops, syndicops
from . import schema
from .contenu import jour
from .migration import MIGREE, REFUSEE, Contexte, Forme
from .migration_incidents import citer_documents, date_du_registre, humaines, ouvrir, tronquer

_RELANCE = re.compile(r"^Relance notee hors CoproScope: date (\d{4}-\d{2}-\d{2}),")
_CANAUX_SYNDIC = {"email": "courriel", "extranet": "extranet", "courrier": "courrier"}
_PARTIS = ("pending", "a_relancer")
_SANS_PIECE = ("answered", "present")
_AMBIGUS = ("", "OBSOLETE", "A_CLASSER")
_AMBIGU = "ambigu"


LISTES_FERMEES = {
    "author_role": frozenset(schema.CATEGORIES_CONNUES),
    "channel": requestops.REQUEST_CHANNELS,
    "visibility": requestops.VISIBILITIES,
    "status_after": requestops.REQUEST_STATUSES,
}


def code_ferme(contexte: Contexte, colonne: str, brut: str) -> str:
    sans_accents = unicodedata.normalize("NFKD", brut or "").encode("ascii", "ignore").decode("ascii")
    cle = re.sub(r"[^a-z0-9]+", "_", sans_accents.lower()).strip("_")
    if not cle:
        return ""
    if cle in LISTES_FERMEES[colonne]:
        return cle
    contexte.remarquer("%s hors de sa liste fermée, non repris" % colonne)
    return ""


def _image_demande(ligne: dict[str, str], champ: str) -> set[str]:
    if champ != "next_action":
        return set()
    return {
        requestops._default_next_action(statut, canal)
        for statut in requestops.REQUEST_STATUSES for canal in requestops.REQUEST_CHANNELS
    } - {""}


def migrer_demande(contexte: Contexte, ligne: dict[str, str], numero: int) -> tuple[str, str]:
    statut = (ligne.get("status") or "").strip().lower()
    if statut not in requestops.REQUEST_STATUSES:
        return REFUSEE, "status : statut hors de la table déclarée"
    if not ligne.get("subject", "").strip():
        return REFUSEE, "subject : vide"
    date_lue, remarque = date_du_registre(ligne.get("received_at", ""), contexte.ecrivain.aujourdhui)
    if remarque == "futur":
        return REFUSEE, "received_at : date dans le futur"
    incident = requestops.CHANNEL_INCIDENT in (ligne.get("channel"), ligne.get("origin_kind"))
    ticket = ouvrir(contexte, ligne["subject"], "incident" if incident else "demande", date_lue, ligne.get("request_id", ""))
    contexte.tickets_par_source[("demandes_recues", ligne.get("request_id", ""))] = ticket
    valeurs = {colonne: code for colonne in ("author_role", "channel", "visibility")
               if (code := code_ferme(contexte, colonne, ligne.get(colonne, "")))}
    qui = "occupant" if valeurs.get("author_role") == "occupant" else "non_reconnu"
    demandeur, _ = contexte.ecrivain.creer_element(
        "signalement", "signalement_ouvert", {"qui": qui, "lieu": "demandeur à identifier"},
        ticket_id=ticket, date_fait=date_lue, source="registre", import_id=contexte.import_id,
    )
    if ligne.get("summary", "").strip():
        contexte.ligne("note", {"texte": tronquer(ligne["summary"], 280)[0]}, ticket, date_lue)
    if "next_action" in humaines(contexte, ligne, ("next_action",), _image_demande):
        contexte.ligne("prochaine_action", {"texte": tronquer(ligne["next_action"], 280)[0]}, ticket)
    if ligne.get("notes", "").strip():
        if ligne.get("origin_kind") == "ui_demo":
            contexte.remarquer("note de démonstration écrite par le code, non reprise")
        else:
            contexte.ligne("note", {"texte": tronquer(ligne["notes"], 280)[0]}, ticket)
    citer_documents(contexte, ticket, ligne.get("proof_ref", ""), ligne.get("source_ref", ""))
    if ligne.get("author_label", "").strip():
        contexte.remarquer("nom de l'auteur non repris")
    if ligne.get("channel") == requestops.CHANNEL_ORAL:
        contexte.remarquer("canal oral repris avec réserve (ancien défaut du module)")
    if remarque:
        valeurs["date_du_registre"] = remarque
    contexte.ligne("etat_lu_au_registre", {"registre": "demandes_recues", "statut_lu": statut, "valeurs": valeurs}, ticket)
    if statut in (requestops.STATUS_CLOSED, requestops.STATUS_DISMISSED):
        contexte.cloturer(ticket, [demandeur])
    return MIGREE, ""


def migrer_journal(contexte: Contexte, ligne: dict[str, str], numero: int) -> tuple[str, str]:
    ticket = contexte.tickets_par_source.get(("demandes_recues", ligne.get("request_id", "")))
    if not ticket:
        return REFUSEE, "request_id : demande absente"
    date_lue, remarque = date_du_registre(ligne.get("occurred_at", ""), contexte.ecrivain.aujourdhui)
    if remarque == "futur":
        return REFUSEE, "occurred_at : date dans le futur"
    envoi = _RELANCE.match(ligne.get("summary", ""))
    if envoi and jour(envoi.group(1)) is not None and envoi.group(1) <= contexte.ecrivain.aujourdhui.isoformat():
        date_lue = envoi.group(1)
        contexte.remarquer("relance datée de son envoi, lu dans le texte du formulaire")
    if ligne.get("summary", "").strip():
        contexte.ligne("note", {"texte": tronquer(ligne["summary"], 280)[0]}, ticket, date_lue)
    statut_apres = code_ferme(contexte, "status_after", ligne.get("status_after", ""))
    if statut_apres:
        contexte.ligne("etat_lu_au_registre", {"registre": "journal_demandes", "statut_lu": statut_apres,
                                               "valeurs": {}}, ticket, date_lue)
    if ligne.get("action_type", "").strip():
        contexte.remarquer("action_type non repris (aucune liste déclarée par son module)")
    if ligne.get("next_action", "").strip():
        contexte.remarquer("prochaine action du journal non reprise (celle de la demande fait foi)")
    contexte.objet_id = ticket
    return MIGREE, ""


def _statut_syndic(brut: str) -> str | None:
    cle = re.sub(r"[^A-Z0-9]+", "_", (brut or "").strip().upper()).strip("_")
    if cle in _AMBIGUS:
        return _AMBIGU
    if cle == "PRESENT":
        return "present"
    return syndicops.STATUS_ALIASES.get(cle) or (cle.lower() if cle.lower() in syndicops.ALL_STATUSES else None)


def _piece_du_registre(
    contexte: Contexte, ligne: dict[str, str], ticket: str, statut: str, libelle: str, date_lue: str,
    references: list[str], echeance: str,
) -> None:
    conseil, syndic = contexte.interlocuteur("conseil_syndical"), contexte.interlocuteur("syndic")
    piece, _ = contexte.ecrivain.creer_element(
        "piece", "piece_creee", {"libelle": libelle, "demandee_a": syndic}, ticket_id=ticket, date_fait=date_lue,
        source="registre", import_id=contexte.import_id,
    )
    canal = _CANAUX_SYNDIC.get(syndicops.normalize_channel(ligne.get("channel")), "inconnu")
    if statut in _PARTIS:
        contexte.remarquer("date d'envoi inconnue : la date de création est reprise")
        demande = contexte.ligne("echange_note", {"de": conseil, "a": syndic, "canal": canal, "attendu": "piece"},
                                 ticket, date_lue)
        contexte.ligne("piece_demandee", {"par_ligne": demande}, ticket, date_lue, element_id=piece)
        relance, quand = ligne.get("last_follow_up_at", ""), date_du_registre(ligne.get("last_follow_up_at", ""),
                                                                                contexte.ecrivain.aujourdhui)[0]
        if relance and quand:
            echange = contexte.ligne("echange_note", {"de": conseil, "a": syndic, "canal": canal}, ticket, quand)
            contexte.ligne("piece_relancee", {"par_ligne": echange}, ticket, quand, element_id=piece)
    for reference in references:
        contexte.ecrivain.lien(("document", reference), "apporte_la_piece", ("piece", piece), provenance="migration")
    if statut == "closed" and not references:
        contexte.remarquer("close sans document : réception non notée, peut-être reçue")
    if echeance:
        contexte.ligne("echeance", {"date": echeance, "origine": "le registre des demandes au syndic",
                                    "porte_sur": piece}, ticket)


def migrer_syndic(contexte: Contexte, ligne: dict[str, str], numero: int) -> tuple[str, str]:
    statut = _statut_syndic(ligne.get("status", ""))
    if statut is None:
        return REFUSEE, "status : statut hors de la table déclarée"
    if statut == _AMBIGU:
        return REFUSEE, "status : statut ambigu (vide, OBSOLETE ou A_CLASSER)"
    objet = ligne.get("subject", "").strip() or ligne.get("expected_piece", "").strip()
    if not objet:
        return REFUSEE, "subject : vide"
    date_lue, remarque = date_du_registre(ligne.get("created_at", ""), contexte.ecrivain.aujourdhui)
    if remarque == "futur":
        return REFUSEE, "created_at : date dans le futur"
    ticket = ouvrir(contexte, objet, "demande", date_lue, ligne.get("request_id", ""))
    libelle = tronquer(ligne.get("expected_piece", "").strip() or objet, 120)[0]
    references = [contexte.doc(r) for r in (ligne.get("response_ref", ""), ligne.get("proof_ref", ""))]
    references = [r for r in references if r]
    echeance = date_du_registre(ligne.get("due_at", ""), date.max)[0]
    valeurs: dict[str, str] = {}
    if statut == "answered":
        valeurs["reponse"] = "le syndic a répondu, selon le registre"
    if statut in _SANS_PIECE and not references:
        valeurs["piece_lue"] = libelle
        if echeance:
            valeurs["echeance_lue"] = echeance
        if statut == "present":
            contexte.remarquer("PRESENT sans doc_id de l'inventaire : document à rattacher")
            valeurs["piece"] = schema.DOCUMENT_A_RATTACHER
    else:
        _piece_du_registre(contexte, ligne, ticket, statut, libelle, date_lue, references, echeance)
    citer_documents(contexte, ticket, ligne.get("origin_ref", ""))
    if remarque:
        valeurs["date_du_registre"] = remarque
    contexte.ligne("etat_lu_au_registre", {"registre": "demandes_syndic", "statut_lu": statut, "valeurs": valeurs}, ticket)
    if statut == "closed":
        contexte.cloturer(ticket)
    return MIGREE, ""


FORMES = (
    Forme("demandes_recues", tuple(requestops.REQUEST_FIELDS), lambda l: l.get("request_id", ""), migrer_demande,
          libres=("subject", "summary", "notes", "next_action"), colonne_identifiant="request_id",
          ecrivains=(requestops.write_request_register,)),
    Forme("demandes_syndic", tuple(syndicops.SYNDIC_REQUEST_FIELDS),
          lambda l: l.get("request_id") or syndicops._stable_request_id(l), migrer_syndic,
          libres=("subject", "expected_piece"), colonne_identifiant="request_id",
          ecrivains=(syndicops.write_syndic_requests,)),
    Forme("journal_demandes", tuple(requestops.ACTION_LOG_FIELDS), lambda l: l.get("journal_id", ""), migrer_journal,
          libres=("summary",), colonne_identifiant="journal_id", ecrivains=(requestops.write_request_action_log,)),
)
