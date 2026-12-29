from __future__ import annotations

import os
import re
import sys
from pathlib import Path

_RECALL_ON_DATA_ACCESS = 0x00400000
_RECALL_ON_OPEN = 0x00040000

_DRIVE_FIXED = 3

NOMS_CONNUS = (
    "google drive", "mon drive", "my drive", "googledrive",
    "onedrive", "dropbox", "icloud drive", "icloud", "box sync",
    "pcloud", "mega", "nextcloud", "sync.com", "tresorit",
)

_SUITES = "(?:drive|sync|photos)?"
_UNE_LETTRE = r"[^\W\d_]"


def _nom_connu(chemin: Path) -> str:
    bas = str(chemin).lower()
    for nom in NOMS_CONNUS:
        if re.search(f"(?<!{_UNE_LETTRE}){re.escape(nom)}{_SUITES}(?!{_UNE_LETTRE})", bas):
            return nom
    return ""


def _attribut_fantome(chemin: Path) -> bool:
    if not hasattr(os, "stat"):
        return False
    for candidat in (chemin, *chemin.parents):
        try:
            attributs = os.stat(candidat).st_file_attributes
        except (OSError, AttributeError):
            continue
        if attributs & (_RECALL_ON_DATA_ACCESS | _RECALL_ON_OPEN):
            return True
    return False


def _volume_non_fixe(chemin: Path) -> str:
    if sys.platform != "win32":
        return ""
    try:
        import ctypes

        racine = chemin.anchor or str(chemin)
        type_volume = ctypes.windll.kernel32.GetDriveTypeW(str(racine))
    except Exception:
        return ""
    return "" if type_volume == _DRIVE_FIXED else (chemin.anchor or str(chemin))


def raison_de_refus(chemin: Path | str) -> str:
    resolu = Path(chemin).expanduser()
    try:
        resolu = resolu.resolve()
    except OSError:
        pass

    if _attribut_fantome(resolu):
        return (
            f"« {resolu} » est dans un dossier synchronise: le systeme y marque "
            "des fichiers comme « disponibles a la demande », donc leur contenu "
            "vit ailleurs."
        )
    volume = _volume_non_fixe(resolu)
    if volume:
        return (
            f"« {resolu} » est sur le volume {volume}, qui n'est pas un disque "
            "local. Un lecteur reseau ou virtuel peut etre monte, demonte ou "
            "reecrit par un logiciel tiers."
        )
    nom = _nom_connu(resolu)
    if nom:
        return (
            f"« {resolu} » porte « {nom} » dans son chemin. Ce signal est "
            "un dernier recours et il peut se tromper: si ce dossier n'est "
            "pas synchronise, renommez-le ou deplacez l'instance."
        )
    return ""
