# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime as dt
import secrets
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator

from ...vault import gouvernance_store
from . import schema as s
from . import vocabulaire as v


class ProvenanceRefusee(ValueError):
    pass


@dataclass(frozen=True)
class Ancre:

    ancre: str
    objet_neuf: bool = False
    source_ecrite: bool = False
    derive: bool = False
    ligne: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Equivalence:

    ancres: tuple[str, ...]
    ids: tuple[str, ...]

    @property
    def ambigu(self) -> bool:
        return len(self.ancres) > 1


def maintenant() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def jeton(genre_objet: str) -> str:
    return v.PREFIXES[genre_objet] + secrets.token_hex(10).upper()


@contextmanager
def ouvrir(instance: Any, *, ecrire: bool = True) -> Iterator[sqlite3.Connection | None]:
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        yield None
        return
    if not ecrire and not chemin.exists():
        yield None
        return
    with gouvernance_store.connexion(instance) as cx:
        if ecrire:
            s.assurer_tables(cx)
        elif not cx.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                            (s.TABLE_SOURCES,)).fetchone():
            yield None
            return
        yield cx


@contextmanager
def _transaction(cx: sqlite3.Connection) -> Iterator[None]:
    if cx.in_transaction:
        yield
        return
    cx.execute("BEGIN IMMEDIATE")
    fini = False
    try:
        yield
        cx.commit()
        fini = True
    finally:
        if not fini:
            cx.rollback()


def _ligne(row: sqlite3.Row | None) -> dict[str, str]:
    return {nom: ("" if row[nom] is None else str(row[nom])) for nom in row.keys()} if row else {}


def lire_source(cx: sqlite3.Connection, genre_source: str, source: str, ligne_source: str,
                genre_objet: str) -> dict[str, str]:
    return _ligne(cx.execute(
        f'SELECT * FROM "{s.TABLE_SOURCES}" WHERE genre_source=? AND source=? AND ligne_source=? AND genre_objet=?',
        (genre_source, source, ligne_source, genre_objet)).fetchone())


def lire_objet(cx: sqlite3.Connection, ancre: str) -> dict[str, str]:
    return _ligne(cx.execute(f'SELECT * FROM "{s.TABLE_ANCRES}" WHERE ancre=?', (ancre,)).fetchone())


def objet_de_la_cle(cx: sqlite3.Connection, genre_objet: str, cle: str) -> dict[str, str]:
    return _ligne(cx.execute(
        f'SELECT * FROM "{s.TABLE_ANCRES}" WHERE genre_objet=? AND cle=?', (genre_objet, cle)).fetchone())


def sources_de(cx: sqlite3.Connection, ancre: str) -> list[dict[str, str]]:
    return [_ligne(r) for r in cx.execute(
        f'SELECT * FROM "{s.TABLE_SOURCES}" WHERE ancre=? ORDER BY rowid', (ancre,))]


def donner_ancre(
    cx: sqlite3.Connection, *, genre_source: str, source: str, ligne_source: str, genre_objet: str,
    cle: str = "", attribut: str = "", empreinte: str = "", provenance: str = v.PROVENANCE_LUE,
    issue: str = v.ISSUE_AUCUNE, raison: str = "", preuve: str = "", rattacher_a: str = "",
) -> Ancre:
    if provenance not in v.PROVENANCES_ECRITES_PAR_LA_MACHINE:
        raise ProvenanceRefusee(
            "cette provenance ne s'écrit pas par ce code : seule une personne écrit « créée par une personne »")
    with _transaction(cx):
        deja = lire_source(cx, genre_source, source, ligne_source, genre_objet)
        if deja:
            return Ancre(deja["ancre"], derive=bool(empreinte) and deja["empreinte"] != empreinte, ligne=deja)
        objet_neuf = False
        if rattacher_a:
            if lire_objet(cx, rattacher_a).get("genre_objet") != genre_objet:
                raise ValueError("l'objet auquel rattacher n'existe pas pour ce genre")
            ancre = rattacher_a
        else:
            existant = objet_de_la_cle(cx, genre_objet, cle) if cle else {}
            if existant:
                ancre = existant["ancre"]
            else:
                ancre = jeton(genre_objet)
                objet_neuf = True
                cx.execute(
                    f'INSERT INTO "{s.TABLE_ANCRES}" ({", ".join(s.COLONNES[s.TABLE_ANCRES])}) VALUES (?,?,?,?,?,?,?)',
                    (ancre, genre_objet, cle or ancre, attribut, provenance, v.REGLE, maintenant()))
        ligne = dict(zip(s.COLONNES[s.TABLE_SOURCES], (
            genre_source, source, ligne_source, genre_objet, ancre, empreinte, provenance, issue, raison, preuve,
            v.REGLE, maintenant())))
        cx.execute(
            f'INSERT INTO "{s.TABLE_SOURCES}" ({", ".join(ligne)}) VALUES ({", ".join("?" * len(ligne))})',
            tuple(ligne.values()))
        return Ancre(ancre, objet_neuf=objet_neuf, source_ecrite=True, ligne=ligne)


