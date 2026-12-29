from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable, Sequence
from typing import Any

from ..core.reconnaissance_des_mots import (
    Candidat,
    Champ,
    Nature,
    RequeteLue,
    jetons,
    jours_ecrits,
    permissions_de,
    valeurs_ecrites,
)
from ..core.vocabulaire_des_mots import Vocabulaire, mots_admis
from .declarations import ABSENTE, ERREURS_DE_LECTURE, ILLISIBLE, LUE, Etat, Fiche, Source, raison_de
from .lecteur import Lecteur

JOUR = "jour"
_FORME_DE_LA_TABLE = "USING fts5(m, content='', detail=none, columnsize=0)"


class IndexIndisponible(RuntimeError):
    pass


class IndexReconstruit(RuntimeError):
    pass


def fts5_disponible() -> bool:
    connexion = sqlite3.connect(":memory:")
    try:
        connexion.execute(f"CREATE VIRTUAL TABLE t {_FORME_DE_LA_TABLE}")
        connexion.execute("INSERT INTO t(rowid, m) VALUES (1, 'w1 w2')")
        return connexion.execute("SELECT rowid FROM t WHERE t MATCH 'w2'").fetchall() == [(1,)]
    except sqlite3.Error:
        return False
    finally:
        connexion.close()


class IndexDeSource:

    def __init__(self, source: Source, empreinte: str, etat: Etat, fiches: Sequence[Fiche]) -> None:
        self.source, self.empreinte, self.etat, self.fiches = source, empreinte, etat, tuple(fiches)
        self.table: str | None = None
        self.vivant = True
        self.vocabulaires: dict[Nature, Vocabulaire] = {}
        self._numeros: dict[tuple[str, str], int] = {}
        self._prepares: list[tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]] = []
        self._chaines: dict[str, str] = {}
        self._champs_du_numero: dict[int, int] = {}
        self.natures = tuple(sorted({c.nature for c in source.champs if not permissions_de(c.nature, c.nom).valeur_entiere},
                                    key=lambda n: n.value))


    def _numero(self, genre: str, jeton: str) -> int:
        return self._numeros.setdefault((genre, jeton), len(self._numeros))

    def _chaine(self, jeton: str) -> str:
        return self._chaines.setdefault(jeton, jeton)

    def inscrire(self) -> list[tuple[int, str]]:
        lignes = []
        for rang, fiche in enumerate(self.fiches):
            numeros: set[int] = set()
            prepares = []
            for position, champ in enumerate(self.source.champs):
                valeur = fiche.valeurs.get(champ.nom)
                bit = 1 << position
                formes: tuple[str, ...] = ()
                if not permissions_de(champ.nature, champ.nom).valeur_entiere:
                    formes = tuple(self._chaine(j) for j in jetons(valeur, champ.nature, champ.nom))
                    for jeton in formes:
                        numero = self._numero(champ.nature.value, jeton)
                        numeros.add(numero)
                        self._champs_du_numero[numero] = self._champs_du_numero.get(numero, 0) | bit
                jours = tuple(self._chaine(j) for j in (*jours_ecrits(valeur, champ.nature, champ.nom),
                                                        *valeurs_ecrites(valeur, champ.nature, champ.nom)))
                for jour in jours:
                    numero = self._numero(JOUR, jour)
                    numeros.add(numero)
                    self._champs_du_numero[numero] = self._champs_du_numero.get(numero, 0) | bit
                prepares.append((formes, jours))
            self._prepares.append(tuple(prepares))
            lignes.append((rang + 1, " ".join(f"w{numero}" for numero in sorted(numeros))))
        for nature in self.natures:
            self.vocabulaires[nature] = Vocabulaire(j for (genre, j) in self._numeros if genre == nature.value)
        return lignes

    def candidat(self, rang: int) -> Candidat:
        champs = tuple(
            Champ.deja_plie(c.nom, c.nature, formes, jours)
            for c, (formes, jours) in zip(self.source.champs, self._prepares[rang])
        )
        return Candidat(str(rang), champs)

    def numero(self, genre: str, jeton: str) -> int | None:
        return self._numeros.get((genre, jeton))

    def frequences_des_mots(self) -> list[tuple[str, int]]:
        compte: dict[str, int] = {}
        for prepares in self._prepares:
            for champ, (formes, _) in zip(self.source.champs, prepares):
                if champ.nature is Nature.TEXTE:
                    for forme in set(formes):
                        if forme.isalpha() and len(forme) >= 4:
                            compte[forme] = compte.get(forme, 0) + 1
        return sorted(compte.items(), key=lambda paire: (-paire[1], paire[0]))

    def mots_de_la_fiche(self, rang: int) -> tuple[str, ...]:
        return tuple(forme for champ, (formes, _) in zip(self.source.champs, self._prepares[rang])
                     if champ.nature is Nature.TEXTE for forme in formes if forme.isalpha() and len(forme) >= 4)

    def poids_le_plus_fort(self, numeros: Iterable[int]) -> int:
        masque = 0
        for numero in numeros:
            masque |= self._champs_du_numero.get(numero, 0)
        return max((champ.poids for position, champ in enumerate(self.source.champs) if masque >> position & 1), default=0)


    def numeros_des_valeurs(self, lue: RequeteLue) -> dict[int, set[int]]:
        par_rang: dict[int, set[int]] = {}
        for rangs, forme in lue.valeurs:
            numero = self._numeros.get((JOUR, forme))
            if numero is not None:
                for rang in rangs:
                    par_rang.setdefault(rang, set()).add(numero)
        return par_rang

    def expression(self, lue: RequeteLue, en_cours_de_frappe: bool) -> str | None:
        clauses = []
        valeurs = self.numeros_des_valeurs(lue)
        for rang, terme, debut_permis in lue.termes_a_comparer(en_cours_de_frappe):
            numeros: set[int] = set(valeurs.get(rang, ()))
            for nature in self.natures:
                for mot, _ in mots_admis(terme, self.vocabulaires[nature], nature, debut_permis=debut_permis,
                                         approche_permise=True, seuil=lue.seuil):
                    numeros.add(self._numeros[(nature.value, mot)])
            if not numeros:
                return None
            clauses.append("(" + " OR ".join(f"w{numero}" for numero in sorted(numeros)) + ")")
        for _, jour in lue.dates:
            numero = self._numeros.get((JOUR, jour.isoformat()))
            if numero is None:
                return None
            clauses.append(f"w{numero}")
        return " AND ".join(clauses) or None


