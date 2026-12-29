# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3

from ...vault import gouvernance_store

TABLE_TICKETS = "tickets"
TABLE_ELEMENTS = "ticket_elements"
TABLE_INTERLOCUTEURS = "interlocuteurs"
TABLE_JOURNAL = "ticket_journal"
TABLE_LIENS = "ticket_liens"
TABLE_IMPORTS = "ticket_imports"
TABLE_IMPORT_REFUS = "ticket_import_refus"
TABLE_IMPORT_TRACE = "ticket_import_trace"
TABLE_IMPORT_OUI = "ticket_import_oui"

COLONNES: dict[str, tuple[str, ...]] = {
    TABLE_TICKETS: ("ticket_id", "numero", "ancien_numero", "provenance", "cree_par_ligne", "ecrit_le"),
    TABLE_ELEMENTS: ("element_id", "nature", "ticket_origine", "cree_par_ligne", "ecrit_le"),
    TABLE_INTERLOCUTEURS: ("interlocuteur_id", "cree_par_ligne", "ecrit_le"),
    TABLE_JOURNAL: (
        "ligne_id", "type", "ticket_id", "element_id", "date_fait", "auteur", "source",
        "contenu", "import_id", "ordre", "ecrit_le",
    ),
    TABLE_LIENS: (
        "lien_id", "source_kind", "source_id", "relation", "target_kind", "target_id",
        "provenance", "regle", "passage_id", "preuve", "repond_a_lien", "auteur", "ligne_id",
        "ordre", "ecrit_le",
    ),
    TABLE_IMPORTS: (
        "import_id", "registre", "empreinte_fichier", "lu_le", "lues", "migrees",
        "non_reprises", "refusees", "deja_vues",
    ),
    TABLE_IMPORT_REFUS: ("import_id", "registre", "ligne", "champ", "raison"),
    TABLE_IMPORT_TRACE: (
        "registre", "identifiant_source", "empreinte_ligne", "objet_kind", "objet_id", "import_id",
    ),
    TABLE_IMPORT_OUI: ("lot", "empreinte", "oui_le", "passe_le", "auteur", "ordre"),
}
CLES: dict[str, tuple[str, ...]] = {
    TABLE_TICKETS: ("ticket_id",),
    TABLE_ELEMENTS: ("element_id",),
    TABLE_INTERLOCUTEURS: ("interlocuteur_id",),
    TABLE_JOURNAL: ("ligne_id",),
    TABLE_LIENS: ("lien_id",),
    TABLE_IMPORTS: ("import_id",),
    TABLE_IMPORT_REFUS: ("import_id", "ligne", "champ"),
    TABLE_IMPORT_TRACE: ("registre", "identifiant_source", "objet_kind"),
    TABLE_IMPORT_OUI: ("ordre",),
}
TABLES: tuple[str, ...] = tuple(COLONNES)

ORDRE_JOURNAL = "date_fait, CAST(ordre AS INTEGER)"
ORDRE_LIENS = "CAST(ordre AS INTEGER)"

TYPES_TICKET = ("incident", "demande", "travaux")
SANS_TYPE = "sans_type"
LIBELLES_TYPES = {"incident": "Incident", "demande": "Demande", "travaux": "Travaux", SANS_TYPE: "Sans type"}

SANS_NIVEAU = "sans_niveau"
ORDRE_DES_NIVEAUX = ("urgent", SANS_NIVEAU, "moyennement_urgent", "pas_urgent")
NIVEAUX_URGENCE = tuple(niveau for niveau in ORDRE_DES_NIVEAUX if niveau != SANS_NIVEAU)
LIBELLES_NIVEAUX = {"urgent": "Urgent", SANS_NIVEAU: "Sans niveau", "moyennement_urgent": "Moyennement urgent",
                    "pas_urgent": "Pas urgent"}
JAMAIS_QUALIFIE, NIVEAU_RETIRE, ECHU = "jamais_qualifie", "niveau_retire", "echu"

DOCUMENT_A_RATTACHER = "document à rattacher"

