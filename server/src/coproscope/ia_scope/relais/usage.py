# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from . import liste_fermee, refus

NOM_DU_FICHIER = "usage.sqlite3"
CONSERVATION_PAR_DEFAUT = 30
CONSERVATION_MAX = 365
CONSERVATION_DES_REFUS = 400
GENRES = ("question", "refus", "arret")
PANNES_DU_REGISTRE = (OSError, sqlite3.Error)

SCHEMA = """
CREATE TABLE IF NOT EXISTS usage (
    minute TEXT NOT NULL, genre TEXT NOT NULL, code TEXT NOT NULL, modele TEXT NOT NULL, effort TEXT NOT NULL,
    au_dessus INTEGER NOT NULL, jetons_lus INTEGER NOT NULL, jetons_ecrits INTEGER NOT NULL,
    cout_micro INTEGER NOT NULL, duree_s INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS reglages (nom TEXT PRIMARY KEY, valeur INTEGER NOT NULL);
"""


def _etiquette(valeur: object, admis: frozenset[str]) -> str:
    if valeur == "":
        return ""
    return valeur if isinstance(valeur, str) and valeur in admis else "?"


def _listes(genre: str) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    aucune: frozenset[str] = frozenset()
    if genre == "question":
        return aucune, frozenset(m.cle for m in liste_fermee.MODELES), frozenset(e.cle for e in liste_fermee.EFFORTS)
    if genre == "refus":
        return refus.CODES_DE_REFUS, aucune, aucune
    if genre == "arret":
        return refus.CODES_D_ARRET | refus.CODES_DE_REFUS, aucune, aucune
    return aucune, aucune, aucune


def _entier(valeur: object, plafond: int = 10**9) -> int:
    return valeur if isinstance(valeur, int) and not isinstance(valeur, bool) and 0 <= valeur <= plafond else 0


def minute(maintenant: datetime) -> str:
    return maintenant.strftime("%Y-%m-%dT%H:%M")


class Usage:
    def __init__(self, dossier: Path) -> None:
        self.chemin = dossier / NOM_DU_FICHIER

    def _ouvrir(self) -> sqlite3.Connection:
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        cx = sqlite3.connect(str(self.chemin))
        cx.executescript(SCHEMA)
        return cx

    def _ecrire(self, genre: str, code: str, modele: str, effort: str, au_dessus: bool, jetons_lus: int, jetons_ecrits: int,
                cout_usd: float | None, duree_s: float, maintenant: datetime) -> None:
        micro = int(round(cout_usd * 1_000_000)) if isinstance(cout_usd, (int, float)) and not isinstance(cout_usd, bool) \
            and 0 <= cout_usd <= 10_000 else 0
        codes, modeles, efforts = _listes(genre)
        with closing(self._ouvrir()) as cx, cx:
            cx.execute("INSERT INTO usage VALUES (?,?,?,?,?,?,?,?,?,?)", (
                minute(maintenant), genre, _etiquette(code, codes), _etiquette(modele, modeles), _etiquette(effort, efforts),
                1 if au_dessus else 0,
                _entier(jetons_lus), _entier(jetons_ecrits), micro, _entier(int(duree_s) if duree_s >= 0 else 0, 10**6)))

    def compter_question(self, *, modele: str, effort: str, au_dessus: bool, jetons_lus: int, jetons_ecrits: int,
                         cout_usd: float | None, duree_s: float, maintenant: datetime) -> None:
        self._ecrire("question", "", modele, effort, au_dessus, jetons_lus, jetons_ecrits, cout_usd, duree_s, maintenant)

    def compter_refus(self, code: str, maintenant: datetime) -> None:
        self._ecrire("refus", code, "", "", False, 0, 0, None, 0, maintenant)

    def compter_arret(self, code: str, maintenant: datetime) -> None:
        self._ecrire("arret", code, "", "", False, 0, 0, None, 0, maintenant)

    def conservation(self) -> int:
        with closing(self._ouvrir()) as cx:
            ligne = cx.execute("SELECT valeur FROM reglages WHERE nom = 'conservation_jours'").fetchone()
        return int(ligne[0]) if ligne else CONSERVATION_PAR_DEFAUT

    def regler(self, jours: object) -> int:
        if not isinstance(jours, int) or isinstance(jours, bool) or not 1 <= jours <= CONSERVATION_MAX:
            raise ValueError("duree")
        with closing(self._ouvrir()) as cx, cx:
            cx.execute("INSERT OR REPLACE INTO reglages VALUES ('conservation_jours', ?)", (jours,))
        return jours

    def purger(self, maintenant: datetime) -> int:
        limite = minute(maintenant - timedelta(days=self.conservation()))
        longue = minute(maintenant - timedelta(days=CONSERVATION_DES_REFUS))
        with closing(self._ouvrir()) as cx, cx:
            n = cx.execute("DELETE FROM usage WHERE genre = 'question' AND minute < ?", (limite,)).rowcount
            cx.execute("UPDATE usage SET minute = substr(minute, 1, 10) WHERE genre <> 'question' AND minute < ? "
                       "AND length(minute) > 10", (limite,))
            n += cx.execute("DELETE FROM usage WHERE minute < ?", (longue[:10],)).rowcount
        return n

    def semaine(self, maintenant: datetime) -> dict[str, object]:
        debut = minute(maintenant - timedelta(days=7))
        with closing(self._ouvrir()) as cx:
            q = cx.execute("SELECT COUNT(*), COALESCE(SUM(au_dessus),0), COALESCE(SUM(jetons_lus),0), COALESCE(SUM(jetons_ecrits),0),"
                           " COALESCE(SUM(cout_micro),0) FROM usage WHERE genre = 'question' AND minute >= ?", (debut,)).fetchone()
            par_code = {genre: dict(cx.execute("SELECT code, COUNT(*) FROM usage WHERE genre = ? AND substr(minute, 1, 10) >= ? "
                                               "GROUP BY code", (genre, debut[:10])).fetchall()) for genre in ("refus", "arret")}
        return {"questions": q[0], "au_dessus_du_defaut": q[1], "jetons_lus": q[2], "jetons_ecrits": q[3],
                "cout_usd": q[4] / 1_000_000, "refus": par_code["refus"], "arrets": par_code["arret"]}
