# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Sequence

from . import magasin as m
from . import vocabulaire as v

NUMEROTATION_DEDUITE = "deduite"
RAISON_DEDUIT = "numero_deduit"


@dataclass(frozen=True)
class LigneResolution:

    numero: int
    sous_numero: str = ""
    numerotation: str = "lue"


@dataclass(frozen=True)
class Rattachement:
    doc_id: str
    ligne_source: str
    ancre: str
    issue: str
    raison: str


def cle_de_resolution(ancre_assemblee: str, numero: int | str, sous_numero: str = "") -> str:
    return f"{ancre_assemblee}|{numero}|{sous_numero or ''}"


def ligne_de_source(numero: int | str, sous_numero: str = "", occurrence: int = 0) -> str:
    base = f"{numero}|{sous_numero or ''}"
    return f"{base}#{occurrence}" if occurrence else base


def ancrer_le_document(
    cx: sqlite3.Connection, doc_id: str, ancre_assemblee: str, lignes: Sequence[LigneResolution],
) -> tuple[list[Rattachement], dict[str, int]]:
    non_etablies: dict[str, int] = {}
    lues = []
    for ligne in lignes:
        if ligne.numerotation == NUMEROTATION_DEDUITE or ligne.numero is None:
            non_etablies[RAISON_DEDUIT] = non_etablies.get(RAISON_DEDUIT, 0) + 1
        else:
            lues.append(ligne)
    par_cle: dict[tuple[int, str], int] = {}
    for ligne in lues:
        cle = (int(ligne.numero), ligne.sous_numero or "")
        par_cle[cle] = par_cle.get(cle, 0) + 1
    vues: dict[tuple[int, str], int] = {}
    rendus: list[Rattachement] = []
    for ligne in lues:
        cle = (int(ligne.numero), ligne.sous_numero or "")
        vues[cle] = vues.get(cle, 0) + 1
        disputee = par_cle[cle] > 1
        occurrence = vues[cle] if disputee else 0
        cle_objet = cle_de_resolution(ancre_assemblee, *cle) + (f"#{occurrence}" if disputee else "")
        source = ligne_de_source(*cle, occurrence=occurrence)
        existe_deja = bool(m.objet_de_la_cle(cx, v.GENRE_RESOLUTION, cle_objet))
        if disputee:
            issue, raison, provenance = v.ISSUE_REFUSEE, "cle_disputee_dans_le_document", v.PROVENANCE_LUE
        elif existe_deja:
            issue, raison, provenance = v.ISSUE_RATTACHEE, "concordance", v.PROVENANCE_RATTACHEE
        else:
            issue, raison, provenance = v.ISSUE_NEUVE, "premiere_lecture", v.PROVENANCE_LUE
        ecrit = m.donner_ancre(
            cx, genre_source=v.GENRE_SOURCE_DOCUMENT, source=doc_id, ligne_source=source,
            genre_objet=v.GENRE_RESOLUTION, cle=cle_objet, attribut=f"{cle[0]}.{cle[1]}" if cle[1] else str(cle[0]),
            provenance=provenance, issue=issue, raison=raison, preuve=f"assemblee={ancre_assemblee}")
        rendus.append(Rattachement(
            doc_id, source, ecrit.ancre,
            ecrit.ligne.get("issue", issue) if not ecrit.source_ecrite else issue,
            ecrit.ligne.get("raison", raison) if not ecrit.source_ecrite else raison))
    return rendus, non_etablies


def ancres_du_numero(cx: sqlite3.Connection, doc_id: str, numero: int | str, sous_numero: str = "") -> list[str]:
    base = ligne_de_source(numero, sous_numero)
    lignes = m.lire_source(cx, v.GENRE_SOURCE_DOCUMENT, doc_id, base, v.GENRE_RESOLUTION)
    if lignes:
        return [lignes["ancre"]]
    occurrences = cx.execute(
        'SELECT ancre, ligne_source FROM "ancres_sources" WHERE genre_source=? AND source=? AND genre_objet=? '
        "ORDER BY rowid", (v.GENRE_SOURCE_DOCUMENT, doc_id, v.GENRE_RESOLUTION)).fetchall()
    return [r[0] for r in occurrences if r[1].startswith(base + "#")]


def resume(rattachements: Sequence[Rattachement], non_etablies: dict[str, int]) -> dict[str, object]:
    return {
        "lignes": len(rattachements),
        "neuves": sum(1 for r in rattachements if r.issue == v.ISSUE_NEUVE),
        "rattachees": sum(1 for r in rattachements if r.issue == v.ISSUE_RATTACHEE),
        "refusees": sum(1 for r in rattachements if r.issue == v.ISSUE_REFUSEE),
        "non_etablies": dict(sorted(non_etablies.items())),
    }
