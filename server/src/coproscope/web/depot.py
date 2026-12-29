from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from ..core.common import InstanceConfig, RunContext, now_iso, read_csv, relative_to, safe_name
from ..core.pipeline import run_gouvernance_sequence
from ..extractors.feuille_tantiemes.etape import porte_une_piece_qui_definit
from ..modules import _assemblee_citee, accounting, biffageops, docai, docuscope, factureops, modificatifs, privacyops
from ..modules._pieces_d_assemblee import est_une_piece_d_assemblee
from ._depot_chaine import (
    arreter_si_necessaire,
    avant_le_registre,
    chaine_arretee,
    etape_ignoree,
    remettre_a_zero,
    statut_apres,
)
from .depot_export import build_local_export_zip, export_catalog


MAX_UPLOAD_FILES = 50
MAX_UPLOAD_BYTES = 250 * 1024 * 1024
MAX_DEPOSIT_BYTES = 500 * 1024 * 1024
UPLOAD_CHUNK_BYTES = 1024 * 1024
DEPOSIT_ROOT_NAME = "_depot_ui"
DEPOSIT_ID_RE = re.compile(r"^DEPOT-\d{8}T\d{6}Z(?:-\d+)?$")
ALLOWED_UPLOAD_EXTENSIONS = {
    "bmp",
    "csv",
    "docx",
    "htm",
    "html",
    "jpeg",
    "jpg",
    "json",
    "md",
    "pdf",
    "png",
    "tif",
    "tiff",
    "tsv",
    "txt",
    "xlsx",
    "yaml",
    "yml",
}

DEPOSIT_CONTEXT_KEYS = {
    "intent",
    "status",
    "return",
    "piece_detail",
    "missing_for",
    "request_id",
    "action",
    "source",
    "piece_id",
    "categorie",
}
BLOCKED_DEPOSIT_CONTEXT_PATTERNS = (
    re.compile(r"[A-Za-z]:[\\/]", re.IGNORECASE),
    re.compile(r"file://", re.IGNORECASE),
    re.compile(r"\\\\"),
    re.compile(r"(?:^|[\\/\s\"'=,:])/(?:Users|home)[\\/]", re.IGNORECASE),
    re.compile(r"(?:^|[\\/\s\"'=,:])(?:raw|restricted|logs|private|system)[\\/]", re.IGNORECASE),
)


class DepositError(RuntimeError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def deposits_dir(instance: InstanceConfig) -> Path:
    try:
        root = instance.root("outputs")
    except KeyError:
        root = instance.instance_root / "outputs"
    path = root / "deposits"
    path.mkdir(parents=True, exist_ok=True)
    return path


def deposit_target_root(instance: InstanceConfig) -> Path:
    physical_deposit = instance.physical_deposit_path()
    if physical_deposit is not None:
        return physical_deposit
    raw_roots = instance.root_list("raw")
    raw_root = raw_roots[0] if raw_roots else instance.root("raw")
    return raw_root / DEPOSIT_ROOT_NAME


def _validate_deposit_id(deposit_id: str) -> str:
    cleaned = str(deposit_id or "").strip()
    if not DEPOSIT_ID_RE.fullmatch(cleaned):
        raise DepositError("Identifiant de depot invalide.", 400)
    return cleaned


def deposit_manifest_path(instance: InstanceConfig, deposit_id: str) -> Path:
    deposit_id = _validate_deposit_id(deposit_id)
    root = deposits_dir(instance).resolve()
    path = (root / f"{deposit_id}.json").resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise DepositError("Chemin de manifeste invalide.", 400) from exc
    return path


def read_deposit_manifest(instance: InstanceConfig, deposit_id: str) -> dict[str, Any] | None:
    try:
        deposit_id = _validate_deposit_id(deposit_id)
        path = deposit_manifest_path(instance, deposit_id)
    except DepositError:
        return None
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    payload["deposit_id"] = deposit_id
    return payload


def read_deposit_manifests(instance: InstanceConfig, limit: int = 8) -> list[dict[str, Any]]:
    root = deposits_dir(instance)
    manifests: list[dict[str, Any]] = []
    for path in sorted(root.glob("DEPOT-*.json"), reverse=True):
        try:
            deposit_id = _validate_deposit_id(path.stem)
        except DepositError:
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict):
            payload["deposit_id"] = deposit_id
            manifests.append(payload)
        if len(manifests) >= limit:
            break
    return manifests


