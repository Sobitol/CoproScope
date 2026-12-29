# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any, Callable

from fastapi import Request as FastAPIRequest
from fastapi.responses import RedirectResponse


def register_documents_tri_routes(app: Any, require_token: Callable[[Any], None],
                                  url_with_token: Callable[[Any, str], str]) -> None:
    from urllib.parse import urlencode

    from . import documents_explorateur as explorateur
    from .tri_des_tableaux import garder_tri, lire_tri, tri_suivant

    @app.post("/documents/tri")
    async def documents_tri(request: FastAPIRequest):
        require_token(request)
        formulaire = await request.form()
        colonne = str(formulaire.get("colonne") or "")
        parametres = {}
        instance = getattr(app.state, "instance", None)
        if instance is not None and colonne in explorateur.COLONNES_TRIEES:
            courant = lire_tri(instance, explorateur.ECRAN, explorateur.COLONNES_TRIEES, explorateur.TRI_PAR_DEFAUT)
            if not garder_tri(instance, explorateur.ECRAN, tri_suivant(courant, colonne)):
                parametres["tri"] = "non_garde"
        q = str(formulaire.get("q") or "")
        if q:
            parametres["q"] = q
        retour = explorateur.adresse(str(formulaire.get("famille") or ""), str(formulaire.get("exercice") or ""))
        if parametres:
            retour += ("&" if "?" in retour else "?") + urlencode(parametres)
        return RedirectResponse(url_with_token(request, retour), status_code=303)
