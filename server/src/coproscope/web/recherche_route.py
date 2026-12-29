# -*- coding: utf-8 -*-
from __future__ import annotations

import json
from typing import Any, Callable

from fastapi import Request as FastAPIRequest
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

CORPS_MAXIMAL = 4096
EN_TETES = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def _refus(message: str, statut: int) -> JSONResponse:
    return JSONResponse({"erreur": message}, status_code=statut, headers=EN_TETES)


async def _corps_borne(requete: Any) -> bytes | None:
    recus: list[bytes] = []
    total = 0
    async for morceau in requete.stream():
        total += len(morceau)
        if total > CORPS_MAXIMAL:
            return None
        recus.append(morceau)
    return b"".join(recus)


def _lire_le_corps(corps: object) -> tuple[str, str, dict[str, str], bool, bool] | None:
    if not isinstance(corps, dict):
        return None
    vue, texte, filtres, frappe = corps.get("vue"), corps.get("q", ""), corps.get("filtres", {}), corps.get("frappe", False)
    en_clair = corps.get("en_clair", False)
    if not isinstance(vue, str) or not isinstance(texte, str) or not isinstance(frappe, bool) or not isinstance(en_clair, bool):
        return None
    if not isinstance(filtres, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in filtres.items()):
        return None
    return vue, texte, dict(filtres), frappe, en_clair


def _lire_le_catalogue(corps: object) -> tuple[str, str, str, bool, dict[str, str]] | None:
    from ..recherche.catalogue import CATALOGUES, COMMANDES, CHOIX

    if not isinstance(corps, dict) or "catalogue" not in corps:
        return None
    vue, nom, tape, valide = corps.get("vue"), corps.get("catalogue"), corps.get("tape", ""), corps.get("valide", False)
    if not (isinstance(vue, str) and nom in CATALOGUES and isinstance(tape, str) and isinstance(valide, bool)):
        return None
    options: dict[str, str] = {}
    for option, propre_a in (("endroit", COMMANDES), ("liste", CHOIX)):
        if option in corps:
            if nom != propre_a or not isinstance(corps[option], str):
                return None
            options[option] = corps[option]
    return vue, nom, tape, valide, options


def register_recherche_routes(app: Any, require_token: Callable[[Any], None]) -> None:
    from ..recherche import catalogue, moteur
    from ..recherche.lecteur import lecteur_du_serveur
    from ..recherche.vues import VueInconnue

    async def _repondre_au_catalogue(instance: Any, lecteur: Any, lu: tuple[str, str, str, bool, dict[str, str]] | None):
        if lu is None:
            return _refus("La demande ne se lit pas.", 400)
        vue, nom, tape, valide, options = lu
        try:
            rendu = await run_in_threadpool(catalogue.repondre, instance, lecteur, vue, nom, tape, valide=valide, **options)
        except VueInconnue:
            return _refus("Cette vue n'existe pas.", 404)
        except (catalogue.EndroitInconnu, catalogue.ListeInconnue):
            return _refus("La demande ne se lit pas.", 400)
        return JSONResponse(rendu, headers=EN_TETES)

    @app.post("/recherche")
    async def recherche(request: FastAPIRequest):
        require_token(request)
        instance = getattr(app.state, "instance", None)
        if instance is None:
            return _refus("Aucune instance n'est ouverte.", 503)
        annonce = request.headers.get("content-length", "")
        if annonce.isdigit() and int(annonce) > CORPS_MAXIMAL:
            return _refus("La demande est trop longue.", 413)
        brut = await _corps_borne(request)
        if brut is None:
            return _refus("La demande est trop longue.", 413)
        try:
            corps = json.loads(brut)
        except (ValueError, RecursionError):
            corps = None
        if isinstance(corps, dict) and "catalogue" in corps:
            return await _repondre_au_catalogue(instance, lecteur_du_serveur(request), _lire_le_catalogue(corps))
        lu = _lire_le_corps(corps)
        if lu is None:
            return _refus("La demande ne se lit pas.", 400)
        vue, texte, filtres, frappe, en_clair = lu
        try:
            reponse = await run_in_threadpool(
                moteur.chercher, instance, lecteur_du_serveur(request), vue, texte, filtres, en_cours_de_frappe=frappe,
                en_clair=en_clair,
            )
        except VueInconnue:
            return _refus("Cette vue n'existe pas.", 404)
        return JSONResponse(reponse.en_json(), headers=EN_TETES)
