from __future__ import annotations

import re
from typing import Any, Iterable

__all__ = [
    "NATURE_RESOLUTION",
    "assemblees_sans_date_lue",
    "copies_concurrentes",
    "date_lue",
]

NATURE_RESOLUTION = "RESOLUTION_AG"

AG_DATE_RE = re.compile(r"^AG-\d{4}-\d{2}-\d{2}$")


def date_lue(ag_id: str) -> bool:
    return bool(AG_DATE_RE.match(str(ag_id or "")))


def assemblees_sans_date_lue(actes: Iterable[dict[str, Any]]) -> list[str]:
    return sorted(
        {
            str(a.get("ag_id") or "")
            for a in actes
            if a.get("ag_id") and not date_lue(str(a["ag_id"]))
        }
    )


def _rang(acte: dict[str, Any]) -> str:
    numero = str(acte.get("numero") or "").strip()
    sous = str(acte.get("sous_numero") or "").strip()
    if not numero:
        return ""
    return f"{numero}.{sous}" if sous else numero


def copies_concurrentes(
    actes: Iterable[dict[str, Any]],
) -> dict[str, list[dict[str, str]]]:
    par_rang: dict[str, list[dict[str, Any]]] = {}
    for acte in actes:
        if str(acte.get("nature") or "") != NATURE_RESOLUTION:
            continue
        rang = _rang(acte)
        if not rang:
            continue
        par_rang.setdefault(rang, []).append(acte)

    concurrents: dict[str, list[dict[str, str]]] = {}
    for membres in par_rang.values():
        assemblees = {str(m.get("ag_id") or "") for m in membres}
        if len(assemblees) < 2:
            continue
        if all(date_lue(ag) for ag in assemblees):
            continue
        for membre in membres:
            autres = [
                {
                    "acte_id": str(m.get("acte_id") or ""),
                    "doc_id": str(m.get("doc_id") or ""),
                    "ag_id": str(m.get("ag_id") or ""),
                    "resultat": str(m.get("resultat") or ""),
                    "date_effet": str(m.get("date_effet") or ""),
                    "date_lue": date_lue(str(m.get("ag_id") or "")),
                }
                for m in membres
                if m.get("acte_id") != membre.get("acte_id")
            ]
            if autres:
                concurrents[str(membre.get("acte_id") or "")] = autres
    return concurrents