PIECES_DUES = ("a_demander", "demandee")
RECEPTION_NON_NOTEE = "reception_non_notee"
NATURES_ELEMENT = ("signalement", "piece", "etape")
PROVENANCES_TICKET = ("geste", "migration")

TYPES_LIGNE = (
    "ouverture", "objet", "description", "type_ticket", "concerne", "note", "echange_note",
    "signalement_ouvert", "signalement_detache", "ne_pas_prevenir",
    "piece_creee", "piece_demandee", "piece_relancee", "piece_abandonnee", "pas_la_bonne_piece",
    "piece_recue",
    "etape_ajoutee", "etape_modifiee", "etape_franchie",
    "echeance", "nature_message", "ne_regle_pas", "attribution",
    "urgence_declaree", "urgence_levee", "constat",
    "cloture", "reouverture",
    "cloture_groupee", "cloture_groupee_defaite",
    "prochaine_action", "etat_lu_au_registre", "interlocuteur",
    "annulation", "passage_de_regle", "relu", "pas_de_document",
    "relance_preparee",
)

GENRES = (
    "ticket", "signalement", "piece", "etape", "ligne", "document", "acte", "personne", "lot",
    "interlocuteur",
    "cle",
    "assemblee", "operation",
)
GENRES_RESERVES = {"message": "L4", "facture": "L3", "devis": "L3"}

RELATIONS = (
    "cite", "signale", "repond_a", "apporte_la_piece", "franchit_l_etape", "informe",
    "regle_par", "regroupe_dans", "lie_a", "concerne_le_lot", "decision_de",
    "intervient",
    "concerne", "a_dans_la_boucle", "depense_supportee_par",
)
RELATIONS_RESERVEES = {"devis_de": "L3", "facture_de": "L3"}

PROVENANCES = ("pose", "propose", "confirme", "refuse", "defait", "migration")
PROVENANCES_RESERVEES = {"ticket_actif": "L5"}
PROVENANCES_DECISIVES = ("pose", "confirme", "refuse", "defait", "migration")
PROVENANCES_EN_VIGUEUR = ("pose", "confirme", "migration")
PROVENANCES_HUMAINES = ("pose", "confirme", "refuse", "defait")

CATEGORIES_CONNUES = (
    "conseil_syndical", "syndic", "coproprietaire", "occupant", "entreprise", "prestataire",
    "assureur", "expert", "architecte", "notaire", "gardien", "assemblee_generale", "autre",
)
CATEGORIES_NON_ATTENDUES = ("coproprietaire", "occupant", "non_reconnu")
CATEGORIES_NON_ENTREPRISES = (*CATEGORIES_NON_ATTENDUES, "conseil_syndical", "syndic", "assemblee_generale")
CATEGORIES_ENTREPRISES = (
    "entreprise", "prestataire", "assureur", "expert", "architecte", "notaire", "gardien", "autre",
)


def est_une_entreprise(categorie: str) -> bool:
    return bool(categorie) and categorie not in CATEGORIES_NON_ENTREPRISES

CANAUX = (
    "courriel", "appel", "courrier", "recommande", "extranet", "depot", "reunion", "visite",
    "autre", "inconnu",
)
ATTENDUS = ("reponse", "piece", "intervention", "avis", "date")
NATURES_MESSAGE = (
    "pour_information", "attend_reponse", "pas_une_vraie_reponse", "vraie_reponse",
    "accuse_automatique", "envoi_groupe",
)
QUI_SIGNALE = ("personne", "occupant", "non_reconnu")
MOTIFS_CLOTURE = ("resolu", "sans_suite", "regroupe_dans", "regle_par", "clos_au_registre")

AUTEUR_PAR_DEFAUT = "membre_non_designe"
AUTEUR_DE_LA_REPRISE = "reprise_des_registres"
AUTEUR_DE_LA_DECLARATION = "declaration_de_coproscope"
SOURCE_SAISIE = "saisie"
SOURCE_REGISTRE = "registre"


