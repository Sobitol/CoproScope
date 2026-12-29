# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping

from . import schema
from .lecture import Ligne, Magasin
from .liens import EN_VIGUEUR, PROPOSE, Couple, EtatCouple, derniers_passages, resoudre


@dataclass(frozen=True)
class EtatSignalement:
    element_id: str
    ticket_id: str
    qui: str
    personne: str
    lieu: str
    lots: tuple[str, ...]
    messages: tuple[str, ...]
    premier_message: str
    dernier_message: str
    repondu_le: str
    resolution_le: str
    prevenu_le: str
    dispense: str
    ouvert: bool
    clos_le: str
    motif: str


@dataclass(frozen=True)
class EtatPiece:
    element_id: str
    ticket_id: str
    libelle: str
    nature_piece: str
    demandee_a: str
    etat: str
    demandee_le: str
    demandee_par: tuple[str, ...]
    relancee_par: tuple[str, ...]
    relances: tuple[str, ...]
    promise_pour: str
    documents: tuple[str, ...]
    terminee_le: str
    motif_abandon: str
    ticket_clos_le: str = ""
    recue_par: str = ""
    recue_notee_le: str = ""
    demandee_a_categorie: str = ""
    demande: str = ""


@dataclass(frozen=True)
class EtatEtape:
    element_id: str
    ticket_id: str
    libelle: str
    position: int
    resolution: bool
    franchie_le: str
    par: str
    franchie_par_ligne: str = ""
    sous_etape_de: str = ""
    qui: str = ""
    prevue_le: str = ""


@dataclass
class Lecture:

    magasin: Magasin
    lignes: list[Ligne]
    etats_liens: dict[Couple, EtatCouple]
    categories: dict[str, str] = field(default_factory=dict)
    groupes: dict[str, str] = field(default_factory=dict)
    regroupements: dict[str, tuple[str, str]] = field(default_factory=dict)
    natures: dict[str, str] = field(default_factory=dict)
    ticket_des_elements: dict[str, str] = field(default_factory=dict)
    retraits: dict[str, Ligne] = field(default_factory=dict)
    rappels: set[str] = field(default_factory=set)
    relances_portees: dict[str, str] = field(default_factory=dict)
    relances_depuis_l_envoi: set[str] = field(default_factory=set)

    def partie(self, interlocuteur: str) -> str:
        return self.groupes.get(interlocuteur, interlocuteur)

    def nature(self, ligne: Ligne) -> str:
        return self.natures.get(ligne.ligne_id, str(ligne.contenu.get("nature", "")))

    def effectif(self, ticket_id: str) -> str:
        vus: set[str] = set()
        while ticket_id in self.regroupements and ticket_id not in vus:
            vus.add(ticket_id)
            ticket_id = self.regroupements[ticket_id][0]
        return ticket_id

    def regroupe_dans(self, ticket_id: str) -> str:
        return self.regroupements.get(ticket_id, ("", ""))[0]

    def date_du_regroupement(self, ticket_id: str) -> str:
        return self.regroupements.get(ticket_id, ("", ""))[1]

    def lignes_propres(self, ticket_id: str) -> list[Ligne]:
        return [l for l in self.lignes if l.ticket_id == ticket_id]

    def lignes_du_ticket(self, ticket_id: str) -> list[Ligne]:
        return [l for l in self.lignes if l.ticket_id and self.effectif(l.ticket_id) == ticket_id]

    def lignes_de_l_element(self, element_id: str) -> list[Ligne]:
        return [l for l in self.lignes if l.element_id == element_id]

    def elements_du_ticket(self, ticket_id: str, nature: str) -> list[Mapping[str, str]]:
        return [
            e for e in self.magasin.elements
            if e["nature"] == nature and self.ticket_des_elements.get(e["element_id"]) == ticket_id
        ]

    def ligne(self, ligne_id: str) -> Ligne | None:
        return next((l for l in self.lignes if l.ligne_id == ligne_id), None)

    def ticket_de(self, objet: tuple[str, str]) -> str:
        genre, identifiant = objet
        if genre == "ticket":
            return self.effectif(identifiant)
        return self.ticket_des_elements.get(identifiant, "")

    def liens_en_vigueur(self, relation: str) -> list[EtatCouple]:
        return [e for e in self.etats_liens.values() if e.statut == EN_VIGUEUR and e.relation == relation]

    def lignes_liees(self, element_id: str, relation: str) -> list[Ligne]:
        ids = {
            e.source[1] for e in self.liens_en_vigueur(relation)
            if e.source[0] == "ligne" and e.cible == ("signalement", element_id)
        }
        return [l for l in self.lignes if l.ligne_id in ids]

    def propositions_du_ticket(self, ticket_id: str) -> list[EtatCouple]:
        return [
            e for e in self.etats_liens.values()
            if e.statut == PROPOSE and ("ticket", ticket_id) in (e.source, e.cible)
        ]

    def liens_du_ticket(self, ticket_id: str) -> list[EtatCouple]:
        return [
            e for e in self.etats_liens.values()
            if e.decisif is not None and ticket_id in (self.ticket_de(e.source), self.ticket_de(e.cible))
        ]

    def dates_des_liens(self, ticket_id: str) -> list[str]:
        return [str(e.decisif["ecrit_le"])[:10] for e in self.liens_du_ticket(ticket_id)]


