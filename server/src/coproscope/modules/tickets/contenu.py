# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping

from . import schema


class GesteRefuse(ValueError):
    pass


class GesteInformatif(GesteRefuse):
    pass


class GesteDejaFait(GesteInformatif):
    pass


class ContenuIllisible(ValueError):
    pass


TEXTE, DATE, LISTE, IDENT, IDENTS, TEXTES, ENTIER, CATEGORIE, CHAMPS, TEXTE_LONG = (
    "texte", "date", "liste", "ident", "idents", "textes", "entier", "categorie", "champs", "texte_long",
)

_IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}")
_CATEGORIE = re.compile(r"[a-z][a-z_]{0,39}")
_JOUR = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Cle:

    forme: str
    requise: bool = False
    longueur: int = 0
    valeurs: tuple[str, ...] = ()
    nombre: int = 0


def _texte(n: int, requise: bool = False) -> Cle:
    return Cle(TEXTE, requise, longueur=n)


def _texte_long(n: int, requise: bool = False) -> Cle:
    return Cle(TEXTE_LONG, requise, longueur=n)


def _liste(valeurs: tuple[str, ...], requise: bool = False) -> Cle:
    return Cle(LISTE, requise, valeurs=valeurs)


_ID = Cle(IDENT)
_ID_REQUIS = Cle(IDENT, True)
_DATE = Cle(DATE)
_DATE_REQUISE = Cle(DATE, True)
_ENTIER_REQUIS = Cle(ENTIER, True)

CLE_ATTENTES = "attentes"

TEXTE_LONG_MAX = 2000

CLES_PAR_TYPE: dict[str, dict[str, Cle]] = {
    "ouverture": {"objet": _texte(120, True), "type_ticket": _liste(schema.TYPES_TICKET)},
    "objet": {"objet": _texte(120, True)},
    "description": {"texte": _texte_long(TEXTE_LONG_MAX)},
    "type_ticket": {"type_ticket": _liste(schema.TYPES_TICKET)},
    "concerne": {"parties_communes": Cle(TEXTES, longueur=80, nombre=10), "theme": _texte(80)},
    "note": {"texte": _texte_long(TEXTE_LONG_MAX, True)},
    "echange_note": {
        "de": _ID_REQUIS, "a": _ID_REQUIS, "canal": _liste(schema.CANAUX, True),
        "resume": _texte(280), "attendu": _liste(schema.ATTENDUS),
        "nature": _liste(schema.NATURES_MESSAGE), "repond_a": _ID,
        "envoi": _ID,
        "relance": _ID,
    },
    "signalement_ouvert": {"qui": _liste(schema.QUI_SIGNALE, True), "personne": _ID, "lieu": _texte(80)},
    "signalement_detache": {"vers_ticket": _ID_REQUIS},
    "ne_pas_prevenir": {"motif": _texte(280, True)},
    "piece_creee": {"libelle": _texte(120, True), "nature_piece": _texte(80), "demandee_a": _ID, "demande": _ID},
    "piece_demandee": {"par_ligne": _ID_REQUIS},
    "piece_relancee": {"par_ligne": _ID_REQUIS},
    "piece_recue": {},
    "piece_abandonnee": {"motif": _texte(280, True)},
    "pas_la_bonne_piece": {"lien": _ID_REQUIS},
    "etape_ajoutee": {
        "libelle": _texte(120, True), "position": _ENTIER_REQUIS, "resolution": _liste(("oui", "non")),
        "sous_etape_de": _ID, "qui": _ID, "prevue_le": _DATE,
    },
    "etape_modifiee": {"libelle": _texte(120), "position": Cle(ENTIER), "resolution": _liste(("oui", "non")),
                       "qui": _ID, "prevue_le": _DATE},
    "etape_franchie": {"par": _ID},
    "echeance": {"date": _DATE_REQUISE, "origine": _texte(120, True), "porte_sur": _ID},
    "nature_message": {"ligne": _ID_REQUIS, "nature": _liste(schema.NATURES_MESSAGE, True)},
    "ne_regle_pas": {"ligne": _ID_REQUIS},
    "attribution": {"membre": _ID},
    "urgence_declaree": {"niveau": _liste(schema.NIVEAUX_URGENCE, True), "jusqu_au": _DATE},
    "urgence_levee": {},
    "constat": {"texte": _texte(280, True), "signalements": Cle(IDENTS, nombre=500),
                "resolution": _liste(("oui", "non"))},
    "cloture": {"motif": _liste(schema.MOTIFS_CLOTURE, True), "groupe": _ID, "texte": _texte(280)},
    "reouverture": {"raison": _texte(280, True)},
    "cloture_groupee": {"par_ticket": _ID_REQUIS, "tickets": Cle(IDENTS, True, nombre=500)},
    "cloture_groupee_defaite": {"ligne": _ID_REQUIS},
    "prochaine_action": {"texte": _texte(280, True), "date": _DATE},
    "etat_lu_au_registre": {
        "registre": Cle(CATEGORIE, True), "statut_lu": _texte(80, True),
        "valeurs": Cle(CHAMPS, longueur=280, nombre=20),
    },
    "interlocuteur": {
        "interlocuteur": _ID_REQUIS, "categorie": Cle(CATEGORIE, True), "libelle": _texte(80),
        "personne": _ID, "groupe": _ID,
    },
    "annulation": {"ligne": _ID_REQUIS},
    "relu": {},
    "pas_de_document": {"motif": _texte(280)},
    "relance_preparee": {"pieces": Cle(IDENTS, nombre=500), CLE_ATTENTES: Cle(IDENTS, nombre=500)},
    "passage_de_regle": {"regle": Cle(CATEGORIE, True), "proposes": _ENTIER_REQUIS},
}


