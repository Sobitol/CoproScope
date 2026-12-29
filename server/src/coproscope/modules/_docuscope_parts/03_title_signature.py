from __future__ import annotations

import unicodedata


CLASSIFICATION_DOUBT_STATUS = "A_RECLASSER"
CLASSIFICATION_NO_TEXT_STATUS = "TEXTE_INSUFFISANT"

DEFAULT_TITLE_SIGNATURES: dict[str, str] = {
    "PV_AG": r"proces verbal de l assemblee",
}

DEFAULT_TITLE_HEAD_CHARS = 300

DEFAULT_USEFUL_TEXT_FLOOR = 200

TITLE_SIGNATURE_READ_LIMIT = 200_000

_PAGE_MARKER_RE = re.compile(r"\bpage\s+\d+(\s+sur\s+\d+)?\b")


def _strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value or "")
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _signature_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", _strip_accents(value).lower()).strip()


def _useful_text(value: str) -> str:
    return re.sub(r"\s+", " ", _PAGE_MARKER_RE.sub("", _signature_text(value))).strip()


_BORNE_ENONCE_RE = re.compile(r"[\r\n.;:!?]+")


def _texte_borne(value: str) -> str:
    plat = _BORNE_ENONCE_RE.sub("\n", _strip_accents(value or "").lower())
    plat = re.sub(r"[^a-z0-9\n]+", " ", plat)
    plat = _PAGE_MARKER_RE.sub("", plat)
    plat = re.sub(r"[ \t]+", " ", plat)
    return re.sub(r" ?\n[ \n]*", "\n", plat).strip()


def _ouvre_son_enonce(texte: str, position: int) -> bool:
    debut = texte.rfind("\n", 0, position) + 1
    return re.search(r"[a-z0-9]", texte[debut:position]) is None


def _titre_en_tete(head: str, pattern: str) -> bool:
    return any(
        _ouvre_son_enonce(head, found.start())
        for found in re.finditer(pattern, head)
    )


def _title_signature_config(taxonomy: dict) -> dict:
    raw = taxonomy.get("title_signature", taxonomy.get("signature_titre"))
    return raw if isinstance(raw, dict) else {}


def _title_signatures(taxonomy: dict) -> dict[str, str]:
    config = _title_signature_config(taxonomy)
    raw = config.get("patterns", config.get("motifs"))
    if raw is None:
        return dict(DEFAULT_TITLE_SIGNATURES)
    if not isinstance(raw, dict):
        return {}
    return {
        str(doc_type): str(pattern)
        for doc_type, pattern in raw.items()
        if str(pattern).strip()
    }


def _positive_int(value, fallback: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return number if number > 0 else fallback


def _title_head_chars(taxonomy: dict) -> int:
    config = _title_signature_config(taxonomy)
    return _positive_int(
        config.get("head_window", config.get("fenetre_tete")), DEFAULT_TITLE_HEAD_CHARS
    )


def _useful_text_floor(taxonomy: dict) -> int:
    config = _title_signature_config(taxonomy)
    return _positive_int(
        config.get("useful_text_floor", config.get("plancher_texte_utile")),
        DEFAULT_USEFUL_TEXT_FLOOR,
    )


def _extracted_text(instance, row: dict[str, str]) -> str:
    workspace_root = instance.root("workspace")
    parts: list[str] = []
    for field in ("text_path", "docling_path"):
        relative = row.get(field, "")
        if not relative:
            continue
        path = workspace_root / relative
        if path.exists():
            parts.append(
                path.read_text(encoding="utf-8", errors="ignore")[:TITLE_SIGNATURE_READ_LIMIT]
            )
    return "\n".join(parts)


def title_signature_matches(
    text: str, patterns: dict[str, str], head_chars: int, floor: int
) -> tuple[list[str], str]:
    useful = _useful_text(text)
    if len(useful) < floor:
        return [], useful
    head = _texte_borne(text)[:head_chars]
    return [
        str(doc_type)
        for doc_type, pattern in (patterns or {}).items()
        if str(pattern).strip() and _titre_en_tete(head, str(pattern))
    ], useful


def title_signature_verdict(text: str, pattern: str, head_chars: int, floor: int) -> str:
    useful = _useful_text(text)
    if len(useful) < floor:
        return CLASSIFICATION_NO_TEXT_STATUS
    if _titre_en_tete(_texte_borne(text)[:head_chars], pattern):
        return ""
    return CLASSIFICATION_DOUBT_STATUS