def retraits_du_journal(journal: tuple[Ligne, ...]) -> dict[str, Ligne]:
    annulations = {str(l.contenu["ligne"]): l for l in journal if l.type == "annulation"}
    defaites = {
        str(l.contenu["ligne"]): l for l in journal
        if l.type == "cloture_groupee_defaite" and l.ligne_id not in annulations
    }
    retraits = dict(annulations)
    for l in journal:
        if l.ligne_id in retraits:
            continue
        if l.type == "cloture_groupee" and l.ligne_id in defaites:
            retraits[l.ligne_id] = defaites[l.ligne_id]
        elif l.type == "cloture" and str(l.contenu.get("groupe", "")) in defaites:
            retraits[l.ligne_id] = defaites[str(l.contenu["groupe"])]
    return retraits


def lire(magasin: Magasin) -> Lecture:
    retraits = retraits_du_journal(magasin.journal)
    lignes = [l for l in magasin.journal if l.ligne_id not in retraits]
    lecture = Lecture(magasin, lignes, resoudre(magasin.liens, derniers_passages(magasin.journal)),
                      retraits=retraits)
    for l in lignes:
        if l.type == "interlocuteur":
            interlocuteur = str(l.contenu["interlocuteur"])
            groupe = str(l.contenu.get("groupe", ""))
            if groupe:
                lecture.groupes[interlocuteur] = groupe
            else:
                lecture.groupes.pop(interlocuteur, None)
            lecture.categories[interlocuteur] = str(l.contenu["categorie"])
        elif l.type == "nature_message":
            lecture.natures[str(l.contenu["ligne"])] = str(l.contenu["nature"])
        elif l.type == "piece_relancee":
            lecture.rappels.add(str(l.contenu.get("par_ligne", "")))
        elif l.type == "echange_note":
            if l.contenu.get("relance"):
                lecture.relances_portees[str(l.contenu["relance"])] = l.ligne_id
            if l.contenu.get("envoi"):
                lecture.relances_depuis_l_envoi.clear()
        elif l.type == "relance_preparee":
            lecture.relances_depuis_l_envoi.add(l.ligne_id)
    for etat in lecture.etats_liens.values():
        if etat.statut == EN_VIGUEUR and etat.relation == "regroupe_dans" and etat.source[0] == "ticket":
            lecture.regroupements[etat.source[1]] = (etat.cible[1], str(etat.decisif["ecrit_le"])[:10])
    origine = {e["element_id"]: e["ticket_origine"] for e in magasin.elements}
    for l in lignes:
        if l.type == "signalement_detache":
            origine[l.element_id] = str(l.contenu["vers_ticket"])
    lecture.ticket_des_elements = {eid: lecture.effectif(tid) for eid, tid in origine.items()}
    return lecture


