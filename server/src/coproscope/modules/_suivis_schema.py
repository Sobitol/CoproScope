# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
import unicodedata
from typing import Sequence

from ..vault import gouvernance_store

TABLE_SUIVIS = "suivis"
TABLE_EVENEMENTS = "suivi_evenements"
TABLE_IMPORTS = "suivi_imports"

COLONNES_SUIVIS = (
    "suivi_id", "cle_source", "famille", "nature", "titre", "lieu", "urgent",
    "provenance", "import_id", "ecrit_le",
)
COLONNES_EVENEMENTS = (
    "evenement_id", "suivi_id", "date", "type", "acteur", "canal", "resume",
    "source_doc_id", "garant", "import_id", "ligne", "ecrit_le",
)
COLONNES_IMPORTS = (
    "import_id", "empreinte_fichier", "lu_le", "lues", "acceptees", "refusees",
    "deja_vues",
)

ORDRE_EVENEMENTS = "date, ecrit_le, CAST(ligne AS INTEGER), evenement_id"

TYPES = (
    "ouverture", "signalement", "transmission", "relance", "reponse", "piece",
    "intervention", "assurance", "depense", "annonce", "reponse_demandeur",
    "constat", "cloture", "reouverture", "note",
)
ACTEURS = (
    "vous", "syndic", "copropriétaire", "occupant", "gardien", "prestataire",
    "assureur", "expert", "notaire", "autre",
)
CANAUX = (
    "courriel", "lettre recommandée", "appel", "visite", "extranet", "réunion",
    "autre",
)
FAMILLES = ("probleme", "demande", "question", "fichier", "intervention")
GARANT_PERSONNE = "personne"
GARANT_MACHINE = "machine"
GARANTS = (GARANT_PERSONNE, GARANT_MACHINE)
SOURCE_SAISIE = "saisie"
PROVENANCE_IMPORT = "import"

CHAMPS_EVENEMENT = ("cle", "type", "date", "acteur", "canal", "garant", "resume", "source")
CHAMPS_OUVERTURE = ("famille", "nature", "titre", "lieu", "urgent")

LONGUEURS = {"cle": 200, "resume": 280, "titre": 120, "nature": 80, "lieu": 80}

LIBELLES_TYPES = {
    "ouverture": "Ouverture", "signalement": "Signalement",
    "transmission": "Transmission", "relance": "Relance", "reponse": "Réponse",
    "piece": "Pièce", "intervention": "Intervention", "assurance": "Assurance",
    "depense": "Dépense", "annonce": "Annonce",
    "reponse_demandeur": "Réponse au demandeur", "constat": "Constat",
    "cloture": "Clôture", "reouverture": "Réouverture", "note": "Note",
}
LIBELLES_FAMILLES = {
    "probleme": "Problème", "demande": "Demande", "question": "Question",
    "fichier": "Fichier", "intervention": "Intervention",
}


def plier(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte)
    sans_accents = "".join(c for c in decompose if not unicodedata.combining(c))
    return " ".join(sans_accents.lower().replace("_", " ").replace("-", " ").split())


def canonique(valeur: str, liste: Sequence[str]) -> str | None:
    cible = plier(valeur)
    for admise in liste:
        if plier(admise) == cible:
            return admise
    return None


def assurer_tables(connection: sqlite3.Connection) -> None:
    gouvernance_store.ensure_schema(
        connection, COLONNES_SUIVIS, table=TABLE_SUIVIS, cles=("suivi_id",)
    )
    gouvernance_store.ensure_schema(
        connection, COLONNES_EVENEMENTS, table=TABLE_EVENEMENTS, cles=("evenement_id",)
    )
    gouvernance_store.ensure_schema(
        connection, COLONNES_IMPORTS, table=TABLE_IMPORTS, cles=("import_id",)
    )
    connection.executescript(
        f"""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_{TABLE_SUIVIS}_cle_source
            ON "{TABLE_SUIVIS}"("cle_source");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_EVENEMENTS}_suivi_id
            ON "{TABLE_EVENEMENTS}"("suivi_id");
        """
    )
