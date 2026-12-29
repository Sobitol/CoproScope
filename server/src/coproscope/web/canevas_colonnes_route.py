# -*- coding: utf-8 -*-

from __future__ import annotations

import json
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

from . import disposition_store

COLONNES_DES_ECRANS: dict[str, tuple[str, ...]] = {}
ADRESSE = "/canevas/colonnes"
ADRESSE_RETABLIR = "/canevas/colonnes/retablir"


def declarer(ecran: str, colonnes: tuple[str, ...]) -> None:
    if COLONNES_DES_ECRANS.setdefault(ecran, tuple(colonnes)) != tuple(colonnes):
        raise ValueError(f"écran {ecran!r} : colonnes déclarées deux fois et différemment")


def etat_pour_la_page(instance: Any, ecran: str) -> dict[str, Any]:
    gardees = disposition_store.lire_colonnes(instance, ecran, COLONNES_DES_ECRANS[ecran])
    return {"ordre": list(gardees.ordre), "masquees": sorted(gardees.masquees), "largeurs": dict(gardees.largeurs),
            "sous_titres": dict(gardees.sous_titres)}


def _liste(brut: Any) -> list[str]:
    return [c for c in str(brut or "").split(",") if c]


def register_canevas_colonnes_routes(app: Any, instance: Any, require_token: Any) -> None:
    @app.post(ADRESSE)
    async def garder_les_colonnes(request: Request):
        require_token(request)
        form = await request.form()
        ecran = str(form.get("ecran") or "")
        if ecran not in COLONNES_DES_ECRANS:
            return JSONResponse({"refus": "cet écran ne garde pas son affichage"}, status_code=404)
        try:
            largeurs = json.loads(str(form.get("largeurs") or "{}"))
            sous_titres = json.loads(str(form.get("sous_titres") or "{}"))
            gardees = disposition_store.garder_colonnes(
                instance, ecran, COLONNES_DES_ECRANS[ecran], _liste(form.get("ordre")),
                masquees=_liste(form.get("masquees")), largeurs=largeurs, sous_titres=sous_titres,
            )
        except (disposition_store.ColonnesRefusees, ValueError) as refus:
            return JSONResponse({"refus": str(refus)}, status_code=422)
        except disposition_store.DispositionNonGardee as refus:
            return JSONResponse({"refus": str(refus)}, status_code=409)
        return JSONResponse({"gardees": {"ordre": list(gardees.ordre), "masquees": sorted(gardees.masquees),
                                          "largeurs": gardees.largeurs}})

    @app.post(ADRESSE_RETABLIR)
    async def retablir_les_colonnes(request: Request):
        require_token(request)
        form = await request.form()
        ecran = str(form.get("ecran") or "")
        if ecran not in COLONNES_DES_ECRANS:
            return JSONResponse({"refus": "cet écran ne garde pas son affichage"}, status_code=404)
        try:
            disposition_store.retablir(instance, ecran, colonnes=True)
        except disposition_store.DispositionNonGardee as refus:
            return JSONResponse({"refus": str(refus)}, status_code=409)
        return JSONResponse({"gardees": etat_pour_la_page(instance, ecran)})
