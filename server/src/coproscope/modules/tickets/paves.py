# -*- coding: utf-8 -*-
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Callable, Iterable, Sequence

from . import attentes as attentes_mod
from . import schema
from .etats import EtatTicket
from .historique import est_retiree
from .liens import EtatCouple


def rang(etat: EtatTicket) -> str:
    if not etat.ouvert:
        return "clos"
    principale = etat.principale
    if principale is None:
        return "personne"
    if principale.categorie == attentes_mod.CONSEIL:
        return "conseil"
    if principale.categorie == attentes_mod.SYNDIC:
        return "syndic"
    return "autre"


def a_relire(etat: EtatTicket) -> bool:
    return any(a.attendu == attentes_mod.RELIRE for a in etat.attentes)


Predicat = Callable[[Any], bool]

PAVES_TICKETS: tuple[tuple[str, str, Predicat], ...] = (
    ("ouverts", "Ouverts", lambda e: e.ouvert),
    ("conseil", "À faire par le conseil syndical", lambda e: rang(e) == "conseil"),
    ("syndic", "Attend le syndic", lambda e: rang(e) == "syndic"),
    ("autre", "Attend un autre interlocuteur", lambda e: rang(e) == "autre"),
    ("personne", "N'attend personne", lambda e: rang(e) == "personne"),
    ("clos", "Clos", lambda e: not e.ouvert),
    (
        "syndic_derriere_conseil", "Attend aussi le syndic, derrière une action du conseil",
        lambda e: rang(e) == "conseil" and any(a.categorie == attentes_mod.SYNDIC for a in e.attentes),
    ),
)


def _au_niveau(niveau: str) -> Predicat:
    return lambda e: e.ouvert and e.niveau == niveau


def rang_du_niveau(etat: EtatTicket) -> int:
    return schema.ORDRE_DES_NIVEAUX.index(etat.niveau) if etat.ouvert else len(schema.ORDRE_DES_NIVEAUX)


PAVES_URGENCE: tuple[tuple[str, str, Predicat], ...] = tuple(
    (niveau, schema.LIBELLES_NIVEAUX[niveau], _au_niveau(niveau)) for niveau in schema.ORDRE_DES_NIVEAUX
) + (("echues", "dont échues", lambda e: e.ouvert and e.raison_sans_niveau == schema.ECHU),)
PAVES_PIECES: tuple[tuple[str, str, Predicat], ...] = (
    ("attendues", "Attendues", lambda p: p.etat in schema.PIECES_DUES),
    ("recues", "Reçues", lambda p: p.etat == "recue"),
    ("abandonnees", "Abandonnées", lambda p: p.etat == "abandonnee"),
    ("non_notees", "Réception non notée, ticket clos", lambda p: p.etat == schema.RECEPTION_NON_NOTEE),
    ("toutes", "Toutes", lambda p: True),
)
PAVES_PROPOSITIONS: tuple[tuple[str, str, Predicat], ...] = (
    ("a_confirmer", "À confirmer", lambda c: True),
)
PAVES_HISTORIQUE: tuple[tuple[str, str, Predicat], ...] = (
    ("tout", "Tout", lambda f: not est_retiree(f)),
    ("echanges", "Échanges", lambda f: f.genre == "echanges" and not est_retiree(f)),
    ("documents", "Documents", lambda f: f.genre == "documents" and not est_retiree(f)),
    ("decisions", "Décisions", lambda f: f.genre == "decisions" and not est_retiree(f)),
    ("etapes", "Étapes", lambda f: f.genre == "etapes" and not est_retiree(f)),
    ("retirees", "Retirées", est_retiree),
)
CE_QUE_COMPTE: dict[str, str] = {
    "PAVES_TICKETS": "tickets", "PAVES_URGENCE": "tickets", "PAVES_PIECES": "pieces",
    "PAVES_PROPOSITIONS": "propositions", "PAVES_HISTORIQUE": "historique",
}

