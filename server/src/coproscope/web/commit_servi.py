from __future__ import annotations

import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

_SHA = re.compile(r"^[0-9a-f]{40}$")
_NIVEAUX_MAX = 12
NOM_DE_LA_MARQUE = "construction.json"
_VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+-]{0,31}")


def dossier_du_programme_construit() -> Path | None:
    if not getattr(sys, "frozen", False):
        return None
    return Path(getattr(sys, "_MEIPASS", None) or Path(sys.executable).parent)


def lire_la_marque(dossier: Path) -> tuple[str, str, str]:
    try:
        marque = json.loads((dossier / NOM_DE_LA_MARQUE).read_text(encoding="utf-8"))
        complet, version, jour = (str(marque.get(cle) or "") for cle in ("commit", "version", "date"))
    except (OSError, ValueError, AttributeError):
        return "", "", ""
    try:
        jour = date.fromisoformat(jour[:10]).isoformat()
    except ValueError:
        jour = ""
    return complet if _SHA.match(complet) else "", version if _VERSION.fullmatch(version) else "", jour


def _dossier_git(depart: Path) -> Path | None:
    for dossier in (depart, *depart.parents)[:_NIVEAUX_MAX]:
        git = dossier / ".git"
        if git.is_dir():
            return git
        if git.is_file():
            ligne = git.read_text(encoding="utf-8", errors="replace").strip()
            if ligne.startswith("gitdir:"):
                cible = Path(ligne.split(":", 1)[1].strip())
                return cible if cible.is_absolute() else (dossier / cible).resolve()
    return None


def _dossier_commun(git: Path) -> Path:
    fichier = git / "commondir"
    if fichier.is_file():
        cible = Path(fichier.read_text(encoding="utf-8", errors="replace").strip())
        return cible if cible.is_absolute() else (git / cible).resolve()
    return git


def _resoudre(git: Path, reference: str) -> str:
    commun = _dossier_commun(git)
    for dossier in (git, commun):
        fichier = dossier / reference
        if fichier.is_file():
            valeur = fichier.read_text(encoding="utf-8", errors="replace").strip()
            if _SHA.match(valeur):
                return valeur
    empaquetes = commun / "packed-refs"
    if empaquetes.is_file():
        for ligne in empaquetes.read_text(encoding="utf-8", errors="replace").splitlines():
            morceaux = ligne.split(" ", 1)
            if len(morceaux) == 2 and morceaux[1].strip() == reference and _SHA.match(morceaux[0]):
                return morceaux[0]
    return ""


def lire_le_depot(depart: Path) -> tuple[str, str]:
    git = _dossier_git(depart)
    if git is None or not (git / "HEAD").is_file():
        return "", ""
    tete = (git / "HEAD").read_text(encoding="utf-8", errors="replace").strip()
    if tete.startswith("ref:"):
        reference = tete.split(":", 1)[1].strip()
        branche = reference[len("refs/heads/"):] if reference.startswith("refs/heads/") else reference
        return _resoudre(git, reference), branche
    return (tete if _SHA.match(tete) else ""), ""


def _rendre(complet: str, *, branche: str = "", sale: bool = False, version: str = "", jour: str = "") -> dict[str, Any]:
    return {"connu": bool(complet), "long": complet, "court": complet[:8], "sale": sale and bool(complet), "branche": branche,
            "version": version, "jour": jour}


def lire_commit_servi(depart: Path | None = None, construit: Path | None = None) -> dict[str, Any]:
    construit = construit or dossier_du_programme_construit()
    if construit is not None:
        complet, version, jour = lire_la_marque(construit)
        return _rendre(complet, version=version, jour=jour)
    sale = str(os.environ.get("COPROSCOPE_ARBRE_SALE") or "").strip() in {"1", "true", "oui"}
    pose = str(os.environ.get("COPROSCOPE_COMMIT_SERVI") or "").strip().lower()
    if _SHA.match(pose):
        return _rendre(pose, sale=sale)
    try:
        complet, branche = lire_le_depot(depart or Path(__file__).resolve().parent)
    except OSError:
        complet, branche = "", ""
    return _rendre(complet, branche=branche, sale=sale)


def dire_le_programme(lu: dict[str, Any]) -> str:
    numero = lu["court"] + ("+" if lu["sale"] else "")
    nom = " du ".join(morceau for morceau in (lu["version"], lu["jour"]) if morceau)
    return f"{nom} ({numero})" if nom and numero else nom or numero
