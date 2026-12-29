# -*- coding: utf-8 -*-
from datetime import date
from typing import Any

import re
import sqlite3
from datetime import datetime
from urllib.parse import parse_qsl, quote

from ..modules.tickets import historique, note_listes, vue, vue_fiche, vue_gestes, vue_panier, vue_retraits
from ..modules.tickets.contenu import GesteInformatif, GesteRefuse
from ..vault.gouvernance_store import GouvernanceStoreIndisponible
from ..modules.tickets.vue_gestes import FENETRES, GESTES
from ._identite_coque import identite_coque
from .tickets_icones import ico

MOIS_ABREGES = ("", "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12")


def jjmm(iso: str) -> str:
    return "%s/%s" % (iso[8:10], iso[5:7]) if iso else ""


def jjmmaaaa(iso: str) -> str:
    return "%s/%s/%s" % (iso[8:10], iso[5:7], iso[0:4]) if iso else ""


class RefusDit(str):
    neutre: bool = False

    def __new__(cls, texte: str, neutre: bool = False) -> "RefusDit":
        refus = super().__new__(cls, texte)
        refus.neutre = neutre
        return refus


def ton_du_refus(refus: Any) -> str:
    return " f-refus-info" if getattr(refus, "neutre", False) else ""


def modele_de_coque(instance: Any | None, year: int, titre: str) -> dict[str, Any]:
    return {
        "instance": identite_coque(instance, year),
        "ux": {"shell": {
            "app_title": "CoproScope", "page_title": titre, "active_page": "tickets",
            "search_placeholder": "Rechercher (documents, tickets...)", "notification_count": 0,
            "sharing_mode_label": "Suivi local", "sharing_mode_status": "Aucun message n'est envoyé d'ici",
        }},
        "action_summary": {"total": "", "accounting": "", "scope_counts": {}},
        "kpis": {"actions": "", "doc_requests": "", "decisions": "", "privacy_reviews": ""},
    }


MOTIF_NON_LU = "motif non lu"
MOTIF_DU_REGROUPEMENT = "regroupe_dans"


def motif_dit(motif: str) -> str:
    if not motif:
        return ""
    return historique.MOTIFS_DITS.get(motif, MOTIF_NON_LU)


def est_fondu(ligne: Any) -> bool:
    return ligne.motif == MOTIF_DU_REGROUPEMENT


def preparer_gabarits(templates: Any) -> None:
    templates.env.globals["tk_ico"] = ico
    templates.env.globals["note_donnees"] = note_listes.donnees_de_la_page
    templates.env.filters["motif_dit"] = motif_dit
    templates.env.tests["fondu"] = est_fondu
    templates.env.filters["jjmm"] = jjmm
    templates.env.filters["jjmmaaaa"] = jjmmaaaa
    templates.env.filters["ton_du_refus"] = ton_du_refus


RETOUR = re.compile(r"/tickets(\?fiche=[A-Za-z0-9_-]{1,64}(&onglet=[a-z]{1,12})?)?")


def retour_sur(request: Any, chemin: str) -> str:
    jeton = str(request.query_params.get("token") or "").strip()
    return chemin + (("&" if "?" in chemin else "?") + "token=" + quote(jeton) if jeton else "")


def fenetres_fiche(fiche: Any) -> dict[str, Any]:
    return {"piece": vue_gestes.fenetre_avec(FENETRES["piece"], "demandee_a", fiche.interlocuteurs),
            "lien": vue_gestes.fenetre_avec(FENETRES["lien"], "autre", fiche.autres_tickets),
            "regrouper": vue_gestes.fenetre_avec(FENETRES["regrouper"], "dans", fiche.autres_tickets)}


