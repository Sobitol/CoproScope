# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
from pathlib import Path

DOSSIER_ENV = "COPROSCOPE_OUTILS_DIR"


def profil_du_poste() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    return Path(base) / "CoproScope" / "outils"


def dossier_des_ajouts(poste_reel: bool = False) -> Path | None:
    if os.environ.get(DOSSIER_ENV):
        return Path(os.environ[DOSSIER_ENV]).resolve()
    return profil_du_poste() if poste_reel else None


def dossier_livre() -> Path | None:
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None
