from __future__ import annotations

from typing import Any, Callable

from ..core._marqueurs_de_chemin import ReglesDeConfidentialiteRefusees
from ..core.privacy import load_privacy_rules

STATUT_DU_REFUS = 503

TITRE = "Aucune pièce n'est montrée"
PHRASE = ("Les règles de confidentialité de cette copropriété sont illisibles. "
          "Pour ne rien montrer à tort, CoproScope n'affiche aucune pièce.")
QUOI_FAIRE = ("Rouvrez CoproScope. Si le message revient, signalez-le avec « Une remarque ? » : "
              "le fichier des règles est à réparer.")
ALERTE_COURTE = "Règles de confidentialité illisibles"
TITRE_PAR_DEFAUT = "CoproScope"
CLE_PAR_DEFAUT = "refus_des_regles"
ACCUEIL_NOMME = ("overview", "Tableau de bord")
PAGES_NOMMEES = (
    ("/comptes", "accounting", "Comptes"),
    ("/controle-gouvernance", "controle_gouvernance", "Gouvernance"),
    ("/chantiers", "workstreams", "Chantiers"),
    ("/documents/synthese", "documents", "Synthèse des documents"),
    ("/documents", "documents", "Documents"),
    ("/pieces", "pieces", "Pièces manquantes"),
)
FORMAT_JSON = (".json",)
PREFIXES_JSON = ("/api/",)
FORMAT_TEXTE = (".txt", ".csv", ".md")


def la_page_demandee(chemin: str) -> tuple[str, str]:
    chemin = (chemin or "/").rstrip("/") or "/"
    if chemin == "/":
        return ACCUEIL_NOMME
    for adresse, cle, nom in PAGES_NOMMEES:
        if chemin == adresse or chemin.startswith(adresse + "/"):
            return cle, nom
    return CLE_PAR_DEFAUT, TITRE_PAR_DEFAUT


def le_refus(chemin: str = "") -> dict[str, str]:
    cle, nom = la_page_demandee(chemin)
    return {"titre": TITRE, "phrase": PHRASE, "quoi_faire": QUOI_FAIRE, "alerte": ALERTE_COURTE, "page": nom, "cle": cle}


def exiger_les_regles(instance: Any) -> None:
    load_privacy_rules(instance)


def regles_lisibles(instance: Any) -> bool:
    try:
        exiger_les_regles(instance)
    except ReglesDeConfidentialiteRefusees:
        return False
    return True


def marque_des_regles(instance: Any) -> str:
    return "" if regles_lisibles(instance) else "|regles-refusees"


def _demande_du_json(requete: Any) -> bool:
    entetes = requete.headers
    if "application/json" in entetes.get("accept", "").lower():
        return True
    return entetes.get("content-type", "").split(";")[0].strip().lower() == "application/json"


def _ne_navigue_pas(requete: Any) -> bool:
    return requete.headers.get("sec-fetch-dest", "document").strip().lower() not in {"", "document", "iframe", "frame"}


def _format_de_la_route(chemin: str) -> str:
    bas = chemin.lower()
    if bas.endswith(FORMAT_JSON) or bas.startswith(PREFIXES_JSON):
        return "json"
    return "texte" if bas.endswith(FORMAT_TEXTE) else "page"


def installer(application: Any, templates: Any, context: Callable[..., dict[str, object]],
              coque: Callable[[], dict[str, object]]) -> None:

    async def _refuser(requete: Any, _erreur: Exception) -> Any:
        from starlette.responses import JSONResponse, PlainTextResponse

        sans_memoire = {"Cache-Control": "no-store"}
        forme = _format_de_la_route(requete.url.path)
        if forme == "texte":
            return PlainTextResponse(PHRASE, status_code=STATUT_DU_REFUS, headers=sans_memoire)
        fragment = requete.query_params.get("fragment") == "1"
        if forme == "json" or _demande_du_json(requete) or (_ne_navigue_pas(requete) and not fragment):
            return JSONResponse({"ok": False, "message": PHRASE}, status_code=STATUT_DU_REFUS, headers=sans_memoire)
        refus = le_refus(requete.url.path)
        gabarit = "_refus_des_regles.html" if fragment else "refus_des_regles.html"
        contexte = context(requete, CLE_PAR_DEFAUT, model=coque(), refus=refus)
        contexte["page"] = refus["cle"]
        reponse = templates.TemplateResponse(request=requete, name=gabarit, status_code=STATUT_DU_REFUS, context=contexte)
        reponse.headers.update(sans_memoire)
        return reponse

    application.add_exception_handler(ReglesDeConfidentialiteRefusees, _refuser)
