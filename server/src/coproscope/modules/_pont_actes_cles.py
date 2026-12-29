from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from ..vault import gouvernance_store
from ._actes_schema import TABLE_ACTES, TABLE_LIENS, TABLES, lien_id
from ._actes_vocabulaire import KIND_DEVIS_CITE
from ._convocation_cles import PREFIXE, SUFFIXE_DEVIS, convocation_id
from ._pont_actes_source import Candidat

ORIGINE_HUMAINE = gouvernance_store.ORIGINE_CORRIGE


@dataclass
class Groupe:

    candidat: Candidat
    acte: dict[str, str]
    attributs: list[dict[str, str]] = field(default_factory=list)
    liens: list[dict[str, str]] = field(default_factory=list)


def _cle(ligne: dict[str, str], colonnes: Iterable[str]) -> tuple[str, ...]:
    return tuple(str(ligne.get(nom, "") or "") for nom in colonnes)


def _refus(table: str, lignes: list[dict[str, str]], colonnes, disputees) -> list[dict[str, Any]]:
    return [
        {
            "table": table,
            "cle": "|".join(cle),
            "lignes": nombre,
            "documents": sorted({l.get("doc_id", "") for l in lignes if _cle(l, colonnes) == cle}),
        }
        for cle, nombre in sorted(disputees.items())
    ]


def refuser_les_actes_disputes(groupes: list[Groupe]) -> tuple[list[Groupe], list[dict[str, Any]]]:
    colonnes = TABLES[TABLE_ACTES][1]
    actes = [g.acte for g in groupes]
    disputees = gouvernance_store.collisions_de_cle(actes, colonnes)
    if not disputees:
        return list(groupes), []
    gardes = [g for g in groupes if _cle(g.acte, colonnes) not in disputees]
    return gardes, _refus(TABLE_ACTES, actes, colonnes, disputees)


def refuser_les_lignes_disputees(
    table: str, lignes: list[dict[str, str]]
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    colonnes = TABLES[table][1]
    disputees = gouvernance_store.collisions_de_cle(lignes, colonnes)
    if not disputees:
        return lignes, []
    gardees = [l for l in lignes if _cle(l, colonnes) not in disputees]
    return gardees, _refus(table, lignes, colonnes, disputees)


def equivalent(table: str, ligne: dict[str, str]) -> tuple[str, ...]:
    if table == TABLE_ACTES:
        return (ligne.get("acte_id", ""), ligne.get("etat", ""))
    return (ligne.get("source_id", ""), ligne.get("relation", ""), ligne.get("provenance", ""))


def reference_de_devis(table: str, ligne: dict[str, str]) -> str | None:
    if table == TABLE_LIENS:
        cible = (ligne.get("target_id") or "").strip()
        return cible if ligne.get("target_kind") == KIND_DEVIS_CITE and cible else None
    reference = (ligne.get("resolution_id") or "").strip()
    return reference if reference.startswith(PREFIXE) else None


def candidats(reference: str, doc_id: str, devis: dict[str, dict[str, str]]) -> list[str]:
    suffixe = SUFFIXE_DEVIS.search(reference)
    if not suffixe:
        return []
    if doc_id:
        cle = convocation_id(doc_id) + suffixe.group(0)
        return [cle] if cle in devis else []
    date = reference[len(PREFIXE):suffixe.start()][:10] if reference.startswith(PREFIXE) else ""
    return sorted(
        cle for cle, ligne in devis.items()
        if date and cle.endswith(suffixe.group(0)) and (ligne.get("ag_date") or "")[:10] == date
    )


def rattacher_les_references_de_devis(
    instance: Any, *, relus: Iterable[str], produits: Iterable[tuple[str, ...]] = (),
    relus_ailleurs: Iterable[str] = (),
) -> tuple[dict[str, dict[str, int]], list[dict[str, Any]], set[str]]:
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return {}, [], set()
    if not chemin.exists():
        return {}, [], set()
    devis = {
        l["devis_cite_id"]: l
        for l in gouvernance_store.lire(instance, table="devis_cites", ordre="devis_cite_id")
        if l.get("devis_cite_id")
    }
    contexte = {"devis": devis, "relus": set(relus) | set(relus_ailleurs), "produits": set(produits),
                "touches": set()}
    bilan: dict[str, dict[str, int]] = {}
    nommees: list[dict[str, Any]] = []
    with gouvernance_store.connexion(instance) as cx, cx:
        for table in (TABLE_ACTES, TABLE_LIENS):
            if cx.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
            ).fetchone():
                bilan[table] = _passer(cx, table, contexte, nommees)
    return bilan, nommees, contexte["touches"]


def _passer(cx, table, contexte, nommees) -> dict[str, int]:
    devis = contexte["devis"]
    compte = dict.fromkeys(
        ("lues", "visent_un_devis", "a_jour", "derivees_jetees", "dont_apres_relecture",
         "dont_sans_relecture", "humaines_rattachees", "humaines_nommees"),
        0,
    )
    for ligne in [dict(r) for r in cx.execute(f'SELECT rowid AS _rang, * FROM "{table}" ORDER BY rowid')]:
        compte["lues"] += 1
        reference = reference_de_devis(table, ligne)
        if reference is None:
            continue
        compte["visent_un_devis"] += 1
        if reference in devis:
            compte["a_jour"] += 1
            continue
        doc_id = (ligne.get("doc_id") or "").strip()
        if ligne.get("origine") != ORIGINE_HUMAINE:
            cx.execute(f'DELETE FROM "{table}" WHERE rowid = ?', (ligne["_rang"],))
            compte["derivees_jetees"] += 1
            if equivalent(table, ligne) not in contexte["produits"]:
                relu = doc_id in contexte["relus"]
                compte["dont_apres_relecture" if relu else "dont_sans_relecture"] += 1
            contexte["touches"].add(doc_id)
            continue
        raison = _rattacher(cx, table, ligne, candidats(reference, doc_id, devis))
        if raison:
            compte["humaines_nommees"] += 1
            cle = ligne.get("lien_id") if table == TABLE_LIENS else f"{ligne.get('acte_id')}|{ligne.get('etat')}"
            nommees.append({"table": table, "cle": cle, "reference": reference, "raison": raison})
        else:
            compte["humaines_rattachees"] += 1
    return compte


def _rattacher(cx, table: str, ligne: dict[str, str], trouves: list[str]) -> str:
    if len(trouves) != 1:
        return f"{len(trouves)} devis candidats: un humain doit dire lequel"
    nouvelle = trouves[0]
    if table == TABLE_ACTES:
        cx.execute(
            f'UPDATE "{table}" SET "resolution_id" = ? WHERE rowid = ?', (nouvelle, ligne["_rang"])
        )
        return ""
    nouvel_id = lien_id(
        ligne.get("source_kind", ""), ligne.get("source_id", ""), ligne.get("relation", ""),
        ligne.get("target_kind", ""), nouvelle, ligne.get("provenance", ""),
    )
    if cx.execute(
        f'SELECT 1 FROM "{table}" WHERE lien_id = ? AND origine = ?', (nouvel_id, ORIGINE_HUMAINE)
    ).fetchone():
        return "la cle neuve est deja portee par une autre ligne humaine"
    cx.execute(
        f'UPDATE "{table}" SET "target_id" = ?, "lien_id" = ? WHERE rowid = ?',
        (nouvelle, nouvel_id, ligne["_rang"]),
    )
    return ""
