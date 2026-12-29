# -*- coding: utf-8 -*-
from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable, Mapping

from ._controle_gouvernance_acces_piece import chemin_de_piece
from .libelles_explorateur import COLONNES, NON_ETABLI, libelle
from .tri_des_tableaux import CROISSANT, DECROISSANT, Tri

FORMATS_DE_MESSAGE = frozenset({"eml", "msg"})
FORMATS_DE_DOCUMENT = frozenset({
    "pdf", "txt", "md", "rtf", "doc", "docx", "odt", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "odp",
    "jpg", "jpeg", "png", "gif", "tif", "tiff", "bmp", "webp", "heic", "html", "htm", "xml", "json",
})

COLONNES_TRIEES: dict[str, str] = {
    "nom": "texte", "date": "date", "entree": "date", "recu": "date", "de": "texte", "cite": "texte",
}
COLONNES_VISIBLES = tuple(COLONNES)

_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def _texte(row: Mapping[str, Any], cle: str) -> str:
    return str(row.get(cle) or "").strip()


def genre_de(row: Mapping[str, Any]) -> str:
    extension = _texte(row, "extension").lower().lstrip(".")
    if extension in FORMATS_DE_MESSAGE:
        return "message"
    return "document" if extension in FORMATS_DE_DOCUMENT else "autre"


def _iso(valeur: str) -> str:
    trouve = _ISO.match(valeur)
    return trouve.group(0) if trouve else ""


def date_lisible(valeur: str) -> str:
    trouve = _ISO.match(valeur)
    return "%s/%s/%s" % (trouve.group(3), trouve.group(2), trouve.group(1)) if trouve else ""


def _reception_et_expediteur(row: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    from . import lecteur_bandeau as bandeau

    rendu = {}
    for colonne, valeur, absence in (("recu", bandeau._reception(row), bandeau.RECEPTION_ABSENTE),
                                     ("de", bandeau._expediteur(row), bandeau.EXPEDITEUR_ABSENT)):
        absent = valeur == absence
        rendu[colonne] = {"texte": NON_ETABLI if absent else valeur, "survol": valeur if absent else "",
                          "absent": absent, "libelle": libelle("colonne", colonne)}
    return rendu


def _cle_de_date_lisible(valeur: str) -> str:
    return "-".join(reversed(valeur.split("/")))


def cle_de_nom(texte: str) -> tuple:
    plie = "".join(c for c in unicodedata.normalize("NFKD", texte.casefold()) if not unicodedata.combining(c))
    return tuple((0, int(morceau), "") if morceau.isdigit() else (1, 0, morceau)
                 for morceau in re.split(r"(\d+)", plie) if morceau)


def titre_de(row: Mapping[str, Any], genre: str) -> str:
    date = date_lisible(_texte(row, "suspected_date"))
    nom = libelle("type", _texte(row, "document_type")) or libelle("genre", genre)
    return nom + (" du " + date if date else "")


def _pages(row: Mapping[str, Any]) -> str:
    texte = _texte(row, "page_count")
    if not texte.isdigit() or int(texte) == 0:
        return ""
    return "1 page" if int(texte) == 1 else "%s pages" % texte


def piece(row: Mapping[str, Any], rang: int, signaux: list[str], cites: list[dict[str, str]]) -> dict[str, Any]:
    genre = genre_de(row)
    titre = titre_de(row, genre)
    date_iso, entree_iso = _iso(_texte(row, "suspected_date")), _iso(_texte(row, "first_seen"))
    ligne2 = [libelle("genre", genre)] + ([_pages(row)] if _pages(row) else [])
    ligne2 += [" — ".join(signaux)] if signaux else []
    arrivee = _reception_et_expediteur(row)
    recu, de = arrivee["recu"], arrivee["de"]
    return {
        "doc_id": _texte(row, "doc_id"),
        "genre": genre,
        "titre": titre,
        "ligne2": " · ".join(ligne2),
        "date": date_lisible(date_iso) or "date non lue",
        "entree": date_lisible(entree_iso) or "entrée non datée",
        "cites": cites,
        "recu": recu,
        "de": de,
        "lecteur_href": chemin_de_piece(_texte(row, "doc_id")),
        "_cles": {"nom": cle_de_nom(titre), "date": date_iso or None, "entree": entree_iso or None,
                  "recu": None if recu["absent"] else _cle_de_date_lisible(recu["texte"]),
                  "de": None if de["absent"] else cle_de_nom(de["texte"]),
                  "cite": cle_de_nom(cites[0]["numero"]) if cites else None},
        "_rang": rang,
    }


def trier(pieces: list[dict[str, Any]], tri: Tri) -> list[dict[str, Any]]:
    if not tri.actif or tri.colonne not in COLONNES_TRIEES:
        return sorted(pieces, key=lambda p: p["_rang"])
    presentes = [p for p in pieces if p["_cles"][tri.colonne] is not None]
    manquantes = [p for p in pieces if p["_cles"][tri.colonne] is None]
    departage = lambda p: (p["_cles"]["nom"], p["_rang"])
    presentes.sort(key=departage)
    presentes.sort(key=lambda p: p["_cles"][tri.colonne], reverse=tri.sens == DECROISSANT)
    return presentes + sorted(manquantes, key=departage)


def colonnes_remplies(pieces: Iterable[Mapping[str, Any]]) -> set[str]:
    return {colonne for p in pieces for colonne, cle in p["_cles"].items() if cle is not None}


def tetes(tri: Tri, remplies: set[str]) -> list[dict[str, Any]]:
    rendu = []
    for colonne in COLONNES_VISIBLES:
        triable = colonne in COLONNES_TRIEES and colonne in remplies
        trie = triable and tri.actif and tri.colonne == colonne
        rendu.append({
            "cle": colonne,
            "libelle": libelle("colonne", colonne),
            "triable": triable,
            "aria_sort": ("ascending" if tri.sens == CROISSANT else "descending") if trie else "none",
            "fleche": ("▲" if tri.sens == CROISSANT else "▼") if trie else "",
            "sens": libelle("sens", "%s:%s" % (COLONNES_TRIEES.get(colonne, ""), tri.sens)) if trie else "",
        })
    return rendu
