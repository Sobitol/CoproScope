from __future__ import annotations

from typing import Any


CHAMP_CONSOMMATION = "accuse_rendu_le"


def lignes_accuse(manifest: dict[str, Any] | None) -> list[dict[str, str]]:

    if not manifest:
        return []
    fichiers = manifest.get("files")
    if not isinstance(fichiers, list):
        return []

    lignes: list[dict[str, str]] = []
    for rang, info in enumerate(fichiers, start=1):
        if not isinstance(info, dict):
            continue
        nom = str(info.get("original_name") or info.get("stored_name") or "").strip()
        if not nom:
            continue
        lignes.append({"rang": f"Fichier {rang}", "nom_depose": nom})
    return lignes


def servir_accuse(
    instance: Any,
    manifest: dict[str, Any] | None,
    *,
    depot_demande: str,
) -> list[dict[str, str]]:

    if not (depot_demande or "").strip():
        return []
    if not manifest:
        return []
    if str(manifest.get(CHAMP_CONSOMMATION) or "").strip():
        return []

    lignes = lignes_accuse(manifest)
    if not lignes:
        return []

    from .depot import now_iso, write_deposit_manifest

    try:
        manifest[CHAMP_CONSOMMATION] = now_iso()
        write_deposit_manifest(instance, manifest)
    except Exception:
        manifest.pop(CHAMP_CONSOMMATION, None)
        return []
    return lignes
