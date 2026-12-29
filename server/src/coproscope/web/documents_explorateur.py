# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
from typing import Any, Iterable, Mapping
from urllib.parse import urlencode

from ..modules._verdict_de_lecture import QUELQUES_MOTS, lecture_en_attente, phrase_du_compte_a_lire
from .documents_cites import CELLULE_VIDE
from .documents_explorateur_pieces import COLONNES_TRIEES, cle_de_nom, colonnes_remplies, piece, tetes, trier
from .libelles_explorateur import FAMILLES, NON_CLASSES, SANS_DATE, compte_de_dossier, libelle
from .tri_des_tableaux import DECROISSANT, Tri

LIBELLES = FAMILLES
A_CLASSER = frozenset({"", "PENDING", "A_RECLASSER", "A_CLASSER"})
PREFIXE_INCONNUE = "autre-"
ECRAN = "documents"
TRI_PAR_DEFAUT = Tri("entree", DECROISSANT)
DOSSIER_VIDE = "Dossier vide."
AUCUN_TROUVE = "Aucun document trouvé."


def _texte(row: Mapping[str, Any], cle: str) -> str:
    return str(row.get(cle) or "").strip()


def famille_de(row: Mapping[str, Any]) -> str:
    if _texte(row, "classification_status").upper() in A_CLASSER:
        return NON_CLASSES
    lot = _texte(row, "lot")
    if not lot or not _texte(row, "document_type"):
        return NON_CLASSES
    if lot in FAMILLES:
        return lot
    return PREFIXE_INCONNUE + hashlib.sha256(lot.encode("utf-8")).hexdigest()[:10]


def exercice_de(row: Mapping[str, Any]) -> str:
    date = _texte(row, "suspected_date")
    return date[:4] if len(date) >= 4 and date[:4].isdigit() else SANS_DATE


def libelle_famille(cle: str) -> str:
    return libelle("famille", cle)


def libelle_exercice(cle: str) -> str:
    return libelle("exercice", cle)


def adresse(famille: str = "", exercice: str = "") -> str:
    utiles = {"famille": famille} if famille else {}
    if famille and exercice:
        utiles["exercice"] = exercice
    return "/documents" + ("?" + urlencode(utiles) if utiles else "")


def _cle_famille(cle: str) -> tuple:
    return (1 if cle == NON_CLASSES else 0, cle_de_nom(libelle_famille(cle)), cle)


def _cle_exercice(cle: str) -> tuple:
    return (1, 0) if cle == SANS_DATE else (0, int(cle))


