# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping

from . import (attentes, etats, etats_elements, gestes_liens, historique, lecture, liens, note_affichage, relance, reperes,
               schema)
from .etats import EtatTicket
from .historique import GESTES_SUR_LES_LIENS, LigneHistorique
from .relations_montrees import RELATIONS_DU_RETRAIT_A_PART, RELATIONS_MONTREES
from .vue import MEMBRE_NON_NOMME, LigneTicket, ligne_du_ticket, nom_interlocuteur
from .vue_gestes import Choix

ONGLETS = (("historique", "Historique"), ("pieces", "Pièces"), ("liens", "Liens"), ("charge", "En charge"),
           ("boucle", "Dans la boucle"), ("depenses", "Dépenses"))
GENRES = {"echanges": ("Échange", "enveloppe"), "documents": ("Pièce", "piece"), "decisions": ("Décision", "decision"),
          "etapes": ("Étape", "etape"), "gestes": ("Suivi", "ticket")}
GENRE_PAR_DEFAUT = ("Suivi", "ticket")
ETATS_PIECE = {"a_demander": ("à demander", "cercle"), "demandee": ("demandée", "depasse"),
               "recue": ("obtenue", "recue"), "abandonnee": ("abandonnée", "abandonnee"),
               schema.RECEPTION_NON_NOTEE: ("réception non notée", "non_notee_clos")}
ETAT_PIECE_INCONNU = ("état non décrit", "loupe")
GENRES_LIEN = {"ticket": ("Ticket", "ticket"), "lot": ("Lot", "lot"), "acte": ("Décision", "decision"),
               "interlocuteur": ("Interlocuteur", "interlocuteur"), "document": ("Document", "piece"),
               "personne": ("Personne", "lien"), "cle": ("Clé de répartition", "lien"),
               "assemblee": ("Assemblée", "decision"), "operation": ("Opération des comptes", "lien")}
RELATIONS_DITES = RELATIONS_MONTREES
MOT_RETIRER, MOT_SEPARER, MOT_ECARTER = "Retirer", "Séparer", "Pas la bonne pièce"
REGROUPE_ICI = "regroupé dans ce ticket"
PAS_PARTIE = "Pas partie : plus rien à relancer"
ETATS_DE_PIECE_RENDUE = {"recue": "reçue", "abandonnee": "abandonnée"}
def _col(cle: str, titre: str, sorte: str, defaut: bool = True) -> dict[str, Any]:
    return {"k": cle, "t": titre, "sorte": sorte, "defaut": defaut}


COLONNES = {
    "historique": (_col("date", "Date", "date"), _col("par", "Par", "categorie"), _col("sorte", "Sorte", "categorie"),
                   _col("quoi", "Ce qui s'est passé", "texte"), _col("pj", "Pièces jointes", "compte"),
                   _col("note", "Noté le", "date", False), _col("gestes", "Gestes", "geste")),
    "pieces": (_col("piece", "Pièce", "texte"), _col("etat", "État", "categorie"), _col("a", "Demandée à", "categorie"),
               _col("demandee", "Date de la demande", "date"), _col("obtenue", "Date d'obtention", "date"),
               _col("relances", "Relances", "compte"), _col("gestes", "Gestes", "geste")),
    "liens": (_col("sorte", "Sorte", "categorie"), _col("relation", "Lien", "categorie"), _col("lien", "Avec", "texte"),
              _col("gestes", "Gestes", "geste")),
    "charge": (_col("membre", "Membre", "categorie"), _col("depuis", "En charge depuis le", "date")),
    "boucle": (_col("personne", "Personne", "texte"), _col("lot", "Lot", "texte"), _col("signale", "Signalé le", "date"),
               _col("reponse", "Dernière réponse le", "date")),
    "depenses": (_col("sorte", "Sorte", "categorie"), _col("piece", "Pièce", "texte"),
                 _col("entreprise", "Entreprise", "categorie"), _col("montant", "Montant", "montant"),
                 _col("date", "Date", "date"), _col("cle", "Clé de répartition", "categorie")),
}
VIDES = {"historique": "Aucune ligne d'historique.", "pieces": "Aucune pièce.", "liens": "Aucun lien.",
         "charge": "Aucun membre en charge.", "boucle": "Personne dans la boucle.",
         "depenses": "Aucun coût noté : CoproScope n'enregistre pas encore les devis et les factures d'un ticket."}