def constats_de_resolution(lignes: list[Ligne], element_id: str = "") -> list[str]:
    debut = max((n for n, l in enumerate(lignes) if l.type == "reouverture"
                 and (not l.element_id or (element_id and l.element_id == element_id))), default=-1)
    return [
        l.date_fait for l in lignes[debut + 1:]
        if l.type == "constat" and l.contenu.get("resolution", "oui") != "non"
        and (not element_id or not l.contenu.get("signalements") or element_id in l.contenu["signalements"])
    ]


def _derniere(lignes: list[Ligne], *types: str) -> Ligne | None:
    return next((l for l in reversed(lignes) if l.type in types), None)


def etat_signalement(lecture: Lecture, element: Mapping[str, str], aujourdhui: date) -> EtatSignalement:
    eid = element["element_id"]
    ticket_id = lecture.ticket_des_elements.get(eid, "")
    creation = next(l for l in lecture.magasin.journal if l.ligne_id == element["cree_par_ligne"])
    propres = lecture.lignes_de_l_element(eid)
    messages = sorted(lecture.lignes_liees(eid, "signale"), key=lambda l: (l.date_fait, l.ordre))
    informe = sorted(l.date_fait for l in lecture.lignes_liees(eid, "informe"))
    dernier = messages[-1].date_fait if messages else ""
    dispense = _derniere(propres, "ne_pas_prevenir")
    cloture = _derniere(propres, "cloture", "reouverture")
    clos = cloture is not None and cloture.type == "cloture"
    lignes = lecture.lignes_du_ticket(ticket_id)
    if clos:
        fin = next((n for n, l in enumerate(lignes) if l.ligne_id == cloture.ligne_id), None)
        lignes = lignes if fin is None else lignes[:fin + 1]
    resolutions = constats_de_resolution(lignes, eid)
    resolution = max(resolutions) if resolutions else ""
    return EtatSignalement(
        element_id=eid, ticket_id=ticket_id, qui=str(creation.contenu["qui"]),
        personne=str(creation.contenu.get("personne", "")), lieu=str(creation.contenu.get("lieu", "")),
        lots=tuple(
            e.cible[1] for e in lecture.liens_en_vigueur("concerne_le_lot") if e.source == ("signalement", eid)
        ),
        messages=tuple(l.ligne_id for l in messages),
        premier_message=messages[0].date_fait if messages else "",
        dernier_message=dernier,
        repondu_le=informe[-1] if informe and informe[-1] >= dernier else "",
        resolution_le=resolution,
        prevenu_le=next((jour for jour in informe if resolution and jour >= resolution), ""),
        dispense=str(dispense.contenu["motif"]) if dispense else "",
        ouvert=not clos, clos_le=cloture.date_fait if clos else "",
        motif=str(cloture.contenu["motif"]) if clos else "",
    )


def date_du_fait(lecture: Lecture, etat: EtatCouple) -> str:
    lien = etat.decisif or {}
    ligne = lecture.ligne(str(lien.get("ligne_id", ""))) if lien.get("ligne_id") else None
    return ligne.date_fait if ligne is not None and ligne.type == "piece_recue" else str(lien.get("ecrit_le", ""))[:10]


