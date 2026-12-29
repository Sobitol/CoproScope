# -*- coding: utf-8 -*-
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Iterator, Sequence

from . import attentes, ecriture, lecture, schema
from .contenu import GesteInformatif, GesteRefuse
from .etats_elements import lire as digerer
from .ecriture import Ecrivain
from .lecture import Magasin

AUTEUR = schema.AUTEUR_PAR_DEFAUT
ROLES_DECLARES = (attentes.CONSEIL, attentes.SYNDIC)


@dataclass(frozen=True)
class Fait:

    ligne_id: str = ""
    ticket_id: str = ""
    numero: str = ""
    element_id: str = ""
    lien_id: str = ""
    interlocuteur_id: str = ""


@contextmanager
def geste(instance: Any, maintenant: datetime, auteur: str) -> Iterator[tuple[Ecrivain, Magasin]]:
    with ecriture.transaction(instance, maintenant=maintenant, auteur=auteur) as ecrivain:
        yield ecrivain, lecture.lire_connexion(ecrivain.connexion)


@contextmanager
def geste_avec_roles(
    instance: Any, maintenant: datetime, auteur: str,
) -> Iterator[tuple[Ecrivain, Magasin, dict[str, str]]]:
    with ecriture.transaction(instance, maintenant=maintenant, auteur=auteur) as ecrivain:
        magasin = lecture.lire_connexion(ecrivain.connexion)
        absents = [role for role in ROLES_DECLARES if not magasin.interlocuteurs_de(role)]
        if absents:
            declarant = ecrivain.au_nom_de(schema.AUTEUR_DE_LA_DECLARATION)
            for role in absents:
                declarant.creer_interlocuteur({"categorie": role})
            magasin = lecture.lire_connexion(ecrivain.connexion)
        yield ecrivain, magasin, {role: magasin.interlocuteurs_de(role)[0] for role in ROLES_DECLARES}


def declarer_les_roles(instance: Any, *, maintenant: datetime, auteur: str = AUTEUR) -> dict[str, str]:
    with geste_avec_roles(instance, maintenant, auteur) as (_, _, roles):
        return roles


def exiger_ticket(magasin: Magasin, ticket_id: str) -> None:
    if magasin.ticket(ticket_id) is None:
        raise GesteRefuse("ticket inconnu")


def exiger_element(magasin: Magasin, element_id: str, nature: str) -> None:
    element = magasin.element(element_id)
    if element is None or element["nature"] != nature:
        raise GesteRefuse("%s inconnu" % nature)


def exiger_ligne(magasin: Magasin, ligne_id: str, *types: str) -> lecture.Ligne:
    ligne = magasin.ligne(ligne_id)
    if ligne is None or (types and ligne.type not in types):
        raise GesteRefuse("ligne inconnue%s" % (" (attendue : %s)" % ", ".join(types) if types else ""))
    return ligne


def exiger_interlocuteur(magasin: Magasin, interlocuteur_id: str) -> None:
    if magasin.interlocuteur(interlocuteur_id) is None:
        raise GesteRefuse("interlocuteur inconnu")


def ticket_de_l_element(magasin: Magasin, element_id: str) -> str:
    element = magasin.element(element_id)
    if element is None:
        raise GesteRefuse("élément inconnu")
    ticket_id = element["ticket_origine"]
    for ligne in magasin.journal:
        if ligne.type == "signalement_detache" and ligne.element_id == element_id:
            ticket_id = str(ligne.contenu["vers_ticket"])
    return ticket_id


def exiger_fin_d_urgence(ecrivain: Ecrivain, jusqu_au: str) -> None:
    if jusqu_au and jusqu_au < ecrivain.aujourdhui.isoformat():
        raise GesteRefuse("urgence : la date de fin est passée")


def ouvrir(
    instance: Any,
    objet: str,
    type_ticket: str = "",
    *,
    maintenant: datetime,
    auteur: str = AUTEUR,
    date_fait: str = "",
    parties_communes: Sequence[str] = (),
    theme: str = "",
    lots: Iterable[str] = (),
    niveau: str = "",
    jusqu_au: str = "",
    description: str = "",
) -> Fait:
    if jusqu_au and not niveau:
        raise GesteRefuse("ticket : une fin d'urgence demande un niveau d'urgence")
    with geste(instance, maintenant, auteur) as (ecrivain, _):
        exiger_fin_d_urgence(ecrivain, jusqu_au)
        ticket_id, numero, ligne_id = ecrivain.ouvrir_ticket(objet, type_ticket, date_fait=date_fait)
        if description.strip():
            ecrivain.ligne("description", {"texte": description.strip()}, ticket_id=ticket_id, date_fait=date_fait)
        if parties_communes or theme:
            ecrivain.ligne(
                "concerne", {"parties_communes": list(parties_communes), "theme": theme},
                ticket_id=ticket_id, date_fait=date_fait,
            )
        for lot in lots:
            ecrivain.lien(("ticket", ticket_id), "concerne_le_lot", ("lot", lot), provenance="pose")
        if niveau:
            ecrivain.ligne(
                "urgence_declaree", {"niveau": niveau, "jusqu_au": jusqu_au}, ticket_id=ticket_id, date_fait=date_fait,
            )
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, numero=numero)


