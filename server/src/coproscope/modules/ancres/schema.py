# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from typing import Iterable

from ...vault import gouvernance_store
from . import vocabulaire as v

TABLE_ANCRES = "ancres"
TABLE_SOURCES = "ancres_sources"
TABLE_CORRESPONDANCE = "ancres_correspondance"
TABLE_LIENS = "ancres_liens"

COLONNES: dict[str, tuple[str, ...]] = {
    TABLE_ANCRES: ("ancre", "genre_objet", "cle", "attribut", "provenance", "regle", "ecrit_le"),
    TABLE_SOURCES: (
        "genre_source", "source", "ligne_source", "genre_objet", "ancre", "empreinte", "provenance",
        "issue", "raison", "preuve", "regle", "ecrit_le",
    ),
    TABLE_CORRESPONDANCE: ("ancien_genre", "ancien_id", "ancre", "regle", "ecrit_le"),
    TABLE_LIENS: ("ancre_a", "relation", "ancre_b", "provenance", "preuve", "regle", "ecrit_le"),
}
CLES: dict[str, tuple[str, ...]] = {
    TABLE_ANCRES: ("ancre",),
    TABLE_SOURCES: ("genre_source", "source", "ligne_source", "genre_objet"),
    TABLE_CORRESPONDANCE: ("ancien_genre", "ancien_id", "ancre"),
    TABLE_LIENS: ("ancre_a", "relation", "ancre_b"),
}
TABLES: tuple[str, ...] = tuple(COLONNES)

LISTES_FERMEES: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    TABLE_ANCRES: (("genre_objet", v.GENRES_OBJET), ("provenance", v.PROVENANCES)),
    TABLE_SOURCES: (
        ("genre_source", v.GENRES_SOURCE), ("genre_objet", v.GENRES_OBJET), ("provenance", v.PROVENANCES),
        ("issue", v.ISSUES), ("raison", tuple(v.RAISONS)),
    ),
    TABLE_CORRESPONDANCE: (("ancien_genre", v.ANCIENS_GENRES),),
    TABLE_LIENS: (("relation", v.RELATIONS), ("provenance", v.PROVENANCES)),
}

AJOUT_SEUL: dict[str, tuple[str, str]] = {
    "u": ("UPDATE", "une ligne écrite ne se modifie pas : ajouter une ligne de correction"),
    "d": ("DELETE", "une ligne écrite ne s'efface pas : ajouter la ligne qui annule"),
    "i": ("INSERT", "un ajout ne reprend pas la clé d'une ligne écrite"),
    "r": ("INSERT", "un ajout ne reprend pas le rowid d'une ligne écrite"),
}


def _echapper(texte: str) -> str:
    return texte.replace("'", "''")


def _liste_sql(valeurs: Iterable[str]) -> str:
    return ", ".join("'%s'" % _echapper(valeur) for valeur in valeurs)


def declencheurs() -> dict[str, str]:
    cles_uniques = {table: [CLES[table]] for table in TABLES}
    cles_uniques[TABLE_ANCRES].append(("genre_objet", "cle"))
    textes: dict[str, str] = {}
    for table in TABLES:
        quand = {
            "i": ' WHEN EXISTS (SELECT 1 FROM "%s" WHERE %s)' % (table, " OR ".join(
                "(%s)" % " AND ".join('"%s" = NEW."%s"' % (c, c) for c in cle) for cle in cles_uniques[table])),
            "r": ' WHEN EXISTS (SELECT 1 FROM "%s" WHERE rowid = NEW.rowid)' % table,
        }
        for sorte, (moment, regle) in AJOUT_SEUL.items():
            nom = "%s_ajout_seul_%s" % (table, sorte)
            message = _echapper("%s : ajout seul, %s" % (table, regle))
            textes[nom] = (f'CREATE TRIGGER {nom} BEFORE {moment} ON "{table}"{quand.get(sorte, "")} '
                           f"BEGIN SELECT RAISE(ABORT, '{message}'); END")
        for colonne, admises in LISTES_FERMEES.get(table, ()):
            nom = "%s_liste_%s" % (table, colonne)
            message = _echapper("%s : la colonne %s ne prend qu'une valeur de la liste fermée" % (table, colonne))
            textes[nom] = (
                f'CREATE TRIGGER {nom} BEFORE INSERT ON "{table}" '
                f'WHEN NEW."{colonne}" IS NULL OR NEW."{colonne}" NOT IN ({_liste_sql(admises)}) '
                f"BEGIN SELECT RAISE(ABORT, '{message}'); END")
    return textes


def _gardes(connection: sqlite3.Connection) -> dict[str, str]:
    return {nom: texte for nom, texte in connection.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'trigger'").fetchall()}


def poser_les_refus(connection: sqlite3.Connection) -> tuple[str, ...]:
    attendus = declencheurs()
    if all(_gardes(connection).get(nom) == texte for nom, texte in attendus.items()):
        return ()
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        gardes = _gardes(connection)
        refaits = tuple(nom for nom, texte in attendus.items() if gardes.get(nom) != texte)
        for nom in refaits:
            if nom in gardes:
                connection.execute(f'DROP TRIGGER "{nom}"')
            connection.execute(attendus[nom])
    return refaits


def assurer_tables(connection: sqlite3.Connection) -> None:
    for table in TABLES:
        gouvernance_store.ensure_schema(connection, COLONNES[table], table=table, cles=CLES[table])
    connection.executescript(
        f"""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_{TABLE_ANCRES}_genre_cle
            ON "{TABLE_ANCRES}"("genre_objet", "cle");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_ANCRES}_attribut
            ON "{TABLE_ANCRES}"("genre_objet", "attribut");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_SOURCES}_ancre ON "{TABLE_SOURCES}"("ancre");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_SOURCES}_source ON "{TABLE_SOURCES}"("genre_source", "source");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_CORRESPONDANCE}_ancre ON "{TABLE_CORRESPONDANCE}"("ancre");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_LIENS}_b ON "{TABLE_LIENS}"("ancre_b");
        """
    )
    poser_les_refus(connection)
