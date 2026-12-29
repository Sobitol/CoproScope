from __future__ import annotations

import json
import re
import zipfile
from io import BytesIO
from pathlib import Path

from ..core.common import InstanceConfig, now_iso, relative_to
from ..modules.dossier_de_lecture import dossier_de_lecture

SAFE_EXPORT_DIRS = {
    "registers",
    "outputs/reports",
    "outputs/privacy",
    "outputs/accounting",
    "outputs/deposits",
}
SAFE_EXPORT_SUFFIXES = {".csv", ".json", ".md", ".txt", ".tsv"}
BLOCKED_EXPORT_PARTS = {"raw", "restricted", "logs", ".git", "__pycache__", "private"}
BLOCKED_EXPORT_MARKERS = (
    ".env",
    "table_correspondance",
    "correspondance_biffage",
    "redaction_map",
    "mapping",
)
BLOCKED_EXPORT_CONTENT_PATTERNS = (
    re.compile(rb"[A-Za-z]:[\\/]", re.IGNORECASE),
    re.compile(rb"file://", re.IGNORECASE),
    re.compile(rb"(?:^|[\\/\s\"'=,:])/(?:Users|home)[\\/]", re.IGNORECASE),
    re.compile(rb"(?:^|[\\/\s\"'=,:])(?:raw|restricted|logs|private|system)[\\/]", re.IGNORECASE),
)


_AN = "outputs/accounting/{an}"
_COMPTES = "modules/_accounting_parts"
_RAPPORTS = "outputs/reports"

EMPORTES: tuple[tuple[str, str, str], ...] = (
    *(("registers", nom, "modules/instance_layout.py") for nom in (
        "registre_documents.csv", "registre_doublons.csv", "manifest_sha256.csv", "registre_ag.csv",
        "constats_diligences.csv", "kpi.csv")),
    (_RAPPORTS, "rapport_ag_preparation.md", "modules/agscope.py"),
    *((_RAPPORTS, nom, "modules/_docuscope_parts") for nom in (
        "rapport_completude_documentaire.md", "matrice_completude_documentaire.csv", "pieces_a_demander.csv",
        "documents_non_lus.csv")),
    (_RAPPORTS, "rapport_screening_confidentialite.md", "modules/_privacyops_parts"),
    (_RAPPORTS, "rapport_decisions_actions_preuves.md", "modules/decisionops.py"),
    (_RAPPORTS, "matrice_due_diligence_publique.csv", "core/due_diligence.py"),
    (_RAPPORTS, "rapport_due_diligence_publique.md", "core/due_diligence.py"),
    (_RAPPORTS, "strategie_coproscope_gestion_copro.md", "modules/strategy.py"),
    (_RAPPORTS, "audit_sources_anonymized.csv", "modules/audit360.py"),
    ("outputs/privacy", "registre_biffages.csv", "modules/_privacyops_parts"),
    ("outputs/privacy", "file_biffage.csv", "modules/_biffage_aides.py"),
    *((_AN, f"{nom}_{{an}}.csv", _COMPTES) for nom in (
        "invoice_evidence", "invoice_anomalies", "ledger_reconstruction", "accounting_controls",
        "expense_statement_lines", "invoice_expense_matches", "non_rapproches_prioritaires",
        "supplier_alias_suggestions", "supplier_due_diligence_controls", "controle_comptes_guide",
        "regroupement_controle_comptes")),
    (_AN, "questions_syndic_comptascope_{an}.md", _COMPTES),
    (_AN, "rapport_comptascope_{an}.md", _COMPTES),
    (_AN, "summary_{an}.json", _COMPTES),
    ("outputs/deposits", "DEPOT-{depot}.json", "web/depot.py"),
)


def _motif(dossier: str, nom: str) -> re.Pattern[str]:
    texte = re.escape(f"{dossier}/{nom}")
    texte = texte.replace(re.escape("{an}"), r"\d{4}").replace(re.escape("{depot}"), r"\d{8}T\d{6}Z(?:-\d+)?")
    return re.compile(texte)


_MOTIFS_EMPORTES = tuple(_motif(dossier, nom) for dossier, nom, _ in EMPORTES)


def _est_declare(relatif: str) -> bool:
    return any(motif.fullmatch(relatif) for motif in _MOTIFS_EMPORTES)


def _est_la_table_de_correspondance(instance: InstanceConfig, path: Path) -> bool:
    try:
        return path.resolve() == instance.register("redaction_map").resolve()
    except KeyError:
        return False


