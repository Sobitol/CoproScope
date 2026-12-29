# -*- coding: utf-8 -*-
import re
import sqlite3
from datetime import date
from typing import Any
from urllib.parse import quote, urlencode

from ..modules.fichier_coproprietaires import gestes, schema
from ..modules.fichier_coproprietaires.gestes import GesteRefuse, Piece, Saisie
from ..modules.fichier_coproprietaires.import_commande import ImportRefuse, chemin_du_registre
from ..modules.fichier_coproprietaires.ecran import NATURE_NON_ETABLIE
from ..modules.fichier_coproprietaires.import_lecture import NATURE_TUE, PAR_NATURE
from ..modules.fichier_coproprietaires.silences import TAISABLES_DE_LA_FICHE
from ..modules.fichier_coproprietaires.registre import Registre
from ..modules.fichier_coproprietaires.version_schema import RegistreIncompatible
from .coproprietaires_gestes_view import HERITIERS, QUOI, ROUTE_GESTE, TITRES

ROUTE = "/coproprietaires"
RETOUR = re.compile(r"(compte|lot):[^\s&?#/=%]{1,40}")
CIBLES = ("lot", "ligne", "personne", "type")


def _saisie(s: dict[str, str], bloc: str, natures=("physique", "morale")) -> Saisie:
    if s.get(f"{bloc}.mode") == "connue":
        pid = s.get(f"{bloc}.pid", "").strip()
        if not pid:
            raise GesteRefuse("R4", f"{bloc}.pid")
        nature, champs = natures[0], {}
    else:
        pid, nature = "", s.get(f"{bloc}.nature", natures[0])
        propres = NATURE_TUE if nature == NATURE_NON_ETABLIE else PAR_NATURE.get(nature, ((), ()))[1]
        champs = {c: s.get(f"{bloc}.{c}", "") for c in propres}
    raisons = {c: s[f"{bloc}.raison_{c}"] for c in ("nature", *TAISABLES_DE_LA_FICHE) if s.get(f"{bloc}.raison_{c}")}
    return Saisie(bloc, pid=pid, nature=nature, champs=champs, telephone=s.get(f"{bloc}.telephone", ""),
                  courriel=s.get(f"{bloc}.courriel", ""), accord="oui" if s.get(f"{bloc}.accord") else schema.ABSENCE,
                  homonyme_ecarte=bool(s.get(f"{bloc}.homonyme_ecarte")), raisons=raisons)


def _representant(s: dict[str, str], heritiers: list[tuple[Saisie, str]]) -> Any:
    choix = s.get("representant", "")
    if not choix:
        return None
    if choix == "autre":
        return _saisie(s, "representant")
    if not choix.isdigit() or not 1 <= int(choix) <= HERITIERS or heritiers[int(choix) - 1][0].vide:
        raise GesteRefuse("R8", "representant")
    return sum(1 for b, _ in heritiers[:int(choix)] if not b.vide)


def _faire(g: Any, s: dict[str, str]) -> Any:
    geste, v = s["geste"], lambda nom: s.get(nom, "")
    if geste == "contact":
        return gestes.ajouter_contact(g, v("lot"), _saisie(s, "personne", ("physique",)), v("role"), v("precision"),
                                      v("ordre"), v("accord"))
    if geste == "contact_crayon":
        quoi, ligne = v("quoi"), v("ligne")
        if quoi == "corriger":
            return gestes.corriger_contact(g, ligne, v("role"), v("precision"), v("ordre"), v("accord"))
        if quoi == "changer":
            return gestes.changer_contact(g, ligne, v("le"), v("role"), v("precision"), v("ordre"), v("accord"))
        if quoi == "telephone":
            return gestes.changer_telephone(g, ligne, v("telephone"), v("le"))
        if quoi == "terminer":
            return gestes.terminer_contact(g, ligne, v("le"))
        raise GesteRefuse("R5", "quoi")
    if geste == "coordonnee":
        return gestes.ajouter_coordonnee(g, v("personne"), v("type"), v("precision"), v("valeur"),
                                         v("accord") or schema.ABSENCE, convocation=bool(v("convocation")))
    if geste == "accord":
        return gestes.attester_accord(g, v("ligne"), v("accord"))
    if geste == "coordonnee_fin":
        return gestes.cesser_coordonnee(g, v("ligne"), v("le"))
    heritiers = [(_saisie(s, f"heritier_{i}"), v(f"heritier_{i}.part")) for i in range(1, HERITIERS + 1)]
    return gestes.completer_succession(g, v("collectif"), date_acte=v("date_acte"), notifie_le=v("notifie_syndic_le"),
                                       notaire=v("notaire"), heritiers=heritiers,
                                       representant=_representant(s, heritiers), type_lien=v("type_lien") or gestes.PAR_LOT)


