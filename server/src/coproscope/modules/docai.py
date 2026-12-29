from __future__ import annotations

import importlib.metadata
import json
import re
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..core._privacy_couverture import CHAMP as CHAMP_COUVERTURE, INDETERMINEE
from ..core.enceinte import annoncer_un_lancement
from ..core.common import InstanceConfig, RunContext, append_note, module_available, read_csv, relative_to, write_csv
from ..core.privacy import apply_access_policy, ensure_policy_fields
from . import copie_masquee
from ._environnement_de_tesseract import environnement_de_tesseract
from ._lecture_mots_modele import IMAGE_EXTENSIONS as IMAGE_EXTENSIONS
from ._lecture_mots_modele import (
    MOTEUR_RAPIDOCR,
    MOTEUR_TESSERACT,
    LectureDeDocument,
    LectureDePage,
    PageRendue,
    en_lecture,
)
from ._lecture_mots_moteurs import (
    choisir_les_langues,
    langues_installees,
    lecture_depuis_rapidocr,
    lecture_depuis_tsv,
    version_de_tesseract,
)
from ._lecture_mots_pages import lire_le_document, rendre_les_pages
from ._verdict_de_lecture import couverture_de_la_lecture
from .carte_des_mots import ecrire_les_mots, retirer_les_mots
from .dossier_de_lecture import DOSSIER_DES_PAGES, dossier_ouvert_a_l_ecriture


DOCAI_FIELDS = [
    "extraction_level",
    "text_quality",
    "ocr_engine",
    "docling_path",
    "layout_path",
    "ai_review_status",
]

OCR_BACKENDS = {"sidecar_ocr", "rapidocr", "tesseract_ocr", "gutenocr"}
ENRICH_BACKENDS = {"docling", "qwen_vl", "qwen-vl", "layoutlmv3", "layoutalm"}


def _read_rows(instance: InstanceConfig) -> tuple[Path, list[str], list[dict[str, str]]]:
    registry_path = instance.register("documents")
    fields, rows = read_csv(registry_path)
    if not rows and not fields:
        raise SystemExit(f"Missing registry: {registry_path}")
    for field in DOCAI_FIELDS + ["status_ocr", "text_path", "page_count", "text_char_count", "notes"]:
        if field not in fields:
            fields.append(field)
    ensure_policy_fields(fields)
    return registry_path, fields, rows


