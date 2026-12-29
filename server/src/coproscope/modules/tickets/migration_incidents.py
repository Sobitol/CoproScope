# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from datetime import date
from typing import Any

from ...vault import gouvernance_store
from .. import incidentops
from . import schema
from .contenu import jour
from .migration import MIGREE, NON_REPRISE, REFUSEE, Contexte, Forme, identifiant_de_trace

DETECTION = "Signalement detecte dans"
_PARTIELLE = re.compile(r"\d{4}-\d{2}")


def tronquer(texte: str, n: int) -> tuple[str, bool]:
    texte = " ".join((texte or "").split())
    if len(texte) <= n:
        return texte, False
    coupe = texte[: n - 1].rsplit(" ", 1)[0] or texte[: n - 1]
    return coupe + "…", True


def date_du_registre(valeur: str, aujourdhui: date) -> tuple[str, str]:
    texte = (valeur or "").strip()[:10]
    lu = jour(texte)
    if lu is not None:
        return (texte, "") if lu <= aujourdhui else ("", "futur")
    return "", "partielle" if _PARTIELLE.fullmatch(texte[:7]) and len(texte) >= 7 else "inconnue"


def ouvrir(contexte: Contexte, objet: str, type_ticket: str, date_lue: str, ancien: str) -> str:
    objet_court, coupe = tronquer(objet, 120)
    ticket_id, _, _ = contexte.ecrivain.ouvrir_ticket(
        objet_court, type_ticket, provenance="migration", date_fait=date_lue,
        ancien_numero=ancien if ancien and len(ancien) <= 80 else "", source="registre",
        import_id=contexte.import_id,
    )
    if coupe:
        contexte.ligne("note", {"texte": tronquer(objet, 280)[0]}, ticket_id)
        contexte.remarquer("objet coupé à 120 caractères, le texte suit en note")
    contexte.objet_id = ticket_id
    return ticket_id


def citer_documents(contexte: Contexte, ticket_id: str, *valeurs: str) -> None:
    for valeur in valeurs:
        for morceau in re.split(r"[;,|\s]+", valeur or ""):
            if not morceau:
                continue
            if contexte.doc(morceau):
                contexte.ecrivain.lien(("ticket", ticket_id), "cite", ("document", morceau), provenance="migration")
            else:
                contexte.remarquer("référence hors inventaire non reprise")


def _statut(brut: str) -> str | None:
    cle = re.sub(r"[^A-Z0-9]+", "_", (brut or "").strip().upper()).strip("_")
    if not cle:
        return None
    return incidentops.STATUS_ALIASES.get(cle) or (cle if cle in incidentops.ALL_STATUSES else None)


_MARQUE = "\x00prestataire\x00"


def _gabarits_de_prochaine_action() -> list[re.Pattern[str]]:
    gabarits = []
    for statut in sorted(incidentops.ALL_STATUSES):
        texte = " ".join(incidentops._default_next_action({"status": statut, "syndic_or_provider": _MARQUE}).split())
        if texte:
            gabarits.append(re.compile(".+".join(re.escape(morceau) for morceau in texte.split(_MARQUE))))
    return gabarits


def _image(ligne: dict[str, str], champ: str) -> list[Any]:
    if champ == "priority":
        return [incidentops._default_priority(ligne)]
    if champ == "expected_closure_proof":
        return [incidentops._default_expected_proof(ligne)]
    if champ == "next_action":
        return _gabarits_de_prochaine_action()
    if champ == "action_due_date":
        return [d for d in (incidentops._default_due_date(ligne, n) for n in (7, 14)) if d]
    return []


def _dans_l_image(valeur: str, image: Any) -> bool:
    return any(m.fullmatch(valeur) if isinstance(m, re.Pattern) else m == valeur for m in image)


def humaines(contexte: Contexte, ligne: dict[str, str], champs: tuple[str, ...], image: Any) -> dict[str, str]:
    gardees: dict[str, str] = {}
    for champ in champs:
        valeur = " ".join((ligne.get(champ) or "").split())
        if not valeur:
            continue
        if _dans_l_image(valeur, image(ligne, champ)):
            contexte.compte.presumees_machine += 1
        else:
            gardees[champ] = valeur
    return gardees


def migrer_incident(contexte: Contexte, ligne: dict[str, str], numero: int) -> tuple[str, str]:
    description = ligne.get("description", "")
    if description.startswith(DETECTION):
        return NON_REPRISE, ""
    statut = _statut(ligne.get("status", ""))
    if statut is None:
        return REFUSEE, "status : statut hors de la table déclarée"
    if not description.strip():
        return REFUSEE, "description : vide"
    date_lue, remarque = date_du_registre(ligne.get("date_signalement", ""), contexte.ecrivain.aujourdhui)
    if remarque == "futur":
        return REFUSEE, "date_signalement : date dans le futur"
    ticket = ouvrir(contexte, description, "incident", date_lue, ligne.get("incident_id", ""))
    if ligne.get("lieu", "").strip():
        contexte.ligne("concerne", {"parties_communes": [tronquer(ligne["lieu"], 80)[0]]}, ticket, date_lue)
    gardees = humaines(contexte, ligne, ("next_action", "action_due_date", "expected_closure_proof", "priority"), _image)
    if "next_action" in gardees:
        echeance = gardees.get("action_due_date", "")
        contexte.ligne("prochaine_action", {"texte": tronquer(gardees["next_action"], 280)[0],
                                            "date": echeance if jour(echeance) else ""}, ticket)
    if ligne.get("notes", "").strip():
        contexte.ligne("note", {"texte": tronquer(ligne["notes"], 280)[0]}, ticket)
    citer_documents(contexte, ticket, ligne.get("closure_proof_ref", ""), ligne.get("doc_ids", ""),
                    ligne.get("piece_ref", ""), ligne.get("contract_or_insurance_ref", ""))
    if ligne.get("syndic_or_provider", "").strip():
        contexte.remarquer("nom d'un prestataire non repris")
    valeurs = {cle: tronquer(v, 280)[0] for cle, v in gardees.items() if cle in ("expected_closure_proof", "priority")}
    if remarque:
        valeurs["date_du_registre"] = remarque
    contexte.ligne("etat_lu_au_registre", {"registre": "incidents", "statut_lu": statut, "valeurs": valeurs}, ticket)
    if statut in incidentops.CLOSED_STATUSES:
        contexte.cloturer(ticket)
    return MIGREE, ""


FORME = Forme(
    nom="incidents",
    colonnes=tuple(incidentops.INCIDENT_FIELDS),
    identifiant=lambda ligne: ligne.get("incident_id") or incidentops._stable_incident_id(ligne),
    migrer=migrer_incident,
    libres=("description", "lieu", "notes", "next_action", "expected_closure_proof", "priority"),
    colonne_identifiant="incident_id",
    ecrivains=(incidentops.write_incident_register,),
)


def sans_ticket(instance: Any, lignes: list[dict[str, str]]) -> list[dict[str, str]]:
    try:
        gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return list(lignes)
    reprises = {trace["identifiant_source"]
                for trace in gouvernance_store.lire(instance, table=schema.TABLE_IMPORT_TRACE, ordre="rowid")
                if trace["registre"] == FORME.nom and trace["objet_kind"] in ("ticket", "ligne")}
    return [ligne for ligne in lignes if identifiant_de_trace(FORME.identifiant(ligne)) not in reprises]
