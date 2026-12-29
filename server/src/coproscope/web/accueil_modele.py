# -*- coding: utf-8 -*-
from __future__ import annotations

from datetime import date
from typing import Any

from . import accueil_tickets, disposition_store
from .accueil_alertes import espace_alertes, tuile_alertes
from .factures_review_view import build_factures_review_view

ECRAN = "accueil"
ESPACES: tuple[str, ...] = ("pieces", "syndic", "ag", "comptes", "alertes")

PARTS_PIECES: tuple[tuple[str, str, str], ...] = (
    ("present", "Au dossier", "vert"),
    ("obsolete", "Trop anciennes", "ambre"),
    ("to_classify", "À classer", "bleu"),
    ("missing", "Manquantes", "rouge"),
)


def _rubrique(valeur: Any) -> str:
    texte = " ".join(str(valeur or "").replace("_", " ").split())
    return texte[:1].upper() + texte[1:] if texte else "Rubrique non renseignée"


def _rond(parts: list[dict[str, Any]], total: int) -> str:
    arcs, debut = [], 0.0
    for part in parts:
        if not part["n"]:
            continue
        fin = debut + 100.0 * part["n"] / total
        arcs.append("var(--cs-acc-f-%s) %.2f%% %.2f%%" % (part["ton"], debut, fin))
        debut = fin
    return ", ".join(arcs)


def espace_pieces(model: dict[str, Any]) -> dict[str, Any]:
    actionable = ((model.get("documents") or {}).get("actionable") or {}) if isinstance(model, dict) else {}
    matrice = actionable.get("matrix")
    base = {"cle": "pieces", "titre": "Pièces attendues", "icone": "📄", "large": False, "href": "", "lien": ""}
    if not getattr(matrice, "exists", False):
        return {**base, "manque": "CoproScope n'a pas encore comparé les documents de la copropriété à la liste des "
                                  "pièces attendues."}
    resume = actionable.get("summary") or {}
    total = int(resume.get("total") or 0)
    if not total:
        return {**base, "vide": "La liste des pièces attendues ne compte encore aucune pièce."}
    parts = [{"cle": cle, "libelle": libelle, "ton": ton, "n": int(resume.get(cle) or 0)}
             for cle, libelle, ton in PARTS_PIECES]
    reste = max(0, total - sum(part["n"] for part in parts))
    par_rubrique = {_rubrique(lot): 0 for lot in (actionable.get("missing_by_lot") or {})}
    for lot, n in (actionable.get("missing_by_lot") or {}).items():
        par_rubrique[_rubrique(lot)] += int(n or 0)
    rubriques = sorted(((nom, n) for nom, n in par_rubrique.items() if n), key=lambda x: (-x[1], x[0]))
    par_cle = {part["cle"]: part["n"] for part in parts}
    espace = {**base, "href": "/documents/synthese", "lien": "Voir tout", "total": total, "parts": parts, "reste": reste,
              "manquantes": par_cle["missing"], "pct": round(100 * par_cle["present"] / total),
              "rond": _rond(parts + [{"ton": "gris", "n": reste}], total), "n_rubriques": len(rubriques),
              "rubriques": [{"libelle": nom, "n": n} for nom, n in rubriques[:3]]}
    if reste:
        espace["non_repris"] = "%d pièce%s dont le statut n'est pas encore repris." % (reste, "s" if reste > 1 else "")
    return espace


def _autres(pave: dict[str, Any]) -> list[str]:
    n = pave["autres"]
    return ["Et %d autre%s sur la page des tickets." % (n, "s" if n > 1 else "")] if n else []


def _espace_de_tickets(base: dict[str, Any], tickets: dict[str, Any], pave: str, personne: str) -> dict[str, Any]:
    if tickets["etat"] in (accueil_tickets.ABSENT, accueil_tickets.ILLISIBLE):
        return {**base, "manque": tickets["raison"]}
    if tickets["etat"] == accueil_tickets.VIDE:
        return {**base, "vide": tickets["raison"]}
    lu = tickets[pave]
    espace = {**base, "href": lu["href"], "lien": "Voir tout", "tickets": lu["lignes"], "notes": _autres(lu)}
    if not lu["compte"]:
        espace["vide"] = "Aucun ticket n'attend %s." % personne
    return espace


def espace_syndic(tickets: dict[str, Any]) -> dict[str, Any]:
    base = {"cle": "syndic", "titre": "Ce qu'on attend du syndic", "icone": "✉️", "large": False, "href": "", "lien": "",
            "renvois": [
                {"libelle": "Questions sur les comptes à lui poser", "href": "/comptes", "page": "page Comptes"},
                {"libelle": "Points de gouvernance établis par les pièces", "href": "/controle-gouvernance",
                 "page": "page Gouvernance"},
            ]}
    return _espace_de_tickets(base, tickets, "syndic", "le syndic")


A_FAIRE_TICKETS_SEULS = "Seuls les tickets du conseil syndical sont listés ici."


def espace_a_faire(tickets: dict[str, Any]) -> dict[str, Any]:
    base = {"cle": "a_faire", "titre": "À faire par le conseil", "icone": "📋", "large": False, "href": "", "lien": ""}
    espace = _espace_de_tickets(base, tickets, "conseil", "le conseil syndical")
    if espace.get("tickets"):
        espace["notes"] = espace["notes"] + [A_FAIRE_TICKETS_SEULS]
    return espace


