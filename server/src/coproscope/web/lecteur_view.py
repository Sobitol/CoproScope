# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

from ..core.common import InstanceConfig, read_csv
from ..modules import lecteur_etat
from . import lecteur_bandeau
from ._controle_gouvernance_acces_piece import (
    COLONNES_A_BULLES,
    chemin_de_piece,
    chemin_pour_sujet,
    citations_de,
    nom_de_piece,
)

HORS_REGISTRE = "hors_registre"

SANS_NOM = "Pièce sans nature ni date reconnues"

PIECE_DE_LA_DECISION = "Pièce d'où CoproScope a tiré la décision"

CONSEILS: dict[str, str] = {
    "fichier_absent": (
        "Il a peut-être été déplacé ou supprimé en dehors de CoproScope. "
        "Une fois le fichier remis à sa place, la pièce se rouvrira ici."
    ),
    "hors_inventaire": "CoproScope ne montre que les pièces rangées dans le dossier des pièces de la copropriété.",
    "protege": (
        "CoproScope ne peut pas en montrer les pages. Avec son mot de passe, "
        "le lecteur PDF de votre ordinateur l'ouvrira."
    ),
    "abime": "Demandez-en une nouvelle copie à la personne qui vous l'a transmis.",
    "vide": "Demandez-en une nouvelle copie à la personne qui vous l'a transmis.",
    "sans_pages": (
        "CoproScope ne sait pas encore montrer ce type de fichier. Il s'ouvre sur votre ordinateur, "
        "hors de CoproScope ; pour le lire ici, il en faut une version PDF."
    ),
    "moteur_absent": "C'est un défaut d'installation de CoproScope, pas de la pièce : aucune pièce ne peut s'afficher sur ce poste.",
    "zone_restreinte": "CoproScope ne montre pas les pièces de cette zone.",
    HORS_REGISTRE: "Le contrôle désigne cette pièce, mais elle n'a pas été trouvée parmi les documents de la copropriété.",
}
MOTIF_HORS_REGISTRE = "Aucun document n'est classé sous cette référence."
MOTIF_PAR_DEFAUT = "Cette pièce ne s'affiche pas."

NIVEAUX: tuple[str, ...] = (
    "page_demandee",
    "page_citee",
    "page_hors_bornes",
    "sans_page_notee",
    "piece_non_citee",
    "premiere_page",
)


def construire(instance: InstanceConfig, params: Any) -> dict[str, Any]:
    params = params or {}
    sujet_kind, sujet_id = _lire_sujet(str(params.get("sujet") or ""))
    demandee = str(params.get("piece") or "").strip()
    page = str(params.get("page") or "").strip()

    decision = _decision(instance, sujet_id) if sujet_kind == "acte" else None
    citations = _citations(decision) if decision else []
    registre = _registre(instance)

    identifiants = _distincts([*(c["doc_id"] for c in citations), demandee])
    active = demandee or (identifiants[0] if identifiants else "")
    noms = _nommer(identifiants, registre)

    def chemin(doc_id: str, numero: str = "") -> str:
        brut = chemin_de_piece(doc_id, numero)
        return chemin_pour_sujet(brut, "acte", sujet_id) if decision else brut

    etats = {
        doc_id: _etat(instance, doc_id, registre, avec_pages=doc_id == active) for doc_id in identifiants
    }
    piece = _piece(instance, etats[active], noms[active], registre.get(active), page, citations) if active else None
    toutes = _sources(decision, noms, chemin, piece, active) if decision else []
    return {
        "genre": "decision" if decision else "document",
        "sujet": sujet_id if decision else "",
        "titre": _titre(decision, piece),
        "sous_titre": _sous_titre(decision, sujet_kind, sujet_id),
        "sources": [s for s in toutes if not _est_regroupee(s)],
        "groupes": _groupes(toutes),
        "piece_de_la_decision": _piece_de_la_decision(decision, noms, chemin, piece, active) if decision else None,
        "bandeau": lecteur_bandeau.construire(instance, active, registre.get(active), noms[active])
        if active and not decision else None,
        "onglets": [
            {
                "libelle": noms[doc_id],
                "href": chemin(doc_id),
                "actif": doc_id == active,
                "resiste": etats[doc_id]["etat"] != lecteur_etat.ETAT_AFFICHABLE,
            }
            for doc_id in identifiants
        ],
        "piece": piece,
    }


def _lire_sujet(brut: str) -> tuple[str, str]:
    genre, _, identifiant = brut.partition(":")
    return (genre.strip(), identifiant.strip()) if identifiant.strip() else ("", "")


def _decision(instance: InstanceConfig, acte_id: str) -> dict[str, Any] | None:
    from ..modules import actes_autorisation as A
    from ._controle_gouvernance_source import construire_lignes

    if not acte_id:
        return None
    lignes = construire_lignes(A.matrice(instance, [("acte", "eq", acte_id)]), [], [])
    return lignes[0] if lignes else None


