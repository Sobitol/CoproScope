from __future__ import annotations

import csv
import re
from pathlib import Path

from ..core.common import InstanceConfig, now_iso, write_text
from ..core.libelle_public import libelle_public_document
from ._biffage_aides import (
    TEXT_EXTENSIONS,
    _privacy_dir,
    _redacted_dir,
    _redaction_map_path,
    _registered_text,
    _source_path,
    _source_text,
)
from ._biffage_annuaire import RegistrePseudonymes
from ._biffage_bilan import RAISON_TEXTE_TROP_VOLUMINEUX, plafond_de_texte
from ._biffage_identites import IdentiteCandidate
from ._biffage_sel import (
    ALIAS_SCHEMA,
    _corpus_settings,
    alias_ephemere,
    corpus_salt_fingerprint,
    value_alias,
)
from ._marqueur_page import porte_du_contenu


CORPUS_COVERAGE_FIELDS = [
    "doc_id",
    "file_name",
    "original_path",
    "extension",
    "statut",
    "raison",
    "markdown_path",
    "markdown_sha256",
    "source_sha256",
    "char_count",
    "identites_remplacees",
    "remplacements_annuaire",
    "alias_distincts",
    "categories",
    "suspects_residuels",
    "genere_le",
]


CORPUS_MARKDOWN_EXTENSIONS = TEXT_EXTENSIONS | {"pdf", "docx", "doc", "rtf", "odt"}
CORPUS_TEXTE_BRUT_EXTENSIONS = {"ps1", "py", "sh", "cmd", "bat", "ini", "cfg", "conf", "log", "sql", "xml", "srt"}


def corpus_markdown_enabled(instance: InstanceConfig) -> bool:
    """Indique si la production du corpus Markdown est activée pour ce dossier."""

    value = _corpus_settings(instance).get("enabled")
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "vrai", "yes", "oui", "on"}
    return bool(value)


def _corpus_markdown_dir(instance: InstanceConfig) -> Path:
    configured = _corpus_settings(instance).get("output_dir")
    if configured:
        resolved = instance.resolve_path(str(configured))
        if resolved is not None:
            resolved.mkdir(parents=True, exist_ok=True)
            return resolved
    path = _redacted_dir(instance) / "corpus_md"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _corpus_coverage_path(instance: InstanceConfig) -> Path:
    return _privacy_dir(instance) / "corpus_caviarde_couverture.csv"


