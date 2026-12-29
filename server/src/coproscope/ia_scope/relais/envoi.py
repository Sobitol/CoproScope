# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from typing import Any

from . import refus
from .flux import Analyseur, Arret, code_de_l_erreur, etiquette
from .lancement import DelaiDepasse, Lancement
from .releve import ReleveIndisponible

MARGE_DU_GARDIEN = 10.0
PANNES_D_ECRITURE = (ReleveIndisponible, OSError, sqlite3.Error, ValueError)
FINS_SANS_CAUSE_PROPRE = ("", "sortie", "erreur_du_cli")


class Envoi:
    def __init__(self, *, instance: Any, conversation: str, envoi: str, modele: str, effort: str, au_dessus: bool,
                 lancement: Lancement, pile: ExitStack, ecrire_l_issue: Callable[..., None], compter_question: Callable[..., None],
                 compter_arret: Callable[[str], None], liberer: Callable[[Any], None], delai: float,
                 compte_perdu: Callable[[], None]) -> None:
        self.conversation, self.id = conversation, envoi
        self.modele, self.effort, self.au_dessus = modele, effort, au_dessus
        self._instance = instance
        self._lancement, self._pile = lancement, pile
        self._ecrire_l_issue, self._compter_question, self._compter_arret = ecrire_l_issue, compter_question, compter_arret
        self._liberer, self._compte_perdu = liberer, compte_perdu
        self._genre_de_la_panne = ""
        self._analyseur = Analyseur()
        self._debut = time.monotonic()
        self._verrou = threading.Lock()
        self._termine = False
        self._coupee = False
        self._code_force = ""
        self._genere = False
        self._fin: dict[str, Any] | None = None
        self._gardien = threading.Timer(delai + MARGE_DU_GARDIEN, self.fermer)
        self._gardien.daemon = True
        self._gardien.start()

    def couper(self) -> None:
        self._coupee = True
        self._lancement.tuer()

    def fermer(self) -> None:
        self._code_force = self._code_force or "page_partie"
        self._coupee = True
        self._lancement.tuer()
        if not self._genere:
            self._terminer("coupe", self._code_force)

    def fermer_sans_avoir_tourne(self, code: str) -> None:
        self._genere = False
        self._terminer("refuse", code)

    def pids_du_groupe(self) -> list[int]:
        return self._lancement.groupe.pids()

    def evenements(self) -> Iterator[dict[str, Any]]:
        self._genere = True
        yield {"type": "debut", "conversation": self.conversation, "envoi": self.id, "modele": self.modele, "effort": self.effort}
        issue, code = "refuse", "sortie"
        try:
            for brut in self._lancement.lignes():
                for texte in self._analyseur.ligne(brut):
                    yield {"type": "texte", "texte": texte}
            issue, code = self._issue_apres_la_fin_du_flux()
        except Arret as arret:
            issue, code = ("coupe", self._code_force or "coupe") if self._coupee else ("refuse", arret.code)
        except DelaiDepasse:
            issue, code = ("coupe", self._code_force or "coupe") if self._coupee else ("refuse", "delai")
        except GeneratorExit:
            self._code_force = self._code_force or "page_partie"
            self._terminer("coupe", self._code_force)
            raise
        except Exception as erreur:
            self._genre_de_la_panne = etiquette(type(erreur).__name__)
            issue, code = ("coupe", self._code_force or "coupe") if self._coupee else ("refuse", "inattendu")
        yield self._terminer(issue, code)

    def _issue_apres_la_fin_du_flux(self) -> tuple[str, str]:
        r = self._analyseur.resultat
        if self._lancement.question_interrompue():
            if self._coupee:
                return "coupe", self._code_force or "coupe"
            cause = "" if r is not None and not r.erreur else "sortie" if r is None else code_de_l_erreur(r.statut_de_l_api)
            if cause in FINS_SANS_CAUSE_PROPRE:
                return "refuse", "envoi_interrompu"
            return "refuse", cause
        if r is not None and not r.erreur:
            return "repondu", ""
        if self._coupee:
            return "coupe", self._code_force or "coupe"
        if r is None:
            return "refuse", "sortie"
        return "refuse", code_de_l_erreur(r.statut_de_l_api)

    def _terminer(self, issue: str, code: str) -> dict[str, Any]:
        with self._verrou:
            if self._termine:
                return self._fin or {"type": "fin", "issue": issue, "code": code, "complete": False}
            self._termine = True
        self._gardien.cancel()
        r = self._analyseur.resultat
        lus, ecrits = (r.jetons_lus, r.jetons_ecrits) if r else (0, 0)
        cout = r.cout_usd if r else None
        try:
            try:
                self._lancement.terminer()
            finally:
                self._ecrire_la_fin(issue, code, lus, ecrits, cout)
        finally:
            try:
                self._pile.close()
            finally:
                self._liberer(self)
        self._fin = {"type": "fin", "issue": issue, "code": code, "phrase": refus.phrase(code) if code else "",
                     "complete": issue == "repondu", "jetons": {"lus": lus, "ecrits": ecrits}, "cout_usd": cout}
        if self._genre_de_la_panne:
            self._fin["genre"] = self._genre_de_la_panne
        return self._fin

    def _ecrire_la_fin(self, issue: str, code: str, lus: int, ecrits: int, cout: float | None) -> None:
        try:
            self._ecrire_l_issue(self._instance, conversation=self.conversation, envoi=self.id, issue=issue, code=code,
                                 reponse=self._analyseur.texte_recu(), jetons_lus=lus, jetons_ecrits=ecrits, cout_usd=cout)
        except PANNES_D_ECRITURE:
            self._ecrire_un_compte(lambda: self._compter_arret("releve"))
        self._ecrire_un_compte(lambda: self._compter_question(
            modele=self.modele, effort=self.effort, au_dessus=self.au_dessus, jetons_lus=lus, jetons_ecrits=ecrits,
            cout_usd=cout, duree_s=time.monotonic() - self._debut))
        if issue != "repondu":
            self._ecrire_un_compte(lambda: self._compter_arret(code))

    def _ecrire_un_compte(self, ecriture: Callable[[], None]) -> None:
        try:
            ecriture()
        except PANNES_D_ECRITURE:
            self._compte_perdu()
