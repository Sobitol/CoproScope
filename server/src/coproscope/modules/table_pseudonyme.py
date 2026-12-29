from __future__ import annotations

from typing import Any, Iterable, Sequence

from ..core.libelle_public import libelle_public_document
from ..vault import gouvernance_store
from .biffageops import load_corpus_salt, value_alias


TABLE = "documents_pseudonymes"

CLES: tuple[str, ...] = ("doc_id", "origine")

COLONNES: tuple[str, ...] = (
    "doc_id",
    "origine",
    "type_document",
    "date_presumee",
    "libelle_public",
    "nom_depose_pseudo",
    "fournisseur_pseudo",
    "depose_par_pseudo",
    "depose_par_utilisateur",
    "depose_le",
)

UTILISATEUR_LOCAL = "local"


def pseudonymiser_valeur(sel: bytes, categorie: str, valeur: str) -> str:

    texte = (valeur or "").strip()
    if not texte:
        return ""
    return value_alias(sel, categorie, texte)


def ligne_pour_document(
    sel: bytes,
    row: dict[str, str],
    *,
    depose_le: str = "",
    depose_par: str = UTILISATEUR_LOCAL,
    origine: str = gouvernance_store.ORIGINE_EXTRAIT,
) -> dict[str, str]:

    doc_id = (row.get("doc_id") or "").strip()
    return {
        "doc_id": doc_id,
        "origine": origine,
        "type_document": (row.get("document_type") or "").strip(),
        "date_presumee": (row.get("suspected_date") or "").strip(),
        "libelle_public": libelle_public_document(row),
        "nom_depose_pseudo": pseudonymiser_valeur(
            sel, "NOMFICHIER", row.get("file_name") or ""
        ),
        "fournisseur_pseudo": pseudonymiser_valeur(
            sel, "FOURNISSEUR", row.get("emitter") or ""
        ),
        "depose_par_pseudo": pseudonymiser_valeur(sel, "DEPOSANT", depose_par),
        "depose_par_utilisateur": depose_par,
        "depose_le": (depose_le or row.get("first_seen") or "").strip(),
    }


def enregistrer(
    instance: Any,
    lignes: Iterable[dict[str, str]],
    doc_ids: Sequence[str],
) -> int:

    return gouvernance_store.remplacer_pour_documents(
        instance,
        COLONNES,
        list(lignes),
        list(doc_ids),
        table=TABLE,
        cles=CLES,
    )


def lire(instance: Any) -> list[dict[str, str]]:

    return gouvernance_store.lire(instance, table=TABLE, ordre="doc_id")