@dataclass(frozen=True)
class RangeeHistorique:
    cle: str
    date: str
    auteur: str
    genre: str
    icone: str
    texte: str
    note_le: str
    retiree: str
    retirable: bool = False
    lignes: tuple[note_affichage.LigneDeNote, ...] = ()
    mention: str = ""
    contenu: str = ""
    remet: str = ""

    @property
    def depliable(self) -> bool:
        return bool(self.lignes or self.contenu)


@dataclass(frozen=True)
class RangeeTache:

    cle: str
    libelle: str
    niveau: int
    faite: bool
    ligne_cochee: str
    qui: str
    prevue_le: str
    echeance: str


@dataclass(frozen=True)
class RangeePiece:
    cle: str
    libelle: str
    etat: str
    etat_cle: str
    icone: str
    demandee_a: str
    demandee_le: str
    obtenue_le: str
    relances: int
    a_envoyer: str = ""
    retirable: bool = False
    lien_recu: str = ""


@dataclass(frozen=True)
class RangeeLien:
    cle: str
    sorte: str
    icone: str
    relation: str
    libelle: str
    lien_id: str = ""
    geste: str = ""


@dataclass(frozen=True)
class RangeeTicket:

    ticket_id: str
    numero: str
    objet: str


@dataclass(frozen=True)
class RangeeBoucle:
    cle: str
    personne: str
    lots: tuple[str, ...]
    signale_le: str
    repondu_le: str


@dataclass(frozen=True)
class RangeeCharge:
    membre: str
    en_charge_le: str


@dataclass(frozen=True)
class FicheTicket:
    ligne: LigneTicket
    historique: tuple[RangeeHistorique, ...]
    pieces: tuple[RangeePiece, ...]
    liens: tuple[RangeeLien, ...]
    charge: tuple[RangeeCharge, ...]
    boucle: tuple[RangeeBoucle, ...]
    onglet: str
    comptes: Mapping[str, int]
    type_lisible: str
    urgence_jusqu_au: str
    autres_tickets: tuple[Choix, ...] = ()
    interlocuteurs: tuple[Choix, ...] = ()
    accueil: RangeeTicket | None = None
    absorbes: tuple[RangeeTicket, ...] = ()
    taches: tuple[RangeeTache, ...] = ()
    relances_parties: int = 0
    relance_au_panier: bool = False
    peut_relancer: bool = False
    description: str = ""
    remarque_a_reprendre: str = ""


def _auteur(ligne: LigneHistorique) -> str:
    return ligne.auteur_dit or MEMBRE_NON_NOMME


CONTENU_QUI_SE_DEPLIE = {"note": "texte", "echange_note": "resume", "cloture": "texte", "reouverture": "raison",
                         "constat": "texte", "description": "texte"}
DETAIL_EN_LIGNE = {"prochaine_action": "texte", "objet": "objet", "piece_creee": "libelle"}


def _jour(iso: str) -> str:
    return "%s/%s" % (iso[8:10], iso[5:7])


def cause_dite(cause: relance.Cause | None) -> str:
    if cause is None or not cause.le:
        return ""
    if cause.sorte == attentes.PIECE:
        etat = ETATS_DE_PIECE_RENDUE.get(cause.etat, "")
        mot = "pièce %s" % etat if etat else "pièce"
    else:
        mot = "%s du syndic" % attentes.LIBELLES_ATTENDUS.get(cause.sorte, cause.sorte)
    return "%s le %s" % (mot, _jour(cause.le))


def _mention(sans_objet: relance.SansObjet) -> str:
    cause = cause_dite(sans_objet.cause)
    return PAS_PARTIE + (" (%s)" % cause if cause else "")


def _extremite_dite(magasin: lecture.Magasin, lien: Mapping[str, str], ticket_id: str,
                    documents: Mapping[str, str], objets: Mapping[tuple[str, str], str] | None = None) -> str:
    source, cible = (lien["source_kind"], lien["source_id"]), (lien["target_kind"], lien["target_id"])
    ici = ("ticket", ticket_id)
    regroupe = lien["relation"] == "regroupe_dans"
    if regroupe and cible == ici:
        mot, autre = REGROUPE_ICI, source
    else:
        mot, autre = RELATIONS_DITES.get(lien["relation"], lien["relation"].replace("_", " ")), (cible if source == ici else source)
    return "%s « %s »" % (mot, _libelle_extremite(magasin, autre[0], autre[1], documents, objets))


def _piece_retiree_dite(magasin: lecture.Magasin, brute: Any) -> str:
    element = magasin.element(brute.element_id) if brute.element_id else None
    creation = magasin.ligne(element["cree_par_ligne"]) if element else None
    titre = str(creation.contenu.get("libelle", "")) if creation else ""
    motif = str(brute.contenu.get("motif", "")).strip()
    return "%s (%s)" % (titre, motif) if titre and motif else titre or ("(%s)" % motif if motif else "")