def _refus(type_ligne: str, cle: str, raison: str) -> GesteRefuse:
    return GesteRefuse("%s : %s : %s" % (type_ligne, cle, raison))


def jour(valeur: str) -> date | None:
    if not isinstance(valeur, str) or not _JOUR.fullmatch(valeur):
        return None
    try:
        return date.fromisoformat(valeur)
    except ValueError:
        return None


def identifiant_valide(valeur: Any) -> bool:
    return isinstance(valeur, str) and _IDENT.fullmatch(valeur) is not None


def categorie_valide(valeur: Any) -> bool:
    return isinstance(valeur, str) and _CATEGORIE.fullmatch(valeur) is not None


def _normaliser(type_ligne: str, nom: str, cle: Cle, valeur: Any) -> Any:
    if cle.forme == TEXTE:
        if not isinstance(valeur, str):
            raise _refus(type_ligne, nom, "un texte est attendu")
        texte = " ".join(valeur.split())
        if len(texte) > cle.longueur:
            raise _refus(type_ligne, nom, "texte de plus de %d caractères" % cle.longueur)
        return texte
    if cle.forme == TEXTE_LONG:
        if not isinstance(valeur, str):
            raise _refus(type_ligne, nom, "un texte est attendu")
        if any(c not in "\n\t\r" and unicodedata.category(c) == "Cc" for c in valeur):
            raise _refus(type_ligne, nom, "caractère de contrôle refusé")
        texte = valeur.replace("\r\n", "\n").replace("\r", "\n")
        if not texte.strip():
            return ""
        if len(texte) > cle.longueur:
            raise _refus(type_ligne, nom, "texte de plus de %d caractères" % cle.longueur)
        return texte
    if cle.forme == DATE:
        if jour(valeur) is None:
            raise _refus(type_ligne, nom, "date illisible : AAAA-MM-JJ attendu")
        return valeur
    if cle.forme == LISTE:
        if valeur not in cle.valeurs:
            raise _refus(type_ligne, nom, "hors liste (valeurs admises : %s)" % ", ".join(cle.valeurs))
        return valeur
    if cle.forme == IDENT:
        if not identifiant_valide(valeur):
            raise _refus(type_ligne, nom, "identifiant attendu")
        return valeur
    if cle.forme == CATEGORIE:
        if not categorie_valide(valeur):
            raise _refus(type_ligne, nom, "mot en minuscules et soulignés attendu")
        return valeur
    if cle.forme == ENTIER:
        if not isinstance(valeur, int) or isinstance(valeur, bool) or valeur < 0:
            raise _refus(type_ligne, nom, "entier positif ou nul attendu")
        return valeur
    if cle.forme in (IDENTS, TEXTES):
        if not isinstance(valeur, list) or len(valeur) > cle.nombre:
            raise _refus(type_ligne, nom, "liste de %d éléments au plus attendue" % cle.nombre)
        forme = Cle(IDENT) if cle.forme == IDENTS else Cle(TEXTE, longueur=cle.longueur)
        return [_normaliser(type_ligne, nom, forme, element) for element in valeur]
    if cle.forme == CHAMPS:
        if not isinstance(valeur, dict) or len(valeur) > cle.nombre:
            raise _refus(type_ligne, nom, "table de %d champs au plus attendue" % cle.nombre)
        champs: dict[str, str] = {}
        for champ, texte in sorted(valeur.items()):
            if not categorie_valide(champ):
                raise _refus(type_ligne, nom, "nom de champ illisible")
            champs[champ] = _normaliser(type_ligne, nom, Cle(TEXTE, longueur=cle.longueur), texte)
        return champs
    raise _refus(type_ligne, nom, "forme non déclarée")


def valider(type_ligne: str, contenu: Mapping[str, Any]) -> dict[str, Any]:
    cles = CLES_PAR_TYPE.get(type_ligne)
    if cles is None:
        raise GesteRefuse("type de ligne hors liste")
    if not isinstance(contenu, Mapping):
        raise _refus(type_ligne, "contenu", "une table de clés est attendue")
    inconnues = sorted(nom for nom in contenu if nom not in cles)
    if inconnues:
        raise _refus(type_ligne, "contenu", "clé inconnue : %s" % ", ".join(str(n)[:40] for n in inconnues))
    normalise: dict[str, Any] = {}
    for nom, cle in cles.items():
        valeur = contenu.get(nom)
        normale = None if _vide(valeur) else _normaliser(type_ligne, nom, cle, valeur)
        if _vide(normale):
            if cle.requise:
                raise _refus(type_ligne, nom, "clé requise absente ou vide")
            continue
        normalise[nom] = normale
    return normalise


def _vide(valeur: Any) -> bool:
    return valeur is None or (isinstance(valeur, (str, list, dict)) and len(valeur) == 0)


def serialiser(contenu: Mapping[str, Any]) -> str:
    return json.dumps(contenu, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def relire(texte: str) -> dict[str, Any]:
    if not texte:
        return {}
    try:
        valeur = json.loads(texte)
    except json.JSONDecodeError as exc:
        raise ContenuIllisible("contenu d'une ligne du journal illisible") from exc
    if not isinstance(valeur, dict):
        raise ContenuIllisible("contenu d'une ligne du journal : une table de clés est attendue")
    return valeur