def _citations(decision: dict[str, Any]) -> list[dict[str, str]]:
    trouvees = []
    for citation in citations_de(decision):
        trouvees.append(
            {
                "doc_id": str(citation.get("doc_id") or "").strip(),
                "page": _page_de(citation),
                "quoi": str(citation.get("quoi") or "") or "Pièce de la décision",
            }
        )
    doc_id = str(decision.get("doc_id") or "").strip()
    if doc_id and all(c["doc_id"] != doc_id for c in trouvees):
        trouvees.insert(0, {"doc_id": doc_id, "page": "", "quoi": PIECE_DE_LA_DECISION})
    return trouvees


def _page_de(citation: dict[str, Any]) -> str:
    requete = parse_qs(urlsplit(str(citation.get("href") or "")).query)
    return (requete.get("page") or [""])[0].strip()


MOT_NON_EXIGES = "Non exigés ici"
MOT_MANQUANTES = "Sources manquantes"

REGROUPES: tuple[tuple[str, str], ...] = (("manquante", MOT_MANQUANTES), ("non_applicable", MOT_NON_EXIGES))


def _est_regroupee(source: dict[str, Any]) -> bool:
    return source["statut"] in dict(REGROUPES) and not source["href"]


def _groupes(toutes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groupes = []
    for statut, mot in REGROUPES:
        cases = [s for s in toutes if _est_regroupee(s) and s["statut"] == statut]
        if cases:
            groupes.append({"statut": statut, "mot": mot, "cases": cases})
    return groupes


def _courant(piece: dict[str, Any] | None, active: str, doc_id: str, page: str) -> bool:
    return bool(piece) and piece["affichable"] and doc_id == active and page == str(piece["arrivee"])


def _sources(
    decision: dict[str, Any],
    noms: dict[str, str],
    chemin: Any,
    piece: dict[str, Any] | None,
    active: str,
) -> list[dict[str, Any]]:
    lignes: list[dict[str, Any]] = []
    for colonne in COLONNES_A_BULLES:
        for bulle in decision.get(colonne) or ():
            for candidate in [bulle, *(bulle.get("sous") or ())]:
                citation = candidate.get("citation") or {}
                doc_id = str(citation.get("doc_id") or "").strip()
                page = _page_de(citation)
                lignes.append(
                    {
                        "quoi": str(candidate.get("texte") or ""),
                        "statut": str(candidate.get("statut") or ""),
                        "statut_libelle": str(candidate["statut_libelle"]),
                        "sous": candidate is not bulle,
                        "ou": noms.get(doc_id, SANS_NOM) if doc_id else "",
                        "page": page,
                        "href": chemin(doc_id, page) if doc_id else "",
                        "courant": bool(doc_id) and _courant(piece, active, doc_id, page),
                    }
                )
    return lignes


def _piece_de_la_decision(
    decision: dict[str, Any],
    noms: dict[str, str],
    chemin: Any,
    piece: dict[str, Any] | None,
    active: str,
) -> dict[str, Any] | None:
    doc_id = str(decision.get("doc_id") or "").strip()
    if not doc_id:
        return None
    return {
        "quoi": PIECE_DE_LA_DECISION,
        "ou": noms.get(doc_id, SANS_NOM),
        "page": "",
        "href": chemin(doc_id, ""),
        "courant": _courant(piece, active, doc_id, ""),
    }


def _titre(decision: dict[str, Any] | None, piece: dict[str, Any] | None) -> str:
    if decision:
        return " — ".join(x for x in (str(decision.get("titre") or "Décision"), str(decision.get("objet") or "")) if x)
    return piece["libelle"] if piece else "Lecteur de pièces"


def _sous_titre(decision: dict[str, Any] | None, sujet_kind: str, sujet_id: str) -> str:
    if decision:
        return str(decision.get("source") or "")
    if sujet_kind == "acte" and sujet_id:
        return "La décision demandée n'a pas été retrouvée : la pièce s'ouvre seule."
    return ""


def _registre(instance: InstanceConfig) -> dict[str, dict[str, str]]:
    try:
        _, lignes = read_csv(instance.register("documents"))
    except KeyError:
        return {}
    registre: dict[str, dict[str, str]] = {}
    for ligne in lignes:
        registre.setdefault(str(ligne.get("doc_id") or ""), ligne)
    return registre


def _distincts(valeurs: list[str]) -> list[str]:
    vus: list[str] = []
    for valeur in valeurs:
        if valeur and valeur not in vus:
            vus.append(valeur)
    return vus


def _nommer(identifiants: list[str], registre: dict[str, dict[str, str]]) -> dict[str, str]:
    bruts = {doc_id: nom_de_piece(registre.get(doc_id)) or SANS_NOM for doc_id in identifiants}
    noms: dict[str, str] = {}
    for doc_id, nom in bruts.items():
        homonymes = [autre for autre, autre_nom in bruts.items() if autre_nom == nom]
        noms[doc_id] = f"{nom} ({homonymes.index(doc_id) + 1})" if len(homonymes) > 1 else nom
    return noms


def _etat(instance: InstanceConfig, doc_id: str, registre: dict[str, dict[str, str]], *, avec_pages: bool) -> dict[str, Any]:
    vide = {"doc_id": doc_id, "etat": HORS_REGISTRE, "raison": HORS_REGISTRE, "motif": MOTIF_HORS_REGISTRE,
            "empreinte": "", "pages": (), "nombre": 0, "pages_connues": 0}
    if doc_id not in registre:
        return vide
    try:
        lecture = lecteur_etat.decrire(instance, doc_id, avec_pages=avec_pages)
    except lecteur_etat.PieceInconnue:
        return vide
    return {
        "doc_id": doc_id,
        "etat": lecture.etat,
        "raison": lecture.raison,
        "motif": lecture.motif,
        "empreinte": lecture.empreinte,
        "pages": lecture.pages,
        "nombre": lecture.nombre_de_pages,
        "pages_connues": lecture.pages_connues,
    }


def _piece(
    instance: InstanceConfig,
    etat: dict[str, Any],
    nom: str,
    ligne: dict[str, str] | None,
    page: str,
    citations: list[dict[str, str]],
) -> dict[str, Any]:
    doc_id = etat["doc_id"]
    affichable = etat["etat"] == lecteur_etat.ETAT_AFFICHABLE
    nombre = int(etat["nombre"])
    ici = [citation for citation in citations if citation["doc_id"] == doc_id]
    citees: dict[int, list[str]] = {}
    hors_bornes: list[int] = []
    for citation in ici:
        numero = _page_notee(citation["page"])
        if numero is None:
            continue
        if 1 <= numero <= nombre:
            citees.setdefault(numero, []).append(citation["quoi"])
        else:
            hors_bornes.append(numero)

    arrivee, ecart, niveau = 1, "", "premiere_page"
    if affichable and page:
        from .document_viewer import page_d_ouverture

        ouverte, ecart = page_d_ouverture(page, nombre)
        arrivee, niveau = int(ouverte), ("premiere_page" if ecart else "page_demandee")
    elif affichable and citees:
        arrivee, niveau = min(citees), "page_citee"
    elif hors_bornes:
        niveau = "page_hors_bornes"
    elif ici:
        niveau = "sans_page_notee"
    elif citations:
        niveau = "piece_non_citee"

    texte_href = (
        "/documents/" + quote(doc_id, safe="")
        if ligne is not None and not affichable and _la_fiche_montre_le_texte(instance, ligne) else ""
    )
    return {
        "libelle": nom,
        "affichable": affichable,
        "titre_de_carte": (etat["motif"] or MOTIF_PAR_DEFAUT).rstrip("."),
        "conseil": CONSEILS.get(etat["raison"], ""),
        "empreinte": etat["empreinte"],
        "pages": [
            {
                "n": p.numero,
                "largeur": round(p.largeur, 2),
                "hauteur": round(p.hauteur, 2),
                "citee": p.numero in citees,
                "cite_par": ", ".join(_distincts(citees.get(p.numero, []))),
                "proche": abs(p.numero - arrivee) <= 1,
                "src": _image(doc_id, p.numero, lecteur_etat.ECHELLE_PAR_DEFAUT),
                "srcset": ", ".join(
                    f"{_image(doc_id, p.numero, e)} {max(1, round(p.largeur * e))}w" for e in lecteur_etat.ECHELLES
                ),
            }
            for p in etat["pages"]
        ],
        "nombre": nombre,
        "pages_connues": 0 if etat["raison"] == "sans_pages" else etat["pages_connues"],
        "arrivee": arrivee,
        "niveau": niveau,
        "ecart": ecart,
        "hors_bornes": hors_bornes[0] if hors_bornes else 0,
        "texte_href": texte_href,
        "nulle_part": ligne is not None and not affichable and not texte_href,
    }


def _page_notee(texte: str) -> int | None:
    return int(texte) if re.fullmatch(r"[0-9]{1,6}", texte or "") else None


def _la_fiche_montre_le_texte(instance: InstanceConfig, ligne: dict[str, str]) -> bool:
    from .document_viewer import _build_preview

    return _build_preview(instance, ligne).get("kind") == "text"


def etat_pour_la_fiche(instance: InstanceConfig, doc_id: str) -> dict[str, Any]:
    try:
        lecture = lecteur_etat.decrire(instance, doc_id, avec_pages=False)
    except lecteur_etat.PieceInconnue:
        return {"affichable": False, "motif": MOTIF_HORS_REGISTRE}
    affichable = lecture.etat == lecteur_etat.ETAT_AFFICHABLE
    return {"affichable": affichable, "motif": "" if affichable else (lecture.motif or MOTIF_PAR_DEFAUT)}


def _image(doc_id: str, numero: int, echelle: float) -> str:
    return f"/documents/{quote(doc_id, safe='')}/page?n={numero}&echelle={echelle}"


__all__ = ["CONSEILS", "HORS_REGISTRE", "MOT_MANQUANTES", "MOT_NON_EXIGES", "NIVEAUX", "REGROUPES", "PIECE_DE_LA_DECISION", "SANS_NOM", "construire", "etat_pour_la_fiche"]
