# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Mapping

from . import attentes as attentes_mod
from . import cloture_proposee, relance, schema
from . import historique as historique_mod
from .etats_elements import (
    EtatEtape,
    EtatPiece,
    EtatSignalement,
    Lecture,
    constats_de_resolution,
    etat_etape,
    etat_piece,
    etat_signalement,
    lire,
)
from .historique import LigneHistorique
from .lecture import Magasin
from .liens import PROPOSE, EtatCouple


@dataclass(frozen=True)
class Urgence:

    niveau: str
    declaree_par: str
    declaree_le: str
    jusqu_au: str
    echue: bool
    ligne_id: str


@dataclass(frozen=True)
class Echeance:
    date: str
    origine: str
    porte_sur: str
    ligne_id: str
    depassee_depuis: int | None


@dataclass(frozen=True)
class Ecrit:

    valeur: Any
    date: str
    auteur: str
    ligne_id: str = ""
    lien_id: str = ""
    note_le: str = ""


def _ecrit_de(ligne: Any, valeur: str) -> Ecrit:
    ecrit = str(ligne.ecrit_le)[:10]
    return Ecrit(valeur, ligne.date_fait, ligne.auteur, ligne_id=ligne.ligne_id,
                 note_le=ecrit if ecrit and ecrit != ligne.date_fait else "")


def _ecrit_du_lien(etat: EtatCouple, valeur: str) -> Ecrit:
    lien = etat.decisif or {}
    return Ecrit(valeur, str(lien.get("ecrit_le", ""))[:10], str(lien.get("auteur", "")),
                 lien_id=str(lien.get("lien_id", "")))


@dataclass(frozen=True)
class EtatTicket:
    ticket_id: str
    numero: str
    ancien_numero: str
    provenance: str
    objet: str
    type_ticket: str
    type_ligne: str
    ouvert_le: str
    ouvert_par: str
    parties_communes: tuple[str, ...]
    theme: str
    lots: tuple[str, ...]
    ouvert: bool
    clos_le: str
    motif: str
    regroupe_dans: str
    en_charge: str
    urgence: Urgence | None
    niveau_retire_par: str
    echeances: tuple[Echeance, ...]
    prochaine_action: str
    attentes: tuple[attentes_mod.Attente, ...]
    attentes_fermees: tuple[attentes_mod.Attente, ...]
    principale: attentes_mod.Attente | None
    effets: Mapping[str, attentes_mod.Effet]
    signalements: tuple[EtatSignalement, ...]
    pieces: tuple[EtatPiece, ...]
    etapes: tuple[EtatEtape, ...]
    regle_par: tuple[str, ...]
    lie_a: tuple[str, ...]
    regle_par_resolu: bool
    resolu: bool
    resolu_le: str
    cloture_proposee: bool
    proposition_de_cloture: cloture_proposee.Proposition
    document_a_rattacher: str
    propositions: tuple[EtatCouple, ...]
    dernier_mouvement: str
    ecrits: Mapping[str, Ecrit] = field(default_factory=dict)
    prochaine_action_le: str = ""
    relances_parties: int = 0
    relance_au_panier: str = ""
    attend_le_syndic: bool = False
    intervenants: tuple[str, ...] = ()
    relances_sans_objet: tuple[relance.SansObjet, ...] = ()
    description: str = ""

    @property
    def niveau(self) -> str:
        return self.urgence.niveau if self.urgence is not None and not self.urgence.echue else schema.SANS_NIVEAU

    @property
    def raison_sans_niveau(self) -> str:
        if self.niveau != schema.SANS_NIVEAU:
            return ""
        if self.urgence is not None:
            return schema.ECHU
        return schema.NIVEAU_RETIRE if self.niveau_retire_par else schema.JAMAIS_QUALIFIE

    @property
    def urgent(self) -> bool:
        return self.niveau == "urgent"


