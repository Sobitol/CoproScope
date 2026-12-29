# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from .fiche import (ABSENT, INUTILISABLE, PRESENT, RAISON_FICHE_ILLISIBLE, RAISON_FICHIER_DIFFERENT, RAISON_FICHIER_MANQUANT,
                    Contexte, Etat)
from .noms import chemin_sur

NOM_DE_LA_FICHE = "outil.json"


def empreinte(fichier: Path) -> str:
    somme = hashlib.sha256()
    with fichier.open("rb") as flux:
        while bloc := flux.read(1 << 20):
            somme.update(bloc)
    return somme.hexdigest()


def examiner(dossier: Path) -> Etat:
    try:
        if not dossier.is_dir() or not any(dossier.iterdir()):
            return Etat(ABSENT)
        if not (dossier / NOM_DE_LA_FICHE).is_file():
            return Etat(INUTILISABLE, raison=RAISON_FICHIER_MANQUANT)
        fiche = json.loads((dossier / NOM_DE_LA_FICHE).read_text(encoding="utf-8"))
        nom, version, fichiers = fiche["nom"], fiche["version"], fiche["fichiers"]
        if not nom or not isinstance(version, str) or not fichiers:
            return Etat(INUTILISABLE, raison=RAISON_FICHE_ILLISIBLE)
        for relatif, attendu in fichiers.items():
            if not chemin_sur(relatif):
                return Etat(INUTILISABLE, raison=RAISON_FICHE_ILLISIBLE)
            taille, somme = attendu["taille"], attendu["sha256"]
            fichier = dossier / relatif
            if not fichier.is_file():
                return Etat(INUTILISABLE, raison=RAISON_FICHIER_MANQUANT)
            if fichier.stat().st_size != taille or empreinte(fichier) != somme:
                return Etat(INUTILISABLE, raison=RAISON_FICHIER_DIFFERENT)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return Etat(INUTILISABLE, raison=RAISON_FICHE_ILLISIBLE)
    return Etat(PRESENT, version=version)


def par_outil_json(identifiant: str, sous_dossier_livre: str) -> Callable[[Contexte], Etat]:

    def reconnaitre(contexte: Contexte) -> Etat:
        dossiers = []
        if contexte.dossier_livre is not None:
            dossiers.append(contexte.dossier_livre / sous_dossier_livre)
        if contexte.dossier_ajouts is not None:
            dossiers.append(contexte.dossier_ajouts / identifiant)
        abime = None
        for dossier in dossiers:
            etat = examiner(dossier)
            if etat.genre == PRESENT:
                return etat
            if etat.genre == INUTILISABLE and abime is None:
                abime = etat
        return abime or Etat(ABSENT)

    return reconnaitre
