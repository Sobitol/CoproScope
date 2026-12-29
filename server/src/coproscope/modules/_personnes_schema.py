from __future__ import annotations


MASQUER = "MASQUER"
PRESERVER = "PRESERVER"
MASQUAGE_A_DECIDER = "A_DECIDER"
MASQUAGES = (MASQUER, PRESERVER, MASQUAGE_A_DECIDER)

NATURE_PHYSIQUE = "physique"
NATURE_MORALE = "morale"
NATURES = (NATURE_PHYSIQUE, NATURE_MORALE)

DROIT_PLEINE_PROPRIETE = "pleine_propriete"
DROIT_INDIVISION = "indivision"
DROIT_USUFRUIT = "usufruit"
DROIT_NUE_PROPRIETE = "nue_propriete"
DROITS = (DROIT_PLEINE_PROPRIETE, DROIT_INDIVISION, DROIT_USUFRUIT, DROIT_NUE_PROPRIETE)

RELATIONS_PERSONNES = ("nom_commercial", "gerant", "associe", "representant", "indivision")

SOURCE_LISTE = "LISTE_NOMINATIVE"
SOURCE_HUMAINE = "SAISIE_HUMAINE"
SOURCES_ENTITE = (SOURCE_LISTE, SOURCE_HUMAINE)

CANDIDAT_EN_ATTENTE = "EN_ATTENTE"
CANDIDAT_RATTACHE = "RATTACHE"
CANDIDAT_CREE = "CREE"
CANDIDAT_EXCLU = "EXCLU"
CANDIDAT_ETATS = (CANDIDAT_EN_ATTENTE, CANDIDAT_RATTACHE, CANDIDAT_CREE, CANDIDAT_EXCLU)


TABLE_PERSONNES = "personnes"
PERSONNE_FIELDS = (
    "personne_id",
    "doc_id",
    "origine",
    "nature",
    "alias",
    "racine",
    "nom_normalise",
    "prenom_normalise",
    "nom_source",
    "prenom_source",
    "masquage",
    "compte",
    "source",
    "vu_le",
)
PERSONNE_CLES = ("personne_id", "origine")
PERSONNE_ORDRE = "nom_normalise, prenom_normalise"


TABLE_LOTS = "lots_copropriete"
LOT_FIELDS = (
    "lot_id",
    "doc_id",
    "origine",
    "reference",
    "cle_repartition",
    "tantiemes",
    "base_tantiemes",
    "vu_le",
)
LOT_CLES = ("lot_id", "cle_repartition", "origine")
LOT_ORDRE = "reference, cle_repartition"


TABLE_RATTACHEMENTS = "rattachements_lot"
RATTACHEMENT_FIELDS = (
    "rattachement_id",
    "doc_id",
    "origine",
    "personne_id",
    "lot_id",
    "droit",
    "quote_part",
    "date_piece",
    "source",
    "vu_le",
)
RATTACHEMENT_CLES = ("rattachement_id", "origine")
RATTACHEMENT_ORDRE = "date_piece DESC, lot_id"


TABLE_LIENS_PERSONNES = "liens_personnes"
LIEN_PERSONNE_FIELDS = (
    "lien_id",
    "doc_id",
    "origine",
    "personne_source",
    "relation",
    "personne_cible",
    "date_piece",
    "vu_le",
)
LIEN_PERSONNE_CLES = ("lien_id", "origine")
LIEN_PERSONNE_ORDRE = "personne_source, relation"


TABLE_CANDIDATS = "candidats_personnes"
CANDIDAT_FIELDS = (
    "candidat_id",
    "doc_id",
    "origine",
    "forme",
    "racine_normalisee",
    "occurrences",
    "nb_documents",
    "motif",
    "appariement_propose",
    "etat",
    "personne_id",
    "justification",
    "vu_le",
)
CANDIDAT_CLES = ("candidat_id", "origine")
CANDIDAT_ORDRE = "CAST(nb_documents AS INTEGER) DESC, CAST(occurrences AS INTEGER) DESC"


TABLES = {
    TABLE_PERSONNES: (PERSONNE_FIELDS, PERSONNE_CLES, PERSONNE_ORDRE),
    TABLE_LOTS: (LOT_FIELDS, LOT_CLES, LOT_ORDRE),
    TABLE_RATTACHEMENTS: (RATTACHEMENT_FIELDS, RATTACHEMENT_CLES, RATTACHEMENT_ORDRE),
    TABLE_LIENS_PERSONNES: (LIEN_PERSONNE_FIELDS, LIEN_PERSONNE_CLES, LIEN_PERSONNE_ORDRE),
    TABLE_CANDIDATS: (CANDIDAT_FIELDS, CANDIDAT_CLES, CANDIDAT_ORDRE),
}