def _corpus_suspects_path(instance: InstanceConfig) -> Path:
    path = _redaction_map_path(instance).with_name("corpus_caviarde_suspects.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _texte_brut_lisible(path: Path) -> str:
    try:
        if path.stat().st_size > 4 * 1024 * 1024:
            return ""
        brut = path.read_bytes()
    except OSError:
        return ""
    if b"\x00" in brut:
        return ""
    try:
        return brut.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return brut.decode("cp1252")
        except UnicodeDecodeError:
            return ""


def _corpus_document_text(instance: InstanceConfig, row: dict[str, str]) -> tuple[str, str]:

    source = _source_path(instance, row)
    extension = Path(row.get("original_path") or row.get("file_name", "")).suffix.lower().lstrip(".")
    text = ""
    if source.exists():
        try:
            text = _source_text(source)
        except Exception:
            text = ""
        if not text.strip() and extension in CORPUS_TEXTE_BRUT_EXTENSIONS:
            text = _texte_brut_lisible(source)
    if not text.strip():
        text = _registered_text(instance, row)
    if porte_du_contenu(text):
        plafond = plafond_de_texte(instance)
        if plafond and len(text) > plafond:
            return "", f"{RAISON_TEXTE_TROP_VOLUMINEUX}:{len(text)}"
        return text, ""
    if not source.exists():
        return "", "SOURCE_ABSENTE"
    if extension == "pdf":
        return "", "PDF_SANS_COUCHE_TEXTE"
    if extension not in CORPUS_MARKDOWN_EXTENSIONS | CORPUS_TEXTE_BRUT_EXTENSIONS:
        return "", f"FORMAT_SANS_TEXTE:{extension or 'sans_extension'}"
    return "", "TEXTE_VIDE"


def _csv_en_markdown(text: str) -> str:
    lignes = [ligne for ligne in text.splitlines() if ligne.strip()]
    if not lignes:
        return ""
    delimiteur = "\t" if "\t" in lignes[0] else ";" if lignes[0].count(";") > lignes[0].count(",") else ","
    try:
        table = list(csv.reader(lignes, delimiter=delimiteur))
    except Exception:
        return "```\n" + text.strip() + "\n```"
    if not table or len(table[0]) > 40:
        return "```\n" + text.strip() + "\n```"
    largeur = max(len(row) for row in table)
    rendu = []
    entete = [cell.replace("|", r"\|") for cell in table[0]] + [""] * (largeur - len(table[0]))
    rendu.append("| " + " | ".join(entete) + " |")
    rendu.append("| " + " | ".join(["---"] * largeur) + " |")
    for row in table[1:]:
        cells = [cell.replace("|", r"\|").replace("\n", " ") for cell in row]
        cells += [""] * (largeur - len(cells))
        rendu.append("| " + " | ".join(cells) + " |")
    return "\n".join(rendu)


def _corps_markdown(text: str, extension: str) -> str:
    if extension in {"md", "markdown"}:
        corps = text
    elif extension in {"csv", "tsv"}:
        corps = _csv_en_markdown(text)
    elif extension in {"json", "yml", "yaml", "html", "htm"}:
        corps = "```" + (extension if extension != "htm" else "html") + "\n" + text.strip() + "\n```"
    else:
        corps = text
    corps = re.sub(r"[ \t]+\n", "\n", corps)
    corps = re.sub(r"\n{4,}", "\n\n\n", corps)
    return corps.strip() + "\n"


def _remplacements_pour(
    instance: InstanceConfig,
    row: dict[str, str],
    identites: list[IdentiteCandidate],
    salt: bytes,
    registre: RegistrePseudonymes,
    map_state: tuple[list[str], list[dict[str, str]], dict[tuple[str, str], str]],
) -> tuple[dict[str, str], bool]:

    fields, rows, index = map_state
    _ = fields
    now = now_iso()
    doc_id = row.get("doc_id", "")
    source_sha256 = row.get("sha256", "")
    remplacements: dict[str, str] = {}
    change = False
    for identite in identites:
        cle = (identite.categorie, identite.valeur)
        alias = index.get(cle)
        if not alias:
            if identite.categorie == "PERSONNE":
                alias = registre.alias_connu(identite.nom, identite.prenom)
                if not alias:
                    alias = alias_ephemere(salt, doc_id, identite.nom, identite.prenom)
            else:
                alias = value_alias(salt, identite.categorie, identite.valeur)
            if not alias:
                continue
            index[cle] = alias
        remplacements[identite.valeur] = alias
        deja = any(
            item.get("category") == identite.categorie
            and item.get("original_value") == identite.valeur
            and item.get("doc_id") == doc_id
            and item.get("source_sha256") == source_sha256
            for item in rows
        )
        if not deja:
            rows.append(
                {
                    "map_id": f"MAP-{doc_id}-{identite.categorie}-{len(rows) + 1:04d}",
                    "created_at": now,
                    "doc_id": doc_id,
                    "source_sha256": source_sha256,
                    "category": identite.categorie,
                    "alias": alias,
                    "original_value": identite.valeur,
                    "reason": f"corpus_caviarde:{identite.motif}",
                    "storage_college": "C8_Restreint_Critique",
                    "retention_class": "preuve_reidentification_limitee",
                }
            )
            change = True
    return remplacements, change


def _ecrit_markdown(
    instance: InstanceConfig,
    row: dict[str, str],
    corps: str,
    salt: bytes,
    stats: dict[str, object],
) -> Path:
    doc_id = row.get("doc_id") or "DOC"
    sortie = _corpus_markdown_dir(instance) / f"{doc_id}.caviarde.md"
    entete = [
        "---",
        "coproscope_corpus: caviarde",
        f"doc_id: {doc_id}",
        f"source_libelle: {libelle_public_document(row)}",
        f"source_sha256: {row.get('sha256', '')}",
        f"schema_alias: {ALIAS_SCHEMA}",
        f"sel_empreinte: {corpus_salt_fingerprint(salt)}",
        f"genere_le: {stats.get('genere_le', '')}",
        f"identites_remplacees: {stats.get('identites_remplacees', 0)}",
        f"remplacements_annuaire: {stats.get('remplacements_annuaire', 0)}",
        f"alias_distincts: {stats.get('alias_distincts', 0)}",
        f"categories: {stats.get('categories', '')}",
        f"suspects_residuels: {stats.get('suspects_residuels', 0)}",
        "lecture: >-",
        "  Tout pseudonyme commence par PERSONNE_, EMAIL_, TELEPHONE_, IBAN_ ou",
        "  SECRET_. Le corps d'un pseudonyme de personne est un nom d'arbre ou de",
        "  plante, suivi le cas echeant d'une couleur pour distinguer deux membres",
        "  d'une meme famille. Tout ce qui ressemble a un nom sans ce prefixe est",
        "  un nom reel que le caviardage n'a pas vu.",
        "avertissement: >-",
        "  Derive caviarde. Les pseudonymes sont des pseudonymes, pas de",
        "  l'anonymat: la table de correspondance vit en C8 et permet la",
        "  reidentification. Ne pas publier.",
        "protege_contre: >-",
        "  Un lecteur EXTERIEUR a la copropriete. Pas un coproprietaire: celui",
        "  qui detient l'etat date relie un pseudonyme a un lot en croisant le",
        "  numero de lot, les tantiemes, les montants et les dates, qui sont",
        "  conserves ici parce que sans eux le derive n'est plus analysable.",
        "ne_couvre_pas: >-",
        "  Les pieces sans couche texte, qui ne produisent aucun derive et",
        "  n'apparaissent donc pas dans ce corpus; les personnes absentes de",
        f"  l'annuaire, remplacees par un alias ephemere; et les {stats.get('suspects_residuels', 0)}",
        "  formes encore en clair signalees comme suspectes pour cette piece,",
        "  qui attendent un arbitrage humain.",
        "---",
        "",
    ]
    write_text(sortie, "\n".join(entete) + corps)
    return sortie