ETATS_AFFICHES: dict[str, tuple[str, ...]] = {
    "qui_doit_agir": ("echange_note",),
    "depuis": ("echange_note",),
    "relances": ("echange_note",),
    "en_retard": ("echeance",),
    "piece_demandee": ("piece_demandee",),
    "piece_recue": ("lien:apporte_la_piece",),
    "prevenu": ("lien:informe",),
    "etape_franchie": ("etape_franchie",),
    "en_charge": ("attribution",),
    "niveau": ("urgence_declaree", "urgence_levee"),
    "clos": ("cloture", "lien:regroupe_dans"),
    "propose": ("lien:propose",),
    "relire_le_ticket_repris": ("ticket:migration", "relu"),
    "document_a_rattacher": ("etat_lu_au_registre", "pas_de_document", "lien:cite"),
    "objet": ("ouverture", "objet"),
    "type": ("ouverture", "type_ticket"),
    "concerne": ("concerne",),
    "prochaine_action": ("prochaine_action",),
}


@dataclass(frozen=True)
class Filtres:

    plus_de_30_jours: bool = False
    type_ticket: str = ""
    demandee_a: str = ""
    recherche: str = ""
    niveau: str = ""


def _plier(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte)
    return " ".join("".join(c for c in decompose if not unicodedata.combining(c)).lower().split())


def _depuis_plus_de_30_jours(jour: str, aujourdhui: date) -> bool:
    return bool(jour) and date.fromisoformat(jour) < aujourdhui - timedelta(days=30)


def attente_de_plus_de_30_jours(etat: EtatTicket, aujourdhui: date) -> attentes_mod.Attente | None:
    retenues = [a for a in etat.attentes if _depuis_plus_de_30_jours(a.depuis, aujourdhui)]
    return min(retenues, key=lambda a: a.depuis) if retenues else None


def _retenu(objet: Any, filtres: Filtres, aujourdhui: date) -> bool:
    if isinstance(objet, EtatTicket):
        if filtres.type_ticket and objet.type_ticket != filtres.type_ticket:
            return False
        if filtres.niveau and objet.niveau != filtres.niveau:
            return False
        if filtres.plus_de_30_jours and attente_de_plus_de_30_jours(objet, aujourdhui) is None:
            return False
        if filtres.recherche and _plier(filtres.recherche) not in _plier(objet.numero + " " + objet.objet):
            return False
        return True
    if hasattr(objet, "demandee_le"):
        if filtres.demandee_a and objet.demandee_a != filtres.demandee_a:
            return False
        if filtres.plus_de_30_jours and not _depuis_plus_de_30_jours(objet.demandee_le, aujourdhui):
            return False
        if filtres.recherche and _plier(filtres.recherche) not in _plier(objet.libelle):
            return False
    return True


def _ordre(objet: Any) -> tuple[Any, ...]:
    if isinstance(objet, EtatTicket):
        depuis = objet.principale.depuis if objet.principale is not None else "9999-12-31"
        return (rang_du_niveau(objet), depuis, objet.numero)
    if hasattr(objet, "demandee_le"):
        return (objet.demandee_le or "9999-12-31", objet.element_id)
    if isinstance(objet, EtatCouple):
        return (str(objet.propositions[0].get("ecrit_le", "")) if objet.propositions else "", objet.couple)
    return (objet.date, objet.cle)


def filtrer(
    objets: Iterable[Any],
    paves: Sequence[tuple[str, str, Predicat]],
    pave: str,
    aujourdhui: date,
    filtres: Filtres = Filtres(),
) -> list[Any]:
    predicat = next((p for cle, _, p in paves if cle == pave), None)
    if predicat is None:
        raise KeyError("pavé inconnu : %s" % pave)
    return sorted((o for o in objets if predicat(o) and _retenu(o, filtres, aujourdhui)), key=_ordre)


def compter(
    objets: Sequence[Any],
    paves: Sequence[tuple[str, str, Predicat]],
    aujourdhui: date,
    filtres: Filtres = Filtres(),
) -> dict[str, int]:
    return {cle: len(filtrer(objets, paves, cle, aujourdhui, filtres)) for cle, _, _ in paves}