def declarer_correspondance(cx: sqlite3.Connection, ancien_genre: str, ancien_id: str, ancre: str) -> bool:
    if not ancien_id or not ancre:
        return False
    with _transaction(cx):
        if cx.execute(
            f'SELECT 1 FROM "{s.TABLE_CORRESPONDANCE}" WHERE ancien_genre=? AND ancien_id=? AND ancre=?',
            (ancien_genre, ancien_id, ancre),
        ).fetchone():
            return False
        cx.execute(
            f'INSERT INTO "{s.TABLE_CORRESPONDANCE}" ({", ".join(s.COLONNES[s.TABLE_CORRESPONDANCE])}) VALUES (?,?,?,?,?)',
            (ancien_genre, ancien_id, ancre, v.REGLE, maintenant()))
        return True


def ancres_de_l_ancien(cx: sqlite3.Connection, ancien_genre: str, ancien_id: str) -> list[str]:
    return [r[0] for r in cx.execute(
        f'SELECT ancre FROM "{s.TABLE_CORRESPONDANCE}" WHERE ancien_genre=? AND ancien_id=? ORDER BY ancre',
        (ancien_genre, ancien_id))]


def anciens_de(cx: sqlite3.Connection, ancre: str, ancien_genre: str) -> list[str]:
    return [r[0] for r in cx.execute(
        f'SELECT ancien_id FROM "{s.TABLE_CORRESPONDANCE}" WHERE ancre=? AND ancien_genre=? ORDER BY ancien_id',
        (ancre, ancien_genre))]


def equivalents(cx: sqlite3.Connection | None, ancien_genre: str, ancien_id: str) -> Equivalence:
    if cx is None:
        return Equivalence((), (ancien_id,))
    ancres = tuple(ancres_de_l_ancien(cx, ancien_genre, ancien_id))
    if len(ancres) != 1:
        return Equivalence(ancres, (ancien_id,))
    ids = {ancien_id, *anciens_de(cx, ancres[0], ancien_genre)}
    return Equivalence(ancres, tuple(sorted(ids)))


def declarer_lien(cx: sqlite3.Connection, ancre_a: str, relation: str, ancre_b: str, *, preuve: str = "",
                  provenance: str = v.PROVENANCE_LUE) -> bool:
    if provenance not in v.PROVENANCES_ECRITES_PAR_LA_MACHINE:
        raise ProvenanceRefusee("cette provenance ne s'écrit pas par ce code")
    with _transaction(cx):
        if cx.execute(
            f'SELECT 1 FROM "{s.TABLE_LIENS}" WHERE ancre_a=? AND relation=? AND ancre_b=?',
            (ancre_a, relation, ancre_b),
        ).fetchone():
            return False
        cx.execute(
            f'INSERT INTO "{s.TABLE_LIENS}" ({", ".join(s.COLONNES[s.TABLE_LIENS])}) VALUES (?,?,?,?,?,?,?)',
            (ancre_a, relation, ancre_b, provenance, preuve, v.REGLE, maintenant()))
        return True


def liens_de(cx: sqlite3.Connection, ancre: str, relation: str = "") -> list[dict[str, str]]:
    ou = " AND relation=?" if relation else ""
    params = (ancre, ancre, *( (relation,) if relation else () ))
    return [_ligne(r) for r in cx.execute(
        f'SELECT * FROM "{s.TABLE_LIENS}" WHERE (ancre_a=? OR ancre_b=?){ou} ORDER BY rowid', params)]
