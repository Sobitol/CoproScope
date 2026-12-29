from __future__ import annotations

import html
from collections.abc import Callable
from http import HTTPStatus
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

from ._chemin_local import chemin_local

TITRES = {
    400: "Cette demande n'a pas été comprise",
    403: "Accès refusé",
    404: "Cette page n'existe pas",
    405: "Ce geste n'est pas permis ici",
    409: "Cette demande contredit l'état actuel",
    422: "Ce qui a été saisi n'est pas retenu",
    503: "Indisponible pour l'instant",
}
TITRE_4XX = "Cette demande n'a pas pu aboutir"
TITRE_5XX = "CoproScope n'a pas pu répondre"

MOTIFS = {
    403: "Cette page demande le jeton local de cette session.",
    404: "Cette adresse ne mène à aucune page de CoproScope.",
    405: "Ce geste ne se fait pas à cette adresse.",
    422: "Une valeur de la demande n'a pas la forme attendue.",
}
MOTIF_4XX = "CoproScope n'a pas pu traiter cette demande."
MOTIF_5XX = "CoproScope n'a pas pu terminer ce qu'il faisait."

CONSEIL_FORMULAIRE = "Revenez à la page, corrigez ce qui est signalé, puis recommencez."
CONSEIL_PAGE = "Revenez à la page précédente, ou à l'accueil, et reprenez le chemin depuis un lien de la page."

SANS_CORPS = frozenset({204, 205, 304})


def attend_du_html(accept: str) -> bool:
    for element in str(accept or "").split(","):
        genre, *parametres = [part.strip() for part in element.split(";")]
        genre = genre.lower()
        poids = 1.0
        for parametre in parametres:
            if parametre.lower().startswith("q="):
                try:
                    poids = float(parametre[2:])
                except ValueError:
                    poids = 0.0
        if poids <= 0:
            continue
        if genre == "text/html":
            return True
        if genre == "application/json" or genre.endswith("+json"):
            return False
    return False


def _famille(statut: int, par_statut: dict[int, str], defaut_4xx: str, defaut_5xx: str) -> str:
    if statut in par_statut:
        return par_statut[statut]
    return defaut_5xx if statut >= 500 else defaut_4xx


def _phrase_du_site(detail: Any, statut: int) -> str:
    if isinstance(detail, str) and detail.strip():
        try:
            standard = HTTPStatus(statut).phrase
        except ValueError:
            standard = ""
        if detail.strip() != standard:
            return detail.strip()
    return _famille(statut, MOTIFS, MOTIF_4XX, MOTIF_5XX)


def retour_de(request: Any) -> tuple[str, str]:
    origine = str(request.headers.get("referer") or "")
    try:
        morceaux = urlsplit(origine)
    except ValueError:
        return "/", "Revenir à l'accueil"
    meme_site = bool(morceaux.netloc) and morceaux.netloc.lower() == str(request.headers.get("host") or "").lower()
    if meme_site:
        requete = [(cle, valeur) for cle, valeur in parse_qsl(morceaux.query, keep_blank_values=True) if cle != "token"]
        cible = chemin_local(morceaux.path + ("?" + urlencode(requete) if requete else ""), "")
        if cible:
            return cible, "Revenir à la page précédente"
    return "/", "Revenir à l'accueil"


def _page_de_secours(titre: str, motif: str, conseil: str, retour: str, mot_retour: str) -> str:
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>CoproScope</title></head><body>'
        f'<main role="alert"><h1>{html.escape(titre)}</h1><p>{html.escape(motif)}</p><p>{html.escape(conseil)}</p>'
        f'<p><a href="{html.escape(retour, quote=True)}">{html.escape(mot_retour)}</a></p></main></body></html>'
    )


def register_erreurs_pages(app: Any, templates: Any, context: Callable[..., dict[str, object]],
                           modele_de_coque: Callable[[], dict[str, object]]) -> None:
    from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
    from fastapi.exceptions import RequestValidationError
    from fastapi.responses import HTMLResponse
    from jinja2 import TemplateError
    from starlette.exceptions import HTTPException as StarletteHTTPException

    def page(request: Any, statut: int, detail: Any, entetes: dict[str, str] | None):
        titre = _famille(statut, TITRES, TITRE_4XX, TITRE_5XX)
        motif = _phrase_du_site(detail, statut)
        conseil = CONSEIL_PAGE if request.method in ("GET", "HEAD") else CONSEIL_FORMULAIRE
        retour, mot_retour = retour_de(request)
        try:
            return templates.TemplateResponse(
                request=request, status_code=statut, name="erreur_page.html", headers=entetes,
                context=context(request, "erreur", model=modele_de_coque(),
                                erreur={"titre": titre, "message": motif, "conseil": conseil, "retour": retour,
                                        "mot_retour": mot_retour}))
        except (TemplateError, LookupError, AttributeError, TypeError, ValueError, OSError):
            return HTMLResponse(_page_de_secours(titre, motif, conseil, retour, mot_retour), status_code=statut,
                                headers=entetes)

    async def refus(request: Any, exc: StarletteHTTPException):
        if exc.status_code in SANS_CORPS or exc.status_code < 200 or not attend_du_html(request.headers.get("accept", "")):
            return await http_exception_handler(request, exc)
        return page(request, exc.status_code, exc.detail, getattr(exc, "headers", None))

    async def valeur_refusee(request: Any, exc: RequestValidationError):
        if not attend_du_html(request.headers.get("accept", "")):
            return await request_validation_exception_handler(request, exc)
        return page(request, 422, None, None)

    app.add_exception_handler(StarletteHTTPException, refus)
    app.add_exception_handler(RequestValidationError, valeur_refusee)
