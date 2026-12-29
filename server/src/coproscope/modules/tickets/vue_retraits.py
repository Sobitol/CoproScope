# -*- coding: utf-8 -*-
from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

from . import contenu, etats, etats_elements, gestes_cloture, gestes_liens, gestes_pieces, lecture, schema
from .contenu import GesteInformatif, GesteRefuse
from .gestes import Fait, ticket_de_l_element
from .liens import ETEINT, PROPOSE, couple, derniers_passages, resoudre

AUTEUR = schema.AUTEUR_PAR_DEFAUT

MOTIFS_DE_RETRAIT = {"plus_necessaire": "Plus nécessaire", "obtenue_autrement": "Obtenue autrement",
                     "demandee_par_erreur": "Demandée par erreur"}
MOTIF_AUTRE = "autre"
MOTIF_MAX = contenu.CLES_PAR_TYPE["piece_abandonnee"]["motif"].longueur
LIBELLE_AUTRE = "Autre"
QUESTION_DU_MOTIF = "Pourquoi la retirer ?"

LIEN_CLOS = "Rouvrez le ticket pour retirer ce lien : il a servi à le clore."
LIEN_DEJA_RETIRE = "Ce lien est déjà retiré."
LIEN_A_TRANCHER = "Ce lien est encore une proposition : confirmez-le ou refusez-le."
PIECE_PAS_A_RETIRER = {
    "recue": "Un document a été reçu pour cette pièce : si ce n'est pas la bonne, écartez-le avec « Pas la bonne pièce ».",
    "abandonnee": "Cette pièce est déjà retirée de la demande.",
}
PIECE_NE_SE_RETIRE_PLUS = "Cette pièce ne se retire plus : elle n'est ni à demander, ni demandée."
SANS_DOCUMENT = "Aucun document n'a été reçu pour cette pièce."
PIECE_DEJA_REMISE = "Cette pièce est déjà remise dans la demande."


def _lire(formulaire: Mapping[str, str], cle: str, nom: str) -> str:
    valeur = str(formulaire.get(cle, "")).strip()
    if not valeur:
        raise GesteRefuse("%s : à préciser" % nom)
    return valeur


def _extremites(lien: Mapping[str, str]) -> tuple[tuple[str, str], tuple[str, str]]:
    return (lien["source_kind"], lien["source_id"]), (lien["target_kind"], lien["target_id"])


def lien_du_ticket(vue: etats_elements.Lecture, lien: Mapping[str, str], ticket: str) -> bool:
    return any((genre == "ticket" and identifiant == ticket) or vue.ticket_de((genre, identifiant)) == ticket
               for genre, identifiant in _extremites(lien))


def retirer_lien(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    ticket, lien_id = _lire(formulaire, "ticket", "Ticket"), _lire(formulaire, "lien", "Lien")
    magasin = lecture.lire(instance)
    lien = magasin.lien(lien_id)
    vue = etats_elements.lire(magasin)
    if lien is None or not lien_du_ticket(vue, lien, ticket):
        raise GesteRefuse("Lien : il n'est pas dans ce ticket")
    etat = resoudre(magasin.liens, derniers_passages(magasin.journal)).get(couple(lien))
    if etat is None or etat.statut == ETEINT:
        raise GesteInformatif(LIEN_DEJA_RETIRE)
    if etat.statut == PROPOSE:
        raise GesteInformatif(LIEN_A_TRANCHER)
    if etat.relation == "regroupe_dans":
        return gestes_cloture.separer(instance, etat.source[1], maintenant=maintenant, auteur=auteur)
    if etat.relation == "apporte_la_piece":
        raise GesteRefuse("Lien : un document reçu s'écarte par « Pas la bonne pièce »")
    if etat.relation == "regle_par":
        source = etats.calculer(magasin, maintenant.date()).ticket(etat.source[1])
        if source is not None and not source.ouvert and source.motif == "regle_par" and len(source.regle_par) <= 1:
            raise GesteInformatif(LIEN_CLOS)
    return gestes_liens.defaire(instance, lien_id, maintenant=maintenant, auteur=auteur)


def motif_du_retrait(formulaire: Mapping[str, str]) -> str:
    code = str(formulaire.get("motif", "")).strip()
    if code in MOTIFS_DE_RETRAIT:
        return MOTIFS_DE_RETRAIT[code]
    if code == MOTIF_AUTRE:
        libre = " ".join(str(formulaire.get("motif_libre", "")).split())
        if len(libre) > MOTIF_MAX:
            raise GesteRefuse("Pourquoi : %d caractères au plus" % MOTIF_MAX)
        if libre:
            return libre
    raise GesteRefuse("Pourquoi : à préciser")


def _piece(magasin: lecture.Magasin, ticket: str, piece: str, jour: datetime) -> Any:
    etat = etats.calculer(magasin, jour.date()).ticket(ticket)
    trouvee = next((p for p in (etat.pieces if etat is not None else ()) if p.element_id == piece), None)
    if trouvee is None:
        raise GesteRefuse("Pièce : elle n'est pas dans ce ticket")
    return trouvee


def retirer_piece(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    ticket, piece = _lire(formulaire, "ticket", "Ticket"), _lire(formulaire, "piece", "Pièce")
    motif = motif_du_retrait(formulaire)
    etat = _piece(lecture.lire(instance), ticket, piece, maintenant)
    if etat.etat not in ("a_demander", "demandee"):
        raise GesteInformatif(PIECE_PAS_A_RETIRER.get(etat.etat, PIECE_NE_SE_RETIRE_PLUS))
    return gestes_pieces.abandonner_piece(instance, piece, motif, maintenant=maintenant, auteur=auteur)


def ecarter_le_document(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    ticket, piece = _lire(formulaire, "ticket", "Ticket"), _lire(formulaire, "piece", "Pièce")
    etat = _piece(lecture.lire(instance), ticket, piece, maintenant)
    if etat.etat != "recue" or not etat.recue_par:
        raise GesteInformatif(SANS_DOCUMENT)
    return gestes_pieces.pas_la_bonne_piece(instance, piece, etat.recue_par, maintenant=maintenant, auteur=auteur)


def remettre(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    ticket, identifiant = _lire(formulaire, "ticket", "Ticket"), _lire(formulaire, "ligne", "Ligne")
    magasin = lecture.lire(instance)
    lien = magasin.lien(identifiant)
    if lien is not None:
        if not lien_du_ticket(etats_elements.lire(magasin), lien, ticket):
            raise GesteRefuse("Lien : il n'est pas dans ce ticket")
        return gestes_liens.remettre(instance, identifiant, maintenant=maintenant, auteur=auteur)
    ligne = magasin.ligne(identifiant)
    if ligne is None or ligne.type != "piece_abandonnee" or ticket_de_l_element(magasin, ligne.element_id) != ticket:
        raise GesteRefuse("Annuler : cette ligne n'est pas dans ce ticket, ou ne se remet pas")
    if identifiant in etats_elements.retraits_du_journal(magasin.journal):
        raise GesteInformatif(PIECE_DEJA_REMISE)
    return gestes_liens.annuler_ligne(instance, identifiant, maintenant=maintenant, auteur=auteur)