@dataclass(frozen=True)
class Etats:

    aujourdhui: date
    tickets: tuple[EtatTicket, ...]
    pieces: tuple[EtatPiece, ...]
    signalements: tuple[EtatSignalement, ...]
    historique: tuple[LigneHistorique, ...]
    propositions: tuple[EtatCouple, ...] = ()

    def ticket(self, ticket_id: str) -> EtatTicket | None:
        return next((t for t in self.tickets if t.ticket_id == ticket_id), None)


def _jours(aujourdhui: date, jour: str) -> int:
    return (aujourdhui - date.fromisoformat(jour)).days


def _derniere(lignes: list[Any], *types: str) -> Any:
    return next((l for l in reversed(lignes) if l.type in types), None)


def _attentes(lecture: Lecture, ticket_id: str, pieces: tuple[EtatPiece, ...]) -> attentes_mod.Calcul:
    lignes = lecture.lignes_du_ticket(ticket_id)
    ne_regle_pas = {l.contenu["ligne"] for l in lignes if l.type == "ne_regle_pas"}
    echanges = [
        attentes_mod.Echange(
            ligne_id=l.ligne_id, date=l.date_fait, de=lecture.partie(str(l.contenu["de"])),
            a=lecture.partie(str(l.contenu["a"])),
            role=attentes_mod.ROLES.get(lecture.nature(l), attentes_mod.MESSAGE),
            attendu=str(l.contenu.get("attendu", "")), ne_regle_pas=l.ligne_id in ne_regle_pas,
        )
        for l in lignes if l.type == "echange_note"
    ]
    pieces_par_echange: dict[str, list[str]] = {}
    for piece in pieces:
        for echange in piece.demandee_par + piece.relancee_par:
            pieces_par_echange.setdefault(echange, []).append(piece.element_id)
    return attentes_mod.calculer(
        echanges, lecture.categories, pieces_par_echange=pieces_par_echange,
        fin_des_pieces={p.element_id: p.terminee_le for p in pieces if p.terminee_le},
        constats=[l.date_fait for l in lignes if l.type == "constat"],
    )


def _a_relire(lecture: Lecture, ticket: Mapping[str, str]) -> attentes_mod.Attente | None:
    if ticket.get("provenance") != "migration":
        return None
    if any(l.type == "relu" for l in lecture.lignes_propres(ticket["ticket_id"])):
        return None
    conseil = next((p for p, c in sorted(lecture.categories.items()) if c == attentes_mod.CONSEIL
                    and lecture.partie(p) == p), attentes_mod.CONSEIL)
    return attentes_mod.Attente(debiteur=conseil, creancier="registre", categorie=attentes_mod.CONSEIL,
                                ouverte_le=str(ticket.get("ecrit_le", ""))[:10], ouverte_par=ticket["ticket_id"],
                                attendu=attentes_mod.RELIRE)


def principale_avec_relire(
    reelles: tuple[attentes_mod.Attente, ...], relire: attentes_mod.Attente,
) -> attentes_mod.Attente:
    return attentes_mod.principale(reelles) or relire


def fermer_par_la_cloture(calcul: attentes_mod.Calcul, le: str, par: str) -> attentes_mod.Calcul:
    fermees = tuple(replace(a, fermee_le=le, fermee_par=par) for a in calcul.ouvertes)
    return attentes_mod.Calcul((), calcul.fermees + fermees, calcul.effets, None)


def _resolu(lecture: Lecture, ticket_id: str, etapes: tuple[EtatEtape, ...], clos: tuple[bool, str],
            apres_reouverture: frozenset[str]) -> bool:
    de_resolution = [e for e in etapes if e.resolution]
    if de_resolution:
        if any(e.franchie_par_ligne in apres_reouverture for e in de_resolution):
            return True
    elif constats_de_resolution(lecture.lignes_du_ticket(ticket_id)):
        return True
    return clos == (False, "resolu")


def apres_la_derniere_reouverture(lignes: list[Any]) -> frozenset[str]:
    debut = max((n for n, l in enumerate(lignes) if l.type == "reouverture" and not l.element_id), default=-1)
    return frozenset(l.ligne_id for l in lignes[debut + 1:])


