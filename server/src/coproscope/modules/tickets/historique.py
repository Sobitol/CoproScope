# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass

from typing import Mapping

from . import etats_elements, schema
from .etats_elements import Lecture, lire
from .lecture import Ligne, Magasin
from .liens import EN_VIGUEUR, EtatCouple, couple
from .relations_montrees import MOTS_DE_L_HISTORIQUE, RELATIONS_MONTREES

JOURNAL = "tickets"
NATURE_LIGNE, NATURE_LIEN = "ligne", "lien"

GENRES_DES_LIGNES = {
    "echange_note": "echanges",
    "ouverture": "etapes", "etape_ajoutee": "etapes", "etape_franchie": "etapes",
    "cloture": "etapes", "reouverture": "etapes", "cloture_groupee": "etapes",
    "cloture_groupee_defaite": "etapes", "signalement_detache": "etapes",
}
LIGNES_HORS_HISTORIQUE = ("interlocuteur", "passage_de_regle")

DECLARE_PAR_UN_MEMBRE = "déclaré par un membre"
LU_DANS_L_ANCIEN_REGISTRE = "lu dans l'ancien registre"
CONFIRME_PAR_UN_MEMBRE = "proposé par une règle, confirmé par un membre"
NOTE_D_APRES_UN_ECHANGE = "noté d'après un échange"
SOURCE_NON_DECRITE = "source non décrite"

SOURCES_DITES = {schema.SOURCE_SAISIE: DECLARE_PAR_UN_MEMBRE, schema.SOURCE_REGISTRE: LU_DANS_L_ANCIEN_REGISTRE}
SOURCES_DES_LIENS = {"pose": DECLARE_PAR_UN_MEMBRE, "confirme": CONFIRME_PAR_UN_MEMBRE,
                     "migration": LU_DANS_L_ANCIEN_REGISTRE}

AUTEURS_DITS = {schema.AUTEUR_PAR_DEFAUT: "un membre du conseil, non désigné",
                schema.AUTEUR_DE_LA_REPRISE: "la reprise de l'ancien registre",
                schema.AUTEUR_DE_LA_DECLARATION: "CoproScope, de lui-même"}

CANAUX_DITS: dict[str, tuple[str, str]] = {
    "courriel": ("Courriel", ""), "appel": ("Appel", ""), "courrier": ("Courrier", ""),
    "recommande": ("Lettre recommandée", ""), "extranet": ("Message", ", sur l'extranet"), "depot": ("Dépôt", ""),
    "reunion": ("Échange", ", en réunion"), "visite": ("Échange", ", lors d'une visite"), "autre": ("Échange", ""),
    "inconnu": ("Échange", ", par un moyen qui n'a pas été noté"),
}
PARTIES_DITES: dict[str, tuple[str, str]] = {
    "conseil_syndical": ("du conseil", "au conseil"), "syndic": ("du syndic", "au syndic"),
    "coproprietaire": ("d'un copropriétaire", "à un copropriétaire"), "occupant": ("d'un occupant", "à un occupant"),
    "entreprise": ("d'une entreprise", "à une entreprise"), "prestataire": ("d'un prestataire", "à un prestataire"),
    "assureur": ("de l'assureur", "à l'assureur"), "expert": ("d'un expert", "à un expert"),
    "architecte": ("de l'architecte", "à l'architecte"), "notaire": ("du notaire", "au notaire"),
    "gardien": ("du gardien", "au gardien"), "assemblee_generale": ("de l'assemblée générale", "à l'assemblée générale"),
    "autre": ("d'un autre interlocuteur", "à un autre interlocuteur"),
}

SEPARATEUR = " · "