def latest_deposit_manifest(instance: InstanceConfig) -> dict[str, Any] | None:
    manifests = read_deposit_manifests(instance, limit=1)
    return manifests[0] if manifests else None


def write_deposit_manifest(instance: InstanceConfig, manifest: dict[str, Any]) -> Path:
    deposit_id = _validate_deposit_id(str(manifest["deposit_id"]))
    manifest["deposit_id"] = deposit_id
    path = deposit_manifest_path(instance, deposit_id)
    manifest["updated_at"] = now_iso()
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return path


def _new_deposit_id(instance: InstanceConfig) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = f"DEPOT-{stamp}"
    candidate = base
    index = 2
    while deposit_manifest_path(instance, candidate).exists():
        candidate = f"{base}-{index}"
        index += 1
    return candidate


def _relative(instance: InstanceConfig, path: Path) -> str:
    return relative_to(instance.root("workspace"), path).replace("\\", "/")


def _unique_target(path: Path) -> Path:
    if not path.exists():
        return path
    stem = path.stem or "document"
    suffix = path.suffix
    index = 2
    while True:
        candidate = path.with_name(f"{stem}_{index}{suffix}")
        if not candidate.exists():
            return candidate
        index += 1


def _upload_filename(upload: Any) -> str:
    filename = str(getattr(upload, "filename", "") or "").strip()
    if not filename:
        return ""
    return Path(filename.replace("\\", "/")).name


def _validate_upload_name(filename: str) -> str:
    extension = Path(filename).suffix.lower().lstrip(".")
    if not extension or extension not in ALLOWED_UPLOAD_EXTENSIONS:
        raise DepositError("Type de fichier non accepte pour le depot UI.", 415)
    return extension


