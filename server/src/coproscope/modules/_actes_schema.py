from __future__ import annotations

from ._actes_identifiants import (
    MARQUE_SANS_DATE,
    _jeton,
    acte_id_decision_cs,
    acte_id_resolution,
    acte_id_urgence,
    lien_id,
)
from ._actes_dates import (
    DateNonOrdonnable,
    date_iso,
)
from ._montants import (
    MontantIllisible,
    montant_decimal,
    montant_normalise,
    sql_reel,
    sql_taux,
    taux_normalise,
)
from ._actes_vocabulaire import *
from ._actes_vocabulaire import (
    NATURE_DECISION_CS,
    NATURE_URGENCE,
    REL_FONDE_PAR,
    REL_RATIFIE_PAR,
    REL_REND_COMPTE_A,
)


EXIGENCES_LIEN: tuple[tuple[str, str, str, str], ...] = (
    (NATURE_DECISION_CS, REL_FONDE_PAR, "ARRIERE", "DELEGATION_EN_VIGUEUR"),
    (NATURE_DECISION_CS, REL_REND_COMPTE_A, "AVANT", "AG_APPROBATION_COMPTES"),
    (NATURE_URGENCE, REL_RATIFIE_PAR, "AVANT", "AG_SUIVANTE"),
)


TABLE_ACTES = "actes_autorisation"
ACTE_FIELDS = [
    "acte_id",
    "nature",
    "etat",
    "portee",
    "date_effet",
    "exercice",
    "ag_id",
    "numero",
    "sous_numero",
    "objet",
    "montant_autorise",
    "entreprise",
    "montant_source",
    "entreprise_source",
    "valide_du",
    "valide_au",
    "majorite_annoncee",
    "majorite_requise",
    "majorite_appliquee",
    "resultat",
    "resolution_id",
    "page",
    "ancre",
    "confiance",
    "doc_id",
    "origine",
]
ACTE_CLES = ("acte_id", "etat", "origine")
ACTE_ORDRE = (
    "date_effet DESC, CAST(numero AS INTEGER), CAST(sous_numero AS INTEGER), acte_id"
)

TABLE_ATTRIBUTS = "attributs_acte"
ATTRIBUT_FIELDS = [
    "attribut_id",
    "acte_id",
    "nom",
    "valeur",
    "provenance",
    "page",
    "ancre",
    "doc_id",
    "origine",
]
ATTRIBUT_CLES = ("attribut_id", "origine")
ATTRIBUT_ORDRE = "acte_id, nom"

ATTRIBUTS_CONNUS = (
    "base_repartition",
    "cle_repartition",
    "reference_dossier",
    "libelle_majorite_brut",
    "piece_jointe_nommee",
    "penalite_retard",
    "duree_contrat",
    "exercice_vise",
    "discordance_intitule_corps",
    "analyse_offres_affirmee",
    "passerelle_25_1_utilisee",
    "assiette_du_decompte",
    "part_des_voix_pour",
    "denominateur_imprime_divergent",
    "voix_pour",
    "voix_contre",
    "voix_abstention",
    "denominateur_imprime",
    "voix_relevees_brutes",
    "passerelle_25_1_citee",
    "portee_non_reconnue_motif",
)

TABLE_LIENS = "liens_gouvernance"
LIEN_FIELDS = [
    "lien_id",
    "source_kind",
    "source_id",
    "relation",
    "target_kind",
    "target_id",
    "provenance",
    "force_probatoire",
    "motif",
    "doute",
    "montant_impute",
    "libelle_cible",
    "echeance",
    "constate_le",
    "auteur",
    "page",
    "ancre",
    "doc_id",
    "origine",
    "sens",
    "nature_preuve",
    "montant_centimes",
    "ecrit_a",
]
LIEN_CLES = ("lien_id", "origine")
LIEN_ORDRE = "source_id, relation, provenance"

TABLE_DOSSIERS = "dossiers_depense"
DOSSIER_FIELDS = [
    "dossier_id",
    "exercice",
    "date_depense",
    "montant_ttc",
    "fournisseur",
    "libelle",
    "imputation",
    "imputation_motif",
    "montant_ht",
    "taux_tva_annonce",
    "tva_annoncee",
    "tva_regime",
    "aiguillage",
    "facture_doc_id",
    "ecriture_ref",
    "page",
    "ancre",
    "doc_id",
    "origine",
]
DOSSIER_CLES = ("dossier_id", "origine")
DOSSIER_ORDRE = "date_depense DESC, dossier_id"