def _a_remettre(vue: etats_elements.Lecture, magasin: lecture.Magasin, ligne: LigneHistorique,
                brute: Any) -> str:
    if ligne.type == "lien_retire":
        lien = magasin.lien(ligne.identifiant)
        etat = vue.etats_liens.get(liens.couple(lien)) if lien else None
        if (etat is not None and etat.statut == liens.ETEINT and etat.decisif is not None
                and etat.decisif["lien_id"] == ligne.identifiant and etat.relation not in RELATIONS_DU_RETRAIT_A_PART):
            return ligne.identifiant
    elif brute is not None and brute.type == "piece_abandonnee" and not ligne.retrait:
        return ligne.cle
    return ""


def _rangee_historique(magasin: lecture.Magasin, ligne: LigneHistorique, lieu: note_affichage.Lieu,
                       sans_objet: Mapping[str, relance.SansObjet], vue: etats_elements.Lecture | None = None,
                       documents: Mapping[str, str] | None = None) -> RangeeHistorique:
    genre, icone = GENRES.get(ligne.genre, GENRE_PAR_DEFAUT)
    brute = magasin.ligne(ligne.cle) if ligne.cle else None
    cle_contenu = CONTENU_QUI_SE_DEPLIE.get(brute.type) if brute is not None else None
    cle_en_ligne = DETAIL_EN_LIGNE.get(brute.type) if brute is not None else None
    contenu = str(brute.contenu.get(cle_contenu, "")).strip() if cle_contenu else ""
    en_ligne = str(brute.contenu.get(cle_en_ligne, "")).strip() if cle_en_ligne else ""
    lignes = note_affichage.lignes_de_la_note(lieu, contenu) if contenu and brute.type == "note" else ()
    if ligne.type in GESTES_SUR_LES_LIENS and (lien := magasin.lien(ligne.identifiant)) is not None:
        en_ligne = _extremite_dite(magasin, lien, lieu.ticket.ticket_id, documents or {}, lieu.objets)
    elif brute is not None and brute.type == "piece_abandonnee":
        en_ligne = _piece_retiree_dite(magasin, brute)
    texte = "%s : %s" % (ligne.resume, en_ligne) if en_ligne else ligne.resume
    remet = _a_remettre(vue, magasin, ligne, brute) if vue is not None else ""
    retirable = (brute is not None and brute.type in gestes_liens.ANNULABLES and not ligne.retrait
                 and brute.type != "piece_abandonnee")
    mention = _mention(sans_objet[ligne.cle]) if ligne.cle in sans_objet and not sans_objet[ligne.cle].remplacee else ""
    return RangeeHistorique(ligne.cle, ligne.date, _auteur(ligne), genre, icone, texte, ligne.note_le, ligne.retrait,
                            retirable, lignes, mention, "" if lignes else contenu, remet)


def _documents_nommes(instance: Any, magasin: lecture.Magasin, vue: etats_elements.Lecture, ticket_id: str,
                      lignes: tuple[LigneHistorique, ...]) -> dict[str, str]:
    cites: list[str] = []
    for l in lignes:
        brute = magasin.ligne(l.cle) if l.cle else None
        if brute is not None and brute.type == "note":
            cites += note_affichage.documents_cites(str(brute.contenu.get("texte", "")))
    for couple in vue.liens_du_ticket(ticket_id):
        if couple.relation == "cite":
            cites += [e[1] for e in (couple.source, couple.cible) if e[0] == "document"]
    return note_affichage.libelles_des_documents(instance, tuple(dict.fromkeys(cites)))


def _taches(magasin: lecture.Magasin, ticket: EtatTicket) -> tuple[RangeeTache, ...]:
    connues = {e.element_id for e in ticket.etapes}
    enfants: dict[str, list[Any]] = {}
    for etape in sorted(ticket.etapes, key=lambda e: e.position):
        mere = etape.sous_etape_de if etape.sous_etape_de in connues and etape.sous_etape_de != etape.element_id else ""
        enfants.setdefault(mere, []).append(etape)
    echeances = {e.porte_sur: e.date for e in ticket.echeances if e.porte_sur}
    sortie: list[RangeeTache] = []
    vues: set[str] = set()

    def descendre(mere: str, niveau: int) -> None:
        for etape in enfants.get(mere, ()):
            if etape.element_id in vues:
                continue
            vues.add(etape.element_id)
            sortie.append(RangeeTache(
                etape.element_id, etape.libelle, min(niveau, 2), bool(etape.franchie_le), etape.franchie_par_ligne,
                nom_interlocuteur(magasin, etape.qui) if etape.qui else "", etape.prevue_le,
                echeances.get(etape.element_id, "")))
            descendre(etape.element_id, niveau + 1)

    descendre("", 0)
    return tuple(sortie)


