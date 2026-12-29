from __future__ import annotations

from ._runtime import *


def _enrichit_depuis_le_screening(table: DataTable, screening: DataTable) -> DataTable:

    par_doc = {row.get("doc_id", ""): row for row in screening.rows if row.get("doc_id")}
    if not par_doc:
        return table
    enrichies = []
    for row in table.rows:
        source = par_doc.get(row.get("doc_id", ""))
        if source:
            for champ in ("document_type", "suspected_date"):
                if not row.get(champ) and source.get(champ):
                    row = {**row, champ: source[champ]}
        enrichies.append(row)
    return DataTable(path=table.path, fields=table.fields, rows=enrichies)


def _privacy_model(instance: InstanceConfig) -> dict[str, object]:
    paths = _privacy_paths(instance)
    screening_brut = _read_table(paths["screening"])
    screening = _safe_privacy_rows(screening_brut)
    redactions = _read_table(paths["redactions"])
    queue = _safe_privacy_rows(_enrichit_depuis_le_screening(_read_table(paths["queue"]), screening_brut))
    from ...modules._verdict_de_lecture import (
        comptes_de_diffusion,
        phrase_des_pieces_a_lire,
        pieces_a_lire,
        points_a_traiter,
    )
    from ...modules.lisibilite import refus_dates
    from ..libelles_diffusion import diffusion_de_la_piece

    documents = _read_table(instance.register("documents")).rows
    refus = refus_dates(instance)
    par_piece = {row.get("doc_id", ""): row for row in documents}
    comptes = comptes_de_diffusion(documents, refus)
    for brut, row in zip(screening_brut.rows, screening.rows):
        diffusion = diffusion_de_la_piece({**brut, **par_piece.get(brut.get("doc_id", ""), {})}, refus)
        row["etat_de_lecture"] = diffusion["etat"]
        row["display_review_status"] = diffusion["ligne"]
        row["lecture_en_attente"] = diffusion["lecture"]
    points = points_a_traiter(screening_brut.rows, documents, refus)
    a_traiter = {id(ligne) for ligne, _piece, _etat in points}
    review_rows = [row for brut, row in zip(screening_brut.rows, screening.rows) if id(brut) in a_traiter]
    review_counts = _counter(screening.rows, "privacy_review_status")
    hors_de_la_file, dans_la_file = pieces_a_lire(points, documents, refus)
    justification_required = [row for row in screening.rows if row.get("review_justification_required")]
    priority_order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "": 4}
    queue_rows = sorted(
        queue.rows,
        key=lambda row: (
            priority_order.get(row.get("remediation_priority", ""), 4),
            row.get("queue_status", ""),
            row.get("file_name", "") or row.get("doc_id", ""),
        ),
    )
    return {
        "paths": paths,
        "screening": screening,
        "redactions": redactions,
        "queue": queue,
        "queue_rows": queue_rows,
        "review_rows": review_rows,
        "review_counts": review_counts,
        "review_summary": {
            "to_arbitrate": comptes["a_arbitrer"],
            "not_yet_read": comptes["pas_encore_lus"],
            "to_read_in_queue": dans_la_file,
            "read_note": phrase_des_pieces_a_lire(hors_de_la_file, dans_la_file),
            "others": comptes["autres"],
            "total": comptes["total"],
            "blocked": review_counts.get("BLOQUE", 0),
            "raw": review_counts.get("DIFFUSABLE_BRUT", 0),
            "redaction": review_counts.get("DIFFUSABLE_APRES_BIFFAGE", 0),
            "aggregation": review_counts.get("DIFFUSABLE_APRES_AGREGATION", 0),
            "justification_required": len(justification_required),
        },
        "priority_counts": _counter(screening.rows, "remediation_priority"),
        "queue_counts": _counter(queue.rows, "queue_status"),
        "report": _public_report(_read_report(paths["report"])),
        "artifacts": [
            _artifact(instance, "Screening confidentialite", paths["screening"], "csv"),
            _artifact(instance, "File de biffage", paths["queue"], "csv"),
            _artifact(instance, "Registre biffages", paths["redactions"], "csv"),
            _artifact(instance, "Rapport screening", paths["report"], "markdown"),
            _artifact(instance, "Dossier biffe", paths["redacted_dir"], "directory"),
        ],
    }
