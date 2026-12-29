from __future__ import annotations

import importlib.util
import json
import os
from importlib import metadata
from pathlib import Path
from typing import Any

from .contrat import PREFIXE_ABSENT, PREFIXE_NON_UTILISABLE

ERREURS_DE_CHARGEMENT = (OSError, ValueError, RuntimeError, KeyError, TypeError, AttributeError, ImportError)

VARIABLES_HORS_LIGNE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE")


def poser_le_mode_hors_ligne() -> None:
    for nom in VARIABLES_HORS_LIGNE:
        os.environ[nom] = "1"


def bibliotheques_manquantes(noms: tuple[str, ...]) -> list[str]:
    manquantes: list[str] = []
    for nom in noms:
        try:
            trouvee = importlib.util.find_spec(nom) is not None
        except (ImportError, ValueError):
            trouvee = False
        if not trouvee:
            manquantes.append(nom)
    return manquantes


def dossier_de_poids(chemin: Any, variable: str) -> tuple[Path | None, str]:
    donne = str(chemin).strip() if chemin else os.environ.get(variable, "").strip()
    if not donne:
        return None, PREFIXE_ABSENT + "poids non installés (aucun dossier donné, variable %s non posée)" % variable
    dossier = Path(donne).expanduser()
    if not dossier.is_dir():
        return None, PREFIXE_ABSENT + "poids introuvables (le dossier donné n'existe pas sur ce poste ; un identifiant de dépôt n'est pas accepté)"
    if not (dossier / "config.json").is_file():
        return None, PREFIXE_ABSENT + "poids incomplets (le dossier ne contient pas de config.json)"
    return dossier.resolve(), ""


def lire_la_configuration(dossier: Path) -> tuple[dict[str, Any] | None, str]:
    try:
        contenu = json.loads((dossier / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, PREFIXE_NON_UTILISABLE + "config.json illisible"
    if not isinstance(contenu, dict):
        return None, PREFIXE_NON_UTILISABLE + "config.json n'est pas un objet JSON"
    return contenu, ""


def architectures_declarees(configuration: dict[str, Any]) -> tuple[str, ...]:
    valeur = configuration.get("architectures")
    if isinstance(valeur, (list, tuple)):
        return tuple(str(v) for v in valeur)
    return ()


def version_de_la_bibliotheque(nom_du_paquet: str) -> str:
    try:
        return metadata.version(nom_du_paquet)
    except metadata.PackageNotFoundError:
        return ""
