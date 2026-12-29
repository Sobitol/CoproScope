from __future__ import annotations

import os
import sys
from pathlib import Path

SUFFIXE_PARTIEL = ".partiel"


class SortieRefusee(Exception):
    pass


def _racines_a_ne_pas_salir() -> list[Path]:
    ici = Path(__file__).resolve()
    racines = [ici.parents[2]]
    for parent in ici.parents:
        if (parent / ".git").exists():
            racines.append(parent)
            break
    if getattr(sys, "frozen", False):
        racines.append(Path(sys.executable).resolve().parent)
    return racines


def verifier_la_sortie(sortie: Path) -> None:
    if sortie.exists() or sortie.is_symlink():
        raise SortieRefusee("la sortie existe deja : la commande ne remplace jamais un fichier")
    cible = sortie.resolve()
    for racine in _racines_a_ne_pas_salir():
        if cible == racine or racine in cible.parents:
            raise SortieRefusee("la sortie serait dans le depot ou dans le dossier de l'application")


def _temporaire(destination: Path) -> Path:
    return destination.with_name(destination.name + SUFFIXE_PARTIEL)


def ecrire_sans_remplacer(sortie: Path, octets: bytes) -> None:
    sortie.parent.mkdir(parents=True, exist_ok=True)
    temporaire = _temporaire(sortie)
    try:
        temporaire.write_bytes(octets)
        try:
            os.link(temporaire, sortie)
        except FileExistsError:
            raise SortieRefusee("la sortie existe deja : la commande ne remplace jamais un fichier") from None
        except OSError:
            if sortie.exists():
                raise SortieRefusee("la sortie existe deja : la commande ne remplace jamais un fichier") from None
            os.rename(temporaire, sortie)
    finally:
        temporaire.unlink(missing_ok=True)


def ecrire_d_un_bloc(destination: Path, octets: bytes) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporaire = _temporaire(destination)
    try:
        temporaire.write_bytes(octets)
        os.replace(temporaire, destination)
    finally:
        temporaire.unlink(missing_ok=True)