AJOUT_SEUL: dict[str, tuple[str, str]] = {
    "u": ("UPDATE", "une ligne écrite ne se modifie pas : ajouter la ligne qui corrige ou qui annule"),
    "d": ("DELETE", "une ligne écrite ne s'efface pas : ajouter la ligne qui annule"),
    "i": ("INSERT", "un ajout ne reprend pas la clé d'une ligne écrite"),
    "r": ("INSERT", "un ajout ne reprend pas le rowid d'une ligne écrite"),
}


def nom_du_declencheur(table: str, sorte: str) -> str:
    return "%s_ajout_seul_%s" % (table, sorte)


def _cles_uniques(connection: sqlite3.Connection, table: str) -> list[tuple[str, ...]]:
    cles = set()
    for index in connection.execute(f'PRAGMA index_list("{table}")').fetchall():
        if not index[2]:
            continue
        colonnes = tuple(colonne[2] for colonne in connection.execute(f'PRAGMA index_info("{index[1]}")').fetchall())
        if index[4] or not colonnes or None in colonnes:
            raise gouvernance_store.SchemaDeGouvernanceDivergent(
                f"table '{table}' : l'index unique '{index[1]}' est partiel ou porte sur une expression ; l'ajout "
                "seul ne sait pas en lire la clé, et ne la laisse pas sans refus en silence."
            )
        cles.add(colonnes)
    return sorted(cles)


def declencheurs_ajout_seul(connection: sqlite3.Connection) -> dict[str, str]:
    textes = {}
    for table in TABLES:
        cles = _cles_uniques(connection, table)
        quand = {
            "i": ' WHEN EXISTS (SELECT 1 FROM "%s" WHERE %s)' % (table, " OR ".join(
                "(%s)" % " AND ".join('"%s" = NEW."%s"' % (colonne, colonne) for colonne in cle) for cle in cles)),
            "r": ' WHEN EXISTS (SELECT 1 FROM "%s" WHERE rowid = NEW.rowid)' % table,
        }
        for sorte, (moment, regle) in AJOUT_SEUL.items():
            if sorte == "i" and not cles:
                continue
            nom = nom_du_declencheur(table, sorte)
            message = ("%s : ajout seul, %s" % (table, regle)).replace("'", "''")
            textes[nom] = (f'CREATE TRIGGER {nom} BEFORE {moment} ON "{table}"{quand.get(sorte, "")} '
                           f"BEGIN SELECT RAISE(ABORT, '{message}'); END")
    return textes


def _gardes(connection: sqlite3.Connection) -> dict[str, str]:
    return {ligne[0]: ligne[1] for ligne in connection.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'trigger'").fetchall()}


def poser_ajout_seul(connection: sqlite3.Connection) -> tuple[str, ...]:
    if all(_gardes(connection).get(nom) == texte for nom, texte in declencheurs_ajout_seul(connection).items()):
        return ()
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        attendus, gardes = declencheurs_ajout_seul(connection), _gardes(connection)
        refaits = tuple(nom for nom, texte in attendus.items() if gardes.get(nom) != texte)
        for nom in refaits:
            if nom in gardes:
                connection.execute(f'DROP TRIGGER "{nom}"')
            connection.execute(attendus[nom])
    return refaits


def assurer_tables(connection: sqlite3.Connection) -> None:
    for table in TABLES:
        gouvernance_store.ensure_schema(
            connection, COLONNES[table], table=table, cles=CLES[table]
        )
    connection.executescript(
        f"""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_{TABLE_TICKETS}_numero
            ON "{TABLE_TICKETS}"("numero");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_JOURNAL}_ticket_id
            ON "{TABLE_JOURNAL}"("ticket_id");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_JOURNAL}_element_id
            ON "{TABLE_JOURNAL}"("element_id");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_LIENS}_source
            ON "{TABLE_LIENS}"("source_kind", "source_id");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_LIENS}_cible
            ON "{TABLE_LIENS}"("target_kind", "target_id");
        CREATE INDEX IF NOT EXISTS idx_{TABLE_ELEMENTS}_ticket_origine
            ON "{TABLE_ELEMENTS}"("ticket_origine");
        """
    )
    poser_ajout_seul(connection)
