from __future__ import annotations

from collections.abc import Mapping


STATUT_LU_ET_DECIDE = "AUTO_CLASSIFIED"

STATUT_ACCEPTE_PAR_UN_HUMAIN = "ACCEPTED"

STATUT_PIECE_DE_DEMONSTRATION = "DEMO_CLASSIFIED"

CLASSEMENT_ETABLI: frozenset[str] = frozenset(
    {
        STATUT_LU_ET_DECIDE,
        STATUT_ACCEPTE_PAR_UN_HUMAIN,
        STATUT_PIECE_DE_DEMONSTRATION,
    }
)


MOTIF_STATUT_INCONNU = (
    "Statut de classement non interprete par cette version: a verifier a la main."
)

MOTIFS_DE_REMONTEE: dict[str, str] = {
    "": "Aucun statut de classement enregistre pour cette piece.",
    "PENDING": "Aucune proposition de type n'a encore ete faite.",
    "A_CLASSER": "Aucun type n'a pu être décidé. Pièce à identifier à la main.",
    "PROPOSED": "Type propose, pas encore accepte par un humain.",
    "A_RECLASSER": "Contenu lu, mais le titre attendu manque: type a confirmer.",
    "TEXTE_INSUFFISANT": (
        "Aucun texte exploitable a lire: le type n'est ni confirme, ni infirme."
    ),
}


def normaliser_statut(statut: object) -> str:
    return str(statut or "").strip().upper()


def classement_est_etabli(statut: object) -> bool:
    return normaliser_statut(statut) in CLASSEMENT_ETABLI


def doit_remonter_a_l_humain(statut: object) -> bool:
    return not classement_est_etabli(statut)


def motif_de_remontee(statut: object) -> str:
    normalise = normaliser_statut(statut)
    if normalise in CLASSEMENT_ETABLI:
        return ""
    return MOTIFS_DE_REMONTEE.get(normalise, MOTIF_STATUT_INCONNU)


def statut_est_connu(statut: object) -> bool:
    normalise = normaliser_statut(statut)
    return normalise in CLASSEMENT_ETABLI or normalise in MOTIFS_DE_REMONTEE


TYPE_A_CLASSER = "A_CLASSER"

TYPES_SANS_AFFIRMATION = frozenset({"", TYPE_A_CLASSER})


def normaliser_type(document_type: object) -> str:
    return str(document_type or "").strip().upper()


def type_est_etabli(document_type: object) -> bool:
    return normaliser_type(document_type) not in {
        normaliser_type(valeur) for valeur in TYPES_SANS_AFFIRMATION
    }


def type_doit_remonter_a_l_humain(document_type: object) -> bool:
    return not type_est_etabli(document_type)


CHAMP_GESTE_LE = "classification_decided_at"
CHAMP_GESTE_PAR = "classification_decided_by"
AUTEUR_NON_IDENTIFIE = "non identifié"


def statut_apres_un_choix_humain(document_type: object) -> str:
    if type_est_etabli(document_type):
        return STATUT_ACCEPTE_PAR_UN_HUMAIN
    return TYPE_A_CLASSER


def geste_humain(heure: str, auteur: str = "") -> dict[str, str]:
    return {CHAMP_GESTE_LE: heure, CHAMP_GESTE_PAR: (auteur or "").strip() or AUTEUR_NON_IDENTIFIE}


def tenue_par_un_humain(ligne: Mapping[str, object]) -> bool:
    if str(ligne.get(CHAMP_GESTE_LE) or "").strip():
        return True
    return normaliser_statut(ligne.get("classification_status")) == STATUT_ACCEPTE_PAR_UN_HUMAIN
