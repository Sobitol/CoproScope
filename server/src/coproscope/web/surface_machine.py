from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields, is_dataclass

SURFACE_DECLAREE = "resume_declare_v1"

NOTE_SURFACE = (
    "Resume declare. Cette route ne rend aucune valeur lue dans un registre: "
    "seulement les noms de branches et de tables du modele, ecrits par "
    "CoproScope, et des comptes. Voir web/surface_machine.py."
)


def _champ(noeud: object, nom: str) -> object:

    if isinstance(noeud, Mapping):
        return noeud.get(nom)
    if is_dataclass(noeud) and not isinstance(noeud, type):
        return getattr(noeud, nom, None)
    return None


def _enfants(noeud: object):

    if isinstance(noeud, Mapping):
        for cle, valeur in noeud.items():
            if isinstance(cle, str):
                yield f".{cle}", valeur
    elif isinstance(noeud, (list, tuple)):
        for valeur in noeud:
            yield "[]", valeur
    elif is_dataclass(noeud) and not isinstance(noeud, type):
        for champ in fields(noeud):
            yield f".{champ.name}", getattr(noeud, champ.name, None)


def _largeur(noeud: object) -> int:

    champs = _champ(noeud, "fields")
    if isinstance(champs, (list, tuple)) and champs:
        return len(champs)
    lignes = _champ(noeud, "rows")
    cles: set[str] = set()
    for ligne in lignes or []:
        if isinstance(ligne, Mapping):
            cles.update(cle for cle in ligne if isinstance(cle, str))
    return len(cles)


def _recense_tables(noeud: object, chemin: str, trouve: dict[str, dict[str, int]]) -> None:

    lignes = _champ(noeud, "rows")
    if isinstance(lignes, (list, tuple)):
        trouve[chemin or "(racine)"] = {
            "lignes": len(lignes),
            "colonnes": _largeur(noeud),
        }
    for suffixe, enfant in _enfants(noeud):
        _recense_tables(enfant, f"{chemin}{suffixe}" if chemin else suffixe.lstrip("."), trouve)


def resume_machine(model: object) -> dict[str, object]:

    tables: dict[str, dict[str, int]] = {}
    _recense_tables(model, "", tables)
    branches = sorted(model) if isinstance(model, Mapping) else []
    return {
        "surface": SURFACE_DECLAREE,
        "note": NOTE_SURFACE,
        "branches": [cle for cle in branches if isinstance(cle, str)],
        "tables": {nom: dict(compte) for nom, compte in sorted(tables.items())},
        "total_tables": len(tables),
        "total_lignes": sum(compte["lignes"] for compte in tables.values()),
    }
