# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

from ..vault import gouvernance_store
from . import _suivis_schema as schema
from ._suivis_import import Lecture

MAGASIN_ABSENT = "absent"
MAGASIN_DECLARE = "declare"


@dataclass(frozen=True)
class Journal:

    magasin: str
    suivis: list[dict[str, str]]
    evenements: list[dict[str, str]]
    imports: list[dict[str, str]]


def _inserer(connection: sqlite3.Connection, table: str, colonnes: tuple[str, ...], valeurs: Mapping[str, str]) -> None:
    noms = ", ".join(f'"{nom}"' for nom in colonnes)
    marques = ", ".join("?" for _ in colonnes)
    connection.execute(
        f'INSERT INTO "{table}" ({noms}) VALUES ({marques})',
        tuple(valeurs.get(nom, "") for nom in colonnes),
    )


def _prochain_numero(connection: sqlite3.Connection, annee: str) -> str:
    numeros = [
        int(fin)
        for (suivi_id,) in connection.execute(
            f'SELECT suivi_id FROM "{schema.TABLE_SUIVIS}" WHERE suivi_id LIKE ?',
            (f"S-{annee}-%",),
        )
        for fin in (suivi_id.rsplit("-", 1)[-1],)
        if fin.isdigit()
    ]
    return "S-%s-%03d" % (annee, max(numeros, default=0) + 1)


def ecrire(instance: Any, lecture: Lecture, *, maintenant: datetime) -> str:
    ecrit_le = maintenant.isoformat(timespec="seconds")
    with gouvernance_store.connexion(instance) as connection:
        schema.assurer_tables(connection)
        with connection:
            (deja,) = connection.execute(f'SELECT COUNT(*) FROM "{schema.TABLE_IMPORTS}"').fetchone()
            import_id = "I-%s-%03d" % (maintenant.strftime("%Y%m%d-%H%M%S"), deja + 1)
            par_cle = {
                cle: suivi_id
                for suivi_id, cle in connection.execute(
                    f'SELECT suivi_id, cle_source FROM "{schema.TABLE_SUIVIS}"'
                )
            }
            for ligne in sorted(lecture.nouveaux_suivis, key=lambda l: (l["date"], int(l["ligne"]))):
                suivi_id = _prochain_numero(connection, ligne["date"][:4])
                par_cle[ligne["cle"]] = suivi_id
                _inserer(connection, schema.TABLE_SUIVIS, schema.COLONNES_SUIVIS, {
                    **ligne, "suivi_id": suivi_id, "cle_source": ligne["cle"],
                    "provenance": schema.PROVENANCE_IMPORT, "import_id": import_id,
                    "ecrit_le": ecrit_le,
                })
            for ligne in lecture.evenements:
                _inserer(connection, schema.TABLE_EVENEMENTS, schema.COLONNES_EVENEMENTS, {
                    **ligne, "suivi_id": par_cle[ligne["cle"]], "import_id": import_id,
                    "ecrit_le": ecrit_le,
                })
            _inserer(connection, schema.TABLE_IMPORTS, schema.COLONNES_IMPORTS, {
                "import_id": import_id, "empreinte_fichier": lecture.empreinte_fichier,
                "lu_le": ecrit_le, "lues": str(lecture.lues),
                "acceptees": str(lecture.acceptees), "refusees": str(lecture.refusees),
                "deja_vues": str(lecture.deja_vues),
            })
    return import_id


def lire_journal(instance: Any) -> Journal:
    try:
        gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return Journal(MAGASIN_ABSENT, [], [], [])
    return Journal(
        MAGASIN_DECLARE,
        gouvernance_store.lire(instance, table=schema.TABLE_SUIVIS, ordre="suivi_id"),
        gouvernance_store.lire(
            instance, table=schema.TABLE_EVENEMENTS, ordre=schema.ORDRE_EVENEMENTS
        ),
        gouvernance_store.lire(
            instance, table=schema.TABLE_IMPORTS, ordre="lu_le DESC, import_id DESC"
        ),
    )
