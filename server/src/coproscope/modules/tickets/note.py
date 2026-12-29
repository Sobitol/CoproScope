# -*- coding: utf-8 -*-
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterator, Mapping, Sequence

from . import attentes, contenu, reperes
from .contenu import GesteRefuse
from .ecriture import Ecrivain, nouvel_identifiant
from .gestes import AUTEUR, exiger_interlocuteur, exiger_ticket, geste, geste_avec_roles
from . import gestes_liens
from .gestes_liens import ecrire_citation
from .gestes_pieces import ecrire_etape, ecrire_piece, poser_echeance
from .gestes_relance import ecrire_relance
from .lecture import Magasin

MENTIONS = ("document", "ticket", "interlocuteur")
GENRES_A_SIGNE = reperes.GENRES_A_SIGNE
NOMBRE_MAX_PAR_DEMANDE = 99


@dataclass(frozen=True)
class Tache:

    cle: str
    libelle: str
    sous_tache_de: str = ""
    sous_etape_de: str = ""
    qui: str = ""
    qui_cle: str = ""
    prevue_le: str = ""
    echeance: str = ""
    origine: str = ""


@dataclass(frozen=True)
class Demande:

    cle: str
    nombre: int = 1
    nature: str = "devis"
    au_syndic: bool = True


@dataclass(frozen=True)
class Entreprise:

    cle: str = ""
    libelle: str = ""
    interlocuteur: str = ""


@dataclass(frozen=True)
class Mention:

    genre: str
    cible: str
    signe: str = ""


@dataclass(frozen=True)
class NoteEnregistree:

    ticket_id: str
    ligne_id: str = ""
    etapes: Mapping[str, str] = field(default_factory=dict)
    demandes: Mapping[str, tuple[str, tuple[str, ...]]] = field(default_factory=dict)
    entreprises: Mapping[str, str] = field(default_factory=dict)
    relance: str = ""
    liens: tuple[str, ...] = ()


def _faute(message: str) -> GesteRefuse:
    return GesteRefuse("note : " + message)


def _poser(definitifs: dict[tuple[str, str], str], genre: str, cle: str, valeur: str) -> None:
    if not contenu.identifiant_valide(cle):
        raise _faute("une clé provisoire n'a pas la forme d'une clé")
    if definitifs.get((genre, cle), valeur) != valeur:
        raise _faute("une clé provisoire est répétée")
    definitifs[(genre, cle)] = valeur


def _definitifs(taches: Sequence[Tache], demandes: Sequence[Demande], entreprises: Sequence[Entreprise],
                mentions: Sequence[Mention]) -> dict[tuple[str, str], str]:
    definitifs: dict[tuple[str, str], str] = {}
    for tache in taches:
        if ("etape", tache.cle) in definitifs:
            raise _faute("une clé provisoire est répétée")
        _poser(definitifs, "etape", tache.cle, nouvel_identifiant("ET"))
    for demande in demandes:
        if ("demande", demande.cle) in definitifs:
            raise _faute("une clé provisoire est répétée")
        _poser(definitifs, "demande", demande.cle, nouvel_identifiant("DM"))
    for entreprise in entreprises:
        if bool(entreprise.interlocuteur) == bool(entreprise.cle):
            raise _faute("une entreprise est connue (son identifiant) ou écrite à la main (sa clé et son nom)")
        if entreprise.interlocuteur:
            _poser(definitifs, "interlocuteur", entreprise.interlocuteur, entreprise.interlocuteur)
        else:
            if not entreprise.libelle.strip():
                raise _faute("une entreprise écrite à la main porte un nom")
            if ("interlocuteur", entreprise.cle) in definitifs:
                raise _faute("une clé provisoire est répétée")
            _poser(definitifs, "interlocuteur", entreprise.cle, nouvel_identifiant("IN"))
    for mention in mentions:
        if mention.signe:
            if mention.genre not in gestes_liens.RELATIONS_PAR_SIGNE.get(mention.signe, {}):
                raise _faute("un signe ne relie pas ce genre d'objet")
        elif mention.genre not in MENTIONS:
            raise _faute("une mention est d'un genre inconnu (%s)" % ", ".join(MENTIONS))
        _poser(definitifs, mention.genre, mention.cible, mention.cible)
    return definitifs