RESUMES: dict[str, str] = {
    "ouverture": "Ticket ouvert",
    "objet": "Objet du ticket corrigé",
    "description": "Description posée",
    "type_ticket": "Type du ticket changé",
    "concerne": "Ce que concerne le ticket, précisé",
    "note": "Note ajoutée",
    "echange_note": "Échange avec un interlocuteur",
    "signalement_ouvert": "Signalement reçu",
    "signalement_detache": "Signalement détaché vers un autre ticket",
    "ne_pas_prevenir": "Personne qui ne sera pas prévenue",
    "piece_creee": "Pièce attendue notée",
    "piece_demandee": "Pièce demandée",
    "piece_relancee": "Pièce relancée",
    "piece_abandonnee": "Pièce retirée de la demande",
    "piece_recue": "Pièce reçue",
    "pas_la_bonne_piece": "Document écarté : ce n'est pas la bonne pièce",
    "etape_ajoutee": "Tâche ajoutée",
    "etape_modifiee": "Tâche modifiée",
    "etape_franchie": "Tâche cochée",
    "echeance": "Date notée",
    "nature_message": "Message qualifié",
    "ne_regle_pas": "Échange qui ne règle pas ce ticket",
    "attribution": "Prise en charge notée",
    "urgence_declaree": "Niveau d'urgence déclaré",
    "urgence_levee": "Niveau d'urgence retiré",
    "constat": "Constat noté",
    "cloture": "Ticket clos",
    "reouverture": "Ticket rouvert",
    "cloture_groupee": "Clôture de plusieurs tickets ensemble",
    "cloture_groupee_defaite": "Clôture de plusieurs tickets défaite",
    "prochaine_action": "Prochaine action notée",
    "etat_lu_au_registre": "État du ticket",
    "interlocuteur": "Interlocuteur déclaré",
    "annulation": "Annulation d'une ligne",
    "passage_de_regle": "Recherche de rapprochements",
    "relu": "Ticket repris relu",
    "pas_de_document": "Pas de document à rattacher",
    "relance_preparee": "Syndic à relancer",
}
RELATIONS_CITEES = ("apporte_la_piece", "cite", "decision_de", "regroupe_dans")
GESTES_SUR_LES_LIENS = {"lien_ajoute": "Lien ajouté", "lien_retire": "Lien retiré"}
RESUMES_DES_LIENS: dict[str, str] = {
    "cite": "Document cité",
    "apporte_la_piece": "Document reçu pour une pièce",
    "regroupe_dans": "Regroupé dans un autre ticket",
    "decision_de": "Décision d'assemblée citée",
}
NON_DECRIT = "Ligne d'un type non décrit"
RETRAITS = {"annulation": "annulée", "cloture_groupee_defaite": "défaite"}
RETIREE = "retirée"

MOTIFS_DITS = {"resolu": "résolu", "sans_suite": "sans suite", "regroupe_dans": "regroupé dans un autre ticket",
               "regle_par": "réglé par un autre ticket", "clos_au_registre": "clos au registre"}
CONSTATS_DITS = {"oui": "de résolution", "non": "sans effet sur la résolution"}
TYPES_DITS = {"incident": "incident", "demande": "demande", "travaux": "travaux", "": "retiré"}
QUALIFICATIFS: dict[str, tuple[str, str, dict[str, str]]] = {
    "cloture": ("motif", "", MOTIFS_DITS),
    "constat": ("resolution", "oui", CONSTATS_DITS),
    "type_ticket": ("type_ticket", "", TYPES_DITS),
    "urgence_declaree": ("niveau", "", schema.LIBELLES_NIVEAUX),
}
VALEUR_NON_DECRITE = "valeur non décrite"


def qualificatif(ligne: Ligne) -> str:
    entree = QUALIFICATIFS.get(ligne.type)
    if entree is None:
        return ""
    cle, defaut, mots = entree
    return mots.get(str(ligne.contenu.get(cle) or defaut), VALEUR_NON_DECRITE)


@dataclass(frozen=True)
class LigneHistorique:

    cle: str
    date: str
    genre: str
    type: str
    tickets: tuple[str, ...]
    ticket: str
    journal: str
    nature: str
    identifiant: str
    note_le: str
    auteur: str
    resume: str
    source: str
    retrait: str
    retiree_par: str
    retiree_le: str
    retiree_par_auteur: str

    @property
    def auteur_dit(self) -> str:
        return dire_l_auteur(self.auteur)

    @property
    def retiree_par_auteur_dit(self) -> str:
        return dire_l_auteur(self.retiree_par_auteur)


