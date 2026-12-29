# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Mapping

from ..core.common import read_csv
from ..vault import gouvernance_store
from . import _suivis_schema as schema

_CHAMPS = frozenset(schema.CHAMPS_EVENEMENT) | frozenset(schema.CHAMPS_OUVERTURE)
_JOUR = re.compile(r"\d{4}-\d{2}-\d{2}")
_ATTRIBUTS_OUVERTURE = ("famille", "nature", "lieu", "urgent")


class ImportIllisible(ValueError):
    pass


@dataclass
class Lecture:

    empreinte_fichier: str
    lues: int = 0
    deja_vues: int = 0
    refus: list[tuple[int, str]] = field(default_factory=list)
    nouveaux_suivis: list[dict[str, str]] = field(default_factory=list)
    evenements: list[dict[str, str]] = field(default_factory=list)

    @property
    def acceptees(self) -> int:
        return len(self.evenements)

    @property
    def refusees(self) -> int:
        return len(self.refus)


def empreinte(ligne: Mapping[str, str]) -> str:
    morceaux = (
        ligne["cle"], ligne["type"], ligne["date"], ligne["acteur"],
        schema.plier(ligne["resume"]),
    )
    return "E-" + hashlib.sha256("\x1f".join(morceaux).encode("utf-8")).hexdigest()[:24]


def _hors_liste(nom: str, admises: tuple[str, ...], precision: str = "") -> str:
    return "%s hors liste%s (valeurs admises : %s)" % (nom, precision, ", ".join(admises))


def _jour(valeur: str) -> date | None:
    texte = valeur.strip()
    if not _JOUR.fullmatch(texte[:10]) or (len(texte) > 10 and texte[10] not in "T "):
        return None
    try:
        return date.fromisoformat(texte[:10])
    except ValueError:
        return None


def _texte(valeur: str) -> str:
    return " ".join(valeur.split())


def _valider(objet: dict[str, Any], aujourdhui: date, inventaire: set[str]) -> dict[str, str] | str:
    inconnus = sorted(set(objet) - _CHAMPS)
    if inconnus:
        return "champ inconnu : %s" % ", ".join(nom[:40] for nom in inconnus)
    manquants = [nom for nom in schema.CHAMPS_EVENEMENT if nom not in objet]
    if manquants:
        return "champ manquant : %s" % ", ".join(manquants)
    pas_textes = [nom for nom in objet if nom != "urgent" and not isinstance(objet[nom], str)]
    if pas_textes:
        return "un texte est attendu pour : %s" % ", ".join(pas_textes)
    if "urgent" in objet and not isinstance(objet["urgent"], bool):
        return "urgent attend true ou false"
    type_ = schema.canonique(objet["type"], schema.TYPES)
    if type_ is None:
        return _hors_liste("type", schema.TYPES)
    garant = schema.canonique(objet["garant"], schema.GARANTS)
    if garant is None:
        return _hors_liste("garant", schema.GARANTS)
    if garant == schema.GARANT_MACHINE:
        return "garant machine : les propositions viennent au lot 2, aucune n'entre au journal"
    if type_ != "ouverture":
        reserves = [nom for nom in schema.CHAMPS_OUVERTURE if nom in objet]
        if reserves:
            return "champ réservé à la ligne d'ouverture : %s" % ", ".join(reserves)
    jour = _jour(objet["date"])
    if jour is None:
        return "date illisible : AAAA-MM-JJ attendu"
    if jour > aujourdhui:
        return "date dans le futur"
    acteur = schema.canonique(objet["acteur"], schema.ACTEURS)
    if acteur is None:
        return _hors_liste("acteur", schema.ACTEURS, " : un rôle est attendu, jamais un nom")
    canal = schema.canonique(objet["canal"], schema.CANAUX)
    if canal is None:
        return _hors_liste("canal", schema.CANAUX)
    valeurs = {nom: _texte(objet[nom]) for nom in schema.LONGUEURS if isinstance(objet.get(nom), str)}
    for nom, borne in schema.LONGUEURS.items():
        if len(valeurs.get(nom, "")) > borne:
            suite = " : un résumé, pas un message" if nom == "resume" else ""
            return "%s trop long (plus de %d caractères)%s" % (nom, borne, suite)
    if not valeurs["cle"]:
        return "clé vide"
    if not valeurs["resume"]:
        return "résumé vide"
    source = objet["source"].strip()
    if schema.canonique(source, (schema.SOURCE_SAISIE,)):
        source = schema.SOURCE_SAISIE
    elif source not in inventaire:
        return "source absente de l'inventaire des documents (un doc_id de l'inventaire, ou « saisie »)"
    ligne = {
        "cle": valeurs["cle"], "type": type_, "date": jour.isoformat(), "acteur": acteur,
        "canal": canal, "resume": valeurs["resume"], "source_doc_id": source, "garant": garant,
    }
    if type_ == "ouverture":
        famille = schema.canonique(objet.get("famille", ""), schema.FAMILLES)
        if famille is None:
            return _hors_liste("famille", schema.FAMILLES, " ou absente")
        if not valeurs.get("titre"):
            return "titre vide sur la ligne d'ouverture"
        ligne.update(
            famille=famille, titre=valeurs["titre"], nature=valeurs.get("nature", "").lower(),
            lieu=valeurs.get("lieu", ""), urgent="1" if objet.get("urgent") else "0",
        )
    return ligne


