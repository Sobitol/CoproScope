from __future__ import annotations

from collections import defaultdict


CHAMPS_DE_LA_DENOMINATION = (
    "doc_id",
    "instance_id",
    "entity_id",
    "sha256",
    "original_path",
    "file_name",
    "extension",
    "size_bytes",
    "last_modified",
    "first_seen",
    "source_zone",
    "source_kind",
    "scope",
)

CHAMPS_DE_TENUE_DE_LIGNE = (
    "classification_status",
    "classification_decided_at",
    "classification_decided_by",
    "notes",
    "status_ocr",
    "text_path",
    "page_count",
    "text_char_count",
    "extraction_level",
    "text_quality",
    "ocr_engine",
    "docling_path",
    "layout_path",
    "ai_review_status",
    "privacy_review_status",
    "redaction_status",
    "redaction_mode",
    "redacted_path",
    "redacted_sha256",
    "redaction_map_id",
)

CHAMPS_EXEMPTES = frozenset(CHAMPS_DE_LA_DENOMINATION) | frozenset(CHAMPS_DE_TENUE_DE_LIGNE)

CHAMPS_DU_VERDICT_CONNUS = frozenset({
    "lot",
    "document_type",
    "suspected_date",
    "emitter",
    "sensitivity",
    "raw_max_college",
    "derivative_max_college",
    "publication_form",
    "restriction_reasons",
    "personal_data_level",
    "ip_status",
    "ai_processing_ceiling",
    "derivative_ai_ceiling",
    "review_required",
    "policy_confidence",
    "required_transformations",
    "screening_signals",
})

MENTION_DESACCORD = "Desaccord entre denominations de meme empreinte"
MENTION_LECTURE_PARTIELLE = "Lecture partielle entre denominations de meme empreinte"


def champs_du_verdict_sur_le_contenu(colonnes) -> tuple[str, ...]:
    return tuple(colonne for colonne in colonnes if colonne not in CHAMPS_EXEMPTES)


def _colonnes(rows: list[dict]) -> list[str]:
    vues: list[str] = []
    connues: set[str] = set()
    for row in rows:
        for colonne in row:
            if colonne not in connues:
                connues.add(colonne)
                vues.append(colonne)
    return vues


def _empreinte(row: dict) -> str:
    return (row.get("sha256") or "").strip().lower()


def grouper_par_empreinte(rows: list[dict]) -> dict[str, list[dict]]:
    groupes: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        empreinte = _empreinte(row)
        if empreinte:
            groupes[empreinte].append(row)
    return {e: g for e, g in sorted(groupes.items()) if len(g) > 1}


def _denominations(groupe: list[dict]) -> str:
    noms = sorted({(r.get("file_name") or r.get("original_path") or "?") for r in groupe})
    return ", ".join(noms)


def reconcilier_par_empreinte(rows: list[dict]) -> dict[str, object]:
    sans_empreinte = sum(1 for row in rows if not _empreinte(row))
    groupes = grouper_par_empreinte(rows)
    confrontes = champs_du_verdict_sur_le_contenu(_colonnes(rows))
    desaccords = 0
    lectures_partielles = 0
    champs_en_desaccord: set[str] = set()

    for empreinte, groupe in groupes.items():
        court = empreinte[:12]
        noms = _denominations(groupe)
        for champ in confrontes:
            valeurs = [(row.get(champ) or "").strip() for row in groupe]
            pleines = sorted({valeur for valeur in valeurs if valeur})
            if len(pleines) > 1:
                desaccords += 1
                champs_en_desaccord.add(champ)
                note = (
                    f"{MENTION_DESACCORD}: {champ} vaut "
                    + " / ".join(pleines)
                    + f" selon la denomination ({len(groupe)} lignes pour l'empreinte"
                    f" {court}: {noms}). Une empreinte identifie un contenu, pas une"
                    " denomination: aucune ne tranche seule, et rien n'est elu ici."
                )
                for row in groupe:
                    row["notes"] = append_note(row.get("notes", ""), note)
                    if row.get("classification_status") == "AUTO_CLASSIFIED":
                        row["classification_status"] = CLASSIFICATION_DOUBT_STATUS
            elif pleines and "" in valeurs:
                lectures_partielles += 1
                lues = sum(1 for valeur in valeurs if valeur)
                note = (
                    f"{MENTION_LECTURE_PARTIELLE}: {champ} lu ({pleines[0]}) sur"
                    f" {lues} des {len(groupe)} denominations de l'empreinte {court}"
                    f" ({noms}), absent sur les autres. Une absence n'est pas une"
                    " seconde valeur et ne s'herite pas d'une denomination a"
                    " l'autre: la valeur manquante se demande."
                )
                for row in groupe:
                    if not (row.get(champ) or "").strip():
                        row["notes"] = append_note(row.get("notes", ""), note)

    return {
        "groupes": len(groupes),
        "desaccords": desaccords,
        "lectures_partielles": lectures_partielles,
        "lignes_sans_empreinte": sans_empreinte,
        "champs_en_desaccord": ";".join(sorted(champs_en_desaccord)),
    }

