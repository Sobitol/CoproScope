# -*- coding: utf-8 -*-
from __future__ import annotations

from datetime import datetime
from typing import Any, Sequence

from . import lecture, schema
from .contenu import GesteRefuse
from .ecriture import Ecrivain
from .gestes import (
    AUTEUR,
    Fait,
    exiger_element,
    exiger_fin_d_urgence,
    exiger_interlocuteur,
    exiger_ligne,
    exiger_ticket,
    geste,
    ticket_de_l_element,
)
from .lecture import Magasin
from .liens import EN_VIGUEUR, couple, derniers_passages, resoudre


def ecrire_piece(
    ecrivain: Ecrivain, magasin: Magasin, ticket_id: str, libelle: str, *, nature_piece: str = "",
    demandee_a: str = "", demande: str = "", date_fait: str = "",
) -> Fait:
    exiger_ticket(magasin, ticket_id)
    if demandee_a:
        exiger_interlocuteur(magasin, demandee_a)
    element_id, ligne_id = ecrivain.creer_element(
        "piece", "piece_creee",
        {"libelle": libelle, "nature_piece": nature_piece, "demandee_a": demandee_a, "demande": demande},
        ticket_id=ticket_id, date_fait=date_fait,
    )
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, element_id=element_id)


def creer_piece(
    instance: Any, ticket_id: str, libelle: str, *, maintenant: datetime, auteur: str = AUTEUR,
    nature_piece: str = "", demandee_a: str = "", demande: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        return ecrire_piece(ecrivain, magasin, ticket_id, libelle, nature_piece=nature_piece, demandee_a=demandee_a,
                            demande=demande)


def _ligne_de_piece(
    instance: Any, piece: str, type_ligne: str, contenu: dict[str, Any], *, maintenant: datetime,
    auteur: str, echange: str = "", deja_demandee: bool = False,
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_element(magasin, piece, "piece")
        ticket_id = ticket_de_l_element(magasin, piece)
        if echange:
            ligne = exiger_ligne(magasin, echange, "echange_note")
            if ligne.ticket_id != ticket_id:
                raise GesteRefuse("pièce : l'échange cité n'est pas dans le ticket de la pièce")
        if deja_demandee and not any(
            l.type == "piece_demandee" and l.element_id == piece for l in magasin.journal
        ):
            raise GesteRefuse("pièce : elle n'a pas encore été demandée")
        ligne_id = ecrivain.ligne(type_ligne, contenu, ticket_id=ticket_id, element_id=piece)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, element_id=piece)


def demander_piece(instance: Any, piece: str, *, par_ligne: str, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    return _ligne_de_piece(
        instance, piece, "piece_demandee", {"par_ligne": par_ligne}, maintenant=maintenant,
        auteur=auteur, echange=par_ligne,
    )


def relancer_piece(instance: Any, piece: str, *, par_ligne: str, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    return _ligne_de_piece(
        instance, piece, "piece_relancee", {"par_ligne": par_ligne}, maintenant=maintenant,
        auteur=auteur, echange=par_ligne, deja_demandee=True,
    )


def abandonner_piece(instance: Any, piece: str, motif: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    return _ligne_de_piece(
        instance, piece, "piece_abandonnee", {"motif": motif}, maintenant=maintenant, auteur=auteur
    )


def marquer_recue(
    instance: Any, piece: str, doc_id: str, *, maintenant: datetime, auteur: str = AUTEUR, date_fait: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_element(magasin, piece, "piece")
        if date_fait and date_fait > ecrivain.aujourdhui.isoformat():
            raise GesteRefuse("réception : la date du fait est à venir")
        ticket_id = ticket_de_l_element(magasin, piece)
        ligne_id = ecrivain.ligne("piece_recue", {}, ticket_id=ticket_id, element_id=piece, date_fait=date_fait)
        lien_id = ecrivain.lien(("document", doc_id), "apporte_la_piece", ("piece", piece), provenance="pose",
                                ligne_id=ligne_id)
    return Fait(lien_id=lien_id, ligne_id=ligne_id, ticket_id=ticket_id, element_id=piece)


def pas_la_bonne_piece(instance: Any, piece: str, lien: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_element(magasin, piece, "piece")
        ticket_id = ticket_de_l_element(magasin, piece)
        etats = resoudre(magasin.liens, derniers_passages(magasin.journal))
        cible = magasin.lien(lien)
        if cible is None or cible["relation"] != "apporte_la_piece" or cible["target_id"] != piece:
            raise GesteRefuse("pièce : ce lien n'apporte pas cette pièce")
        etat = etats.get(couple(cible))
        if etat is None or etat.statut != EN_VIGUEUR:
            raise GesteRefuse("pièce : ce lien n'est pas en vigueur")
        ligne_id = ecrivain.ligne("pas_la_bonne_piece", {"lien": lien}, ticket_id=ticket_id, element_id=piece)
        lien_id = ecrivain.lien(
            etat.source, "apporte_la_piece", etat.cible, provenance="defait",
            repond_a_lien=etat.decisif["lien_id"], ligne_id=ligne_id,
        )
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, element_id=piece, lien_id=lien_id)


CATEGORIES_QUI_FAIT = ("conseil_syndical", "syndic")


def exiger_qui(magasin: Magasin, interlocuteur_id: str) -> None:
    exiger_interlocuteur(magasin, interlocuteur_id)
    categorie = magasin.categories_des_interlocuteurs.get(interlocuteur_id, "")
    if categorie not in CATEGORIES_QUI_FAIT and not schema.est_une_entreprise(categorie):
        raise GesteRefuse("tâche : celui qui la fait est le conseil, le syndic ou une entreprise")


def ecrire_etape(
    ecrivain: Ecrivain, ticket_id: str, libelle: str, position: int, *, resolution: bool = False,
    sous_etape_de: str = "", qui: str = "", prevue_le: str = "", element_id: str = "", date_fait: str = "",
) -> Fait:
    courant = lecture.lire_connexion(ecrivain.connexion)
    exiger_ticket(courant, ticket_id)
    if sous_etape_de:
        exiger_element(courant, sous_etape_de, "etape")
        if ticket_de_l_element(courant, sous_etape_de) != ticket_id:
            raise GesteRefuse("tâche : la tâche mère n'est pas dans ce ticket")
    if qui:
        exiger_qui(courant, qui)
    element_id, ligne_id = ecrivain.creer_element(
        "etape", "etape_ajoutee",
        {"libelle": libelle, "position": position, "resolution": "oui" if resolution else "",
         "sous_etape_de": sous_etape_de, "qui": qui, "prevue_le": prevue_le},
        ticket_id=ticket_id, element_id=element_id, date_fait=date_fait,
    )
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, element_id=element_id)


def ajouter_etape(
    instance: Any, ticket_id: str, libelle: str, position: int, *, maintenant: datetime, auteur: str = AUTEUR,
    resolution: bool = False, sous_etape_de: str = "", qui: str = "", prevue_le: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, _):
        return ecrire_etape(ecrivain, ticket_id, libelle, position, resolution=resolution,
                            sous_etape_de=sous_etape_de, qui=qui, prevue_le=prevue_le)


def modifier_etape(
    instance: Any, etape: str, *, maintenant: datetime, auteur: str = AUTEUR, libelle: str = "",
    position: int | None = None, resolution: bool | None = None, qui: str = "", prevue_le: str = "",
) -> Fait:
    contenu: dict[str, Any] = {"libelle": libelle}
    if position is not None:
        contenu["position"] = position
    if resolution is not None:
        contenu["resolution"] = "oui" if resolution else "non"
    if qui:
        contenu["qui"] = qui
    if prevue_le:
        contenu["prevue_le"] = prevue_le
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_element(magasin, etape, "etape")
        ticket_id = ticket_de_l_element(magasin, etape)
        if qui:
            exiger_qui(magasin, qui)
        ligne_id = ecrivain.ligne("etape_modifiee", contenu, ticket_id=ticket_id, element_id=etape)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, element_id=etape)


def franchir_etape(
    instance: Any, etape: str, *, maintenant: datetime, auteur: str = AUTEUR, par: str = "", date_fait: str = "",
) -> Fait:
    return _ligne_d_etape(
        instance, etape, "etape_franchie", {"par": par}, maintenant=maintenant, auteur=auteur, date_fait=date_fait
    )


def _ligne_d_etape(
    instance: Any, etape: str, type_ligne: str, contenu: dict[str, Any], *, maintenant: datetime,
    auteur: str, date_fait: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_element(magasin, etape, "etape")
        ticket_id = ticket_de_l_element(magasin, etape)
        par = contenu.get("par", "")
        if par and magasin.ligne(par) is None and magasin.lien(par) is None:
            raise GesteRefuse("étape : le fait qui la franchit est inconnu")
        ligne_id = ecrivain.ligne(type_ligne, contenu, ticket_id=ticket_id, element_id=etape, date_fait=date_fait)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, element_id=etape)


def poser_echeance(
    ecrivain: Ecrivain, ticket_id: str, date: str, origine: str, *, porte_sur: str = "", date_fait: str = "",
) -> Fait:
    courant = lecture.lire_connexion(ecrivain.connexion)
    exiger_ticket(courant, ticket_id)
    if porte_sur and courant.element(porte_sur) is None and courant.ligne(porte_sur) is None:
        raise GesteRefuse("échéance : ce qu'elle vise est inconnu")
    ligne_id = ecrivain.ligne(
        "echeance", {"date": date, "origine": origine, "porte_sur": porte_sur}, ticket_id=ticket_id,
        date_fait=date_fait,
    )
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def ecrire_echeance(
    instance: Any, ticket_id: str, date: str, origine: str, *, maintenant: datetime, auteur: str = AUTEUR,
    porte_sur: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, _):
        return poser_echeance(ecrivain, ticket_id, date, origine, porte_sur=porte_sur)


def ecrire_prochaine_action(
    instance: Any, ticket_id: str, texte: str, *, maintenant: datetime, auteur: str = AUTEUR, date: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        ligne_id = ecrivain.ligne("prochaine_action", {"texte": texte, "date": date}, ticket_id=ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def prendre_en_charge(
    instance: Any, ticket_id: str, *, maintenant: datetime, auteur: str = AUTEUR, membre: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        if membre:
            exiger_interlocuteur(magasin, membre)
        ligne_id = ecrivain.ligne("attribution", {"membre": membre}, ticket_id=ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def declarer_urgence(
    instance: Any, ticket_id: str, *, maintenant: datetime, niveau: str, auteur: str = AUTEUR, jusqu_au: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        exiger_fin_d_urgence(ecrivain, jusqu_au)
        ligne_id = ecrivain.ligne("urgence_declaree", {"niveau": niveau, "jusqu_au": jusqu_au}, ticket_id=ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def lever_urgence(instance: Any, ticket_id: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        ligne_id = ecrivain.ligne("urgence_levee", {}, ticket_id=ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def constater(
    instance: Any, ticket_id: str, texte: str, *, maintenant: datetime, auteur: str = AUTEUR,
    signalements: Sequence[str] = (), date_fait: str = "", resolution: bool = True,
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        for signalement in signalements:
            exiger_element(magasin, signalement, "signalement")
        ligne_id = ecrivain.ligne(
            "constat", {"texte": texte, "signalements": list(signalements),
                        "resolution": "oui" if resolution else "non"}, ticket_id=ticket_id, date_fait=date_fait,
        )
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def marquer_relu(instance: Any, ticket_id: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        if (magasin.ticket(ticket_id) or {}).get("provenance") != "migration":
            raise GesteRefuse("relu : seul un ticket repris d'un registre se relit")
        ligne_id = ecrivain.ligne("relu", {}, ticket_id=ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def dire_pas_de_document(
    instance: Any, ticket_id: str, *, maintenant: datetime, auteur: str = AUTEUR, motif: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        ligne_id = ecrivain.ligne("pas_de_document", {"motif": motif}, ticket_id=ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def qualifier_message(instance: Any, ligne: str, nature: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        cible = exiger_ligne(magasin, ligne, "echange_note")
        ligne_id = ecrivain.ligne("nature_message", {"ligne": ligne, "nature": nature}, ticket_id=cible.ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=cible.ticket_id)


def ne_regle_pas(instance: Any, ticket_id: str, ligne: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        exiger_ligne(magasin, ligne, "echange_note")
        ligne_id = ecrivain.ligne("ne_regle_pas", {"ligne": ligne}, ticket_id=ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)