def _objets_nommes(instance: Any, magasin: lecture.Magasin, vue: etats_elements.Lecture, ticket_id: str,
                   lignes: tuple[LigneHistorique, ...]) -> dict[tuple[str, str], str]:
    cites: list[tuple[str, str]] = []
    for l in lignes:
        brute = magasin.ligne(l.cle) if l.cle else None
        if brute is not None and brute.type == "note":
            cites += note_affichage.objets_cites(str(brute.contenu.get("texte", "")))
        lien = magasin.lien(l.identifiant) if l.type in GESTES_SUR_LES_LIENS else None
        if lien is not None:
            cites += [e for e in ((lien["source_kind"], lien["source_id"]), (lien["target_kind"], lien["target_id"]))
                      if e[0] in reperes.GENRES_A_SIGNE]
    for couple in vue.liens_du_ticket(ticket_id):
        if couple.statut == "en_vigueur":
            cites += [e for e in (couple.source, couple.cible) if e[0] in reperes.GENRES_A_SIGNE]
    return note_affichage.libelles_des_objets(instance, tuple(dict.fromkeys(cites)))


def _libelle_extremite(magasin: lecture.Magasin, genre: str, identifiant: str,
                       documents: Mapping[str, str] | None = None,
                       objets: Mapping[tuple[str, str], str] | None = None) -> str:
    if genre == "document":
        return (documents or {}).get(identifiant) or note_affichage.OBJET_INTROUVABLE
    if genre in reperes.GENRES_A_SIGNE:
        return (objets or {}).get((genre, identifiant)) or (identifiant if genre == "lot" else note_affichage.OBJET_INTROUVABLE)
    if genre == "ticket":
        ticket = magasin.ticket(identifiant)
        return "%s : %s" % (ticket["numero"], ticket["objet"]) if ticket and "objet" in ticket else identifiant
    if genre == "interlocuteur":
        return nom_interlocuteur(magasin, identifiant)
    return identifiant


def _accueils_successifs(vue: etats_elements.Lecture, ticket_id: str) -> list[str]:
    chaine: list[str] = []
    suivant = vue.regroupe_dans(ticket_id)
    while suivant and suivant not in chaine and suivant != ticket_id:
        chaine.append(suivant)
        suivant = vue.regroupe_dans(suivant)
    return chaine


def _liens(magasin: lecture.Magasin, ticket: EtatTicket, vue: etats_elements.Lecture,
           noms: Mapping[str, str], documents: Mapping[str, str],
           objets: Mapping[tuple[str, str], str] | None = None) -> tuple[RangeeLien, ...]:
    sortie = []
    ici = ("ticket", ticket.ticket_id)
    sorte, icone = GENRES_LIEN["ticket"]
    for couple in vue.liens_en_vigueur("regroupe_dans"):
        identifiant = str((couple.decisif or {}).get("lien_id", ""))
        if couple.source == ici:
            sortie.append(RangeeLien("regroupe_dans-ticket-%s" % couple.cible[1], sorte, icone,
                                     RELATIONS_DITES["regroupe_dans"], noms.get(couple.cible[1], couple.cible[1]),
                                     identifiant, MOT_SEPARER))
        elif couple.cible == ici:
            sortie.append(RangeeLien("regroupe_ici-ticket-%s" % couple.source[1], sorte, icone, REGROUPE_ICI,
                                     noms.get(couple.source[1], couple.source[1]), identifiant, MOT_SEPARER))
    for couple in vue.etats_liens.values():
        if (couple.statut != "en_vigueur" or couple.relation == "regroupe_dans" or couple.relation not in RELATIONS_DITES
                or ici not in (couple.source, couple.cible)):
            continue
        genre, identifiant = couple.cible if couple.source == ici else couple.source
        if genre == "element" or (genre == "document" and couple.relation != "cite"):
            continue
        sorte, icone = GENRES_LIEN.get(genre, (genre.capitalize(), "lien"))
        sortie.append(RangeeLien("%s-%s-%s" % (couple.relation, genre, identifiant), sorte, icone,
                                 RELATIONS_DITES[couple.relation],
                                 _libelle_extremite(magasin, genre, identifiant, documents, objets),
                                 str((couple.decisif or {}).get("lien_id", "")), MOT_RETIRER))
    return tuple(sortie)


