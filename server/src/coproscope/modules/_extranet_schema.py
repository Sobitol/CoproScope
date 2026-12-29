from __future__ import annotations


RUBRIQUE_PARCOURUE = "PARCOURUE"
RUBRIQUE_NON_EXPLOREE = "NON_EXPLOREE"
RUBRIQUE_ECHEC = "ECHEC"

ETATS_RUBRIQUE = (RUBRIQUE_PARCOURUE, RUBRIQUE_NON_EXPLOREE, RUBRIQUE_ECHEC)

CLOTURE_ATTESTEE = "ATTESTEE"
CLOTURE_CONSTATEE = "CONSTATEE"
CLOTURE_AUCUNE = "AUCUNE"

CLOTURES = (CLOTURE_ATTESTEE, CLOTURE_CONSTATEE, CLOTURE_AUCUNE)

EMPLACEMENT_QUALIFIE = "QUALIFIE"
EMPLACEMENT_INDETERMINE = "INDETERMINE"

CONTENU_VERIFIE = "VERIFIE"
CONTENU_NON_VERIFIE = "NON_VERIFIE"

ORIGINE_EXTRAIT = "EXTRAIT"
ORIGINE_CORRIGE = "CORRIGE_HUMAIN"

SEPARATEUR_EMPLACEMENT = "\x1f"


COLONNES_PASSAGES = (
    "passage_id",
    "editeur",
    "espace",
    "debut",
    "fin",
    "profil",
    "doc_id",
    "origine",
)
CLES_PASSAGES = ("passage_id", "origine")

COLONNES_RUBRIQUES = (
    "passage_id",
    "rubrique_code",
    "rubrique_libelle",
    "etat",
    "cloture",
    "nb_pieces",
    "motif",
    "doc_id",
    "origine",
)
CLES_RUBRIQUES = ("passage_id", "rubrique_code", "origine")

COLONNES_PIECES = (
    "passage_id",
    "rubrique_code",
    "rang",
    "groupe",
    "libelle",
    "emplacement",
    "emplacement_qualite",
    "nom_serveur",
    "empreinte",
    "contenu_etat",
    "doc_id",
    "origine",
)
CLES_PIECES = ("passage_id", "rubrique_code", "rang", "origine")

TABLES: dict[str, tuple[tuple[str, ...], tuple[str, ...], str]] = {
    "extranet_passages": (COLONNES_PASSAGES, CLES_PASSAGES, "debut DESC, passage_id DESC"),
    "extranet_rubriques": (
        COLONNES_RUBRIQUES,
        CLES_RUBRIQUES,
        "passage_id DESC, rubrique_code",
    ),
    "extranet_pieces": (
        COLONNES_PIECES,
        CLES_PIECES,
        "passage_id DESC, rubrique_code, CAST(rang AS INTEGER)",
    ),
}

INDEX: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("extranet_pieces", "idx_extranet_pieces_emp", ("emplacement",)),
    ("extranet_pieces", "idx_extranet_pieces_passage", ("passage_id", "rubrique_code")),
    ("extranet_rubriques", "idx_extranet_rubriques_passage", ("passage_id",)),
)


def emplacement(rubrique_code: str, groupe: str, libelle: str) -> tuple[str, str]:
    rubrique_code = (rubrique_code or "").strip()
    groupe = (groupe or "").strip()
    libelle = (libelle or "").strip()
    if not rubrique_code or not libelle:
        return "", EMPLACEMENT_INDETERMINE
    cle = SEPARATEUR_EMPLACEMENT.join((rubrique_code, groupe, libelle))
    return cle, EMPLACEMENT_QUALIFIE


def composantes(cle: str) -> tuple[str, str, str]:
    morceaux = [m for m in (cle or "").split(SEPARATEUR_EMPLACEMENT)]
    while len(morceaux) < 3:
        morceaux.append("")
    return morceaux[0], morceaux[1], " | ".join(m for m in morceaux[2:] if m)