def etat_piece(lecture: Lecture, element: Mapping[str, str], aujourdhui: date) -> EtatPiece:
    eid = element["element_id"]
    ticket_id = lecture.ticket_des_elements.get(eid, "")
    creation = next(l for l in lecture.magasin.journal if l.ligne_id == element["cree_par_ligne"])
    propres = lecture.lignes_de_l_element(eid)

    def date_de(ligne: Ligne) -> str:
        echange = lecture.ligne(str(ligne.contenu.get("par_ligne", "")))
        return echange.date_fait if echange is not None else ligne.date_fait

    demandes = [l for l in propres if l.type == "piece_demandee"]
    relances = [l for l in propres if l.type == "piece_relancee"]
    recus = [
        e for e in lecture.liens_en_vigueur("apporte_la_piece")
        if e.cible == ("piece", eid) and e.source[0] == "document"
    ]
    abandon = _derniere(propres, "piece_abandonnee")

    premier = min(recus, key=lambda e: (date_du_fait(lecture, e), str(e.decisif["ecrit_le"]))) if recus else None
    if recus:
        etat, fin = "recue", date_du_fait(lecture, premier)
    elif abandon is not None:
        etat, fin = "abandonnee", abandon.date_fait
    elif demandes:
        etat, fin = "demandee", ""
    else:
        etat, fin = "a_demander", ""
    promesse = _derniere(
        [l for l in lecture.lignes_du_ticket(ticket_id) if l.type == "echeance" and l.contenu.get("porte_sur") == eid],
        "echeance",
    )
    return EtatPiece(
        element_id=eid, ticket_id=ticket_id, libelle=str(creation.contenu["libelle"]),
        nature_piece=str(creation.contenu.get("nature_piece", "")),
        demandee_a=lecture.partie(str(creation.contenu.get("demandee_a", ""))) if creation.contenu.get("demandee_a") else "",
        demandee_a_categorie=(lecture.categories.get(lecture.partie(str(creation.contenu["demandee_a"])), "")
                              if creation.contenu.get("demandee_a") else ""),
        demande=str(creation.contenu.get("demande", "")),
        etat=etat, demandee_le=min(date_de(l) for l in demandes) if demandes else "",
        demandee_par=tuple(str(l.contenu["par_ligne"]) for l in demandes),
        relancee_par=tuple(str(l.contenu["par_ligne"]) for l in relances),
        relances=tuple(date_de(l) for l in relances),
        promise_pour=str(promesse.contenu["date"]) if promesse and etat in schema.PIECES_DUES else "",
        documents=tuple(e.source[1] for e in recus), terminee_le=fin,
        motif_abandon=str(abandon.contenu["motif"]) if abandon is not None and etat == "abandonnee" else "",
        recue_par=str(premier.decisif.get("lien_id", "")) if etat == "recue" else "",
        recue_notee_le=(str(premier.decisif["ecrit_le"])[:10]
                        if etat == "recue" and str(premier.decisif["ecrit_le"])[:10] != fin else ""),
    )


def etat_etape(lecture: Lecture, element: Mapping[str, str]) -> EtatEtape:
    eid = element["element_id"]
    creation = next(l for l in lecture.magasin.journal if l.ligne_id == element["cree_par_ligne"])
    valeurs: dict[str, Any] = dict(creation.contenu)
    for l in lecture.lignes_de_l_element(eid):
        if l.type == "etape_modifiee":
            valeurs.update({cle: valeur for cle, valeur in l.contenu.items() if valeur not in ("", None)})
    franchie = _derniere(lecture.lignes_de_l_element(eid), "etape_franchie")
    return EtatEtape(
        element_id=eid, ticket_id=lecture.ticket_des_elements.get(eid, ""), libelle=str(valeurs["libelle"]),
        position=int(valeurs["position"]), resolution=valeurs.get("resolution") == "oui",
        franchie_le=franchie.date_fait if franchie else "", par=str(franchie.contenu.get("par", "")) if franchie else "",
        franchie_par_ligne=franchie.ligne_id if franchie else "",
        sous_etape_de=str(valeurs.get("sous_etape_de", "")), qui=str(valeurs.get("qui", "")),
        prevue_le=str(valeurs.get("prevue_le", "")),
    )