def _etat_ticket(lecture: Lecture, ticket: Mapping[str, str], aujourdhui: date) -> EtatTicket:
    tid = ticket["ticket_id"]
    propres = lecture.lignes_propres(tid)
    lignes = lecture.lignes_du_ticket(tid)
    ouverture = next(l for l in propres if l.type == "ouverture")
    objet = _derniere(propres, "ouverture", "objet")
    type_ligne = _derniere(propres, "ouverture", "type_ticket")
    concerne = _derniere(propres, "concerne")
    description = _derniere(propres, "description")
    regroupe = lecture.regroupe_dans(tid)
    cloture = _derniere([l for l in propres if not l.element_id], "cloture", "reouverture")
    if regroupe:
        ouvert, clos_le, motif = False, lecture.date_du_regroupement(tid), "regroupe_dans"
    elif cloture is not None and cloture.type == "cloture":
        ouvert, clos_le, motif = False, cloture.date_fait, str(cloture.contenu["motif"])
    else:
        ouvert, clos_le, motif = True, "", ""
    signalements = tuple(etat_signalement(lecture, e, aujourdhui) for e in lecture.elements_du_ticket(tid, "signalement"))
    pieces = tuple(etat_piece(lecture, e, aujourdhui) for e in lecture.elements_du_ticket(tid, "piece"))
    etapes = tuple(sorted(
        (etat_etape(lecture, e) for e in lecture.elements_du_ticket(tid, "etape")),
        key=lambda e: (e.position, e.element_id),
    ))
    calcul = _attentes(lecture, tid, pieces) if not regroupe else attentes_mod.Calcul((), (), {}, None)
    relire = _a_relire(lecture, ticket) if ouvert else None
    if relire is not None:
        ouvertes = tuple(sorted(calcul.ouvertes + (relire,), key=lambda a: a.depuis))
        calcul = attentes_mod.Calcul(ouvertes, calcul.fermees, calcul.effets,
                                     principale_avec_relire(calcul.ouvertes, relire))
    if not ouvert and not regroupe:
        pieces = tuple(replace(p, etat=schema.RECEPTION_NON_NOTEE, ticket_clos_le=clos_le)
                       if p.etat in schema.PIECES_DUES else p for p in pieces)
        calcul = fermer_par_la_cloture(calcul, clos_le, cloture.ligne_id)
    urgence_ligne = _derniere(lignes, "urgence_declaree", "urgence_levee")
    urgence = None
    if urgence_ligne is not None and urgence_ligne.type == "urgence_declaree":
        jusqu_au = str(urgence_ligne.contenu.get("jusqu_au", ""))
        urgence = Urgence(str(urgence_ligne.contenu["niveau"]), urgence_ligne.auteur, urgence_ligne.date_fait,
                          jusqu_au, bool(jusqu_au) and jusqu_au < aujourdhui.isoformat(), urgence_ligne.ligne_id)
    niveau_retire_par = urgence_ligne.ligne_id if urgence_ligne is not None and urgence is None else ""
    echeances: dict[str, Echeance] = {}
    for l in lignes:
        if l.type == "echeance":
            jour = str(l.contenu["date"])
            echeances[str(l.contenu.get("porte_sur", ""))] = Echeance(
                jour, str(l.contenu["origine"]), str(l.contenu.get("porte_sur", "")), l.ligne_id,
                _jours(aujourdhui, jour) if jour < aujourdhui.isoformat() else None,
            )
    soldes = ({p.element_id for p in pieces if p.etat not in schema.PIECES_DUES}
              | {e.element_id for e in etapes if e.franchie_le} | {s.element_id for s in signalements if not s.ouvert})
    echeances = {cle: e for cle, e in echeances.items() if ouvert and not (e.porte_sur and e.porte_sur in soldes)}
    attribution = _derniere(lignes, "attribution")
    prochaine = _derniere(lignes, "prochaine_action")
    constats = constats_de_resolution(lignes)
    regle_par = tuple(e.cible[1] for e in lecture.liens_en_vigueur("regle_par") if e.source == ("ticket", tid))
    lie_a = tuple(
        e.cible[1] if e.source == ("ticket", tid) else e.source[1]
        for e in lecture.liens_en_vigueur("lie_a") if ("ticket", tid) in (e.source, e.cible)
    )
    apres = apres_la_derniere_reouverture(lignes)
    resolu = _resolu(lecture, tid, etapes, (ouvert, motif), apres)
    if not ouvert or regroupe:
        proposition = cloture_proposee.Proposition(False)
    else:
        connus: dict[str, tuple[Any, ...]] = {"signalement": signalements, "piece": pieces, "etape": etapes}
        proposition = cloture_proposee.proposer(cloture_proposee.Contenu(
            elements={n: connus.get(n) or tuple(lecture.elements_du_ticket(tid, n)) for n in schema.NATURES_ELEMENT},
            constats=constats, apres_reouverture=apres, attentes_ouvertes=len(calcul.ouvertes)))
    a_rattacher = [l for l in propres if l.type == "etat_lu_au_registre"
                   and (l.contenu.get("valeurs") or {}).get("piece") == schema.DOCUMENT_A_RATTACHER]
    rattache = any(e.source == ("ticket", tid) and e.cible[0] == "document"
                   and (e.decisif or {}).get("provenance") in schema.PROVENANCES_HUMAINES
                   for e in lecture.liens_en_vigueur("cite")) \
        or any(e.source[0] == "document" and lecture.ticket_de(e.cible) == tid
               for e in lecture.liens_en_vigueur("apporte_la_piece"))
    pas_de_document = _derniere(propres, "pas_de_document") is not None
    mouvements = [l.date_fait for l in lignes] + lecture.dates_des_liens(tid)
    relances = (relance.relances_du_ticket(lecture, tid, pieces, calcul.ouvertes, calcul.fermees)
                if ouvert else relance.AUCUNE)
    ecrits = _ecrits(lecture, tid, (objet, type_ligne, concerne, attribution, urgence_ligne, prochaine),
                     (regroupe, ouvert, cloture, motif), urgence)
    ecrits["dernier_mouvement"] = _dernier_mouvement(lecture, tid, lignes) or _ecrit_de(ouverture, ouverture.date_fait)
    return EtatTicket(
        ticket_id=tid, numero=ticket["numero"], ancien_numero=ticket.get("ancien_numero", ""),
        provenance=ticket.get("provenance", ""), objet=str(objet.contenu["objet"]),
        type_ticket=str(type_ligne.contenu.get("type_ticket", "")) or schema.SANS_TYPE, type_ligne=type_ligne.ligne_id,
        ouvert_le=ouverture.date_fait,
        ouvert_par=ouverture.auteur,
        parties_communes=tuple(concerne.contenu.get("parties_communes", ())) if concerne else (),
        theme=str(concerne.contenu.get("theme", "")) if concerne else "",
        lots=tuple(e.cible[1] for e in lecture.liens_en_vigueur("concerne_le_lot") if e.source == ("ticket", tid)),
        ouvert=ouvert, clos_le=clos_le, motif=motif, regroupe_dans=regroupe,
        en_charge=str(attribution.contenu.get("membre", "")) if attribution else "",
        urgence=urgence, niveau_retire_par=niveau_retire_par, echeances=tuple(echeances.values()),
        prochaine_action=str(prochaine.contenu["texte"]) if prochaine else "",
        attentes=calcul.ouvertes, attentes_fermees=calcul.fermees, principale=calcul.principale,
        effets=calcul.effets, signalements=signalements, pieces=pieces, etapes=etapes,
        regle_par=regle_par, lie_a=lie_a, regle_par_resolu=False, resolu=resolu,
        resolu_le=max(constats) if constats else "", cloture_proposee=proposition.proposee,
        proposition_de_cloture=proposition,
        document_a_rattacher=a_rattacher[-1].ligne_id if a_rattacher and not rattache and not pas_de_document else "",
        propositions=tuple(lecture.propositions_du_ticket(tid)),
        dernier_mouvement=max(mouvements) if mouvements else ouverture.date_fait,
        ecrits=ecrits,
        prochaine_action_le=str(prochaine.contenu.get("date", "")) if prochaine else "",
        relances_parties=relance.relances_parties(lecture, tid, calcul.effets) if not regroupe else 0,
        relance_au_panier=relances.au_panier.ligne_id if relances.au_panier is not None else "",
        relances_sans_objet=relances.sans_objet,
        attend_le_syndic=relance.attend_le_syndic(calcul.ouvertes, pieces),
        intervenants=tuple(e.cible[1] for e in lecture.liens_en_vigueur("intervient") if e.source == ("ticket", tid)),
        description=str(description.contenu.get("texte", "")).strip() if description is not None else "",
    )