def register_tickets_routes(
    app: Any,
    templates: Any,
    context: Any,
    year: int,
    require_token: Any,
    html_response: Any,
) -> None:
    from fastapi import Request as FastAPIRequest

    preparer_gabarits(templates)

    def erreur(request: FastAPIRequest, instance: Any, statut: int, titre: str, message: str,
               retour: str = "/tickets", mot_retour: str = "Revenir aux tickets"):
        return templates.TemplateResponse(
            request=request, status_code=statut, name="ticket_erreur.html",
            context=context(request, "tickets", model=modele_de_coque(instance, year, "Tickets"),
                            erreur={"titre": titre, "message": message, "retour": retour, "mot_retour": mot_retour}))

    @app.get("/tickets", response_class=html_response)
    def tickets_page(request: FastAPIRequest):
        require_token(request)
        params = dict(request.query_params)
        ecart = {"ouverte": "creer"} if params.get("nouveau") == "1" else None
        return rendre(request, getattr(app.state, "instance", None), params, ecart)

    def rendre(request: FastAPIRequest, instance: Any, params: dict[str, str], ecart: Any = None, statut: int = 200):
        ecart = ecart or {}
        if "fiche" in params:
            return fiche_page(request, instance, params, ecart, statut)
        page = vue.page_des_tickets(instance, params, date.today())
        return templates.TemplateResponse(
            request=request, status_code=statut,
            name="tickets.html",
            context=context(request, "tickets", model=modele_de_coque(instance, year, "Tickets"), tickets=page,
                            fenetres=FENETRES, t=vue.TEXTES, panier=vue_panier.page_du_panier(instance, date.today()),
                            **ecart),
        )

    def fiche_page(request: FastAPIRequest, instance: Any, params: dict[str, str], ecart: Any = None, statut: int = 200):
        fiche = vue_fiche.fiche_du_ticket(instance, params["fiche"], date.today(), params.get("onglet", ""))
        if fiche is None:
            return erreur(request, instance, 404, "Ce ticket n'existe pas",
                          "Aucun ticket de cette copropriété ne porte cet identifiant, ou le coffre local n'est pas déclaré.")
        return templates.TemplateResponse(
            request=request, status_code=statut,
            name="ticket_fiche.html",
            context=context(
                request, "ticket", model=modele_de_coque(instance, year, "Tickets"), fiche=fiche,
                onglets=vue_fiche.ONGLETS, colonnes=vue_fiche.COLONNES, vides=vue_fiche.VIDES,
                fenetres=FENETRES, fenetres_fiche=fenetres_fiche(fiche), t=vue.TEXTES, retrait=vue_retraits,
                panier=vue_panier.page_du_panier(instance, date.today()), directs=vue_gestes.GESTES_DIRECTS,
                **(ecart or {})),
        )

    @app.post("/tickets/geste", response_class=html_response)
    async def tickets_geste(request: FastAPIRequest):
        from fastapi.responses import RedirectResponse

        require_token(request)
        form = await request.form()
        saisie = {k: v for k, v in form.multi_items() if isinstance(v, str)}
        geste = saisie.get("geste", "")
        if geste not in GESTES:
            return erreur(request, getattr(app.state, "instance", None), 400, "Ce geste n'existe pas",
                          "Le formulaire a demandé un geste que CoproScope ne connaît pas : rien n'a été écrit.")
        retour = saisie.get("retour", "/tickets")
        if not RETOUR.fullmatch(retour):
            retour = "/tickets"
        instance = getattr(app.state, "instance", None)
        try:
            fait = GESTES[geste](instance, saisie, maintenant=datetime.now().replace(microsecond=0))
        except GesteRefuse as refus:
            params = dict(parse_qsl(retour.split("?", 1)[1])) if "?" in retour else {}
            if request.query_params.get("token"):
                params["token"] = request.query_params["token"]
            ecart = {"refus": RefusDit(str(refus), isinstance(refus, GesteInformatif)), "saisie": saisie, "ouverte": vue_gestes.FENETRE_DU_GESTE.get(geste, geste)}
            return rendre(request, instance, params, ecart, 422)
        except (GouvernanceStoreIndisponible, sqlite3.Error) as indisponible:
            return erreur(request, instance, 503, "Le journal des tickets est occupé",
                          "CoproScope n'a pas pu écrire dans le journal des tickets (%s). Réessayez dans un instant."
                          % type(indisponible).__name__, retour, "Revenir à l'écran")
        suite = vue_gestes.suite_du_geste(geste, fait, retour)
        return RedirectResponse(url=retour_sur(request, suite) + vue_gestes.focus_apres(geste), status_code=303)
