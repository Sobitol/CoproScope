# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any

from fastapi import Request


def register_lecteur_page(
    app: Any,
    templates: Any,
    context: Any,
    instance: Any,
    year: int,
    require_token: Any,
    shell_model: Any,
    html_response: Any,
) -> None:
    @app.get("/lecteur", response_class=html_response)
    def lecteur_de_pieces(request: Request):
        from .lecteur_view import construire

        require_token(request)
        fragment = request.query_params.get("fragment") == "1"
        reponse = templates.TemplateResponse(
            request=request,
            name="_lecteur.html" if fragment else "lecteur.html",
            context=context(
                request,
                "lecteur",
                model=shell_model(instance, year),
                lecteur=construire(instance, dict(request.query_params)),
                copropriete=instance.display_name,
            ),
        )
        reponse.headers["Cache-Control"] = "no-store"
        return reponse


__all__ = ["register_lecteur_page"]