def _write_rows(registry_path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    write_csv(registry_path, fields, rows)


def _source_path(instance: InstanceConfig, row: dict[str, str]) -> Path:
    return instance.root("workspace") / row.get("original_path", "")


def _requires_anonymized_ai_input(row: dict[str, str]) -> bool:
    publication_form = row.get("publication_form", "")
    transformations = row.get("required_transformations", "")
    return "redaction" in publication_form or "redaction" in transformations


def _source_path_for_enrichment(instance: InstanceConfig, row: dict[str, str], backend: str) -> tuple[Path | None, str]:
    if backend != "qwen_vl":
        return _source_path(instance, row), ""
    if not _requires_anonymized_ai_input(row):
        return _source_path(instance, row), ""
    motif = copie_masquee.motif_de_refus(instance, row)
    if motif:
        return None, f"DocAI Qwen VL: bloque tant qu'un derive anonymise n'est pas disponible ({motif})."
    return copie_masquee.chemin_de_la_copie(instance, row), "DocAI Qwen VL: source anonymisee utilisee."


def _docai_dir(instance: InstanceConfig) -> Path:
    path = dossier_ouvert_a_l_ecriture(instance)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _artifact_path(instance: InstanceConfig, row: dict[str, str], suffix: str) -> Path:
    doc_id = row.get("doc_id") or "DOC-UNKNOWN"
    return _docai_dir(instance) / f"{doc_id}.{suffix}"


def _write_text_artifact(instance: InstanceConfig, row: dict[str, str], suffix: str, content: str) -> str:
    path = _artifact_path(instance, row, suffix)
    path.write_text(content.rstrip() + "\n", encoding="utf-8")
    return relative_to(instance.root("workspace"), path)


def _write_json_artifact(instance: InstanceConfig, row: dict[str, str], suffix: str, payload: dict[str, Any]) -> str:
    path = _artifact_path(instance, row, suffix)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return relative_to(instance.root("workspace"), path)


def _matches(row: dict[str, str], doc_id: str | None) -> bool:
    return not doc_id or row.get("doc_id") == doc_id


def _append_level(existing: str, level: str) -> str:
    levels = [item.strip() for item in existing.split(";") if item.strip()]
    if level not in levels:
        levels.append(level)
    return ";".join(levels)


def _text_from_existing_path(instance: InstanceConfig, row: dict[str, str]) -> str:
    text_path = row.get("text_path", "")
    if not text_path:
        return ""
    path = instance.root("workspace") / text_path
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _sidecar_text(path: Path) -> tuple[str, str]:
    candidates = [
        path.with_name(path.name + ".ocr.txt"),
        path.with_suffix(".ocr.txt"),
        path.with_name(path.stem + ".ocr.txt"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate.read_text(encoding="utf-8", errors="ignore"), str(candidate)
    return "", ""


def _rapidocr_sortie(path: Path) -> Any:
    try:
        from rapidocr import RapidOCR
    except ImportError:
        return None
    try:
        return RapidOCR()(str(path))
    except Exception:
        return None


def _version_de_rapidocr() -> str:
    try:
        return importlib.metadata.version("rapidocr")
    except importlib.metadata.PackageNotFoundError:
        return "inconnue"


def _pages_a_lire(instance: InstanceConfig, row: dict[str, str], source: Path, max_pages: int) -> list[PageRendue]:
    return rendre_les_pages(
        source, row.get("extension", ""), _docai_dir(instance) / DOSSIER_DES_PAGES, row.get("doc_id") or "DOC-UNKNOWN", max_pages
    )


def _rapidocr_document(instance: InstanceConfig, row: dict[str, str], source: Path, max_pages: int) -> LectureDeDocument:
    if not module_available("rapidocr"):
        return LectureDeDocument(moteur=MOTEUR_RAPIDOCR, a_tourne=False)
    version = _version_de_rapidocr()

    def lire(page: PageRendue) -> LectureDePage | None:
        sortie = _rapidocr_sortie(page.chemin)
        return None if sortie is None else lecture_depuis_rapidocr(sortie, page, version=version)

    return lire_le_document(_pages_a_lire(instance, row, source, max_pages), lire, moteur=MOTEUR_RAPIDOCR)


_SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _lancer_tesseract(executable: str, arguments: list[str], delai: int) -> subprocess.CompletedProcess[str] | None:
    commande = [executable, *arguments]
    try:
        annoncer_un_lancement(commande)
        return subprocess.run(
            commande,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=delai,
            stdin=subprocess.DEVNULL,
            env=environnement_de_tesseract(),
            creationflags=_SANS_FENETRE,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _flux(termine: subprocess.CompletedProcess[str] | None) -> str:
    return "" if termine is None else f"{termine.stdout or ''}\n{termine.stderr or ''}"


def _environnement_tesseract(executable: str, passage: dict[str, Any]) -> tuple[tuple[str, ...] | None, str]:
    if "tesseract" not in passage:
        passage["tesseract"] = (
            langues_installees(_flux(_lancer_tesseract(executable, ["--list-langs"], 30))) or None,
            version_de_tesseract(_flux(_lancer_tesseract(executable, ["--version"], 30))),
        )
    return passage["tesseract"]


def _tesseract_tsv(executable: str, image: Path, langues: Sequence[str]) -> str | None:
    termine = _lancer_tesseract(executable, [str(image), "stdout", "-l", "+".join(langues), "--psm", "6", "tsv"], 60)
    return None if termine is None or termine.returncode != 0 else (termine.stdout or "")


def _tesseract_document(
    instance: InstanceConfig,
    row: dict[str, str],
    source: Path,
    max_pages: int,
    *,
    langues: Sequence[str] = ("fra", "eng"),
    passage: dict[str, Any] | None = None,
) -> LectureDeDocument:
    executable = shutil.which("tesseract")
    if not executable:
        return LectureDeDocument(moteur=MOTEUR_TESSERACT, a_tourne=False)
    installees, version = _environnement_tesseract(executable, {} if passage is None else passage)
    employees, absentes = choisir_les_langues(langues, installees)
    if not employees:
        note = f"DocAI OCR: aucune des langues demandees ({'+'.join(langues)}) n'est installee pour Tesseract: rien n'a ete lu."
        return LectureDeDocument(moteur=MOTEUR_TESSERACT, notes=(note,), a_tourne=False)

    def lire(page: PageRendue) -> LectureDePage | None:
        tsv = _tesseract_tsv(executable, page.chemin, employees)
        if tsv is None:
            return None
        return lecture_depuis_tsv(tsv, page, version=version, langues=employees, langues_absentes=absentes)

    lecture = lire_le_document(_pages_a_lire(instance, row, source, max_pages), lire, moteur=MOTEUR_TESSERACT)
    if absentes:
        note = f"DocAI OCR: langue(s) absente(s) du poste: {', '.join(absentes)}; lecture avec {'+'.join(employees)}."
        return replace(lecture, notes=(note, *lecture.notes))
    return lecture


def _moteur_present(moteur: str) -> bool:
    if moteur == "rapidocr":
        return module_available("rapidocr")
    if moteur == "tesseract_ocr":
        return shutil.which("tesseract") is not None
    return False


def _gutenocr_document(_instance: InstanceConfig, _row: dict[str, str], _source: Path) -> str:
    return ""


def _ranger_la_carte(instance: InstanceConfig, row: dict[str, str], lecture: LectureDeDocument) -> None:
    try:
        if lecture.pages:
            ecrire_les_mots(instance, row, lecture.pages)
        else:
            retirer_les_mots(instance, row)
    except OSError:
        row["notes"] = append_note(row.get("notes", ""), "DocAI OCR: carte des mots non ecrite.")


def run_ocr(
    instance: InstanceConfig,
    run: RunContext,
    *,
    doc_id: str | None = None,
    mode: str | None = "local_basic",
    engine: str | None = None,
) -> Path:
    settings = instance.docai_settings(mode)
    registry_path, fields, rows = _read_rows(instance)
    enabled_backends = set(settings["enabled_backends"])
    selected = (engine or "").strip().lower().replace("-", "_")
    processed = 0
    lifted = 0
    passage: dict[str, Any] = {}

    for row in rows:
        if not _matches(row, doc_id):
            continue
        if row.get("status_ocr") != "OCR_REQUIRED" and not doc_id:
            continue

        source = _source_path(instance, row)
        if not source.exists():
            row["notes"] = append_note(row.get("notes", ""), "DocAI OCR: fichier source introuvable.")
            continue

        processed += 1
        text = ""
        used_engine = ""
        tente = ""
        lecture = LectureDeDocument()
        sidecar, sidecar_path = _sidecar_text(source)
        if sidecar and (not selected or selected == "sidecar_ocr"):
            text = sidecar
            used_engine = "sidecar_ocr"
            row["notes"] = append_note(row.get("notes", ""), f"DocAI OCR: texte sidecar utilise ({sidecar_path}).")
        elif (not selected or selected == "rapidocr") and "rapidocr" in enabled_backends:
            tente = "rapidocr"
            lecture = en_lecture(_rapidocr_document(instance, row, source, int(settings["max_pages"])))
            text = lecture.texte
            used_engine = "rapidocr" if text else ""
        elif (not selected or selected in {"tesseract", "tesseract_ocr"}) and "tesseract_ocr" in enabled_backends:
            tente = "tesseract_ocr"
            lecture = en_lecture(
                _tesseract_document(
                    instance, row, source, int(settings["max_pages"]), langues=settings["langues"], passage=passage
                )
            )
            text = lecture.texte
            used_engine = "tesseract_ocr" if text else ""
        elif selected == "gutenocr" or "gutenocr" in enabled_backends:
            text = _gutenocr_document(instance, row, source)
            used_engine = "gutenocr" if text else ""
        for note in lecture.notes:
            row["notes"] = append_note(row.get("notes", ""), note)

        if text.strip():
            row["text_path"] = _write_text_artifact(instance, row, "ocr.txt", text)
            _ranger_la_carte(instance, row, lecture)
            row["text_char_count"] = str(len(text.strip()))
            row["status_ocr"] = "OCR_DONE"
            row["ocr_engine"] = used_engine
            row["extraction_level"] = _append_level(row.get("extraction_level", ""), f"L2_LOCAL_OCR_{used_engine.upper()}")
            row["text_quality"] = "strong" if len(text.strip()) >= 80 else "weak"
            row[CHAMP_COUVERTURE] = couverture_de_la_lecture(INDETERMINEE, text, row)
            apply_access_policy(row, text=text, instance=instance)
            lifted += 1
        else:
            row["ocr_engine"] = tente if tente and lecture.a_tourne and _moteur_present(tente) else "unavailable"
            row["notes"] = append_note(row.get("notes", ""), "DocAI OCR: aucun backend local n'a produit de texte exploitable.")

    _write_rows(registry_path, fields, rows)
    run.log_action("write", registry_path, f"docai ocr processed={processed} lifted={lifted}")
    return registry_path


def _docling_markdown(source: Path, fallback_text: str) -> tuple[str, str]:
    try:
        from docling.document_converter import DocumentConverter
    except ImportError:
        return fallback_text, "fallback_text_docling_unavailable"

    try:
        result = DocumentConverter().convert(str(source))
        document = getattr(result, "document", None)
        if document and hasattr(document, "export_to_markdown"):
            return str(document.export_to_markdown()), "docling"
    except Exception:
        pass
    return fallback_text, "fallback_text_docling_error"


def _write_docling(instance: InstanceConfig, row: dict[str, str], source: Path) -> None:
    fallback_text = _text_from_existing_path(instance, row)
    markdown, engine = _docling_markdown(source, fallback_text)
    if not markdown.strip():
        markdown = f"# {row.get('file_name', row.get('doc_id', 'document'))}\n\n"
        markdown += "DocAI: aucun texte source disponible pour l'enrichissement Docling.\n"

    row["docling_path"] = _write_text_artifact(instance, row, "docling.md", markdown)
    row["extraction_level"] = _append_level(row.get("extraction_level", ""), "L3_LOCAL_STRUCTURE_DOCLING")
    if engine != "docling":
        row["notes"] = append_note(row.get("notes", ""), f"DocAI Docling: {engine}.")


def _write_layout_payload(instance: InstanceConfig, row: dict[str, str], backend: str) -> None:
    text = _text_from_existing_path(instance, row)
    payload = {
        "doc_id": row.get("doc_id", ""),
        "file_name": row.get("file_name", ""),
        "backend": backend,
        "status": "READY_FOR_MODEL" if module_available("transformers") else "BACKEND_UNAVAILABLE",
        "source_text_chars": len(text),
        "note": "Layout backend hook; model-specific extraction remains optional and local-only.",
    }
    row["layout_path"] = _write_json_artifact(instance, row, "layout.json", payload)
    row["extraction_level"] = _append_level(row.get("extraction_level", ""), f"L3_LOCAL_STRUCTURE_{backend.upper()}")


def _write_qwen_review_payload(instance: InstanceConfig, row: dict[str, str]) -> None:
    payload = {
        "doc_id": row.get("doc_id", ""),
        "file_name": row.get("file_name", ""),
        "backend": "qwen_vl",
        "status": "BACKEND_UNAVAILABLE" if not module_available("transformers") else "READY_FOR_LOCAL_REVIEW",
        "privacy": "local_only",
        "note": "Qwen VL review is evidence-only and must not be treated as final accounting validation.",
    }
    _write_json_artifact(instance, row, "qwen_vl.review.json", payload)
    row["ai_review_status"] = str(payload["status"])
    row["extraction_level"] = _append_level(row.get("extraction_level", ""), "L4_AI_OR_ONLINE_REVIEW_QWEN_VL")


def enrich(
    instance: InstanceConfig,
    run: RunContext,
    *,
    backend: str = "docling",
    doc_id: str | None = None,
    mode: str | None = "local_basic",
) -> Path:
    settings = instance.docai_settings(mode)
    normalized_backend = backend.strip().lower().replace("-", "_")
    if normalized_backend not in {item.replace("-", "_") for item in ENRICH_BACKENDS}:
        raise ValueError(f"Unsupported DocAI backend: {backend}")

    registry_path, fields, rows = _read_rows(instance)
    processed = 0
    for row in rows:
        if not _matches(row, doc_id):
            continue
        source, privacy_note = _source_path_for_enrichment(instance, row, normalized_backend)
        if source is None:
            row["ai_review_status"] = "DISABLED_REQUIRES_ANONYMIZED_DERIVATIVE"
            row["notes"] = append_note(row.get("notes", ""), privacy_note)
            continue
        if not source.exists():
            row["notes"] = append_note(row.get("notes", ""), "DocAI enrich: fichier source introuvable.")
            continue
        if privacy_note:
            row["notes"] = append_note(row.get("notes", ""), privacy_note)
        if normalized_backend == "qwen_vl" and row.get("ai_processing_ceiling") == "no_ai":
            row["ai_review_status"] = "DISABLED_PRIVACY_POLICY_NO_AI"
            row["notes"] = append_note(row.get("notes", ""), "DocAI Qwen VL: bloque par la politique confidentialite.")
            continue
        if normalized_backend == "qwen_vl" and settings["mode"] != "local_heavy":
            row["ai_review_status"] = "DISABLED_REQUIRES_LOCAL_HEAVY"
            row["notes"] = append_note(row.get("notes", ""), "DocAI Qwen VL: active uniquement en mode local_heavy.")
            continue

        if normalized_backend == "docling":
            _write_docling(instance, row, source)
        elif normalized_backend == "qwen_vl":
            _write_qwen_review_payload(instance, row)
        elif normalized_backend in {"layoutlmv3", "layoutalm"}:
            _write_layout_payload(instance, row, normalized_backend)
        processed += 1

    _write_rows(registry_path, fields, rows)
    run.log_action("write", registry_path, f"docai enrich backend={normalized_backend} processed={processed}")
    return registry_path


def process_after_native_extract(
    instance: InstanceConfig,
    run: RunContext,
    *,
    doc_id: str | None = None,
    mode: str | None = None,
) -> Path:
    settings = instance.docai_settings(mode)
    if settings["mode"] == "off":
        return instance.register("documents")

    if "docling" in settings["enabled_backends"]:
        enrich(instance, run, backend="docling", doc_id=doc_id, mode=settings["mode"])
    if OCR_BACKENDS.intersection(set(settings["enabled_backends"])):
        run_ocr(instance, run, doc_id=doc_id, mode=settings["mode"])
    if settings["mode"] == "local_heavy":
        if "layoutlmv3" in settings["enabled_backends"]:
            enrich(instance, run, backend="layoutlmv3", doc_id=doc_id, mode=settings["mode"])
        if "qwen_vl" in settings["enabled_backends"]:
            enrich(instance, run, backend="qwen_vl", doc_id=doc_id, mode=settings["mode"])
    return instance.register("documents")


def docai_status(instance: InstanceConfig, mode: str | None = None) -> dict[str, Any]:
    settings = instance.docai_settings(mode)
    return {
        "mode": settings["mode"],
        "privacy": settings["privacy"],
        "device": settings["device"],
        "models_dir": settings["models_dir"],
        "enabled_backends": settings["enabled_backends"],
        "modules": {
            "fitz": module_available("fitz"),
            "docling": module_available("docling"),
            "rapidocr": module_available("rapidocr"),
            "tesseract": shutil.which("tesseract") is not None,
            "torch": module_available("torch"),
            "transformers": module_available("transformers"),
        },
    }


def normalize_backend_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")