class Magasin:

    def __init__(self, fts5: bool | None = None) -> None:
        disponible = fts5_disponible() if fts5 is None else fts5
        if fts5 and not fts5_disponible():
            raise IndexIndisponible("FTS5 n'est pas disponible dans ce SQLite")
        self.fts5 = bool(disponible)
        self._verrou = threading.RLock()
        self._connexion = sqlite3.connect(":memory:", check_same_thread=False) if self.fts5 else None
        self._index: dict[tuple[str, str, str], IndexDeSource] = {}
        self._compteur = 0

    def index_de(self, instance: Any, lecteur: Lecteur, source: Source) -> IndexDeSource:
        cle = (str(getattr(instance, "instance_root", "")), lecteur.public, source.cle)
        with self._verrou:
            empreinte = source.empreinte(instance)
            actuel = self._index.get(cle)
            if actuel is not None and actuel.empreinte == empreinte:
                return actuel
            if actuel is not None and actuel.table:
                actuel.vivant = False
                self._supprimer(actuel.table)
            index = self._construire(instance, lecteur, source, empreinte)
            if index.etat.code == ILLISIBLE:
                self._index.pop(cle, None)
            else:
                self._index[cle] = index
            return index

    def _construire(self, instance: Any, lecteur: Lecteur, source: Source, empreinte: str) -> IndexDeSource:
        try:
            etat, fiches = source.lire(instance, lecteur)
        except ERREURS_DE_LECTURE as erreur:
            return IndexDeSource(source, empreinte, Etat(ILLISIBLE, raison_de(erreur)), ())
        if etat.code != LUE:
            return IndexDeSource(source, empreinte, etat, ())
        index = IndexDeSource(source, empreinte, etat, fiches)
        try:
            lignes = index.inscrire()
            if self.fts5:
                self._remplir(index, lignes)
        except (*ERREURS_DE_LECTURE, sqlite3.Error) as erreur:
            return IndexDeSource(source, empreinte, Etat(ILLISIBLE, f"index : {raison_de(erreur)}"), ())
        return index

    def _remplir(self, index: IndexDeSource, lignes: list[tuple[int, str]]) -> None:
        assert self._connexion is not None
        self._compteur += 1
        index.table = f"i{self._compteur}"
        self._connexion.execute(f"CREATE VIRTUAL TABLE {index.table} {_FORME_DE_LA_TABLE}")
        self._connexion.executemany(f"INSERT INTO {index.table}(rowid, m) VALUES (?, ?)", lignes)

    def _supprimer(self, table: str) -> None:
        assert self._connexion is not None
        self._connexion.execute(f"DROP TABLE IF EXISTS {table}")

    def rangs_candidats(self, index: IndexDeSource, lue: RequeteLue, en_cours_de_frappe: bool) -> list[int]:
        if index.table is None:
            return list(range(len(index.fiches)))
        expression = index.expression(lue, en_cours_de_frappe)
        if expression is None:
            return []
        with self._verrou:
            if not index.vivant:
                return list(range(len(index.fiches)))
            try:
                lignes = self._connexion.execute(
                    f"SELECT rowid FROM {index.table} WHERE {index.table} MATCH ? ORDER BY rowid", (expression,)
                ).fetchall()
            except sqlite3.Error as erreur:
                raise IndexIndisponible(f"la requête à l'index a échoué : {raison_de(erreur)}") from erreur
        return [ligne[0] - 1 for ligne in lignes]

    def rangs_du_palier(self, index: IndexDeSource, expression: str, depuis: int, limite: int) -> list[int]:
        if index.table is None:
            raise IndexIndisponible("cet index n'a pas de table : le repli juge toutes les fiches")
        with self._verrou:
            if not index.vivant:
                raise IndexReconstruit("l'index a été reconstruit pendant la recherche")
            try:
                lignes = self._connexion.execute(
                    f"SELECT rowid FROM {index.table} WHERE {index.table} MATCH ? AND rowid >= ? ORDER BY rowid LIMIT ?",
                    (expression, depuis + 1, limite),
                ).fetchall()
            except sqlite3.Error as erreur:
                raise IndexIndisponible(f"la requête à l'index a échoué : {raison_de(erreur)}") from erreur
        return [ligne[0] - 1 for ligne in lignes]

    def vocabulaire(self, instance: Any, lecteur: Lecteur, source: Source) -> dict[Nature, Vocabulaire]:
        return self.index_de(instance, lecteur, source).vocabulaires
