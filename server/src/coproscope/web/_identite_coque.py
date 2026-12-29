from __future__ import annotations

from typing import Any

SANS_INSTANCE = {"id": "FICTIF", "name": "Copropriete FICTIVE", "root": ""}


def identite_coque(instance: Any | None, year: int) -> dict[str, Any]:
    if instance is None:
        return {**SANS_INSTANCE, "year": year}

    def lire(nom: str) -> str:
        valeur = getattr(instance, nom, None)
        if valeur is None and isinstance(instance, dict):
            valeur = instance.get(nom)
        return str(valeur) if valeur else ""

    nom = lire("display_name")
    if not nom:
        return {**SANS_INSTANCE, "year": year}

    return {
        "id": lire("instance_id") or SANS_INSTANCE["id"],
        "name": nom,
        "root": "",
        "year": year,
    }
