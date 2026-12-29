# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from ..ia_scope.relais.groupe import DRAPEAUX_DE_CREATION, EST_WINDOWS, Groupe, GroupeRefuse
from ..ia_scope.relais.profil import NOMS_DU_POSTE
from .echecs import AUTRE, TROP_LONG, Echec, genre_d_une_erreur


NOMS_DE_L_AJOUT: tuple[str, ...] = NOMS_DU_POSTE + (
    "PATH", "PATHEXT", "SystemDrive", "windir", "ComSpec", "HOMEDRIVE", "HOMEPATH", "ProgramData", "ALLUSERSPROFILE", "PUBLIC",
    "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "CommonProgramFiles", "OS", "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE", "PROCESSOR_ARCHITEW6432", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
)


def environnement_de_l_ajout(source: Mapping[str, str] | None = None) -> dict[str, str]:
    lu = os.environ if source is None else source
    indexe = {nom.upper() if EST_WINDOWS else nom: valeur for nom, valeur in lu.items()}
    environnement = {nom: indexe[cle] for nom in NOMS_DE_L_AJOUT if (cle := nom.upper() if EST_WINDOWS else nom) in indexe}
    if "PATH" in environnement:
        environnement["PATH"] = os.pathsep.join(d for d in environnement["PATH"].split(os.pathsep) if Path(d).is_absolute())
    return environnement


def ligne_de_commande(arguments: Sequence[str]) -> str:
    return subprocess.list2cmdline(list(arguments))


def _programme(nom: str) -> str:
    if Path(nom).is_absolute():
        return nom
    if nom == "powershell.exe":
        windows = os.environ.get("SystemRoot")
        if windows:
            chemin = Path(windows) / "System32" / "WindowsPowerShell" / "v1.0" / nom
            if chemin.is_file():
                return str(chemin)
    raise Echec(AUTRE)


def lancer(arguments: Sequence[str], delai: float) -> int:
    liste = list(arguments)
    programme = _programme(liste[0])
    with tempfile.TemporaryDirectory(prefix="coproscope_ajout_", ignore_cleanup_errors=True) as vide:
        try:
            processus = subprocess.Popen(
                liste, executable=programme, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                cwd=vide, env=environnement_de_l_ajout(), shell=False, close_fds=True, creationflags=DRAPEAUX_DE_CREATION,
                start_new_session=not EST_WINDOWS)
        except OSError as erreur:
            raise Echec(genre_d_une_erreur(erreur)) from None
        groupe = Groupe()
        try:
            try:
                groupe.rattacher(processus.pid)
                groupe.reprendre(processus.pid)
            except GroupeRefuse:
                raise Echec(AUTRE) from None
            try:
                return processus.wait(timeout=delai)
            except subprocess.TimeoutExpired:
                raise Echec(TROP_LONG) from None
        finally:
            groupe.fermer()
            if processus.poll() is None:
                processus.kill()
                try:
                    processus.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    pass
