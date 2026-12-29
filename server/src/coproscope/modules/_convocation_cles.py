from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from ..vault import gouvernance_store
from ._convocation_motifs import (
    CONVOCATION_FIELDS,
    DECLARATION_FIELDS,
    DEVIS_CITE_FIELDS,
    ORIGINE_CORRIGE,
)
from ._convocation_store import TABLES

PREFIXE = "CONV-"

COLONNES = {
    "convocations": CONVOCATION_FIELDS,
    "devis_cites": DEVIS_CITE_FIELDS,
    "declarations_ag": DECLARATION_FIELDS,
}

CHAMPS_DECISIFS = ("text_path", "suspected_date")


def convocation_id(doc_id: str) -> str:
    return f"{PREFIXE}{(doc_id or '').strip()}"


def devis_cite_id(convocation: str, numero: int, sous_numero: int) -> str:
    return f"{convocation}-D{int(numero):03d}-{int(sous_numero):02d}"


SUFFIXE_DEVIS = re.compile(r"-D\d{3,}-\d{2,}$")


def une_ligne_par_document(
    lignes: Iterable[dict[str, str]],
) -> tuple[list[dict[str, str]], list[str]]:
    lignes = list(lignes)
    groupes: dict[str, list[dict[str, str]]] = {}
    for ligne in lignes:
        doc_id = (ligne.get("doc_id") or "").strip()
        if doc_id:
            groupes.setdefault(doc_id, []).append(ligne)
    retenues = {
        doc_id: next((l for l in groupe if (l.get("text_path") or "").strip()), groupe[0])
        for doc_id, groupe in groupes.items()
    }
    ambigus = sorted(
        doc_id
        for doc_id, groupe in groupes.items()
        if len(groupe) > 1
        and any(len({(l.get(champ) or "").strip() for l in groupe}) > 1 for champ in CHAMPS_DECISIFS)
    )
    gardees = [
        ligne
        for ligne in lignes
        if not (ligne.get("doc_id") or "").strip()
        or retenues[(ligne.get("doc_id") or "").strip()] is ligne
    ]
    return gardees, ambigus


def cle_attendue(table: str, ligne: dict[str, str]) -> str | None:
    nouvelle = convocation_id(ligne.get("doc_id", ""))
    if table == "convocations":
        return nouvelle
    cle = ligne.get(TABLES[table][0][0]) or ""
    ancienne = ligne.get("convocation_id") or ""
    if not ancienne or not cle.startswith(ancienne + "-"):
        return None
    return nouvelle + cle[len(ancienne):]


def _date_de_l_ancienne_cle(ligne: dict[str, str]) -> str:
    ancienne = ligne.get("convocation_id") or ""
    porte = ancienne[len(PREFIXE):] if ancienne.startswith(PREFIXE) else ""
    if not porte or porte == (ligne.get("doc_id") or "").strip():
        return ""
    return porte[:10]


def passer_a_la_cle_du_document(
    instance: Any, *, relus: Iterable[str], tout: bool = False
) -> dict[str, dict[str, int]]:
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return {}
    if not chemin.exists():
        return {}
    relus = set(relus)
    bilan: dict[str, dict[str, int]] = {}
    with gouvernance_store.connexion(instance) as cx:
        presentes = [
            (table, cles)
            for table, (cles, _) in TABLES.items()
            if cx.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
            ).fetchone()
        ]
        for table, cles in presentes:
            gouvernance_store.ensure_schema(cx, COLONNES[table], table=table, cles=cles)
        with cx:
            for table, cles in presentes:
                bilan[table] = _passer_une_table(cx, table, cles[0], relus, tout)
    return bilan


def _passer_une_table(cx, table: str, colonne: str, relus: set[str], tout: bool) -> dict[str, int]:
    compte = dict.fromkeys(
        ("lues", "deja_a_la_cle", "derivees_jetees", "dont_sans_relecture",
         "corrections_reclees", "corrections_gardees"),
        0,
    )
    lignes = [dict(row) for row in cx.execute(f'SELECT rowid AS _rang, * FROM "{table}" ORDER BY rowid')]
    for ligne in lignes:
        compte["lues"] += 1
        attendue = cle_attendue(table, ligne)
        if ligne.get("origine") != ORIGINE_CORRIGE:
            if not tout and attendue == ligne.get(colonne):
                compte["deja_a_la_cle"] += 1
                continue
            cx.execute(f'DELETE FROM "{table}" WHERE rowid = ?', (ligne["_rang"],))
            compte["derivees_jetees"] += 1
            if (ligne.get("doc_id") or "") not in relus:
                compte["dont_sans_relecture"] += 1
            continue
        if attendue == ligne.get(colonne):
            compte["deja_a_la_cle"] += 1
            continue
        occupee = attendue is not None and cx.execute(
            f'SELECT 1 FROM "{table}" WHERE "{colonne}" = ? AND origine = ?',
            (attendue, ORIGINE_CORRIGE),
        ).fetchone()
        if attendue is None or occupee:
            compte["corrections_gardees"] += 1
            continue
        valeurs = {colonne: attendue, "convocation_id": convocation_id(ligne.get("doc_id", ""))}
        if table == "devis_cites" and not (ligne.get("ag_date") or "").strip():
            valeurs["ag_date"] = _date_de_l_ancienne_cle(ligne)
        affectations = ", ".join(f'"{nom}" = ?' for nom in valeurs)
        cx.execute(
            f'UPDATE "{table}" SET {affectations} WHERE rowid = ?',
            (*valeurs.values(), ligne["_rang"]),
        )
        compte["corrections_reclees"] += 1
    return compte