def dire_l_auteur(auteur: str) -> str:
    return AUTEURS_DITS.get(auteur, "")


def est_retiree(ligne: LigneHistorique) -> bool:
    return bool(ligne.retrait) or ligne.type in RETRAITS


def source_de_la_ligne(ligne: Ligne) -> str:
    if ligne.type == "etat_lu_au_registre" or (
        ligne.type == "cloture" and ligne.contenu.get("motif") == "clos_au_registre"
    ):
        return LU_DANS_L_ANCIEN_REGISTRE
    dite = SOURCES_DITES.get(ligne.source, SOURCE_NON_DECRITE)
    if ligne.type == "echange_note" and dite == DECLARE_PAR_UN_MEMBRE:
        return NOTE_D_APRES_UN_ECHANGE
    return dite


def _categorie_de_la_partie(ligne: Ligne, lecture: Lecture, role: str) -> str:
    return lecture.categories.get(lecture.partie(str(ligne.contenu.get(role, ""))), "")


def resume_d_un_echange(ligne: Ligne, lecture: Lecture) -> str:
    canal = CANAUX_DITS.get(str(ligne.contenu.get("canal", "")))
    de = PARTIES_DITES.get(_categorie_de_la_partie(ligne, lecture, "de"))
    a = PARTIES_DITES.get(_categorie_de_la_partie(ligne, lecture, "a"))
    if canal is None or de is None or a is None:
        return ""
    return "%s %s %s%s" % (canal[0], de[0], a[1], canal[1])


DESCRIPTIONS_DITES = {"posee": "Description posée", "modifiee": "Description modifiée", "retiree": "Description retirée"}


def description_dite(ligne: Ligne, lecture: Lecture) -> str:
    if not str(ligne.contenu.get("texte", "")).strip():
        return DESCRIPTIONS_DITES["retiree"]
    avant = [l for l in lecture.lignes_propres(ligne.ticket_id) if l.type == "description" and l.ordre < ligne.ordre]
    en_cours = bool(avant) and bool(str(avant[-1].contenu.get("texte", "")).strip())
    return DESCRIPTIONS_DITES["modifiee" if en_cours else "posee"]


def _nature_et_source(ligne: Ligne, lecture: Lecture) -> tuple[str, str]:
    source = source_de_la_ligne(ligne)
    if ligne.type == "description":
        return description_dite(ligne, lecture), source
    echange = resume_d_un_echange(ligne, lecture) if ligne.type == "echange_note" else ""
    if not echange:
        return RESUMES.get(ligne.type, NON_DECRIT), source
    ecrit_par_le_conseil = _categorie_de_la_partie(ligne, lecture, "de") == "conseil_syndical"
    return echange, "" if source == NOTE_D_APRES_UN_ECHANGE and ecrit_par_le_conseil else source


def _ligne(ligne: Ligne, tickets: tuple[str, ...], retrait: Ligne | None, lecture: Lecture) -> LigneHistorique:
    ecrit = ligne.ecrit_le[:10]
    nature, source = _nature_et_source(ligne, lecture)
    return LigneHistorique(
        cle=ligne.ligne_id, date=ligne.date_fait, genre=GENRES_DES_LIGNES.get(ligne.type, "gestes"),
        type=ligne.type, tickets=tickets, ticket=ligne.ticket_id, journal=JOURNAL, nature=NATURE_LIGNE,
        identifiant=ligne.ligne_id, note_le=ecrit if ecrit and ecrit != ligne.date_fait else "",
        auteur=ligne.auteur,
        resume=SEPARATEUR.join(p for p in (nature, qualificatif(ligne), source) if p),
        source=ligne.source, retrait=RETRAITS.get(retrait.type, RETIREE) if retrait else "",
        retiree_par=retrait.ligne_id if retrait else "", retiree_le=retrait.date_fait if retrait else "",
        retiree_par_auteur=retrait.auteur if retrait else "",
    )