def _controler_les_taches(taches: Sequence[Tache], entreprises: Sequence[Entreprise]) -> None:
    ecrites: set[str] = set()
    a_la_main = {e.cle for e in entreprises if e.cle}
    for tache in taches:
        if tache.sous_tache_de and tache.sous_etape_de:
            raise _faute("une tâche a une seule tâche mère")
        if tache.sous_tache_de and tache.sous_tache_de not in ecrites:
            raise _faute("une tâche mère vient avant ses sous-tâches")
        if tache.qui and tache.qui_cle:
            raise _faute("une tâche a un seul interlocuteur")
        if tache.qui_cle and tache.qui_cle not in a_la_main:
            raise _faute("l'interlocuteur d'une tâche est une entreprise de la note")
        if bool(tache.echeance) != bool(tache.origine):
            raise _faute("une date d'échéance se donne avec son origine, et l'origine avec sa date")
        if tache.echeance and contenu.jour(tache.echeance) is None:
            raise _faute("date d'échéance illisible : AAAA-MM-JJ attendu")
        ecrites.add(tache.cle)


def _exiger_document(instance: Any, doc_id: str) -> None:
    from ...recherche import acces
    from ...recherche.declarations import ERREURS_DE_LECTURE
    from ...recherche.lecteur import lecteur_du_serveur

    try:
        lignes = acces.lignes_publiques_des_pieces(instance, lecteur_du_serveur())
    except (acces.RegistreAbsent, acces.AucuneRegleDAcces, *ERREURS_DE_LECTURE) as erreur:
        raise _faute("un document cité ne se vérifie pas à sa source") from erreur
    if not any(str(l.get("doc_id", "")).strip() == doc_id and str(l.get("display_doc_id") or "") == doc_id
               for l in lignes):
        raise _faute("un document cité est inconnu")


def _exiger_a_sa_source(instance: Any, genre: str, identifiants: Sequence[str]) -> None:
    from ...recherche.declarations import ABSENTE, ERREURS_DE_LECTURE, ILLISIBLE
    from ...recherche.lecteur import lecteur_du_serveur
    from ...recherche.sources import toutes_les_sources

    source = next((s for s in toutes_les_sources() if s.type == genre), None)
    if source is None:
        raise _faute("un objet cité n'a aucune source où se vérifier")
    try:
        etat, fiches = source.lire(instance, lecteur_du_serveur())
    except ERREURS_DE_LECTURE as erreur:
        raise _faute("un objet cité ne se vérifie pas à sa source") from erreur
    if etat.code in (ABSENTE, ILLISIBLE):
        raise _faute("un objet cité ne se vérifie pas à sa source")
    connus = {f.cle for f in fiches}
    if any(identifiant not in connus for identifiant in identifiants):
        raise _faute("un objet cité est inconnu de sa source")


def _deja_tenue_au_courant(magasin: Magasin, ticket_id: str, personne_id: str) -> bool:
    from .gestes import ticket_de_l_element
    from .liens import EN_VIGUEUR, couple, derniers_passages, resoudre

    if any(l.type == "signalement_ouvert" and l.contenu.get("personne") == personne_id
           and ticket_de_l_element(magasin, l.element_id) == ticket_id for l in magasin.journal):
        return True
    etats = resoudre(magasin.liens, derniers_passages(magasin.journal))
    return any(e.statut == EN_VIGUEUR and e.relation == "a_dans_la_boucle"
               and e.source == ("ticket", ticket_id) and e.cible == ("personne", personne_id) for e in etats.values())


def _exiger_une_entreprise(magasin: Magasin, interlocuteur_id: str) -> None:
    exiger_interlocuteur(magasin, interlocuteur_id)
    if interlocuteur_id not in magasin.entreprises_connues():
        raise _faute("l'interlocuteur cité n'est pas une entreprise connue")


@contextmanager
def _cadre(instance: Any, maintenant: datetime, auteur: str, besoin_des_roles: bool) -> Iterator[tuple[Ecrivain, Magasin, dict[str, str]]]:
    if besoin_des_roles:
        with geste_avec_roles(instance, maintenant, auteur) as trio:
            yield trio
    else:
        with geste(instance, maintenant, auteur) as (ecrivain, magasin):
            yield ecrivain, magasin, {}


def _position_suivante(magasin: Magasin, ticket_id: str) -> int:
    positions = [int(l.contenu["position"]) for l in magasin.journal
                 if l.type in ("etape_ajoutee", "etape_modifiee") and l.ticket_id == ticket_id
                 and l.contenu.get("position") not in ("", None)]
    return max(positions, default=0) + 1