def _genres(pieces: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    compte: dict[str, int] = {}
    for p in pieces:
        compte[p["genre"]] = compte.get(p["genre"], 0) + 1
    return compte


def construire_arbre(rows: Iterable[Mapping[str, Any]], famille: str = "", exercice: str = "",
                     refus: Mapping[str, str] | None = None, *, tri: Tri = TRI_PAR_DEFAUT, citations: Any = None,
                     resultats: Iterable[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    from .libelles_diffusion import signaux_de_la_piece

    groupes: dict[str, dict[str, list[dict[str, Any]]]] = {cle: {} for cle in FAMILLES}
    lignes = list(rows)
    vues: dict[str, dict[str, Any]] = {}
    pas_encore_lus = quelques_mots = 0
    for rang, row in enumerate(lignes):
        cites = citations.de(_texte(row, "doc_id")) if citations is not None else []
        vue = piece(row, rang, signaux_de_la_piece(dict(row), refus), cites)
        vues[vue["doc_id"]] = vue
        groupes.setdefault(famille_de(row), {}).setdefault(exercice_de(row), []).append(vue)
        attente = lecture_en_attente(row, refus)
        pas_encore_lus += bool(attente)
        quelques_mots += attente == QUELQUES_MOTS

    remplies = colonnes_remplies(vues.values())
    if vues and tri.actif and tri.colonne not in remplies:
        tri = TRI_PAR_DEFAUT
    ordre = sorted(groupes, key=_cle_famille)
    inconnues = [c for c in ordre if c.startswith(PREFIXE_INCONNUE)]
    famille = famille if famille in groupes else ""
    exercice = exercice if famille and exercice in groupes[famille] else ""
    familles = []
    for cle_f in ordre:
        exercices = [{
            "cle": cle_e, "libelle": libelle_exercice(cle_e), "n": len(groupes[cle_f][cle_e]),
            "href": adresse(cle_f, cle_e), "actif": cle_f == famille and cle_e == exercice,
            "genres": _genres(groupes[cle_f][cle_e]), "documents": groupes[cle_f][cle_e],
        } for cle_e in sorted(groupes[cle_f], key=_cle_exercice)]
        familles.append({
            "cle": cle_f,
            "libelle": libelle_famille(cle_f) + (
                " %d" % (inconnues.index(cle_f) + 1) if len(inconnues) > 1 and cle_f in inconnues else ""),
            "n": sum(e["n"] for e in exercices), "href": adresse(cle_f),
            "actif": cle_f == famille and not exercice, "ouverte": cle_f == famille,
            "a_classer": cle_f == NON_CLASSES, "exercices": exercices,
            "genres": _genres(d for e in exercices for d in e["documents"]),
        })

    ouverte = next((f for f in familles if f["ouverte"]), None)
    chemin = [{"libelle": "Documents", "href": adresse()}]
    if ouverte is not None:
        chemin.append({"libelle": ouverte["libelle"], "href": ouverte["href"]})
        if exercice:
            chemin.append({"libelle": libelle_exercice(exercice), "href": adresse(famille, exercice)})
    if resultats is not None:
        trouves = [vues[_texte(r, "doc_id")] for r in resultats if _texte(r, "doc_id") in vues]
        dossiers, pieces = [], trier(trouves, tri)
        n = len(trouves)
        recherche = {"n": n, "phrase": "Recherche dans tous les documents · %d résultat%s" % (n, "s" if n > 1 else "")}
    else:
        recherche = None
        if ouverte is None:
            dossiers = [{"libelle": f["libelle"], "href": f["href"], "vide": f["n"] == 0,
                         "compte": compte_de_dossier(f["genres"], True)} for f in familles]
            pieces = []
        elif not exercice:
            dossiers = [{"libelle": e["libelle"], "href": e["href"], "vide": False,
                         "compte": compte_de_dossier(e["genres"], False)} for e in ouverte["exercices"]]
            pieces = []
        else:
            dossiers = []
            pieces = trier(list(next(e for e in ouverte["exercices"] if e["cle"] == exercice)["documents"]), tri)
    vide = "" if dossiers or pieces else (AUCUN_TROUVE if recherche is not None else DOSSIER_VIDE)
    return {
        "total": len(lignes),
        "pas_encore_lus": pas_encore_lus,
        "phrase_a_lire": phrase_du_compte_a_lire(pas_encore_lus - quelques_mots, quelques_mots),
        "racine": {"href": adresse(), "actif": ouverte is None and resultats is None},
        "familles": familles,
        "chemin": chemin,
        "remonter": chemin[-2]["href"] if len(chemin) > 1 and resultats is None else "",
        "recherche": recherche,
        "dossiers": dossiers,
        "pieces": pieces,
        "vide": vide,
        "vide_cite": CELLULE_VIDE,
        "note_cite": citations.note if citations is not None else "",
        "tri": tri,
        "tetes": tetes(tri, remplies),
        "selection": {"famille": famille, "exercice": exercice},
    }


__all__ = ["A_CLASSER", "AUCUN_TROUVE", "COLONNES_TRIEES", "DOSSIER_VIDE", "ECRAN", "LIBELLES", "NON_CLASSES",
           "PREFIXE_INCONNUE", "SANS_DATE", "TRI_PAR_DEFAUT", "adresse", "construire_arbre", "exercice_de",
           "famille_de", "libelle_exercice", "libelle_famille"]