TABLE_TRACES = "traces_controle"
TRACE_FIELDS = [
    "trace_id",
    "sujet_kind",
    "sujet_id",
    "verdict",
    "texte",
    "auteur",
    "constate_le",
    "doc_id",
    "origine",
    "controle",
    "controle_version",
    "exercice",
    "empreinte",
    "statut",
    "ecrit_a",
]
TRACE_CLES = ("trace_id", "origine")
TRACE_ORDRE = "constate_le DESC, ecrit_a DESC, trace_id"

TABLE_NOTES = "notes_de_sujet"
NOTE_FIELDS = [
    "note_id",
    "sujet_kind",
    "sujet_id",
    "controle",
    "par",
    "auteur",
    "texte",
    "texte_machine",
    "version_regle",
    "remplace",
    "etat",
    "constate_le",
    "ecrit_a",
    "doc_id",
    "origine",
]
NOTE_CLES = ("note_id", "origine")
NOTE_ORDRE = "constate_le DESC, ecrit_a DESC, note_id"

TABLE_OPERATIONS = "operations_comptes"
OPERATION_FIELDS = [
    "ligne_id",
    "operation_id",
    "fondement",
    "ancre_kind",
    "ancre_id",
    "libelle",
    "exercice",
    "etat",
    "remplace",
    "constate_le",
    "ecrit_a",
    "auteur",
    "doc_id",
    "origine",
]
OPERATION_CLES = ("ligne_id", "origine")
OPERATION_ORDRE = "operation_id, ecrit_a"

TABLES: dict[str, tuple[list[str], tuple[str, ...], str]] = {
    TABLE_ACTES: (ACTE_FIELDS, ACTE_CLES, ACTE_ORDRE),
    TABLE_ATTRIBUTS: (ATTRIBUT_FIELDS, ATTRIBUT_CLES, ATTRIBUT_ORDRE),
    TABLE_LIENS: (LIEN_FIELDS, LIEN_CLES, LIEN_ORDRE),
    TABLE_DOSSIERS: (DOSSIER_FIELDS, DOSSIER_CLES, DOSSIER_ORDRE),
    TABLE_TRACES: (TRACE_FIELDS, TRACE_CLES, TRACE_ORDRE),
    TABLE_NOTES: (NOTE_FIELDS, NOTE_CLES, NOTE_ORDRE),
    TABLE_OPERATIONS: (OPERATION_FIELDS, OPERATION_CLES, OPERATION_ORDRE),
}

INDEX: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (TABLE_LIENS, "idx_liens_source", ("source_kind", "source_id", "relation")),
    (TABLE_LIENS, "idx_liens_target", ("target_kind", "target_id", "relation")),
    (TABLE_ACTES, "idx_actes_nature", ("nature", "etat")),
    (TABLE_ACTES, "idx_actes_portee", ("portee", "date_effet")),
    (TABLE_DOSSIERS, "idx_dossiers_date", ("date_depense",)),
    (TABLE_TRACES, "idx_traces_sujet", ("sujet_kind", "sujet_id")),
    (TABLE_NOTES, "idx_notes_sujet", ("sujet_kind", "sujet_id", "controle")),
    (TABLE_OPERATIONS, "idx_operations_id", ("operation_id", "ecrit_a")),
    (TABLE_OPERATIONS, "idx_operations_ancre", ("ancre_kind", "ancre_id")),
    (TABLE_ATTRIBUTS, "idx_attributs_acte", ("acte_id", "nom")),
)


COLONNES_DATE: dict[str, tuple[str, ...]] = {
    TABLE_ACTES: ("date_effet", "valide_du", "valide_au"),
    TABLE_LIENS: ("echeance", "constate_le"),
    TABLE_DOSSIERS: ("date_depense",),
    TABLE_TRACES: ("constate_le",),
    TABLE_NOTES: ("constate_le",),
    TABLE_OPERATIONS: ("constate_le",),
}


def montant_texte(valeur: object) -> str:
    return montant_normalise(valeur)


def montant_nombre(valeur: object) -> float | None:
    montant = montant_decimal(valeur)
    return float(montant) if montant is not None else None
