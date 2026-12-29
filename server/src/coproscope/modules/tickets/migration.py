# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterator

from ...core.common import read_csv
from ...vault import gouvernance_store
from . import schema
from .contenu import GesteRefuse, identifiant_valide
from .ecriture import Ecrivain, nouvel_identifiant
from .verrou import DECLARATION

MIGREE, NON_REPRISE, REFUSEE, DEJA_VUE = "migree", "non_reprise", "refusee", "deja_vue"


@dataclass
class CompteRendu:

    registre: str
    lues: int = 0
    migrees: int = 0
    non_reprises: int = 0
    refusees: int = 0
    deja_vues: int = 0
    presumees_machine: int = 0
    refus: dict[str, int] = field(default_factory=dict)
    remarques: dict[str, int] = field(default_factory=dict)

    def compter(self, issue: str, raison: str = "") -> None:
        self.lues += 1
        setattr(self, issue + "s", getattr(self, issue + "s") + 1)
        if issue == REFUSEE:
            self.refus[raison] = self.refus.get(raison, 0) + 1

    def en_table(self) -> dict[str, Any]:
        return {"registre": self.registre, "lues": self.lues, "migrees": self.migrees,
                "non_reprises": self.non_reprises, "refusees": self.refusees, "deja_vues": self.deja_vues,
                "presumees_machine": self.presumees_machine, "refus_par_raison": dict(sorted(self.refus.items())),
                "remarques": dict(sorted(self.remarques.items()))}


@dataclass(frozen=True)
class Forme:

    nom: str
    colonnes: tuple[str, ...]
    identifiant: Callable[[dict[str, str]], str]
    migrer: Callable[["Contexte", dict[str, str], int], tuple[str, str]]
    libres: tuple[str, ...] = ()
    colonne_identifiant: str = ""
    ecrivains: tuple[Callable[..., Any], ...] = field(default=(), metadata=DECLARATION)


@dataclass
class Contexte:

    ecrivain: Ecrivain
    import_id: str
    registre: str
    inventaire: frozenset[str]
    compte: CompteRendu
    tickets_par_source: dict[tuple[str, str], str]
    interlocuteurs: dict[str, str]
    objet_id: str = ""

    def ligne(
        self, type_ligne: str, contenu: dict[str, Any], ticket_id: str, date_fait: str = "", element_id: str = "",
        ligne_id: str = "",
    ) -> str:
        return self.ecrivain.ligne(
            type_ligne, contenu, ticket_id=ticket_id, element_id=element_id, date_fait=date_fait,
            source=schema.SOURCE_REGISTRE, import_id=self.import_id, ligne_id=ligne_id,
        )

    def cloturer(self, ticket_id: str, signalements: Any = (), date_fait: str = "", texte: str = "") -> str:
        ligne_ticket = nouvel_identifiant("LG")
        contenu: dict[str, Any] = {"motif": "clos_au_registre", **({"texte": texte} if texte else {})}
        for signalement in signalements:
            self.ligne("cloture", {**contenu, "groupe": ligne_ticket}, ticket_id, date_fait, element_id=signalement)
        return self.ligne("cloture", contenu, ticket_id, date_fait, ligne_id=ligne_ticket)

    def remarquer(self, remarque: str) -> None:
        self.compte.remarques[remarque] = self.compte.remarques.get(remarque, 0) + 1

    def interlocuteur(self, categorie: str) -> str:
        return self.interlocuteurs[categorie]

    def doc(self, valeur: str) -> str:
        valeur = (valeur or "").strip()
        return valeur if valeur in self.inventaire else ""


