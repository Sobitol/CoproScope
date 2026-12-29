# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3

from ...vault import gouvernance_store
from .. import _ajout_seul as aj
from ..ancres import schema as ancres_schema
from . import declaration as d
from . import vocabulaire as v

TABLE_DOSSIERS = "dossiers_decision"
TABLE_CHOIX = "dossiers_choix"
TABLE_RETRAITS = "dossiers_retraits"

COLONNES: dict[str, tuple[str, ...]] = {
    TABLE_DOSSIERS: ("dossier", "type", "nature", "titre", "origine", "auteur", "regle", "ecrit_a"),
    TABLE_CHOIX: (
        "choix_id", "dossier", "attendue", "geste", "doc_id", "passage_doc", "page_debut", "page_fin", "zone",
        "raison_suggeree", "raison", "designe", "origine", "auteur", "regle", "ecrit_a",
    ),
    TABLE_RETRAITS: ("retrait_id", "doc_id", "dossier", "mouvement", "raison", "origine", "auteur", "regle", "ecrit_a"),
}
CLES: dict[str, tuple[str, ...]] = {
    TABLE_DOSSIERS: ("dossier",),
    TABLE_CHOIX: ("choix_id",),
    TABLE_RETRAITS: ("retrait_id",),
}
TABLES: tuple[str, ...] = tuple(COLONNES)

LISTES_FERMEES: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    TABLE_DOSSIERS: (
        ("type", tuple(d.TYPES)),
        ("nature", tuple(n.cle for n in d.NATURES_DE_DOSSIER)),
        ("origine", (v.ORIGINE_HUMAINE,)),
    ),
    TABLE_CHOIX: (
        ("geste", v.GESTES),
        ("raison_suggeree", ("",) + tuple(v.RAISONS_DE_SUGGESTION)),
        ("origine", (v.ORIGINE_HUMAINE,)),
    ),
    TABLE_RETRAITS: (
        ("mouvement", v.MOUVEMENTS_DE_RETRAIT),
        ("origine", (v.ORIGINE_HUMAINE,)),
    ),
}


def declencheurs() -> dict[str, str]:
    textes: dict[str, str] = {}
    for table in TABLES:
        textes.update(aj.declencheurs(table, CLES[table], LISTES_FERMEES.get(table, ())))
    return textes


def poser_les_refus(connection: sqlite3.Connection) -> tuple[str, ...]:
    return aj.poser_les_refus(connection, declencheurs())


def assurer_tables(connection: sqlite3.Connection) -> None:
    ancres_schema.assurer_tables(connection)
    for table in TABLES:
        gouvernance_store.ensure_schema(connection, COLONNES[table], table=table, cles=CLES[table])
    connection.executescript(
        f"""
        CREATE INDEX IF NOT EXISTS idx_{TABLE_CHOIX}_dossier ON "{TABLE_CHOIX}"("dossier", "attendue");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_RETRAITS}_dossier ON "{TABLE_RETRAITS}"("dossier");
        """
    )
    poser_les_refus(connection)
