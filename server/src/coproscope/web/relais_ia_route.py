# -*- coding: utf-8 -*-
from __future__ import annotations

import json
from typing import Any, Callable

from fastapi import Request as FastAPIRequest
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

CORPS_MAXIMAL = 6 * 40_000 + 4096
EN_TETES = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"}


def _json(donnees: object, statut: int = 200) -> JSONResponse:
    return JSONResponse(donnees, status_code=statut, headers=EN_TETES)


def _refus(code: str) -> JSONResponse:
    from ..ia_scope.relais import refus

    return _json({"erreur": code, "phrase": refus.phrase(code)}, refus.statut(code))


async def _corps_borne(requete: Any) -> object | None:
    recus: list[bytes] = []
    total = 0
    async for morceau in requete.stream():
        total += len(morceau)
        if total > CORPS_MAXIMAL:
            return None
        recus.append(morceau)
    try:
        corps = json.loads(b"".join(recus))
    except (ValueError, RecursionError):
        return None
    return corps if isinstance(corps, dict) else None


def register_relais_ia_routes(app: Any, require_token: Callable[[Any], None], token_value: Callable[[Any], str],
                              *, poste_reel: bool = False) -> None:
    from ..ia_scope.relais import environnement, releve
    from ..ia_scope.relais.profil import dossier_du_relais
    from ..ia_scope.relais.service import Relais, Refus
    from ..recherche.lecteur import CONSEIL_SYNDICAL, lecteur_du_serveur

    if poste_reel:
        environnement.verifier_le_serveur()
    app.state.relais_ia = Relais(app.state.instance, profil=dossier_du_relais(poste_reel))

    def relais() -> Any:
        return app.state.relais_ia

    def _garde(requete: Any, *, geste: bool) -> JSONResponse | None:
        require_token(requete)
        if not token_value(requete):
            return _json({"erreur": "jeton", "phrase": "Jeton local requis."}, 403)
        if lecteur_du_serveur(requete).public != CONSEIL_SYNDICAL:
            return _refus("lecteur")
        if geste and not (requete.headers.get("sec-fetch-site") == "same-origin" or requete.headers.get("origin")):
            return _json({"erreur": "page", "phrase": "Ce geste vient de la page de CoproScope."}, 403)
        return None

    async def _geste(requete: FastAPIRequest) -> tuple[dict | None, JSONResponse | None]:
        refus_de_la_garde = _garde(requete, geste=True)
        if refus_de_la_garde is not None:
            return None, refus_de_la_garde
        corps = await _corps_borne(requete)
        return corps, None

    @app.get("/ia/relais/etat")
    async def etat(request: FastAPIRequest):
        if (refuse := _garde(request, geste=False)) is not None:
            return refuse
        return _json({"catalogue": relais().catalogue(), "etat": await run_in_threadpool(relais().etat)})

    @app.post("/ia/relais/feu-vert")
    async def feu_vert(request: FastAPIRequest):
        corps, refuse = await _geste(request)
        if refuse is not None:
            return refuse
        if not isinstance(corps, dict) or not isinstance(corps.get("allumer"), bool):
            return _refus("forme")
        try:
            if corps["allumer"]:
                await run_in_threadpool(relais().allumer)
            else:
                await run_in_threadpool(relais().eteindre)
        except Refus as r:
            return _refus(r.code)
        return _json({"allume": corps["allumer"]})

    @app.post("/ia/relais/choix")
    async def choix(request: FastAPIRequest):
        corps, refuse = await _geste(request)
        if refuse is not None:
            return refuse
        if not isinstance(corps, dict):
            return _refus("forme")
        try:
            return _json(relais().choisir(corps.get("modele"), corps.get("effort")))
        except Refus as r:
            return _refus(r.code)

    @app.post("/ia/relais/conservation")
    async def conservation(request: FastAPIRequest):
        corps, refuse = await _geste(request)
        if refuse is not None:
            return refuse
        if not isinstance(corps, dict):
            return _refus("forme")
        try:
            return _json({"jours": await run_in_threadpool(relais().regler_la_conservation, corps.get("jours"))})
        except Refus as r:
            return _refus(r.code)

    @app.post("/ia/relais/envoyer")
    async def envoyer(request: FastAPIRequest):
        corps, refuse = await _geste(request)
        if refuse is not None:
            return refuse
        try:
            envoi = await run_in_threadpool(relais().ouvrir, corps, lecteur_du_serveur(request))
        except Refus as r:
            return _refus(r.code)

        async def flux():
            iterateur = envoi.evenements()
            try:
                while (evenement := await run_in_threadpool(next, iterateur, None)) is not None:
                    yield ("data: " + json.dumps(evenement, ensure_ascii=False) + "\n\n").encode("utf-8")
            finally:
                envoi.fermer()

        return StreamingResponse(flux(), media_type="text/event-stream", headers=EN_TETES)

    @app.post("/ia/relais/couper")
    async def couper(request: FastAPIRequest):
        _, refuse = await _geste(request)
        if refuse is not None:
            return refuse
        return _json({"coupe": await run_in_threadpool(relais().couper)})

    @app.get("/ia/relais/releve")
    async def lire_le_releve(request: FastAPIRequest):
        if (refuse := _garde(request, geste=False)) is not None:
            return refuse
        conversation = request.query_params.get("conversation")
        try:
            if conversation:
                return _json({"questions": await run_in_threadpool(releve.lire, app.state.instance, conversation)})
            return _json({"conversations": await run_in_threadpool(releve.lister, app.state.instance)})
        except releve.ReleveIndisponible:
            return _refus("releve")

    @app.get("/ia/relais/sort-du-releve")
    async def sort_du_releve(request: FastAPIRequest):
        if (refuse := _garde(request, geste=False)) is not None:
            return refuse
        try:
            return _json({"ligne": await run_in_threadpool(releve.sort_du_releve, app.state.instance)})
        except releve.ReleveIndisponible:
            return _refus("releve")

    @app.post("/ia/relais/effacer")
    async def effacer(request: FastAPIRequest):
        corps, refuse = await _geste(request)
        if refuse is not None:
            return refuse
        if not isinstance(corps, dict) or not isinstance(corps.get("conversation"), str) or corps.get("confirme") is not True:
            return _refus("forme")
        if relais().etat()["en_cours"]:
            return _refus("occupe")
        try:
            lignes = await run_in_threadpool(releve.effacer_la_conversation, app.state.instance, corps["conversation"])
        except releve.ReleveIndisponible:
            return _refus("releve")
        return _json({"efface": True, "lignes": lignes})
