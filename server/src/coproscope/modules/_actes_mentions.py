from __future__ import annotations

import sqlite3
from typing import Any

from ._actes_schema import TABLE_LIENS
from ._actes_store import connexion, lire_vue
from ._actes_vues import _LIEN_VIVANT


def actes_qui_mentionnent(instance: Any, doc_id: str) -> list[str]:
    ids = {str(a.get("acte_id") or "") for a in lire_vue(instance, "v_actes", [("document", "eq", doc_id)])}
    sql = (
        f"SELECT DISTINCT l.source_id FROM {TABLE_LIENS} l "
        f"WHERE l.source_kind = 'acte' AND l.doc_id = ? AND ({_LIEN_VIVANT})"
    )
    with connexion(instance) as cx:
        try:
            ids |= {str(ligne[0]) for ligne in cx.execute(sql, (doc_id,))}
        except sqlite3.OperationalError as exc:
            if "no such table" not in str(exc):
                raise
    ids.discard("")
    return sorted(ids)