def export_catalog() -> list[dict[str, str]]:
    return [
        {"label": "Actions CSV", "href": "/exports/actions.csv", "kind": "csv"},
        {"label": "Actions Markdown", "href": "/exports/actions.md", "kind": "markdown"},
        {"label": "Pack local prive", "href": "/exports/local.zip", "kind": "zip"},
    ]


def _is_safe_export_path(instance: InstanceConfig, path: Path) -> bool:
    if not path.is_file():
        return False
    if path.suffix.lower() not in SAFE_EXPORT_SUFFIXES:
        return False
    try:
        relative = path.resolve().relative_to(instance.instance_root.resolve())
    except ValueError:
        return False
    if path.resolve().is_relative_to(dossier_de_lecture(instance).resolve()):
        return False
    parts = [part.replace("\\", "/").lower() for part in relative.parts]
    normalized = "/".join(parts)
    if any(part in BLOCKED_EXPORT_PARTS for part in parts):
        return False
    if any(marker in normalized for marker in BLOCKED_EXPORT_MARKERS):
        return False
    return any(normalized == safe_dir or normalized.startswith(f"{safe_dir}/") for safe_dir in SAFE_EXPORT_DIRS)


def _export_content_is_safe(content: bytes) -> bool:
    return not any(pattern.search(content) for pattern in BLOCKED_EXPORT_CONTENT_PATTERNS)


def _sanitize_generated_export(content: str) -> str:
    data = content.encode("utf-8", errors="ignore")
    for pattern in BLOCKED_EXPORT_CONTENT_PATTERNS:
        data = pattern.sub(b"[reference locale masquee]", data)
    return data.decode("utf-8", errors="ignore")


def _trier_les_fichiers(instance: InstanceConfig) -> tuple[list[Path], dict[str, int]]:
    emportes: list[Path] = []
    ecartes = {"interdit": 0, "non_declare": 0}
    for safe_dir in sorted(SAFE_EXPORT_DIRS):
        root = instance.instance_root / safe_dir
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            if not _is_safe_export_path(instance, path) or _est_la_table_de_correspondance(instance, path):
                ecartes["interdit"] += 1
            elif not _est_declare(path.relative_to(instance.instance_root).as_posix()):
                ecartes["non_declare"] += 1
            else:
                emportes.append(path)
    return emportes, ecartes


def _iter_safe_export_files(instance: InstanceConfig) -> list[Path]:
    return _trier_les_fichiers(instance)[0]


def _contenu_a_emporter(path: Path, arcname: str) -> tuple[bytes | None, str]:
    try:
        content = path.read_bytes()
    except OSError:
        return None, "read_error"
    if not _export_content_is_safe(content) and arcname.startswith("outputs/deposits/"):
        content = _sanitize_generated_export(content.decode("utf-8", errors="ignore")).encode("utf-8")
    if not _export_content_is_safe(content):
        return None, "unsafe_content"
    return content, ""


def _nom_dans_le_pack(instance: InstanceConfig, path: Path) -> str:
    return relative_to(instance.instance_root, path).replace("\\", "/")


def compter_les_fichiers_restes(instance: InstanceConfig) -> int:
    emportes, ecartes = _trier_les_fichiers(instance)
    retenus = sum(_contenu_a_emporter(path, _nom_dans_le_pack(instance, path))[0] is None for path in emportes)
    return sum(ecartes.values()) + retenus


def build_local_export_zip(
    instance: InstanceConfig,
    *,
    year: int,
    actions_csv: str,
    actions_markdown: str,
) -> bytes:
    buffer = BytesIO()
    manifest = {
        "created_at": now_iso(),
        "instance_id": instance.instance_id,
        "year": year,
        "policy": "local_no_sensitive_roots_or_secret_mappings",
        "files": [],
        "skipped": [],
    }
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        generated = {
            f"exports/coproscope_actions_{year}.csv": actions_csv,
            f"exports/coproscope_actions_{year}.md": actions_markdown,
        }
        for name, content in generated.items():
            sanitized = _sanitize_generated_export(content)
            if not _export_content_is_safe(sanitized.encode("utf-8", errors="ignore")):
                manifest["skipped"].append({"path": name, "reason": "unsafe_content"})
                continue
            archive.writestr(name, sanitized)
            manifest["files"].append(name)
        emportes, manifest["ecartes"] = _trier_les_fichiers(instance)
        for path in emportes:
            arcname = _nom_dans_le_pack(instance, path)
            content, motif = _contenu_a_emporter(path, arcname)
            if content is None:
                manifest["skipped"].append({"path": arcname, "reason": motif})
                continue
            archive.writestr(arcname, content)
            manifest["files"].append(arcname)
        archive.writestr("export_manifest.json", json.dumps(manifest, indent=2, ensure_ascii=True) + "\n")
    return buffer.getvalue()