def _premiere_remarque(vue: etats_elements.Lecture, ticket_id: str) -> str:
    remarques = [str(l.contenu.get("texte", "")).strip() for l in vue.lignes_propres(ticket_id) if l.type == "note"]
    return next((r for r in remarques if r), "")


def fiche_du_ticket(instance: Any, ticket_id: str, aujourdhui: date, onglet: str = "") -> FicheTicket | None:
    magasin = lecture.lire(instance) if instance is not None else lecture.Magasin(lecture.MAGASIN_ABSENT)
    if magasin.etat == lecture.MAGASIN_ABSENT:
        return None
    calcul = etats.calculer(magasin, aujourdhui)
    ticket = calcul.ticket(ticket_id)
    if ticket is None:
        return None
    historiques = historique.historiques_des_tickets(magasin)
    ligne = ligne_du_ticket(magasin, ticket, calcul, aujourdhui, historiques)
    noms = {t.ticket_id: "%s : %s" % (t.numero, t.objet) for t in calcul.tickets}
    vue = etats_elements.lire(magasin)
    documents = _documents_nommes(instance, magasin, vue, ticket_id, historiques.get(ticket_id, ()))
    objets = _objets_nommes(instance, magasin, vue, ticket_id, historiques.get(ticket_id, ()))
    lieu = note_affichage.Lieu(ticket, magasin, noms, documents, objets)
    sans_objet = {s.ligne_id: s for s in ticket.relances_sans_objet}
    rangees = tuple(_rangee_historique(magasin, l, lieu, sans_objet, vue, documents)
                    for l in reversed(historiques.get(ticket_id, ())))
    pieces = tuple(
        RangeePiece(
            p.element_id, p.libelle, *ETATS_PIECE.get(p.etat, ETAT_PIECE_INCONNU)[:1], p.etat,
            ETATS_PIECE.get(p.etat, ETAT_PIECE_INCONNU)[1],
            nom_interlocuteur(magasin, p.demandee_a) if p.demandee_a else "", p.demandee_le, p.terminee_le,
            len(p.relances), {"a_demander": "Demander", "demandee": "Relancer"}.get(p.etat, ""),
            p.etat in schema.PIECES_DUES, p.recue_par)
        for p in ticket.pieces if p.etat != "abandonnee")
    liens = _liens(magasin, ticket, vue, noms, documents, objets)
    accueil_etat = calcul.ticket(ticket.regroupe_dans) if ticket.regroupe_dans else None
    accueil = RangeeTicket(accueil_etat.ticket_id, accueil_etat.numero, accueil_etat.objet) if accueil_etat else None
    absorbes = tuple(RangeeTicket(t.ticket_id, t.numero, t.objet) for t in calcul.tickets
                     if t.ticket_id != ticket_id and ticket_id in _accueils_successifs(vue, t.ticket_id))
    ecrit = ticket.ecrits.get("en_charge")
    charge = (RangeeCharge(MEMBRE_NON_NOMME, ecrit.date),) if ecrit else ()
    boucle = tuple(
        RangeeBoucle(s.element_id, "un copropriétaire" if s.qui == "personne" else s.qui, s.lots,
                     s.premier_message, s.repondu_le)
        for s in ticket.signalements)
    comptes = {"historique": len(rangees), "pieces": len(pieces), "liens": len(liens), "charge": len(charge),
               "boucle": len(boucle), "depenses": 0}
    return FicheTicket(ligne, rangees, pieces, liens, charge, boucle,
                       onglet if onglet in comptes else "historique", comptes,
                       schema.LIBELLES_TYPES.get(ticket.type_ticket, ticket.type_ticket),
                       ticket.urgence.jusqu_au if ticket.urgence and not ticket.urgence.echue else "",
                       tuple(Choix(t.ticket_id, "%s : %s" % (t.numero, t.objet)) for t in calcul.tickets
                             if t.ticket_id != ticket_id),
                       tuple(Choix(i["interlocuteur_id"], nom_interlocuteur(magasin, i["interlocuteur_id"]))
                             for i in magasin.interlocuteurs),
                       accueil, absorbes, _taches(magasin, ticket), ticket.relances_parties,
                       bool(ticket.relance_au_panier), ticket.ouvert and ticket.attend_le_syndic,
                       ticket.description, "" if ticket.description else _premiere_remarque(vue, ticket_id))
