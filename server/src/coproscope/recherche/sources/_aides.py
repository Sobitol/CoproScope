from __future__ import annotations

import hashlib
import re
import time
from datetime import date
from functools import lru_cache
from pathlib import Path

from ..declarations import ERREURS_DE_LECTURE, raison_de

__all__ = ["ERREURS_DE_LECTURE", "raison_de", "empreinte_de_fichiers", "jour_iso"]

_JOUR = re.compile(r"\d{4}-\d{2}-\d{2}")

FENETRE_RECENTE_NS = 3_000_000_000


def jour_iso(valeur: object) -> str | None:
    texte = str(valeur or "").strip()
    if not _JOUR.fullmatch(texte):
        return None
    try:
        date.fromisoformat(texte)
    except ValueError:
        return None
    return texte


def _digest(chemin: str) -> str:
    condense = hashlib.blake2b(digest_size=8)
    with open(chemin, "rb") as fichier:
        for bloc in iter(lambda: fichier.read(1 << 20), b""):
            condense.update(bloc)
    return condense.hexdigest()


@lru_cache(maxsize=256)
def _digest_memorise(chemin: str, mtime_ns: int, taille: int) -> str:
    return _digest(chemin)


def empreinte_de_fichiers(*chemins: Path | None) -> str:
    morceaux = []
    maintenant = time.time_ns()
    for chemin in chemins:
        if chemin is None:
            continue
        nom = str(chemin)
        try:
            statistiques = Path(chemin).stat()
        except OSError:
            continue
        try:
            recent = maintenant - statistiques.st_mtime_ns < FENETRE_RECENTE_NS
            digest = _digest(nom) if recent else _digest_memorise(nom, statistiques.st_mtime_ns, statistiques.st_size)
        except OSError:
            digest = "?"
        morceaux.append(f"{Path(chemin).name}:{statistiques.st_mtime_ns}:{statistiques.st_size}:{digest}")
    return "|".join(morceaux) or "absent"
