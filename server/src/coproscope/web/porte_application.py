# -*- coding: utf-8 -*-
from __future__ import annotations

import html
import ipaddress
import re
from functools import cache
from typing import Any
from urllib.parse import urlsplit

METHODES_SURES = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
SITES_DE_L_APPLICATION = frozenset({"same-origin", "none"})
NOMS_DU_BOUCLAGE = frozenset({"127.0.0.1", "localhost", "::1"})
PORT_PAR_SCHEMA = {"http": 80, "https": 443}
_HOTE = re.compile(r"(?:\[(?P<v6>[0-9A-Fa-f:.]+)\]|(?P<nom>[A-Za-z0-9._-]+))(?::(?P<port>[0-9]{1,5}))?")


class RefusDeLaPorte(Exception):

    def __init__(self, statut: int, motif: str, message: str, *, en_json: bool = False) -> None:
        super().__init__(motif)
        self.statut = statut
        self.motif = motif
        self.message = message
        self.en_json = en_json


def _normalise(nom: str) -> str:
    try:
        return str(ipaddress.ip_address(nom))
    except ValueError:
        return nom.lower()


def _hote_demande(valeur: str, schema: str) -> tuple[str, int] | None:
    trouve = _HOTE.fullmatch(valeur.strip())
    if trouve is None:
        return None
    port = int(trouve["port"]) if trouve["port"] else PORT_PAR_SCHEMA.get(schema)
    if port is None or port > 65535:
        return None
    return _normalise(trouve["v6"] or trouve["nom"]), port


def _hote_de_la_prise(scope: dict[str, Any]) -> tuple[str, int] | None:
    serveur = scope.get("server")
    if not serveur or len(serveur) != 2 or serveur[1] is None:
        return None
    return _normalise(str(serveur[0])), int(serveur[1])


def _origine_est_la_notre(origine: str, schema: str, nom: str, port: int) -> bool:
    try:
        decoupe = urlsplit(origine.strip())
        port_lu = decoupe.port
    except ValueError:
        return False
    if decoupe.scheme != schema or decoupe.path or decoupe.query or decoupe.fragment or "@" in decoupe.netloc:
        return False
    if not decoupe.hostname or _normalise(decoupe.hostname) != nom:
        return False
    return (port_lu if port_lu is not None else PORT_PAR_SCHEMA.get(schema)) == port


def refus_de_la_porte(requete: Any) -> RefusDeLaPorte | None:
    scope, entetes = requete.scope, requete.headers
    schema = str(scope.get("scheme") or "http")
    hote, prise = _hote_demande(entetes.get("host", ""), schema), _hote_de_la_prise(scope)
    if hote is None or prise is None or hote[1] != prise[1] or hote[0] not in NOMS_DU_BOUCLAGE | {prise[0]}:
        return RefusDeLaPorte(403, "hote", "Cette adresse n'est pas celle de CoproScope sur ce poste. "
                              "CoproScope ne répond qu'à ses adresses locales.")
    if requete.method.upper() in METHODES_SURES:
        return None
    site, origine = entetes.get("sec-fetch-site"), entetes.get("origin")
    if site is not None and site.strip().lower() not in SITES_DE_L_APPLICATION:
        return RefusDeLaPorte(403, "site", _MESSAGE_AUTRE_PAGE)
    if origine is not None and not _origine_est_la_notre(origine, schema, *hote):
        return RefusDeLaPorte(403, "origine", _MESSAGE_AUTRE_PAGE)
    return None


_MESSAGE_AUTRE_PAGE = ("Cette demande ne vient pas de CoproScope : une autre page a tenté d'écrire à votre place. "
                       "Rien n'a été enregistré. Rouvrez CoproScope et refaites le geste depuis l'application.")


def exiger_json(type_du_contenu: str) -> None:
    if type_du_contenu.split(";")[0].strip().lower() != "application/json":
        raise RefusDeLaPorte(415, "type_du_corps", "Cette demande n'a pas la forme attendue (application/json). "
                             "Rien n'a été enregistré.", en_json=True)


def _veut_du_json(requete: Any) -> bool:
    entetes = requete.headers
    return ("application/json" in entetes.get("accept", "").lower()
            or entetes.get("content-type", "").split(";")[0].strip().lower() == "application/json")


def reponse_de_refus(requete: Any, refus: RefusDeLaPorte) -> Any:
    from starlette.responses import HTMLResponse, JSONResponse

    if refus.en_json or _veut_du_json(requete):
        return JSONResponse({"ok": False, "message": refus.message}, status_code=refus.statut)
    page = "\n".join([
        "<!doctype html>", '<html lang="fr">', "<head>", '  <meta charset="utf-8">',
        "  <title>CoproScope - Demande refusée</title>", '  <link rel="stylesheet" href="/static/styles.css">',
        "</head>", "<body>", "  <main>", "    <h1>Demande refusée</h1>",
        f"    <p>{html.escape(refus.message)}</p>", "  </main>", "</body>", "</html>",
    ])
    return HTMLResponse(page, status_code=refus.statut)


@cache
def classe_de_route() -> type:
    from fastapi import Request
    from fastapi.routing import APIRoute

    class RequeteDeLApplication(Request):
        _lit_un_formulaire = False

        async def _get_form(self, **options: Any) -> Any:
            self._lit_un_formulaire = True
            try:
                return await super()._get_form(**options)
            finally:
                self._lit_un_formulaire = False

        async def stream(self):
            if not self._lit_un_formulaire:
                exiger_json(self.headers.get("content-type", ""))
            async for morceau in super().stream():
                yield morceau

    class RouteDeLApplication(APIRoute):
        def get_route_handler(self):
            gestionnaire = super().get_route_handler()

            async def gestionnaire_de_l_application(requete: Request):
                return await gestionnaire(RequeteDeLApplication(requete.scope, requete.receive))

            return gestionnaire_de_l_application

    return RouteDeLApplication


def installer(application: Any) -> None:
    application.router.route_class = classe_de_route()

    async def _refuser(requete: Any, refus: Exception) -> Any:
        return reponse_de_refus(requete, refus)

    application.add_exception_handler(RefusDeLaPorte, _refuser)