def enregistrer_note(
    instance: Any, ticket_id: str, texte: str = "", *, maintenant: datetime, auteur: str = AUTEUR, date_fait: str = "",
    taches: Sequence[Tache] = (), demandes: Sequence[Demande] = (), entreprises: Sequence[Entreprise] = (),
    mentions: Sequence[Mention] = (), relancer: bool = False,
) -> NoteEnregistree:
    definitifs = _definitifs(taches, demandes, entreprises, mentions)
    _controler_les_taches(taches, entreprises)
    if any(not (1 <= d.nombre <= NOMBRE_MAX_PAR_DEMANDE) for d in demandes):
        raise _faute("une demande porte de 1 à %d pièces" % NOMBRE_MAX_PAR_DEMANDE)
    texte = contenu.valider("note", {"texte": texte})["texte"] if texte.strip() else ""
    if not (texte or taches or demandes or entreprises or mentions or relancer):
        raise _faute("rien à enregistrer")
    texte = reperes.reecrire(texte, definitifs) if texte else ""
    for doc_id in dict.fromkeys(m.cible for m in mentions if m.genre == "document"):
        _exiger_document(instance, doc_id)
    for genre in GENRES_A_SIGNE:
        cibles = tuple(dict.fromkeys(m.cible for m in mentions if m.genre == genre and m.signe))
        if cibles:
            _exiger_a_sa_source(instance, genre, cibles)
    liens: list[str] = []
    etapes: dict[str, str] = {}
    pieces_des_demandes: dict[str, tuple[str, tuple[str, ...]]] = {}
    de_la_note: dict[str, str] = {}
    with _cadre(instance, maintenant, auteur, any(d.au_syndic for d in demandes)) as (ecrivain, magasin, roles):
        exiger_ticket(magasin, ticket_id)
        ligne_id = ecrivain.ligne("note", {"texte": texte}, ticket_id=ticket_id, date_fait=date_fait) if texte else ""
        for entreprise in entreprises:
            if entreprise.interlocuteur:
                _exiger_une_entreprise(magasin, entreprise.interlocuteur)
            else:
                identifiant = definitifs[("interlocuteur", entreprise.cle)]
                ecrivain.creer_interlocuteur({"categorie": "entreprise", "libelle": entreprise.libelle},
                                             interlocuteur_id=identifiant)
            identifiant = definitifs[("interlocuteur", entreprise.interlocuteur or entreprise.cle)]
            de_la_note[entreprise.cle or entreprise.interlocuteur] = identifiant
            liens.append(ecrivain.lien(("ticket", ticket_id), "intervient", ("interlocuteur", identifiant),
                                       provenance="pose", ligne_id=ligne_id))
        position = _position_suivante(magasin, ticket_id)
        for rang, tache in enumerate(taches):
            identifiant = definitifs[("etape", tache.cle)]
            mere = definitifs[("etape", tache.sous_tache_de)] if tache.sous_tache_de else tache.sous_etape_de
            qui = de_la_note[tache.qui_cle] if tache.qui_cle else tache.qui
            ecrire_etape(ecrivain, ticket_id, tache.libelle, position + rang, sous_etape_de=mere, qui=qui,
                         prevue_le=tache.prevue_le, element_id=identifiant, date_fait=date_fait)
            if tache.echeance:
                poser_echeance(ecrivain, ticket_id, tache.echeance, tache.origine, porte_sur=identifiant,
                               date_fait=date_fait)
            etapes[tache.cle] = identifiant
        for demande in demandes:
            identifiant = definitifs[("demande", demande.cle)]
            nature = demande.nature.strip()
            nom = nature[:1].upper() + nature[1:]
            pieces = tuple(
                ecrire_piece(ecrivain, magasin, ticket_id, nom if demande.nombre == 1 else "%s %d" % (nom, n),
                             nature_piece=demande.nature,
                             demandee_a=roles[attentes.SYNDIC] if demande.au_syndic else "", demande=identifiant,
                             date_fait=date_fait).element_id
                for n in range(1, demande.nombre + 1))
            pieces_des_demandes[demande.cle] = (identifiant, pieces)
        for mention in mentions:
            if mention.genre == "interlocuteur":
                _exiger_une_entreprise(magasin, mention.cible)
            if mention.signe == "+" and _deja_tenue_au_courant(magasin, ticket_id, mention.cible):
                raise _faute("cette personne est déjà tenue au courant de ce ticket : elle a signalé, ou elle est déjà dans la boucle")
            liens.append(ecrire_citation(ecrivain, magasin, ticket_id, mention.genre, mention.cible,
                                         ligne_id=ligne_id, signe=mention.signe))
        relance = ecrire_relance(ecrivain, ticket_id, date_fait=date_fait).ligne_id if relancer else ""
    return NoteEnregistree(ticket_id, ligne_id, etapes, pieces_des_demandes, de_la_note, relance, tuple(liens))