def espace_ag() -> dict[str, Any]:
    return {"cle": "ag", "titre": "Assemblée générale", "icone": "📅", "large": False, "href": "", "lien": "",
            "manque": "Aucune date de réunion n'est encore lue : CoproScope connaît la date des convocations entrées, "
                      "pas celle de l'assemblée, et ne tient ni le calendrier du conseil ni les échéances des contrats."}


def espace_comptes(instance: Any, model: dict[str, Any], year: int) -> dict[str, Any]:
    comptabilite = (model.get("accounting") if isinstance(model, dict) else None) or {}
    base = {"cle": "comptes", "titre": "Contrôle des comptes, exercice %s" % year, "icone": "📊", "large": False,
            "href": "", "lien": "",
            "argent": "Le budget voté, le fonds de travaux et les sommes dues ne sont pas encore lus par CoproScope."}
    tables = [comptabilite.get(cle) for cle in ("invoices", "matches", "non_matches", "expense_statement")]
    if not any(getattr(table, "exists", False) for table in tables):
        return {**base, "manque": "Les comptes de %s ne sont pas encore lus : aucune facture ni annexe comptable n'a "
                                  "été traitée par CoproScope." % year}
    lignes_etat = int(getattr(comptabilite.get("expense_statement"), "count", 0) or 0)
    espace = {**base, "href": "/comptes", "lien": "Voir tout", "lignes_etat": lignes_etat}
    if lignes_etat:
        revue = build_factures_review_view(instance, year)
        if revue.get("has_source"):
            espace["a_revoir"] = int(revue.get("total_review") or 0)
        espace["etat_lu"] = "L'état des dépenses de %s est lu : %d ligne%s." % (year, lignes_etat,
                                                                              "s" if lignes_etat > 1 else "")
    else:
        factures = int(getattr(comptabilite.get("invoices"), "count", 0) or 0)
        if factures:
            espace["non_comparees"] = factures
        espace["etat_non_lu"] = ("Aucune ligne de l'état des dépenses de %s n'est lue : les factures ne se comparent "
                                 "pas encore aux comptes du syndic. La cause est à établir." % year)
    return espace


def _tuile(cle: str, libelle: str, icone: str, ton: str, valeur: Any, detail: str, href: str) -> dict[str, Any]:
    return {"cle": cle, "libelle": libelle, "icone": icone, "ton": ton,
            "valeur": None if valeur is None else str(valeur), "detail": detail, "href": href}


def tuile_de_tickets(cle: str, libelle: str, icone: str, ton: str, tickets: dict[str, Any], pave: str, personne: str,
                     href: str = "") -> dict[str, Any]:
    if tickets["etat"] != accueil_tickets.LU:
        return _tuile(cle, libelle, icone, ton, None, accueil_tickets.DETAIL_SANS_COMPTE[tickets["etat"]], "")
    lu = tickets[pave]
    if not lu["compte"]:
        return _tuile(cle, libelle, icone, "gris", 0, "aucun ticket n'attend %s" % personne, href or lu["href"])
    return _tuile(cle, libelle, icone, ton, lu["compte"], accueil_tickets.TRI, href or lu["href"])


def tuiles(espaces: dict[str, dict[str, Any]], tickets: dict[str, Any]) -> list[dict[str, Any]]:
    pieces = espaces["pieces"]
    if "manquantes" in pieces:
        n = pieces["n_rubriques"]
        tuile_pieces = _tuile("pieces", "Pièces attendues manquantes", "📄", "ambre", pieces["manquantes"],
                              "sur %d rubrique%s" % (n, "s" if n > 1 else "") if n else "aucune rubrique en manque",
                              "#espace-pieces")
    else:
        tuile_pieces = _tuile("pieces", "Pièces attendues manquantes", "📄", "ambre", None,
                              "liste non comparée" if pieces.get("manque") else "liste vide", "#espace-pieces")
    return [
        tuile_de_tickets("a_faire", "À faire par le conseil", "📋", "rouge", tickets, "conseil", "le conseil syndical"),
        tuile_pieces,
        tuile_de_tickets("syndic", "Ce qu'on attend du syndic", "✉️", "bleu", tickets, "syndic", "le syndic",
                         href="#espace-syndic"),
        _tuile("ag", "Assemblée générale", "📅", "vert", None, "date de réunion non lue", "#espace-ag"),
        tuile_alertes(espaces["alertes"]),
    ]


def construire_accueil(instance: Any, year: int, model: dict[str, Any], disposition: disposition_store.Disposition,
                       aujourdhui: date) -> dict[str, Any]:
    tickets = accueil_tickets.lire(instance, aujourdhui)
    espaces = {
        "pieces": espace_pieces(model),
        "syndic": espace_syndic(tickets),
        "ag": espace_ag(),
        "comptes": espace_comptes(instance, model, year),
        "alertes": espace_alertes(instance, tickets),
        "a_faire": espace_a_faire(tickets),
    }
    return {
        "tuiles": tuiles(espaces, tickets),
        "espaces": [espaces[cle] for cle in disposition.ordre if cle in espaces],
        "par_cle": espaces,
        "interface": disposition.interface,
        "ordre_garde": disposition.ordre_garde,
        "gardee": disposition.gardee,
        "raison": disposition.raison,
        "court": disposition.court(disposition.interface),
    }
