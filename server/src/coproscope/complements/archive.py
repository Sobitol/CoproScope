# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import http.client
import shutil
import stat
import tempfile
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO
from urllib.request import urlopen

from .echecs import AUTRE, EMPREINTE_DIFFERENTE, PAS_DE_RESEAU, TROP_LONG, Echec
from .fiche import Archive
from .noms import chemin_sur

_BLOC = 1 << 16
_ATTENTE_DU_RESEAU = 30.0
_MEMBRES_MAX = 5000


def ouvrir_l_adresse(adresse: str) -> BinaryIO:
    if not adresse.startswith("https://"):
        raise Echec(AUTRE)
    return urlopen(adresse, timeout=_ATTENTE_DU_RESEAU)


def recuperer(voie: Archive, dossier: Path, ouvrir: Callable[[str], BinaryIO] | None, fichier: Path | None) -> BinaryIO:
    fin = time.monotonic() + voie.delai
    du_reseau = fichier is None
    somme, recu = hashlib.sha256(), 0
    sortie = tempfile.TemporaryFile(dir=dossier)
    bonne = False
    try:
        try:
            source = ouvrir(voie.adresse) if du_reseau else fichier.open("rb")
        except (OSError, ValueError, http.client.HTTPException):
            raise Echec(PAS_DE_RESEAU if du_reseau else AUTRE) from None
        with source:
            while recu <= voie.taille:
                if time.monotonic() > fin:
                    raise Echec(TROP_LONG)
                try:
                    bloc = source.read(_BLOC)
                except (OSError, ValueError, http.client.HTTPException):
                    raise Echec(PAS_DE_RESEAU if du_reseau else AUTRE) from None
                if not bloc:
                    break
                recu += len(bloc)
                somme.update(bloc)
                sortie.write(bloc)
        if du_reseau and recu < voie.taille:
            raise Echec(PAS_DE_RESEAU)
        if recu != voie.taille or somme.hexdigest() != voie.sha256.lower():
            raise Echec(EMPREINTE_DIFFERENTE)
        sortie.seek(0)
        bonne = True
    finally:
        if not bonne:
            sortie.close()
    return sortie


def _membres_surs(archive: zipfile.ZipFile, taille_max: int) -> list[zipfile.ZipInfo]:
    membres = archive.infolist()
    if len(membres) > _MEMBRES_MAX or sum(m.file_size for m in membres) > taille_max:
        raise Echec(AUTRE)
    vus: set[str] = set()
    for membre in membres:
        nom = membre.filename[:-1] if membre.is_dir() else membre.filename
        if not chemin_sur(nom) or stat.S_ISLNK(membre.external_attr >> 16) or nom.upper() in vus:
            raise Echec(AUTRE)
        vus.add(nom.upper())
    return membres


def extraire(recue: BinaryIO, dossier: Path, taille_max: int) -> None:
    try:
        with zipfile.ZipFile(recue) as archive:
            membres = _membres_surs(archive, taille_max)
            dossier.mkdir(parents=True)
            ecrits = 0
            for membre in membres:
                cible = dossier / membre.filename
                if membre.is_dir():
                    cible.mkdir(parents=True, exist_ok=True)
                    continue
                cible.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(membre) as source, cible.open("xb") as sortie:
                    while bloc := source.read(_BLOC):
                        ecrits += len(bloc)
                        if ecrits > taille_max:
                            raise Echec(AUTRE)
                        sortie.write(bloc)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
        shutil.rmtree(dossier, ignore_errors=True)
        raise Echec(AUTRE) from None
