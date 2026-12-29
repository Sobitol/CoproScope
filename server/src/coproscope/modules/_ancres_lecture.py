# -*- coding: utf-8 -*-
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from .ancres import acte as act
from .ancres import assemblee as asm
from .ancres import magasin
from .ancres import resolution as res
from .ancres import vocabulaire as v

ABSENT = "coffre_non_declare"

Lecture = tuple[asm.DocumentAssemblee, tuple[res.LigneResolution, ...]]


def lire_le_document(doc: dict[str, str], texte: str) -> Lecture | None:
    from ._resolutions_extraction import parse_resolutions
    from ._resolutions_registre import (
        NATURE_CONVOCATION, NATURE_PV, NATURE_PV_ISSUES_NON_LUES, nature_assemblee,
    )

    if not (texte or "").strip():
        return None
    role = {
        NATURE_PV: asm.ROLE_PROCES_VERBAL,
        NATURE_PV_ISSUES_NON_LUES: asm.ROLE_PROCES_VERBAL,
        NATURE_CONVOCATION: asm.ROLE_CONVOCATION,
    }.get(nature_assemblee(texte))
    if role is None:
        return None
    lues = parse_resolutions(texte)
    lignes = tuple(res.LigneResolution(int(r.numero), r.sous_numero or "", r.numerotation) for r in lues)
    numeros = sorted({str(r.numero) for r in lues}, key=int)
    document = asm.DocumentAssemblee(
        doc_id=(doc.get("doc_id") or "").strip(), role=role, date=(doc.get("suspected_date") or "").strip(),
        numeros=tuple(numeros))
    return document, lignes


def document_d_assemblee(doc: dict[str, str], texte: str) -> asm.DocumentAssemblee | None:
    lu = lire_le_document(doc, texte)
    return lu[0] if lu else None


def lire_les_documents(instance: Any, docs: Iterable[dict[str, str]] | None = None) -> tuple[list[Lecture], int]:
    from ..core.common import read_csv
    from ._resolutions_registre import _text_of

    if docs is None:
        _, docs = read_csv(instance.register("documents"))
    lus: list[Lecture] = []
    sans_role, vus = 0, set()
    for doc in docs:
        doc_id = (doc.get("doc_id") or "").strip()
        if not doc_id or doc_id in vus:
            continue
        vus.add(doc_id)
        lu = lire_le_document(doc, _text_of(instance, doc))
        if lu is None:
            sans_role += 1
        else:
            lus.append(lu)
    return lus, sans_role


def ancrer_les_resolutions(cx, lus: list[Lecture]) -> dict[str, Any]:
    rattachements: list[res.Rattachement] = []
    non_etablies: dict[str, int] = {}
    sans_assemblee = 0
    for document, lignes in lus:
        ligne = asm.ancre_du_document(cx, document.doc_id)
        if not ligne:
            sans_assemblee += 1
            continue
        faits, manques = res.ancrer_le_document(cx, document.doc_id, ligne["ancre"], lignes)
        rattachements.extend(faits)
        for raison, n in manques.items():
            non_etablies[raison] = non_etablies.get(raison, 0) + n
    resume = res.resume(rattachements, non_etablies)
    resume["documents_sans_assemblee"] = sans_assemblee
    return resume


def _registre_ag(instance: Any) -> list[dict[str, str]]:
    from ..core.common import read_csv

    try:
        chemin = Path(instance.register("ag"))
    except KeyError:
        return []
    return read_csv(chemin)[1] if chemin.exists() else []


def _table_resolutions(cx) -> list[dict[str, str]]:
    import sqlite3

    try:
        lignes = cx.execute(
            'SELECT resolution_id, ag_id, doc_id, numero, sous_numero FROM "resolutions"').fetchall()
    except sqlite3.OperationalError as erreur:
        if "no such table" in str(erreur):
            return []
        raise
    return [{cle: ("" if ligne[cle] is None else str(ligne[cle])) for cle in ligne.keys()} for ligne in lignes]


def declarer_les_libelles(cx, instance: Any) -> dict[str, int]:
    declares = sans_ancre = 0
    vus: set[tuple[str, str]] = set()
    for ligne in _registre_ag(instance) + _table_resolutions(cx):
        libelle, doc_id = (ligne.get("ag_id") or "").strip(), (ligne.get("doc_id") or "").strip()
        if not libelle or not doc_id or (libelle, doc_id) in vus:
            continue
        vus.add((libelle, doc_id))
        if asm.declarer_libelle(cx, doc_id, libelle):
            declares += 1
        else:
            sans_ancre += 1
    ambigus = sum(
        1 for libelle in {l for l, _ in vus}
        if len(magasin.ancres_de_l_ancien(cx, v.ANCIEN_AG_ID, libelle)) > 1)
    return {"libelles_lus": len(vus), "libelles_declares": declares, "libelles_sans_ancre": sans_ancre,
            "libelles_ambigus": ambigus}


def declarer_les_resolution_id(cx, lus: list[Lecture]) -> dict[str, int]:
    from ._resolutions_registre import resolution_id
    from .ancres import libelle

    declares = 0
    for document, lignes in lus:
        ag_id = libelle.ag_id_libelle(document.date, document.doc_id, repli=libelle.REPLI_DOC_ENTIER)
        for ligne in lignes:
            if ligne.numerotation == res.NUMEROTATION_DEDUITE:
                continue
            try:
                ancien = resolution_id(ag_id, ligne.numero, ligne.sous_numero)
            except ValueError:
                continue
            for ancre in res.ancres_du_numero(cx, document.doc_id, ligne.numero, ligne.sous_numero):
                if magasin.declarer_correspondance(cx, v.ANCIEN_RESOLUTION_ID, ancien, ancre):
                    declares += 1
    du_coffre = {ligne["resolution_id"] for ligne in _table_resolutions(cx) if ligne.get("resolution_id")}
    sans_ancre = sum(1 for ancien in du_coffre if not magasin.ancres_de_l_ancien(cx, v.ANCIEN_RESOLUTION_ID, ancien))
    return {"resolution_id_lus": len(du_coffre), "resolution_id_declares": declares, "resolution_id_sans_ancre": sans_ancre}


def _table_actes(cx) -> list[act.LigneActe]:
    import sqlite3

    try:
        lignes = cx.execute(
            'SELECT acte_id, etat, origine, doc_id, numero, sous_numero FROM "actes_autorisation"').fetchall()
    except sqlite3.OperationalError as erreur:
        if "no such table" in str(erreur):
            return []
        raise
    return [act.LigneActe(*(("" if ligne[cle] is None else str(ligne[cle]))
                            for cle in ("acte_id", "etat", "origine", "doc_id", "numero", "sous_numero")))
            for ligne in lignes]


def passage(instance: Any, run: Any = None) -> dict[str, Any]:
    with magasin.ouvrir(instance) as cx:
        if cx is None:
            return {ABSENT: True, "motifs_alerte": []}
        lus, sans_role = lire_les_documents(instance)
        assemblees = dict(asm.synthese(asm.rattacher(cx, [document for document, _ in lus]).values()))
        assemblees["documents_sans_role_lu"] = sans_role
        return {
            "assemblees": assemblees,
            "libelles": declarer_les_libelles(cx, instance),
            "resolutions": ancrer_les_resolutions(cx, lus),
            "resolution_id": declarer_les_resolution_id(cx, lus),
            "actes": act.ancrer(cx, _table_actes(cx)),
            "motifs_alerte": [],
        }
