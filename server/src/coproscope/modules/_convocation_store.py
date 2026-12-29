from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from ..vault import gouvernance_store
from ..vault.gouvernance_store import (
    GouvernanceStoreIndisponible,
    store_path,
)

TABLES: dict[str, tuple[tuple[str, ...], str]] = {
    "convocations": (
        ("convocation_id", "origine"),
        "ag_date DESC, convocation_id",
    ),
    "devis_cites": (
        ("devis_cite_id", "origine"),
        "convocation_id, CAST(numero AS INTEGER), CAST(sous_numero AS INTEGER)",
    ),
    "declarations_ag": (
        ("declaration_id", "origine"),
        "convocation_id, declaration_id",
    ),
}


def _verifier(table: str) -> tuple[tuple[str, ...], str]:
    if table not in TABLES:
        raise ValueError(f"Table inconnue pour le lot convocations: {table}")
    return TABLES[table]


def lire(instance: Any, table: str) -> list[dict[str, str]]:
    _, ordre = _verifier(table)
    return gouvernance_store.lire(instance, table=table, ordre=ordre)


def remplacer_pour_documents(
    instance: Any,
    table: str,
    colonnes: Sequence[str],
    lignes: Iterable[dict[str, str]],
    doc_ids: Sequence[str],
) -> int:
    cles, _ = _verifier(table)
    return gouvernance_store.remplacer_pour_documents(
        instance, colonnes, lignes, doc_ids, table=table, cles=cles
    )