def _date_du_fait(lecture: Lecture, etat: EtatCouple) -> str:
    return etats_elements.date_du_fait(lecture, etat)


def _citation(lecture: Lecture, etat: EtatCouple, cle: str, genre: str, tickets: tuple[str, ...]) -> LigneHistorique:
    lien = etat.decisif or {}
    provenance = str(lien.get("provenance", ""))
    jour, ecrit = _date_du_fait(lecture, etat), str(lien.get("ecrit_le", ""))[:10]
    return LigneHistorique(
        cle=cle, date=jour, genre=genre,
        type="regroupe_dans" if etat.relation == "regroupe_dans" else "citation", tickets=tickets, ticket="",
        journal=JOURNAL, nature=NATURE_LIEN, identifiant=str(lien.get("lien_id", "")),
        note_le=ecrit if ecrit and ecrit != jour else "",
        auteur=str(lien.get("auteur", "")),
        resume=SEPARATEUR.join((RESUMES_DES_LIENS.get(etat.relation, NON_DECRIT),
                                SOURCES_DES_LIENS.get(provenance, SOURCE_NON_DECRITE))),
        source=provenance, retrait="", retiree_par="", retiree_le="", retiree_par_auteur="",
    )


def est_un_fait_cite(relation: str, source: tuple[str, str], cible: tuple[str, str]) -> bool:
    if relation not in RELATIONS_CITEES:
        return False
    return relation in ("decision_de", "regroupe_dans") or "document" in (source[0], cible[0])


def _tickets_du_lien(lecture: Lecture, lien: Mapping[str, str]) -> tuple[str, ...]:
    ids: list[str] = []
    for objet in ((lien["source_kind"], lien["source_id"]), (lien["target_kind"], lien["target_id"])):
        if objet[0] == "ticket":
            ids += [objet[1], lecture.effectif(objet[1])]
        else:
            ids.append(lecture.ticket_de(objet))
    return tuple(dict.fromkeys(i for i in ids if i))


def mot_du_lien(relation: str, type_ligne: str) -> str:
    return MOTS_DE_L_HISTORIQUE.get(relation, {}).get(type_ligne, GESTES_SUR_LES_LIENS[type_ligne])


def _ligne_de_lien(lecture: Lecture, lien: Mapping[str, str], type_ligne: str) -> LigneHistorique:
    provenance = str(lien["provenance"])
    source = SOURCES_DES_LIENS.get(provenance, DECLARE_PAR_UN_MEMBRE if provenance == "defait" else SOURCE_NON_DECRITE)
    return LigneHistorique(
        cle="%s:%s" % (type_ligne, lien["lien_id"]), date=str(lien["ecrit_le"])[:10], genre="gestes", type=type_ligne,
        tickets=_tickets_du_lien(lecture, lien), ticket="", journal=JOURNAL, nature=NATURE_LIEN,
        identifiant=str(lien["lien_id"]), note_le="", auteur=str(lien["auteur"]),
        resume=SEPARATEUR.join((mot_du_lien(str(lien["relation"]), type_ligne), source)), source=provenance, retrait="",
        retiree_par="", retiree_le="", retiree_par_auteur="",
    )


def _lignes_de_liens(lecture: Lecture) -> list[LigneHistorique]:
    par_couple: dict[tuple[str, ...], list[Mapping[str, str]]] = {}
    for lien in lecture.magasin.liens:
        if lien["relation"] in RELATIONS_MONTREES and lien["provenance"] in schema.PROVENANCES_DECISIVES:
            par_couple.setdefault(couple(lien), []).append(lien)
    sortie: list[LigneHistorique] = []
    for (genre_s, id_s, relation, genre_c, id_c), liens in par_couple.items():
        en_vigueur = False
        for lien in liens:
            if lien["provenance"] in schema.PROVENANCES_EN_VIGUEUR:
                if not en_vigueur and not est_un_fait_cite(relation, (genre_s, id_s), (genre_c, id_c)):
                    sortie.append(_ligne_de_lien(lecture, lien, "lien_ajoute"))
                en_vigueur = True
            else:
                if en_vigueur and lien["provenance"] == "defait":
                    sortie.append(_ligne_de_lien(lecture, lien, "lien_retire"))
                en_vigueur = False
    return [l for l in sortie if l.tickets]


