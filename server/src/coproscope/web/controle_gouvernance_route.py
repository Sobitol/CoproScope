from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from fastapi import Request

from . import _gouvernance_pieces as pieces
from . import _gouvernance_tableau as tableau
from . import _gouvernance_tableau_liens as liens_lus
from . import canevas_colonnes_route
from ._gouvernance_gestes_route import register_gestes_des_pieces

PARAMETRES_DE_RETOUR = ("cellule_refus", "cellule_ecrite", *pieces.gestes.PARAMETRES)
ANCIENNES_VUES = {"synthese": tableau.VUE_TABLEAU}


def register_controle_gouvernance_routes(
    app: Any,
    templates: Any,
    context: Any,
    instance: Any,
    year: int,
    require_token: Any,
    shell_model: Any,
    html_response: Any,
) -> None:
    canevas_colonnes_route.declarer(tableau.ECRAN, tableau.cles())
    register_gestes_des_pieces(app, instance, require_token)

    @app.get("/controle-gouvernance", response_class=html_response)
    def controle_gouvernance_page(request: Request):
        from .controle_gouvernance_view import build_controle_gouvernance_view
        from .refus_des_regles import exiger_les_regles

        require_token(request)
        exiger_les_regles(instance)
        params = dict(request.query_params)
        vue = ANCIENNES_VUES.get(params.get("vue", ""), params.get("vue", ""))
        if vue not in (tableau.VUE_PIECES, tableau.VUE_TABLEAU):
            vue = tableau.VUE_TABLEAU
        retour = "/controle-gouvernance?" + urlencode(
            {k: v for k, v in {**params, "vue": vue}.items() if k not in PARAMETRES_DE_RETOUR and k != "token"})
        controle = build_controle_gouvernance_view(instance, year, params, token=str(params.get("token") or ""))
        return templates.TemplateResponse(
            request=request,
            name="controle_gouvernance.html",
            context=context(
                request,
                "controle_gouvernance",
                model=shell_model(instance, year),
                controle=controle,
                vue=vue,
                tableau=tableau.construire(instance, controle) if vue == tableau.VUE_TABLEAU else None,
                pieces=pieces.construire(instance, params) if vue == tableau.VUE_PIECES else None,
                mots_pieces=pieces.PHRASES,
                aide=tableau.aide(),
                demande=liens_lus.demande_au_syndic(instance),
                mots=tableau.PHRASES,
                gardees=canevas_colonnes_route.etat_pour_la_page(instance, tableau.ECRAN),
                retour=retour,
                refus=str(params.get("cellule_refus") or ""),
                ligne_visee=str(params.get("ligne") or ""),
            ),
        )
