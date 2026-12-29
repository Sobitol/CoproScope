# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from ...vault import gouvernance_store
from . import contenu as contenu_mod
from . import schema

MAGASIN_ABSENT = "absent"
MAGASIN_DECLARE = "declare"


@dataclass(frozen=True)
class Ligne:

    ligne_id: str
    type: str
    ticket_id: str
    element_id: str
    date_fait: str
    auteur: str
    source: str
    contenu: Mapping[str, Any]
    import_id: str
    ordre: int
    ecrit_le: str


@dataclass(frozen=True)
class Magasin:

    etat: str
    tickets: tuple[Mapping[str, str], ...] = ()
    elements: tuple[Mapping[str, str], ...] = ()
    interlocuteurs: tuple[Mapping[str, str], ...] = ()
    journal: tuple[Ligne, ...] = ()
    liens: tuple[Mapping[str, str], ...] = ()
    reprises: tuple[Mapping[str, str], ...] = ()
    imports: tuple[Mapping[str, str], ...] = ()

    @property
    def derniere_reprise(self) -> str:
        return max(trace["passe_le"] for trace in self.reprises)[:10] if self.reprises else ""

    def ligne(self, ligne_id: str) -> Ligne | None:
        return next((ligne for ligne in self.journal if ligne.ligne_id == ligne_id), None)

    def ticket(self, ticket_id: str) -> Mapping[str, str] | None:
        return next((t for t in self.tickets if t["ticket_id"] == ticket_id), None)

    def element(self, element_id: str) -> Mapping[str, str] | None:
        return next((e for e in self.elements if e["element_id"] == element_id), None)

    def lien(self, lien_id: str) -> Mapping[str, str] | None:
        return next((l for l in self.liens if l["lien_id"] == lien_id), None)

    def interlocuteur(self, interlocuteur_id: str) -> Mapping[str, str] | None:
        return next((i for i in self.interlocuteurs if i["interlocuteur_id"] == interlocuteur_id), None)

    @property
    def categories_des_interlocuteurs(self) -> Mapping[str, str]:
        derniere: dict[str, str] = {}
        for ligne in self.journal:
            if ligne.type == "interlocuteur":
                derniere[str(ligne.contenu["interlocuteur"])] = str(ligne.contenu["categorie"])
        return derniere

    def entreprises_connues(self) -> tuple[str, ...]:
        derniere: dict[str, Mapping[str, Any]] = {}
        for ligne in self.journal:
            if ligne.type == "interlocuteur":
                derniere[str(ligne.contenu["interlocuteur"])] = ligne.contenu
        return tuple(i for i, d in derniere.items()
                     if schema.est_une_entreprise(str(d.get("categorie", ""))) and not d.get("personne"))

    def interlocuteurs_de(self, categorie: str) -> tuple[str, ...]:
        return tuple(i for i, c in self.categories_des_interlocuteurs.items() if c == categorie)


def compte_de_import(ligne: Mapping[str, Any], colonne: str) -> int | None:
    brut = ligne.get(colonne)
    texte = "" if brut is None else str(brut).strip()
    try:
        return int(texte) if texte else None
    except ValueError:
        return None


def _ligne(row: Mapping[str, str]) -> Ligne:
    return Ligne(
        ligne_id=row["ligne_id"], type=row["type"], ticket_id=row["ticket_id"] or "",
        element_id=row["element_id"] or "", date_fait=row["date_fait"], auteur=row["auteur"],
        source=row["source"], contenu=contenu_mod.relire(row["contenu"] or ""),
        import_id=row["import_id"] or "", ordre=int(row["ordre"] or 0), ecrit_le=row["ecrit_le"],
    )


def _assembler(lire_table: Callable[[str, str], list[Mapping[str, str]]]) -> Magasin:
    return Magasin(
        etat=MAGASIN_DECLARE,
        tickets=tuple(lire_table(schema.TABLE_TICKETS, "numero")),
        elements=tuple(lire_table(schema.TABLE_ELEMENTS, "rowid")),
        interlocuteurs=tuple(lire_table(schema.TABLE_INTERLOCUTEURS, "rowid")),
        journal=tuple(_ligne(row) for row in lire_table(schema.TABLE_JOURNAL, schema.ORDRE_JOURNAL)),
        liens=tuple(lire_table(schema.TABLE_LIENS, schema.ORDRE_LIENS)),
        reprises=tuple(lire_table(schema.TABLE_IMPORT_OUI, "passe_le, CAST(ordre AS INTEGER)")),
        imports=tuple(lire_table(schema.TABLE_IMPORTS, "lu_le, rowid")),
    )


def lire(instance: Any) -> Magasin:
    try:
        gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return Magasin(MAGASIN_ABSENT)
    return _assembler(lambda table, ordre: gouvernance_store.lire(instance, table=table, ordre=ordre))


def lire_connexion(connection: sqlite3.Connection) -> Magasin:

    def lire_table(table: str, ordre: str) -> list[Mapping[str, str]]:
        curseur = connection.execute(f'SELECT * FROM "{table}" ORDER BY {ordre}')
        noms = [colonne[0] for colonne in curseur.description]
        return [{nom: (valeur or "") for nom, valeur in zip(noms, row)} for row in curseur]

    return _assembler(lire_table)
