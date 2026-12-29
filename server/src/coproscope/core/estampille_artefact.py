# -*- coding: utf-8 -*-

from __future__ import annotations

import csv
import datetime
from pathlib import Path

MARQUEUR_D_INSTANCE = "instance.yml"

REGISTRE = ("registers", "artefacts_produits.csv")

COLONNES = ("chemin_relatif", "ecrit_le")

REMONTEE_MAXIMALE = 12

_CONNUS: dict[Path, set[str]] = {}


def racine_d_instance(chemin: Path) -> Path | None:
    courant = Path(chemin).resolve().parent
    for _ in range(REMONTEE_MAXIMALE):
        if (courant / MARQUEUR_D_INSTANCE).is_file():
            return courant
        if courant.parent == courant:
            return None
        courant = courant.parent
    return None


def _chemin_du_registre(racine: Path) -> Path:
    return racine.joinpath(*REGISTRE)


def _deja_connus(racine: Path) -> set[str]:
    if racine in _CONNUS:
        return _CONNUS[racine]
    registre = _chemin_du_registre(racine)
    connus: set[str] = set()
    if registre.is_file():
        with registre.open("r", encoding="utf-8-sig", newline="") as fichier:
            for ligne in csv.DictReader(fichier):
                valeur = (ligne.get("chemin_relatif") or "").strip()
                if valeur:
                    connus.add(valeur)
    _CONNUS[racine] = connus
    return connus


def oublie_le_cache() -> None:
    _CONNUS.clear()


def _relatif(racine: Path, chemin: Path) -> str:
    try:
        return Path(chemin).resolve().relative_to(racine).as_posix()
    except ValueError:
        return ""


def marque_produit(chemin: Path) -> bool:
    racine = racine_d_instance(chemin)
    if racine is None:
        return False
    relatif = _relatif(racine, chemin)
    if not relatif or relatif == _chemin_du_registre(racine).relative_to(racine).as_posix():
        return False
    connus = _deja_connus(racine)
    if relatif in connus:
        return False
    registre = _chemin_du_registre(racine)
    registre.parent.mkdir(parents=True, exist_ok=True)
    neuf = not registre.is_file()
    with registre.open("a", encoding="utf-8", newline="") as fichier:
        ecrivain = csv.DictWriter(fichier, fieldnames=list(COLONNES))
        if neuf:
            ecrivain.writeheader()
        ecrivain.writerow({
            "chemin_relatif": relatif,
            "ecrit_le": datetime.datetime.now().isoformat(timespec="seconds"),
        })
    connus.add(relatif)
    return True


def est_produit_par_coproscope(chemin: Path) -> bool:
    """Cherche la marque laissée lors de la production du fichier.

    Son absence n'est pas une preuve de provenance externe. Les fichiers
    produits avant la mise en place de ce registre peuvent en être absents.
    """
    racine = racine_d_instance(chemin)
    if racine is None:
        return False
    relatif = _relatif(racine, chemin)
    return bool(relatif) and relatif in _deja_connus(racine)


def artefacts_produits(racine: Path) -> tuple[str, ...]:
    return tuple(sorted(_deja_connus(Path(racine).resolve())))