PRIORITE_DESACCORD = "P1"
PRIORITE_LECTURE_PARTIELLE = "P2"

STATUT_DEMANDE = "A_CLASSER"


def demandes_de_divergence(rows: list[dict]) -> list[dict[str, str]]:
    demandes: list[dict[str, str]] = []
    confrontes = champs_du_verdict_sur_le_contenu(_colonnes(rows))
    for empreinte, groupe in grouper_par_empreinte(rows).items():
        court = empreinte[:12]
        noms = _denominations(groupe)
        ids = ";".join(sorted((row.get("doc_id") or "").strip()
                              for row in groupe if (row.get("doc_id") or "").strip()))
        for champ in confrontes:
            valeurs = [(row.get(champ) or "").strip() for row in groupe]
            pleines = sorted({valeur for valeur in valeurs if valeur})
            if len(pleines) > 1:
                demandes.append({
                    "request_id": f"DIV-{court}-{champ}",
                    "source_ref": court,
                    "priority": PRIORITE_DESACCORD,
                    "status": STATUT_DEMANDE,
                    "subject": (
                        f"Deux valeurs incompatibles pour « {champ} » sur un "
                        "seul et même contenu"
                    ),
                    "expected_piece": (
                        f"la valeur de « {champ} » qui fait foi, parmi : "
                        + " / ".join(pleines)
                    ),
                    "reason": (
                        f"{len(groupe)} dénominations portent le même contenu "
                        f"({noms}) et n'en donnent pas la même lecture. Une "
                        "empreinte identifie un contenu, pas une dénomination : "
                        "aucune ne tranche seule, et rien n'est élu ici."
                    ),
                    "related_doc_ids": ids,
                    "evidence_paths": "",
                    "suggested_diligence": (
                        "Faire trancher par une personne : dire laquelle des "
                        "valeurs vaut, et sur quelle pièce elle se fonde."
                    ),
                })
            elif pleines and "" in valeurs:
                lues = sum(1 for valeur in valeurs if valeur)
                demandes.append({
                    "request_id": f"PAR-{court}-{champ}",
                    "source_ref": court,
                    "priority": PRIORITE_LECTURE_PARTIELLE,
                    "status": STATUT_DEMANDE,
                    "subject": (
                        f"« {champ} » n'est lu que sur une partie des "
                        "dénominations d'un même contenu"
                    ),
                    "expected_piece": f"la valeur de « {champ} » pour ce contenu",
                    "reason": (
                        f"Lu ({pleines[0]}) sur {lues} des {len(groupe)} "
                        f"dénominations de l'empreinte {court} ({noms}), absent "
                        "sur les autres. Une absence n'est pas une seconde "
                        "valeur et ne s'hérite pas d'une dénomination à l'autre."
                    ),
                    "related_doc_ids": ids,
                    "evidence_paths": "",
                    "suggested_diligence": (
                        "Demander la valeur manquante plutôt que de la reprendre "
                        "de l'autre dénomination."
                    ),
                })
    return demandes
