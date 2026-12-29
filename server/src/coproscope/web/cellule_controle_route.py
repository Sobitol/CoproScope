# -*- coding: utf-8 -*-

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse

from ..modules import _actes_vocabulaire as vocabulaire
from ..modules._controle_notes import NoteRefusee
from ..modules._controle_verdicts import VerdictRefuse
from . import _cellule_controle as cellule_commune
from . import _gouvernance_tableau as gouvernance
from . import comptes_controle_modele as comptes
from ._chemin_local import chemin_local

NIVEAUX_DE_LA_PAGE = (vocabulaire.NIVEAU_CASE, vocabulaire.NIVEAU_OPERATION, vocabulaire.NIVEAU_CONTROLE, vocabulaire.NIVEAU_ACTE)

TEXTE_MACHINE_MAX = 2000
GESTES = ("valider", "modifier", "annuler", "conclure")
LONGUEUR_MAX = {"niveau": 20, "sujet_id": 120, "controle": 40, "version_regle": 60, "empreinte": 64, "exercice": 12, "statut": 40}
GESTES_SUR_UNE_CASE = ("valider", "modifier", "annuler")


def _verifier_les_champs(instance: Any, geste: str, niveau: str, sujet_id: str, controle: str, machine: str, champs: dict[str, str]) -> None:
    for nom, valeur in champs.items():
        if len(valeur) > LONGUEUR_MAX[nom]:
            raise VerdictRefuse(f"Champ « {nom} » de {len(valeur)} caractères, maximum {LONGUEUR_MAX[nom]} : refusé, jamais tronqué.")
    if not sujet_id:
        return
    if niveau not in NIVEAUX_DE_LA_PAGE:
        raise VerdictRefuse(f"Niveau {niveau!r} inconnu pour cette page. Niveaux : {', '.join(NIVEAUX_DE_LA_PAGE)}.")
    connu = gouvernance.sujet_connu(instance, sujet_id) if niveau == vocabulaire.NIVEAU_ACTE else comptes.sujet_connu(instance, niveau, sujet_id)
    if not connu:
        raise VerdictRefuse(f"Sujet {sujet_id!r} inconnu : aucune ligne n'est écrite sur ce qui n'existe pas.")
    if geste not in GESTES_SUR_UNE_CASE:
        return
    if niveau == vocabulaire.NIVEAU_ACTE:
        attendu = gouvernance.texte_de_la_machine(instance, sujet_id, controle)
    else:
        attendu = comptes.texte_de_la_machine(instance, sujet_id, controle) if niveau == vocabulaire.NIVEAU_CASE else None
    if attendu is None:
        raise VerdictRefuse(f"Case {controle!r} inconnue : rien n'est écrit.")
    if attendu.strip() != machine.strip():
        raise VerdictRefuse("Le texte de CoproScope a changé depuis l'affichage de la page : rien n'a été écrit, la page est rechargée.")


def register_cellule_controle_routes(app: Any, instance: Any, require_token: Any) -> None:
    @app.post("/controle/cellule")
    async def geste_de_cellule(request: Request):
        require_token(request)
        form = await request.form()
        retour = chemin_local(form.get("retour"), "/")
        geste = str(form.get("geste") or "")
        niveau = str(form.get("niveau") or vocabulaire.NIVEAU_CASE)
        sujet_id = str(form.get("sujet_id") or "")
        controle = str(form.get("controle") or "")
        machine = str(form.get("texte_machine") or "")
        version_regle = str(form.get("version_regle") or "")
        params: dict[str, str] = {}
        try:
            if geste not in GESTES:
                raise VerdictRefuse(f"Geste {geste!r} inconnu. Gestes : {', '.join(GESTES)}.")
            if len(machine) > TEXTE_MACHINE_MAX:
                raise VerdictRefuse(f"Texte de CoproScope de {len(machine)} caractères : refusé, jamais tronqué.")
            _verifier_les_champs(instance, geste, niveau, sujet_id, controle, machine, {
                "niveau": niveau, "sujet_id": sujet_id, "controle": controle, "version_regle": version_regle,
                "empreinte": str(form.get("empreinte") or ""), "exercice": str(form.get("exercice") or ""),
                "statut": str(form.get("statut") or ""),
            })
            if geste == "valider":
                cellule_commune.valider(instance, niveau, sujet_id, controle, machine, version_regle=version_regle)
            elif geste == "modifier":
                cellule_commune.modifier(instance, niveau, sujet_id, controle, machine, str(form.get("texte") or ""))
            elif geste == "conclure":
                cellule_commune.conclure(
                    instance, niveau, sujet_id, str(form.get("statut") or ""), texte=str(form.get("texte") or ""),
                    empreinte=str(form.get("empreinte") or ""), exercice=str(form.get("exercice") or ""),
                )
            else:
                cellule_commune.annuler(instance, niveau, sujet_id, controle, machine)
        except (VerdictRefuse, NoteRefusee) as refus:
            params["cellule_refus"] = str(refus)
        else:
            params["cellule_ecrite"] = sujet_id
        separateur = "&" if "?" in retour else "?"
        return RedirectResponse(retour + separateur + urlencode(params), status_code=303)
