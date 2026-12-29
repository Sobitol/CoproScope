# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse

from ..modules.dossiers_de_decision import gestes
from ..modules.dossiers_de_decision.magasin import ChoixRefuse, reperes, retiree_du_dossier
from ._chemin_local import chemin_local
from ._gouvernance_pieces_gestes import GESTES as MOTS

CHAMPS_ENVOYES = ("dossier", "attendue", "doc", "raison")


def _refus_a_dire(refus: Exception, form: Any) -> str:
    message = str(refus.args[0] if refus.args else refus)
    envoyees = [str(form.get(c) or "").strip() for c in CHAMPS_ENVOYES]
    return MOTS["refus_generique"] if any(v and v in message for v in envoyees) else message


def appliquer(instance: Any, form: Any) -> str:
    geste = str(form.get("geste") or "")
    dossier, attendue, doc = (str(form.get(c) or "").strip() for c in ("dossier", "attendue", "doc"))
    raison = str(form.get("raison") or "")
    annonce = (str(form.get("choix_id") or ""), str(form.get("retrait_id") or ""))
    if geste == "garder":
        gestes.retenir(instance, dossier, attendue, doc, raison=raison)
    elif geste == "bonne":
        gestes.confirmer(instance, dossier, attendue)
    elif geste == "defaire":
        gestes.defaire(instance, dossier, attendue, si_dernier=annonce)
    elif geste == "defaire_remise":
        gestes.defaire(instance, dossier, attendue, retirer_a_nouveau=doc, si_dernier=annonce)
    elif geste == "remettre":
        gestes.remettre(instance, dossier, attendue, doc, si_dernier=annonce)
    elif geste == "changer":
        remise = retiree_du_dossier(instance, doc, dossier)
        gestes.changer(instance, dossier, attendue, doc)
        if remise:
            return "changer_remise"
    elif geste == "retirer":
        gestes.retirer(instance, dossier, attendue, doc)
    elif geste == "corbeille":
        gestes.mettre_a_la_corbeille(instance, doc)
    else:
        raise ChoixRefuse("Ce geste n'existe pas.")
    return geste


def register_gestes_des_pieces(app: Any, instance: Any, require_token: Any) -> None:
    @app.post("/controle-gouvernance/piece")
    async def geste_d_une_piece(request: Request):
        require_token(request)
        form = await request.form()
        retour = chemin_local(form.get("retour"), "/controle-gouvernance")
        params: dict[str, str] = {}
        try:
            fait = appliquer(instance, form)
        except (ChoixRefuse, KeyError) as refus:
            params["geste_refus"] = _refus_a_dire(refus, form)
        else:
            if fait not in ("defaire", "defaire_remise", "remettre"):
                dossier, attendue = (str(form.get(c) or "").strip() for c in ("dossier", "attendue"))
                choix_id, retrait_id = reperes(instance, dossier, attendue)
                params.update(geste_fait=fait, geste_dossier=str(form.get("dossier") or ""), geste_attendue=str(form.get("attendue") or ""),
                              geste_doc=str(form.get("doc") or ""), geste_choix=choix_id, geste_retrait=retrait_id)
        return RedirectResponse(retour + ("&" if "?" in retour else "?") + urlencode(params), status_code=303)
