# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any, Callable

from fastapi import Request as FastAPIRequest

from . import disposition_store
from .accueil_modele import ECRAN, ESPACES, construire_accueil
from .disposition_store import AVANCEE, INTERFACES, SIMPLIFIEE, DispositionNonGardee, OrdreRefuse
from .refus_des_regles import exiger_les_regles

GABARITS = {AVANCEE: "overview.html", SIMPLIFIEE: "overview_simplifiee.html"}


def le_jour() -> date:
    return date.today()


def register_accueil_routes(app: Any, templates: Any, context: Callable[..., dict[str, object]], instance: Any,
                            year: int, *, dashboard_model: Callable[[], dict[str, object]],
                            url_with_token: Callable[[Any, str], str], require_token: Callable[[Any], None]) -> None:
    from fastapi import HTTPException
    from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

    @app.get("/", response_class=HTMLResponse)
    def overview(request: FastAPIRequest, interface: str = ""):
        exiger_les_regles(instance)
        disposition = disposition_store.lire(instance, ECRAN, ESPACES)
        if not disposition.gardee and interface in INTERFACES:
            disposition = replace(disposition, interface=interface)
        accueil = construire_accueil(instance, year, dashboard_model(), disposition, le_jour())
        return templates.TemplateResponse(
            request=request,
            name=GABARITS[disposition.interface],
            context=context(request, "overview", accueil=accueil),
        )

    @app.post("/accueil/interface")
    async def choisir_interface(request: FastAPIRequest):
        require_token(request)
        valeur = str((await request.form()).get("interface") or "")
        if valeur not in INTERFACES:
            raise HTTPException(status_code=422, detail="Cette interface n'existe pas : choisissez l'une de celles que la page propose.")
        try:
            disposition_store.choisir_interface(instance, ECRAN, valeur)
            cible = "/"
        except DispositionNonGardee:
            cible = "/?interface=" + valeur
        return RedirectResponse(url_with_token(request, cible), status_code=303)

    @app.post("/accueil/disposition")
    async def ranger(request: FastAPIRequest):
        require_token(request)
        try:
            corps = await request.json()
        except ValueError:
            return JSONResponse({"ok": False, "message": "La demande ne se lit pas."}, status_code=400)
        ordre = corps.get("ordre") if isinstance(corps, dict) else None
        try:
            garde = disposition_store.ranger(instance, ECRAN, ordre, ESPACES)
        except OrdreRefuse:
            return JSONResponse({"ok": False, "message": "Cet ordre ne range pas exactement les espaces de la page."},
                                status_code=422)
        except DispositionNonGardee as refus:
            return JSONResponse({"ok": False, "message": str(refus)}, status_code=409)
        return JSONResponse({"ok": True, "ordre": list(garde), "message": "Disposition enregistrée."})

    @app.post("/accueil/disposition/retablir")
    def retablir(request: FastAPIRequest):
        require_token(request)
        try:
            disposition_store.retablir(instance, ECRAN)
        except DispositionNonGardee:
            pass
        return RedirectResponse(url_with_token(request, "/"), status_code=303)
