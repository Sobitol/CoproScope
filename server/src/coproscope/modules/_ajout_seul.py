# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterable, Iterator, Mapping, Sequence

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


def declencheurs(
    table: str,
    cles: Sequence[str],
    listes_fermees: Sequence[tuple[str, Sequence[str]]] = (),
) -> dict[str, str]:
    textes: dict[str, str] = {}
    quand = {
        "i": ' WHEN EXISTS (SELECT 1 FROM "%s" WHERE %s)' % (
            table, " AND ".join('"%s" = NEW."%s"' % (c, c) for c in cles)),
        "r": ' WHEN EXISTS (SELECT 1 FROM "%s" WHERE rowid = NEW.rowid)' % table,
    }
    for sorte, (moment, regle) in AJOUT_SEUL.items():
        nom = "%s_ajout_seul_%s" % (table, sorte)
        message = _echapper("%s : ajout seul, %s" % (table, regle))
        textes[nom] = (f'CREATE TRIGGER {nom} BEFORE {moment} ON "{table}"{quand.get(sorte, "")} '
                       f"BEGIN SELECT RAISE(ABORT, '{message}'); END")
    for colonne, admises in listes_fermees:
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


def poser_les_refus(connection: sqlite3.Connection, attendus: Mapping[str, str]) -> tuple[str, ...]:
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


@contextmanager
def transaction(cx: sqlite3.Connection) -> Iterator[None]:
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


def ligne(row: sqlite3.Row | None) -> dict[str, str]:
    return {nom: ("" if row[nom] is None else str(row[nom])) for nom in row.keys()} if row else {}