def _ecrits(lecture: Lecture, tid: str, lignes: tuple[Any, ...], cloture: tuple[str, bool, Any, str],
            urgence: Urgence | None) -> dict[str, Ecrit]:
    objet, type_ligne, concerne, attribution, urgence_ligne, prochaine = lignes
    regroupe, ouvert, ligne_de_cloture, motif = cloture
    ecrits = {
        "objet": _ecrit_de(objet, str(objet.contenu["objet"])),
        "type": _ecrit_de(type_ligne, str(type_ligne.contenu.get("type_ticket", "")) or schema.SANS_TYPE),
    }
    if concerne is not None:
        ecrits["concerne"] = _ecrit_de(concerne, (tuple(concerne.contenu.get("parties_communes", ())),
                                                  str(concerne.contenu.get("theme", ""))))
    if attribution is not None:
        ecrits["en_charge"] = _ecrit_de(attribution, str(attribution.contenu.get("membre", "")))
    if urgence_ligne is not None:
        ecrits["niveau"] = _ecrit_de(urgence_ligne, urgence.niveau if urgence is not None else schema.SANS_NIVEAU)
    if regroupe:
        lien = next((e for e in lecture.liens_en_vigueur("regroupe_dans") if e.source == ("ticket", tid)), None)
        if lien is not None:
            ecrits["clos"] = _ecrit_du_lien(lien, motif)
    elif not ouvert:
        ecrits["clos"] = _ecrit_de(ligne_de_cloture, motif)
    if prochaine is not None:
        ecrits["prochaine_action"] = _ecrit_de(prochaine, str(prochaine.contenu["texte"]))
    return ecrits


def _dernier_mouvement(lecture: Lecture, tid: str, lignes: list[Any]) -> Ecrit | None:
    candidats = [_ecrit_de(l, l.date_fait) for l in lignes]
    candidats += [_ecrit_du_lien(e, str(e.decisif["ecrit_le"])[:10]) for e in lecture.liens_du_ticket(tid)]
    if not candidats:
        return None
    jour = max(c.date for c in candidats)
    return [c for c in candidats if c.date == jour][-1]


def calculer(magasin: Magasin, aujourdhui: date) -> Etats:
    lecture = lire(magasin)
    tickets = [_etat_ticket(lecture, t, aujourdhui) for t in magasin.tickets]
    resolus = {t.ticket_id for t in tickets if t.resolu}
    tickets = [replace(t, regle_par_resolu=any(r in resolus for r in t.regle_par)) for t in tickets]
    return Etats(
        aujourdhui=aujourdhui,
        tickets=tuple(tickets),
        pieces=tuple(p for t in tickets for p in t.pieces),
        signalements=tuple(s for t in tickets for s in t.signalements),
        historique=historique_mod.historique(lecture),
        propositions=tuple(e for e in lecture.etats_liens.values() if e.statut == PROPOSE),
    )