def _write_upload_file(upload: Any, target: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    file_obj = getattr(upload, "file", None)
    if file_obj is None or not hasattr(file_obj, "read"):
        raise DepositError("Upload invalide.", 400)
    try:
        file_obj.seek(0)
    except (AttributeError, OSError):
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as handle:
        while True:
            chunk = file_obj.read(UPLOAD_CHUNK_BYTES)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                handle.close()
                target.unlink(missing_ok=True)
                raise DepositError("Fichier trop volumineux pour le depot UI.", 413)
            digest.update(chunk)
            handle.write(chunk)
    if size == 0:
        target.unlink(missing_ok=True)
        raise DepositError("Fichier vide refuse.", 400)
    return size, digest.hexdigest()


def _public_deposit_context(context: Mapping[str, object] | None) -> dict[str, str]:
    if not context:
        return {}
    safe: dict[str, str] = {}
    for key in DEPOSIT_CONTEXT_KEYS:
        text = " ".join(str(context.get(key) or "").replace("\x00", " ").split())
        if not text or any(pattern.search(text) for pattern in BLOCKED_DEPOSIT_CONTEXT_PATTERNS):
            continue
        safe[key] = text[:180]
    return safe


def create_deposit_from_uploads(
    instance: InstanceConfig,
    uploads: Iterable[Any],
    *,
    context: Mapping[str, object] | None = None,
) -> dict[str, Any]:
    upload_list = [upload for upload in uploads if _upload_filename(upload)]
    if not upload_list:
        raise DepositError("Aucun fichier recu.", 400)
    if len(upload_list) > MAX_UPLOAD_FILES:
        raise DepositError("Trop de fichiers dans un seul depot.", 413)

    deposit_id = _new_deposit_id(instance)
    target_dir = deposit_target_root(instance) / deposit_id
    manifest: dict[str, Any] = {
        "deposit_id": deposit_id,
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "target_dir": _relative(instance, target_dir),
        "files": [],
        "doc_ids": [],
        "steps": [],
        "status": "uploaded",
    }
    safe_context = _public_deposit_context(context)
    if safe_context:
        manifest["context"] = safe_context

    total_size = 0
    try:
        for upload in upload_list:
            original = _upload_filename(upload)
            _validate_upload_name(original)
            stored_name = safe_name(original)
            target = _unique_target(target_dir / stored_name)
            size, digest = _write_upload_file(upload, target)
            total_size += size
            if total_size > MAX_DEPOSIT_BYTES:
                target.unlink(missing_ok=True)
                raise DepositError("Depot UI trop volumineux.", 413)
            try:
                upload.file.close()
            except (AttributeError, OSError):
                pass
            manifest["files"].append(
                {
                    "original_name": original,
                    "stored_name": target.name,
                    "path": _relative(instance, target),
                    "size_bytes": size,
                    "sha256": digest,
                }
            )
    except Exception:
        shutil.rmtree(target_dir, ignore_errors=True)
        try:
            if target_dir.parent.name == DEPOSIT_ROOT_NAME and not any(target_dir.parent.iterdir()):
                target_dir.parent.rmdir()
        except OSError:
            pass
        raise

    write_deposit_manifest(instance, manifest)
    return manifest


def _count_rows(path: Path | None) -> int:
    if path is None:
        return 0
    _, rows = read_csv(path)
    return len(rows)


def _document_rows(instance: InstanceConfig) -> list[dict[str, str]]:
    try:
        _, rows = read_csv(instance.register("documents"))
    except KeyError:
        return []
    return rows


def _doc_ids_for_deposit(instance: InstanceConfig, manifest: dict[str, Any]) -> list[str]:
    prefix = str(manifest.get("target_dir", "")).replace("\\", "/").rstrip("/") + "/"
    doc_ids: list[str] = []
    for row in _document_rows(instance):
        original_path = row.get("original_path", "").replace("\\", "/")
        if original_path.startswith(prefix) and row.get("doc_id"):
            doc_ids.append(row["doc_id"])
    return sorted(set(doc_ids))


def _manifest_summary(instance: InstanceConfig, manifest: dict[str, Any]) -> dict[str, Any]:
    privacy_dir = instance.artifact("privacy_dir")
    return {
        "documents": _count_rows(instance.register("documents")),
        "privacy_reviews": _count_rows(privacyops.privacy_screening_path(instance)),
        "redaction_queue": _count_rows(privacy_dir / "file_biffage.csv"),
        "doc_ids": _doc_ids_for_deposit(instance, manifest),
    }


def _run_step(
    instance: InstanceConfig,
    manifest: dict[str, Any],
    name: str,
    runner: Any,
    *,
    produit_le_registre: bool = False,
    piece: str = "",
) -> dict[str, Any]:
    arret = chaine_arretee(manifest)
    if arret:
        step = etape_ignoree(name, arret, piece)
        manifest.setdefault("steps", []).append(step)
        manifest["status"] = "error"
        write_deposit_manifest(instance, manifest)
        return step
    step: dict[str, Any] = {
        "name": name,
        "status": "running",
        "started_at": now_iso(),
        "finished_at": "",
        "before": _manifest_summary(instance, manifest),
        "after": {},
        "result": {},
        "error": "",
    }
    if piece:
        step["piece"] = piece
    manifest.setdefault("steps", []).append(step)
    write_deposit_manifest(instance, manifest)
    if produit_le_registre:
        runner = avant_le_registre(instance, runner)
    try:
        result = runner()
        step["status"] = "ok"
        step["result"] = result if isinstance(result, dict) else {"path": str(result)}
    except Exception as exc:
        step["status"] = "error"
        step["error"] = str(exc)
    step["finished_at"] = now_iso()
    step["after"] = _manifest_summary(instance, manifest)
    manifest["doc_ids"] = step["after"]["doc_ids"]
    arreter_si_necessaire(instance, manifest, step, produit_le_registre=produit_le_registre, piece=piece)
    manifest["status"] = statut_apres(manifest, step)
    write_deposit_manifest(instance, manifest)
    return step


def run_light_pipeline(instance: InstanceConfig, manifest: dict[str, Any]) -> dict[str, Any]:
    run = RunContext(instance, f"ui depot light {manifest['deposit_id']}")
    remettre_a_zero(manifest)
    _run_step(instance, manifest, "inventory", lambda: docuscope.inventory(instance, run), produit_le_registre=True)
    for doc_id in _doc_ids_de_la_chaine_ouverte(instance, manifest):
        _run_step(
            instance,
            manifest,
            f"extract_text:{doc_id}",
            lambda doc_id=doc_id: docuscope.extract_text(instance, run, doc_id=doc_id),
            piece=doc_id,
        )
    _run_step(instance, manifest, "classify", lambda: docuscope.classify(instance, run, copy_files=False))
    _run_step(instance, manifest, "privacy_screening", lambda: privacyops.screen_existing(instance, run, include_generated=False))
    _run_step(instance, manifest, "redaction_queue", lambda: biffageops.build_redaction_queue(instance, run))
    if not chaine_arretee(manifest) and (_depot_porte_une_assemblee(instance, manifest)
                                         or porte_une_piece_qui_definit(instance, _doc_ids_for_deposit(instance, manifest))):
        run_gouvernance_sequence(
            instance,
            run,
            step=lambda nom, runner: _run_step(instance, manifest, nom, runner),
        )
    elif not chaine_arretee(manifest):
        doc_ids = _doc_ids_for_deposit(instance, manifest)
        if modificatifs.concerne_les_modificatifs(instance, doc_ids):
            _run_step(instance, manifest, "modificatifs", lambda: modificatifs.lier_les_modificatifs(instance, run))
        if _assemblee_citee.concerne_les_citations(instance, doc_ids):
            _run_step(instance, manifest, "citations", lambda: _assemblee_citee.passage(instance, run))
    run.finish("OK" if manifest.get("status") != "error" else "WARN", f"deposit={manifest['deposit_id']}")
    return manifest


def _doc_ids_de_la_chaine_ouverte(instance: InstanceConfig, manifest: dict[str, Any]) -> list[str]:
    return [] if chaine_arretee(manifest) else _doc_ids_for_deposit(instance, manifest)


def _depot_porte_une_assemblee(instance: InstanceConfig, manifest: dict[str, Any]) -> bool:
    from ..core.common import read_csv

    wanted = set(_doc_ids_for_deposit(instance, manifest))
    if not wanted:
        return False
    _, docs = read_csv(instance.register("documents"))
    return any(
        doc.get("doc_id") in wanted and est_une_piece_d_assemblee(doc.get("document_type", ""))
        for doc in docs
    )


def run_docai_pipeline(instance: InstanceConfig, manifest: dict[str, Any]) -> dict[str, Any]:
    run = RunContext(instance, f"ui depot docai {manifest['deposit_id']}")
    doc_ids = _doc_ids_de_la_chaine_ouverte(instance, manifest) or list(manifest.get("doc_ids", []))
    for doc_id in doc_ids:
        _run_step(
            instance,
            manifest,
            f"docai_local_heavy:{doc_id}",
            lambda doc_id=doc_id: docai.process_after_native_extract(instance, run, doc_id=doc_id, mode="local-heavy"),
            piece=doc_id,
        )
    _run_step(instance, manifest, "classify_after_docai", lambda: docuscope.classify(instance, run, copy_files=False),
              produit_le_registre=True)
    _run_step(instance, manifest, "modificatifs_after_docai", lambda: modificatifs.lier_les_modificatifs(instance, run))
    _run_step(instance, manifest, "citations_after_docai", lambda: _assemblee_citee.passage(instance, run))
    _run_step(instance, manifest, "privacy_after_docai", lambda: privacyops.screen_existing(instance, run, include_generated=False))
    _run_step(instance, manifest, "redaction_queue_after_docai", lambda: biffageops.build_redaction_queue(instance, run))
    run.finish("OK" if manifest.get("status") != "error" else "WARN", f"deposit={manifest['deposit_id']}")
    return manifest


def run_docops_pipeline(instance: InstanceConfig, manifest: dict[str, Any]) -> dict[str, Any]:
    run = RunContext(instance, f"ui depot docops {manifest['deposit_id']}")
    run_gouvernance_sequence(
        instance,
        run,
        step=lambda nom, runner: _run_step(instance, manifest, nom, runner),
    )
    _run_step(instance, manifest, "missing_docs", lambda: docuscope.missing_docs(instance, run))
    _run_step(instance, manifest, "kpi", lambda: docuscope.compute_kpis(instance, run))
    run.finish("OK" if manifest.get("status") != "error" else "WARN", f"deposit={manifest['deposit_id']}")
    return manifest


def run_accounting_pipeline(instance: InstanceConfig, manifest: dict[str, Any], year: int) -> dict[str, Any]:
    run = RunContext(instance, f"ui depot compta {manifest['deposit_id']}")
    _run_step(instance, manifest, "invoices", lambda: factureops.extract_invoices(instance, run, year))
    _run_step(instance, manifest, "accounting_reconstruct", lambda: accounting.reconstruct_accounting(instance, run, year))
    _run_step(instance, manifest, "accounting_controls", lambda: accounting.accounting_controls(instance, run, year))
    run.finish("OK" if manifest.get("status") != "error" else "WARN", f"deposit={manifest['deposit_id']}")
    return manifest


def run_all_non_heavy_pipeline(instance: InstanceConfig, manifest: dict[str, Any], year: int) -> dict[str, Any]:
    run_light_pipeline(instance, manifest)
    run_docops_pipeline(instance, manifest)
    run_accounting_pipeline(instance, manifest, year)
    return manifest