def _motif(s: dict[str, str]) -> str:
    if s["geste"] == "contact_crayon":
        return f"contact_{s.get('quoi') if s.get('quoi') in QUOI else 'crayon'}"
    return s["geste"]


def ecrire(chemin: Any, D: str, s: dict[str, str]) -> int:
    R = Registre(chemin)
    try:
        piece = Piece(s.get("piece_nature", ""), s.get("piece_date", ""), s.get("piece_precision", ""))
        with gestes.geste(R, _motif(s), s.get("auteur", ""), piece, D) as g:
            _faire(g, s)
            K = g.K
        return K
    finally:
        R.db.close()


def registre_existant(instance: Any) -> Any:
    if instance is None:
        return None
    try:
        chemin = chemin_du_registre(instance)
    except ImportRefuse:
        return None
    return chemin if chemin.is_file() else None


def _url_with_token(request: Any, path: str) -> str:
    token = str(request.query_params.get("token") or "").strip()
    if not token:
        return path
    separator = "&" if "?" in path else "?"
    return f"{path}{separator}token={quote(token)}"


def register_coproprietaires_gestes_routes(app: Any, templates: Any, context: Any, require_token: Any,
                                           html_response: Any, vue_refusee: Any) -> None:
    from fastapi import HTTPException
    from fastapi import Request as FastAPIRequest
    from fastapi.responses import RedirectResponse

    @app.post(ROUTE_GESTE, response_class=html_response)
    async def coproprietaires_geste(request: FastAPIRequest):
        require_token(request)
        form = await request.form()
        s = {k: v for k, v in form.multi_items() if isinstance(v, str)}
        if s.get("geste") not in TITRES:
            raise HTTPException(status_code=400, detail="Ce geste n'existe pas : rien n'a été écrit. Rouvrez la fiche et choisissez un geste qu'elle propose.")
        retour = s.get("retour", "") if RETOUR.fullmatch(s.get("retour", "")) else ""
        instance = getattr(app.state, "instance", None)

        def page_409():
            view = vue_refusee(instance, retour, {}, None)
            return templates.TemplateResponse(
                request=request, name="coproprietaires.html", status_code=409,
                context=context(request, "coproprietaires", model=view["shell_model"], fichier=view))

        chemin = registre_existant(instance)
        if chemin is None:
            return page_409()
        try:
            K = ecrire(chemin, date.today().isoformat(), s)
        except GesteRefuse as refus:
            view = vue_refusee(instance, retour, s, refus)
            return templates.TemplateResponse(
                request=request, name="coproprietaires.html", status_code=422,
                context=context(request, "coproprietaires", model=view["shell_model"], fichier=view))
        except RegistreIncompatible:
            return page_409()
        except sqlite3.OperationalError as erreur:
            raise HTTPException(status_code=503, detail="Le fichier des copropriétaires est occupé : rien n'a été écrit. "
                                                        "Réessayez dans un instant.") from erreur
        requete = urlencode([(k, x) for k, x in (("fiche", retour), ("ecrit", K)) if x])
        return RedirectResponse(url=_url_with_token(request, f"{ROUTE}?{requete}"), status_code=303)
