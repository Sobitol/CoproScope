# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from typing import Any

from ..modules import incidentops
from ..modules.tickets import migration_incidents
from . import accueil_tickets, incidentops_view
from .etat_des_ecrans import ILLISIBLE, INCONNU, PRESENTE

ANCIENNE_PAGE = "/incidents"
MOIS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
NON_REPRIS = "pas encore repris"
EN_TETES = {"niveau": "Niveau", "lieu": "Concerne", "signale": "Objet", "date": "Date", "statut": "Statut"}
HORS_TABLEAU =("Les contrats et les diagnostics n'y entrent pas encore : CoproScope ne lit ni leurs échéances ni "
                "leurs avenants.")


def date_courte(valeur: str) -> str:
    texte = " ".join(str(valeur or "").split())
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", texte)
    if m and 1 <= int(m.group(2)) <= 12:
        return "%d %s %s" % (int(m.group(3)), MOIS[int(m.group(2)) - 1], m.group(1))
    return texte or INCONNU


def mots(table: dict[str, str], code: str) -> str:
    if not code:
        return INCONNU
    return table.get(code) or NON_REPRIS


def statut_lu(brute: dict[str, str]) -> tuple[str, str]:
    brut = " ".join(str(brute.get("status") or "").split())
    if not brut:
        return "", INCONNU
    code = incidentops.normalize_status(brut)
    if not code:
        return "", NON_REPRIS
    return code, mots(incidentops_view.STATUS_LABELS, code)


def _ligne(lue: dict[str, Any]) -> dict[str, Any]:
    objet = lue["objet"]
    return {
        "niveau": lue["niveau"] or INCONNU,
        "intensite": lue["intensite"],
        "lieu": lue["concerne"][:60] or INCONNU,
        "signale": (objet[:89] + "…") if len(objet) > 90 else (objet or INCONNU),
        "objet": objet,
        "numero": lue["numero"],
        "href": lue["href"],
        "date": date_courte(lue["date"]),
        "statut": lue["statut"] or INCONNU,
    }


def _ancien_registre(instance: Any) -> str:
    source = incidentops_view.lire_source(instance)
    if source.etat == ILLISIBLE:
        return "Registre des incidents illisible : ce que porte l'ancienne page n'est pas compté."
    if source.etat != PRESENTE:
        return ""
    ouvertes = [brute for brute in source.lignes if statut_lu(brute)[0] not in incidentops.CLOSED_STATUSES]
    reste = migration_incidents.sans_ticket(instance, ouvertes)
    trouves = sum(1 for brute in reste if incidentops_view.est_detection(brute))
    saisis = len(reste) - trouves
    phrases = []
    if saisis:
        phrases.append("%d incident%s ouvert%s de l'ancien registre %s par aucun ticket."
                       % ((saisis, "s", "s", "ne sont repris") if saisis > 1 else (saisis, "", "", "n'est repris")))
    if trouves:
        s = "s" if trouves > 1 else ""
        phrases.append("%d signalement%s trouvé%s par CoproScope dans les documents reste%s à confirmer."
                       % (trouves, s, s, "nt" if trouves > 1 else ""))
    return " ".join(phrases)


def espace_alertes(instance: Any, tickets: dict[str, Any]) -> dict[str, Any]:
    base = {"cle": "alertes", "titre": "Alertes et risques", "icone": "⚠️", "large": True, "href": "", "lien": "Voir tout",
            "notes": [HORS_TABLEAU], "en_tetes": EN_TETES, "etat": tickets["etat"], "lignes": [], "n": None,
            "urgentes": 0, "sans_niveau": 0}
    note = "" if tickets["etat"] == accueil_tickets.ILLISIBLE else _ancien_registre(instance)
    if note:
        base["ancien"] = {"texte": note, "href": ANCIENNE_PAGE, "lien": "Ancienne page des incidents"}
    if tickets["etat"] in (accueil_tickets.ABSENT, accueil_tickets.ILLISIBLE):
        return {**base, "manque": tickets["raison"]}
    if tickets["etat"] == accueil_tickets.VIDE:
        return {**base, "vide": tickets["raison"]}
    lu = tickets[accueil_tickets.INCIDENTS]
    lignes = [_ligne(ligne) for ligne in lu["lignes"]]
    espace = {**base, "href": lu["href"], "lignes": lignes, "n": lu["compte"], "urgentes": lu["urgentes"],
              "sans_niveau": lu["sans_niveau"]}
    if not lu["compte"]:
        espace["vide"] = "Aucun ticket d'incident n'est ouvert."
    notes = []
    if lu["autres"]:
        notes.append("Et %d autre%s sur la page des tickets." % (lu["autres"], "s" if lu["autres"] > 1 else ""))
    if any(INCONNU in (ligne["niveau"], ligne["lieu"], ligne["date"], ligne["statut"]) for ligne in lignes):
        notes.append("— : non renseigné.")
    espace["notes"] = notes + [HORS_TABLEAU]
    return espace


def tuile_alertes(espace: dict[str, Any]) -> dict[str, Any]:
    tuile = {"cle": "alertes", "libelle": "Alertes et risques", "icone": "⚠️", "ton": "gris",
             "href": "#espace-alertes", "valeur": None, "detail": ""}
    n, urgentes, sans = espace["n"], espace["urgentes"], espace["sans_niveau"]
    if n is None:
        return {**tuile, "detail": accueil_tickets.DETAIL_SANS_COMPTE[espace["etat"]]}
    if urgentes:
        detail = "dont %d urgente%s" % (urgentes, "s" if urgentes > 1 else "")
    elif sans:
        detail = "%d sans niveau" % sans
    else:
        detail = "aucune urgente" if n else "aucun ticket d'incident ouvert"
    return {**tuile, "ton": "rouge" if n else "gris", "valeur": str(n), "detail": detail}