def _inventaire(instance: Any) -> set[str]:
    _, lignes = read_csv(instance.register("documents"))
    return {ligne["doc_id"] for ligne in lignes if ligne.get("doc_id")}


def _magasin(instance: Any) -> tuple[dict[str, Mapping[str, str]], set[str], dict[str, str]]:
    suivis = gouvernance_store.lire(instance, table=schema.TABLE_SUIVIS, ordre="suivi_id")
    evenements = gouvernance_store.lire(
        instance, table=schema.TABLE_EVENEMENTS, ordre=schema.ORDRE_EVENEMENTS
    )
    ouvertures = {e["suivi_id"]: e["date"] for e in evenements if e["type"] == "ouverture"}
    return {s["cle_source"]: s for s in suivis}, {e["evenement_id"] for e in evenements}, ouvertures


def _ecart_d_ouverture(ligne: Mapping[str, str], reference: Mapping[str, str]) -> str:
    if schema.plier(ligne["titre"]) != schema.plier(reference["titre"]):
        return "clé déjà ouverte sous un autre titre"
    autres = [nom for nom in _ATTRIBUTS_OUVERTURE if ligne[nom] != reference.get(nom, "")]
    if autres:
        return (
            "ouverture déjà reçue avec d'autres valeurs (%s) : la correction est un geste du lot 2"
            % ", ".join(autres)
        )
    return ""


def lire_fichier(instance: Any, fichier: Path, aujourdhui: date) -> Lecture:
    contenu = fichier.read_bytes()
    lecture = Lecture(empreinte_fichier=hashlib.sha256(contenu).hexdigest())
    try:
        texte = contenu.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportIllisible("le fichier n'est pas en UTF-8 : aucune ligne n'a été lue") from exc
    inventaire = _inventaire(instance)
    par_cle, vues, ouvertures_magasin = _magasin(instance)
    valides: list[dict[str, str]] = []
    for numero, brut in enumerate(texte.split("\n"), start=1):
        brut = brut.removesuffix("\r")
        if not brut.strip():
            continue
        lecture.lues += 1
        try:
            objet = json.loads(brut)
        except json.JSONDecodeError:
            objet = None
        resultat = (
            _valider(objet, aujourdhui, inventaire) if isinstance(objet, dict)
            else "ligne illisible : un objet JSON est attendu"
        )
        if isinstance(resultat, str):
            lecture.refus.append((numero, resultat))
            continue
        resultat["ligne"] = str(numero)
        resultat["evenement_id"] = empreinte(resultat)
        valides.append(resultat)

    ouvertures: dict[str, dict[str, str]] = {}
    for ligne in (l for l in valides if l["type"] == "ouverture"):
        reference = par_cle.get(ligne["cle"]) or ouvertures.get(ligne["cle"])
        if reference is None:
            ouvertures[ligne["cle"]] = ligne
            lecture.nouveaux_suivis.append(ligne)
            lecture.evenements.append(ligne)
            vues.add(ligne["evenement_id"])
            continue
        raison = _ecart_d_ouverture(ligne, reference)
        if not raison and ligne["evenement_id"] not in vues:
            raison = "seconde ouverture d'une clé déjà ouverte"
        if raison:
            lecture.refus.append((int(ligne["ligne"]), raison))
        else:
            lecture.deja_vues += 1

    for ligne in (l for l in valides if l["type"] != "ouverture"):
        if ligne["cle"] in ouvertures:
            debut = ouvertures[ligne["cle"]]["date"]
        elif ligne["cle"] in par_cle:
            debut = ouvertures_magasin.get(par_cle[ligne["cle"]]["suivi_id"], "")
        else:
            lecture.refus.append(
                (int(ligne["ligne"]), "aucune ouverture pour cette clé, ni dans ce fichier ni au magasin")
            )
            continue
        if ligne["date"] < debut:
            lecture.refus.append((int(ligne["ligne"]), "date antérieure à l'ouverture du suivi"))
        elif ligne["evenement_id"] in vues:
            lecture.deja_vues += 1
        else:
            vues.add(ligne["evenement_id"])
            lecture.evenements.append(ligne)
    lecture.refus.sort()
    return lecture