def _ligne_du_ticket(
    instance: Any, ticket_id: str, type_ligne: str, contenu: dict[str, Any], *,
    maintenant: datetime, auteur: str, date_fait: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        ligne_id = ecrivain.ligne(type_ligne, contenu, ticket_id=ticket_id, date_fait=date_fait)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def corriger_objet(instance: Any, ticket_id: str, objet: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    return _ligne_du_ticket(instance, ticket_id, "objet", {"objet": objet}, maintenant=maintenant, auteur=auteur)


def description_en_cours(magasin: Magasin, ticket_id: str) -> str:
    lignes = [l for l in digerer(magasin).lignes_propres(ticket_id) if l.type == "description"]
    return str(lignes[-1].contenu.get("texte", "")).strip() if lignes else ""


def decrire(instance: Any, ticket_id: str, texte: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        texte = texte.strip()
        courante = description_en_cours(magasin, ticket_id)
        if not texte and not courante:
            raise GesteInformatif("Ce ticket n'a pas de description à retirer.")
        if texte == courante:
            raise GesteInformatif("Cette description est déjà celle du ticket.")
        ligne_id = ecrivain.ligne("description", {"texte": texte}, ticket_id=ticket_id)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id)


def changer_type(instance: Any, ticket_id: str, type_ticket: str, *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    return _ligne_du_ticket(
        instance, ticket_id, "type_ticket", {"type_ticket": type_ticket}, maintenant=maintenant, auteur=auteur
    )


def ecrire_concerne(
    instance: Any, ticket_id: str, *, maintenant: datetime, auteur: str = AUTEUR,
    parties_communes: Sequence[str] = (), theme: str = "",
) -> Fait:
    return _ligne_du_ticket(
        instance, ticket_id, "concerne", {"parties_communes": list(parties_communes), "theme": theme},
        maintenant=maintenant, auteur=auteur,
    )


def noter(
    instance: Any, ticket_id: str, texte: str, *, maintenant: datetime, auteur: str = AUTEUR,
    date_fait: str = "",
) -> Fait:
    return _ligne_du_ticket(
        instance, ticket_id, "note", {"texte": texte}, maintenant=maintenant, auteur=auteur,
        date_fait=date_fait,
    )


def declarer_interlocuteur(
    instance: Any, categorie: str, *, maintenant: datetime, auteur: str = AUTEUR,
    libelle: str = "", personne: str = "", groupe: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        if groupe:
            exiger_interlocuteur(magasin, groupe)
        interlocuteur_id, ligne_id = ecrivain.creer_interlocuteur(
            {"categorie": categorie, "libelle": libelle, "personne": personne, "groupe": groupe}
        )
    return Fait(ligne_id=ligne_id, interlocuteur_id=interlocuteur_id)


def corriger_interlocuteur(
    instance: Any, interlocuteur_id: str, categorie: str, *, maintenant: datetime,
    auteur: str = AUTEUR, libelle: str = "", personne: str = "", groupe: str = "",
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_interlocuteur(magasin, interlocuteur_id)
        if groupe:
            exiger_interlocuteur(magasin, groupe)
        ligne_id = ecrivain.ligne("interlocuteur", {
            "interlocuteur": interlocuteur_id, "categorie": categorie, "libelle": libelle,
            "personne": personne, "groupe": groupe,
        })
    return Fait(ligne_id=ligne_id, interlocuteur_id=interlocuteur_id)


def _exiger_relation(relation: str) -> None:
    if relation not in ("signale", "informe"):
        raise GesteRefuse("échange : relation au signalement hors liste (signale, informe)")


def ecrire_echange(
    ecrivain: Ecrivain,
    magasin: Magasin,
    ticket_id: str,
    *,
    de: str,
    a: str,
    canal: str,
    date_fait: str = "",
    resume: str = "",
    attendu: str = "",
    nature: str = "",
    repond_a: str = "",
    signalement: str = "",
    relation: str = "signale",
) -> Fait:
    _exiger_relation(relation)
    if ticket_id:
        exiger_ticket(magasin, ticket_id)
    exiger_interlocuteur(magasin, de)
    exiger_interlocuteur(magasin, a)
    if de == a:
        raise GesteRefuse("échange : l'expéditeur et le destinataire sont le même interlocuteur")
    if repond_a:
        exiger_ligne(magasin, repond_a, "echange_note")
    if signalement:
        exiger_element(magasin, signalement, "signalement")
        if ticket_de_l_element(magasin, signalement) != ticket_id:
            raise GesteRefuse("échange : le signalement n'est pas dans ce ticket")
    ligne_id = ecrivain.ligne("echange_note", {
        "de": de, "a": a, "canal": canal, "resume": resume, "attendu": attendu,
        "nature": nature, "repond_a": repond_a,
    }, ticket_id=ticket_id, date_fait=date_fait)
    lien_id = ""
    if signalement:
        lien_id = ecrivain.lien(
            ("ligne", ligne_id), relation, ("signalement", signalement), provenance="pose",
            ligne_id=ligne_id,
        )
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, lien_id=lien_id)


def noter_echange(
    instance: Any,
    ticket_id: str,
    *,
    de: str,
    a: str,
    canal: str,
    maintenant: datetime,
    auteur: str = AUTEUR,
    date_fait: str = "",
    resume: str = "",
    attendu: str = "",
    nature: str = "",
    repond_a: str = "",
    signalement: str = "",
    relation: str = "signale",
) -> Fait:
    _exiger_relation(relation)
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        return ecrire_echange(
            ecrivain, magasin, ticket_id, de=de, a=a, canal=canal, date_fait=date_fait, resume=resume,
            attendu=attendu, nature=nature, repond_a=repond_a, signalement=signalement, relation=relation,
        )


def ajouter_signalement(
    instance: Any,
    ticket_id: str,
    *,
    qui: str,
    maintenant: datetime,
    auteur: str = AUTEUR,
    personne: str = "",
    lieu: str = "",
    lots: Iterable[str] = (),
    date_fait: str = "",
) -> Fait:
    if (qui == "personne") != bool(personne):
        raise GesteRefuse("signalement : une personne du fichier se nomme par son identifiant, et seulement elle")
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_ticket(magasin, ticket_id)
        if personne and any(
            ligne.type == "signalement_ouvert" and ligne.contenu.get("personne") == personne
            and ticket_de_l_element(magasin, ligne.element_id) == ticket_id
            for ligne in magasin.journal
        ):
            raise GesteRefuse("signalement : cette personne a déjà un signalement dans ce ticket")
        element_id, ligne_id = ecrivain.creer_element(
            "signalement", "signalement_ouvert", {"qui": qui, "personne": personne, "lieu": lieu},
            ticket_id=ticket_id, date_fait=date_fait,
        )
        for lot in lots:
            ecrivain.lien(("signalement", element_id), "concerne_le_lot", ("lot", lot), provenance="pose",
                          ligne_id=ligne_id)
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, element_id=element_id)


def detacher_signalement(
    instance: Any, signalement: str, *, vers_ticket: str, maintenant: datetime, auteur: str = AUTEUR,
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_element(magasin, signalement, "signalement")
        exiger_ticket(magasin, vers_ticket)
        depuis = ticket_de_l_element(magasin, signalement)
        if depuis == vers_ticket:
            raise GesteRefuse("signalement : il est déjà dans ce ticket")
        ligne_id = ecrivain.ligne(
            "signalement_detache", {"vers_ticket": vers_ticket}, ticket_id=depuis, element_id=signalement
        )
    return Fait(ligne_id=ligne_id, ticket_id=vers_ticket, element_id=signalement)


def detacher_vers_nouveau_ticket(
    instance: Any, signalement: str, objet: str, type_ticket: str = "", *, maintenant: datetime,
    auteur: str = AUTEUR,
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_element(magasin, signalement, "signalement")
        depuis = ticket_de_l_element(magasin, signalement)
        ticket_id, numero, _ = ecrivain.ouvrir_ticket(objet, type_ticket)
        ligne_id = ecrivain.ligne(
            "signalement_detache", {"vers_ticket": ticket_id}, ticket_id=depuis, element_id=signalement
        )
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, numero=numero, element_id=signalement)


def ne_pas_prevenir(
    instance: Any, signalement: str, motif: str, *, maintenant: datetime, auteur: str = AUTEUR,
) -> Fait:
    with geste(instance, maintenant, auteur) as (ecrivain, magasin):
        exiger_element(magasin, signalement, "signalement")
        ticket_id = ticket_de_l_element(magasin, signalement)
        ligne_id = ecrivain.ligne(
            "ne_pas_prevenir", {"motif": motif}, ticket_id=ticket_id, element_id=signalement
        )
    return Fait(ligne_id=ligne_id, ticket_id=ticket_id, element_id=signalement)
