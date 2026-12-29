from __future__ import annotations

from collections.abc import Iterable


CHAMPS_DERIVES: frozenset[str] = frozenset(
    {
        "doc_id",
        "sha256",
        "instance_id",
        "entity_id",
        "redacted_sha256",
        "redaction_map_id",
        "size_bytes",
        "page_count",
        "text_char_count",
        "first_seen",
        "last_modified",
        "suspected_date",
        "privacy_reviewed_at",
        "classification_decided_at",
        "scope",
        "extension",
        "source_kind",
        "document_type",
        "status_ocr",
        "classification_status",
        "extraction_level",
        "text_quality",
        "ocr_engine",
        "ai_review_status",
        "sensitivity",
        "raw_max_college",
        "derivative_max_college",
        "publication_form",
        "personal_data_level",
        "ip_status",
        "ai_processing_ceiling",
        "review_required",
        "policy_confidence",
        "required_transformations",
        "privacy_review_status",
        "review_status_recommendation",
        "review_justification_required",
        "redaction_status",
        "redaction_mode",
    }
)

CHAMPS_RELUS_DE_TIERS: frozenset[str] = frozenset({"source_zone"})


def est_texte_de_tiers(colonne: str) -> bool:

    return (colonne or "").strip() not in CHAMPS_DERIVES


def colonnes_de_tiers(colonnes: Iterable[str]) -> tuple[str, ...]:

    return tuple(nom for nom in colonnes if nom and est_texte_de_tiers(nom))


def colonnes_non_declarees(colonnes: Iterable[str]) -> tuple[str, ...]:

    connus = CHAMPS_DERIVES | CHAMPS_RELUS_DE_TIERS
    return tuple(sorted({nom for nom in colonnes if nom and nom not in connus}))
