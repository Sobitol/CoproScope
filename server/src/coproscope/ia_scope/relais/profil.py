# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

DOSSIER_ENV = "COPROSCOPE_RELAIS_IA_DIR"
NOM_DU_DOSSIER = "relais_ia"
NOM_DU_TRAVAIL = "travail"

NOMS_DU_POSTE: tuple[str, ...] = ("SystemRoot", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "HOME", "TMPDIR")


def profil_du_poste() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    return Path(base) / "CoproScope" / NOM_DU_DOSSIER


def dossier_du_relais(poste_reel: bool = False) -> Path | None:
    if os.environ.get(DOSSIER_ENV):
        return Path(os.environ[DOSSIER_ENV])
    return profil_du_poste() if poste_reel else None


def raison_du_lieu(dossier: Path) -> str:
    from ...modules.zone_synchronisee import raison_de_refus

    return raison_de_refus(dossier)


@contextmanager
def dossier_de_travail(dossier: Path) -> Iterator[Path]:
    racine = dossier / NOM_DU_TRAVAIL
    racine.mkdir(parents=True, exist_ok=True)
    travail = Path(tempfile.mkdtemp(prefix="q_", dir=str(racine)))
    try:
        yield travail
    finally:
        supprimer(travail)


def supprimer(travail: Path) -> None:
    import time

    for essai in range(20):
        shutil.rmtree(travail, ignore_errors=True)
        if not travail.exists():
            return
        time.sleep(0.05 * (essai + 1))