def _lignes(lecture: Lecture) -> list[LigneHistorique]:
    ecrites = [
        _ligne(l, (lecture.effectif(l.ticket_id),), lecture.retraits.get(l.ligne_id), lecture)
        for l in lecture.magasin.journal
        if l.ticket_id and l.type not in LIGNES_HORS_HISTORIQUE
    ]
    return ecrites + _lignes_de_liens(lecture)


def _faits_cites(lecture: Lecture) -> list[tuple[str, str, EtatCouple, str]]:
    faits = []
    for etat in lecture.etats_liens.values():
        if etat.statut != EN_VIGUEUR or not est_un_fait_cite(etat.relation, etat.source, etat.cible):
            continue
        if etat.relation in ("apporte_la_piece", "cite"):
            document = etat.source[1] if etat.source[0] == "document" else etat.cible[1]
            ticket = lecture.ticket_de(etat.cible if etat.source[0] == "document" else etat.source)
            faits.append(("document:" + document, "documents", etat, ticket))
        elif etat.relation == "decision_de":
            faits.append(("acte:" + etat.source[1], "decisions", etat, lecture.effectif(etat.cible[1])))
        elif etat.relation == "regroupe_dans":
            faits.append(("lien:" + str((etat.decisif or {}).get("lien_id", "")), "etapes", etat, ""))
    return faits


def _par_date(lignes: list[LigneHistorique]) -> tuple[LigneHistorique, ...]:
    return tuple(sorted(lignes, key=lambda l: l.date))


def historique(lecture: Lecture) -> tuple[LigneHistorique, ...]:
    lignes = _lignes(lecture)
    premiers: dict[str, tuple[EtatCouple, str, set[str]]] = {}
    for cle, genre, etat, ticket in _faits_cites(lecture):
        if etat.relation == "regroupe_dans":
            lignes.append(_citation(lecture, etat, cle, genre, (etat.source[1], etat.cible[1])))
            continue
        avant = premiers.get(cle)
        tickets = (avant[2] if avant else set()) | ({ticket} if ticket else set())
        jour = _date_du_fait(lecture, etat)
        garde = avant if avant and _date_du_fait(lecture, avant[0]) <= jour else None
        premiers[cle] = (garde[0] if garde else etat, genre, tickets)
    lignes += [_citation(lecture, etat, cle, genre, tuple(sorted(tickets))) for cle, (etat, genre, tickets) in premiers.items()]
    return _par_date([l for l in lignes if l.tickets])


def historiques_des_tickets(magasin: Magasin) -> dict[str, tuple[LigneHistorique, ...]]:
    lecture = lire(magasin)
    par_ticket: dict[str, list[LigneHistorique]] = {}
    for ligne in _lignes(lecture):
        for ticket_id in dict.fromkeys((ligne.ticket, *ligne.tickets)):
            if ticket_id:
                par_ticket.setdefault(ticket_id, []).append(ligne)
    for cle, genre, etat, ticket in _faits_cites(lecture):
        if etat.relation == "regroupe_dans":
            paire = (etat.source[1], etat.cible[1])
            citation = _citation(lecture, etat, cle, genre, paire)
            for ticket_id in dict.fromkeys(paire):
                par_ticket.setdefault(ticket_id, []).append(citation)
        elif ticket:
            par_ticket.setdefault(ticket, []).append(_citation(lecture, etat, cle, genre, (ticket,)))
    return {ticket_id: _par_date(lignes) for ticket_id, lignes in par_ticket.items()}


def historique_du_ticket(magasin: Magasin, ticket_id: str) -> tuple[LigneHistorique, ...]:
    return historiques_des_tickets(magasin).get(ticket_id, ())
