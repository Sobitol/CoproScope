# -*- coding: utf-8 -*-
from datetime import date
from typing import Any

from ..modules import suivis
from ..modules._suivis_regles import BOITE_PAR_DEFAUT, BOITES, CLES_BOITES, SYNDIC, VOUS, EtatSuivi, filtrer
from ..modules._suivis_schema import LIBELLES_FAMILLES, LIBELLES_TYPES, SOURCE_SAISIE
from ..modules._suivis_store import MAGASIN_ABSENT
from ._identite_coque import identite_coque

COHABITATION = (
    "Cette page ne fait plus que lire l'ancien journal des suivis : plus rien ne s'y écrit. "
    "Les suivis se créent et se suivent désormais dans les tickets."
)


def _fr(jour: str) -> str:
    return "/".join(reversed(jour.split("-"))) if jour else ""


def _attente(etat: EtatSuivi) -> dict[str, str]:
    if etat.balle == SYNDIC:
        return {
            "qui": "Syndic",
            "jours": "%d j sans nouvelle" % etat.attente_jours,
            "depuis": "silence compté depuis le %s" % _fr(etat.silence_depart),
        }
    if etat.balle == VOUS:
        return {
            "qui": "Vous",
            "jours": "depuis %d j" % etat.attente_jours,
            "depuis": "la balle est chez vous depuis le %s" % _fr(etat.balle_depuis),
        }
    return {"qui": "Personne", "jours": "", "depuis": "suivi clos"}


def _demandeur(etat: EtatSuivi) -> str:
    if etat.demandeur == "attend":
        return "attend depuis le %s" % _fr(etat.demandeur_depuis)
    return {"repondu": "répondu"}.get(etat.demandeur, "aucun")


def _objet(etat: EtatSuivi) -> str:
    morceaux = (LIBELLES_FAMILLES.get(etat.famille, etat.famille), etat.nature, etat.lieu)
    return " · ".join(m for m in morceaux if m)


def _etat(etat: EtatSuivi) -> str:
    return "ouvert" if etat.ouvert else "clos le %s" % _fr(etat.clos_le)


def _ligne(etat: EtatSuivi) -> dict[str, Any]:
    return {
        "id": etat.suivi_id,
        "ouvert_le": _fr(etat.ouvert_le),
        "titre": etat.titre,
        "objet": _objet(etat),
        "urgent": etat.urgent and etat.ouvert,
        "attente": _attente(etat),
        "demandeur": _demandeur(etat),
        "demandeur_attend": etat.demandeur == "attend",
        "etat": _etat(etat),
        "ouvert": etat.ouvert,
    }


def _fiche(etat: EtatSuivi) -> dict[str, Any]:
    evenements = [
        {
            "date": _fr(ev["date"]),
            "type": LIBELLES_TYPES.get(ev["type"], ev["type"]),
            "acteur": ev["acteur"],
            "canal": ev["canal"],
            "resume": ev["resume"],
            "source": "" if ev["source_doc_id"] == SOURCE_SAISIE else ev["source_doc_id"],
        }
        for ev in etat.evenements
    ]
    return {
        **_ligne(etat),
        "motif": etat.motif,
        "resolu_le": _fr(etat.resolu_le),
        "signalements": [
            {
                "date": _fr(s["date"]),
                "acteur": s["acteur"],
                "demandeur": s["demandeur"],
                "repondu": _fr(s["repondu"]),
            }
            for s in etat.signalements
        ],
        "evenements": evenements,
        "sources": sorted({ev["source"] for ev in evenements if ev["source"]}),
    }


def _shell_model(year: int, instance: Any | None) -> dict[str, Any]:
    return {
        "instance": identite_coque(instance, year),
        "ux": {
            "shell": {
                "app_title": "CoproScope",
                "page_title": "Suivis",
                "active_page": "suivis",
                "search_placeholder": "Rechercher un document rattaché ou une preuve...",
                "notification_count": 0,
                "sharing_mode_label": "Suivi local",
                "sharing_mode_status": "Lecture seule : aucun message n'est envoyé",
            }
        },
        "action_summary": {"total": "", "accounting": "", "scope_counts": {}},
        "kpis": {"actions": "", "doc_requests": "", "decisions": "", "privacy_reviews": ""},
    }


def build_suivis_view(
    instance: Any | None = None,
    year: int = 2025,
    *,
    boite: str = BOITE_PAR_DEFAUT,
    fiche: str = "",
    aujourdhui: date | None = None,
) -> dict[str, Any]:
    if instance is None:
        donnees: dict[str, Any] = {
            "magasin": MAGASIN_ABSENT, "etats": [], "dernier_import": None,
            "comptes": {cle: 0 for cle in CLES_BOITES},
        }
    else:
        donnees = suivis.tableau(instance, aujourdhui=aujourdhui)
    boite = boite if boite in CLES_BOITES else BOITE_PAR_DEFAUT
    etats: list[EtatSuivi] = donnees["etats"]
    choisi = next((e for e in etats if e.suivi_id == fiche), None) if fiche else None
    dernier = donnees["dernier_import"]
    return {
        "shell_model": _shell_model(year, instance),
        "title": "Suivis",
        "magasin_absent": donnees["magasin"] == MAGASIN_ABSENT,
        "vide": not etats,
        "total": len(etats),
        "boite": boite,
        "boite_libelle": next(libelle for cle, libelle, _ in BOITES if cle == boite),
        "boites": [
            {"cle": cle, "libelle": libelle, "compte": donnees["comptes"][cle], "active": cle == boite}
            for cle, libelle, _ in BOITES
        ],
        "lignes": [_ligne(e) for e in filtrer(etats, boite)],
        "fiche": _fiche(choisi) if choisi else None,
        "fiche_inconnue": fiche if fiche and choisi is None else "",
        "dernier_import": (
            {"le": _fr(dernier["lu_le"][:10]), "acceptees": dernier["acceptees"],
             "refusees": dernier["refusees"], "deja_vues": dernier["deja_vues"]}
            if dernier else None
        ),
        "cohabitation": COHABITATION,
    }


def register_suivis_routes(
    app: Any,
    templates: Any,
    context: Any,
    year: int,
    require_token: Any,
    html_response: Any,
) -> None:
    from fastapi import Request as FastAPIRequest

    @app.get("/suivis", response_class=html_response)
    def suivis_page(request: FastAPIRequest, boite: str = BOITE_PAR_DEFAUT, fiche: str = ""):
        require_token(request)
        view = build_suivis_view(
            instance=getattr(app.state, "instance", None), year=year, boite=boite, fiche=fiche
        )
        return templates.TemplateResponse(
            request=request,
            name="suivis.html",
            context=context(request, "suivis", model=view["shell_model"], suivis=view),
        )
