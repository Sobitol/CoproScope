# -*- coding: utf-8 -*-

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from fastapi import Request

from . import canevas_colonnes_route
from .comptes_gestes_route import register_comptes_gestes_routes
from . import comptes_controle_modele as modele

PARAMETRES_DE_RETOUR = ("cellule_refus", "cellule_ecrite")


def register_comptes_controle_routes(
    app: Any, templates: Any, context: Any, instance: Any, year: int, require_token: Any, shell_model: Any,
    html_response: Any,
) -> None:
    canevas_colonnes_route.declarer(modele.ECRAN, tuple(c["k"] for c in modele.COLONNES))
    register_comptes_gestes_routes(app, instance, require_token)

    @app.get("/comptes", response_class=html_response)
    def comptes_page(request: Request):
        from .refus_des_regles import exiger_les_regles

        require_token(request)
        exiger_les_regles(instance)
        params = dict(request.query_params)
        ancien = modele.bloc_d_un_ancien_lien(params)
        if ancien:
            params["bloc"] = ancien
        retour = "/comptes?" + urlencode({k: v for k, v in params.items() if k not in PARAMETRES_DE_RETOUR})
        comptes = modele.construire(instance, year, params, retour)
        return templates.TemplateResponse(
            request=request,
            name="comptes_ctl1.html",
            context=context(
                request,
                "accounting",
                model=shell_model(instance, year),
                comptes=comptes,
                exercice_page=comptes["exercice"],
                exercices_choix=comptes["exercices_choix"],
                gardees=canevas_colonnes_route.etat_pour_la_page(instance, modele.ECRAN),
                retour=retour,
                refus=str(params.get("cellule_refus") or ""),
            ),
        )