def empreinte(ligne: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(ligne, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def forme_la_plus_proche(entete: list[str], formes: list[Forme]) -> tuple[Forme | None, str]:
    for forme in formes:
        if tuple(entete) == forme.colonnes:
            return forme, ""
    if not formes:
        return None, "aucune forme connue"
    proche = max(formes, key=lambda f: len(set(f.colonnes) & set(entete)) / len(set(f.colonnes) | set(entete)))
    manquantes = sorted(set(proche.colonnes) - set(entete))
    en_trop = len(set(entete) - set(proche.colonnes))
    ordre = "" if manquantes or en_trop else " ; mêmes colonnes dans un autre ordre"
    return None, "en-tête d'une forme inconnue (plus proche : %s ; manquantes : %s ; colonnes en trop : %d%s)" % (
        proche.nom, ", ".join(manquantes) or "aucune", en_trop, ordre)


def identifiant_de_trace(identifiant: str) -> str:
    if identifiant_valide(identifiant):
        return identifiant
    return "empreinte-" + hashlib.sha256(identifiant.encode("utf-8")).hexdigest()[:32]


def _deja(connection: sqlite3.Connection, registre: str, identifiant: str) -> str | None:
    row = connection.execute(
        f'SELECT empreinte_ligne FROM "{schema.TABLE_IMPORT_TRACE}" WHERE registre = ? AND identifiant_source = ? '
        "AND objet_kind IN ('ticket', 'ligne') LIMIT 1", (registre, identifiant),
    ).fetchone()
    return None if row is None else str(row[0])


def migrer_registre(
    ecrivain: Ecrivain, forme: Forme, chemin: Path, *, inventaire: frozenset[str],
    tickets_par_source: dict[tuple[str, str], str], interlocuteurs: dict[str, str],
) -> CompteRendu:
    _, lignes = read_csv(chemin)
    return migrer_lignes(
        ecrivain, forme, lignes, hashlib.sha256(chemin.read_bytes()).hexdigest(), inventaire=inventaire,
        tickets_par_source=tickets_par_source, interlocuteurs=interlocuteurs,
    )


def migrer_lignes(
    ecrivain: Ecrivain, forme: Forme, lignes: list[dict[str, str]], empreinte_source: str, *,
    inventaire: frozenset[str], tickets_par_source: dict[tuple[str, str], str], interlocuteurs: dict[str, str],
) -> CompteRendu:
    compte = CompteRendu(forme.nom)
    import_id = nouvel_identifiant("IM")
    contexte = Contexte(ecrivain, import_id, forme.nom, inventaire, compte, tickets_par_source, interlocuteurs)
    for numero, ligne in enumerate(lignes, start=2):
        ligne = {cle: (valeur or "") for cle, valeur in ligne.items() if cle is not None}
        identifiant = identifiant_de_trace(forme.identifiant(ligne))
        trace = _deja(ecrivain.connexion, forme.nom, identifiant)
        if trace is not None:
            if trace == empreinte(ligne):
                compte.compter(DEJA_VUE)
            else:
                _refuser(contexte, numero, "ligne", "modifiée depuis la migration")
            continue
        contexte.objet_id = ""
        ecrivain.connexion.execute("SAVEPOINT ligne")
        try:
            issue, raison = forme.migrer(contexte, ligne, numero)
        except GesteRefuse as exc:
            issue, raison = REFUSEE, "contenu hors forme : " + str(exc)
        if issue == REFUSEE:
            ecrivain.connexion.execute("ROLLBACK TO ligne")
            ecrivain.connexion.execute("RELEASE ligne")
            _refuser(contexte, numero, raison.split(" : ")[0], raison)
            continue
        ecrivain.connexion.execute("RELEASE ligne")
        compte.compter(issue)
        if issue == NON_REPRISE:
            continue
        ecrivain.inserer_trace(schema.TABLE_IMPORT_TRACE, {
            "registre": forme.nom, "identifiant_source": identifiant, "empreinte_ligne": empreinte(ligne),
            "objet_kind": "ligne" if forme.nom == "journal_demandes" else "ticket",
            "objet_id": contexte.objet_id, "import_id": import_id,
        })
    ecrivain.inserer_trace(schema.TABLE_IMPORTS, {
        "import_id": import_id, "registre": forme.nom, "empreinte_fichier": empreinte_source, "lu_le": ecrivain.ecrit_le,
        "lues": compte.lues, "migrees": compte.migrees, "non_reprises": compte.non_reprises,
        "refusees": compte.refusees, "deja_vues": compte.deja_vues,
    })
    return compte


def _refuser(contexte: Contexte, numero: int, champ: str, raison: str) -> None:
    contexte.compte.compter(REFUSEE, raison)
    contexte.ecrivain.inserer_trace(schema.TABLE_IMPORT_REFUS, {
        "import_id": contexte.import_id, "registre": contexte.registre, "ligne": numero,
        "champ": champ[:40], "raison": raison,
    })


@contextmanager
def connexion_de_migration(instance: Any, *, essai: bool) -> Iterator[sqlite3.Connection]:
    if not essai:
        with gouvernance_store.connexion(instance) as connection:
            yield connection
        return
    with closing(sqlite3.connect(":memory:")) as copie:
        copie.row_factory = sqlite3.Row
        chemin = gouvernance_store.store_path(instance)
        if chemin.exists():
            with closing(sqlite3.connect("%s?mode=ro" % chemin.resolve().as_uri(), uri=True)) as source:
                source.backup(copie)
        yield copie


def ecrivain_sur(connection: sqlite3.Connection, *, auteur: str, maintenant: datetime) -> Ecrivain:
    schema.assurer_tables(connection)
    connection.execute("BEGIN IMMEDIATE")
    return Ecrivain(connection, auteur=auteur, maintenant=maintenant)
