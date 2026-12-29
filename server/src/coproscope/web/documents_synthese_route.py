# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any, Callable

from fastapi import Request as FastAPIRequest
from fastapi.responses import HTMLResponse

from .refus_des_regles import exiger_les_regles


def register_documents_synthese_route(app: Any, templates: Any, context: Callable[..., dict[str, object]], *,
                                      dashboard_model: Callable[[], dict[str, object]], instance: Any) -> None:
    @app.get("/documents/synthese", response_class=HTMLResponse)
    def documents_synthese(request: FastAPIRequest):
        exiger_les_regles(instance)
        return templates.TemplateResponse(
            request=request,
            name="documents_synthese.html",
            context=context(request, "documents", model=dashboard_model()),
        )
