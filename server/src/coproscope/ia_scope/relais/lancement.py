# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from .flux import MAX_EVENEMENT
from .groupe import DRAPEAUX_DE_CREATION, EST_WINDOWS, Groupe, GroupeRefuse

ARGUMENTS_FERMES: tuple[str, ...] = (
    "-p", "--safe-mode", "--tools", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
    "--output-format", "stream-json", "--verbose",
)
DELAI_DU_RELAIS = 120.0
_FIN = object()


class LancementRefuse(RuntimeError):

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class DelaiDepasse(Exception):
    pass


def trouver_le_cli(source: Mapping[str, str] | None = None) -> list[str] | None:
    lu = os.environ if source is None else source
    noms = ("claude.exe",) if EST_WINDOWS else ("claude",)
    courant = Path.cwd().resolve()
    dossiers = [Path(lu.get("USERPROFILE") or lu.get("HOME") or Path.home()) / ".local" / "bin"]
    dossiers += [Path(e) for e in lu.get("PATH", "").split(os.pathsep) if e]
    for dossier in dossiers:
        if not dossier.is_absolute() or dossier.resolve() == courant:
            continue
        for nom in noms:
            if (dossier / nom).is_file():
                return [str(dossier / nom)]
    return None


def commande(cli: Sequence[str], modele: str, effort: str, consigne: str) -> list[str]:
    return [*cli, *ARGUMENTS_FERMES, "--model", modele, "--effort", effort, "--system-prompt", consigne]


class Lancement:
    def __init__(self, argv: Sequence[str], env: Mapping[str, str], cwd: Path, corps: bytes, delai: float = DELAI_DU_RELAIS) -> None:
        self.argv, self.env, self.cwd, self.corps = list(argv), dict(env), cwd, corps
        self.fin_du_delai = time.monotonic() + delai
        self.groupe = Groupe()
        self.processus: subprocess.Popen | None = None
        self._lignes: queue.Queue = queue.Queue()
        self._fils: list[threading.Thread] = []
        self._tue = False
        self._ecriture_echouee = False

    def demarrer(self) -> None:
        try:
            self.processus = subprocess.Popen(
                self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(self.cwd),
                env=self.env, shell=False, close_fds=True, creationflags=DRAPEAUX_DE_CREATION,
                start_new_session=not EST_WINDOWS)
        except (OSError, ValueError):
            raise LancementRefuse("lancement") from None
        try:
            self.groupe.rattacher(self.processus.pid)
            self.groupe.reprendre(self.processus.pid)
        except GroupeRefuse:
            self.processus.kill()
            self._fermer_les_tubes()
            raise LancementRefuse("groupe") from None
        for cible in (self._ecrire_la_question, self._lire_la_sortie, self._vider_les_erreurs):
            fil = threading.Thread(target=cible, daemon=True)
            fil.start()
            self._fils.append(fil)

    def _ecrire_la_question(self) -> None:
        try:
            self.processus.stdin.write(self.corps)
        except (OSError, ValueError):
            self._noter_l_echec_d_ecriture()
        finally:
            try:
                self.processus.stdin.close()
            except (OSError, ValueError):
                self._noter_l_echec_d_ecriture()

    def _noter_l_echec_d_ecriture(self) -> None:
        if not self._tue:
            self._ecriture_echouee = True

    def question_interrompue(self, attente: float = 2.0) -> bool:
        if self._fils:
            self._fils[0].join(timeout=attente)
        return self._ecriture_echouee

    def _lire_la_sortie(self) -> None:
        try:
            while True:
                ligne = self.processus.stdout.readline(MAX_EVENEMENT + 1)
                if not ligne:
                    break
                self._lignes.put(ligne)
        except (OSError, ValueError):
            pass
        self._lignes.put(_FIN)

    def _vider_les_erreurs(self) -> None:
        try:
            while self.processus.stderr.read(4096):
                pass
        except (OSError, ValueError):
            pass

    def lignes(self) -> Iterator[bytes]:
        while True:
            reste = self.fin_du_delai - time.monotonic()
            if reste <= 0:
                raise DelaiDepasse
            try:
                ligne = self._lignes.get(timeout=min(reste, 0.5))
            except queue.Empty:
                continue
            if ligne is _FIN:
                return
            yield ligne

    def tuer(self) -> None:
        self._tue = True
        self.groupe.tuer()
        if self.processus is not None and self.processus.poll() is None:
            self.processus.kill()

    def _fermer_les_tubes(self, sauf_si_lus: bool = False) -> None:
        lecteurs = {1: self._fils[1] if len(self._fils) > 1 else None, 2: self._fils[2] if len(self._fils) > 2 else None}
        for rang, tube in enumerate((self.processus.stdin, self.processus.stdout, self.processus.stderr)):
            if sauf_si_lus and lecteurs.get(rang) is not None and lecteurs[rang].is_alive():
                continue
            try:
                tube.close()
            except (OSError, ValueError):
                pass

    def terminer(self) -> None:
        if self.processus is None:
            return
        self.tuer()
        try:
            self.processus.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        for fil in self._fils:
            fil.join(timeout=2)
        self._fermer_les_tubes(sauf_si_lus=True)
        self.groupe.fermer()
