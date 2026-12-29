# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3

from ...vault import gouvernance_store

TABLE_CONVERSATIONS = "ia_conversations"
TABLE_RELEVE = "ia_releve"
TABLES: tuple[str, ...] = (TABLE_CONVERSATIONS, TABLE_RELEVE)

GENRE_DEPART = "depart"
GENRE_ISSUE = "issue"
ISSUES: tuple[str, ...] = ("repondu", "coupe", "refuse")

COLONNES: dict[str, tuple[str, ...]] = {
    TABLE_CONVERSATIONS: ("conversation", "ouverte_le"),
    TABLE_RELEVE: (
        "envoi", "genre", "conversation", "ecrit_le", "corps", "joints", "consigne", "modele", "effort", "au_dessus",
        "issue", "code", "reponse", "jetons_lus", "jetons_ecrits", "cout_usd",
    ),
}
CLES: dict[str, tuple[str, ...]] = {TABLE_CONVERSATIONS: ("conversation",), TABLE_RELEVE: ("envoi", "genre")}


def _echapper(texte: str) -> str:
    return texte.replace("'", "''")


def _liste_sql(valeurs: tuple[str, ...]) -> str:
    return ", ".join("'%s'" % _echapper(v) for v in valeurs)


def _refus(nom: str, table: str, moment: str, regle: str, quand: str = "") -> str:
    message = _echapper("%s : %s" % (table, regle))
    return f'CREATE TRIGGER {nom} BEFORE {moment} ON "{table}"{quand} BEGIN SELECT RAISE(ABORT, \'{message}\'); END'


def declencheurs() -> dict[str, str]:
    textes: dict[str, str] = {}
    for table in TABLES:
        cle = " AND ".join('"%s" = NEW."%s"' % (c, c) for c in CLES[table])
        textes[f"{table}_ajout_seul_u"] = _refus(
            f"{table}_ajout_seul_u", table, "UPDATE", "ajout seul, une ligne écrite ne se modifie pas")
        textes[f"{table}_ajout_seul_i"] = _refus(
            f"{table}_ajout_seul_i", table, "INSERT", "ajout seul, un ajout ne reprend ni la clé ni le rowid d'une ligne écrite",
            f' WHEN EXISTS (SELECT 1 FROM "{table}" WHERE {cle}) OR EXISTS (SELECT 1 FROM "{table}" WHERE rowid = NEW.rowid)')
    textes[f"{TABLE_RELEVE}_efface_seulement_avec_sa_conversation"] = _refus(
        f"{TABLE_RELEVE}_efface_seulement_avec_sa_conversation", TABLE_RELEVE, "DELETE",
        "une ligne ne s'efface qu'avec sa conversation, par le geste d'effacement du produit",
        f' WHEN EXISTS (SELECT 1 FROM "{TABLE_CONVERSATIONS}" WHERE conversation = OLD.conversation)')
    textes[f"{TABLE_RELEVE}_genre_et_issue"] = _refus(
        f"{TABLE_RELEVE}_genre_et_issue", TABLE_RELEVE, "INSERT",
        "un départ n'a pas d'issue, une fin porte une issue de la liste fermée",
        f" WHEN NOT ((NEW.genre = '{GENRE_DEPART}' AND NEW.issue = '') "
        f"OR (NEW.genre = '{GENRE_ISSUE}' AND NEW.issue IN ({_liste_sql(ISSUES)})))")
    textes[f"{TABLE_RELEVE}_nomme_sa_conversation"] = _refus(
        f"{TABLE_RELEVE}_nomme_sa_conversation", TABLE_RELEVE, "INSERT", "une ligne nomme une conversation qui existe",
        f' WHEN NOT EXISTS (SELECT 1 FROM "{TABLE_CONVERSATIONS}" WHERE conversation = NEW.conversation)')
    textes[f"{TABLE_RELEVE}_fin_d_un_depart"] = _refus(
        f"{TABLE_RELEVE}_fin_d_un_depart", TABLE_RELEVE, "INSERT", "une fin suit un départ écrit de la même conversation",
        f" WHEN NEW.genre = '{GENRE_ISSUE}' AND NOT EXISTS (SELECT 1 FROM \"{TABLE_RELEVE}\" WHERE envoi = NEW.envoi "
        f"AND genre = '{GENRE_DEPART}' AND conversation = NEW.conversation)")
    textes[f"{TABLE_CONVERSATIONS}_efface_ses_lignes"] = (
        f'CREATE TRIGGER {TABLE_CONVERSATIONS}_efface_ses_lignes AFTER DELETE ON "{TABLE_CONVERSATIONS}" BEGIN '
        f'DELETE FROM "{TABLE_RELEVE}" WHERE conversation = OLD.conversation; END')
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
        f'CREATE INDEX IF NOT EXISTS idx_{TABLE_RELEVE}_conversation ON "{TABLE_RELEVE}"("conversation");')
    poser_les_refus(connection)
